"""確認 #8 用: アップロードする zip を作る。

.cgi は LF・パーミッション 755 を zip の中に記録する。サーバのファイルマネージャで展開したときに
パーミッションが残るか（= 利用者が「属性変更」をしなくて済むか）を見るため。

    python spike/sakura-1h/make_zip.py   → spike/sakura-1h/dist/spike.zip
"""

import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = ["probe.cgi", "hello.cgi", "env.cgi", "ai.cgi", "info.php", "noperm.cgi", "fix.php"]
# 救済策アの確認のため、わざとパーミッションを付けない .cgi
NO_EXEC = {"noperm.cgi"}


def main() -> None:
    dist = HERE / "dist"
    dist.mkdir(exist_ok=True)
    out = dist / "spike.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            data = (HERE / name).read_bytes().replace(b"\r\n", b"\n")
            info = zipfile.ZipInfo("spike/" + name, date_time=(2026, 11, 22, 0, 0, 0))
            info.create_system = 3  # Unix
            mode = 0o755 if name.endswith(".cgi") and name not in NO_EXEC else 0o644
            info.external_attr = (0o100000 | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    print(out)


if __name__ == "__main__":
    main()
