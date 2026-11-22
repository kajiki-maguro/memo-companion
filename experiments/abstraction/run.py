"""抽象化の検証スクリプト（実験用。アプリ本体のコードではない）。

ダミー人物のメモ → 日次ダイジェスト → テーマ → 自分像 の順に、さくらの AI Engine で作る。
標準ライブラリだけで動く。

使い方:
    python experiments/abstraction/run.py --secrets <secrets.env のパス> --dry-run
    python experiments/abstraction/run.py --secrets <secrets.env のパス> --stage digest
    python experiments/abstraction/run.py --secrets <secrets.env のパス> --stage themes
    python experiments/abstraction/run.py --secrets <secrets.env のパス> --stage me

secrets.env に必要なもの:
    SAKURA_AI_ENGINE_API_KEY / SAKURA_AI_ENGINE_BASE_URL / SAKURA_AI_ENGINE_MODEL

決まり:
- profile.md（正解）は入力に渡さない。
- AI の返事（author: ai）は入力に渡さない。
- 出力はこのフォルダの out/ に書く（gitignore 済み）。作成済みのファイルは呼び直さない（--force で作り直す）。
- API キーは画面にもファイルにも出さない。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DEFAULT_PERSONA = REPO / "samples" / "dummy-persona"
OUT = HERE / "out"
DIGEST_DIR = OUT / "digest"
PROMPTS = HERE / "prompts"

DAY_START_HOUR = 4  # 4時より前は前日の分（ADR 0002）

HEADER = re.compile(
    r"^### (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) \| ([ma]-\d{8}-\d{4}) \| (me|ai)(?: \| re: (\S+))?\s*$"
)


@dataclass
class Memo:
    at: dt.datetime
    id: str
    author: str
    reply_to: str | None
    body: str

    @property
    def day(self) -> dt.date:
        d = self.at.date()
        if self.at.hour < DAY_START_HOUR:
            d -= dt.timedelta(days=1)
        return d

    @property
    def kind(self) -> str:
        if self.body.startswith("❓"):
            return "question"
        if self.body.startswith(("振り返り：", "まとめ：", "思い出し：")):
            return "reflection"
        return "memo"


def parse_memos(paths: list[Path]) -> list[Memo]:
    memos: list[Memo] = []
    for path in paths:
        current: Memo | None = None
        lines: list[str] = []
        in_comment = False
        for raw in path.read_text(encoding="utf-8").splitlines():
            if raw.strip().startswith("<!--"):
                in_comment = "-->" not in raw
                continue
            if in_comment:
                in_comment = "-->" not in raw
                continue
            m = HEADER.match(raw)
            if m:
                if current:
                    current.body = "\n".join(lines).strip()
                    memos.append(current)
                date, hm, mid, author, re_id = m.groups()
                current = Memo(dt.datetime.fromisoformat(f"{date}T{hm}"), mid, author, re_id, "")
                lines = []
            elif current is not None:
                lines.append(raw)
        if current:
            current.body = "\n".join(lines).strip()
            memos.append(current)
    memos.sort(key=lambda x: x.at)
    return memos


def load_secrets(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("SAKURA_AI_ENGINE_API_KEY", "SAKURA_AI_ENGINE_BASE_URL", "SAKURA_AI_ENGINE_MODEL"):
        if not env.get(k):
            sys.exit(f"secrets.env に {k} がありません")
    return env


class Client:
    def __init__(self, env: dict[str, str], dry_run: bool):
        base = env["SAKURA_AI_ENGINE_BASE_URL"].rstrip("/")
        self.url = base if base.endswith("/chat/completions") else base + "/chat/completions"
        self._key = env["SAKURA_AI_ENGINE_API_KEY"]
        self.model = env["SAKURA_AI_ENGINE_MODEL"]
        self.dry_run = dry_run
        self.calls = 0

    def chat(self, system: str, user: str, label: str) -> str:
        if self.dry_run:
            print(f"[dry-run] {label}: system {len(system)}字 / user {len(user)}字")
            return ""
        body = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0.2,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            self.url,
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"},
            method="POST",
        )
        for attempt in range(2):
            started = time.time()
            try:
                with urllib.request.urlopen(req, timeout=300) as res:
                    data = json.loads(res.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:300]
                if e.code in (429, 500, 502, 503, 504) and attempt == 0:
                    print(f"  HTTP {e.code}。30秒待って1回だけやり直す")
                    time.sleep(30)
                    continue
                sys.exit(f"{label}: HTTP {e.code} {detail}")
        self.calls += 1
        content = data["choices"][0]["message"].get("content") or ""
        usage = data.get("usage", {})
        log = {
            "label": label,
            "seconds": round(time.time() - started, 1),
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }
        OUT.mkdir(parents=True, exist_ok=True)
        with (OUT / "requests.jsonl").open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(log, ensure_ascii=False) + "\n")
        print(f"  {label}: {log['seconds']}秒 / 入力 {log['prompt_tokens']} / 出力 {log['completion_tokens']} トークン")
        return content.strip()


def prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8").strip()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n", encoding="utf-8", newline="\n")


def fmt_memo(m: Memo) -> str:
    tag = {"question": "（相談の問い）", "reflection": "（振り返り）"}.get(m.kind, "")
    return f"- [{m.id}] {m.at:%m/%d %H:%M} {tag}{m.body}"


WEEKDAYS = "月火水木金土日"


def stage_digest(
    client: Client,
    memos: list[Memo],
    force: bool,
    today: dt.date | None = None,
    only: set[dt.date] | None = None,
) -> None:
    days: dict[dt.date, list[Memo]] = {}
    for m in memos:
        days.setdefault(m.day, []).append(m)
    system = prompt("digest")
    for day, items in sorted(days.items()):
        if only and day not in only:
            continue
        path = DIGEST_DIR / f"{day.isoformat()}.md"
        if path.exists() and not force:
            print(f"  {day}: 作成済み（とばす）")
            continue
        weekday = WEEKDAYS[day.weekday()]
        head = f"今日の日付: {today.isoformat()}（{WEEKDAYS[today.weekday()]}）\n" if today else ""
        user = head + f"日付: {day.isoformat()}（{weekday}）\n\nメモ:\n" + "\n".join(fmt_memo(m) for m in items)
        text = client.chat(system, user, f"digest {day}")
        if text:
            write(path, f"# {day.isoformat()}（{weekday}）\n\n{text}")


ID_FULLWIDTH = re.compile(r"【([ma]-\d{8}-\d{4})】")


def read_digests() -> str:
    files = sorted(DIGEST_DIR.glob("*.md"))
    if not files:
        sys.exit(f"{DIGEST_DIR} にダイジェストがありません。先に --stage digest を実行してください")
    text = "\n\n".join(f.read_text(encoding="utf-8").strip() for f in files)
    return ID_FULLWIDTH.sub(r"[\1]", text)  # 【m-…】 を [m-…] にそろえる（v1 で見つかったゆれ）


def stage_themes(client: Client, force: bool) -> None:
    path = OUT / "themes.md"
    if path.exists() and not force:
        print("  themes: 作成済み（とばす）")
        return
    text = client.chat(prompt("themes"), "日次ダイジェスト:\n\n" + read_digests(), "themes")
    if text:
        write(path, text)


def stage_me(client: Client, force: bool) -> None:
    path = OUT / "me.md"
    if path.exists() and not force:
        print("  me: 作成済み（とばす）")
        return
    themes_path = OUT / "themes.md"
    if not themes_path.exists():
        sys.exit("先に --stage themes を実行してください")
    user = "テーマ:\n\n" + themes_path.read_text(encoding="utf-8") + "\n\n日次ダイジェスト:\n\n" + read_digests()
    text = client.chat(prompt("me"), user, "me")
    if text:
        write(path, text)


def main() -> None:
    ap = argparse.ArgumentParser(description="抽象化の検証（ダミー人物）")
    ap.add_argument("--secrets", type=Path, required=True, help="secrets.env のパス（リポジトリの外）")
    ap.add_argument("--persona", type=Path, default=DEFAULT_PERSONA)
    ap.add_argument("--stage", choices=["digest", "themes", "me", "all"], default="all")
    ap.add_argument("--dry-run", action="store_true", help="API を呼ばず、入力の量だけ表示する")
    ap.add_argument("--force", action="store_true", help="作成済みの出力も作り直す")
    ap.add_argument("--out-dir", type=Path, default=None, help="テーマ・自分像・requests.jsonl の出力先（既定: out/）")
    ap.add_argument("--digest-dir", type=Path, default=None, help="ダイジェストの置き場（既定: <out-dir>/digest）")
    ap.add_argument("--today", type=dt.date.fromisoformat, default=None, help="基準日（YYYY-MM-DD）。ダイジェストの入力の先頭に「今日の日付」として渡す")
    ap.add_argument("--only-date", type=dt.date.fromisoformat, action="append", default=None, help="この日のダイジェストだけ作る（複数指定可）")
    args = ap.parse_args()

    global OUT, DIGEST_DIR
    if args.out_dir:
        OUT = args.out_dir.resolve()
    DIGEST_DIR = args.digest_dir.resolve() if args.digest_dir else OUT / "digest"

    memos_all = parse_memos(sorted((args.persona / "memos").glob("*.md")))
    memos = [m for m in memos_all if m.author == "me"]  # AI の返事は入れない
    days = sorted({m.day for m in memos})
    print(f"メモ {len(memos_all)}件（本人 {len(memos)}件 / AI {len(memos_all) - len(memos)}件は除外）、{len(days)}日分")
    for m in memos:
        if m.at.hour < DAY_START_HOUR:
            print(f"  4時より前: {m.id} → {m.day} の分として扱う")

    client = Client(load_secrets(args.secrets), args.dry_run)
    if args.stage in ("digest", "all"):
        stage_digest(client, memos, args.force, args.today, set(args.only_date) if args.only_date else None)
    if args.stage in ("themes", "all") and not args.dry_run:
        stage_themes(client, args.force)
    if args.stage in ("me", "all") and not args.dry_run:
        stage_me(client, args.force)
    print(f"今回のリクエスト: {client.calls}回")


if __name__ == "__main__":
    main()
