# -*- coding: utf-8 -*-
"""QR（memoserver.qr）のテスト。

模様が正しいかは、確認モードで使っている qrcode.js（app/check/vendor/qrcode.js、MIT）と
1マスずつ比べて確かめる（node があるときだけ）。マスクの選び方は実装で違ってよいので、
マスクを8種類それぞれに固定して比べる。
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "app", "api"))

from memoserver import qr  # noqa: E402

QR_JS = os.path.join(ROOT, "app", "check", "vendor", "qrcode.js")

NODE_SCRIPT = r"""
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8")
  .replace("makeImpl(false, getBestMaskPattern() );", "makeImpl(false, globalThis.__MASK);");
const qrcode = new Function(src + "; return qrcode;")();
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
const out = cases.map(([s, mask]) => {
  globalThis.__MASK = mask;
  const q = qrcode(0, "M"); q.addData(s, "Byte"); q.make();
  const n = q.getModuleCount(), rows = [];
  for (let r = 0; r < n; r++) { let line = ""; for (let c = 0; c < n; c++) line += q.isDark(r, c) ? "1" : "0"; rows.push(line); }
  return rows;
});
process.stdout.write(JSON.stringify(out));
"""


def rows(matrix):
    return ["".join("1" if v else "0" for v in row) for row in matrix]


class QrTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node が無い")
    def test_same_as_qrcode_js(self):
        rnd = random.Random(1)
        alpha = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_/:.#="
        texts = ["".join(rnd.choice(alpha) for _ in range(n))
                 for n in (1, 14, 15, 26, 42, 62, 84, 85, 106, 107, 122, 150, 213, 280, 331)]
        # 日本語は比べない（qrcode.js は既定で UTF-8 にせず、文字コードの下位8ビットを使うため）。ログインの URL は ASCII
        cases = [(t, m) for t in texts for m in range(8)]
        got = subprocess.run(["node", "-e", NODE_SCRIPT, QR_JS], input=json.dumps(cases),
                             capture_output=True, text=True, encoding="utf-8", check=True)
        want = json.loads(got.stdout)
        for (text, mask), w in zip(cases, want):
            self.assertEqual(rows(qr.make(text, mask)), w, "長さ %d・マスク %d" % (len(text.encode("utf-8")), mask))

    def test_size_for_login_url(self):
        # ログインの URL（ドメイン＋/memo/pwa/#token=＋43文字）は、型番6〜7（41〜45マス）に収まる
        url = "https://example.sakura.ne.jp/memo/pwa/#token=" + "x" * 43
        self.assertLessEqual(len(qr.make(url)), 45)

    def test_too_long(self):
        with self.assertRaises(ValueError):
            qr.make("x" * 700)

    def test_utf8(self):
        self.assertEqual(len(qr.make("あ" * 10)), 29)  # 30バイト → 型番3（型番2の M は28バイトまで）

    def test_tokens_add_prints_qr(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, MEMO_COMPANION_DATA=d, PYTHONIOENCODING="utf-8")
            run = lambda *extra: subprocess.run(  # noqa: E731
                [sys.executable, "-B", "-m", "memoserver.tokens", "add", "テスト端末", "https://example.jp/memo/pwa"] + list(extra),
                cwd=os.path.join(ROOT, "app", "api"), env=env, capture_output=True, text=True, encoding="utf-8", check=True).stdout
            out = run()
            self.assertIn(qr.BLACK_BG, out)  # QR が描かれている
            self.assertRegex(out, r"https://example\.jp/memo/pwa/#token=[A-Za-z0-9_-]{43}")  # URL も残す（sakura.py が拾う）
            self.assertIn("▀", run("--qr-compact"))
            out = run("--no-qr")
            self.assertNotIn(qr.BLACK_BG, out)
            self.assertRegex(out, r"#token=[A-Za-z0-9_-]{43}")

    def test_render_wide(self):
        m = qr.make("hello")
        lines = qr.render(m, color=False).split("\n")
        self.assertEqual(len(lines), len(m) + 8)  # 1行1マス、余白は4マス
        self.assertTrue(all(len(l) == (len(m) + 8) * 2 for l in lines))  # 1マス＝2文字
        colored = qr.render(m)
        self.assertNotIn("▀", colored)  # 文字の形に頼らない
        self.assertIn(qr.BLACK_BG, colored)
        self.assertIn(qr.WHITE_BG, colored)
        # 色つきでも、エスケープを除けば空白だけで、1行が同じ幅
        plain = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in colored.split("\n")]
        self.assertTrue(all(set(l) == {" "} and len(l) == (len(m) + 8) * 2 for l in plain))

    def test_render_compact(self):
        m = qr.make("hello")
        text = qr.render(m, color=False, compact=True)
        lines = text.split("\n")
        self.assertEqual(len(lines), (len(m) + 8 + 1) // 2)  # 1文字が縦2マス、余白は4マス
        self.assertTrue(all(len(l) == len(m) + 8 for l in lines))
        self.assertTrue(set(text) <= set("█▀▄ \n"))
        self.assertIn("\x1b[30;107m", qr.render(m, compact=True))  # 色つきは白地に黒


if __name__ == "__main__":
    unittest.main()
