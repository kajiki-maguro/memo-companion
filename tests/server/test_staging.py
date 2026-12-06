# -*- coding: utf-8 -*-
"""ステージング（zip の作り分け・instance.json・偽の AI）と、SSH のラッパー（tools/sakura.py）のテスト。

SSH には実際にはつながない（Runner を差し替える）。Python 3.8 にない書き方をしないこと。
"""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "app", "api"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import make_zip  # noqa: E402
import sakura  # noqa: E402
from memoserver import ai, ask, digest, reflect, selfimage, store  # noqa: E402

PERSONA = os.path.join(ROOT, "samples", "dummy-persona", "memos")


class ZipTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def names(self, path):
        with zipfile.ZipFile(path) as z:
            return {i.filename: i for i in z.infolist()}, z.read

    def test_本番は_memo_で_確認ページと_instance_json_を入れない(self):
        path = make_zip.build("prod", out_dir=self.tmp.name, quiet=True)
        self.assertEqual(path.name, "memo-companion.zip")
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            mode = (z.getinfo("memo/api/ask.cgi").external_attr >> 16) & 0o777
        self.assertTrue(all(n.startswith("memo/") for n in names))
        self.assertFalse(any("/check/" in n for n in names))
        self.assertFalse(any(n.endswith("instance.json") for n in names))
        self.assertEqual(mode, 0o755)

    def test_ステージングは別のフォルダと置き場_既定は偽のAI(self):
        path = make_zip.build("staging", out_dir=self.tmp.name, quiet=True)
        self.assertEqual(path.name, "memo-staging.zip")
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            inst = json.loads(z.read("memo-staging/api/instance.json").decode("utf-8"))
        self.assertTrue(all(n.startswith("memo-staging/") for n in names))
        self.assertIn("memo-staging/check/check.js", names)
        self.assertIn("memo-staging/check/vendor/qrcode.js", names)
        self.assertEqual(inst, {"name": "staging", "data_dir_name": "memo-companion-staging-data", "ai": "fake"})
        path = make_zip.build("staging", "real", out_dir=self.tmp.name, quiet=True)
        with zipfile.ZipFile(path) as z:
            self.assertEqual(json.loads(z.read("memo-staging/api/instance.json").decode("utf-8"))["ai"], "real")


class InstanceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.inst = os.path.join(self.tmp.name, "instance.json")
        self.env = dict(os.environ)
        self.addCleanup(self.restore)

    def restore(self):
        os.environ.clear()
        os.environ.update(self.env)

    def use(self, data):
        with open(self.inst, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.environ["MEMO_COMPANION_INSTANCE"] = self.inst

    def test_instance_json_を読む_無ければ本番(self):
        os.environ["MEMO_COMPANION_INSTANCE"] = os.path.join(self.tmp.name, "無い.json")
        self.assertEqual(store.instance(), {})
        self.use({"data_dir_name": "memo-companion-staging-data", "ai": "fake"})
        self.assertEqual(store.instance()["ai"], "fake")

    def test_置き場の名前に変な文字があれば止める(self):
        self.use({"data_dir_name": "../etc"})
        os.environ.pop("MEMO_COMPANION_DATA", None)
        with self.assertRaises(ValueError):
            store.data_dir()

    def test_偽のAIは鍵が無くても動き_リクエストを使わない(self):
        self.use({"ai": "fake"})
        c = ai.client_for(self.tmp.name)
        self.assertIsInstance(c, ai.FakeClient)
        text = c.chat("s", "メモ:\n- [m-20261019-0750] 朝\n- [m-20261019-1630] 治具", "digest 2026-10-19")
        self.assertIn("[m-20261019-0750]", text)
        with open(os.path.join(self.tmp.name, "requests.jsonl"), encoding="utf-8") as f:
            self.assertEqual(json.loads(f.readline())["label"], "fake digest 2026-10-19")

    def test_偽のAIで_まとめ処理から相談まで通る(self):
        """配線の確認（ステージングで、AI Engine を呼ばずに S10〜S12・S15〜S16 の流れを通す）。"""
        self.use({"ai": "fake"})
        root = os.path.join(self.tmp.name, "data")
        os.makedirs(os.path.join(root, "memos"))
        for name in os.listdir(PERSONA):
            with open(os.path.join(PERSONA, name), encoding="utf-8") as s, \
                    open(os.path.join(root, "memos", name), "w", encoding="utf-8", newline="\n") as d:
                d.write(s.read())
        c = ai.client_for(self.tmp.name)
        made = digest.run(root, c, datetime(2026, 11, 28).date(), max_days=30, out=lambda *_: None)
        self.assertEqual(len(made), 21)
        cards = reflect.run(root, c, datetime(2026, 11, 28).date(), "all", days=60, out=lambda *_: None)
        self.assertEqual([x["section"] for x in cards], ["価値観", "癖", "関心・迷っていること", "最近の変化"])
        self.assertTrue(all(x["evidence"] and not x["unknown"] for x in cards))
        selfimage.decide(root, cards[0]["id"], "approve")
        with open(os.path.join(root, "memos", "2026-11.md"), "a", encoding="utf-8", newline="\n") as f:
            f.write("\n### 2026-11-08 22:00 | m-20261108-2200 | me\n❓夜更かしが増えてる\n")
        ask.accept(root, "m-20261108-2200", 540, now=datetime(2026, 11, 8, 22, 0))
        job = ask.run(root, "m-20261108-2200", c, now=datetime(2026, 11, 8, 22, 0))
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["unknown"], [])
        self.assertIn("偽の AI", job["reply"]["text"])


class FakeRunner(sakura.Runner):
    def __init__(self, replies=None):
        super().__init__("sakura", dry_run=False, out=lambda *_: None)
        self.calls = []
        self.replies = list(replies or [])

    def ssh(self, script, capture=False, tty=False):
        self.calls.append(("ssh", script, tty))
        return self.replies.pop(0) if capture and self.replies else ""

    def scp(self, local_paths, remote_dir):
        self.calls.append(("scp", [Path(p).name for p in local_paths], remote_dir))
        return ""


CONF = {"SSH_HOST": "sakura", "DOMAIN": "example.sakura.ne.jp", "WWW_DIR": "www"}


class SakuraTest(unittest.TestCase):
    def make(self, instance="staging", replies=None):
        r = FakeRunner(replies)
        return sakura.Sakura(CONF, r, instance, out=lambda *_: None), r

    def test_設定ファイル(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "server.local.env"
            with self.assertRaises(sakura.SakuraError):
                sakura.load_config(p)
            p.write_text("SSH_HOST=sakura  # Host 名\nDOMAIN=example.sakura.ne.jp\n", encoding="utf-8")
            self.assertEqual(sakura.load_config(p), dict(CONF))
            p.write_text("SSH_HOST=sakura;rm\nDOMAIN=x\n", encoding="utf-8")
            with self.assertRaises(sakura.SakuraError):
                sakura.load_config(p)

    def test_deploy_は_zip_を上げて展開する(self):
        s, r = self.make()
        s.deploy()
        self.assertEqual(r.calls[0], ("scp", ["memo-staging.zip"], ""))  # ホームへ（~ を使わない）
        script = r.calls[1][1]
        self.assertIn("mkdir -p ~/memo-companion-staging-data && chmod 700 ~/memo-companion-staging-data", script)
        self.assertIn("cd ~/www && unzip -o -q ~/memo-staging.zip && rm -f ~/memo-staging.zip", script)
        self.assertIn("-name __pycache__", script)

    def test_token_は_QR_の手元のページを作り_URL_を表示しない(self):
        url = "https://example.sakura.ne.jp/memo-staging/pwa/#token=abcDEF_123-x"
        out = []
        s, r = self.make(replies=["この URL をスマホで開く（1回開けば覚える。人に見せない）:\n%s\n" % url])
        s.out = out.append
        with tempfile.TemporaryDirectory() as d:
            orig = sakura.ROOT
            sakura.ROOT = Path(d)
            try:
                page = s.token("test-device", open_browser=False)
            finally:
                sakura.ROOT = orig
            text = page.read_text(encoding="utf-8")
        self.assertIn("python3 -B -m memoserver.tokens add test-device https://example.sakura.ne.jp/memo-staging/pwa/ --no-qr",
                      r.calls[0][1])
        with self.assertRaises(sakura.SakuraError):  # 名前は英数字だけ（SSH の画面からの日本語が通らないことがあった）
            s.token("テスト端末", open_browser=False)
        self.assertIn(json.dumps(url), text)
        self.assertIn("var qrcode = function", text)  # QR の部品を中に入れる（外のサーバを使わない）
        self.assertFalse(any(url in line for line in out))

    def test_run_は決まったモジュールだけ_引数は逃がす(self):
        s, r = self.make()
        s.run("ask", ["show", "m-20261108-2200; rm -rf ~"])
        self.assertEqual(r.calls[0][1],
                         "cd ~/www/memo-staging/api && python3 -B -m memoserver.ask show 'm-20261108-2200; rm -rf ~'")
        with self.assertRaises(sakura.SakuraError):
            s.run("store", [])

    def test_cat_は鍵とトークンと外のパスを見せない(self):
        s, r = self.make()
        s.cat("memos/2026-11.md")
        self.assertEqual(r.calls[0][1], "cat ~/memo-companion-staging-data/memos/2026-11.md")
        for bad in ("secrets.env", "tokens.txt", "../memo-companion-data/memos/2026-11.md", "/etc/passwd", "a b", "x/../../y"):
            with self.assertRaises(sakura.SakuraError):
                s.cat(bad)

    def test_ステージングだけのコマンドは本番では止める(self):
        s, r = self.make("prod")
        for fn in (s.seed, s.clean, s.copy_secrets):
            with self.assertRaises(sakura.SakuraError):
                fn()
        self.assertEqual(r.calls, [])

    def test_clean_はステージングのデータだけを消し_トークンと鍵は残す(self):
        s, r = self.make()
        s.clean()
        script = r.calls[0][1]
        self.assertIn("~/memo-companion-staging-data/memos", script)
        self.assertNotIn("tokens.txt", script)
        self.assertNotIn("secrets.env", script)
        self.assertNotIn("~/memo-companion-data/", script)

    def test_revoke_と_devices_と_status(self):
        s, r = self.make()
        s.revoke("借りた iPhone")
        self.assertEqual(r.calls[-1][1], "cd ~/www/memo-staging/api && python3 -B -m memoserver.tokens revoke '借りた iPhone'")
        s.devices()
        self.assertEqual(r.calls[-1][1], "cd ~/www/memo-staging/api && python3 -B -m memoserver.tokens list")
        s.status()
        script = r.calls[-1][1]
        for part in ("[S1]", "[S8]", "[S9]", "ls -l *.cgi", "find ~/www/memo-staging -name __pycache__",
                     "ls -ld ~/memo-companion-staging-data", "! -perm 600"):
            self.assertIn(part, script)
        for bad in ("", "a\nb", "a\tb"):
            with self.assertRaises(sakura.SakuraError):
                s.revoke(bad)

    def test_ssh_はシェルの違いを避けて_sh_に渡す(self):
        r = sakura.Runner("sakura", dry_run=True, out=lambda *_: None)
        seen = []
        r._run = lambda argv, capture=False, tty=False: seen.append(argv) or ""
        r.ssh("cd ~/www && echo 'x'")
        self.assertEqual(seen[0][:4], [sakura.ssh_bin("ssh"), "-o", "BatchMode=yes", "sakura"])
        self.assertEqual(seen[0][4], "sh -c 'cd ~/www && echo '\"'\"'x'\"'\"''")


if __name__ == "__main__":
    unittest.main()
