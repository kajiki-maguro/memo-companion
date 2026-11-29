// 普通の相談の E2E（ADR 0007）。サーバ（memos.cgi と ask.cgi）は page.route で代わりを置く。
import { test, expect } from "@playwright/test";

const input = (page) => page.getByRole("textbox", { name: "メモ" });
const memos = (page) => page.locator("article.memo");
const toast = (page) => page.locator("#toast");

// WebKit では、Service Worker が管理している画面の通信を page.route で横取りできない（pwa.spec.js と同じ）。
test.use({ serviceWorkers: "block" });

/**
 * サーバの代わり。受け取ったメモを覚え、相談は受け付け（202）→ 次の GET で返事、の順に動く。
 * mode: "ok" | "error-first"（1回目は失敗、もう一度で成功）| "not-yet"（最初の1回は 409）
 */
async function fakeServer(page, mode = "ok") {
  const srv = { memos: [], posts: [], gets: 0, jobs: {} };
  await page.route("**/app/api/memos.cgi", (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: { memos: [] } });
    const { memos: got } = route.request().postDataJSON();
    srv.memos.push(...got);
    return route.fulfill({ json: { saved: got.map((m) => m.id), already: [], rejected: [] } });
  });
  await page.route("**/app/api/ask.cgi**", (route) => {
    const req = route.request();
    if (req.headers()["x-memo-token"] !== "test-token") return route.fulfill({ status: 401, json: { error: "x" } });
    const reply = (qid) => {
      const first = srv.memos.find((m) => !m.text.startsWith("❓"));
      return { id: "a-20261128-2200", ts: Date.now(), author: "ai", re: qid,
        text: `夜更かしの前に「疲れた」と書いています [${first.id}]。\n（推測）疲れた日ほど画面を見るのかも。どんな日に多いですか？` };
    };
    if (req.method() === "POST") {
      const d = req.postDataJSON();
      srv.posts.push(d);
      if (mode === "not-yet" && srv.posts.length === 1) return route.fulfill({ status: 409, json: { error: "問いのメモがサーバにまだ無い" } });
      srv.jobs[d.id] = mode === "error-first" && !d.retry ? "error" : "queued";
      return route.fulfill({ status: 202, json: { id: d.id, status: srv.jobs[d.id] === "error" ? "error" : "queued", error: "返事を作れなかった" } });
    }
    srv.gets += 1;
    const ids = new URL(req.url()).searchParams.get("ids").split(",");
    const asks = {};
    for (const id of ids) asks[id] = srv.jobs[id] === "queued" ? { status: "done", reply: reply(id) } : { status: "none" };
    return route.fulfill({ json: { asks } });
  });
  return srv;
}

async function writeAndAsk(page) {
  await input(page).fill("くたくたで、夜更かしして動画を見た");
  await page.getByRole("button", { name: "記録" }).click();
  await input(page).fill("最近、夜更かしが増えてる。どうしたら？");
  await page.getByRole("button", { name: /相談/ }).click();
}

test("相談すると受け付けられ、返事があとから届く。根拠のメモを開ける", async ({ page }) => {
  const srv = await fakeServer(page);
  await page.goto("./#token=test-token");
  await writeAndAsk(page);

  await expect(toast(page)).toHaveText("相談の返事が届きました", { timeout: 10000 });
  expect(srv.posts).toEqual([{ id: expect.stringMatching(/^m-\d{8}-\d{4}(-\d+)?$/), tz: 540 }]);
  expect(srv.posts[0].id).toBe(srv.memos[1].id); // 先にメモとして送ってから頼む

  const ai = page.locator("article.memo.ai");
  await expect(ai).toHaveCount(1);
  // ID は本文から外し、根拠のボタンにする
  await expect(ai.locator(".bubble")).toHaveText("夜更かしの前に「疲れた」と書いています。\n（推測）疲れた日ほど画面を見るのかも。どんな日に多いですか？");
  await expect(ai.locator(".cited")).toHaveText("根拠のメモ 1件 ▾");
  await expect(page.locator("article.memo.is-ask .pending")).toHaveCount(0);

  await ai.locator(".bubble").click();
  const chip = ai.locator(".chip");
  await expect(chip).toBeVisible();
  await chip.click();
  await expect(ai.locator(".evidence-memo")).toHaveText("くたくたで、夜更かしして動画を見た");
  await expect(ai).toHaveClass(/open/); // ボタンを押しても折りたたまない

  // 開き直しても返事は残り、もう頼まない
  await page.reload();
  await expect(page.locator("article.memo.ai")).toHaveCount(1);
  await page.waitForTimeout(500);
  expect(srv.posts).toHaveLength(1);
});

test("待っている間も書き続けられる", async ({ page }) => {
  await fakeServer(page);
  await page.route("**/app/api/ask.cgi?**", (route) => route.fulfill({ json: { asks: {} } })); // 返事がなかなか来ない
  await page.goto("./#token=test-token");
  await writeAndAsk(page);
  const ask = page.locator("article.memo.is-ask");
  await expect(ask.locator(".pending")).toContainText("返事はあとから届きます");
  await input(page).fill("待っている間に書いたメモ");
  await page.getByRole("button", { name: "記録" }).click();
  await expect(memos(page)).toHaveCount(3);
  await expect(input(page)).toHaveValue("");
});

test("返事を作れなかったときは知らせ、「もう一度」で頼み直せる", async ({ page }) => {
  const srv = await fakeServer(page, "error-first");
  await page.goto("./#token=test-token");
  await writeAndAsk(page);
  const pending = page.locator("article.memo.is-ask .pending");
  await expect(pending).toContainText("返事を作れませんでした（返事を作れなかった）");
  await pending.getByRole("button", { name: "もう一度" }).click();
  await expect(page.locator("article.memo.ai")).toHaveCount(1, { timeout: 10000 });
  expect(srv.posts.map((p) => p.retry ?? false)).toEqual([false, true]);
});

test("問いがまだサーバに届いていない（409）ときは、次に送ったあとで頼み直す", async ({ page }) => {
  const srv = await fakeServer(page, "not-yet");
  await page.goto("./#token=test-token");
  await writeAndAsk(page);
  await expect.poll(() => srv.posts.length).toBe(1);
  await expect(page.locator("article.memo.is-ask .pending")).toHaveText("相談しています…");
  await input(page).fill("もう1件");
  await page.getByRole("button", { name: "記録" }).click(); // 次の送信のあとで頼み直す
  await expect(page.locator("article.memo.ai")).toHaveCount(1, { timeout: 10000 });
  expect(srv.posts).toHaveLength(2);
});
