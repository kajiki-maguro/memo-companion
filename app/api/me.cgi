#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 自分像の提案と承認。中身は memoserver/api.py の handle_me（ADR 0006）。
# 改行は LF、パーミッションは 755（ADR 0003）。
import json
import os
import sys
from urllib.parse import parse_qs

sys.dont_write_bytecode = True  # 公開フォルダに __pycache__ を作らない
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from memoserver import api  # noqa: E402


def main():
    method = os.environ.get("REQUEST_METHOD", "GET")
    token = os.environ.get("HTTP_X_MEMO_TOKEN", "")
    query = {k: v[0] for k, v in parse_qs(os.environ.get("QUERY_STRING", "")).items()}
    try:
        length = int(os.environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    if length > api.MAX_BODY:
        status, data = "413 Payload Too Large", {"error": "大きすぎる"}
    else:
        body = sys.stdin.buffer.read(length) if length > 0 else b""
        try:
            status, data = api.handle_me(method, token, query, body)
        except Exception:  # noqa: BLE001  中身（自分像の本文など）を返事やログに出さない
            status, data = "500 Internal Server Error", {"error": "サーバで失敗した"}
    if isinstance(data, str):
        out = data.encode("utf-8")
        ctype = b"text/markdown; charset=utf-8"
    else:
        out = json.dumps(data, ensure_ascii=False).encode("utf-8")
        ctype = b"application/json; charset=utf-8"
    sys.stdout.buffer.write(("Status: %s\r\n" % status).encode("ascii"))
    sys.stdout.buffer.write(b"Content-Type: " + ctype + b"\r\n")
    sys.stdout.buffer.write(b"Cache-Control: no-store\r\n\r\n")
    sys.stdout.buffer.write(out)


main()
