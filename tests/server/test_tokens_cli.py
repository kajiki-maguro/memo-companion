# -*- coding: utf-8 -*-
"""`python3 -B -m memoserver.tokens add` の出力と、端末の名前の決まり。

最初の端末は、SSH で `tokens add` を動かし、出てきた `…/pwa/qr.html#token=…` をパソコンのブラウザで開いて
QR を読む（SSH の画面に QR を描く方式は、端末によって読めなかったのでやめた。2026-12-06）。
"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
API = os.path.join(ROOT, "app", "api")
sys.path.insert(0, API)

from memoserver import tokens  # noqa: E402

TOKEN = r"[A-Za-z0-9_-]{43}"


class TokensCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        env = dict(os.environ, MEMO_COMPANION_DATA=self.root, PYTHONIOENCODING="utf-8")
        return subprocess.run([sys.executable, "-B", "-m", "memoserver.tokens"] + list(args), cwd=API, env=env,
                              capture_output=True, text=True, encoding="utf-8")

    def test_add_は_QR_のページの_URL_を出す(self):
        got = self.run_cli("add", "my-iphone", "https://example.jp/memo/pwa")
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        self.assertRegex(got.stdout, r"https://example\.jp/memo/pwa/qr\.html#token=" + TOKEN)
        self.assertNotIn("/pwa/#token=", got.stdout)  # スマホで直接開く URL は出さない（1つだけにする）
        self.assertEqual([d[0] for d in tokens.devices(self.root)], ["my-iphone"])

    def test_no_qr_は_スマホで直接開く_URL_を出す(self):
        # tools/sakura.py token は手元で QR を作るので、こちらを使う
        got = self.run_cli("add", "my android", "https://example.jp/memo/pwa/", "--no-qr")
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        self.assertRegex(got.stdout, r"https://example\.jp/memo/pwa/#token=" + TOKEN)
        self.assertNotIn("qr.html", got.stdout)

    def test_名前は英数字だけ(self):
        for bad in ("わたしのiPhone", "", "-dash-first", "a" * 41, "tab\tname", "new\nline"):
            got = self.run_cli("add", bad, "https://example.jp/memo/pwa/")
            self.assertEqual(got.returncode, 2, repr(bad))
        self.assertFalse(tokens.has_any(self.root))  # 1件も作っていない
        for ok in ("my-iphone", "Pixel 7", "borrowed_iphone.2", "a" * 40):
            self.assertTrue(tokens.LABEL.match(ok), ok)

    def test_取り消しは前の日本語の名前も受け付ける(self):
        tokens.add(self.root, "わたしのAndroid")  # 2026-12-06 より前に作った端末
        got = self.run_cli("revoke", "わたしのAndroid")
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        self.assertEqual(tokens.devices(self.root), [])


if __name__ == "__main__":
    unittest.main()
