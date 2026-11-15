# 抽象化の検証（実験用）

ダミー人物（[samples/dummy-persona](../../samples/dummy-persona/)）のメモから、日次ダイジェスト → テーマ → 自分像 を作り、正解の `profile.md` と比べて採点するための実験スクリプト。**アプリ本体のコードではない**（サーバ側の言語はまだ決めていない。[ADR 0003](../../docs/adr/0003-server-language.md)）。

## 使い方
Python 3.10 以上。標準ライブラリだけで動く。

```
python experiments/abstraction/run.py --secrets <secrets.env> --dry-run         # 入力の量だけ見る（API は呼ばない）
python experiments/abstraction/run.py --secrets <secrets.env> --stage digest     # 1日1回（21回）
python experiments/abstraction/run.py --secrets <secrets.env> --stage themes     # 1回
python experiments/abstraction/run.py --secrets <secrets.env> --stage me         # 1回
```

`secrets.env` はリポジトリの外に置き、次の3つを書く。

```
SAKURA_AI_ENGINE_API_KEY=...
SAKURA_AI_ENGINE_BASE_URL=...   # OpenAI 互換のベース URL（/chat/completions はスクリプトが足す）
SAKURA_AI_ENGINE_MODEL=...
```

## 決まり
- `profile.md`（正解）と、AI の返事（`author: ai`）は入力に渡さない。
- 出力は `out/` に書く（gitignore 済み）。作成済みのファイルは呼び直さない。作り直すときは `--force`。
- 採点した回の出力は、`results/<日付>-<版>/` に写してコミットする。結果のまとめは [docs/experiments/](../../docs/experiments/) に書く。
- リクエスト数とトークン数は `out/requests.jsonl` に残る（API キーは残さない）。

## 結果
- [2026-11-15 v1](../../docs/experiments/2026-11-15-abstraction-v1.md): 9点 / 16点（わなによる減点なし）。価値観がテーマの段階で落ちる、予定と事実が混ざる、が分かった。
