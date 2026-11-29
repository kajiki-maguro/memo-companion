// メモの形式（ADR 0002 / samples/dummy-persona/memos の仮の形式）と、日付の区切り。
// ブラウザと Node（テスト）の両方から使うので、DOM に触らない純粋な関数だけを置く。
//
// Markdown の形:
//   ### YYYY-MM-DD HH:MM | ID | me|ai[ | re: 元のID][ | cont: 前のID]
//   本文（複数行可）
//
// - ID: 本人は m-YYYYMMDD-HHMM、AI は a-YYYYMMDD-HHMM。同じ分に2件目があれば -2, -3 …を付ける。
// - ❓で始まる本文は相談の問い。
// - cont: 「続けて書く」で前のメモにつなげた新しいメモ（前のメモは編集しない）。

export const DAY_START_HOUR = 4; // 4時より前は前日の分

const pad = (n) => String(n).padStart(2, "0");

export function ymd(d) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function hm(d) {
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** 日付の区切りを4時にした「その日」のキー（YYYY-MM-DD）。 */
export function dayKey(ts) {
  const d = new Date(ts);
  const shifted = new Date(
    d.getFullYear(), d.getMonth(), d.getDate(),
    d.getHours() - DAY_START_HOUR, d.getMinutes(),
  );
  return ymd(shifted);
}

const WEEK = ["日", "月", "火", "水", "木", "金", "土"];

/** "2026-11-07" → "11月7日（土）" */
export function dayLabel(key) {
  const [y, m, d] = key.split("-").map(Number);
  const w = WEEK[new Date(y, m - 1, d).getDay()];
  return `${m}月${d}日（${w}）`;
}

/** 新しいメモの ID。existing は使用済み ID の Set。 */
export function makeId(ts, author, existing) {
  const d = new Date(ts);
  const base = `${author === "ai" ? "a" : "m"}-${ymd(d).replaceAll("-", "")}-${hm(d).replace(":", "")}`;
  if (!existing.has(base)) return base;
  let i = 2;
  while (existing.has(`${base}-${i}`)) i++;
  return `${base}-${i}`;
}

export const isAsk = (memo) => memo.author === "me" && memo.text.startsWith("❓");

/** 表示と書き出しの順番。ts が同じなら seq（作った順・ファイルの順）。 */
export function compareMemos(a, b) {
  return a.ts - b.ts || (a.seq ?? 0) - (b.seq ?? 0);
}

// 本文の行が見出しに見えると、読み込むときに区切りと間違える。先頭に \ を付けて逃がす。
const HEADING_LIKE = /^\\*#{1,6}\s/;
const escapeLine = (line) => (HEADING_LIKE.test(line) ? `\\${line}` : line);
const unescapeLine = (line) => (/^\\+#{1,6}\s/.test(line) ? line.slice(1) : line);

export function memoHeader(m) {
  const d = new Date(m.ts);
  let h = `### ${ymd(d)} ${hm(d)} | ${m.id} | ${m.author}`;
  if (m.re) h += ` | re: ${m.re}`;
  if (m.cont) h += ` | cont: ${m.cont}`;
  return h;
}

/** メモの配列 → 月ごとの Markdown（{ "2026-11": "..." }）。月は書いた時刻の暦で分ける。 */
export function toMarkdownByMonth(memos) {
  const months = new Map();
  for (const m of [...memos].sort(compareMemos)) {
    const key = ymd(new Date(m.ts)).slice(0, 7);
    if (!months.has(key)) months.set(key, []);
    months.get(key).push(m);
  }
  const out = {};
  for (const [key, list] of months) {
    const body = list
      .map((m) => `${memoHeader(m)}\n${m.text.split("\n").map(escapeLine).join("\n")}\n`)
      .join("\n");
    out[key] = `# メモ ${key}\n\n${body}`;
  }
  return out;
}

/** 端末のメモ → サーバに送る形（app/api/memoserver/api.py）。tz は端末の時差（分。日本なら 540）。 */
export function toWire(m) {
  const w = { id: m.id, ts: m.ts, tz: -new Date(m.ts).getTimezoneOffset(), author: m.author, text: m.text };
  if (m.cont) w.cont = m.cont;
  return w;
}

/**
 * GET memos.cgi の1件 → 端末のメモ。見出しの時刻は、この端末の暦で読む（取り込みと同じ）。
 * 分までしか無い。読めなければ null。
 */
export function fromServer(m) {
  const hit = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})$/.exec(m?.at ?? "");
  if (!hit || m.author !== "me" || typeof m.id !== "string" || typeof m.text !== "string") return null;
  const [, y, mo, d, H, M] = hit;
  const out = {
    id: m.id, author: "me", text: m.text, synced: true,
    ts: new Date(+y, +mo - 1, +d, +H, +M).getTime(),
  };
  if (m.cont) out.cont = m.cont;
  return out;
}

const HEADER_RE =
  /^### (\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}) \| ([^|\s]+) \| (me|ai)((?: \| [a-z]+: [^|]+?)*)\s*$/;

/**
 * Markdown → メモの配列。最初の見出し（###）より前の行（# の題、HTML コメント）と、# の題は飛ばす。
 * 時刻は分までしかないので、同じ分のメモはファイルの順を seq で保つ。
 */
export function parseMarkdown(text) {
  const memos = [];
  let cur = null;
  const flush = () => {
    if (!cur) return;
    cur.text = cur.lines.join("\n").replace(/\s+$/, "");
    delete cur.lines;
    memos.push(cur);
    cur = null;
  };
  for (const raw of text.replace(/\r\n?/g, "\n").split("\n")) {
    const hit = HEADER_RE.exec(raw);
    if (hit) {
      flush();
      const [, y, mo, d, H, M, id, author, rest] = hit;
      cur = { id, author, ts: new Date(+y, +mo - 1, +d, +H, +M).getTime(), lines: [], synced: true };
      for (const [, k, v] of rest.matchAll(/ \| ([a-z]+): ([^|]+?)(?=$| \|)/g)) {
        if (k === "re" || k === "cont") cur[k] = v.trim();
      }
      continue;
    }
    if (!cur) continue;
    if (/^# /.test(raw)) { flush(); continue; } // 次の月の題
    if (cur.lines.length === 0 && raw.trim() === "") continue;
    cur.lines.push(unescapeLine(raw));
  }
  flush();
  memos.forEach((m, i) => { m.seq = i; });
  return memos;
}
