# -*- coding: utf-8 -*-
"""メモの Markdown の形（app/pwa/format.js と同じ約束。ADR 0002 / ADR 0005）。

    ### YYYY-MM-DD HH:MM | ID | me|ai[ | re: 元のID][ | cont: 前のID]
    本文（複数行可）

Python 3.8 で動く書き方にする（ADR 0003）。標準ライブラリだけを使う。
"""
import re
from datetime import datetime, timedelta, timezone

# 本文の行が見出しに見えると、読み込むときに区切りと間違える。先頭に \ を付けて逃がす（format.js と同じ）。
_HEADING_LIKE = re.compile(r"^\\*#{1,6}\s")

# 見出しから ID だけを拾う（重複の確認用）。
_HEADER_ID = re.compile(r"^### \d{4}-\d{2}-\d{2} \d{2}:\d{2} \| ([^|\s]+) \| (?:me|ai)\b")

ME_ID = re.compile(r"^m-\d{8}-\d{4}(?:-\d+)?$")


def escape_line(line):
    return "\\" + line if _HEADING_LIKE.match(line) else line


def local_time(ts_ms, tz_min):
    """端末の時刻（ミリ秒）と、端末の時差（分。日本なら +540）から、端末の暦の日時を作る。"""
    tz = timezone(timedelta(minutes=tz_min))
    return datetime.fromtimestamp(ts_ms / 1000.0, tz)


def header(memo, when):
    h = "### %s | %s | %s" % (when.strftime("%Y-%m-%d %H:%M"), memo["id"], memo["author"])
    if memo.get("re"):
        h += " | re: %s" % memo["re"]
    if memo.get("cont"):
        h += " | cont: %s" % memo["cont"]
    return h


def block(memo, when):
    """1件分の Markdown。末尾は改行1つ。"""
    text = memo["text"].replace("\r\n", "\n").replace("\r", "\n").rstrip()
    body = "\n".join(escape_line(line) for line in text.split("\n"))
    return "%s\n%s\n" % (header(memo, when), body)


def month_title(month_key):
    return "# メモ %s\n" % month_key


DAY_START_HOUR = 4  # 4時より前は前日の分（ADR 0002。format.js と同じ）

_HEADER = re.compile(
    r"^### (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) \| ([^|\s]+) \| (me|ai)((?: \| (?:re|cont): [^|\s]+)*)\s*$"
)
_META = re.compile(r" \| (re|cont): ([^|\s]+)")
_ESCAPED = re.compile(r"^\\+#{1,6}\s")


def _unescape(line):
    return line[1:] if _ESCAPED.match(line) else line


def parse(text):
    """Markdown を読んで、メモの一覧にする（format.js の parseMarkdown と同じ読み方）。

    1件は {"id", "at"（端末の暦の日時。tz なし）, "author", "re", "cont", "text"}。
    `# ` で始まる月の題と、<!-- --> のコメントは読み飛ばす。
    """
    memos = []
    cur = None
    lines = []
    in_comment = False

    def flush():
        if cur is not None:
            cur["text"] = "\n".join(lines).strip()
            memos.append(cur)

    for raw in text.replace("\r\n", "\n").split("\n"):
        if in_comment or raw.strip().startswith("<!--"):
            in_comment = "-->" not in raw
            continue
        m = _HEADER.match(raw)
        if m:
            flush()
            date, hm, mid, author, rest = m.groups()
            meta = dict(_META.findall(rest or ""))
            cur = {
                "id": mid,
                "at": datetime.strptime(date + " " + hm, "%Y-%m-%d %H:%M"),
                "author": author,
                "re": meta.get("re"),
                "cont": meta.get("cont"),
            }
            lines = []
            continue
        if raw.startswith("# "):  # 次の月の題
            flush()
            cur = None
            lines = []
            continue
        if cur is None:
            continue
        if not lines and raw.strip() == "":
            continue
        lines.append(_unescape(raw))
    flush()
    return memos


def day_key(at):
    """4時を区切りにした「その日」（date）。"""
    return (at - timedelta(hours=DAY_START_HOUR)).date()


def ids_in(text):
    """Markdown の中の、メモの ID の一覧。"""
    out = set()
    for line in text.split("\n"):
        m = _HEADER_ID.match(line)
        if m:
            out.add(m.group(1))
    return out
