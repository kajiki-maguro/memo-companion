// PWA の E2E テスト（iPhone=WebKit / Android=Chrome）。
// 実行: npx playwright test   （初回だけ npx playwright install webkit）
import { test, expect } from "@playwright/test";
import { fileURLToPath } from "node:url";

const DUMMY = ["2026-10.md", "2026-11.md"].map((f) =>
  fileURLToPath(new URL(`../../samples/dummy-persona/memos/${f}`, import.meta.url)));

const input = (page) => page.getByRole("textbox", { name: "メモ" });
const memos = (page) => page.locator("article.memo");
const toast = (page) => page.locator("#toast");

async function importDummy(page) {
  await page.getByRole("button", { name: "メニュー" }).click();
  await page.locator("#import").setInputFiles(DUMMY);
  await expect(toast(page)).toContainText("87 件を取り込みました");
}

test.beforeEach(async ({ page }) => {
  await page.goto("./");
  await expect(page.locator("#empty")).toBeVisible();
});

test("空のときは案内が出て、入力欄がある", async ({ page }) => {
  await expect(input(page)).toBeVisible();
  await expect(page.getByRole("button", { name: "記録" })).toBeVisible();
  await expect(page.locator("#cont-banner")).toBeHidden();
});

test("記録すると表示され、開き直しても残る", async ({ page }) => {
  await input(page).fill("朝ごはんを食べた");
  await page.getByRole("button", { name: "記録" }).click();
  await expect(toast(page)).toHaveText("保存しました");
  await expect(memos(page)).toHaveCount(1);
  await expect(input(page)).toHaveValue("");

  await page.reload();
  await expect(memos(page)).toHaveCount(1);
  await expect(memos(page).first()).toContainText("朝ごはんを食べた");
  await expect(memos(page).first().locator(".unsent")).toHaveCount(1);
});

test("空のままでは記録しない", async ({ page }) => {
  await input(page).fill("   ");
  await page.getByRole("button", { name: "記録" }).click();
  await expect(memos(page)).toHaveCount(0);
});

test("相談は ❓ を付けて保存し、送信待ちと表示する", async ({ page }) => {
  await input(page).fill("夜更かしが増えてる。どうしたら？");
  await page.getByRole("button", { name: /相談/ }).click();
  const m = memos(page).last();
  await expect(m.locator(".bubble")).toHaveText("❓夜更かしが増えてる。どうしたら？");
  await expect(m.locator(".pending")).toHaveText("相談は、サーバとつながったら送ります");
});

test("続けて書くと、前のメモにつながった新しいメモになる", async ({ page }) => {
  await input(page).fill("会議で緊張しなかった");
  await page.getByRole("button", { name: "記録" }).click();
  await memos(page).first().click();
  await page.getByRole("button", { name: "続けて書く" }).click();
  await expect(page.locator("#cont-banner")).toBeVisible();
  await input(page).fill("準備したのがよかった");
  await page.getByRole("button", { name: "記録" }).click();

  await expect(memos(page)).toHaveCount(2);
  await expect(memos(page).first().locator(".bubble")).toHaveText("会議で緊張しなかった"); // 前のメモは変わらない
  await expect(memos(page).last().locator(".cont")).toContainText("のメモに続けて");
  await expect(page.locator("#cont-banner")).toBeHidden();
});

test("書きかけの文は開き直しても残る", async ({ page }) => {
  await input(page).fill("書きかけ");
  await page.reload();
  await expect(input(page)).toHaveValue("書きかけ");
});

test("ダミー人物を取り込むと、直近7日分だけ描いて前を読める", async ({ page }) => {
  await importDummy(page);
  await expect(page.locator(".day")).toHaveCount(7);
  await expect(page.locator(".day h2").last()).toHaveText("11月8日（日）");

  // 上端までスクロールすると7日分だけ増える（一度に全部は読まない）
  await page.locator("#timeline").evaluate((el) => { el.scrollTop = 0; });
  await expect(page.locator(".day")).toHaveCount(14);
  await page.waitForTimeout(300);
  await expect(page.locator(".day")).toHaveCount(14);

  // ボタンでも読める。全部読んだらボタンは消える
  await page.locator("#older-btn").evaluate((b) => b.click());
  await expect(page.locator(".day")).toHaveCount(21);
  await expect(page.locator("#older")).toBeHidden();

  // 同じファイルをもう一度取り込んでも増えない
  await page.getByRole("button", { name: "メニュー" }).click();
  await page.locator("#import").setInputFiles(DUMMY);
  await expect(toast(page)).toContainText("0 件を取り込みました");
});

test("AI の返事は3行で折りたたみ、タップで開く。「メモだけ」で隠す", async ({ page }) => {
  await importDummy(page);
  const ai = page.locator("article.memo.ai").last();
  const bubble = ai.locator(".bubble");
  await ai.scrollIntoViewIfNeeded();
  const closed = (await bubble.boundingBox()).height;
  await bubble.click();
  const opened = (await bubble.boundingBox()).height;
  expect(opened).toBeGreaterThan(closed);

  await page.getByLabel("メモだけ").check();
  await expect(page.locator("article.memo.ai")).toHaveCount(1); // DOM にはあるが
  await expect(ai).toBeHidden(); // 見えない
});

test("書き出すと、取り込める形の Markdown になる（共有シートが無いときはダウンロード）", async ({ page }) => {
  await page.evaluate(() => { navigator.canShare = undefined; });
  await input(page).fill("### 見出しに見える行");
  await page.getByRole("button", { name: "記録" }).click();
  await page.getByRole("button", { name: "メニュー" }).click();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "メモを書き出す（Markdown）" }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/^memos-\d{8}\.md$/);
  const text = await (await download.createReadStream()).toArray().then((c) => Buffer.concat(c).toString("utf8"));
  expect(text).toMatch(/^# メモ \d{4}-\d{2}\n/);
  expect(text).toMatch(/^### \d{4}-\d{2}-\d{2} \d{2}:\d{2} \| m-\d{8}-\d{4} \| me$/m);
  expect(text).toContain("\\### 見出しに見える行");
});

test("共有シートが使えるときは、ファイルを共有シートに渡す（iPhone の書き出し）", async ({ page }) => {
  await page.evaluate(() => {
    window.__shared = [];
    navigator.canShare = (d) => Array.isArray(d?.files) && d.files.length > 0;
    navigator.share = async (d) => { window.__shared.push({ name: d.files[0].name, text: await d.files[0].text() }); };
  });
  await input(page).fill("共有するメモ");
  await page.getByRole("button", { name: "記録" }).click();
  await page.getByRole("button", { name: "メニュー" }).click();
  await page.getByRole("button", { name: "メモを書き出す（Markdown）" }).click();
  await expect.poll(() => page.evaluate(() => window.__shared.length)).toBe(1);
  const shared = await page.evaluate(() => window.__shared[0]);
  expect(shared.name).toMatch(/^memos-\d{8}\.md$/);
  expect(shared.text).toContain("共有するメモ");
});

test("横にはみ出さない（ノッチの余白を含む）", async ({ page }) => {
  await importDummy(page);
  const { sw, cw } = await page.evaluate(() => ({
    sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
  }));
  expect(sw).toBeLessThanOrEqual(cw);
  // 入力欄と2つのボタンが画面の中に収まっている
  const vw = page.viewportSize().width;
  for (const name of [/相談/, "記録"]) {
    const box = await page.getByRole("button", { name }).boundingBox();
    expect(box.x + box.width).toBeLessThanOrEqual(vw);
  }
});

test("入力欄の文字は16px以上（iPhone で入力時に拡大されないため）", async ({ page }) => {
  const size = await input(page).evaluate((el) => parseFloat(getComputedStyle(el).fontSize));
  expect(size).toBeGreaterThanOrEqual(16);
});

test("一度開けば、電波がなくても開ける（Service Worker）", async ({ page, context }) => {
  const ok = await page.evaluate(async () => {
    if (!("serviceWorker" in navigator)) return false;
    await navigator.serviceWorker.ready;
    return true;
  });
  test.skip(!ok, "このブラウザでは Service Worker を確かめられない");
  await page.reload(); // SW の管理下で開き直して、画面のファイルを端末に置く
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);

  await context.setOffline(true);
  await page.reload();
  await expect(input(page)).toBeVisible();
  await input(page).fill("電波なしで書いた");
  await page.getByRole("button", { name: "記録" }).click();
  await expect(memos(page)).toHaveCount(1);
  await context.setOffline(false);
});

test.describe("サーバへの送信", () => {
  // WebKit では、Service Worker が管理している画面の通信を page.route で横取りできない。
  // sw.js は POST に触らないので、ここだけ Service Worker を止めて確かめる。
  test.use({ serviceWorkers: "block" });

  test("トークンを受け取ると、記録をサーバに送り、送信済みにする", async ({ page }) => {
    // サーバ（app/api/memos.cgi）の代わり。届いた本文を覚えて、saved を返す
    const got = [];
    await page.route("**/app/api/memos.cgi", async (route) => {
      const req = route.request();
      if (req.method() === "GET") return route.fulfill({ json: { memos: [] } });
      if (req.headers()["x-memo-token"] !== "test-token") return route.fulfill({ status: 401, json: { error: "x" } });
      const { memos } = req.postDataJSON();
      got.push(...memos);
      return route.fulfill({ json: { saved: memos.map((m) => m.id), already: [], rejected: [] } });
    });
    await page.goto("./#token=test-token");
    await expect(page).not.toHaveURL(/token=/); // URL からトークンを消す

    await input(page).fill("サーバに届くメモ");
    await page.getByRole("button", { name: "記録" }).click();
    await expect(memos(page).first().locator(".unsent")).toHaveCount(0);
    expect(got).toHaveLength(1);
    expect(got[0]).toMatchObject({ author: "me", text: "サーバに届くメモ", tz: 540 });
    expect(got[0].id).toMatch(/^m-\d{8}-\d{4}$/);
    expect(got[0]).not.toHaveProperty("synced");

    await page.reload();
    await expect(memos(page).first().locator(".unsent")).toHaveCount(0);
  });

  test("サーバに届かないときは、未送信のまま残す", async ({ page }) => {
    await page.route("**/app/api/memos.cgi", (route) => {
      if (route.request().method() === "GET") return route.fulfill({ json: { memos: [] } });
      return route.fulfill({ status: 500, json: { error: "x" } });
    });
    await page.goto("./#token=test-token");
    await input(page).fill("あとで送るメモ");
    await page.getByRole("button", { name: "記録" }).click();
    await expect(toast(page)).toHaveText("保存しました");
    await expect(memos(page).first().locator(".unsent")).toHaveCount(1);
  });

  test("他の端末の本人のメモを足し、同じ ID の文は変えない", async ({ page }) => {
    const remote = { id: "m-20261101-0810", at: "2026-11-01 08:10", author: "me", text: "別の端末で書いた" };
    await page.route("**/app/api/memos.cgi", (route) => {
      if (route.request().method() === "GET") {
        return route.fulfill({ json: { memos: [
          remote,
          { ...remote, text: "書き換わった文" },
          { id: "a-20261101-0811", at: "2026-11-01 08:11", author: "ai", text: "返事は足さない" },
        ] } });
      }
      const { memos: got } = route.request().postDataJSON();
      return route.fulfill({ json: { saved: got.map((m) => m.id), already: [], rejected: [] } });
    });
    // beforeEach で既に開いているので、クエリを付けて読み直す（ハッシュだけでは起動し直さない）
    await page.goto("./?pull=1#token=test-token");
    await expect(memos(page)).toHaveCount(1);
    await expect(memos(page).first()).toContainText("別の端末で書いた");
    await page.reload();
    await expect(memos(page)).toHaveCount(1);
    await expect(memos(page).first()).not.toContainText("書き換わった文");
    await expect(memos(page).first()).not.toContainText("返事は足さない");
  });
});
