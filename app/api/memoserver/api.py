# -*- coding: utf-8 -*-
"""API の中身。CGI（memos.cgi）からも、テストからも同じ関数を呼ぶ。

POST memos.cgi
    ヘッダ:  X-Memo-Token: <端末のトークン>
            （Authorization ヘッダは、さくらの Apache では CGI に渡らないことがあるので使わない）
    本文:    {"memos": [{"id", "ts", "tz", "author": "me", "text", "cont"?}, ...]}
             ts は端末の時刻（ミリ秒）、tz は端末の時差（分。日本なら 540）
    返事:    {"saved": [ID...], "already": [ID...], "rejected": [{"id", "reason"}...]}
             saved と already は、端末で「送信済み」にしてよい。

GET memos.cgi[?since=YYYY-MM-DD HH:MM&after=<ID>]
    返事:    {"memos": [{"id", "at", "author": "me", "text", "cont"?}, ...], "next"?: {"at", "id"}}
             本人のメモだけ。AI の返事は返さない（その端末で相談したものだけを表示する）。
             since と after は、直前のページの最後の1件より後ろを取る（同じ分の続きを落とさないため）。
             端末は、同じ ID が既にあれば上書きしない（編集の同期はしない）。

AI の返事（author: ai）は端末からは受け取らない。返事はサーバが作る（原則1）。
"""
import json
from datetime import datetime

from . import memofile, store, tokens

MAX_BODY = 1000000  # 1MB
MAX_MEMOS = 500
PAGE = 500  # GET で1回に返す件数
MAX_TEXT = 20000
TS_MIN = 1577836800000  # 2020-01-01
TS_MAX = 4102444800000  # 2100-01-01


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def validate(m):
    """問題があれば理由（文字列）、なければ None。"""
    if not isinstance(m, dict):
        return "形が違う"
    if not isinstance(m.get("id"), str) or not memofile.ME_ID.match(m["id"]):
        return "id が違う"
    if m.get("author") != "me":
        return "本人のメモだけを受け取る"
    if not isinstance(m.get("ts"), (int, float)) or isinstance(m.get("ts"), bool) or not (TS_MIN <= m["ts"] < TS_MAX):
        return "ts が違う"
    if not _is_int(m.get("tz")) or not (-720 <= m["tz"] <= 840):
        return "tz が違う"
    text = m.get("text")
    if not isinstance(text, str) or not text.strip():
        return "本文が空"
    if len(text) > MAX_TEXT:
        return "本文が長すぎる"
    cont = m.get("cont")
    if cont is not None and (not isinstance(cont, str) or not memofile.ME_ID.match(cont)):
        return "cont が違う"
    return None


def _parse_since(value):
    """見出しの時刻（YYYY-MM-DD HH:MM）。空なら None、読めなければ False。"""
    if not value:
        return None
    try:
        return datetime.strptime(value.replace("T", " "), "%Y-%m-%d %H:%M")
    except ValueError:
        return False


def _list(root, token, query):
    """このサーバにある本人のメモを、時刻順に返す。AI の返事は含めない。"""
    if not tokens.has_any(root):
        return "403 Forbidden", {"error": "端末がまだ登録されていない"}
    if not tokens.is_valid(root, token):
        return "401 Unauthorized", {"error": "ログインが違う"}
    since = _parse_since(query.get("since") or "")
    if since is False:
        return "400 Bad Request", {"error": "since が違う"}
    after = query.get("after") or ""
    if after and not memofile.ME_ID.match(after):
        return "400 Bad Request", {"error": "after が違う"}
    from . import digest

    memos = digest.load_memos(root)  # author: me だけ。時刻順
    if since is not None:
        memos = [m for m in memos if (m["at"], m["id"]) > (since, after)]
    page = memos[:PAGE]
    out = []
    for m in page:
        item = {"id": m["id"], "at": m["at"].strftime("%Y-%m-%d %H:%M"), "author": "me", "text": m["text"]}
        if m.get("cont"):
            item["cont"] = m["cont"]
        out.append(item)
    data = {"memos": out}
    if len(memos) > PAGE:
        last = page[-1]
        data["next"] = {"at": last["at"].strftime("%Y-%m-%d %H:%M"), "id": last["id"]}
    return "200 OK", data


def handle(method, token, body, root=None, query=None):
    """(HTTP の状態, 返す JSON) を返す。"""
    root = root or store.data_dir()
    if method == "GET":
        return _list(root, token, query or {})
    if method != "POST":
        return "405 Method Not Allowed", {"error": "POST だけ"}
    if not tokens.has_any(root):
        return "403 Forbidden", {"error": "端末がまだ登録されていない"}
    if not tokens.is_valid(root, token):
        return "401 Unauthorized", {"error": "ログインが違う"}
    if len(body) > MAX_BODY:
        return "413 Payload Too Large", {"error": "大きすぎる"}
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "400 Bad Request", {"error": "JSON が読めない"}
    memos = data.get("memos") if isinstance(data, dict) else None
    if not isinstance(memos, list) or len(memos) > MAX_MEMOS:
        return "400 Bad Request", {"error": "memos が違う"}

    ok, rejected = [], []
    for m in memos:
        reason = validate(m)
        if reason:
            rid = m.get("id") if isinstance(m, dict) and isinstance(m.get("id"), str) else None
            rejected.append({"id": rid, "reason": reason})
        else:
            ok.append({k: m[k] for k in ("id", "ts", "tz", "author", "text", "cont") if m.get(k) is not None})
    saved, already = store.append_memos(root, ok)
    return "200 OK", {"saved": saved, "already": already, "rejected": rejected}


# ---- 自分像の提案と承認（me.cgi。ADR 0006） ---------------------------------------

def _me_state(root):
    from . import selfimage

    items = selfimage.read_me(root)
    return {
        "pending": selfimage.pending(root),
        "me": [{k: i[k] for k in ("section", "id", "date", "how", "text")} for i in items],
    }


def handle_me(method, token, query, body, root=None):
    """(HTTP の状態, 返すもの)。返すものは dict（JSON）か、USER.md のときは str（Markdown）。

    GET  me.cgi             → {"pending": [カード...], "me": [承認済みの項目...]}
    GET  me.cgi?file=USER.md → USER.md の本文（承認済みだけ。ID は外す）
    POST me.cgi  {"action": "approve" | "reject" | "rephrase", "id": "p-…", "text"?: "言い直した文"}
         → GET と同じ形（決めたあとの状態）
    """
    from . import selfimage

    root = root or store.data_dir()
    if method not in ("GET", "POST"):
        return "405 Method Not Allowed", {"error": "GET と POST だけ"}
    if not tokens.has_any(root):
        return "403 Forbidden", {"error": "端末がまだ登録されていない"}
    if not tokens.is_valid(root, token):
        return "401 Unauthorized", {"error": "ログインが違う"}
    if method == "GET":
        if query.get("file") == "USER.md":
            return "200 OK", selfimage.write_user_md(root)
        return "200 OK", _me_state(root)
    if len(body) > MAX_BODY:
        return "413 Payload Too Large", {"error": "大きすぎる"}
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "400 Bad Request", {"error": "JSON が読めない"}
    if not isinstance(data, dict) or not isinstance(data.get("id"), str):
        return "400 Bad Request", {"error": "id が違う"}
    try:
        selfimage.decide(root, data["id"], data.get("action"), data.get("text"))
    except selfimage.DecisionError as e:
        return "409 Conflict", {"error": str(e)}
    return "200 OK", _me_state(root)


# ---- 普通の相談（ask.cgi。ADR 0007） ---------------------------------------------

MAX_IDS = 50


def handle_ask(method, token, query, body, root=None, spawn=None, run_inline=None, env=None, now=None):
    """(HTTP の状態, 返す JSON)。

    POST ask.cgi {"id": "m-…", "tz": 540, "retry"?: true} → {"id", "status", "reply"?}
         受け付けたら 202（返事は裏で作る）。決まった返事があれば 200 でそのまま返す。
    GET  ask.cgi?ids=m-…,m-… → {"asks": {ID: {"status", "reply"?, "error"?}}}
    """
    from datetime import datetime

    from . import ask

    root = root or store.data_dir()
    now = now or datetime.now()
    if method not in ("GET", "POST"):
        return "405 Method Not Allowed", {"error": "GET と POST だけ"}
    if not tokens.has_any(root):
        return "403 Forbidden", {"error": "端末がまだ登録されていない"}
    if not tokens.is_valid(root, token):
        return "401 Unauthorized", {"error": "ログインが違う"}
    if method == "GET":
        ids = [i for i in (query.get("ids") or "").split(",") if i][:MAX_IDS]
        if not all(memofile.ME_ID.match(i) for i in ids):
            return "400 Bad Request", {"error": "ids が違う"}
        return "200 OK", {"asks": dict((i, ask.public(ask.read_job(root, i), now)) for i in ids)}

    if len(body) > MAX_BODY:
        return "413 Payload Too Large", {"error": "大きすぎる"}
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "400 Bad Request", {"error": "JSON が読めない"}
    if not isinstance(data, dict) or not isinstance(data.get("id"), str) or not memofile.ME_ID.match(data["id"]):
        return "400 Bad Request", {"error": "id が違う"}
    tz = data.get("tz", 540)
    if not _is_int(tz) or not (-720 <= tz <= 840):
        return "400 Bad Request", {"error": "tz が違う"}
    env = ask.load_env() if env is None else env
    try:
        daily = int(env.get("MEMO_ASK_DAILY", ask.DAILY_LIMIT))
    except ValueError:
        daily = ask.DAILY_LIMIT
    try:
        job, fresh = ask.accept(root, data["id"], tz, now=now, retry=data.get("retry") is True, daily=daily)
    except ask.AskError as e:
        code = "429 Too Many Requests" if "まで" in str(e) else "409 Conflict"
        return code, {"error": str(e)}
    if fresh:
        if ask.mode(env) == "inline":
            job = (run_inline or ask.run_inline)(root, data["id"])
        else:
            (spawn or ask.spawn)(data["id"], root)
    out = dict(ask.public(job, now), id=data["id"])
    return ("200 OK" if out["status"] in ("done", "error") else "202 Accepted"), out
