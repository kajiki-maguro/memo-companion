# -*- coding: utf-8 -*-
"""普通の相談（ADR 0007）。❓のメモに、根拠つきの返事（author: ai, re: 問いの ID）を返す。

流れ:
    PWA が ❓のメモを memos.cgi に送る → ask.cgi に問いの ID を送る
    → サーバは受け付けを data/asks/<問いの ID>.json に書いて、すぐ返す（202）
    → 裏で `python3 -B -m memoserver.ask run <ID>` が返事を作り、memos/YYYY-MM.md に author: ai で追記する
    → PWA は ask.cgi?ids=… で取りに来る

CGI の時間制限をまだ測っていないので、裏で作る（background）を既定にする。さくらで裏のプロセスが止められる
ようなら、secrets.env に MEMO_ASK_MODE=inline と書くと、受け付けた CGI の中で作る（S15〜S16 で決める）。

SSH から:
    python3 -B -m memoserver.ask show <問いの ID>     # 送らずに、AI に渡す中身を表示する（量の確認）
    python3 -B -m memoserver.ask run <問いの ID>      # 返事を作る（1リクエスト）
    python3 -B -m memoserver.ask pending             # 止まったまま・待ちのままの相談を作り直す
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta

from . import digest, memofile, search, store
from .store import data_dir

HERE = os.path.dirname(os.path.abspath(__file__))
API_DIR = os.path.dirname(HERE)

DAILY_LIMIT = 20         # 1日に受け付ける相談の数（月3,000リクエストを守るため。MEMO_ASK_DAILY で変える）
STALE_SECONDS = 180      # running のまま、これより古いものは止まったとみなす
RECENT_DAYS = 7          # 直近のダイジェスト
K_MEMOS = 8              # 関係しそうな過去のメモ
LIMITS = {"rules": 2000, "me": 6000, "themes": 6000, "digest": 6000, "today": 4000, "memo": 600}
OPTIONS = {"reasoning_effort": "low"}  # 普通の相談は速さを優先する（深い相談は high の予定）


class AskError(Exception):
    pass


# ---- 状態（data/asks/<ID>.json） ------------------------------------------------

def asks_dir(root):
    return os.path.join(root, "asks")


def job_path(root, qid):
    if not memofile.ME_ID.match(qid):
        raise AskError("ID が違う")
    return os.path.join(asks_dir(root), qid + ".json")


def read_job(root, qid):
    path = job_path(root, qid)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_job(root, job):
    d = asks_dir(root)
    if not os.path.isdir(d):
        os.makedirs(d, 0o700)
    path = job_path(root, job["id"])
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(job, f, ensure_ascii=False)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def is_stale(job, now):
    if job["status"] not in ("queued", "running"):
        return False
    started = datetime.fromisoformat(job.get("started") or job["created"])
    return (now - started).total_seconds() > STALE_SECONDS


def public(job, now):
    """PWA に返す形。止まったものは error として見せる（もう一度を押せる）。"""
    if job is None:
        return {"status": "none"}
    if is_stale(job, now):
        return {"status": "error", "error": "返事を作る途中で止まった"}
    out = {"status": job["status"]}
    if job["status"] == "done":
        out["reply"] = job["reply"]
    if job["status"] == "error":
        out["error"] = job.get("error", "")
    return out


def count_today(root, now):
    d = asks_dir(root)
    if not os.path.isdir(d):
        return 0
    today = memofile.day_key(now)
    n = 0
    for name in os.listdir(d):
        if name.endswith(".json"):
            with open(os.path.join(d, name), encoding="utf-8") as f:
                created = datetime.fromisoformat(json.load(f)["created"])
            if memofile.day_key(created) == today:
                n += 1
    return n


# ---- AI に渡す中身 ---------------------------------------------------------------

def _read(path, limit):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        text = f.read().strip()
    return text if len(text) <= limit else text[:limit] + "\n（以下略）"


def _memo_line(m):
    text = m["text"] if len(m["text"]) <= LIMITS["memo"] else m["text"][:LIMITS["memo"]] + "…"
    return "- [%s] %s %s" % (m["id"], m["at"].strftime("%m/%d %H:%M"), text)


def find_question(memos, qid):
    for m in memos:
        if m["id"] == qid:
            return m
    return None


def build(root, qid, now=None):
    """(system, user, 情報) を返す。情報は量の確認用（何件・何字）。"""
    now = now or datetime.now()
    memos = digest.load_memos(root)  # 本人のメモだけ（AI の返事は入れない。原則1）
    q = find_question(memos, qid)
    if q is None:
        raise AskError("問いのメモがサーバにまだ無い")
    if not q["text"].startswith("❓"):
        raise AskError("相談のメモ（❓）ではない")
    qday = memofile.day_key(q["at"])

    today = [m for m in memos if memofile.day_key(m["at"]) == qday and m["at"] <= q["at"] and m["id"] != qid]
    past = [m for m in memos if memofile.day_key(m["at"]) < qday]
    found = search.rank(q["text"], past, K_MEMOS)
    found.sort(key=lambda m: m["at"])

    digests = []
    for i in range(RECENT_DAYS, 0, -1):
        day = qday - timedelta(days=i)
        text = _read(os.path.join(root, "digest", day.isoformat() + ".md"), LIMITS["digest"])
        if text:
            digests.append(text)
    digest_text = "\n\n".join(digests)[: LIMITS["digest"]]

    parts = [
        ("答え方のルール（本人が承認したもの）", _read(os.path.join(root, "rules.md"), LIMITS["rules"])),
        ("自分像（本人が承認したもの）", _read(os.path.join(root, "me.md"), LIMITS["me"])),
        ("テーマ", _read(os.path.join(root, "themes.md"), LIMITS["themes"])),
        ("直近のダイジェスト（%d日）" % RECENT_DAYS, digest_text),
        ("関係しそうな過去のメモ", "\n".join(_memo_line(m) for m in found)),
        ("今日のメモ", "\n".join(_memo_line(m) for m in today)[: LIMITS["today"]]),
        ("相談", _memo_line(q)),
    ]
    user = "\n\n".join("# %s\n%s" % (h, t) for h, t in parts if t)
    with open(os.path.join(HERE, "prompts", "ask.md"), encoding="utf-8") as f:
        system = f.read().strip()
    info = {
        "chars": len(user),
        "found": [m["id"] for m in found],
        "today": len(today),
        "digest_days": len(digests),
        "has": [h for h, t in parts if t],
    }
    known = set(m["id"] for m in memos)
    return system, user, info, known


# ---- 受け付け・実行 --------------------------------------------------------------

def accept(root, qid, tz, now=None, retry=False, daily=None):
    """受け付ける。戻り値は (job, 新しく受け付けたか)。決まった返事があればそのまま返す。"""
    now = now or datetime.now()
    job = read_job(root, qid)
    if job is not None:
        redo = job["status"] == "error" or is_stale(job, now)
        if not (retry and redo):
            return job, False
    else:
        limit = daily if daily is not None else DAILY_LIMIT
        if count_today(root, now) >= limit:
            raise AskError("今日の相談は %d 回までです" % limit)
    memos = digest.load_memos(root)
    q = find_question(memos, qid)
    if q is None:
        raise AskError("問いのメモがサーバにまだ無い")
    if not q["text"].startswith("❓"):
        raise AskError("相談のメモ（❓）ではない")
    job = {"id": qid, "tz": tz, "status": "queued", "created": (job or {}).get("created") or now.isoformat(timespec="seconds")}
    if retry:
        job["retried"] = now.isoformat(timespec="seconds")
    write_job(root, job)
    return job, True


def run(root, qid, client, now=None):
    """返事を作って保存する。戻り値は job。"""
    now = now or datetime.now()
    job = read_job(root, qid)
    if job is None:
        raise AskError("受け付けていない")
    if job["status"] == "done":
        return job
    job["status"] = "running"
    job["started"] = now.isoformat(timespec="seconds")
    write_job(root, job)
    started = time.time()
    try:
        system, user, info, known = build(root, qid, now)
        text = client.chat(system, user, "ask %s" % qid, OPTIONS)
        if not text.strip():
            raise AskError("返事が空だった")
        ts = int(time.time() * 1000)
        reply = store.append_reply(root, {"ts": ts, "tz": job.get("tz", 540), "author": "ai", "re": qid,
                                          "text": text.strip()})
        cited = set(search_ids(text))
        job.update(
            status="done",
            reply={"id": reply["id"], "ts": ts, "author": "ai", "re": qid, "text": reply["text"]},
            unknown=sorted(cited - known),  # メモに無い ID（作り話の目印）
            seconds=round(time.time() - started, 1),
            chars=info["chars"],
        )
    except Exception as e:  # noqa: BLE001  中身（メモ・鍵）は書かない
        job.update(status="error", error=str(e) if isinstance(e, AskError) else "返事を作れなかった（%s）" % type(e).__name__)
    job["finished"] = datetime.now().isoformat(timespec="seconds")
    write_job(root, job)
    return job


def search_ids(text):
    import re

    return re.findall(r"[\[【]([ma]-\d{8}-\d{4}(?:-\d+)?)[\]】]", text)


def run_inline(root, qid):
    """受け付けた CGI の中で作る（MEMO_ASK_MODE=inline）。鍵が読めなければ error にする。"""
    try:
        client = make_client()[0]
    except Exception:  # noqa: BLE001
        job = read_job(root, qid)
        job.update(status="error", error="鍵が読めない", finished=datetime.now().isoformat(timespec="seconds"))
        write_job(root, job)
        return job
    return run(root, qid, client)


def mode(env):
    return "inline" if env.get("MEMO_ASK_MODE") == "inline" else "background"


def spawn(qid, root):
    """裏で `python3 -B -m memoserver.ask run <ID>` を動かす。CGI は待たずに返す。"""
    env = dict(os.environ, MEMO_COMPANION_DATA=root, PYTHONDONTWRITEBYTECODE="1")
    subprocess.Popen(
        [sys.executable, "-B", "-m", "memoserver.ask", "run", qid],
        cwd=API_DIR, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        close_fds=True, start_new_session=True,  # CGI が終わっても止まらないよう、別のまとまりにする
    )


def make_client():
    from . import ai

    home = data_dir()
    env = ai.load_secrets(os.path.join(home, "secrets.env"))
    return ai.Client(env, log_path=os.path.join(home, "requests.jsonl"), timeout=120, wait=10), env


def load_env():
    """secrets.env から、鍵以外の設定（MEMO_ASK_MODE / MEMO_ASK_DAILY）だけを読む。無ければ空。"""
    path = os.path.join(data_dir(), "secrets.env")
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("MEMO_ASK_") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def main(argv):
    if len(argv) < 1 or argv[0] not in ("show", "run", "pending") or (argv[0] != "pending" and len(argv) < 2):
        print("使い方: python3 -B -m memoserver.ask show|run <問いの ID> ／ pending")
        return 2
    root = data_dir()
    cmd = argv[0]
    try:
        if cmd == "show":
            system, user, info, _ = build(root, argv[1])
            print(user)
            print("\n---\n%d字 / 拾ったメモ %s / 今日のメモ %d件 / ダイジェスト %d日" % (
                info["chars"], ", ".join(info["found"]) or "なし", info["today"], info["digest_days"]))
            return 0
        try:
            client, _ = make_client()
        except Exception as e:  # noqa: BLE001  鍵が無い・読めない
            if cmd == "run" and read_job(root, argv[1]) is not None:
                job = read_job(root, argv[1])
                job.update(status="error", error="鍵が読めない", finished=datetime.now().isoformat(timespec="seconds"))
                write_job(root, job)
            print("鍵が読めない: %s" % e)
            return 1
        ids = [argv[1]] if cmd == "run" else []
        if cmd == "pending":
            now = datetime.now()
            d = asks_dir(root)
            for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                job = read_job(root, name[:-5]) if name.endswith(".json") else None
                if job and (job["status"] == "queued" or is_stale(job, now)):
                    ids.append(job["id"])
        for qid in ids:
            if cmd == "run" and read_job(root, qid) is None:
                accept(root, qid, 540)
            job = run(root, qid, client)
            print("%s: %s%s" % (qid, job["status"], "（%s）" % job.get("error") if job["status"] == "error" else
                                "（%s秒、%s字）" % (job.get("seconds"), job.get("chars"))))
        if not ids:
            print("作り直す相談はありません")
        print("今回のリクエスト: %d回" % client.calls)
        return 0
    except Exception as e:  # noqa: BLE001
        print("失敗: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
