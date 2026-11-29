// 確認モード（ステージングだけ。app/check/）の E2E。手元では ?check で開く。
import { test, expect } from "@playwright/test";

const toast = (page) => page.locator("#toast");

test("本番の場所では「✓確認」を出さない", async ({ page }) => {
  await page.goto("./");
  await expect(page.locator("#empty")).toBeVisible();
  await page.waitForTimeout(300);
  await expect(page.locator("#check-open")).toHaveCount(0);
});

test("項目に ○× とメモを付けると残り、結果を Markdown で書き出せる", async ({ page }) => {
  await page.goto("./?check");
  await page.getByRole("textbox", { name: "メモ" }).fill("確認用のメモ");
  await page.getByRole("button", { name: "記録" }).click();
  await expect(toast(page)).toHaveText("保存しました");

  await page.locator("#check-open").click();
  const dialog = page.locator("#check");
  await expect(dialog).toBeVisible();
  // 自動で分かること（ここではログインしていない、ホーム画面からではない）
  const s4 = dialog.locator('article[data-id="S4"]');
  await expect(s4.locator(".auto")).toHaveText("自動: メモ 1 件、未送信 1 件");
  await expect(dialog.locator('article[data-id="P2"] .auto')).toHaveText("自動: ホーム画面から開いている: いいえ");
  await expect(dialog.locator('article[data-id="S3"] .auto')).toContainText("ログイン: いいえ");

  await s4.getByRole("button", { name: "× だめ" }).click();
  await expect(s4).toHaveClass(/ng/);
  await s4.getByRole("textbox", { name: "S4 のメモ" }).fill("● が消えない | 3回試した");
  await s4.getByRole("textbox", { name: "S4 のメモ" }).blur();
  await dialog.locator('article[data-id="P4"]').getByRole("button", { name: "○ できた" }).click();

  // 閉じて開き直しても残る
  await page.reload();
  await page.locator("#check-open").click();
  await expect(page.locator('#check article[data-id="S4"]')).toHaveClass(/ng/);
  await expect(page.locator('#check article[data-id="S4"] textarea')).toHaveValue("● が消えない | 3回試した");

  await page.evaluate(() => { navigator.canShare = undefined; });
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "結果を共有" }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/^check-\d{12}\.md$/);
  const text = await (await download.createReadStream()).toArray().then((c) => Buffer.concat(c).toString("utf8"));
  expect(text).toMatch(/^## 確認の結果（\d{4}-\d{2}-\d{2} \d{2}:\d{2}）/);
  expect(text).toContain("| S4 | 1件記録すると、時刻の横の ● が消える | × | メモ 1 件、未送信 1 件 | ● が消えない \\| 3回試した |");
  expect(text).toContain("| P4 | 入力欄をタップしても、キーボードで入力欄やボタンが隠れない | ○ |");
  expect(text).toContain("| S12 |");
  expect(text).toMatch(/\| S12 \| .* \| 未 \|/);
});
