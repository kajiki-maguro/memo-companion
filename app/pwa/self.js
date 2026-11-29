// 自分像の提案カード（承認／言い直す／却下）と、承認済みの自分像の表示（ADR 0006）。
// 提案はサーバが作る（memoserver.reflect）。ここは見せて、本人に決めてもらうだけ。
// AI の言葉は、本人が自分の言葉で言い直すきっかけとして見せる（言い直す欄には AI の文を入れない）。
import { decideProposal, fetchSelf, fetchUserMd, isConnected } from "./sync.js";
import { shareOrDownload } from "./share.js";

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

const $ = (id) => document.getElementById(id);

export function initSelf({ getMemo, toast, label }) {
  const el = {
    bar: $("proposals-bar"), barText: $("proposals-text"), barOpen: $("proposals-open"),
    dialog: $("self"), title: $("self-title"), list: $("self-list"),
    openMe: $("open-me"), exportUser: $("export-user"),
  };
  // userMd: 先に読んでおく。iPhone の共有シートは、タップのすぐ後に呼ばないと断られることがある（通信を待つと遅れる）
  const state = { pending: [], me: [], mode: "pending", userMd: null };

  function evidenceNode(ids) {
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
      const m = getMemo(id);
      b.textContent = m ? label(m) : id;
      b.addEventListener("click", () => {
        const same = !shown.hidden && shown.dataset.id === id;
        shown.hidden = same;
        shown.dataset.id = id;
        shown.textContent = m ? m.text : `${id}（この端末には無いメモ）`;
      });
      row.append(b);
    }
    wrap.append(row, shown);
    return wrap;
  }

  function cardNode(c) {
    const node = document.createElement("article");
    node.className = "card";
    node.dataset.id = c.id;
    const sec = document.createElement("div");
    sec.className = "section";
    sec.textContent = c.section;
    const body = document.createElement("div");
    body.className = "card-text";
    body.textContent = displayText(c.text);
    node.append(sec, body);
    if (c.evidence?.length) node.append(evidenceNode(c.evidence));
    if (c.unknown?.length) {
      const w = document.createElement("div");
      w.className = "warn";
      w.textContent = `メモに無い ID が引かれています（${c.unknown.join(", ")}）。作り話かもしれません`;
      node.append(w);
    }

    const actions = document.createElement("div");
    actions.className = "card-actions";
    const mk = (text, cls, fn) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = cls;
      b.textContent = text;
      b.addEventListener("click", fn);
      return b;
    };
    const re = document.createElement("form");
    re.className = "rephrase";
    re.hidden = true;
    const ta = document.createElement("textarea");
    ta.rows = 3;
    ta.placeholder = "自分の言葉で書く（AI の文はそのまま入りません）";
    ta.setAttribute("aria-label", "言い直す文");
    re.append(ta, mk("この言葉で決める", "record", () => re.requestSubmit()));
    re.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!ta.value.trim()) { ta.focus(); return; }
      decide(c, "rephrase", ta.value);
    });
    actions.append(
      mk("承認", "record", () => decide(c, "approve")),
      mk("言い直す", "ask", () => { re.hidden = !re.hidden; if (!re.hidden) ta.focus(); }),
      mk("却下", "link danger", () => decide(c, "reject")),
    );
    node.append(actions, re);
    return node;
  }

  function meNode(i) {
    const node = document.createElement("article");
    node.className = "card done";
    const sec = document.createElement("div");
    sec.className = "section";
    sec.textContent = `${i.section}${i.date ? `（${i.date} ${i.how}）` : ""}`;
    const body = document.createElement("div");
    body.className = "card-text";
    body.textContent = displayText(i.text);
    node.append(sec, body);
    const ids = idsIn(i.text);
    if (ids.length) node.append(evidenceNode(ids));
    return node;
  }

  function renderBar() {
    el.bar.hidden = state.pending.length === 0;
    el.barText.textContent = `📋 AI から見たあなた：提案が ${state.pending.length} 件`;
  }

  function renderDialog() {
    const frag = document.createDocumentFragment();
    if (state.mode === "pending") {
      el.title.textContent = `自分像の提案（${state.pending.length} 件）`;
      if (state.pending.length === 0) {
        const p = document.createElement("p");
        p.className = "muted";
        p.textContent = "待っている提案はありません。";
        frag.append(p);
      }
      for (const c of state.pending) frag.append(cardNode(c));
    } else {
      el.title.textContent = `承認した自分像（${state.me.length} 件）`;
      if (state.me.length === 0) {
        const p = document.createElement("p");
        p.className = "muted";
        p.textContent = "まだありません。提案を承認すると、ここに入ります。";
        frag.append(p);
      }
      for (const i of state.me) frag.append(meNode(i));
    }
    el.list.replaceChildren(frag);
  }

  function apply(data) {
    state.pending = data.pending ?? [];
    state.me = data.me ?? [];
    renderBar();
    if (el.dialog.open) renderDialog();
  }

  async function prefetchUserMd() {
    state.userMd = null;
    if (state.me.length === 0) return;
    try { state.userMd = await fetchUserMd(); } catch { /* 押したときに読み直す */ }
  }

  async function decide(c, action, text) {
    try {
      apply(await decideProposal(c.id, action, text));
      if (action !== "reject") prefetchUserMd();
      toast({ approve: "承認しました", rephrase: "あなたの言葉で決めました", reject: "却下しました" }[action]);
    } catch (err) {
      toast(`送れませんでした: ${err.message}`);
    }
  }

  async function refresh() {
    if (!isConnected()) return;
    try {
      apply(await fetchSelf());
      await prefetchUserMd();
    } catch { /* 次に開いたときにまた読む */ }
  }

  function open(mode) {
    state.mode = mode;
    renderDialog();
    el.dialog.showModal();
  }

  el.barOpen.addEventListener("click", () => open("pending"));
  el.openMe.addEventListener("click", async () => {
    if (!isConnected()) { toast("サーバにつないでから使えます"); return; }
    await refresh();
    $("menu").close(); // メニューの上に重ねない
    open("me");
  });
  el.exportUser.addEventListener("click", async () => {
    if (!isConnected()) { toast("サーバにつないでから使えます"); return; }
    try {
      if (state.me.length === 0 && state.userMd === null) await refresh();
      if (state.me.length === 0) { toast("承認した自分像がまだありません"); return; }
      const how = await shareOrDownload("USER.md", state.userMd ?? await fetchUserMd());
      if (how === "downloaded") toast("USER.md を書き出しました");
    } catch (err) {
      toast(`書き出せませんでした: ${err.message}`);
    }
  });

  return { refresh };
}
