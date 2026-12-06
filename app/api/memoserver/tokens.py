# -*- coding: utf-8 -*-
"""端末ごとのログイン（長期トークン）。原則8「ログインは端末ごとに取り消せる長期トークン」。

パスワードの画面はない。QR に入っているトークンを持っていることが、その端末としての認証である（ADR 0001）。
一人が自分のサーバを一つ置く。トークンは端末の区別だけで、人の区別はない。

tokens.txt には、トークンそのものではなく SHA-256 のハッシュを書く（ファイルが漏れても使えない）。
1行1端末: `ハッシュ<TAB>端末の名前<TAB>作った日時`。取り消すときは、その行を消す。

最初の端末は、SSH で次を実行して作る。端末の名前は英数字（と空白・`-` `_` `.`）だけにする
（SSH の画面からの日本語は、文字コードの設定によって通らないことがあったため）:

    cd ~/www/memo/api && python3 -B -m memoserver.tokens add "my-iphone" https://example.sakura.ne.jp/memo/pwa/

出てきた `…/pwa/qr.html#token=…` をパソコンのブラウザで開くと、QR が出るので、スマホのカメラで読む。
トークンは `#` の後ろにあるので、サーバには送られない（qr.html はブラウザの中で QR を描くだけ）。
SSH の画面に QR を描く方式は、端末の大きさ・フォント・色の扱いで読めないことがあったのでやめた（2026-12-06）。

`--no-qr` を付けると、スマホで直接開く URL（`…/pwa/#token=…`）を出す（tools/sakura.py は手元で QR を作るので付ける）。
"""
import hashlib
import hmac
import os
import re
import secrets
import sys
from datetime import datetime

from .store import data_dir

FILE = "tokens.txt"
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}\Z")  # 新しく作る端末の名前（取り消しは前の名前も受け付ける）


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


USAGE = ("使い方: python3 -B -m memoserver.tokens add 端末の名前 [PWA の URL] [--no-qr]\n"
         "        python3 -B -m memoserver.tokens list\n"
         "        python3 -B -m memoserver.tokens revoke 端末の名前\n"
         "端末の名前は英数字（と空白・- _ .）で40文字まで。例: my-iphone")


def main(argv):
    direct = "--no-qr" in argv
    argv = [a for a in argv if a != "--no-qr"]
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
    if not LABEL.match(argv[1]):
        print("端末の名前は英数字（と空白・- _ .）で40文字までにしてください。例: my-iphone")
        return 2
    token = add(data_dir(), argv[1])
    if len(argv) >= 3:
        base = argv[2].rstrip("/") + "/"
        if direct:
            print("この URL をスマホで開く（1回開けば覚える。人に見せない）:")
            print("%s#token=%s" % (base, token))
        else:
            print("この URL をパソコンのブラウザで開くと、QR が出ます。スマホのカメラで読んでください（人に見せない）:")
            print("%sqr.html#token=%s" % (base, token))
    else:
        print("トークン（人に見せない）: %s" % token)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
