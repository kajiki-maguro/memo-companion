// サーバへの送信。送る形は docs/pwa.md「サーバとのつなぎ目」、受け取る側は app/api/memos.cgi。
//
// ログイン: 端末のトークンを、URL の末尾 `#token=…` で1回だけ受け取って覚える（QR での導入もこの形にする）。
// `#` より後ろはサーバに送られないので、サーバのアクセスログにも残らない。

import { toWire } from "./format.js";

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
