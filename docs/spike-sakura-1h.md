# さくらのサーバでの1時間確認

[ADR 0003](adr/0003-server-language.md)（言語）と、PWA の前提を決めるための確認。結果は下の表に書き込む。

## 準備
- [ ] さくらのレンタルサーバ（スタンダード）を用意する（Zennfes のクーポンで92日間無料。クレジットカード払いなら、解約の期限をカレンダーに入れる）
- [ ] 無料 SSL を有効にする
- [ ] さくらの AI Engine に登録し、アカウントトークンを発行する
- [ ] AI Engine の利用規約で、データの扱い（学習に使うか、保存期間、国内で完結するか）を原文で確認する

## 確認すること
| # | 確認 | 方法 | 結果 |
|---|---|---|---|
| 1 | Python 3 のバージョン | SSH で `python3 --version`、`which python3` | |
| 2 | Python CGI が動くか | ファイルマネージャで `hello.cgi`（1行目 `#!/usr/local/bin/python3` など。LF・755）を置いて開く | |
| 3 | CGI から AI Engine に HTTPS で送れるか | `urllib.request` で `https://api.ai.sakura.ad.jp/v1/chat/completions` に1回送る | |
| 4 | 返事にかかる秒数と、CGI の時間制限 | 3 で時間を測る。長めの出力でタイムアウトするか見る | |
| 5 | `sqlite3` が使えるか | `import sqlite3` | |
| 6 | 公開フォルダの外に書き込めるか | `~/memo-companion-data/` に書く | |
| 7 | PHP のバージョンと SQLite | 管理画面、`phpinfo()` | |
| 8 | 導入手順の手数 | Python と PHP それぞれで、技術者でない人向けの手順を箇条書きにして数える | Python: 手 / PHP: 手 |
| 9 | iPhone のホーム画面から開いた PWA でログインが続くか | 静的な HTML ＋ manifest ＋ Cookie で試す | |
| 10 | `reasoning_effort` が AI Engine で効くか | 3 で `low` と `high` を比べる | |

## 判定
- 2 か 3 が駄目 → PHP
- 8 で Python が3手以上多い → PHP
- それ以外 → Python
