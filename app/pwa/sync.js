// サーバへの送信（まだ空）。
// サーバ側の言語（ADR 0003）が決まるまで、PWA は端末だけで完結させる。
// つなぐときは、この1ファイルだけを書けばよいようにしておく。送る形の案は docs/pwa.md「サーバとのつなぎ目」。

/** サーバの場所。null の間は送らない（設定画面ができたらそこから入れる）。 */
export const API_BASE = null;

export const isConnected = () => API_BASE !== null && navigator.onLine;

/**
 * 未送信のメモを送る。送れたメモの ID を返す。
 * @param {Array} pending synced:false のメモ
 * @returns {Promise<string[]>}
 */
export async function pushMemos(pending) {
  if (!isConnected() || pending.length === 0) return [];
  // TODO(サーバ確定後): POST `${API_BASE}/memos` に { memos: pending } を送り、受け取った ID を返す。
  return [];
}
