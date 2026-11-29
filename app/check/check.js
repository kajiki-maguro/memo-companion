// 確認モード（ステージングだけ。docs/staging.md）。人が実機で確かめる項目を、PWA の中で1つずつ回す。
//
// PWA の中に組み込むのは、iPhone ではホーム画面のアプリと Safari とで保存場所（localStorage・IndexedDB）が
// 分かれるため。別のページからは、ホーム画面のアプリの中の様子を読めない。
// 自動で分かること（ホーム画面から開いているか、Service Worker、保存の設定、共有シート、未送信の数、相談の待ち時間…）は
// 画面が自分で測って表示する。人は見た目と操作の結果だけを ○／× で付ける。結果は Markdown にして共有する。
import { fetchSelf, hasToken, isConnected } from "../pwa/sync.js";
import { shareOrDownload } from "../pwa/share.js";
import { BROWSERS, DEVICES, ITEMS, defaultBrowser, defaultDevice, itemsFor } from "./items.js?v=6";

const RESULTS_KEY = "memo-companion.check-results";
const DEVICE_KEY = "memo-companion.check-device";
const BROWSER_KEY = "memo-companion.check-browser";
const FIRST_KEY = "memo-companion.first-open";

function loadStore() {
  let raw = {};
  try { raw = JSON.parse(localStorage.getItem(RESULTS_KEY) ?? "{}"); } catch { raw = {}; }
  if (raw && raw.v === 2 && raw.browsers && typeof raw.browsers === "object") return raw;
  const legacy = {};
  if (raw && typeof raw === "object") {
    for (const [k, v] of Object.entries(raw)) {
      if (v && typeof v === "object") legacy[k] = v;
    }
  }
  return { v: 2, browsers: Object.keys(legacy).length ? { legacy } : {} };
}

const saveStore = (store) => localStorage.setItem(RESULTS_KEY, JSON.stringify(store));

function cssLink() {
  const l = document.createElement("link");
  l.rel = "stylesheet";
  l.href = new URL("./check.css?v=6", import.meta.url).href;
  document.head.append(l);
}

function safeArea() {
  const probe = document.createElement("div");
  probe.style.cssText = "position:fixed;visibility:hidden;padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)";
  document.body.append(probe);
  const cs = getComputedStyle(probe);
  const v = [cs.paddingTop, cs.paddingRight, cs.paddingBottom, cs.paddingLeft].map((x) => parseFloat(x) || 0);
  probe.remove();
  return v;
}

/** 自動で分かること。PWA の中の状態（メモ）は getMemos で受け取る。 */
export async function gatherFacts(getMemos) {
  const memos = getMemos();
  const asks = memos.filter((m) => m.author === "me" && m.text.startsWith("❓"));
  const byId = new Map(memos.map((m) => [m.id, m]));
  const waits = memos
    .filter((m) => m.author === "ai" && m.re && byId.has(m.re))
    .map((m) => Math.round((m.ts - byId.get(m.re).ts) / 1000))
    .slice(-5);
  let canShareFiles = false;
  try {
    canShareFiles = Boolean(navigator.canShare?.({ files: [new File(["x"], "x.md", { type: "text/markdown" })] }));
  } catch { /* 古いブラウザ */ }
  let persisted = null;
  try { persisted = await navigator.storage?.persisted?.() ?? null; } catch { /* 対応していない */ }
  let server = "つないでいない";
  if (isConnected()) {
    try {
      const s = await fetchSelf();
      server = `つながる（自分像の提案 ${s.pending.length} 件、承認済み ${s.me.length} 件）`;
    } catch (err) {
      server = `つながらない（${err.message}）`;
    }
  }
  if (!localStorage.getItem(FIRST_KEY)) localStorage.setItem(FIRST_KEY, new Date().toISOString());
  const first = new Date(localStorage.getItem(FIRST_KEY));
  return {
    at: new Date().toISOString(),
    ua: navigator.userAgent,
    standalone: matchMedia("(display-mode: standalone)").matches || navigator.standalone === true,
    sw: Boolean(navigator.serviceWorker?.controller),
    persisted,
    canShareFiles,
    dark: matchMedia("(prefers-color-scheme: dark)").matches,
    safeArea: safeArea(),
    viewport: `${innerWidth}×${innerHeight}`,
    online: navigator.onLine,
    token: hasToken(),
    tokenInUrl: /token=/.test(location.href),
    memos: memos.length,
    unsent: memos.filter((m) => m.author === "me" && !m.synced).length,
    asks: {
      waiting: asks.filter((m) => m.status === "waiting").length,
      asked: asks.filter((m) => m.status === "asked").length,
      answered: asks.filter((m) => m.status === "answered").length,
      error: asks.filter((m) => m.status === "error").length,
    },
    waits,
    server,
    daysSinceFirst: Math.floor((Date.now() - first.getTime()) / 86400000),
  };
}

const yesNo = (v) => (v === null || v === undefined ? "不明" : v ? "はい" : "いいえ");

/** 項目の横に出す、自動で分かったこと（1行）。 */
export function hint(key, f) {
  switch (key) {
    case "token": return `ログイン: ${yesNo(f.token)}／URL にトークンが残っている: ${yesNo(f.tokenInUrl)}`;
    case "standalone": return `ホーム画面から開いている: ${yesNo(f.standalone)}`;
    case "sw": return `Service Worker: ${yesNo(f.sw)}／電波: ${f.online ? "あり" : "なし"}`;
    case "unsent": return `メモ ${f.memos} 件、未送信 ${f.unsent} 件`;
    case "safeArea": return `余白（上・右・下・左）: ${f.safeArea.join("・")} px／画面 ${f.viewport}`;
    case "share": return `共有シートでファイルを渡せる: ${yesNo(f.canShareFiles)}`;
    case "server": return `サーバ: ${f.server}`;
    case "asks": return `相談: 待ち ${f.asks.waiting}・受付済み ${f.asks.asked}・返事あり ${f.asks.answered}・失敗 ${f.asks.error}／返事までの秒数（最近）: ${f.waits.join("、") || "なし"}`;
    case "persisted": return `保存を消されにくくする設定: ${yesNo(f.persisted)}／初めて開いてから ${f.daysSinceFirst} 日`;
    case "dark": return `ダークモード: ${yesNo(f.dark)}`;
    default: return "";
  }
}

export function toMarkdown(facts, results, items = ITEMS, deviceLabel = "全部") {
  const mark = { ok: "○", ng: "×", skip: "−" };
  const esc = (s) => String(s ?? "").replaceAll("|", "\\|").replaceAll("\n", " ");
  const lines = [
    `## 確認の結果（${deviceLabel}・${facts.at.slice(0, 16).replace("T", " ")}）`,
    "",
    `- 端末: ${facts.ua}`,
    `- ホーム画面から: ${yesNo(facts.standalone)}／Service Worker: ${yesNo(facts.sw)}／保存の設定: ${yesNo(facts.persisted)}／共有シート: ${yesNo(facts.canShareFiles)}／ダークモード: ${yesNo(facts.dark)}`,
    `- 余白: ${facts.safeArea.join("・")} px／画面 ${facts.viewport}`,
    `- メモ ${facts.memos} 件（未送信 ${facts.unsent}）／${hint("asks", facts)}`,
    `- ${hint("server", facts)}`,
    "",
    "| # | 確かめること | 結果 | 自動で分かったこと | メモ |",
    "|---|---|---|---|---|",
  ];
  for (const it of items) {
    const r = results[it.id] ?? {};
    lines.push(`| ${it.id} | ${esc(it.title)} | ${mark[r.result] ?? "未"} | ${esc(it.auto ? hint(it.auto, facts) : "")} | ${esc(r.note)} |`);
  }
  return lines.join("\n") + "\n";
}

export function initCheck({ getMemos }) {
  cssLink();
  const bar = document.querySelector("header.bar");
  const open = document.createElement("button");
  open.type = "button";
  open.id = "check-open";
  open.className = "check-open";
  open.textContent = "✓確認";
  open.title = "確認モード（ステージング）";
  bar.insertBefore(open, document.getElementById("menu-open"));

  const dialog = document.createElement("dialog");
  dialog.id = "check";
  dialog.innerHTML = `
    <h2>確認モード（ステージング）</h2>
    <p class="muted">上から順に試して、○ か × を付けてください。自動で分かることは、項目の下に出ています。最後に「結果を共有」で Markdown にします。</p>
    <p id="check-login" class="muted"></p>
    <div class="check-devices" role="group" aria-label="端末"></div>
    <p class="muted">ブラウザは自分で選ぶ。基本は Chrome。Comet は端末の表示が Chrome と同じになる。</p>
    <div class="check-devices" role="group" aria-label="ブラウザ"></div>
    <div class="check-actions"><button type="button" id="check-refresh" class="link">測り直す</button>
    <button type="button" id="check-export" class="record">結果を共有</button></div>
    <div id="check-list"></div>
    <form method="dialog"><button class="link">閉じる</button></form>`;
  document.body.append(dialog);
  const list = dialog.querySelector("#check-list");
  let facts = null;
  const [devices, browsers] = dialog.querySelectorAll(".check-devices");
  let device = localStorage.getItem(DEVICE_KEY) || defaultDevice(navigator.userAgent);
  let browser = localStorage.getItem(BROWSER_KEY) || defaultBrowser(navigator.userAgent);
  const deviceLabel = () => DEVICES.find((d) => d.id === device)?.label ?? "全部";
  const browserChoices = () => {
    const store = loadStore();
    return store.browsers.legacy
      ? [...BROWSERS, { id: "legacy", label: "以前の結果" }]
      : BROWSERS;
  };
  const browserLabel = () => browserChoices().find((b) => b.id === browser)?.label ?? "Chrome（基本）";

  function renderChoices(parent, rows, current, onPick) {
    const frag = document.createDocumentFragment();
    for (const row of rows) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = row.count == null ? row.label : `${row.label}（${row.count}）`;
      b.className = row.id === current ? "chosen" : "";
      b.setAttribute("aria-pressed", String(row.id === current));
      b.addEventListener("click", () => onPick(row.id));
      frag.append(b);
    }
    parent.replaceChildren(frag);
  }

  function render() {
    if (!browserChoices().some((b) => b.id === browser)) browser = "chrome";
    renderChoices(devices, DEVICES.map((d) => ({ ...d, count: itemsFor(d.id).length })), device, (id) => {
      device = id;
      localStorage.setItem(DEVICE_KEY, device);
      render();
    });
    renderChoices(browsers, browserChoices(), browser, (id) => {
      browser = id;
      localStorage.setItem(BROWSER_KEY, browser);
      render();
    });
    const results = loadStore().browsers[browser] ?? {};
    const login = dialog.querySelector("#check-login");
    if (facts) {
      login.textContent = facts.token
        ? "ログイン: はい。このブラウザはサーバに送れます。"
        : "ログイン: いいえ。このブラウザはサーバに送られません。スマホでログインしていても、この画面には入りません。";
    }
    const frag = document.createDocumentFragment();
    for (const it of itemsFor(device)) {
      const r = results[it.id] ?? {};
      const node = document.createElement("article");
      node.className = `check-item ${r.result ?? ""}`;
      node.dataset.id = it.id;
      const h = document.createElement("h3");
      h.textContent = `${it.id} ${it.title}`;
      const ol = document.createElement("ol");
      for (const s of it.steps) {
        const li = document.createElement("li");
        li.textContent = s;
        ol.append(li);
      }
      node.append(h, ol);
      if (it.auto && facts) {
        const a = document.createElement("div");
        a.className = "auto";
        a.textContent = `自動: ${hint(it.auto, facts)}`;
        node.append(a);
      }
      const row = document.createElement("div");
      row.className = "check-buttons";
      for (const [v, label] of [["ok", "○ できた"], ["ng", "× だめ"], ["skip", "− とばす"]]) {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = label;
        b.className = r.result === v ? "chosen" : "";
        b.addEventListener("click", () => {
          const store = loadStore();
          const cur = store.browsers[browser] ?? {};
          cur[it.id] = { ...(cur[it.id] ?? {}), result: v, at: new Date().toISOString() };
          store.browsers[browser] = cur;
          saveStore(store);
          render();
        });
        row.append(b);
      }
      const note = document.createElement("textarea");
      note.rows = 1;
      note.placeholder = "メモ（気づいたこと）";
      note.setAttribute("aria-label", `${it.id} のメモ`);
      note.value = r.note ?? "";
      note.addEventListener("change", () => {
        const store = loadStore();
        const cur = store.browsers[browser] ?? {};
        cur[it.id] = { ...(cur[it.id] ?? {}), note: note.value };
        store.browsers[browser] = cur;
        saveStore(store);
      });
      node.append(row, note);
      frag.append(node);
    }
    list.replaceChildren(frag);
  }

  async function refresh() {
    facts = await gatherFacts(getMemos);
    render();
  }

  open.addEventListener("click", async () => {
    document.getElementById("menu")?.close?.();
    render();
    dialog.showModal();
    await refresh();
  });
  dialog.querySelector("#check-refresh").addEventListener("click", refresh);
  dialog.querySelector("#check-export").addEventListener("click", async () => {
    if (!facts) await refresh();
    const stamp = facts.at.slice(0, 16).replace(/[-:T]/g, "");
    const heading = `${deviceLabel()}・${browserLabel()}`;
    await shareOrDownload(`check-${stamp}.md`, toMarkdown(facts, loadStore().browsers[browser] ?? {}, itemsFor(device), heading));
  });
  gatherFacts(getMemos).then((f) => { facts = f; }).catch(() => {});
}
