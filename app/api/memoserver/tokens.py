# -*- coding: utf-8 -*-
"""端末ごとのログイン（長期トークン）。原則8「ログインは端末ごとに取り消せる長期トークン」。

tokens.txt には、トークンそのものではなく SHA-256 のハッシュを書く（ファイルが漏れても使えない）。
1行1端末: `ハッシュ<TAB>端末の名前<TAB>作った日時`。取り消すときは、その行を消す。

最初の端末は、SSH で次を実行して作る。画面に QR が出るので、スマホのカメラで読む（読めなければ下の URL を開く）:

    cd ~/www/memo/api && python3 -B -m memoserver.tokens add "わたしのiPhone" https://example.sakura.ne.jp/memo/pwa/

- `--no-qr`: QR を描かない（手元のツール tools/sakura.py は自分で QR を作るので付ける）。
- `--qr-compact`: 小さく描く（文字 ▀ ▄ を使うので、端末によっては読めない）。
"""
import hashlib
import hmac
import os
import secrets
import sys
from datetime import datetime

from .store import data_dir

FILE = "tokens.txt"


def _hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _path(root):
    return os.path.join(root, FILE)


def has_any(root):
    return os.path.exists(_path(root))


def is_valid(root, token):
    if not token or not has_any(root):
        return False
    want = _hash(token)
    ok = False
    with open(_path(root), encoding="utf-8") as f:
        for line in f:
            h = line.split("\t", 1)[0].strip()
            if h and hmac.compare_digest(h, want):
                ok = True  # 途中で抜けない（時間の差で当たりを推測されないように）
    return ok


def add(root, label):
    if not os.path.isdir(root):
        os.makedirs(root, 0o700)
    token = secrets.token_urlsafe(32)
    label = label.replace("\t", " ").replace("\n", " ")
    with open(_path(root), "a", encoding="utf-8", newline="\n") as f:
        f.write("%s\t%s\t%s\n" % (_hash(token), label, datetime.now().isoformat(timespec="seconds")))
    os.chmod(_path(root), 0o600)
    return token


def devices(root):
    """登録してある端末の一覧 [(名前, 作った日時)]。ハッシュは返さない。"""
    if not has_any(root):
        return []
    out = []
    with open(_path(root), encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2 and parts[0].strip():
                out.append((parts[1], parts[2] if len(parts) > 2 else ""))
    return out


def revoke(root, label):
    """その名前の端末のログインを取り消す（行を消す）。戻り値は消した数。"""
    if not has_any(root):
        return 0
    with open(_path(root), encoding="utf-8") as f:
        lines = f.readlines()
    keep = [l for l in lines if not (len(l.split("\t")) >= 2 and l.split("\t")[1] == label)]
    removed = len(lines) - len(keep)
    if removed:
        tmp = _path(root) + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(keep)
        os.chmod(tmp, 0o600)
        os.replace(tmp, _path(root))
    return removed


USAGE = ("使い方: python3 -B -m memoserver.tokens add 端末の名前 [PWA の URL]\n"
         "        python3 -B -m memoserver.tokens list\n"
         "        python3 -B -m memoserver.tokens revoke 端末の名前")


def main(argv):
    show_qr = "--no-qr" not in argv
    compact = "--qr-compact" in argv
    argv = [a for a in argv if a not in ("--no-qr", "--qr-compact")]
    if argv[:1] == ["list"]:
        items = devices(data_dir())
        for label, at in items:
            print("%s\t%s" % (label, at))
        print("端末 %d 台" % len(items))
        return 0
    if argv[:1] == ["revoke"] and len(argv) >= 2:
        n = revoke(data_dir(), argv[1])
        print("「%s」のログインを %d 件取り消しました" % (argv[1], n))
        return 0 if n else 1
    if len(argv) < 2 or argv[0] != "add":
        print(USAGE)
        return 2
    token = add(data_dir(), argv[1])
    if len(argv) >= 3:
        url = "%s#token=%s" % (argv[2].rstrip("/") + "/", token)
        if show_qr:
            from . import qr
            print("スマホのカメラでこの QR を読む（1回開けば覚える。人に見せない。読んだら画面を消してよい）。")
            print("QR が画面に収まらないときは、ターミナルの窓を大きくするか、文字を小さく（Ctrl と -）してから読む:")
            print(qr.render(qr.make(url), compact=compact))
            print("読めないときは、この URL をスマホで開く:")
        else:
            print("この URL をスマホで開く（1回開けば覚える。人に見せない）:")
        print(url)
    else:
        print("トークン（人に見せない）: %s" % token)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
