# -*- coding: utf-8 -*-
"""自分像の提案と承認（ADR 0006）。AI には送らない部分（読み書きと状態）だけを置く。

    data/proposals/me-YYYYMMDD-HHMMSS.json   提案の1回分（カードの一覧と、それぞれの状態）
    data/me.md                               承認した自分像（正本。Obsidian で直してもよい）
    data/export/USER.md                      ほかの AI に渡す用（me.md から作る。ID は外す）

カードの状態: pending（待ち）→ approved（そのまま承認）／ rephrased（本人が言い直して承認）／
rejected（却下）。新しい提案を作ると、前の pending は superseded（置き換え）になる。
"""
import json
import os
import re
from datetime import datetime

SECTIONS = ("価値観", "癖", "関心・迷っていること", "最近の変化")
MAX_TEXT = 2000

_ID = r"[ma]-\d{8}-\d{4}(?:-\d+)?"
_ID_ANY = re.compile(r"[\[【](%s)[\]】]" % _ID)
_ID_STRIP = re.compile(r"[ \t]*(?:[、,，][ \t]*)?[\[【]%s[\]】]" % _ID)
_TOP_ITEM = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_MARKER = re.compile(r"^<!-- (p-\d{8}-\d{4}-\d{2}) \| (\d{4}-\d{2}-\d{2}) (承認|言い直し) -->\s*$")

ME_TITLE = "# 自分像\n\n承認したものだけが入っています。直したいときは、このファイルを直接直してもかまいません。\n"


# ---- 置き場 -----------------------------------------------------------------

def _ensure_dir(path):
    if not os.path.isdir(path):
        os.makedirs(path, 0o700)


def _write(path, text):
    _ensure_dir(os.path.dirname(path))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def proposals_dir(root):
    return os.path.join(root, "proposals")


def me_path(root):
    return os.path.join(root, "me.md")


def user_md_path(root):
    return os.path.join(root, "export", "USER.md")


# ---- AI の案を読む ------------------------------------------------------------

def section_of(heading):
    """見出しのゆれ（「関心・迷っていること・目標」など）を4つの項目にそろえる。当てはまらなければ None。"""
    h = heading.strip().strip("#").strip()
    for name in SECTIONS:
        if h.startswith(name[:2]):
            return name
    return None


def evidence_of(text):
    out = []
    for i in _ID_ANY.findall(text):
        if i not in out:
            out.append(i)
    return out


def strip_ids(text):
    lines = [_ID_STRIP.sub("", line).rstrip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line.strip() not in ("", "-", "・"))


def parse_draft(text):
    """自分像の案（Markdown）を、項目ごとのカードの元に分ける。

    1つの見出し（## 価値観 など）の下の、行頭の箇条書き1つ（下にぶら下がる行を含む）が1枚。
    戻り値は [{"section", "text"}]。text の先頭の「- 」「1. 」は外す。
    """
    items = []
    section = None
    cur = None

    def flush():
        if cur is not None and section is not None:
            body = "\n".join(cur).strip("\n")
            if body.strip():
                items.append({"section": section, "text": body})

    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if line.startswith("#"):
            flush()
            cur = None
            section = section_of(line)
            continue
        if section is None:
            continue
        if _TOP_ITEM.match(line):
            flush()
            cur = [_TOP_ITEM.sub("", line, count=1)]
            continue
        if cur is None:
            continue
        cur.append(line)
    flush()
    return items


# ---- 提案（proposals/*.json） -------------------------------------------------

def _batches(root):
    d = proposals_dir(root)
    if not os.path.isdir(d):
        return []
    return sorted(os.path.join(d, n) for n in os.listdir(d) if n.startswith("me-") and n.endswith(".json"))


def _load(path):
    return json.loads(_read(path))


def _save(path, batch):
    _write(path, json.dumps(batch, ensure_ascii=False, indent=1) + "\n")


def new_batch(root, draft_text, known_ids, now=None, source=None):
    """AI の案から提案の1回分を作って保存する。前の pending は superseded にする。戻り値はカードの一覧。"""
    now = now or datetime.now()
    for path in _batches(root):
        b = _load(path)
        changed = False
        for c in b["cards"]:
            if c["status"] == "pending":
                c["status"] = "superseded"
                changed = True
        if changed:
            _save(path, b)
    cards = []
    for n, item in enumerate(parse_draft(draft_text), 1):
        ev = evidence_of(item["text"])
        cards.append({
            "id": "p-%s-%02d" % (now.strftime("%Y%m%d-%H%M"), n),
            "section": item["section"],
            "text": item["text"],
            "evidence": [i for i in ev if i in known_ids],
            "unknown": [i for i in ev if i not in known_ids],  # メモに無い ID（作り話の目印）
            "status": "pending",
        })
    batch = {"created": now.isoformat(timespec="seconds"), "source": source or {}, "cards": cards}
    _save(os.path.join(proposals_dir(root), "me-%s.json" % now.strftime("%Y%m%d-%H%M%S")), batch)
    return cards


def pending(root):
    out = []
    for path in _batches(root):
        out.extend(c for c in _load(path)["cards"] if c["status"] == "pending")
    return out


def rejected_texts(root, limit=20):
    out = []
    for path in _batches(root):
        out.extend(c["text"] for c in _load(path)["cards"] if c["status"] == "rejected")
    return out[-limit:]


class DecisionError(Exception):
    pass


def decide(root, card_id, action, text=None, now=None):
    """approve / reject / rephrase。承認したら me.md と USER.md を書き直す。戻り値は決めたカード。"""
    if action not in ("approve", "reject", "rephrase"):
        raise DecisionError("action が違う")
    if action == "rephrase":
        if not isinstance(text, str) or not text.strip():
            raise DecisionError("言い直しの文が空")
        if len(text) > MAX_TEXT:
            raise DecisionError("言い直しの文が長すぎる")
    now = now or datetime.now()
    for path in _batches(root):
        b = _load(path)
        for c in b["cards"]:
            if c["id"] != card_id:
                continue
            if c["status"] != "pending":
                raise DecisionError("もう決めてある（%s）" % c["status"])
            c["status"] = {"approve": "approved", "reject": "rejected", "rephrase": "rephrased"}[action]
            c["decided_at"] = now.isoformat(timespec="seconds")
            if action == "rephrase":
                c["final_text"] = text.strip()
            _save(path, b)
            if action != "reject":
                add_to_me(root, c, now)
            return c
    raise DecisionError("見つからない")


# ---- 自分像（me.md） ----------------------------------------------------------

def read_me(root):
    """me.md を [{"section", "id", "date", "how", "text"}] にする。印（<!-- p-… -->）の無い段落も1件として読む。"""
    path = me_path(root)
    if not os.path.exists(path):
        return []
    items = []
    section = None
    cur = None

    def flush():
        if cur is not None and cur["lines"]:
            body = "\n".join(cur["lines"]).strip("\n")
            if body.strip():
                items.append({k: cur[k] for k in ("section", "id", "date", "how")})
                items[-1]["text"] = body

    for raw in _read(path).replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if line.startswith("## "):
            flush()
            cur = None
            section = section_of(line) or line[3:].strip()
            continue
        if line.startswith("# ") or section is None:
            continue
        m = _MARKER.match(line)
        if m:
            flush()
            cur = {"section": section, "id": m.group(1), "date": m.group(2), "how": m.group(3), "lines": []}
            continue
        if cur is None:
            if not line.strip():
                continue
            cur = {"section": section, "id": None, "date": None, "how": None, "lines": []}
        cur["lines"].append(line)
    flush()
    return items


def render_me(items):
    out = [ME_TITLE]
    names = list(SECTIONS) + [s for s in dict.fromkeys(i["section"] for i in items) if s not in SECTIONS]
    for name in names:
        group = [i for i in items if i["section"] == name]
        if not group:
            continue
        out.append("\n## %s\n" % name)
        for i in group:
            if i.get("id"):
                out.append("\n<!-- %s | %s %s -->\n" % (i["id"], i["date"], i["how"]))
            else:
                out.append("\n")
            out.append(i["text"].rstrip() + "\n")
    return "".join(out)


def add_to_me(root, card, now):
    items = read_me(root)
    rephrased = card["status"] == "rephrased"
    text = card["final_text"] if rephrased else card["text"]
    if rephrased and card.get("evidence"):
        text += "\n" + "根拠: " + " ".join("[%s]" % i for i in card["evidence"])
    items.append({
        "section": card["section"], "id": card["id"], "date": now.strftime("%Y-%m-%d"),
        "how": "言い直し" if rephrased else "承認", "text": text,
    })
    _write(me_path(root), render_me(items))
    write_user_md(root, now)


# ---- 書き出し（USER.md） ------------------------------------------------------

def user_md(items, now):
    out = [
        "# USER.md\n\n",
        "このファイルは、メモアプリ memo-companion で本人が承認した「自分像」です（%s 時点）。\n" % now.strftime("%Y-%m-%d"),
        "「あなた」は、このファイルの持ち主を指します。AI が作った案のうち、本人が承認したもの・本人が言い直したものだけが入っています。\n",
        "推測を含む項目には「（推測）」、まだ起きていない予定には「（予定）」と付いています。\n",
    ]
    names = list(SECTIONS) + [s for s in dict.fromkeys(i["section"] for i in items) if s not in SECTIONS]
    for name in names:
        group = [i for i in items if i["section"] == name]
        if not group:
            continue
        out.append("\n## %s\n\n" % name)
        for i in group:
            lines = [l for l in strip_ids(i["text"]).split("\n") if not l.startswith("根拠:")]
            if not lines:
                continue
            out.append("- " + lines[0].strip() + "\n")
            for l in lines[1:]:
                out.append(("  " + l.strip() if not l.startswith(" ") else l) + "\n")
    return "".join(out)


def write_user_md(root, now=None):
    now = now or datetime.now()
    text = user_md(read_me(root), now)
    _write(user_md_path(root), text)
    return text
