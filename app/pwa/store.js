// 端末の中の保存先（IndexedDB）。記録はまずここに入り、サーバへはあとから送る（原則6「待たせない」）。

const DB_NAME = "memo-companion";
const DB_VERSION = 1;
const STORE = "memos";

let dbPromise = null;

function open() {
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE)) {
        const s = db.createObjectStore(STORE, { keyPath: "id" });
        s.createIndex("ts", "ts");
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  return dbPromise;
}

function tx(mode, fn) {
  return open().then(
    (db) =>
      new Promise((resolve, reject) => {
        const t = db.transaction(STORE, mode);
        const result = fn(t.objectStore(STORE));
        t.oncomplete = () => resolve(result?.result ?? result);
        t.onerror = () => reject(t.error);
        t.onabort = () => reject(t.error);
      }),
  );
}

/** 全件。数千件でも数百KBなので、まとめて読んで画面側で区切って描く。 */
export const allMemos = () => tx("readonly", (s) => s.getAll());

export const putMemo = (memo) => tx("readwrite", (s) => { s.put(memo); });

/** 取り込み。同じ ID がすでにあれば上書きしない。戻り値は追加した件数。 */
export async function addMany(memos) {
  const have = new Set((await allMemos()).map((m) => m.id));
  const fresh = memos.filter((m) => !have.has(m.id));
  await tx("readwrite", (s) => { for (const m of fresh) s.put(m); });
  return fresh.length;
}

export const clearAll = () => tx("readwrite", (s) => { s.clear(); });

/** ブラウザに「勝手に消さないで」と頼む（iPhone のホーム画面 PWA は効きやすい）。 */
export async function askPersist() {
  try {
    if (navigator.storage?.persist && !(await navigator.storage.persisted())) {
      return await navigator.storage.persist();
    }
  } catch { /* 対応していないブラウザは何もしない */ }
  return false;
}
