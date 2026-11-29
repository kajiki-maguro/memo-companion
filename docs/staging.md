# ステージングと、サーバでの確認を楽にする道具

サーバでの確認（[docs/server.md](server.md) の S1〜S18、[docs/pwa.md](pwa.md) の実機の10項目）を、短いコマンドとスマホの画面で回すための道具です。

| 道具 | 何をするか |
|---|---|
| ステージング | 本番（`memo/`、`~/memo-companion-data/`）とは別の場所（`memo-staging/`、`~/memo-companion-staging-data/`）に置く。中身はダミー人物だけ。本番のメモに触れずに試せる |
| 偽の AI | ステージングの既定。AI Engine を呼ばず、入力にある ID を引いた決まった文を返す。配線の確認でリクエストを使わない |
| SSH のラッパー `tools/sakura.py` | 上げて展開する・トークンを作って QR を出す・ダミー人物を置く・まとめ処理と相談のコマンド・掃除を、1行のコマンドにする。人も AI もこの入口を使う |
| 確認モード（「✓確認」） | ステージングの PWA の右上に出る。項目ごとの手順、自動で分かったこと、○／×／メモ、結果の Markdown を1画面にまとめる |

## SSH の準備（最初に1回。20分）
パスワードを打たずに、鍵でログインできるようにします。PowerShell で行います。PowerShell の ssh（Windows の OpenSSH）は、ssh-agent に覚えさせた鍵をそのまま使えるためです。Git Bash の ssh は、別の ssh-agent を使います。

1. 鍵を作る。パスフレーズは付ける（推奨）。
   ```powershell
   ssh-keygen -t ed25519 -f $HOME\.ssh\sakura_ed25519 -C memo-companion
   ```
2. 公開鍵をサーバに登録する。いつものパスワードでのログインを、この1回だけ使う。`<アカウント>` と `<初期ドメイン>` は、さくらのコントロールパネルにある名前に置き換える。
   ```powershell
   type $HOME\.ssh\sakura_ed25519.pub | ssh <アカウント>@<初期ドメイン> "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
   ```
3. `~/.ssh/config`（`C:\Users\<名前>\.ssh\config`）に、短い名前を足す。
   ```
   Host sakura
     HostName <初期ドメイン>
     User <アカウント>
     IdentityFile ~/.ssh/sakura_ed25519
     IdentitiesOnly yes
   ```
4. ssh-agent に鍵を覚えさせる。パスフレーズを毎回打たずに済む。最初の2行は、管理者の PowerShell で1回だけ行う。
   ```powershell
   Get-Service ssh-agent | Set-Service -StartupType Automatic
   Start-Service ssh-agent
   ssh-add $HOME\.ssh\sakura_ed25519
   ```
5. 設定ファイルを作る。`tools/server.example.env` を `tools/server.local.env` に写して、`DOMAIN` を書き換える（`*.local.*` は gitignore 済み）。
6. 確かめる。`ok`、Python 3.8 のパス、`unzip` のパス、`www` が出ればよい。
   ```powershell
   python tools/sakura.py doctor
   ```

ラッパーは `BatchMode=yes` で SSH を使います。そのため、鍵が使えないときはパスワードを聞かずにすぐ止まります（AI が動かしても、入力待ちで止まらない）。

## ラッパーの使い方
既定の相手はステージングです。本番に触るときは `--prod` を付けます。どのコマンドも `--dry-run` を付けると、SSH のコマンドを表示するだけで実行しません。

```powershell
python tools/sakura.py deploy                   # zip を作って上げて展開する（ステージング・偽の AI）
python tools/sakura.py token "わたしのiPhone"     # トークンを作り、QR を手元のブラウザに出す（URL は画面に出さない）
python tools/sakura.py seed                     # ダミー人物のメモを置く
python tools/sakura.py run digest --max 21      # ダイジェスト（偽の AI ならリクエストは使わない）
python tools/sakura.py run reflect all --days 60
python tools/sakura.py run ask show m-20261108-2200
python tools/sakura.py ls                       # データの置き場のファイルと権限（S9）
python tools/sakura.py cat themes.md            # 中身を見る（secrets.env と tokens.txt は見せない）
python tools/sakura.py clean                    # ステージングのデータを消す（トークンと鍵は残す）
python tools/sakura.py shell                    # API のフォルダで SSH を開く（人が自由に触るとき）
```

本物の AI Engine をステージングで使うときは、次の2つを行います。

```powershell
python tools/sakura.py copy-secrets             # 本番の secrets.env をステージングに写す
python tools/sakura.py deploy --ai real
```

- 偽の AI を遅くして、CGI がどれだけ待てるかを、リクエストを使わずに測ることもできます。instance.json の `fake_delay`（秒）で指定します。CGI の中で作る形（`MEMO_ASK_MODE=inline`）のときに使います。いまはラッパーのコマンドが無いので、`shell` で `memo-staging/api/instance.json` を直します。
- トークンの QR は `dist/qr.local.html` に出ます。外のサーバは使いません。QR の部品は `app/check/vendor/qrcode.js`（qrcode-generator、MIT、Kazuhiko Arase）です。読んだら消してかまいません。

## 確認モード（「✓確認」）
- ステージングの PWA（`…/memo-staging/pwa/`）だけに出ます。本番の zip には `check/` が入りません。手元では `…/app/pwa/?check` で開けます。
- 別のページではなく PWA の中に組み込んだのは、iPhone ではホーム画面のアプリと Safari とで、保存場所（localStorage・IndexedDB）が分かれるためです。別のページからは、ホーム画面のアプリの中のメモや状態を読めません。
- 自動で分かること（その場で測って、項目の下に出す）:
  - ホーム画面から開いているか
  - Service Worker、保存を消されにくくする設定、共有シートでファイルを渡せるか
  - ダークモード、ノッチの余白、画面の大きさ
  - ログイン、URL にトークンが残っていないか
  - メモと未送信の数、相談の状態と、返事までの秒数
  - サーバにつながるか
- 人は ○／×／− とメモを付けます。結果はその端末に残ります。最後に「結果を共有」で Markdown の表にして、チャットや `docs/server.md` に貼ります。
- 項目は `app/check/items.js` にあります。`docs/server.md` と `docs/pwa.md` の表を変えたら、こちらもそろえます。

## 1回目の進め方（人。約60分）
1. SSH の準備（上。最初だけ）
2. `deploy` → `seed` → `token "わたしのiPhone"` → スマホで QR を読む
3. スマホで「✓確認」を開き、上から順に試す
   - S12 の前に、手元で `run digest --max 21` と `run reflect all --days 60` を動かす
4. 偽の AI で一通り通ったら、`copy-secrets` → `deploy --ai real` で、S15〜S17 だけ本物の AI で試す（約25リクエスト。ダイジェストを作り直すなら `run digest --max 21 --force`）
5. 「結果を共有」で Markdown を作り、チャットに貼る
6. 終わったら `clean`

## AI に動かしてもらうとき（案。まだ設定していない）
- Claude Code の許可には `python tools/sakura.py *` だけを足し、本番に触る `python tools/sakura.py --prod *` は許可しない。`ssh` や `scp` を直接使うことも許可しない。
- AI 用の鍵を分けると、`authorized_keys` の `command=` で、できることをさらに絞れる（さくらで効くかは確かめていない）。
- AI が見るのはコマンドの出力だけにする。トークンの URL は出さない（`token` は QR のファイルだけを作る）。

## 参考: ほかの手段（推測を含む）
| 手段 | 向いていること | このリポジトリで主にしない理由 |
|---|---|---|
| WinSCP | ファイルを見る・上げるのを画面で行う | AI が同じ手順をたどれない。手順が人の操作に残る |
| VS Code Remote-SSH | サーバのファイルを開いて直す | サーバ側に VS Code の部品を置くが、FreeBSD には対応していない（さくらのレンタルサーバは FreeBSD） |
| Fabric・Ansible | 多くのサーバに同じ作業をする | 依存が増える。サーバ1台・手順が少ないので大げさ |
| `~/.ssh/config` だけ | ログインを短くする | 上の「SSH の準備」で使う。コマンドの長さとトークンの書き写しは残る |
