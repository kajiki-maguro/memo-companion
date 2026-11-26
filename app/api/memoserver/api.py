# -*- coding: utf-8 -*-
"""API の中身。CGI（memos.cgi）からも、テストからも同じ関数を呼ぶ。

POST memos.cgi
    ヘッダ:  X-Memo-Token: <端末のトークン>
            （Authorization ヘッダは、さくらの Apache では CGI に渡らないことがあるので使わない）
    本文:    {"memos": [{"id", "ts", "tz", "author": "me", "text", "cont"?}, ...]}
             ts は端末の時刻（ミリ秒）、tz は端末の時差（分。日本なら 540）
    返事:    {"saved": [ID...], "already": [ID...], "rejected": [{"id", "reason"}...]}
             saved と already は、端末で「送信済み」にしてよい。

AI の返事（author: ai）は端末からは受け取らない。返事はサーバが作る（原則1）。
"""
import json

from . import memofile, store, tokens

MAX_BODY = 1000000  # 1MB
MAX_MEMOS = 500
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


def handle(method, token, body, root=None):
    """(HTTP の状態, 返す JSON) を返す。"""
    root = root or store.data_dir()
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
