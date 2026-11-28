# -*- coding: utf-8 -*-
"""まとめ処理の2段目・3段目: 日次ダイジェスト → テーマ（data/themes.md）→ 自分像の提案（data/proposals/）。

プロンプトは手元の検証（experiments/abstraction、v2）と同じ prompts/themes.md と prompts/me.md。
ダイジェストと同じく、この段階では SSH から手で動かす（CGI の時間制限を測っていないため）。

    cd ~/www/memo/api
    python3 -B -m memoserver.reflect --dry-run        # 送らずに、使うダイジェストの日数と量だけ見る
    python3 -B -m memoserver.reflect themes           # テーマを作る（1リクエスト）
    python3 -B -m memoserver.reflect propose          # 自分像の提案を作る（1リクエスト）。前の待ちの提案は置き換え
    python3 -B -m memoserver.reflect all              # 両方（2リクエスト）

決まり:
- 渡すのは日次ダイジェストだけ（ダイジェストには本人のメモしか入っていない。原則1）。
- 既定では直近28日分のダイジェストを使う（--days で変える）。
- 2回目からの提案には、承認済みの自分像と、却下した案を添えて、同じことを出さないよう頼む（ADR 0006）。
"""
import argparse
import os
import re
import sys
from datetime import datetime, timedelta

from . import digest, memofile, selfimage
from .store import data_dir

HERE = os.path.dirname(os.path.abspath(__file__))
_DIGEST_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})\.md$")
_ID_FULLWIDTH = re.compile(r"【([ma]-\d{8}-\d{4}(?:-\d+)?)】")


def prompt(name):
    with open(os.path.join(HERE, "prompts", name + ".md"), encoding="utf-8") as f:
        return f.read().strip()


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def digest_files(root, today, days):
    """直近 days 日（今日を含まない）のダイジェストのパス（古い順）。"""
    d = os.path.join(root, "digest")
    if not os.path.isdir(d):
        return []
    since = today - timedelta(days=days)
    out = []
    for name in sorted(os.listdir(d)):
        m = _DIGEST_NAME.match(name)
        if m and since <= datetime.strptime(m.group(1), "%Y-%m-%d").date() < today:
            out.append(os.path.join(d, name))
    return out


def read_digests(paths):
    text = "\n\n".join(_read(p).strip() for p in paths)
    return _ID_FULLWIDTH.sub(r"[\1]", text)


def themes_path(root):
    return os.path.join(root, "themes.md")


def propose_message(themes, digests, approved, rejected):
    """自分像の提案に渡す本文。1回目（承認済みも却下も無い）は検証 v2 と同じ形。"""
    user = "テーマ:\n\n" + themes + "\n\n日次ダイジェスト:\n\n" + digests
    if approved:
        user += (
            "\n\n承認済みの自分像（本人が確かめたもの。同じことは書かない。"
            "変わったと読み取れるときだけ、どこが変わったかが分かるように書く）:\n\n" + approved
        )
    if rejected:
        user += "\n\n本人が却下した案（同じ内容は出さない）:\n\n" + "\n".join("- " + t.split("\n")[0] for t in rejected)
    return user


def _write(path, text):
    selfimage._write(path, text.rstrip() + "\n")


def run(root, client, today, stage, days=28, dry_run=False, now=None, out=print):
    paths = digest_files(root, today, days)
    if not paths:
        out("ダイジェストがありません（直近%d日）。先に memoserver.digest を動かしてください" % days)
        return None
    digests = read_digests(paths)
    out("ダイジェスト %d日分（%s〜%s）/ %d字" % (
        len(paths), os.path.basename(paths[0])[:-3], os.path.basename(paths[-1])[:-3], len(digests)))
    if dry_run:
        return None

    result = None
    if stage in ("themes", "all"):
        text = client.chat(prompt("themes"), "日次ダイジェスト:\n\n" + digests, "themes")
        if not text:
            out("テーマ: 返事が空だった（書かない）")
            return None
        _write(themes_path(root), text)
        out("テーマ: %s に書いた" % themes_path(root))
        result = text

    if stage in ("propose", "all"):
        if not os.path.exists(themes_path(root)):
            out("先に themes を動かしてください")
            return None
        approved = selfimage._read(selfimage.me_path(root)) if os.path.exists(selfimage.me_path(root)) else ""
        user = propose_message(_read(themes_path(root)).strip(), digests, approved.strip(),
                               selfimage.rejected_texts(root))
        text = client.chat(prompt("me"), user, "propose")
        if not text:
            out("自分像の提案: 返事が空だった（作らない）")
            return None
        known = set(m["id"] for m in digest.load_memos(root))
        cards = selfimage.new_batch(root, _ID_FULLWIDTH.sub(r"[\1]", text), known, now=now,
                                    source={"digest_days": [os.path.basename(p)[:-3] for p in paths]})
        bad = sorted(set(i for c in cards for i in c["unknown"]))
        out("自分像の提案: %d件%s" % (len(cards), "" if not bad else "。メモに無い ID: " + ", ".join(bad)))
        if not cards:
            out("  （カードに分けられなかった。返事の見出しが「## 価値観」などになっているか確かめる）")
        result = cards
    return result


def main(argv):
    ap = argparse.ArgumentParser(prog="python3 -B -m memoserver.reflect", description="テーマと自分像の提案を作る")
    ap.add_argument("stage", nargs="?", choices=["themes", "propose", "all"], default="all")
    ap.add_argument("--root", help="データの置き場（既定: ~/memo-companion-data）")
    ap.add_argument("--secrets", help="secrets.env（既定: ~/memo-companion-data/secrets.env）")
    ap.add_argument("--days", type=int, default=28, help="使うダイジェストの日数（既定: 28）")
    ap.add_argument("--dry-run", action="store_true", help="AI Engine に送らず、使う量だけ表示する")
    args = ap.parse_args(argv)

    home_data = data_dir()
    root = os.path.expanduser(args.root) if args.root else home_data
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
        run(root, client, today, args.stage, args.days, args.dry_run)
    except Exception as e:  # noqa: BLE001
        print("失敗: %s" % e)
        return 1
    finally:
        if client is not None:
            print("今回のリクエスト: %d回" % client.calls)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
