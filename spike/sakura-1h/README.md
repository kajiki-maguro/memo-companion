# さくらのサーバでの1時間確認（スパイク）

[docs/spike-sakura-1h.md](../../docs/spike-sakura-1h.md) の表を埋めるための使い捨てのファイル。結果を表と ADR 0003 に書いたら、サーバから消す。

| ファイル | 確認 |
|---|---|
| `probe.cgi` | #1 Python の場所とバージョン（`/bin/sh` で動くので、Python のパスが違っても動く） |
| `env.cgi` | 手 b を消せるか（1行目を `#!/usr/bin/env python3` にしても動くか） |
| `hello.cgi` | #2 Python CGI が動くか／#5 sqlite3／#6 公開フォルダの外に書けるか |
| `ai.cgi` | #3 AI Engine に HTTPS で送れるか／#4 秒数と時間制限／#10 `reasoning_effort` |
| `info.php` | #7 PHP のバージョンと SQLite |
| `noperm.cgi` + `fix.php` | 救済策ア: PHP から `.cgi` のパーミッションを直せるか（`noperm.cgi` はわざと 644。先に開くと 403/500 になるのが正しい → `fix.php` → もう一度 `noperm.cgi`） |
| `make_zip.py` | #8 LF・755 を入れた zip を作る（展開してパーミッションが残るかを見る） |

## 手順
1. `python spike/sakura-1h/make_zip.py` で `dist/spike.zip` を作る。
2. サーバのファイルマネージャで `~/www/` に `spike.zip` を上げて展開する。
3. `https://<初期ドメイン>/spike/probe.cgi` を開く。
   - 開けない（500 / 403）→ 展開でパーミッションが消えた可能性。`.cgi` を 755 にして開き直す（#8 の手数に +1）。
4. probe の結果の Python のパスが `/usr/local/bin/python3` と違えば、`hello.cgi` と `ai.cgi` の1行目を直す（#8 の手数に +1）。
5. `env.cgi`、`hello.cgi`、`info.php` を開く。続けて `noperm.cgi`（開けないのが正しい）→ `fix.php` → もう一度 `noperm.cgi` を開く。
6. `~/memo-companion-data/secrets.env` を作る（600）。中身は `ai.cgi` の先頭のコメントのとおり。
7. `ai.cgi?pass=...&effort=low` → `effort=high` → `effort=low&long=1` の順に開く（計3リクエスト）。
8. 終わったら `~/www/spike/` を消す。
