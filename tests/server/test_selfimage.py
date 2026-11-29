# -*- coding: utf-8 -*-
"""自分像の提案と承認（memoserver.selfimage / reflect / api.handle_me / me.cgi）のテスト。

AI Engine には送らない（偽の client を使う）。Python 3.8 にない書き方をしないこと。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "app", "api"))

from memoserver import api, reflect, selfimage, tokens  # noqa: E402

V2_ME = os.path.join(ROOT, "experiments", "abstraction", "results", "2026-11-15-v2", "r3", "me.md")

DRAFT = """## 価値観
- あなたは **作業の快適さ** を大事にしている。
  - 例：治具の角を削った [m-20261019-1630]、新治具 [m-20261026-1650]

## 癖
1. **疲れた日 → 動画 → 自己批判**
   - きっかけ：くたくたのとき [m-20261023-2030]

2. **寝不足 → 朝食を抜く**
   - きっかけ：夜更かし [m-20261019-0750]、[m-20261099-0000]

## 関心・迷っていること・目標
- **社内公募**：まだ決めていない（予定） 【m-20261106-2130】

## 最近の変化
- 前半は朝食抜きが多かった [m-20261019-0750]
"""

KNOWN = {"m-20261019-1630", "m-20261026-1650", "m-20261023-2030", "m-20261019-0750", "m-20261106-2130"}
NOW = datetime(2026, 11, 28, 20, 40, 5)


class FakeClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []
        self.calls = 0

    def chat(self, system, user, label):
        self.calls += 1
        self.sent.append((system, user, label))
        return self.replies.pop(0)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, *parts):
        with open(os.path.join(self.root, *parts), encoding="utf-8", newline="") as f:
            return f.read()


class ParseDraftTest(unittest.TestCase):
    def test_見出しごとに_行頭の箇条書き1つが1枚(self):
        items = selfimage.parse_draft(DRAFT)
        self.assertEqual([i["section"] for i in items], ["価値観", "癖", "癖", "関心・迷っていること", "最近の変化"])
        self.assertEqual(items[0]["text"],
                         "あなたは **作業の快適さ** を大事にしている。\n  - 例：治具の角を削った [m-20261019-1630]、新治具 [m-20261026-1650]")
        self.assertTrue(items[1]["text"].startswith("**疲れた日"))

    def test_検証v2の実際の出力も分けられる(self):
        with open(V2_ME, encoding="utf-8") as f:
            items = selfimage.parse_draft(f.read())
        counts = {}
        for i in items:
            counts[i["section"]] = counts.get(i["section"], 0) + 1
        self.assertEqual(counts, {"価値観": 3, "癖": 3, "関心・迷っていること": 5, "最近の変化": 5})
        self.assertTrue(all(selfimage.evidence_of(i["text"]) for i in items))

    def test_IDを外す(self):
        self.assertEqual(selfimage.strip_ids("治具 [m-20261019-1630]、新治具 [m-20261026-1650]"), "治具、新治具")
        self.assertEqual(selfimage.strip_ids("目印 【m-20261106-2130】。"), "目印。")


class DecideTest(Base):
    def make(self):
        return selfimage.new_batch(self.root, DRAFT, KNOWN, now=NOW)

    def test_提案を作ると_根拠のIDとメモに無いIDを分ける(self):
        cards = self.make()
        self.assertEqual(len(cards), 5)
        self.assertEqual(cards[0]["id"], "p-20261128-2040-01")
        self.assertEqual(cards[0]["evidence"], ["m-20261019-1630", "m-20261026-1650"])
        self.assertEqual(cards[2]["unknown"], ["m-20261099-0000"])
        self.assertEqual(cards[3]["evidence"], ["m-20261106-2130"])  # 全角の括弧も拾う
        self.assertEqual(len(selfimage.pending(self.root)), 5)
        self.assertFalse(os.path.exists(selfimage.me_path(self.root)))  # 承認するまで自分像は作らない

    def test_承認したものだけが_me_md_と_USER_md_に入る(self):
        cards = self.make()
        selfimage.decide(self.root, cards[0]["id"], "approve", now=NOW)
        selfimage.decide(self.root, cards[1]["id"], "reject", now=NOW)
        selfimage.decide(self.root, cards[3]["id"], "rephrase", "公募は、自分のために決めたい", now=NOW)

        me = self.read("me.md")
        self.assertIn("## 価値観\n\n<!-- p-20261128-2040-01 | 2026-11-28 承認 -->\nあなたは **作業の快適さ**", me)
        self.assertIn("<!-- p-20261128-2040-04 | 2026-11-28 言い直し -->\n公募は、自分のために決めたい\n根拠: [m-20261106-2130]", me)
        self.assertNotIn("疲れた日", me)

        user = self.read("export", "USER.md")
        self.assertIn("- あなたは **作業の快適さ** を大事にしている。\n  - 例：治具の角を削った、新治具\n", user)
        self.assertIn("## 関心・迷っていること\n\n- 公募は、自分のために決めたい\n", user)
        self.assertNotIn("m-2026", user)
        self.assertNotIn("根拠", user)
        self.assertNotIn("疲れた日", user)
        self.assertEqual([c["id"] for c in selfimage.pending(self.root)],
                         ["p-20261128-2040-03", "p-20261128-2040-05"])
        self.assertEqual(selfimage.rejected_texts(self.root), [cards[1]["text"]])

    def test_決めたカードは決め直せない_空の言い直しは受けない(self):
        cards = self.make()
        selfimage.decide(self.root, cards[0]["id"], "approve", now=NOW)
        with self.assertRaises(selfimage.DecisionError):
            selfimage.decide(self.root, cards[0]["id"], "reject", now=NOW)
        with self.assertRaises(selfimage.DecisionError):
            selfimage.decide(self.root, cards[1]["id"], "rephrase", "  ", now=NOW)
        with self.assertRaises(selfimage.DecisionError):
            selfimage.decide(self.root, "p-00000000-0000-00", "approve", now=NOW)

    def test_新しい提案を作ると前の待ちは置き換え(self):
        cards = self.make()
        selfimage.decide(self.root, cards[0]["id"], "approve", now=NOW)
        selfimage.new_batch(self.root, "## 価値観\n- 新しい案 [m-20261019-1630]\n", KNOWN, now=datetime(2026, 12, 5, 9, 0))
        self.assertEqual([c["id"] for c in selfimage.pending(self.root)], ["p-20261205-0900-01"])
        self.assertEqual(len(selfimage.read_me(self.root)), 1)  # 承認済みは残る

    def test_人が_me_md_を直しても読める(self):
        cards = self.make()
        selfimage.decide(self.root, cards[0]["id"], "approve", now=NOW)
        path = selfimage.me_path(self.root)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n## 価値観\n\n自分で書き足した一文\n")
        items = selfimage.read_me(self.root)
        self.assertEqual([(i["id"], i["text"]) for i in items][-1], (None, "自分で書き足した一文"))
        selfimage.decide(self.root, cards[4]["id"], "approve", now=NOW)
        self.assertIn("自分で書き足した一文", self.read("me.md"))  # 書き直しても消えない


class ReflectTest(Base):
    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(self.root, "digest"))
        os.makedirs(os.path.join(self.root, "memos"))
        for d in ("2026-10-19", "2026-11-06", "2026-11-28"):
            with open(os.path.join(self.root, "digest", d + ".md"), "w", encoding="utf-8") as f:
                f.write("# %s\n\n- 何か 【m-20261019-1630】\n" % d)
        with open(os.path.join(self.root, "memos", "2026-10.md"), "w", encoding="utf-8") as f:
            f.write("".join("### 2026-10-19 16:30 | %s | me\nx\n\n" % i for i in sorted(KNOWN)))
        self.out = []

    def test_テーマと提案を作る_今日と28日より前は使わない(self):
        c = FakeClient(["# テーマ\n## 朝食\n- 根拠: [m-20261019-0750]", DRAFT])
        cards = reflect.run(self.root, c, date(2026, 11, 28), "all", now=NOW, out=self.out.append)
        self.assertEqual(c.calls, 2)
        themes_user = c.sent[0][1]
        self.assertIn("# 2026-11-06", themes_user)
        self.assertNotIn("# 2026-10-19", themes_user)  # 28日より前
        self.assertNotIn("# 2026-11-28", themes_user)  # 今日
        self.assertIn("[m-20261019-1630]", themes_user)  # 全角の括弧をそろえる
        self.assertIn("気持ちが動いた場面", c.sent[0][0])
        self.assertTrue(c.sent[1][1].startswith("テーマ:\n\n# テーマ\n## 朝食"))
        self.assertNotIn("承認済みの自分像", c.sent[1][1])  # 1回目は検証 v2 と同じ形
        self.assertEqual(len(cards), 5)
        self.assertTrue(any("メモに無い ID: m-20261099-0000" in line for line in self.out))

    def test_2回目は承認済みと却下を添える(self):
        cards = selfimage.new_batch(self.root, DRAFT, KNOWN, now=NOW)
        selfimage.decide(self.root, cards[0]["id"], "approve", now=NOW)
        selfimage.decide(self.root, cards[1]["id"], "reject", now=NOW)
        with open(reflect.themes_path(self.root), "w", encoding="utf-8") as f:
            f.write("# テーマ\n")
        c = FakeClient(["## 価値観\n- 別の案 [m-20261019-1630]\n"])
        reflect.run(self.root, c, date(2026, 11, 28), "propose", days=60, now=datetime(2026, 12, 5, 9, 0),
                    out=self.out.append)
        user = c.sent[0][1]
        self.assertIn("承認済みの自分像", user)
        self.assertIn("あなたは **作業の快適さ**", user)
        self.assertIn("本人が却下した案（同じ内容は出さない）:\n\n- **疲れた日 → 動画 → 自己批判**", user)

    def test_dry_run_は送らない(self):
        self.assertIsNone(reflect.run(self.root, None, date(2026, 11, 28), "all", days=60, dry_run=True,
                                      out=self.out.append))
        self.assertTrue(self.out[0].startswith("ダイジェスト 2日分（2026-10-19〜2026-11-06）"))

    def test_プロンプトは検証と同じ(self):
        for name in ("themes", "me"):
            with open(os.path.join(ROOT, "experiments", "abstraction", "prompts", name + ".md"), encoding="utf-8") as f:
                self.assertEqual(reflect.prompt(name), f.read().strip())


class MeApiTest(Base):
    def setUp(self):
        super().setUp()
        self.token = tokens.add(self.root, "t")
        self.cards = selfimage.new_batch(self.root, DRAFT, KNOWN, now=NOW)

    def post(self, data, token=None):
        return api.handle_me("POST", self.token if token is None else token, {}, json.dumps(data).encode("utf-8"),
                             self.root)

    def test_待ちの一覧と_承認(self):
        status, data = api.handle_me("GET", self.token, {}, b"", self.root)
        self.assertEqual(status, "200 OK")
        self.assertEqual(len(data["pending"]), 5)
        self.assertEqual(data["me"], [])
        status, data = self.post({"action": "approve", "id": self.cards[0]["id"]})
        self.assertEqual(status, "200 OK")
        self.assertEqual(len(data["pending"]), 4)
        self.assertEqual(data["me"][0]["how"], "承認")
        status, text = api.handle_me("GET", self.token, {"file": "USER.md"}, b"", self.root)
        self.assertTrue(text.startswith("# USER.md\n"))

    def test_ログインと入力の確かめ(self):
        self.assertEqual(api.handle_me("GET", "違う", {}, b"", self.root)[0], "401 Unauthorized")
        self.assertEqual(self.post({"action": "approve", "id": self.cards[0]["id"]}, token="違う")[0], "401 Unauthorized")
        self.assertEqual(self.post({"action": "x", "id": self.cards[0]["id"]})[0], "409 Conflict")
        self.assertEqual(self.post({"action": "approve"})[0], "400 Bad Request")
        self.assertEqual(api.handle_me("DELETE", self.token, {}, b"", self.root)[0], "405 Method Not Allowed")

    def test_CGI_の入口(self):
        body = json.dumps({"action": "rephrase", "id": self.cards[0]["id"], "text": "CGI から言い直し"}).encode("utf-8")
        env = dict(os.environ, REQUEST_METHOD="POST", CONTENT_LENGTH=str(len(body)), HTTP_X_MEMO_TOKEN=self.token,
                   MEMO_COMPANION_DATA=self.root, PYTHONDONTWRITEBYTECODE="1")
        cgi = os.path.join(ROOT, "app", "api", "me.cgi")
        out = subprocess.run([sys.executable, cgi], input=body, env=env, stdout=subprocess.PIPE, check=True).stdout
        head, _, payload = out.partition(b"\r\n\r\n")
        self.assertIn(b"Status: 200 OK", head)
        self.assertEqual(json.loads(payload.decode("utf-8"))["me"][0]["text"],
                         "CGI から言い直し\n根拠: [m-20261019-1630] [m-20261026-1650]")
        env.update(REQUEST_METHOD="GET", CONTENT_LENGTH="0", QUERY_STRING="file=USER.md")
        out = subprocess.run([sys.executable, cgi], input=b"", env=env, stdout=subprocess.PIPE, check=True).stdout
        head, _, payload = out.partition(b"\r\n\r\n")
        self.assertIn(b"Content-Type: text/markdown", head)
        self.assertIn("- CGI から言い直し", payload.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
