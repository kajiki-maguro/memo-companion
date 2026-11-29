# AGENTS.md — memo-companion

Cursor・Claude Code・Copilot・Codex 共通のプロジェクト指示（正本）。`CLAUDE.md` は本ファイルを import するだけ。

**このリポジトリは公開する前提**で書く。個人の事情・Vault の中身・実在の人物に関わることは、このファイルにも README にもコードにも書かない（→「公開リポジトリとしての決まり」）。私的な補足は `AGENTS.local.md`（gitignore 済み）に書く。

## 何を作るか
メモを書くだけで育つ、自分専用の AI 相談相手。利用者が自分のさくらのレンタルサーバに置き、スマホ（PWA）からメモを書く。アプリはメモを層ごとに抽象化し、限られたコンテキストでも全部のメモにたどれる状態を保つ。自分像と答え方のルールは、アプリが提案して人が承認する。

- 想定する利用者: **技術者でない人**。導入は「申し込みから最初の相談まで15分」が目標。
- **一人が、自分のサーバを一つ置く**（2026-11-29）。スマホとパソコンは、その一人の別端末。一台のサーバを人数で分けない。
- ログインにパスワードの画面はない。QR に入っているトークンが鍵で、サーバは毎回それを確かめる。QR と、開く前の URL は人に見せない。開いたあとはその端末が覚え、URL からは消す。取り消すとその端末だけ入れなくなる。
- 一言で: 「やってくれるAI」ではなく、書いたメモだけで育つ「わかってくれるAI」。育てた自分像はほかのAIにも持っていける。
- 使うサービス: さくらのレンタルサーバ（スタンダード）＋さくらの AI Engine（OpenAI 互換 API。chat: `gpt-oss-120b`、embeddings: `multilingual-e5-large`）。
- 当面の締切: Zennfes Autumn 2026「さくらのAIチャレンジ祭り」（2026-12-16）。

## 設計の原則（変えるときは ADR を書く）
1. **本人が書いたものだけが記憶になる**。AI の返事（普通の相談・深い相談とも）は記憶の抽象化に入れない。保存時に `author: me / ai` を必ず付ける（[ADR 0001](docs/adr/0001-scope-and-principles.md)）。
2. **自分像（`me.md`）と答え方のルール（`rules.md`）は提案して承認**。アプリが勝手に確定しない。
3. **答えには根拠のメモを付ける**。抽象化で細部が落ちても、原文にたどれるようにする。
4. **記憶は Markdown ファイル**。Obsidian でそのまま開け、`USER.md` / `AGENTS.md` として書き出せる（[ADR 0002](docs/adr/0002-memory-format.md)）。
5. **権限を持たない**。道具の実行、外部サービスの操作、通知は持たない。
6. **待たせない**。記録はまず端末に保存し、相談の返事はあとから差し込む。
7. **CRON を利用者に設定させない**。まとめ処理はアプリを開いたときに行う。
8. **安全な既定値**: HTTPS 必須、データと API キーは公開フォルダの外、ログインは端末ごとに取り消せる長期トークン。トークンを持っていることが、その端末としての認証である（[ADR 0001](docs/adr/0001-scope-and-principles.md)）。

## 言語
- **Python（CGI、標準ライブラリのみ。3.8 で動く書き方）**。さくらのサーバで確認し、2026-11-23 に決定した（[ADR 0003](docs/adr/0003-server-language.md)）。
- PWA（`app/pwa/`）は静的ファイルだけで先に作ってある（[ADR 0005](docs/adr/0005-pwa-first.md)、[docs/pwa.md](docs/pwa.md)）。
- サーバ側（`app/api/`）は記録の保存、SSH から動かすまとめ処理（ダイジェスト → テーマ → 自分像の提案）、自分像の承認と `USER.md` の書き出し（`me.cgi`）、普通の相談の返事（`ask.cgi`。受け付けて裏で作る）ができている（[docs/server.md](docs/server.md)、[ADR 0006](docs/adr/0006-self-image-approval.md)、[ADR 0007](docs/adr/0007-ask.md)）。さくらのサーバでの確認は `docs/server.md` の S1〜S18。

## ディレクトリ構造（予定）
```
docs/                  # 設計・手順
docs/adr/              # 設計判断の記録
samples/dummy-persona/ # 検証・デモ用のダミー人物（実在の人のメモは置かない）
app/pwa/               # PWA（静的ファイルのみ。ビルドなし・依存なし）
app/api/               # サーバ側（Python CGI。memos.cgi / me.cgi / ask.cgi と memoserver/）
app/check/             # 確認モード（ステージングの zip にだけ入る。docs/staging.md）
tools/make_zip.py      # サーバに上げる zip（本番 dist/memo-companion.zip、ステージング dist/memo-staging.zip。.cgi は 755）
tools/sakura.py        # SSH のラッパー（上げて展開・トークンと QR・ダミー人物・まとめ処理・掃除）。設定は tools/server.local.env
tests/                 # 単体: npm test（依存なし）／ tests/server/: npm run test:server ／ tests/e2e/: npm run test:e2e（Playwright。iPhone=WebKit と Android=Chrome）
```
利用者のサーバ上のデータ（実行時に作られる。リポジトリには入れない）:
```
data/memos/YYYY-MM.md  data/digest/YYYY-MM-DD.md  data/themes.md
data/me.md  data/rules.md  data/proposals/  export/USER.md  export/AGENTS.md
```

## MVP の範囲
- 入れる: 記録、相談（根拠つき）、まとめ処理、自分像の提案と承認、深い相談、QR での導入、`USER.md` の書き出し、Keep Takeout の取り込み
- 後回し: 通知、写真、メモの編集と検索、ルールの学習（👍👎）、LINE、OpenClaw プラグイン、**複数人での利用**（2026-11-29 に将来の課題として挙げた。やるかは未定。やるなら、人ごとにデータの置き場と AI Engine のキーを分ける。今のトークンは端末の区別だけで、人の区別はない）
- 締切まで新しく足す実装は、操作で出た指摘の修正と、コードを見て完成度を上げることだけ（2026-11-29）。ここに書いていない機能は足さない。

## 公開リポジトリとしての決まり
- **実在の人のメモ・自分像・API キー・サーバの URL をコミットしない**。テストとデモは `samples/dummy-persona/` のダミーだけを使う。
- 作者の表示はハンドル名（`kajiki-maguro`）だけにする。コミットのメールは GitHub の noreply アドレスにする。
- 改行コードは LF に固定（`.gitattributes`）。CGI は CRLF だと500エラーになるため。
- 迷ったらコミットしない。

## 作業の進め方
- 機能ごとにブランチを切り、PR で main に入れる（リモートを作ってから）。
- 設計を変えるときは `docs/adr/` に ADR を足す。
- **サーバに触るのは `tools/sakura.py` を通してだけ**にする（`ssh` や `scp` を直接使わない）。既定はステージング。本番（`--prod`）は人が指示したときだけ。トークンの URL・`secrets.env`・`tokens.txt` の中身を表示しない。
