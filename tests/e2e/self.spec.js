// 自分像の提案と承認の E2E（ADR 0006）。サーバ（app/api/me.cgi）は page.route で代わりを置く。
import { test, expect } from "@playwright/test";
import { fileURLToPath } from "node:url";

const DUMMY = ["2026-10.md", "2026-11.md"].map((f) =>
  fileURLToPath(new URL(`../../samples/dummy-persona/memos/${f}`, import.meta.url)));
const toast = (page) => page.locator("#toast");

// WebKit では、Service Worker が管理している画面の通信を page.route で横取りできない（pwa.spec.js と同じ）。
test.use({ serviceWorkers: "block" });

const CARDS = [
  { id: "p-20261128-2040-01", section: "価値観", status: "pending", unknown: [],
    text: "あなたは **作業の快適さ** を大事にしている。\n  - 例：治具の角を削った [m-20261019-1630]、新治具 [m-20261026-1650]",
    evidence: ["m-20261019-1630", "m-20261026-1650"] },
  { id: "p-20261128-2040-02", section: "癖", status: "pending", unknown: ["m-20261099-0000"],
    text: "**疲れた日 → 動画 → 自己批判** [m-20261023-2030] [m-20261099-0000]", evidence: ["m-20261023-2030"] },
  { id: "p-20261128-2040-03", section: "関心・迷っていること", status: "pending", unknown: [],
    text: "社内公募はまだ決めていない（予定） [m-20261106-2130]", evidence: ["m-20261106-2130"] },
];

/** サーバの代わり。決めた内容を覚えて、決めたあとの状態を返す。 */
async function fakeServer(page) {
  const srv = { pending: CARDS.map((c) => ({ ...c })), me: [], posts: [], userMdReads: 0 };
  await page.route("**/app/api/memos.cgi", (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: { memos: [] } });
    const { memos } = route.request().postDataJSON();
    return route.fulfill({ json: { saved: memos.map((m) => m.id), already: [], rejected: [] } });
  });
  await page.route("**/app/api/me.cgi**", async (route) => {
    const req = route.request();
    if (req.headers()["x-memo-token"] !== "test-token") return route.fulfill({ status: 401, json: { error: "x" } });
    if (req.method() === "GET" && req.url().includes("file=USER.md")) {
      srv.userMdReads += 1;
      const body = "# USER.md\n\n" + srv.me.map((i) => `## ${i.section}\n\n- ${i.text}\n`).join("\n");
      return route.fulfill({ body, contentType: "text/markdown; charset=utf-8" });
    }
    if (req.method() === "POST") {
      const d = req.postDataJSON();
      srv.posts.push(d);
      const [c] = srv.pending.splice(srv.pending.findIndex((x) => x.id === d.id), 1);
      if (d.action !== "reject") {
        srv.me.push({
          section: c.section, id: c.id, date: "2026-11-28",
          how: d.action === "rephrase" ? "言い直し" : "承認", text: d.action === "rephrase" ? d.text : c.text,
        });
      }
    }
    return route.fulfill({ json: { pending: srv.pending, me: srv.me } });
  });
  return srv;
}

const closeDialog = (page) => page.locator("#self form[method=dialog] button").click();

test("提案の件数が出て、承認・言い直し・却下ができる", async ({ page }) => {
  const srv = await fakeServer(page);
  await page.goto("./#token=test-token");
  await page.getByRole("button", { name: "メニュー" }).click();
  await page.locator("#import").setInputFiles(DUMMY);
  await expect(toast(page)).toContainText("87 件を取り込みました");

  const bar = page.locator("#proposals-bar");
  await expect(bar).toContainText("提案が 3 件");
  await bar.getByRole("button", { name: "見る" }).click();

  const cards = page.locator("#self article.card");
  await expect(cards).toHaveCount(3);
  // ID と ** は本文から外し、根拠はボタンにする
  await expect(cards.first().locator(".card-text"))
    .toHaveText("あなたは 作業の快適さ を大事にしている。\n  - 例：治具の角を削った、新治具");
  await expect(cards.nth(1).locator(".warn")).toContainText("m-20261099-0000");

  // 根拠のボタンを押すと、この端末にあるメモの本文が出る
  const chips = cards.first().locator(".chip");
  await expect(chips).toHaveCount(2);
  await expect(chips.first()).toHaveText(/10月19日.*16:30/);
  await chips.first().click();
  const shown = cards.first().locator(".evidence-memo");
  await expect(shown).toBeVisible();
  await expect(shown).not.toHaveText(/この端末には無い/);

  await cards.first().getByRole("button", { name: "承認" }).click();
  await expect(toast(page)).toHaveText("承認しました");
  await expect(cards).toHaveCount(2);

  // 言い直す欄は空（AI の文を入れない）。空のままでは送らない
  await cards.nth(1).getByRole("button", { name: "言い直す" }).click();
  const ta = cards.nth(1).getByRole("textbox", { name: "言い直す文" });
  await expect(ta).toHaveValue("");
  await cards.nth(1).getByRole("button", { name: "この言葉で決める" }).click();
  await expect(ta).toBeFocused();
  expect(srv.posts).toHaveLength(1);
  await ta.fill("公募は、自分のために決めたい");
  await cards.nth(1).getByRole("button", { name: "この言葉で決める" }).click();
  await expect(cards).toHaveCount(1);

  await cards.first().getByRole("button", { name: "却下" }).click();
  await expect(cards).toHaveCount(0);
  await expect(page.locator("#self")).toContainText("待っている提案はありません");
  await expect(bar).toBeHidden();

  expect(srv.posts).toEqual([
    { id: "p-20261128-2040-01", action: "approve" },
    { id: "p-20261128-2040-03", action: "rephrase", text: "公募は、自分のために決めたい" },
    { id: "p-20261128-2040-02", action: "reject" },
  ]);
});

test("承認した自分像を見て、USER.md を書き出せる", async ({ page }) => {
  const srv = await fakeServer(page);
  await page.goto("./#token=test-token");
  await page.locator("#proposals-open").click();
  await page.locator("#self article.card").first().getByRole("button", { name: "承認" }).click();
  await expect(toast(page)).toHaveText("承認しました");
  await closeDialog(page);

  await page.getByRole("button", { name: "メニュー" }).click();
  await page.getByRole("button", { name: "承認した自分像を見る" }).click();
  await expect(page.locator("#self-title")).toHaveText("承認した自分像（1 件）");
  const done = page.locator("#self article.card.done");
  await expect(done.locator(".section")).toHaveText("価値観（2026-11-28 承認）");
  await expect(done.locator(".chip")).toHaveCount(2);
  await expect(done.locator(".chip").first()).toHaveText("m-20261019-1630"); // この端末に無いメモは ID のまま
  await closeDialog(page);

  await page.evaluate(() => { navigator.canShare = undefined; });
  await page.getByRole("button", { name: "メニュー" }).click();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: /USER\.md を書き出す/ }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("USER.md");
  const text = await (await download.createReadStream()).toArray().then((c) => Buffer.concat(c).toString("utf8"));
  expect(text).toContain("作業の快適さ");
  expect(srv.userMdReads).toBeGreaterThan(0); // 承認したときに先に読んでおく（iPhone の共有シートを遅らせない）
});

test("サーバにつないでいないときは、提案の帯を出さず、自分像は使えないと知らせる", async ({ page }) => {
  await page.goto("./");
  await page.getByRole("button", { name: "メニュー" }).click();
  await page.getByRole("button", { name: "承認した自分像を見る" }).click();
  await expect(toast(page)).toHaveText("サーバにつないでから使えます");
  await expect(page.locator("#proposals-bar")).toBeHidden();
});
