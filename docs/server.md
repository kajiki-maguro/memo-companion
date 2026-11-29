# サーバ側（Python CGI）

`app/api/` は、PWA から届いたメモを保存する CGI です。標準ライブラリだけで書き、Python 3.8 で動く書き方にしています（[ADR 0003](adr/0003-server-language.md)）。

いまできるのは、次の3つです。

- **記録の保存**（`memos.cgi`）
- SSH から手で動かす**まとめ処理**: 日次ダイジェスト → テーマ → 自分像の提案
- **自分像の承認と `USER.md` の書き出し**（`me.cgi`。[ADR 0006](adr/0006-self-image-approval.md)）

相談の返事はまだありません。

## 置き場所
| 場所 | 中身 |
|---|---|
| 公開フォルダの `memo/pwa/` | 画面（`app/pwa/` をそのまま） |
| 公開フォルダの `memo/api/` | `memos.cgi` `me.cgi`（755）と `memoserver/`（中身の Python とプロンプト） |
| `~/memo-companion-data/`（公開フォルダの外。700） | `memos/YYYY-MM.md`（メモ。600）、`tokens.txt`（端末のログイン。600）、`secrets.env`（AI Engine の鍵。600）、`digest/YYYY-MM-DD.md`（日次ダイジェスト。600）、`themes.md`（テーマ）、`proposals/me-*.json`（自分像の提案と状態）、`me.md`（承認した自分像。正本）、`export/USER.md`（ほかの AI に渡す用）、`requests.jsonl`（送った回数・秒数・トークン数だけ。600） |

PWA は、自分と同じサーバの `../api/memos.cgi` に送ります（`app/pwa/sync.js`）。

## API
`POST memo/api/memos.cgi`

- ヘッダ `X-Memo-Token: <端末のトークン>`。`Authorization` ヘッダは使いません（Apache の設定によっては CGI に渡らないため）。
- 本文 `{"memos": [{"id", "ts", "tz", "author": "me", "text", "cont"?}]}`。`ts` は端末の時刻（ミリ秒）、`tz` は端末の時差（分。日本なら 540）。月のファイルと見出しの時刻は、端末の暦で決めます。
- 返事 `{"saved": [...], "already": [...], "rejected": [{"id", "reason"}]}`。`saved` と `already` に入った ID は、端末で送信済みにします。同じ ID を送り直しても二重にはなりません。
- 受け取るのは本人のメモ（`author: "me"`）だけです。AI の返事はサーバが作ります（原則1）。
- ファイルには届いた順に追記します。並べ替えは、読む側（`format.js` の `compareMemos`、まとめ処理）で行います。

`GET memo/api/me.cgi` / `POST memo/api/me.cgi`（自分像。[ADR 0006](adr/0006-self-image-approval.md)）

- ヘッダは `memos.cgi` と同じ `X-Memo-Token`。
- `GET` → `{"pending": [カード...], "me": [承認済みの項目...]}`。カードは `{"id", "section", "text", "evidence", "unknown", "status"}`。
- `GET ?file=USER.md` → 承認済みだけの `USER.md`（Markdown。ID は外す）。
- `POST {"action": "approve" | "reject" | "rephrase", "id": "p-…", "text"?: "言い直した文"}` → 決めたあとの状態（`GET` と同じ形）。決め済みのカードは 409。

## サーバに置いて確かめる（作者用。導入の手順書は QR での導入ができてから）
1. 手元で `python tools/make_zip.py` を実行して、`dist/memo-companion.zip` を作る。
2. ファイルマネージャで公開フォルダに上げて展開する。`memo/api/memos.cgi` が 755 になっていることを確かめる。
3. SSH で端末のトークンを作る。表示された URL をスマホで開く（`#token=` は1回で覚え、URL からは消える）。
   ```sh
   cd ~/www/memo/api && python3 -B -m memoserver.tokens add "テスト端末" https://<自分のドメイン>/memo/pwa/
   ```
4. PWA で1件記録する。時刻の横の ● が消えれば送れている。
5. SSH で `cat ~/memo-companion-data/memos/$(date +%Y-%m).md` を見て、見出しと本文が入っていることを確かめる。
6. 端末を取り消すときは、`~/memo-companion-data/tokens.txt` からその行を消す。

### 手作業で確かめること（手元のテストでは確かめられないもの）
サーバに初めて置いたときに1回まわします。結果は、日付と一緒にこの表に書き足します。

| # | 確かめること | 気にしている点 | 結果 |
|---|---|---|---|
| S1 | 展開後の `memos.cgi` が 755 のまま | zip のパーミッションが残るか（1時間確認では残った） | 未 |
| S2 | トークン作成のコマンドが動き、`tokens.txt` が 600 で作られる | サーバの Python 3.8.12 で動くか（手元は 3.13） | 未 |
| S3 | スマホで `#token=` の URL を開くと、URL からトークンが消える | 実機のブラウザでも `history.replaceState` が効くか | 未 |
| S4 | 1件記録すると ● が消え、`memos/YYYY-MM.md` に正しい見出し（日本時間）と本文が入る | `X-Memo-Token` ヘッダが CGI に渡るか、時差の扱い | 未 |
| S5 | 電波を切って記録 → 電波を戻すと送られる（● が消える） | `online` のときに送り直すか | 未 |
| S6 | 同じメモが二重にならない（2台、または開き直して送り直しても） | 重複の確認、ファイルのロック（FreeBSD の `fcntl`） | 未 |
| S7 | 違うトークンでは保存されない（401） | ログインの確認 | 未 |
| S8 | `memo/api/` の下に `__pycache__` ができていない | 公開フォルダを汚さないか | 未 |
| S9 | `~/memo-companion-data/` が 700、`memos/*.md` が 600 | 公開フォルダの外・権限（原則8） | 未 |
| S10 | ダミー人物で `memoserver.digest --dry-run` → `--max 1` が動き、`digest/YYYY-MM-DD.md`（600）ができる。`requests.jsonl` に1行増える | サーバの Python 3.8・OpenSSL 1.0.2k で AI Engine に送れるか（1時間確認の `ai.cgi` と同じ送り方） | 未 |
| S11 | `memoserver.reflect all --days 60`（ダミー人物）で `themes.md` と `proposals/me-*.json` ができ、カードが10件以上に分かれる | 1回の送信の時間（SSH なので CGI の時間制限は関係ない）、案の見出しのゆれ | 未 |
| S12 | `me.cgi` を開く（PWA の起動）と「提案が N 件」が出て、承認・言い直し・却下が `me.md` に反映される。`me.md` と `export/USER.md` が 600 | `me.cgi` が 755 のまま、GET のときもトークンのヘッダが CGI に渡るか | 未 |
| S13 | メニュー →「USER.md を書き出す」で、iPhone は共有シートが開く（「ファイルに保存」できる）。Android とパソコンはダウンロード | 共有シートがタップのすぐ後に呼ばれているか（`USER.md` は先に読んでおく） | 未 |
| S14 | 根拠のメモのボタンを押すと、その端末にあるメモの本文が出る（別の端末で書いたメモは ID のまま） | 根拠が見える、の売りが実機で伝わるか | 未 |

## まとめ処理の1段目（日次ダイジェスト）
1日分の本人のメモを AI Engine に送り、最大5行の要約を `~/memo-companion-data/digest/YYYY-MM-DD.md` に書きます。プロンプトは手元の検証と同じ `memoserver/prompts/digest.md` です（`experiments/abstraction/prompts/digest.md` と同じ中身であることをテストで確かめています）。

CGI の時間制限をまだ測っていないので、この段階では SSH から手で動かします。原則7（CRON を利用者に設定させない。開いたときに行う）に合わせて画面から動かすのは、時間制限を確かめてからです。

```sh
cd ~/www/memo/api
python3 -B -m memoserver.digest --dry-run                 # 送らずに、作る日と量だけ見る
python3 -B -m memoserver.digest --max 1                   # まだ無い日のうち、古い日から1日分（1リクエスト）
python3 -B -m memoserver.digest --day 2026-11-06 --force  # その日を作り直す
```

- `-B` は公開フォルダに `__pycache__` を作らないためです（確認 S8）。
- 渡すのは本人のメモ（`me`）だけです。AI の返事は渡しません（原則1）。今日（4時区切り）の分は作りません。
- 作成済みの日は呼び直しません。`--max`（既定1）で1回に送る数を抑えます（無償プランは月3,000リクエスト）。
- 返事に、その日のメモに無い ID があれば表示します（作り話の目印）。
- `--root <フォルダ>` で別の置き場を使えます。ダミー人物で試すときは、`samples/dummy-persona/memos/*.md` を `<フォルダ>/memos/` に上げて使います（鍵は既定の `~/memo-companion-data/secrets.env` を読みます）。

## まとめ処理の2段目・3段目（テーマ → 自分像の提案）
ダイジェストから、テーマ（`themes.md`）と自分像の提案（`proposals/me-*.json`）を作ります。プロンプトは手元の検証 v2 と同じ `memoserver/prompts/themes.md` と `me.md` です。提案は PWA に「📋 提案が N 件」として出て、承認したものだけが `me.md` と `export/USER.md` に入ります（[ADR 0006](adr/0006-self-image-approval.md)）。

```sh
cd ~/www/memo/api
python3 -B -m memoserver.reflect --dry-run     # 送らずに、使うダイジェストの日数と量だけ見る
python3 -B -m memoserver.reflect all           # テーマ → 自分像の提案（2リクエスト）
python3 -B -m memoserver.reflect propose       # 提案だけ作り直す（1リクエスト。前の待ちの提案は置き換え）
```

- 既定では、直近28日分（今日を除く）のダイジェストを使います。ダミー人物（2026-10-19〜11-08）は古いので、`--days 60` を付けます。
- 2回目からは、承認した自分像（`me.md`）と却下した案を添えて、同じことを出さないよう頼みます。
- PWA（`me.cgi`）が読むのは既定の置き場（`~/memo-companion-data/`）だけです。画面で承認まで試すとき（S12〜S14）は、既定の置き場で動かします。サーバにテストの記録しか無いうちは、そこにダミー人物のメモを置いて試し、終わったら `digest/` `themes.md` `proposals/` `me.md` `export/` を消します。

## テスト
| 種類 | 何を確かめるか | コマンド |
|---|---|---|
| サーバの単体 | 追記の形、二重にならない、月の分け方、見出しの逃がし、受け取らないメモ、ログイン、CGI の入口。ダイジェスト（読み込み・4時の区切り・AI の返事を渡さない・作成済みをとばす・dry-run）。テーマと提案（使う日の範囲、2回目に承認済みと却下を添える）。カードの分け方（検証 v2 の実際の出力）、承認・言い直し・却下、`me.md` と `USER.md`、`me.cgi`。AI Engine には送らない | `npm run test:server` |
| 2つの言語の約束 | サーバが書いた Markdown を、PWA の `parseMarkdown` が同じメモとして読めるか（Python がなければ飛ばす） | `npm test` |
| E2E | トークンの受け取り、送信して ● が消える、届かないときは未送信のまま | `npm run test:e2e` |

手元の Python はサーバ（3.8）より新しいことが多いので、3.9 以降の書き方（`list[str]`、`match`、`str.removeprefix` など）を使わないよう気をつけます。
