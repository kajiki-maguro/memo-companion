# -*- coding: utf-8 -*-
"""普通の相談（memoserver.ask / search / api.handle_ask / ask.cgi）のテスト。

AI Engine には送らない（偽の client を使う）。Python 3.8 にない書き方をしないこと。
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "app", "api"))

from memoserver import api, ask, digest, memofile, search, store, tokens  # noqa: E402

PERSONA = os.path.join(ROOT, "samples", "dummy-persona", "memos")
NOW = datetime(2026, 11, 8, 22, 0)


class FakeClient:
    def __init__(self, reply="夜更かしの前に動画を見た日がありました [m-20261104-2330]。（推測）疲れが関係しているかも。どんな日に多いですか？"):
        self.reply = reply
        self.sent = []
        self.calls = 0

    def chat(self, system, user, label, options=None):
        self.calls += 1
        self.sent.append((system, user, label, options))
        return self.reply


def persona_root():
    tmp = tempfile.TemporaryDirectory()
    os.makedirs(os.path.join(tmp.name, "memos"))
    for name in os.listdir(PERSONA):
        with open(os.path.join(PERSONA, name), encoding="utf-8") as src:
            text = src.read()
        with open(os.path.join(tmp.name, "memos", name), "w", encoding="utf-8", newline="\n") as dst:
            dst.write(text)
    return tmp


def add_question(root, qid, at, text):
    with open(os.path.join(root, "memos", at.strftime("%Y-%m") + ".md"), "a", encoding="utf-8", newline="\n") as f:
        f.write("\n### %s | %s | me\n%s\n" % (at.strftime("%Y-%m-%d %H:%M"), qid, text))


class SearchTest(unittest.TestCase):
    def test_近いメモが先に来る_点が0のものは入れない(self):
        memos = [
            {"id": "a", "text": "今日はスキーに行った"},
            {"id": "b", "text": "夜更かしして動画を見てしまった"},
            {"id": "c", "text": "朝ごはんを食べた"},
        ]
        got = [m["id"] for m in search.rank("❓最近、夜更かしが増えてる", memos, k=5)]
        self.assertEqual(got, ["b"])

    def test_ダミー人物で夜更かしの相談を探す(self):
        memos = []
        for name in sorted(os.listdir(PERSONA)):
            with open(os.path.join(PERSONA, name), encoding="utf-8") as f:
                memos.extend(m for m in memofile.parse(f.read()) if m["author"] == "me")
        got = search.rank("❓最近、夜更かしが増えてる気がする。どうしたらいい？", memos, k=8)
        self.assertEqual(len(got), 8)
        self.assertTrue(any("夜更かし" in m["text"] for m in got[:3]))


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = persona_root()
        self.root = self.tmp.name
        self.qid = "m-20261108-2200"
        add_question(self.root, self.qid, NOW, "❓最近、夜更かしが増えてる気がする。どうしたらいい？")

    def tearDown(self):
        self.tmp.cleanup()

    def test_渡すもの_AIの返事は入れず_今日と過去を分ける(self):
        os.makedirs(os.path.join(self.root, "digest"))
        with open(os.path.join(self.root, "digest", "2026-11-07.md"), "w", encoding="utf-8") as f:
            f.write("# 2026-11-07（土）\n\n- 飲み会 [m-20261107-1900]\n")
        with open(os.path.join(self.root, "me.md"), "w", encoding="utf-8") as f:
            f.write("# 自分像\n\n## 価値観\n\n手を動かして没頭する\n")
        system, user, info, known = ask.build(self.root, self.qid, NOW)
        self.assertIn("相談相手", system)
        self.assertIn("# 自分像（本人が承認したもの）\n# 自分像", user)
        self.assertIn("# 直近のダイジェスト（7日）\n# 2026-11-07", user)
        self.assertNotIn("答え方のルール", user)  # rules.md が無いので省く
        self.assertNotIn("# テーマ", user)
        self.assertTrue(user.rstrip().endswith("- [m-20261108-2200] 11/08 22:00 ❓最近、夜更かしが増えてる気がする。どうしたらいい？"))
        # AI の返事（ダミー人物に2件ある）の本文は入らない
        ai_texts = []
        for name in os.listdir(PERSONA):
            with open(os.path.join(PERSONA, name), encoding="utf-8") as f:
                ai_texts.extend(m["text"][:20] for m in memofile.parse(f.read()) if m["author"] == "ai")
        self.assertEqual(len(ai_texts), 2)
        for t in ai_texts:
            self.assertNotIn(t, user)
        self.assertEqual(len(info["found"]), 8)
        self.assertTrue(all(i < "m-20261108" for i in info["found"]))  # 過去のメモだけを探す
        self.assertGreater(info["today"], 0)
        self.assertIn(self.qid, known)

    def test_問いが無い_相談でないときは断る(self):
        with self.assertRaises(ask.AskError):
            ask.build(self.root, "m-20261108-2359", NOW)
        with self.assertRaises(ask.AskError):
            ask.build(self.root, "m-20261019-0750", NOW)


class RunTest(BuildTest):
    def test_受け付けて返事を作り_AIのメモとして追記する(self):
        job, fresh = ask.accept(self.root, self.qid, 540, now=NOW)
        self.assertTrue(fresh)
        self.assertEqual(job["status"], "queued")
        c = FakeClient()
        job = ask.run(self.root, self.qid, c, now=NOW)
        self.assertEqual(job["status"], "done")
        self.assertEqual(c.sent[0][3], {"reasoning_effort": "low"})
        reply = job["reply"]
        self.assertTrue(reply["id"].startswith("a-"))
        self.assertEqual(reply["re"], self.qid)
        self.assertEqual(job["unknown"], [])
        # 追記した返事は author: ai。まとめ処理（本人のメモだけ）には入らない
        all_ = []
        for name in os.listdir(os.path.join(self.root, "memos")):
            with open(os.path.join(self.root, "memos", name), encoding="utf-8") as f:
                all_.extend(memofile.parse(f.read()))
        mine = [m for m in all_ if m["id"] == reply["id"]]
        self.assertEqual(len(mine), 1)
        self.assertEqual((mine[0]["author"], mine[0]["re"]), ("ai", self.qid))
        self.assertNotIn(reply["id"], [m["id"] for m in digest.load_memos(self.root)])
        # 2回目は受け付けず、決まった返事を返す
        job2, fresh2 = ask.accept(self.root, self.qid, 540, now=NOW)
        self.assertFalse(fresh2)
        self.assertEqual(job2["reply"]["id"], reply["id"])

    def test_メモに無いIDを引いたら覚えておく(self):
        ask.accept(self.root, self.qid, 540, now=NOW)
        job = ask.run(self.root, self.qid, FakeClient("前にも [m-20261099-0000] と書いています。"), now=NOW)
        self.assertEqual(job["unknown"], ["m-20261099-0000"])

    def test_失敗はerrorにして_もう一度で作り直せる(self):
        class Boom(FakeClient):
            def chat(self, *a, **k):
                raise RuntimeError("鍵や本文を含むかもしれない文")

        ask.accept(self.root, self.qid, 540, now=NOW)
        job = ask.run(self.root, self.qid, Boom(), now=NOW)
        self.assertEqual(job["status"], "error")
        self.assertNotIn("鍵や本文", job["error"])  # 中身を出さない
        job, fresh = ask.accept(self.root, self.qid, 540, now=NOW)
        self.assertFalse(fresh)  # retry なしでは作り直さない
        job, fresh = ask.accept(self.root, self.qid, 540, now=NOW, retry=True)
        self.assertTrue(fresh)
        self.assertEqual(ask.run(self.root, self.qid, FakeClient(), now=NOW)["status"], "done")

    def test_止まったままは_errorとして見せる(self):
        ask.accept(self.root, self.qid, 540, now=NOW)
        job = ask.read_job(self.root, self.qid)
        self.assertEqual(ask.public(job, NOW + timedelta(seconds=60))["status"], "queued")
        self.assertEqual(ask.public(job, NOW + timedelta(seconds=200))["status"], "error")

    def test_1日の上限(self):
        ask.accept(self.root, self.qid, 540, now=NOW, daily=1)
        add_question(self.root, "m-20261108-2210", NOW + timedelta(minutes=10), "❓もう1つ")
        with self.assertRaises(ask.AskError) as cm:
            ask.accept(self.root, "m-20261108-2210", 540, now=NOW, daily=1)
        self.assertIn("1 回まで", str(cm.exception))

    def test_同じ分の返事はIDに番号を付ける(self):
        a = store.append_reply(self.root, {"ts": 1794268440000, "tz": 540, "author": "ai", "re": self.qid, "text": "1"})
        b = store.append_reply(self.root, {"ts": 1794268440000, "tz": 540, "author": "ai", "re": self.qid, "text": "2"})
        self.assertEqual(b["id"], a["id"] + "-2")


class AskApiTest(BuildTest):
    def setUp(self):
        super().setUp()
        self.token = tokens.add(self.root, "t")
        self.spawned = []

    def post(self, data, **kw):
        kw.setdefault("spawn", lambda qid, root: self.spawned.append(qid))
        kw.setdefault("env", {})
        kw.setdefault("now", NOW)
        return api.handle_ask("POST", self.token, {}, json.dumps(data).encode("utf-8"), self.root, **kw)

    def get(self, ids):
        return api.handle_ask("GET", self.token, {"ids": ids}, b"", self.root, now=NOW)

    def test_受け付けると202で裏に回し_GETで取りに来る(self):
        status, data = self.post({"id": self.qid, "tz": 540})
        self.assertEqual(status, "202 Accepted")
        self.assertEqual(data, {"id": self.qid, "status": "queued"})
        self.assertEqual(self.spawned, [self.qid])
        status, data = self.post({"id": self.qid, "tz": 540})  # 2回目は裏に回さない
        self.assertEqual(self.spawned, [self.qid])
        ask.run(self.root, self.qid, FakeClient(), now=NOW)
        status, data = self.get(self.qid + ",m-20261108-2359")
        self.assertEqual(status, "200 OK")
        self.assertEqual(data["asks"][self.qid]["status"], "done")
        self.assertTrue(data["asks"][self.qid]["reply"]["id"].startswith("a-"))
        self.assertEqual(data["asks"]["m-20261108-2359"], {"status": "none"})

    def test_inlineならその場で作って200(self):
        status, data = self.post({"id": self.qid}, env={"MEMO_ASK_MODE": "inline"},
                                 run_inline=lambda root, qid: ask.run(root, qid, FakeClient(), now=NOW))
        self.assertEqual(status, "200 OK")
        self.assertEqual(data["status"], "done")
        self.assertEqual(self.spawned, [])

    def test_入力の確かめ(self):
        self.assertEqual(self.post({"id": "m-20261108-2359"})[0], "409 Conflict")  # まだ届いていない
        self.assertEqual(self.post({"id": "a-20261108-2200"})[0], "400 Bad Request")
        self.assertEqual(self.post({"id": self.qid, "tz": "x"})[0], "400 Bad Request")
        self.assertEqual(self.post({"id": self.qid}, env={"MEMO_ASK_DAILY": "0"})[0], "429 Too Many Requests")
        self.assertEqual(api.handle_ask("GET", "違う", {"ids": self.qid}, b"", self.root)[0], "401 Unauthorized")
        self.assertEqual(self.get("../etc")[0], "400 Bad Request")

    def test_CGIの入口から裏のプロセスを起こす(self):
        """鍵が無いので、裏のプロセスは error を書いて終わる（起きたことの確認）。"""
        body = json.dumps({"id": self.qid, "tz": 540}).encode("utf-8")
        env = dict(os.environ, REQUEST_METHOD="POST", CONTENT_LENGTH=str(len(body)), HTTP_X_MEMO_TOKEN=self.token,
                   MEMO_COMPANION_DATA=self.root, PYTHONDONTWRITEBYTECODE="1", HOME=self.root)
        out = subprocess.run([sys.executable, os.path.join(ROOT, "app", "api", "ask.cgi")], input=body, env=env,
                             stdout=subprocess.PIPE, check=True, timeout=30).stdout
        head, _, payload = out.partition(b"\r\n\r\n")
        self.assertIn(b"Status: 202 Accepted", head)
        self.assertEqual(json.loads(payload.decode("utf-8"))["status"], "queued")
        for _ in range(100):
            job = ask.read_job(self.root, self.qid)
            if job["status"] == "error":
                break
            time.sleep(0.1)
        self.assertEqual(job["status"], "error")
        self.assertEqual(job["error"], "鍵が読めない")


if __name__ == "__main__":
    unittest.main()
