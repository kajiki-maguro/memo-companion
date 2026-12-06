// QR のページ（app/pwa/qr.html）の E2E。SSH の `tokens add` が出す URL を、パソコンのブラウザで開いたときの画面。
import { test, expect } from "@playwright/test";

const TOKEN = "abcDEF_123-xyz".padEnd(43, "Q");

test("トークンの URL を開くと QR が出て、アドレス欄からトークンが消える", async ({ page }) => {
  await page.goto(`qr.html#token=${TOKEN}`);
  await expect(page.getByRole("heading", { name: "スマホのカメラで読んでください" })).toBeVisible();
  const svg = page.locator("#qr svg");
  await expect(svg).toBeVisible();
  const box = await svg.boundingBox();
  expect(box.width).toBeGreaterThan(150); // スマホのカメラで読める大きさ
  expect(page.url()).not.toContain("#"); // アドレス欄と履歴にトークンを残さない
  expect(page.url()).not.toContain(TOKEN);
  await expect(page.locator("#msg")).toBeHidden();
});

test("QR の中身は、PWA のトップにトークンを付けた URL", async ({ page }) => {
  // qrcode.js に渡した文字列を横取りして確かめる（QR の画像そのものは読まない）
  await page.addInitScript(() => {
    window.__qrData = [];
    let real;
    Object.defineProperty(window, "qrcode", {
      configurable: true,
      get: () => (real ? (t, e) => { const q = real(t, e); const add = q.addData; q.addData = (d, m) => { window.__qrData.push(d); return add(d, m); }; return q; } : undefined),
      set: (v) => { real = v; },
    });
  });
  await page.goto(`qr.html#token=${TOKEN}`);
  const data = await page.evaluate(() => window.__qrData);
  expect(data).toEqual([new URL(`./#token=${TOKEN}`, page.url()).href]);
  expect(data[0]).not.toContain("qr.html");
});

test("トークンが無い・短いときは、作り直しを促す", async ({ page }) => {
  for (const hash of ["", "#token=short", "#token=bad*chars" + "x".repeat(30)]) {
    await page.goto(`qr.html${hash}`);
    await expect(page.getByRole("heading", { name: "QR を出せませんでした" })).toBeVisible();
    await expect(page.locator("#msg")).toContainText("最後まで全部コピー");
    await expect(page.locator("#qr svg")).toHaveCount(0);
  }
});
