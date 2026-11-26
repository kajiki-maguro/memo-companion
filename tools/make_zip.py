"""サーバに上げる zip を作る。

    python tools/make_zip.py   → dist/memo-companion.zip

zip の中は memo/pwa/（画面）と memo/api/（CGI）。.cgi は LF・パーミッション 755 を記録する
（さくらのファイルマネージャで展開するとパーミッションが残る。docs/spike-sakura-1h.md）。
"""

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
SKIP_DIRS = {"__pycache__", "data", "export"}
SKIP_NAMES = {".DS_Store", "Thumbs.db"}
TEXT = {".cgi", ".py", ".js", ".css", ".html", ".webmanifest", ".svg", ".md"}


def files():
    for p in sorted(APP.rglob("*")):
        rel = p.relative_to(APP)
        if not p.is_file() or set(rel.parts) & SKIP_DIRS or p.name in SKIP_NAMES:
            continue
        if p.name.startswith("_") and p.suffix == ".html":  # 手元の試し用（_seed.tmp.html など）
            continue
        yield p, rel


def main():
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    out = dist / "memo-companion.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p, rel in files():
            data = p.read_bytes()
            if p.suffix in TEXT:
                data = data.replace(b"\r\n", b"\n")
            info = zipfile.ZipInfo("memo/" + rel.as_posix(), date_time=(2026, 11, 27, 0, 0, 0))
            info.create_system = 3  # Unix
            mode = 0o755 if p.suffix == ".cgi" else 0o644
            info.external_attr = (0o100000 | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
            print(oct(mode), info.filename)
    print(out)


if __name__ == "__main__":
    main()
