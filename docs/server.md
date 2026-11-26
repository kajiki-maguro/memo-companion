# サーバ側（Python CGI）

`app/api/` は、PWA から届いたメモを保存する CGI です。標準ライブラリだけで書き、Python 3.8 で動く書き方にしています（[ADR 0003](adr/0003-server-language.md)）。

いまできるのは**記録の保存だけ**です。相談の返事、まとめ処理、自分像の提案は、まだありません。

## 置き場所
| 場所 | 中身 |
|---|---|
| 公開フォルダの `memo/pwa/` | 画面（`app/pwa/` をそのまま） |
| 公開フォルダの `memo/api/` | `memos.cgi`（755）と `memoserver/`（中身の Python） |
| `~/memo-companion-data/`（公開フォルダの外。700） | `memos/YYYY-MM.md`（メモ。600）、`tokens.txt`（端末のログイン。600） |

PWA は、自分と同じサーバの `../api/memos.cgi` に送ります（`app/pwa/sync.js`）。

## API
`POST memo/api/memos.cgi`

- ヘッダ `X-Memo-Token: <端末のトークン>`。`Authorization` ヘッダは使いません（Apache の設定によっては CGI に渡らないため）。
- 本文 `{"memos": [{"id", "ts", "tz", "author": "me", "text", "cont"?}]}`。`ts` は端末の時刻（ミリ秒）、`tz` は端末の時差（分。日本なら 540）。月のファイルと見出しの時刻は、端末の暦で決めます。
- 返事 `{"saved": [...], "already": [...], "rejected": [{"id", "reason"}]}`。`saved` と `already` に入った ID は、端末で送信済みにします。同じ ID を送り直しても二重にはなりません。
- 受け取るのは本人のメモ（`author: "me"`）だけです。AI の返事はサーバが作ります（原則1）。
- ファイルには届いた順に追記します。並べ替えは、読む側（`format.js` の `compareMemos`、まとめ処理）で行います。

## サーバに置いて確かめる（作者用。導入の手順書は QR での導入ができてから）
1. 手元で `python tools/make_zip.py` を実行して、`dist/memo-companion.zip` を作る。
2. ファイルマネージャで公開フォルダに上げて展開する。`memo/api/memos.cgi` が 755 になっていることを確かめる。
3. SSH で端末のトークンを作る。表示された URL をスマホで開く（`#token=` は1回で覚え、URL からは消える）。
   ```sh
   cd ~/www/memo/api && python3 -m memoserver.tokens add "テスト端末" https://<自分のドメイン>/memo/pwa/
   ```
4. PWA で1件記録する。時刻の横の ● が消えれば送れている。
5. SSH で `cat ~/memo-companion-data/memos/$(date +%Y-%m).md` を見て、見出しと本文が入っていることを確かめる。
6. 端末を取り消すときは、`~/memo-companion-data/tokens.txt` からその行を消す。

## テスト
| 種類 | 何を確かめるか | コマンド |
|---|---|---|
| サーバの単体 | 追記の形、二重にならない、月の分け方、見出しの逃がし、受け取らないメモ、ログイン、CGI の入口 | `npm run test:server` |
| 2つの言語の約束 | サーバが書いた Markdown を、PWA の `parseMarkdown` が同じメモとして読めるか（Python がなければ飛ばす） | `npm test` |
| E2E | トークンの受け取り、送信して ● が消える、届かないときは未送信のまま | `npm run test:e2e` |

手元の Python はサーバ（3.8）より新しいことが多いので、3.9 以降の書き方（`list[str]`、`match`、`str.removeprefix` など）を使わないよう気をつけます。
