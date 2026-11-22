#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 手 b を消せるかの確認: 1行目を Python の場所に依存しない書き方にしても動くか
import os
import sys

body = "OK: /usr/bin/env python3 で動いた\n%s\n%s\nPATH=%s\n" % (sys.version, sys.executable, os.environ.get("PATH"))
sys.stdout.buffer.write(b"Content-Type: text/plain; charset=utf-8\r\n\r\n")
sys.stdout.buffer.write(body.encode("utf-8"))
