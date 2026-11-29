# -*- coding: utf-8 -*-
"""まとめ処理の1段目: 1日分のメモ → 日次ダイジェスト（data/digest/YYYY-MM-DD.md）。

プロンプトは手元の検証（experiments/abstraction、v2）と同じ prompts/digest.md を使う。
この段階では SSH から手で動かす（CGI の時間制限を測っていないため。ADR 0003）。

    cd ~/www/memo/api
    python3 -B -m memoserver.digest --dry-run          # 送らずに、作る日と量だけ見る
    python3 -B -m memoserver.digest --max 1            # まだ無い日のうち、古い日から1日分だけ作る
    python3 -B -m memoserver.digest --day 2026-11-06 --force   # その日を作り直す
    python3 -B -m memoserver.digest --root ~/memo-companion-try --max 1   # 別の置き場（ダミー人物など）

-B は公開フォルダに __pycache__ を作らないため（確認 S8）。

決まり:
- 本人のメモ（author: me）だけを渡す。AI の返事は渡さない（原則1）。
- 今日（4時区切り）の分は、まだ1日が終わっていないので作らない。
- 作成済みの日は呼び直さない（--force で作り直す）。--max で1回に送る数を抑える（月3,000リクエスト）。
"""
import argparse
import os
import re
import sys
from datetime import datetime

from . import memofile
from .store import data_dir

HERE = os.path.dirname(os.path.abspath(__file__))
PROMPT = os.path.join(HERE, "prompts", "digest.md")
WEEKDAY = "月火水木金土日"
REFLECTION = ("振り返り：", "まとめ：", "思い出し：")
_ID_FULLWIDTH = re.compile(r"【([ma]-\d{8}-\d{4}(?:-\d+)?)】")
_ID_CITED = re.compile(r"\[([ma]-\d{8}-\d{4}(?:-\d+)?)\]")


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def load_memos(root):
    """memos/*.md の本人のメモを、時刻順に。"""
    d = os.path.join(root, "memos")
    out = []
    if os.path.isdir(d):
        for name in sorted(os.listdir(d)):
            if name.endswith(".md"):
                out.extend(memofile.parse(_read(os.path.join(d, name))))
    out = [m for m in out if m["author"] == "me"]
    out.sort(key=lambda m: (m["at"], m["id"]))
    return out


def by_day(memos):
    days = {}
    for m in memos:
        days.setdefault(memofile.day_key(m["at"]), []).append(m)
    return days


def fmt_memo(m):
    text = m["text"]
    if text.startswith("❓"):
        tag = "（相談の問い）"
    elif text.startswith(REFLECTION):
        tag = "（振り返り）"
    else:
        tag = ""
    return "- [%s] %s %s%s" % (m["id"], m["at"].strftime("%m/%d %H:%M"), tag, text)


def user_message(day, items):
    head = "日付: %s（%s）\n\nメモ:\n" % (day.isoformat(), WEEKDAY[day.weekday()])
    return head + "\n".join(fmt_memo(m) for m in items)


def digest_path(root, day):
    return os.path.join(root, "digest", day.isoformat() + ".md")


def pending_days(root, days, today, force=False, only=None):
    """作る日（古い順）。今日の分と、作成済みの日（force でなければ）は除く。"""
    out = []
    for day in sorted(days):
        if only is not None and day != only:
            continue
        if day >= today:
            continue
        if not force and os.path.exists(digest_path(root, day)):
            continue
        out.append(day)
    return out


def unknown_ids(text, items):
    """ダイジェストが引いた ID のうち、その日のメモに無いもの（作り話の目印）。"""
    have = set(m["id"] for m in items)
    return sorted(set(_ID_CITED.findall(text)) - have)


def write_digest(root, day, text):
    d = os.path.join(root, "digest")
    if not os.path.isdir(d):
        os.makedirs(d, 0o700)
    path = digest_path(root, day)
    body = "# %s（%s）\n\n%s\n" % (day.isoformat(), WEEKDAY[day.weekday()], text.rstrip())
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    os.chmod(path, 0o600)
    return path


def run(root, client, today, max_days=1, force=False, only=None, dry_run=False, out=print):
    """戻り値は作った日の一覧。client は chat(system, user, label) を持つもの（dry_run なら None でよい）。"""
    days = by_day(load_memos(root))
    todo = pending_days(root, days, today, force, only)
    out("本人のメモ %d日分。まだダイジェストが無い日: %d日" % (len(days), len(todo)))
    if only is not None and only not in days:
        out("%s のメモがありません" % only.isoformat())
    todo_now = todo[:max_days]
    if dry_run:
        for day in todo_now:
            msg = user_message(day, days[day])
            out("  [dry-run] %s: メモ %d件 / %d字" % (day.isoformat(), len(days[day]), len(msg)))
        if len(todo) > len(todo_now):
            out("  ほかに %d日（--max で増やせる）" % (len(todo) - len(todo_now)))
        return []
    system = _read(PROMPT).strip()
    made = []
    for day in todo_now:
        items = days[day]
        text = client.chat(system, user_message(day, items), "digest %s" % day.isoformat())
        text = _ID_FULLWIDTH.sub(r"[\1]", text)  # 【m-…】 を [m-…] にそろえる（検証 v1 で見つかったゆれ）
        if not text:
            out("  %s: 返事が空だった（書かない）" % day.isoformat())
            continue
        write_digest(root, day, text)
        made.append(day)
        bad = unknown_ids(text, items)
        note = "" if not bad else "。その日に無い ID: %s" % ", ".join(bad)
        out("  %s: メモ %d件 → %d行%s" % (day.isoformat(), len(items), len(text.splitlines()), note))
    if len(todo) > len(made):
        out("残り %d日" % (len(todo) - len(made)))
    return made


def main(argv):
    ap = argparse.ArgumentParser(prog="python3 -B -m memoserver.digest", description="日次ダイジェストを作る")
    ap.add_argument("--root", help="データの置き場（既定: ~/memo-companion-data）")
    ap.add_argument("--secrets", help="secrets.env（既定: ~/memo-companion-data/secrets.env）")
    ap.add_argument("--day", help="この日だけ（YYYY-MM-DD）")
    ap.add_argument("--max", type=int, default=1, help="1回に作る日数の上限（既定: 1）")
    ap.add_argument("--force", action="store_true", help="作成済みの日も作り直す")
    ap.add_argument("--dry-run", action="store_true", help="AI Engine に送らず、作る日と量だけ表示する")
    args = ap.parse_args(argv)

    home_data = data_dir()
    root = os.path.expanduser(args.root) if args.root else home_data
    only = datetime.strptime(args.day, "%Y-%m-%d").date() if args.day else None
    today = memofile.day_key(datetime.now())

    client = None
    if not args.dry_run:
        from . import ai

        secrets_path = os.path.expanduser(args.secrets) if args.secrets else os.path.join(home_data, "secrets.env")
        try:
            client = ai.Client(ai.load_secrets(secrets_path), log_path=os.path.join(home_data, "requests.jsonl"))
        except (OSError, ai.AiError) as e:
            print("鍵が読めない: %s" % e)
            return 1
    try:
        run(root, client, today, max(args.max, 0), args.force, only, args.dry_run)
    except Exception as e:  # noqa: BLE001  鍵やメモの本文を出さない
        print("失敗: %s" % e)
        return 1
    finally:
        if client is not None:
            print("今回のリクエスト: %d回" % client.calls)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
