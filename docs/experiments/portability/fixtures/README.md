# 持ち運び検証用フィクスチャ（ダミー人物）

人物は samples/dummy-persona/ の小野拓海のみ。実在の人のメモ・自分像は入れない。

| ファイル | 条件 | 作り方 |
|---|---|---|
| user-none.md | A: 自分像なし | baseline。自分像の本文は空 |
| user-approved.md | B: 承認済みのみ | 検証 v2 r3 の自分像案を、本番と同じ memoserver.selfimage で一部承認し、USER.md を書き出したもの（メモ ID・根拠行は除去） |
| user-pending-all.md | C: 承認前の全部 | B に加え、同じ提案バッチの pending を「未承認」と明示して追記（本番の USER.md には出ない形） |

元データ: experiments/abstraction/results/2026-11-15-v2/r3/me.md（2026-11-08 基準）。
却下した案（治具改善を癖として書いたもの）はどの条件にも含めない。
