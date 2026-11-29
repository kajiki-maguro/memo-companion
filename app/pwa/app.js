// 「記録」と「相談」を1つのタイムラインに並べる画面。記録はまず端末に保存し、サーバ（Python CGI）へはあとから送る。
// 相談の返事はサーバが作り、あとから差し込む（原則6「待たせない」。ADR 0007）。
import {
  compareMemos, dayKey, dayLabel, hm, isAsk, makeId, parseMarkdown, toMarkdownByMonth, ymd,
} from "./format.js";
import { addMany, allMemos, askPersist, clearAll, putMemo } from "./store.js";
import { fetchAnswers, hasToken, isConnected, pullMemos, pushMemos, requestAnswer } from "./sync.js";
import { displayText, evidenceNode, idsIn } from "./evidence.js";
import { shareOrDownload } from "./share.js";
import { initSelf } from "./self.js";

const DAYS_PER_PAGE = 7; // 最初は直近7日分（メモのある日）だけ描く
const DRAFT_KEY = "memo-companion:draft";

const $ = (id) => document.getElementById(id);
const el = {
  timeline: $("timeline"), days: $("days"), older: $("older"), olderBtn: $("older-btn"), empty: $("empty"),
  form: $("form"), input: $("input"), ask: $("ask"),
  contBanner: $("cont-banner"), contLabel: $("cont-label"), contCancel: $("cont-cancel"),
  memoOnly: $("memo-only"), toast: $("toast"),
  menu: $("menu"), menuOpen: $("menu-open"), statusLine: $("status-line"), loginLine: $("login-line"),
  exportBtn: $("export"), importInput: $("import"), clearBtn: $("clear"),
};

const state = {
  memos: [],        // compareMemos の順
  shownDays: DAYS_PER_PAGE,
  contOf: null,     // 「続けて書く」の相手のメモ
  seq: 0,
};

// ---- 描画 ----------------------------------------------------------------

function groupByDay(memos) {
  const days = new Map();
  for (const m of memos) {
    const k = dayKey(m.ts);
    if (!days.has(k)) days.set(k, []);
    days.get(k).push(m);
  }
  return days;
}

function memoNode(m, byId) {
  const node = document.createElement("article");
  node.className = `memo ${m.author}${isAsk(m) ? " is-ask" : ""}`;
  node.dataset.id = m.id;

  if (m.cont && byId.has(m.cont)) {
    const c = document.createElement("div");
    c.className = "cont";
    c.textContent = `↳ ${hm(new Date(byId.get(m.cont).ts))} のメモに続けて`;
    node.append(c);
  }

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  // 本文は必ず textContent で入れる（HTML として解釈しない）。AI の返事の [m-…] は根拠のボタンにする
  bubble.textContent = m.author === "ai" ? displayText(m.text) : m.text;
  node.append(bubble);
  const cited = m.author === "ai" ? idsIn(m.text) : [];

  const meta = document.createElement("div");
  meta.className = "meta";
  const time = document.createElement("time");
  time.dateTime = new Date(m.ts).toISOString();
  time.textContent = `${m.author === "ai" ? "🤖 " : ""}${hm(new Date(m.ts))}`;
  meta.append(time);
  if (m.author === "me" && !m.synced) {
    const u = document.createElement("span");
    u.className = "unsent";
    u.title = "まだサーバに送っていません（この端末には保存済み）";
    meta.append(u);
  }
  if (cited.length) {
    const hint = document.createElement("span");
    hint.className = "cited";
    hint.textContent = `根拠のメモ ${cited.length}件 ▾`;
    meta.append(hint);
  }
  if (m.author === "me") {
    const actions = document.createElement("span");
    actions.className = "actions";
    const b = document.createElement("button");
    b.type = "button";
    b.className = "link";
    b.textContent = "続けて書く";
    b.addEventListener("click", (e) => { e.stopPropagation(); startCont(m); });
    actions.append(b);
    meta.append(actions);
  }
  node.append(meta);
  if (cited.length) node.append(evidenceNode(cited, (id) => byId.get(id), memoLabel));

  if (isAsk(m) && ["waiting", "asked", "error"].includes(m.status)) node.append(askStatusNode(m));

  node.addEventListener("click", () => node.classList.toggle("open"));
  return node;
}

const memoLabel = (m) => `${dayLabel(dayKey(m.ts))} ${hm(new Date(m.ts))}`;

function askStatusNode(m) {
  const p = document.createElement("div");
  p.className = "pending";
  if (m.status === "error") {
    p.classList.add("failed");
    p.textContent = `返事を作れませんでした${m.error ? `（${m.error}）` : ""}`;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "link";
    b.textContent = "もう一度";
    b.addEventListener("click", (e) => { e.stopPropagation(); retryAsk(m); });
    p.append(" ", b);
  } else if (!isConnected()) {
    p.textContent = "相談は、サーバとつながったら送ります";
  } else {
    p.textContent = m.status === "asked" ? "相談しています…（返事はあとから届きます。書き続けて大丈夫です）" : "相談しています…";
  }
  return p;
}

function render({ keepScroll = false } = {}) {
  const fromBottom = el.timeline.scrollHeight - el.timeline.scrollTop;
  const byId = new Map(state.memos.map((m) => [m.id, m]));
  const days = groupByDay(state.memos);
  const keys = [...days.keys()];
  const shown = keys.slice(-state.shownDays);

  const frag = document.createDocumentFragment();
  for (const k of shown) {
    const sec = document.createElement("section");
    sec.className = "day";
    const h = document.createElement("h2");
    h.textContent = dayLabel(k);
    sec.append(h);
    for (const m of days.get(k)) sec.append(memoNode(m, byId));
    frag.append(sec);
  }
  el.days.replaceChildren(frag);
  el.older.hidden = keys.length <= shown.length;
  el.empty.hidden = state.memos.length > 0;

  if (keepScroll) el.timeline.scrollTop = el.timeline.scrollHeight - fromBottom;
  else el.timeline.scrollTop = el.timeline.scrollHeight;
}

function showOlder() {
  state.shownDays += DAYS_PER_PAGE;
  render({ keepScroll: true });
}

let toastTimer = 0;
function toast(msg) {
  el.toast.textContent = msg;
  el.toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.toast.hidden = true; }, 1800);
}

// ---- 記録 ----------------------------------------------------------------

function startCont(m) {
  state.contOf = m;
  el.contLabel.textContent = `↳ ${dayLabel(dayKey(m.ts))} ${hm(new Date(m.ts))} のメモに続けて書く`;
  el.contBanner.hidden = false;
  el.input.focus();
}

function stopCont() {
  state.contOf = null;
  el.contBanner.hidden = true;
}

async function record(asAsk) {
  let text = el.input.value.replace(/\s+$/, "");
  if (!text.trim()) { el.input.focus(); return; }
  if (asAsk && !text.startsWith("❓")) text = `❓${text}`;

  const ts = Date.now();
  const memo = {
    id: makeId(ts, "me", new Set(state.memos.map((m) => m.id))),
    ts,
    seq: state.seq++,
    author: "me",
    text,
    synced: false,
  };
  if (state.contOf) memo.cont = state.contOf.id;
  if (asAsk) memo.status = "waiting";

  // 先に画面へ出す。保存に失敗したら知らせて書いた文を戻す。
  state.memos.push(memo);
  el.input.value = "";
  localStorage.removeItem(DRAFT_KEY);
  autosize();
  stopCont();
  render();
  try {
    await putMemo(memo);
    toast(asAsk && !isConnected() ? "保存しました。相談はつながったら送ります" : "保存しました");
    if (state.memos.length === 1) askPersist();
  } catch (err) {
    state.memos = state.memos.filter((m) => m !== memo);
    el.input.value = text;
    render();
    toast(`保存できませんでした: ${err?.message ?? err}`);
  }
  el.input.focus();
  trySync();
}

async function trySync() {
  const pending = state.memos.filter((m) => m.author === "me" && !m.synced);
  const done = new Set(await pushMemos(pending));
  let changed = false;
  if (done.size > 0) {
    for (const m of state.memos) {
      if (done.has(m.id)) { m.synced = true; await putMemo(m); }
    }
    changed = true;
  }
  // 他の端末で書いた本人のメモ。同じ ID は上書きしない（編集の同期はしない）。AI の返事は取らない。
  const incoming = await pullMemos();
  if (incoming.length > 0) {
    const have = new Set(state.memos.map((m) => m.id));
    const fresh = [];
    for (const m of incoming) {
      if (have.has(m.id)) continue; // 既にある文は変えない
      have.add(m.id);
      fresh.push(m);
    }
    for (const m of fresh) m.seq = state.seq++;
    if ((await addMany(fresh)) > 0) {
      state.memos.push(...fresh);
      state.memos.sort(compareMemos);
      changed = true;
    }
  }
  if (changed) render({ keepScroll: true });
  await askPending();
}

// ---- 相談の返事（ask.cgi） -------------------------------------------------------
// 状態: waiting（まだ頼んでいない）→ asked（サーバが受け付けた）→ answered ／ error

const nearBottom = () => el.timeline.scrollHeight - el.timeline.scrollTop - el.timeline.clientHeight < 80;

async function applyAnswer(q, res) {
  if (res.status === "done" && res.reply) {
    if (!state.memos.some((m) => m.id === res.reply.id)) {
      const reply = { ...res.reply, author: "ai", seq: state.seq++, synced: true };
      state.memos.push(reply);
      state.memos.sort(compareMemos);
      await putMemo(reply);
    }
    q.status = "answered";
    delete q.error;
  } else if (res.status === "error") {
    q.status = "error";
    q.error = res.error ?? "";
  } else if (res.status === "none") {
    q.status = "waiting"; // サーバに受け付けが無い（消えた）→ 頼み直す
  } else {
    q.status = "asked";
  }
  await putMemo(q);
}

async function askPending() {
  if (!isConnected()) return;
  const todo = state.memos.filter((m) => isAsk(m) && m.synced && m.status === "waiting");
  let changed = false;
  for (const q of todo) {
    try {
      await applyAnswer(q, await requestAnswer(q.id));
      changed = true;
    } catch (err) {
      // 409 はまだサーバに届いていない（次に送ったあとで頼む）。status が無いのは電波・サーバに届かない
      if (err.status && err.status !== 409) {
        await applyAnswer(q, { status: "error", error: err.message });
        changed = true;
      }
    }
  }
  if (changed) render({ keepScroll: !nearBottom() });
  schedulePoll(true);
}

async function retryAsk(q) {
  try {
    await applyAnswer(q, await requestAnswer(q.id, { retry: true }));
  } catch (err) {
    toast(`頼めませんでした: ${err.message}`);
    return;
  }
  render({ keepScroll: true });
  schedulePoll(true);
}

const POLL_FIRST = 3000;
const POLL_MAX = 15000;
let pollTimer = 0;
let pollDelay = POLL_FIRST;

function schedulePoll(reset = false) {
  clearTimeout(pollTimer);
  if (reset) pollDelay = POLL_FIRST;
  if (!state.memos.some((m) => isAsk(m) && m.status === "asked")) return;
  pollTimer = setTimeout(poll, pollDelay);
}

async function poll() {
  if (document.hidden || !isConnected()) return; // 画面に戻ったとき・電波が戻ったときにまた始める
  const asked = state.memos.filter((m) => isAsk(m) && m.status === "asked");
  let res;
  try {
    res = await fetchAnswers(asked.map((m) => m.id));
  } catch {
    pollDelay = Math.min(pollDelay * 2, POLL_MAX);
    schedulePoll();
    return;
  }
  let changed = false;
  for (const q of asked) {
    const r = res[q.id];
    if (r && !["queued", "running"].includes(r.status)) { await applyAnswer(q, r); changed = true; }
  }
  if (changed) {
    render({ keepScroll: !nearBottom() });
    if (asked.some((q) => q.status === "answered")) toast("相談の返事が届きました");
  } else {
    pollDelay = Math.min(pollDelay * 1.5, POLL_MAX);
  }
  schedulePoll();
}

function autosize() {
  el.input.style.height = "auto";
  el.input.style.height = `${el.input.scrollHeight + 2}px`;
}

// ---- メニュー（書き出し・取り込み） ------------------------------------------

function loginText() {
  if (!hasToken()) return "ログインしていません。このブラウザのメモはサーバに送られません。";
  if (!navigator.onLine) return "ログインしています。いまは電波がないので、戻り次第送ります。";
  return "";
}

function updateStatus() {
  const unsent = state.memos.filter((m) => m.author === "me" && !m.synced).length;
  const login = loginText();
  // 古い index.html が残っていると login-line が無い。ここで落とすと、メモは出ているのに
  // 「起動できませんでした」となり、「✓確認」も付かない。
  if (el.loginLine) {
    el.loginLine.hidden = !login;
    el.loginLine.textContent = login;
  }
  if (el.statusLine) {
    el.statusLine.textContent =
      `この端末のメモ ${state.memos.length} 件（未送信 ${unsent} 件）。` +
      (login || "サーバにつながっています。");
  }
}

async function exportAll() {
  if (state.memos.length === 0) { toast("書き出すメモがありません"); return; }
  const months = toMarkdownByMonth(state.memos);
  const text = Object.keys(months).sort().map((k) => months[k]).join("\n");
  // iPhone は共有シート（「ファイルに保存」など）、使えないブラウザはダウンロード
  await shareOrDownload(`memos-${ymd(new Date()).replaceAll("-", "")}.md`, text);
}

async function importFiles(files) {
  let parsed = [];
  for (const f of files) parsed = parsed.concat(parseMarkdown(await f.text()));
  if (parsed.length === 0) { toast("メモが見つかりませんでした（### 日時 | ID | me の形）"); return; }
  const added = await addMany(parsed);
  await load();
  toast(`${added} 件を取り込みました${parsed.length > added ? `（${parsed.length - added} 件は取り込み済み）` : ""}`);
}

// ---- 起動 ----------------------------------------------------------------

async function load() {
  state.memos = (await allMemos()).sort(compareMemos);
  state.seq = state.memos.reduce((n, m) => Math.max(n, (m.seq ?? 0) + 1), 0);
  render();
}

function bind() {
  el.form.addEventListener("submit", (e) => { e.preventDefault(); record(false); });
  el.ask.addEventListener("click", () => record(true));
  el.input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); record(false); }
  });
  el.input.addEventListener("input", () => {
    autosize();
    localStorage.setItem(DRAFT_KEY, el.input.value);
  });
  el.contCancel.addEventListener("click", stopCont);
  el.olderBtn.addEventListener("click", showOlder);
  // 上端までスクロールしたら前の分を読む。読んだあとは keepScroll で位置を保つので、続けて読み込まない。
  el.timeline.addEventListener("scroll", () => {
    if (el.timeline.scrollTop < 80 && !el.older.hidden) showOlder();
  }, { passive: true });

  el.memoOnly.addEventListener("change", () => {
    el.days.classList.toggle("hide-ai", el.memoOnly.checked);
  });

  el.menuOpen.addEventListener("click", () => { updateStatus(); el.menu.showModal(); });
  el.exportBtn.addEventListener("click", exportAll);
  el.importInput.addEventListener("change", async () => {
    const files = [...el.importInput.files];
    el.importInput.value = "";
    el.menu.close();
    if (files.length) await importFiles(files);
  });
  el.clearBtn.addEventListener("click", async () => {
    if (!confirm("この端末のメモを全部消します。サーバに送っていないメモは戻せません。先に書き出しましたか？")) return;
    await clearAll();
    el.menu.close();
    await load();
    toast("消しました");
  });

  window.addEventListener("online", () => { trySync(); self.refresh(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) trySync(); });
}

let self = { refresh: async () => {} };

async function main() {
  bind();
  self = initSelf({
    getMemo: (id) => state.memos.find((m) => m.id === id),
    toast,
    label: (m) => `${dayLabel(dayKey(m.ts))} ${hm(new Date(m.ts))}`,
  });
  el.input.value = localStorage.getItem(DRAFT_KEY) ?? "";
  autosize();
  await load();
  // 確認モードはステージング（memo-staging/）だけ。手元のテストでは ?check で開く。本番の zip には check/ が無い。
  // 表示の更新より先に付ける。更新が失敗しても、確認ボタンが消えないようにするため。
  if (location.pathname.includes("/memo-staging/") || new URLSearchParams(location.search).has("check")) {
    import("../check/check.js?v=7")
      .then((m) => m.initCheck({ getMemos: () => state.memos }))
      .catch(() => { /* check/ が無い */ });
  }
  try {
    updateStatus();
    el.input.focus();
  } catch {
    /* メモは出ている。起動失敗のトーストにはしない */
  }
  trySync();
  self.refresh(); // 自分像の提案（まとめ処理はサーバで作る）
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").then((reg) => reg.update()).catch(() => { /* file:// などでは使えない */ });
  }
}

main().catch((err) => toast(`起動できませんでした: ${err?.message ?? err}`));
