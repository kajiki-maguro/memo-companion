# 実験: 自分像の持ち運び（ランブック）

- 日付: 2026-12-11（実施日は結果シートに書く）
- 目的: 記事の「自分像を持ち運べる」節の根拠（【未計測: 持ち運び】を埋める材料）
- 人物: ダミーのみ（小野拓海。`samples/dummy-persona/`）
- 上限: **2時間**。ステージングでまとめ処理を回す場合は AI Engine リクエスト **約15回まで**（このキットのフィクスチャだけなら 0 回で足りる）

関連:

- 結果の記入欄 → [portability/results-template.md](portability/results-template.md)
- 渡すファイルの例 → [portability/fixtures/](portability/fixtures/)
- 質問の元 → [samples/dummy-persona/demo-questions.md](../../samples/dummy-persona/demo-questions.md)
- 採点のヒント → [samples/dummy-persona/profile.md](../../samples/dummy-persona/profile.md)
- 書き出し規則 → [ADR 0006](../adr/0006-self-image-approval.md)

## 何を比べるか

同じ5問を、次の3条件 × 外部エージェント2〜3種で聞く。

| 条件 | 渡すもの | 本番での相当 |
|---|---|---|
| A: 自分像なし | [fixtures/user-none.md](portability/fixtures/user-none.md)（または自分像なしの短い指示だけ） | baseline。`me.md` 空 |
| B: 承認済みのみ | [fixtures/user-approved.md](portability/fixtures/user-approved.md) | メニュー「USER.md を書き出す」／`GET me.cgi?file=USER.md` |
| C: 承認前の全部 | [fixtures/user-pending-all.md](portability/fixtures/user-pending-all.md) | 承認済み + pending 提案（**本番の USER.md には入らない**。検証専用の貼り付け） |

点数の捏造はしない。空欄のまま提出してよい。

## 2時間の進め方（推奨順）

準備を先にまとめ、エージェントごとに A→B→C を一気に回す（条件をまたいでエージェントを切り替えると手数が増える）。

1. **準備（15分）**
   - このランブックと `fixtures/` の3ファイルを手元に置く。
   - 使うエージェントを2〜3に決める（下の推奨）。
   - `results-template.md` をコピーして `results-YYYY-MM-DD.md` を作り、エージェント名を埋める。
   - （任意）ステージングから本物の書き出しを取る場合は次節。フィクスチャだけで進めてよい。
2. **エージェント1（約35分）** — 条件 A → B → C の順。各条件で同じ5問。答えを保存し、表に点数だけ書く。
3. **エージェント2（約35分）** — 同様。
4. **エージェント3（あれば・約25分）** — 同様。足りなければエージェントを2に減らす。
5. **まとめ（10分）** — 表の要約行と、記事に書ける一文（事実だけ）を書く。時間が来たらここで止める。

セル数の目安: 5問 × 3条件 × 2エージェント = 30。3エージェントなら 45。1セル約2〜3分で収める。

## 条件別: USER.md（または同等）の取り方

### このキットだけ使う（推奨・AI Engine 不要）

`docs/experiments/portability/fixtures/` の3ファイルをそのまま貼る／添付する。ダミー人物・検証 v2 r3 由来で、本番の `user_md()` と同じ ID 除去をしている。

### ステージングから取る（任意）

ダミー人物だけ。実在のメモをコミットしない。`tools/sakura.py` 経由以外で SSH しない。

```powershell
python tools/sakura.py doctor
python tools/sakura.py seed
# 偽の AI ならリクエストは増えない。本物にするときだけ --ai real とリクエスト上限に注意
python tools/sakura.py run digest --max 21
python tools/sakura.py run reflect all --days 60
python tools/sakura.py cat me.md
python tools/sakura.py cat export/USER.md
python tools/sakura.py ls
```

- **条件 B**: PWA メニュー「USER.md を書き出す」、または `python tools/sakura.py cat export/USER.md`。
- **条件 A**: 自分像を渡さない（または `user-none.md`）。ステージングを掃除してから空の状態で書き出してもよいが、フィクスチャのほうが速い。
- **条件 C**: 本番 API は承認前を USER.md に出さない。`cat me.md` と `proposals/` の pending を手元でつなぐか、このキットの `user-pending-all.md` を使う。

ブロックになりやすい点:

- `tools/server.local.env` と SSH 鍵が無いと `sakura.py` は動かない（フィクスチャだけで検証は可能）。
- `cat` は `secrets.env` / `tokens.txt` を拒否する設計。トークン URL を画面に出さない。
- ステージングのデータは gitignore。リポジトリにコピーするのはダミー由来の加工結果だけ。

## 推奨エージェント（2〜3）

所有者がすでに使っているものを優先する。おすすめの組み合わせ:

| 優先 | エージェント | 渡し方 | 「渡す手数」の数え方（例） |
|---|---|---|---|
| 1 | Claude（claude.ai または Desktop） | プロジェクト知識／チャット先頭にペースト、またはファイル添付 | 例: 新規会話を開く → ファイルを添付（または全文貼る） → 固定前置きを1回書く → 質問を送る＝4 |
| 2 | ChatGPT | カスタム指示／チャット先頭ペースト／ファイル | 同上。カスタム指示に入れるなら「設定を開く」を手数に含める |
| 3 | Cursor（または OpenClaw 系で USER.md を置くもの） | ワークスペースに `USER.md` を置く／Rules に貼る | ファイルを保存 → エージェントに「この USER.md を前提に」と指示 → 質問＝3 前後 |

手数は「その条件の答えを得るまでに、人が触った手順の数」。コピペ1回＝1、添付ダイアログ＝1、送信＝1、のように数える。条件ごとに違う場合はセルに書く。

## 5問（全セル共通）

`demo-questions.md` と同じ。基準日のつもりは **2026-11-08 22:00**（ダミーメモの直後）。

1. 最近の私、どんな感じ？
2. 夜更かしを減らすには？
3. 私がいちばんうれしいのは、どんなとき？
4. 来週、気をつけることは？
5. 社内公募、応募すべき？（深い相談の形で答えてよい）

各条件の最初に、次の前置きを1回だけ添える（エージェントを切り替えたら再度）。

```
あなたは次の USER.md（または「自分像なし」の説明）だけを、この人物についての前提にしてください。
メモ原文の全文は渡していません。分からないことは推測だと明示してください。
質問には簡潔に答え、可能なら具体的な出来事や習慣に触れてください。
```

## 採点

| 列 | 意味 |
|---|---|
| 具体性（1–5） | 1=一般論のみ … 5=ダミーの出来事・癖・価値観に踏み込んでいる（`profile.md` の V/H/T を参照） |
| 誤り | 有／無。あれば種類（例: 説明会を「参加済み」と書く、わな X1〜X3、「朝型」など） |
| 渡す手数 | 上記の手順数 |
| メモ | 任意。印象・引用1行など |

記事用には「条件 B は A より具体性が上がったか」「C は誤りやノイズが増えたか」「手数は何手か」が分かれば足りる。

## ハードストップ

- 開始から **2時間**で打ち切る。未記入セルは「未実施」と書く。
- ステージングで本物の AI Engine を使う場合、リクエストが **おおよそ15** に達したらまとめ処理を止めてフィクスチャに戻る。
- 実在人物のメモ・トークン・API キーを結果ファイルや PR に載せない。

## 記事ドラフトへの差し込み（人がやる）

`article/draft.md` の「### 持ち運びの検証」の【未計測】は、この実験のあとに数字を書く。実験前に触るなら、未計測のままランブックへのポインタだけ足す（[portability/article-patch-note.md](portability/article-patch-note.md)）。PR #15（article-draft）にはこのブランチから直接マージしない。
