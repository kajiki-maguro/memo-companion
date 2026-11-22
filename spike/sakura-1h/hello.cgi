#!/usr/local/bin/python3
# -*- coding: utf-8 -*-
# 確認 #2 #5 #6: Python CGI が動くか、sqlite3 が使えるか、公開フォルダの外に書けるか
# 1行目のパスは probe.cgi の結果に合わせる。改行は LF、パーミッションは 755（または 705）。
import os
import pwd
import sys
import time

lines = []


def out(s):
    lines.append(str(s))


out("== python ==")
out(sys.version)
out(sys.executable)

out("")
out("== ssl ==")
try:
    import ssl

    out(ssl.OPENSSL_VERSION)
except Exception as e:  # noqa: BLE001
    out("ssl が使えない: %r" % (e,))

home = pwd.getpwuid(os.getuid()).pw_dir
data_dir = os.path.join(home, "memo-companion-data")

out("")
out("== 公開フォルダの外に書く (#6) ==")
try:
    if not os.path.isdir(data_dir):
        os.makedirs(data_dir, 0o700)
    path = os.path.join(data_dir, "spike-write-test.txt")
    with open(path, "a", encoding="utf-8") as f:
        f.write("書けた %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
    out("OK: " + path)
except Exception as e:  # noqa: BLE001
    out("NG: %r" % (e,))

out("")
out("== sqlite3 (#5) ==")
try:
    import sqlite3

    db = sqlite3.connect(os.path.join(data_dir, "spike.sqlite3"))
    db.execute("create table if not exists t (at text, note text)")
    db.execute("insert into t values (?, ?)", (time.strftime("%H:%M:%S"), "日本語"))
    db.commit()
    n = db.execute("select count(*) from t").fetchone()[0]
    db.close()
    out("OK: sqlite %s / 行数 %d" % (sqlite3.sqlite_version, n))
except Exception as e:  # noqa: BLE001
    out("NG: %r" % (e,))

body = ("\n".join(lines) + "\n").encode("utf-8")
sys.stdout.buffer.write(b"Content-Type: text/plain; charset=utf-8\r\n\r\n")
sys.stdout.buffer.write(body)
