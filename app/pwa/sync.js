// サーバへの送信。送る形は docs/pwa.md「サーバとのつなぎ目」、受け取る側は app/api/memos.cgi。
//
// ログイン: 端末のトークンを、URL の末尾 `#token=…` で1回だけ受け取って覚える（QR での導入もこの形にする）。
// `#` より後ろはサーバに送られないので、サーバのアクセスログにも残らない。

import { fromServer, toWire } from "./format.js";

const TOKEN_KEY = "memo-companion.token";

/** サーバの場所。PWA（…/pwa/）と同じサーバの …/api/ に置く。 */
export const API_BASE = new URL("../api/", location.href).href;

const BATCH = 200; // 1回で送る件数（サーバの上限は 500）

function takeTokenFromHash() {
  const m = /(?:^#|&)token=([A-Za-z0-9_-]+)/.exec(location.hash);
  if (!m) return;
  localStorage.setItem(TOKEN_KEY, m[1]);
  // 履歴やスクリーンショットにトークンを残さない
  history.replaceState(null, "", location.pathname + location.search);
}
takeTokenFromHash();
window.addEventListener("hashchange", takeTokenFromHash); // 開いたままの画面で URL を開き直したとき

const token = () => localStorage.getItem(TOKEN_KEY);

export const isConnected = () => Boolean(token()) && navigator.onLine;

/**
 * 未送信のメモを送る。送れたメモ（サーバに既にあったものも含む）の ID を返す。
 * 失敗したら、送れた分までを返す（残りは次に開いたとき、またはオンラインに戻ったときに送る）。
 * @param {Array} pending synced:false の本人のメモ
 * @returns {Promise<string[]>}
 */
export async function pushMemos(pending) {
  if (!isConnected() || pending.length === 0) return [];
  const done = [];
  for (let i = 0; i < pending.length; i += BATCH) {
    let res;
    try {
      res = await fetch(`${API_BASE}memos.cgi`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Memo-Token": token() },
        body: JSON.stringify({ memos: pending.slice(i, i + BATCH).map(toWire) }),
      });
    } catch {
      break; // 電波がない・サーバに届かない
    }
    if (!res.ok) break; // 401（ログインが違う）なども、ここでは端末のメモを残して止めるだけ
    const data = await res.json().catch(() => null);
    if (!data) break;
    done.push(...(data.saved ?? []), ...(data.already ?? []));
  }
  return done;
}

/**
 * サーバにある本人のメモを取る。AI の返事は入っていない。
 * 失敗したら、取れた分までを返す（残りは次に開いたとき、またはオンラインに戻ったときに取る）。
 * @returns {Promise<Array>}
 */
export async function pullMemos() {
  if (!isConnected()) return [];
  const out = [];
  let since = "";
  let after = "";
  for (let i = 0; i < 20; i++) {
    const q = new URLSearchParams();
    if (since) {
      q.set("since", since);
      q.set("after", after);
    }
    const qs = q.toString();
    let res;
    try {
      res = await fetch(`${API_BASE}memos.cgi${qs ? `?${qs}` : ""}`, {
        headers: { "X-Memo-Token": token() },
      });
    } catch {
      break;
    }
    if (!res.ok) break;
    const data = await res.json().catch(() => null);
    if (!data) break;
    for (const m of data.memos ?? []) {
      const row = fromServer(m);
      if (row) out.push(row);
    }
    if (!data.next?.at || !data.next?.id) break;
    since = data.next.at;
    after = data.next.id;
  }
  return out;
}

// ---- 自分像の提案と承認（app/api/me.cgi。ADR 0006） ------------------------------

export const hasToken = () => Boolean(token());

async function meRequest(init = {}, query = "") {
  if (!isConnected()) throw new Error("サーバにつないでいません");
  const res = await fetch(`${API_BASE}me.cgi${query}`, {
    ...init,
    headers: { ...(init.headers ?? {}), "X-Memo-Token": token() },
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.error ?? `HTTP ${res.status}`);
  }
  return res;
}

/** @returns {Promise<{pending: Array, me: Array}>} 待ちの提案と、承認済みの自分像 */
export async function fetchSelf() {
  return (await meRequest()).json();
}

/**
 * 提案を決める。action は approve / reject / rephrase（text に本人の言葉）。
 * @returns {Promise<{pending: Array, me: Array}>} 決めたあとの状態
 */
export async function decideProposal(id, action, text) {
  const body = { id, action };
  if (action === "rephrase") body.text = text;
  const res = await meRequest({
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.json();
}

/** 承認済みの自分像だけの USER.md（ID は外してある）。 */
export async function fetchUserMd() {
  return (await meRequest({}, "?file=USER.md")).text();
}

// ---- 普通の相談（app/api/ask.cgi。ADR 0007） ----------------------------------------

async function askRequest(init = {}, query = "") {
  if (!isConnected()) throw new Error("サーバにつないでいません");
  const res = await fetch(`${API_BASE}ask.cgi${query}`, {
    ...init,
    headers: { ...(init.headers ?? {}), "X-Memo-Token": token() },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error ?? `HTTP ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return data;
}

/**
 * ❓のメモ（サーバに送り済み）の返事を頼む。
 * @returns {Promise<{id, status: "queued"|"running"|"done"|"error", reply?, error?}>}
 */
export function requestAnswer(id, { retry = false } = {}) {
  const body = { id, tz: -new Date().getTimezoneOffset() };
  if (retry) body.retry = true;
  return askRequest({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

/** @returns {Promise<Object<string, {status, reply?, error?}>>} */
export async function fetchAnswers(ids) {
  if (ids.length === 0) return {};
  return (await askRequest({}, `?ids=${ids.map(encodeURIComponent).join(",")}`)).asks ?? {};
}
