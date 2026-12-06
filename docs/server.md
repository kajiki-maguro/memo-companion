# サーバ側（Python CGI）

`app/api/` は、PWA から届いたメモを保存する CGI です。標準ライブラリだけで書き、Python 3.8 で動く書き方にしています（[ADR 0003](adr/0003-server-language.md)）。

いまできるのは、次の3つです。

- **記録の保存**（`memos.cgi`）
- SSH から手で動かす**まとめ処理**: 日次ダイジェスト → テーマ → 自分像の提案
- **自分像の承認と `USER.md` の書き出し**（`me.cgi`。[ADR 0006](adr/0006-self-image-approval.md)）
- **普通の相談の返事**（`ask.cgi`。受け付けて、裏で作り、PWA が取りに来る。[ADR 0007](adr/0007-ask.md)）

深い相談と「続けて相談」はまだありません。

## 置き場所
| 場所 | 中身 |
|---|---|
| 公開フォルダの `memo/pwa/` | 画面（`app/pwa/` をそのまま） |
| 公開フォルダの `memo/api/` | `memos.cgi` `me.cgi` `ask.cgi`（755）と `memoserver/`（中身の Python とプロンプト） |
| `~/memo-companion-data/`（公開フォルダの外。700） | `memos/YYYY-MM.md`（メモ。600）、`tokens.txt`（端末のログイン。600）、`secrets.env`（AI Engine の鍵。600）、`digest/YYYY-MM-DD.md`（日次ダイジェスト。600）、`themes.md`（テーマ）、`proposals/me-*.json`（自分像の提案と状態）、`asks/<問いの ID>.json`（相談の受け付けと状態）、`me.md`（承認した自分像。正本）、`export/USER.md`（ほかの AI に渡す用）、`requests.jsonl`（送った回数・秒数・トークン数だけ。600） |

PWA は、自分と同じサーバの `../api/memos.cgi` に送ります（`app/pwa/sync.js`）。

## API
`POST memo/api/memos.cgi`

- ヘッダ `X-Memo-Token: <端末のトークン>`。`Authorization` ヘッダは使いません（Apache の設定によっては CGI に渡らないため）。
- 本文 `{"memos": [{"id", "ts", "tz", "author": "me", "text", "cont"?}]}`。`ts` は端末の時刻（ミリ秒）、`tz` は端末の時差（分。日本なら 540）。月のファイルと見出しの時刻は、端末の暦で決めます。
- 返事 `{"saved": [...], "already": [...], "rejected": [{"id", "reason"}]}`。`saved` と `already` に入った ID は、端末で送信済みにします。同じ ID を送り直しても二重にはなりません。
- 受け取るのは本人のメモ（`author: "me"`）だけです。AI の返事はサーバが作ります（原則1）。
- ファイルには届いた順に追記します。並べ替えは、読む側（`format.js` の `compareMemos`、まとめ処理）で行います。

`GET memo/api/memos.cgi`（他の端末で書いた本人のメモ。2026-11-29 決定）

- ヘッダは `POST` と同じ `X-Memo-Token`。
- 返事 `{"memos": [{"id", "at": "YYYY-MM-DD HH:MM", "author": "me", "text", "cont"?}]}`。`at` はファイルの見出しの時刻で、端末は自分の暦で読みます。
- 返すのは本人のメモだけです。AI の返事は返しません（返事は、その端末で相談したものだけを表示する）。
- `?since=YYYY-MM-DD HH:MM&after=<ID>` は、その1件より後ろだけを返します。1回の上限は 500 件で、続きがあれば `next`（`at` と `id`）が付きます。
- 端末は、同じ ID が既にあれば上書きしません。編集の同期はしません。

`GET memo/api/me.cgi` / `POST memo/api/me.cgi`（自分像。[ADR 0006](adr/0006-self-image-approval.md)）

- ヘッダは `memos.cgi` と同じ `X-Memo-Token`。
- `GET` → `{"pending": [カード...], "me": [承認済みの項目...]}`。カードは `{"id", "section", "text", "evidence", "unknown", "status"}`。
- `GET ?file=USER.md` → 承認済みだけの `USER.md`（Markdown。ID は外す）。
- `POST {"action": "approve" | "reject" | "rephrase", "id": "p-…", "text"?: "言い直した文"}` → 決めたあとの状態（`GET` と同じ形）。決め済みのカードは 409。

`POST memo/api/ask.cgi` / `GET memo/api/ask.cgi?ids=…`（普通の相談。[ADR 0007](adr/0007-ask.md)）

- ヘッダは `X-Memo-Token`。
- `POST {"id": "m-…（❓のメモ）", "tz": 540, "retry"?: true}` → 受け付けたら 202 `{"id", "status": "queued"}`。返事は裏で作る。決まった返事があれば 200 `{"id", "status": "done", "reply": {"id": "a-…", "ts", "author": "ai", "re", "text"}}`。
  - 問いがまだサーバに無いときは 409（PWA は次に送ったあとで頼み直す）。
  - 1日の上限を超えたら 429。
  - `error` のものは `retry: true` で作り直す。
- `GET ?ids=m-…,m-…` → `{"asks": {ID: {"status": "none" | "queued" | "running" | "done" | "error", "reply"?, "error"?}}}`。180秒より長く `running` のままなら `error` として返す。

## サーバに置いて確かめる（作者用。導入の手順書は QR での導入ができてから）
1. 手元で `python tools/make_zip.py` を実行して、`dist/memo-companion.zip` を作る。
2. ファイルマネージャで公開フォルダに上げて展開する。`memo/api/memos.cgi` が 755 になっていることを確かめる。
3. SSH で端末のトークンを作る（端末の名前は英数字だけ）。出てきた `…/pwa/qr.html#token=…` をパソコンのブラウザで開くと QR が出るので、スマホのカメラで読む（`#token=` は1回で覚え、URL からは消える）。トークンは `#` の後ろなのでサーバには送られず、`qr.html` はブラウザの中で QR を描くだけ。`--no-qr` を付けると、スマホで直接開く URL を出す。SSH の画面に QR を描く方式は、端末によって読めなかったのでやめた（2026-12-06）。
   ```sh
   cd ~/www/memo/api && python3 -B -m memoserver.tokens add "test-device" https://<自分のドメイン>/memo/pwa/
   ```
4. PWA で1件記録する。時刻の横の ● が消えれば送れている。
5. SSH で `cat ~/memo-companion-data/memos/$(date +%Y-%m).md` を見て、見出しと本文が入っていることを確かめる。
6. 端末を取り消すときは、`~/memo-companion-data/tokens.txt` からその行を消す。

### 手作業で確かめること（手元のテストでは確かめられないもの）
サーバに初めて置いたときに1回まわします。結果は、日付と一緒にこの表に書き足します。

ステージング（`memo-staging/`）と SSH のラッパー（`tools/sakura.py`）を使うと、コマンド1行と、スマホの「✓確認」の画面で回せます（[docs/staging.md](staging.md)）。下の手順のコマンドは、本番に直接置くときのものです。

| # | 確かめること | 気にしている点 | 結果 |
|---|---|---|---|
| S1 | 展開後の `memos.cgi` が 755 のまま | zip のパーミッションが残るか（1時間確認では残った） | 2026-11-29 ○ ステージング。`ask.cgi` `me.cgi` `memos.cgi` が `-rwxr-xr-x` |
| S2 | トークン作成のコマンドが動き、`tokens.txt` が 600 で作られる | サーバの Python 3.8.12 で動くか（手元は 3.13） | 2026-11-29 ○ ステージング。QR が出て、`tokens.txt` は 600 |
| S3 | スマホで `#token=` の URL を開くと、URL からトークンが消える | 実機のブラウザでも `history.replaceState` が効くか | 2026-11-29 ○ Android Chrome（ホーム画面）。ログイン はい、URL にトークンは残っていない |
| S4 | 1件記録すると ● が消え、`memos/YYYY-MM.md` に正しい見出し（日本時間）と本文が入る | `X-Memo-Token` ヘッダが CGI に渡るか、時差の扱い | 2026-11-29 ○ PC と Android Chrome。Android はメモ 23 件・未送信 0。見出しは日本時間。着いた順に末尾へ足すので、17:25 の分は 17:36 より後ろにある |
| S5 | 電波を切って記録 → 電波を戻すと送られる（● が消える） | `online` のときに送り直すか | 2026-11-29 △ Android Chrome。書き出し時点は未送信 0。本人メモでは、電波を戻しただけでは送られず、何か操作が要った。この端末の機内モードは Wi-Fi が残る |
| S6 | 同じメモが二重にならない（2台、または開き直して送り直しても） | 重複の確認、ファイルのロック（FreeBSD の `fcntl`） | 2026-11-29 ○ ステージング。同じ ID の見出しは1回だけ |
| S7 | 違うトークンでは保存されない（401） | ログインの確認 | 未 |
| S8 | `memo/api/` の下に `__pycache__` ができていない | 公開フォルダを汚さないか | 2026-11-29 ○ ステージング。`status` の [S8] は空 |
| S9 | `~/memo-companion-data/` が 700、`memos/*.md` が 600 | 公開フォルダの外・権限（原則8） | 2026-11-29 ○ ステージング。置き場は `drwx------`。「600 でない」は `memos/.lock` だけ |
| S10 | ダミー人物で `memoserver.digest --dry-run` → `--max 1` が動き、`digest/YYYY-MM-DD.md`（600）ができる。`requests.jsonl` に1行増える | サーバの Python 3.8・OpenSSL 1.0.2k で AI Engine に送れるか（1時間確認の `ai.cgi` と同じ送り方） | 2026-11-29 ○ ステージング・偽の AI。21日分に「その日に無い ID」は無い。本物の AI は未 |
| S11 | `memoserver.reflect all --days 60`（ダミー人物）で `themes.md` と `proposals/me-*.json` ができ、カードが10件以上に分かれる | 1回の送信の時間（SSH なので CGI の時間制限は関係ない）、案の見出しのゆれ | 2026-11-29 偽の AI で提案4件、「メモに無い ID」は無い。確認画面の × は `-days`（ハイフン1つ）で引数が拒否されたため。カード10件以上は本物の AI のとき |
| S12 | `me.cgi` を開く（PWA の起動）と「提案が N 件」が出て、承認・言い直し・却下が `me.md` に反映される。`me.md` と `export/USER.md` が 600 | `me.cgi` が 755 のまま、GET のときもトークンのヘッダが CGI に渡るか | 2026-11-29 ○ Android Chrome。承認・言い直し・却下はできた。書き出し時点は提案 0・承認済み 3。言い直し欄が空なのが分かりにくかった。`me.md` の権限は未確認 |
| S13 | メニュー →「USER.md を書き出す」で、iPhone は共有シートが開く（「ファイルに保存」できる）。Android とパソコンはダウンロード | 共有シートがタップのすぐ後に呼ばれているか（`USER.md` は先に読んでおく） | 2026-11-29 ○ Android Chrome。共有シートでファイルを渡せた。iPhone の「ファイルに保存」は未 |
| S14 | 根拠のメモのボタンを押すと、その端末にあるメモの本文が出る（別の端末で書いたメモは ID のまま） | 根拠が見える、の売りが実機で伝わるか | 2026-11-29 コードで、開いたときと電波が戻ったときに本人のメモを足すようにした（AI の返事は足さない。同じ ID は上書きしない）。実機で、もう一方の端末の本文が出るかは未 |
| S15 | SSH で `memoserver.ask show <ID>` が、渡す中身と字数を出す → `run <ID>` で返事ができ、`memos/` に `author: ai` で入る | AI に渡す量（何字か）と、かかる秒数 | 2026-11-29 ○ 流れだけ（偽の AI）。`m-20261129-1827-2` は 3006字、拾ったメモ 8件、status done、unknown 空、0.0秒。直近7日のダイジェストは 0日（ダミーは 11/8 まで） |
| S16 | スマホで「💬相談」→「相談しています…」→ 数十秒で返事が差し込まれる（`asks/<ID>.json` が `done`） | **裏のプロセスが CGI の終わったあとも動くか**。止められるなら `MEMO_ASK_MODE=inline` にして、CGI の中で何秒まで待てるかを見る | 2026-11-29 ○ Android Chrome・偽の AI。画面に返事が差し込まれた。`asks/*.json` の中身は S15 で見る |
| S17 | 返事の「根拠のメモ ▾」を開いて、メモの本文が出る。返事の中身が、メモに無いことを言っていないか（`asks/<ID>.json` の `unknown` が空か） | 根拠の付け方、作り話 | 未 |
| S18 | 電波を切って相談 → 電波を戻すと送られて、返事が届く。アプリを閉じて開き直しても、返事を取りに来る | 待ちの状態が端末に残るか | 2026-11-29 ○ Android Chrome・偽の AI。電波を戻した相談と、閉じて開き直した相談の両方で返事が届いた |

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

## 普通の相談（`ask.cgi`）
PWA で「💬相談」を押すと、❓のメモを送ったあとに `ask.cgi` が受け付け、裏で返事を作ります。返事は `memos/` に `author: ai` で入り、PWA が取りに来て差し込みます（[ADR 0007](adr/0007-ask.md)）。

```sh
cd ~/www/memo/api
python3 -B -m memoserver.ask show m-20261108-2200   # 送らずに、AI に渡す中身と字数を見る
python3 -B -m memoserver.ask run m-20261108-2200    # 返事を作る（1リクエスト）
python3 -B -m memoserver.ask pending                # 止まったまま・待ちのままの相談を作り直す
```

- 渡すもの: 承認した自分像（`me.md`）、テーマ、直近7日のダイジェスト、関係しそうな過去のメモ8件（文字の2文字ずつで探す）、今日のメモ、相談。AI の返事は渡しません。
- 裏で作るのが既定です。さくらで裏のプロセスが止められるようなら、`secrets.env` に `MEMO_ASK_MODE=inline` と書きます。受け付けた CGI の中で作るようになります。
- 1日に受け付けるのは20回までです（`secrets.env` の `MEMO_ASK_DAILY=` で変えられます）。
- ダミー人物で試したあとは、`asks/` と、`memos/` に入った `author: ai` の返事も消します（ダミー人物のメモと一緒に消せばよい）。

## テスト
| 種類 | 何を確かめるか | コマンド |
|---|---|---|
| サーバの単体 | 追記の形、二重にならない、月の分け方、見出しの逃がし、受け取らないメモ、ログイン、CGI の入口。ダイジェスト（読み込み・4時の区切り・AI の返事を渡さない・作成済みをとばす・dry-run）。テーマと提案（使う日の範囲、2回目に承認済みと却下を添える）。カードの分け方（検証 v2 の実際の出力）、承認・言い直し・却下、`me.md` と `USER.md`、`me.cgi`。相談（渡すもの・検索・受け付け・裏のプロセスを起こす・止まったもの・上限・返事の追記）、`ask.cgi`。AI Engine には送らない | `npm run test:server` |
| 2つの言語の約束 | サーバが書いた Markdown を、PWA の `parseMarkdown` が同じメモとして読めるか（Python がなければ飛ばす） | `npm test` |
| E2E | トークンの受け取り、送信して ● が消える、届かないときは未送信のまま | `npm run test:e2e` |

手元の Python はサーバ（3.8）より新しいことが多いので、3.9 以降の書き方（`list[str]`、`match`、`str.removeprefix` など）を使わないよう気をつけます。
