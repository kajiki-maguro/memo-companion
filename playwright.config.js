// PWA の E2E テスト。iPhone の実機がなくても、Safari と同じ WebKit で画面と操作を確かめる。
// ホーム画面への追加・キーボード・ファイルの選び方・保存データの扱いは、実機でしか確かめられない（docs/pwa.md「実機で確かめること」）。
import { defineConfig, devices } from "@playwright/test";

const PORT = 8766;

export default defineConfig({
  testDir: "tests/e2e",
  testMatch: "*.spec.js",
  fullyParallel: true,
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}/app/pwa/`,
    locale: "ja-JP",
    timezoneId: "Asia/Tokyo",
    trace: "retain-on-failure",
  },
  projects: [
    // iPhone（WebKit）。`npx playwright install webkit` が必要。
    { name: "iphone-webkit", use: { ...devices["iPhone 13"] } },
    // Android（Chromium 系）。ダウンロードを省くため、入っている Chrome を使う。
    { name: "android-chrome", use: { ...devices["Pixel 7"], channel: "chrome" } },
  ],
  webServer: {
    command: `node tests/e2e/serve.js ${PORT}`,
    url: `http://127.0.0.1:${PORT}/app/pwa/`,
    reuseExistingServer: !process.env.CI,
  },
});
