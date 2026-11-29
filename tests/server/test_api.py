# -*- coding: utf-8 -*-
"""サーバ側（app/api/memoserver）のテスト。標準ライブラリだけ。

    python -m unittest discover -s tests/server -p "test_*.py"     （npm run test:server）

サーバは Python 3.8。手元の Python が新しくても、3.8 にない書き方をしないこと（ADR 0003）。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "app", "api"))

from memoserver import api, memofile, tokens  # noqa: E402

JST = timezone(timedelta(hours=9))


def ts(y, mo, d, h, mi):
    return int(datetime(y, mo, d, h, mi, tzinfo=JST).timestamp() * 1000)


def memo(id_, when, text, **kw):
    m = {"id": id_, "ts": when, "tz": 540, "author": "me", "text": text}
    m.update(kw)
    return m


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.token = tokens.add(self.root, "テスト端末")

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, memos, token=None):
        body = json.dumps({"memos": memos}).encode("utf-8")
        return api.handle("POST", self.token if token is None else token, body, self.root)

    def read(self, month):
        with open(os.path.join(self.root, "memos", month + ".md"), encoding="utf-8", newline="") as f:
            return f.read()

    def test_追記した形は_format_js_の書き出しと同じ(self):
        status, data = self.post([
            memo("m-20261107-0854", ts(2026, 11, 7, 8, 54), "疲れてて朝ごはん抜いた"),
            memo("m-20261107-0854-2", ts(2026, 11, 7, 8, 54), "続き", cont="m-20261107-0854"),
        ])
        self.assertEqual(status, "200 OK")
        self.assertEqual(data["saved"], ["m-20261107-0854", "m-20261107-0854-2"])
        self.assertEqual(
            self.read("2026-11"),
            "# メモ 2026-11\n\n"
            "### 2026-11-07 08:54 | m-20261107-0854 | me\n疲れてて朝ごはん抜いた\n\n"
            "### 2026-11-07 08:54 | m-20261107-0854-2 | me | cont: m-20261107-0854\n続き\n",
        )

    def test_あとから送った分は同じファイルの末尾に足す(self):
        self.post([memo("m-20261107-0854", ts(2026, 11, 7, 8, 54), "一つめ")])
        self.post([memo("m-20261107-2130", ts(2026, 11, 7, 21, 30), "❓二つめ\n\nどうしたら？")])
        self.assertTrue(self.read("2026-11").endswith(
            "一つめ\n\n### 2026-11-07 21:30 | m-20261107-2130 | me\n❓二つめ\n\nどうしたら？\n"))

    def test_送り直しても二重にならない(self):
        m = memo("m-20261107-0854", ts(2026, 11, 7, 8, 54), "一つめ")
        self.post([m])
        status, data = self.post([m, m])
        self.assertEqual((data["saved"], data["already"]), ([], ["m-20261107-0854", "m-20261107-0854"]))
        self.assertEqual(self.read("2026-11").count("m-20261107-0854"), 1)

    def test_月は端末の暦で分ける(self):
        # 日本の 12/1 01:00 は UTC では 11/30。端末の時差で 12月のファイルに入る
        self.post([memo("m-20261201-0100", ts(2026, 12, 1, 1, 0), "月の初め")])
        self.assertIn("### 2026-12-01 01:00 | m-20261201-0100 | me", self.read("2026-12"))

    def test_見出しに見える行は逃がす(self):
        self.post([memo("m-20261107-0854", ts(2026, 11, 7, 8, 54), "### 見出しに見える行\n# これも")])
        self.assertIn("\\### 見出しに見える行\n\\# これも\n", self.read("2026-11"))

    def test_AI_の返事や形の違うメモは受け取らない(self):
        bad = [
            dict(memo("a-20261107-0854", ts(2026, 11, 7, 8, 54), "AI"), author="ai"),
            memo("m-x", ts(2026, 11, 7, 8, 54), "id が違う"),
            memo("m-20261107-0855", ts(2026, 11, 7, 8, 55), "   "),
            dict(memo("m-20261107-0856", ts(2026, 11, 7, 8, 56), "tz なし"), tz=None),
            "文字列",
        ]
        status, data = self.post(bad)
        self.assertEqual(status, "200 OK")
        self.assertEqual(data["saved"], [])
        self.assertEqual(len(data["rejected"]), 5)
        self.assertFalse(os.path.exists(os.path.join(self.root, "memos", "2026-11.md")))

    def test_ログイン(self):
        self.assertEqual(self.post([], token="違う")[0], "401 Unauthorized")
        self.assertEqual(self.post([], token="")[0], "401 Unauthorized")
        self.assertEqual(api.handle("DELETE", self.token, b"", self.root)[0], "405 Method Not Allowed")
        self.assertEqual(api.handle("GET", self.token, b"", self.root)[1]["memos"], [])
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(api.handle("POST", "x", b"{}", empty)[0], "403 Forbidden")

    def test_他端末の本人のメモを返し_AIの返事は返さない(self):
        self.post([
            memo("m-20261107-0854", ts(2026, 11, 7, 8, 54), "スマホで書いた"),
            memo("m-20261107-2130", ts(2026, 11, 7, 21, 30), "続き", cont="m-20261107-0854"),
        ])
        from memoserver import store
        store.append_reply(self.root, {
            "ts": ts(2026, 11, 7, 21, 31), "tz": 540, "author": "ai",
            "re": "m-20261107-2130", "text": "返事は返さない",
        })
        status, data = api.handle("GET", self.token, b"", self.root, {})
        self.assertEqual(status, "200 OK")
        self.assertEqual([m["id"] for m in data["memos"]], ["m-20261107-0854", "m-20261107-2130"])
        self.assertEqual(data["memos"][0]["text"], "スマホで書いた")
        self.assertEqual(data["memos"][1]["cont"], "m-20261107-0854")
        self.assertNotIn("next", data)
        self.assertTrue(all(m["author"] == "me" for m in data["memos"]))

        status, page = api.handle("GET", self.token, b"", self.root, {"since": "2026-11-07 08:54", "after": "m-20261107-0854"})
        self.assertEqual([m["id"] for m in page["memos"]], ["m-20261107-2130"])
        self.assertEqual(api.handle("GET", self.token, b"", self.root, {"since": "昨日"})[0], "400 Bad Request")
        self.assertEqual(api.handle("GET", self.token, b"", self.root, {"after": "違う"})[0], "400 Bad Request")
        self.assertEqual(api.handle("GET", "違う", b"", self.root, {})[0], "401 Unauthorized")

        api.PAGE = 1
        try:
            status, first = api.handle("GET", self.token, b"", self.root, {})
            self.assertEqual(first["memos"][0]["id"], "m-20261107-0854")
            self.assertEqual(first["next"], {"at": "2026-11-07 08:54", "id": "m-20261107-0854"})
            nxt = first["next"]
            status, second = api.handle("GET", self.token, b"", self.root, {"since": nxt["at"], "after": nxt["id"]})
            self.assertEqual(second["memos"][0]["id"], "m-20261107-2130")
            self.assertNotIn("next", second)
        finally:
            api.PAGE = 500

    def test_GETのCGIも本人のメモだけを返す(self):
        self.post([memo("m-20261107-0854", ts(2026, 11, 7, 8, 54), "CGI から読む")])
        env = dict(os.environ, REQUEST_METHOD="GET", CONTENT_LENGTH="0", QUERY_STRING="",
                   HTTP_X_MEMO_TOKEN=self.token, MEMO_COMPANION_DATA=self.root, PYTHONDONTWRITEBYTECODE="1")
        out = subprocess.run([sys.executable, os.path.join(ROOT, "app", "api", "memos.cgi")],
                             input=b"", env=env, stdout=subprocess.PIPE, check=True).stdout
        head, _, payload = out.partition(b"\r\n\r\n")
        self.assertIn(b"Status: 200 OK", head)
        self.assertEqual(json.loads(payload.decode("utf-8"))["memos"][0]["text"], "CGI から読む")

    def test_壊れた本文(self):
        self.assertEqual(api.handle("POST", self.token, b"{", self.root)[0], "400 Bad Request")
        self.assertEqual(api.handle("POST", self.token, b'{"memos": 1}', self.root)[0], "400 Bad Request")

    def test_端末の一覧と取り消し(self):
        other = tokens.add(self.root, "借りたiPhone")
        self.assertEqual([d[0] for d in tokens.devices(self.root)], ["テスト端末", "借りたiPhone"])
        self.assertTrue(tokens.is_valid(self.root, other))
        self.assertEqual(tokens.revoke(self.root, "借りたiPhone"), 1)
        self.assertFalse(tokens.is_valid(self.root, other))  # 取り消した端末では入れない
        self.assertTrue(tokens.is_valid(self.root, self.token))  # ほかの端末は残る
        self.assertEqual(tokens.revoke(self.root, "無い端末"), 0)
        self.assertEqual(self.post([memo("m-20261107-0854", ts(2026, 11, 7, 8, 54), "x")], token=other)[0],
                         "401 Unauthorized")

    def test_トークンはハッシュだけを書く(self):
        with open(os.path.join(self.root, "tokens.txt"), encoding="utf-8") as f:
            self.assertNotIn(self.token, f.read())

    def test_CGI_の入口から保存できる(self):
        body = json.dumps({"memos": [memo("m-20261107-0854", ts(2026, 11, 7, 8, 54), "CGI から")]}).encode("utf-8")
        env = dict(os.environ, REQUEST_METHOD="POST", CONTENT_LENGTH=str(len(body)),
                   HTTP_X_MEMO_TOKEN=self.token, MEMO_COMPANION_DATA=self.root, PYTHONDONTWRITEBYTECODE="1")
        out = subprocess.run([sys.executable, os.path.join(ROOT, "app", "api", "memos.cgi")],
                             input=body, env=env, stdout=subprocess.PIPE, check=True).stdout
        head, _, payload = out.partition(b"\r\n\r\n")
        self.assertIn(b"Status: 200 OK", head)
        self.assertIn(b"Content-Type: application/json", head)
        self.assertEqual(json.loads(payload.decode("utf-8"))["saved"], ["m-20261107-0854"])
        self.assertIn("CGI から", self.read("2026-11"))

    def test_ids_in(self):
        md = "# メモ 2026-11\n\n### 2026-11-07 08:54 | m-20261107-0854 | me\nx\n\n### 2026-11-07 08:55 | a-20261107-0855 | ai | re: m-20261107-0854\ny\n"
        self.assertEqual(memofile.ids_in(md), {"m-20261107-0854", "a-20261107-0855"})


if __name__ == "__main__":
    unittest.main()
