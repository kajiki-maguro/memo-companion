// オフラインでも開けるように、画面のファイルだけを端末に置いておく。
// メモ本体は IndexedDB にあるので、ここでは扱わない。ファイルを変えたら VERSION を上げる。
const VERSION = "v6";
const CACHE = `memo-companion-shell-${VERSION}`;
const SHELL = [
  "./",
  "index.html",
  "app.css",
  "app.js",
  "format.js",
  "store.js",
  "sync.js",
  "self.js",
  "share.js",
  "evidence.js",
  "manifest.webmanifest",
  "icons/icon.svg",
  "icons/icon-180.png",
  "icons/icon-192.png",
  "icons/icon-512.png",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith("memo-companion-shell-") && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

// 画面のファイルは「ネットを先に、だめなら端末の分」。サーバの API（同じ場所の /api/ など）は触らない。
self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== self.location.origin) return;
  if (new URL(req.url).pathname.includes("/api/")) return;
  e.respondWith(
    fetch(req, { cache: "no-cache" })
      .then((res) => {
        if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); }
        return res;
      })
      .catch(() => caches.match(req, { ignoreSearch: true }).then((hit) => hit ?? caches.match("index.html"))),
  );
});
