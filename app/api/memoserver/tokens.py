# -*- coding: utf-8 -*-
"""端末ごとのログイン（長期トークン）。原則8「ログインは端末ごとに取り消せる長期トークン」。

tokens.txt には、トークンそのものではなく SHA-256 のハッシュを書く（ファイルが漏れても使えない）。
1行1端末: `ハッシュ<TAB>端末の名前<TAB>作った日時`。取り消すときは、その行を消す。

QR での導入ができるまでは、SSH で次を実行して作る（表示された URL をスマホで開く）:

    cd ~/www/memo/api && python3 -B -m memoserver.tokens add "わたしのiPhone" https://example.sakura.ne.jp/memo/pwa/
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


def main(argv):
    if len(argv) < 2 or argv[0] != "add":
        print("使い方: python3 -m memoserver.tokens add 端末の名前 [PWA の URL]")
        return 2
    token = add(data_dir(), argv[1])
    if len(argv) >= 3:
        print("この URL をスマホで開く（1回開けば覚える。人に見せない）:")
        print("%s#token=%s" % (argv[2].rstrip("/") + "/", token))
    else:
        print("トークン（人に見せない）: %s" % token)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
