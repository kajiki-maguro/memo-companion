// サーバ（Python）が書いた Markdown を、PWA（format.js）が同じメモとして読めるか。2つの言語の約束のテスト。
// Python が見つからなければ飛ばす。
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { parseMarkdown, toWire } from "../app/pwa/format.js";

const API_DIR = fileURLToPath(new URL("../app/api", import.meta.url));

const PY = ["python3", "python"].find((cmd) => {
  try { execFileSync(cmd, ["--version"], { stdio: "ignore" }); return true; } catch { return false; }
});

// memofile.block を Python で呼び、月の題を付けた Markdown を返す
const SCRIPT = `
import json, sys
sys.path.insert(0, sys.argv[1])
from memoserver import memofile
memos = json.loads(sys.stdin.buffer.read().decode("utf-8"))
out = memofile.month_title("2026-11")
for m in memos:
    out += "\\n" + memofile.block(m, memofile.local_time(m["ts"], m["tz"]))
sys.stdout.buffer.write(out.encode("utf-8"))
`;

test("サーバが書いた形を PWA が読める（往復）", { skip: !PY && "Python が見つからない" }, () => {
  const at = (d, h, mi) => new Date(2026, 10, d, h, mi).getTime(); // 端末の時刻
  const memos = [
    { id: "m-20261107-0854", ts: at(7, 8, 54), author: "me", text: "疲れてて朝ごはん抜いた" },
    { id: "m-20261107-0854-2", ts: at(7, 8, 54), author: "me", text: "続き", cont: "m-20261107-0854" },
    { id: "m-20261107-2130", ts: at(7, 21, 30), author: "me", text: "❓夜更かしが増えてる。\n\n### 見出しに見える行\nどうしたら？" },
  ];
  // サーバへは sync.js の toWire の形で送る（端末の時差 tz つき）
  const md = execFileSync(PY, ["-c", SCRIPT, API_DIR], {
    input: JSON.stringify(memos.map(toWire)),
    env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" },
  }).toString("utf8");
  const back = parseMarkdown(md);
  const pick = ({ id, ts, author, text, cont }) => ({ id, ts, author, text, cont });
  assert.deepEqual(back.map(pick), memos.map(pick));
});
