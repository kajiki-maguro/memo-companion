#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 救済策アの確認用: zip にはわざとパーミッション 644 で入れる。
# fix.php を開いたあとにこのファイルが開ければ、PHP からパーミッションを直せる。
import sys

sys.stdout.buffer.write(b"Content-Type: text/plain; charset=utf-8\r\n\r\n")
sys.stdout.buffer.write("OK: fix.php でパーミッションを直したあとに動いた\n".encode("utf-8"))
