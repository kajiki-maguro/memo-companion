// PWA のメモ形式のテスト。依存なし: `node --test "tests/**/*.test.js"`
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  compareMemos, dayKey, dayLabel, fromServer, makeId, parseMarkdown, toMarkdownByMonth,
} from "../app/pwa/format.js";

const at = (y, mo, d, h, mi) => new Date(y, mo - 1, d, h, mi).getTime();

test("日付の区切りは4時", () => {
  assert.equal(dayKey(at(2026, 11, 7, 3, 59)), "2026-11-06");
  assert.equal(dayKey(at(2026, 11, 7, 4, 0)), "2026-11-07");
  assert.equal(dayKey(at(2026, 12, 1, 1, 0)), "2026-11-30"); // 月またぎ
  assert.equal(dayKey(at(2027, 1, 1, 2, 0)), "2026-12-31"); // 年またぎ
});

test("サーバの見出し時刻は、この端末の暦で読む", () => {
  const m = fromServer({ id: "m-20261107-0854", at: "2026-11-07 08:54", author: "me", text: "別の端末", cont: "m-20261107-0800" });
  assert.equal(m.ts, at(2026, 11, 7, 8, 54));
  assert.equal(m.synced, true);
  assert.equal(m.cont, "m-20261107-0800");
  assert.equal(fromServer({ id: "a-1", at: "2026-11-07 08:54", author: "ai", text: "返事" }), null);
});

test("日付の表示", () => {
  assert.equal(dayLabel("2026-11-07"), "11月7日（土）");
});

test("ID は分まで。同じ分は -2, -3", () => {
  const ts = at(2026, 11, 7, 8, 54);
  const used = new Set();
  const a = makeId(ts, "me", used); used.add(a);
  const b = makeId(ts, "me", used); used.add(b);
  const c = makeId(ts, "me", used);
  assert.deepEqual([a, b, c], ["m-20261107-0854", "m-20261107-0854-2", "m-20261107-0854-3"]);
  assert.equal(makeId(ts, "ai", new Set()), "a-20261107-0854");
});

test("ダミー人物のメモを読める（本人 85件＋AI 2件）", () => {
  const files = ["2026-10.md", "2026-11.md"].map((f) =>
    readFileSync(new URL(`../samples/dummy-persona/memos/${f}`, import.meta.url), "utf8"));
  const memos = files.flatMap(parseMarkdown);
  assert.equal(memos.length, 87);
  const ai = memos.filter((m) => m.author === "ai");
  assert.equal(ai.length, 2);
  assert.equal(ai[0].re, "m-20261027-2140");
  assert.ok(memos.every((m) => m.text.length > 0 && !m.text.includes("### ")));
  assert.ok(!memos[0].text.includes("<!--"), "先頭のコメントは本文に入らない");
});

test("書き出して読み直すと同じになる（往復）", () => {
  const memos = [
    { id: "m-20261107-0854", ts: at(2026, 11, 7, 8, 54), author: "me", text: "疲れてて朝ごはん抜いた", seq: 0 },
    { id: "m-20261107-0854-2", ts: at(2026, 11, 7, 8, 54), author: "me", text: "続き", cont: "m-20261107-0854", seq: 1 },
    { id: "m-20261107-2130", ts: at(2026, 11, 7, 21, 30), author: "me", text: "❓夜更かしが増えてる。\n\nどうしたら？", seq: 2 },
    { id: "a-20261107-2130", ts: at(2026, 11, 7, 21, 30), author: "ai", text: "ここ2週間…", re: "m-20261107-2130", seq: 3 },
    { id: "m-20261201-0100", ts: at(2026, 12, 1, 1, 0), author: "me", text: "### 見出しに見える行\n# これも", seq: 0 },
  ];
  const months = toMarkdownByMonth(memos);
  assert.deepEqual(Object.keys(months), ["2026-11", "2026-12"]);
  const back = parseMarkdown(Object.values(months).join("\n"));
  const pick = ({ id, ts, author, text, re, cont }) => ({ id, ts, author, text, re, cont });
  assert.deepEqual(back.map(pick), memos.map(pick));
});

test("同じ分のメモは seq の順（AI の返事が問いより前に来ない）", () => {
  const md = [
    "### 2026-11-07 21:30 | m-20261107-2130 | me", "❓問い", "",
    "### 2026-11-07 21:30 | a-20261107-2130 | ai | re: m-20261107-2130", "返事", "",
  ].join("\n");
  const sorted = parseMarkdown(md).sort(compareMemos);
  assert.deepEqual(sorted.map((m) => m.author), ["me", "ai"]);
});

test("CRLF でも読める", () => {
  const md = "### 2026-11-07 08:54 | m-20261107-0854 | me\r\nこんにちは\r\n";
  assert.equal(parseMarkdown(md)[0].text, "こんにちは");
});
