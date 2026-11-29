// 根拠のメモ（原則3「答えには根拠のメモを付ける」）。自分像のカードと相談の返事で使う。
// AI の文の中の [m-…] は、本文からは外してボタンにする。押すと、この端末にあるメモの本文を出す。

const ID = /[\[【]([ma]-\d{8}-\d{4}(?:-\d+)?)[\]】]/g;
const ID_STRIP = /[ \t]*(?:[、,，][ \t]*)?[\[【][ma]-\d{8}-\d{4}(?:-\d+)?[\]】]/g;

/** 画面に出す文。ID は根拠のボタンに回すので外す。** も外す（本文は textContent で入れる）。 */
export function displayText(text) {
  return text
    .split("\n")
    .filter((l) => !l.startsWith("根拠:"))
    .map((l) => l.replace(ID_STRIP, "").replaceAll("**", "").trimEnd())
    .filter((l) => !["", "-", "・"].includes(l.trim()))
    .join("\n");
}

export const idsIn = (text) => [...new Set([...text.matchAll(ID)].map((m) => m[1]))];

/**
 * 根拠のメモのボタンの列。
 * @param {string[]} ids
 * @param {(id: string) => object|undefined} getMemo この端末にあるメモ
 * @param {(memo: object) => string} label ボタンの文字（日付と時刻）
 */
export function evidenceNode(ids, getMemo, label) {
  const wrap = document.createElement("div");
  wrap.className = "evidence";
  const row = document.createElement("div");
  row.className = "chips";
  const shown = document.createElement("div");
  shown.className = "evidence-memo";
  shown.hidden = true;
  const head = document.createElement("span");
  head.className = "muted";
  head.textContent = "根拠のメモ:";
  row.append(head);
  for (const id of ids) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "chip";
    const current = () => getMemo(id);
    b.textContent = current() ? label(current()) : id;
    b.addEventListener("click", (e) => {
      e.stopPropagation(); // タイムラインでは、押しても返事を折りたたまない
      const m = current(); // 開いたあと他端末のメモが足されていても、その本文を出す
      const same = !shown.hidden && shown.dataset.id === id;
      shown.hidden = same;
      shown.dataset.id = id;
      shown.textContent = m ? m.text : `${id}（この端末には無いメモ）`;
      if (m) b.textContent = label(m);
    });
    row.append(b);
  }
  wrap.append(row, shown);
  return wrap;
}
