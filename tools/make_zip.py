"""サーバに上げる zip を作る。

    python tools/make_zip.py                          → dist/memo-companion.zip（本番。中は memo/）
    python tools/make_zip.py --instance staging       → dist/memo-staging.zip（中は memo-staging/。偽の AI）
    python tools/make_zip.py --instance staging --ai real   （ステージングで本物の AI Engine を使う）

zip の中は <フォルダ>/pwa/（画面）と <フォルダ>/api/（CGI）。ステージングには <フォルダ>/check/（確認ページ）と
<フォルダ>/api/instance.json（データの置き場 ~/memo-companion-staging-data/ と AI の種類）も入れる（docs/staging.md）。
.cgi は LF・パーミッション 755 を記録する（さくらのファイルマネージャで展開するとパーミッションが残る。docs/spike-sakura-1h.md）。
"""

import argparse
import json
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
SKIP_DIRS = {"__pycache__", "data", "export"}
SKIP_NAMES = {".DS_Store", "Thumbs.db", "instance.json"}
TEXT = {".cgi", ".py", ".js", ".css", ".html", ".webmanifest", ".svg", ".md", ".json"}

INSTANCES = {
    # 名前: (zip の中のフォルダ, データの置き場, check/ を入れるか)
    "prod": ("memo", None, False),
    "staging": ("memo-staging", "memo-companion-staging-data", True),
}


def files(with_check):
    for p in sorted(APP.rglob("*")):
        rel = p.relative_to(APP)
        if not p.is_file() or set(rel.parts) & SKIP_DIRS or p.name in SKIP_NAMES:
            continue
        if p.name.startswith("_") and p.suffix == ".html":  # 手元の試し用（_seed.tmp.html など）
            continue
        if rel.parts[0] == "check" and not with_check:
            continue
        yield p, rel


def _info(name, mode):
    # 毎回いまの時刻にする。固定だとサーバの更新日時が変わらず、スマホが数時間、古い画面を使い続ける。
    now = datetime.now()
    info = zipfile.ZipInfo(name, date_time=(now.year, now.month, now.day, now.hour, now.minute, now.second // 2 * 2))
    info.create_system = 3  # Unix
    info.external_attr = (0o100000 | mode) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def build(instance="prod", ai="fake", out_dir=None, quiet=False):
    folder, data_name, with_check = INSTANCES[instance]
    dist = Path(out_dir) if out_dir else ROOT / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    out = dist / ("memo-companion.zip" if instance == "prod" else "%s.zip" % folder)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p, rel in files(with_check):
            data = p.read_bytes()
            if p.suffix in TEXT:
                data = data.replace(b"\r\n", b"\n")
            mode = 0o755 if p.suffix == ".cgi" else 0o644
            info = _info("%s/%s" % (folder, rel.as_posix()), mode)
            z.writestr(info, data)
            if not quiet:
                print(oct(mode), info.filename)
        if data_name:
            inst = {"name": instance, "data_dir_name": data_name, "ai": ai}
            z.writestr(_info("%s/api/instance.json" % folder, 0o644), json.dumps(inst, ensure_ascii=False) + "\n")
            if not quiet:
                print("0o644 %s/api/instance.json %s" % (folder, json.dumps(inst, ensure_ascii=False)))
    if not quiet:
        print(out)
    return out


def main():
    ap = argparse.ArgumentParser(description="サーバに上げる zip を作る")
    ap.add_argument("--instance", choices=sorted(INSTANCES), default="prod")
    ap.add_argument("--ai", choices=["fake", "real"], default="fake", help="ステージングの AI（既定: fake＝AI Engine を呼ばない）")
    ap.add_argument("--out-dir", help="出力先（既定: dist/）")
    args = ap.parse_args()
    build(args.instance, args.ai, args.out_dir)


if __name__ == "__main__":
    main()
