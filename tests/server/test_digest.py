# -*- coding: utf-8 -*-
"""まとめ処理の1段目（memoserver.digest）と、メモの読み込み（memofile.parse）のテスト。

AI Engine には送らない（偽の client を使う）。Python 3.8 にない書き方をしないこと。
"""
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "app", "api"))

from memoserver import api, digest, memofile, tokens  # noqa: E402

JST = timezone(timedelta(hours=9))
PERSONA = os.path.join(ROOT, "samples", "dummy-persona", "memos")


def ts(y, mo, d, h, mi):
    return int(datetime(y, mo, d, h, mi, tzinfo=JST).timestamp() * 1000)


class FakeClient:
    def __init__(self, reply="- 朝ごはんを抜いた [m-20261107-0854]"):
        self.reply = reply
        self.sent = []
        self.calls = 0

    def chat(self, system, user, label):
        self.calls += 1
        self.sent.append((system, user, label))
        return self.reply


class ParseTest(unittest.TestCase):
    def test_サーバが書いた形をそのまま読める(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        token = tokens.add(tmp.name, "t")
        memos = [
            {"id": "m-20261107-0854", "ts": ts(2026, 11, 7, 8, 54), "tz": 540, "author": "me",
             "text": "## 見出しに見える行\n2行目"},
            {"id": "m-20261107-0854-2", "ts": ts(2026, 11, 7, 8, 54), "tz": 540, "author": "me",
             "text": "続き", "cont": "m-20261107-0854"},
        ]
        api.handle("POST", token, json.dumps({"memos": memos}).encode("utf-8"), tmp.name)
        got = digest.load_memos(tmp.name)
        self.assertEqual([m["id"] for m in got], ["m-20261107-0854", "m-20261107-0854-2"])
        self.assertEqual(got[0]["text"], "## 見出しに見える行\n2行目")  # 逃がした \ を戻す
        self.assertEqual(got[1]["cont"], "m-20261107-0854")
        self.assertEqual(got[0]["at"], datetime(2026, 11, 7, 8, 54))

    def test_ダミー人物のメモを読める_コメントとAIの返事を除く(self):
        files = sorted(os.listdir(PERSONA))
        all_ = []
        for name in files:
            with open(os.path.join(PERSONA, name), encoding="utf-8") as f:
                all_.extend(memofile.parse(f.read()))
        me = [m for m in all_ if m["author"] == "me"]
        ai = [m for m in all_ if m["author"] == "ai"]
        self.assertEqual(len(me), 85)  # samples/dummy-persona/README の件数
        self.assertEqual(len(ai), 2)
        self.assertTrue(all(m["re"] for m in ai))
        self.assertFalse(any("仮の形式" in m["text"] for m in all_))

    def test_4時より前は前日の分(self):
        self.assertEqual(memofile.day_key(datetime(2026, 11, 8, 3, 59)), date(2026, 11, 7))
        self.assertEqual(memofile.day_key(datetime(2026, 11, 8, 4, 0)), date(2026, 11, 8))


class DigestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "memos"))
        self.write_memos(
            "# メモ 2026-11\n\n"
            "### 2026-11-06 21:00 | m-20261106-2100 | me\n説明会に行く予定\n\n"
            "### 2026-11-07 08:54 | m-20261107-0854 | me\n疲れてて朝ごはん抜いた\n\n"
            "### 2026-11-07 09:00 | a-20261107-0900 | ai | re: m-20261107-0854\nAI の返事\n\n"
            "### 2026-11-08 02:10 | m-20261108-0210 | me\n❓眠れない\n\n"
            "### 2026-11-08 09:00 | m-20261108-0900 | me\n今日のメモ\n"
        )
        self.out = []

    def tearDown(self):
        self.tmp.cleanup()

    def write_memos(self, text):
        with open(os.path.join(self.root, "memos", "2026-11.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def run_digest(self, client, **kw):
        kw.setdefault("today", date(2026, 11, 8))
        return digest.run(self.root, client, out=self.out.append, **kw)

    def test_古い日から1日分だけ作り_今日の分は作らない(self):
        c = FakeClient("- 説明会に行く予定（予定） [m-20261106-2100]")
        made = self.run_digest(c)
        self.assertEqual(made, [date(2026, 11, 6)])
        made = self.run_digest(c, max_days=5)
        self.assertEqual(made, [date(2026, 11, 7)])  # 11/08 は今日なので作らない
        self.assertEqual(c.calls, 2)

    def test_AIの返事は渡さず_4時前のメモは前日に入る(self):
        c = FakeClient()
        self.run_digest(c, only=date(2026, 11, 7))
        system, user, label = c.sent[0]
        self.assertIn("あなたは、ある人の1日分のメモを要約する係です", system)
        self.assertTrue(user.startswith("日付: 2026-11-07（土）"))
        self.assertIn("- [m-20261107-0854] 11/07 08:54 疲れてて朝ごはん抜いた", user)
        self.assertIn("- [m-20261108-0210] 11/08 02:10 （相談の問い）❓眠れない", user)
        self.assertNotIn("AI の返事", user)
        self.assertEqual(label, "digest 2026-11-07")

    def test_書き出す形と_作成済みはとばす(self):
        c = FakeClient("- 朝ごはんを抜いた 【m-20261107-0854】 [m-20261199-0000]")
        self.run_digest(c, only=date(2026, 11, 7))
        path = os.path.join(self.root, "digest", "2026-11-07.md")
        with open(path, encoding="utf-8", newline="") as f:
            self.assertEqual(f.read(), "# 2026-11-07（土）\n\n- 朝ごはんを抜いた [m-20261107-0854] [m-20261199-0000]\n")
        self.assertTrue(any("その日に無い ID: m-20261199-0000" in line for line in self.out))
        self.assertEqual(self.run_digest(c, only=date(2026, 11, 7)), [])
        self.assertEqual(c.calls, 1)
        self.assertEqual(self.run_digest(c, only=date(2026, 11, 7), force=True), [date(2026, 11, 7)])
        if os.name == "posix":
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_dry_run_は送らない(self):
        made = self.run_digest(None, dry_run=True, max_days=5)
        self.assertEqual(made, [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "digest")))
        self.assertTrue(any("[dry-run] 2026-11-06" in line for line in self.out))

    def test_空の返事は書かない(self):
        self.assertEqual(self.run_digest(FakeClient("")), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "digest", "2026-11-06.md")))


class PackagingTest(unittest.TestCase):
    def test_プロンプトは検証と同じ(self):
        with open(digest.PROMPT, encoding="utf-8") as f:
            app = f.read()
        with open(os.path.join(ROOT, "experiments", "abstraction", "prompts", "digest.md"), encoding="utf-8") as f:
            exp = f.read()
        self.assertEqual(app, exp)


if __name__ == "__main__":
    unittest.main()
