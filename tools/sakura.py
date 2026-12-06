"""さくらのレンタルサーバでの作業を、短いコマンド1つにする SSH のラッパー（docs/staging.md）。

人も AI も、この入口だけを使う。SSH の長いコマンド・パス・トークンの書き写しを無くすのが目的。
既定の相手はステージング（memo-staging/ と ~/memo-companion-staging-data/）。本番に触るコマンドは --prod が要る。

    python tools/sakura.py doctor                 # 設定と、鍵でログインできるかを確かめる
    python tools/sakura.py deploy                 # zip を作って上げて展開する（ステージング・偽の AI）
    python tools/sakura.py deploy --ai real       # ステージングで本物の AI Engine を使う
    python tools/sakura.py token "my-iphone"        # 端末のトークンを作り、QR を手元のブラウザに出す（名前は英数字）
    python tools/sakura.py revoke "borrowed-iphone" # 端末のログインを取り消す（使い終わったら）
    python tools/sakura.py devices                # 登録してある端末の一覧
    python tools/sakura.py status                 # S1・S8・S9（パーミッションと __pycache__）と、今日のリクエスト数
    python tools/sakura.py seed                   # ダミー人物のメモを置く（ステージングだけ）
    python tools/sakura.py run digest --max 21    # まとめ処理・相談のコマンド（memoserver.<名前>）
    python tools/sakura.py run reflect all --days 60
    python tools/sakura.py run ask show m-20261108-2200
    python tools/sakura.py ls                     # データの置き場のファイルと権限
    python tools/sakura.py cat themes.md          # データの置き場のファイルを見る（鍵とトークンは見せない）
    python tools/sakura.py copy-secrets           # 本番の secrets.env をステージングに写す（--ai real のとき）
    python tools/sakura.py clean                  # ステージングのデータを消す（トークンと鍵は残す）
    python tools/sakura.py shell                  # API のフォルダで SSH を開く（人が自由に触るとき）

どれも --dry-run を付けると、実行せずに SSH のコマンドだけを表示する。

設定は tools/server.local.env（gitignore 済み。見本は tools/server.example.env）:
    SSH_HOST=sakura                 # ~/.ssh/config の Host 名（鍵でログインする）
    DOMAIN=example.sakura.ne.jp     # 公開の URL のドメイン
    WWW_DIR=www                     # ホームから見た公開フォルダ

標準ライブラリだけ。Windows では System32 の OpenSSH（ssh / scp）を直接使う。
PATH の先頭が Git の ssh だと、Windows の ssh-agent に入れた鍵を見ず、
BatchMode ではパスフレーズも聞けないため、公開鍵を受け取ったあと署名で落ちる。
"""

import argparse
import html
import json
import os
import re
import shlex
import subprocess
import sys
import webbrowser
from pathlib import Path

def ssh_bin(name):
    """ssh / scp の実行ファイル。Windows は Git の ssh を避けて System32 の OpenSSH を使う。"""
    if sys.platform == "win32":
        exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "OpenSSH" / (name + ".exe")
        if exe.is_file():
            return str(exe)
    return name


ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True  # tools/__pycache__ を作らない
sys.path.insert(0, str(ROOT / "tools"))
if not sys.stdout.isatty():  # AI やパイプから動かしたときも UTF-8 で出す（端末では Python が自分で合わせる）
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import make_zip  # noqa: E402

CONFIG = ROOT / "tools" / "server.local.env"
QR_JS = ROOT / "app" / "check" / "vendor" / "qrcode.js"
DUMMY = ROOT / "samples" / "dummy-persona" / "memos"

INSTANCES = {
    # 名前: (公開フォルダの下の名前, データの置き場)
    "staging": ("memo-staging", "memo-companion-staging-data"),
    "prod": ("memo", "memo-companion-data"),
}
MODULES = {"digest", "reflect", "ask", "tokens"}
SECRET_FILES = {"secrets.env", "tokens.txt"}
# clean で消すもの（ステージングのデータの置き場の中だけ。トークンと鍵は残す）
CLEAN = ["memos", "digest", "themes.md", "proposals", "me.md", "rules.md", "export", "asks", "requests.jsonl"]
_SAFE_REL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


class SakuraError(Exception):
    pass


def load_config(path=CONFIG):
    if not path.exists():
        raise SakuraError(
            "%s がありません。tools/server.example.env を写して、SSH_HOST と DOMAIN を書いてください" % path.name)
    conf = {"WWW_DIR": "www"}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            conf[k.strip()] = v.split("#", 1)[0].strip().strip('"').strip("'")
    for k in ("SSH_HOST", "DOMAIN"):
        if not conf.get(k):
            raise SakuraError("%s に %s がありません" % (path.name, k))
    for k in ("SSH_HOST", "DOMAIN", "WWW_DIR"):
        if not re.match(r"^[A-Za-z0-9._@-]+$", conf[k]):
            raise SakuraError("%s の %s に使えない文字があります" % (path.name, k))
    return conf


class Runner:
    """ssh と scp を動かす。dry_run なら表示だけ。テストではこれを差し替える。"""

    def __init__(self, host, dry_run=False, out=print):
        self.host = host
        self.dry_run = dry_run
        self.out = out

    def _run(self, argv, capture=False, tty=False):
        if self.dry_run:
            self.out("[dry-run] " + " ".join(shlex.quote(a) for a in argv))
            return ""
        if tty:  # 人が触る SSH（shell）。そのまま端末につなぐ
            res = subprocess.run(argv)
            if res.returncode != 0:
                raise SakuraError("失敗（%d）" % res.returncode)
            return ""
        # サーバの出力（UTF-8）は Python が受け取って表示する。Windows の端末で日本語が化けないように。
        # 長いコマンド（ダイジェスト21日分など）でも進み具合が見えるよう、1行ずつ出す。
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        lines = []
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            lines.append(line)
            if not capture:
                self.out(line)
        proc.wait()
        if proc.returncode != 0:
            tail = "\n".join(lines[-5:]) if capture else ""
            raise SakuraError("失敗（%d）%s" % (proc.returncode, ("\n" + tail) if tail else ""))
        return "\n".join(lines) + ("\n" if lines else "")

    def ssh(self, script, capture=False, tty=False):
        # サーバのログインシェルが csh でも同じに動くよう、sh に渡す
        argv = [ssh_bin("ssh")] + (["-t"] if tty else ["-o", "BatchMode=yes"]) + [self.host, "sh -c " + shlex.quote(script)]
        return self._run(argv, capture=capture, tty=tty)

    def scp(self, local_paths, remote_dir):
        argv = [ssh_bin("scp"), "-q", "-o", "BatchMode=yes"] + [str(p) for p in local_paths] + ["%s:%s" % (self.host, remote_dir)]
        return self._run(argv)


class Sakura:
    def __init__(self, conf, runner, instance="staging", out=print):
        self.conf = conf
        self.r = runner
        self.instance = instance
        self.folder, self.data = INSTANCES[instance]
        self.out = out

    # ---- 場所 ----
    @property
    def api(self):
        return "~/%s/%s/api" % (self.conf["WWW_DIR"], self.folder)

    def url(self, page):
        return "https://%s/%s/%s/" % (self.conf["DOMAIN"], self.folder, page)

    def staging_only(self, what):
        if self.instance != "staging":
            raise SakuraError("%s はステージングだけで使えます" % what)

    # ---- コマンド ----
    def doctor(self):
        self.out("設定: SSH_HOST=%s DOMAIN=%s WWW_DIR=%s" % (self.conf["SSH_HOST"], self.conf["DOMAIN"], self.conf["WWW_DIR"]))
        got = self.r.ssh("echo ok; command -v python3; python3 --version; command -v unzip; ls -d ~/%s" % self.conf["WWW_DIR"],
                         capture=True)
        self.out(got.strip() or "（dry-run）")
        if not self.r.dry_run and not got.startswith("ok"):
            raise SakuraError("鍵でログインできませんでした（docs/staging.md「SSH の準備」）")

    def deploy(self, ai="fake"):
        z = make_zip.build("staging" if self.instance == "staging" else "prod", ai, quiet=True)
        self.r.scp([z], "")  # 送り先はホームからの相対（~ を解釈しない古い SSH サーバでも動くように）
        www = "~/" + self.conf["WWW_DIR"]
        self.r.ssh(
            "set -e; mkdir -p ~/{data} && chmod 700 ~/{data}; cd {www} && unzip -o -q ~/{zip} && rm -f ~/{zip}; "
            "find {folder} -name __pycache__ -type d -prune -exec rm -rf {{}} +; "
            "ls -l {folder}/api/*.cgi".format(data=self.data, www=www, zip=z.name, folder=self.folder))
        self.out("上げました: %s（AI: %s）" % (self.url("pwa"), ai if self.instance == "staging" else "real"))

    def token(self, label, show_url=False, open_browser=True):
        if not re.match(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}\Z", label or ""):  # memoserver.tokens.LABEL と同じ
            raise SakuraError("端末の名前は英数字（と空白・- _ .）で40文字までにしてください。例: my-iphone")
        target = self.url("pwa")  # ステージングの PWA には「✓確認」が出る（app/check/）
        got = self.r.ssh("cd %s && python3 -B -m memoserver.tokens add %s %s --no-qr" % (self.api, shlex.quote(label), shlex.quote(target)),
                         capture=True)
        if self.r.dry_run:
            return None
        m = re.search(r"(https://\S+#token=[A-Za-z0-9_-]+)", got)
        if not m:
            raise SakuraError("トークンの URL が返ってきませんでした")
        page = write_qr_page(m.group(1), label, ROOT / "dist" / "qr.local.html")
        self.out("QR を出しました: %s（スマホのカメラで読む。読んだら、このファイルは消してかまいません）" % page)
        if show_url:
            self.out(m.group(1))
        if open_browser:
            webbrowser.open(page.as_uri())
        return page

    def revoke(self, label):
        """端末のログインを取り消す（借りた iPhone などを、使い終わったら消す）。"""
        if not label or "\n" in label or "\t" in label:
            raise SakuraError("端末の名前が違う")
        self.r.ssh("cd %s && python3 -B -m memoserver.tokens revoke %s" % (self.api, shlex.quote(label)))

    def devices(self):
        self.r.ssh("cd %s && python3 -B -m memoserver.tokens list" % self.api)

    def status(self):
        """S1（.cgi が 755）・S8（__pycache__ が無い）・S9（置き場が 700、ファイルが 600）を1回で見る。"""
        www = "~/" + self.conf["WWW_DIR"]
        self.r.ssh(
            "cd {www}/{folder}/api && echo '[S1] CGI のパーミッション（-rwxr-xr-x ならよい）' && ls -l *.cgi; "
            "echo '[S8] 公開フォルダの __pycache__（何も出なければよい）'; find {www}/{folder} -name __pycache__ -type d; "
            "echo '[S9] データの置き場（drwx------ と -rw------- ならよい）'; ls -ld ~/{data}; "
            "find ~/{data} -type f ! -perm 600 -exec ls -l {{}} + | sed 's/^/600 でない: /'; "
            "echo '[AI] 今日のリクエスト（偽の AI は fake と付く）'; "
            "grep -c \"$(date +%Y-%m-%d)\" ~/{data}/requests.jsonl 2>/dev/null || echo 0".format(
                www=www, folder=self.folder, data=self.data))

    def seed(self):
        self.staging_only("seed")
        files = sorted(DUMMY.glob("*.md"))
        self.r.ssh("mkdir -p ~/{d}/memos && chmod 700 ~/{d} ~/{d}/memos".format(d=self.data))
        self.r.scp(files, "%s/memos/" % self.data)
        self.r.ssh("chmod 600 ~/%s/memos/*.md && ls -l ~/%s/memos" % (self.data, self.data))
        self.out("ダミー人物のメモ %d ファイルを置きました" % len(files))

    def run(self, module, args):
        if module not in MODULES:
            raise SakuraError("run で使えるのは %s です" % ", ".join(sorted(MODULES)))
        self.r.ssh("cd %s && python3 -B -m memoserver.%s %s" % (self.api, module, " ".join(shlex.quote(a) for a in args)))

    def ls(self):
        self.r.ssh("cd ~/%s && ls -la && find . -type f | sort | head -200 | xargs ls -l" % self.data)

    def cat(self, rel):
        if not _SAFE_REL.match(rel) or ".." in rel.split("/") or rel.split("/")[-1] in SECRET_FILES:
            raise SakuraError("このファイルは見せられません: %s" % rel)
        self.r.ssh("cat ~/%s/%s" % (self.data, rel))

    def copy_secrets(self):
        self.staging_only("copy-secrets")
        prod = INSTANCES["prod"][1]
        self.r.ssh("mkdir -p ~/{s} && chmod 700 ~/{s} && cp ~/{p}/secrets.env ~/{s}/secrets.env && chmod 600 ~/{s}/secrets.env"
                   " && echo copied".format(p=prod, s=self.data))

    def clean(self):
        self.staging_only("clean")
        targets = " ".join("~/%s/%s" % (self.data, t) for t in CLEAN)
        self.r.ssh("rm -rf %s && ls -la ~/%s" % (targets, self.data))

    def shell(self):
        self.r.ssh("cd %s && exec ${SHELL:-sh} -l" % self.api, tty=True)


def write_qr_page(url, label, path):
    """URL の QR を描く、手元だけで開く HTML（外のサーバを使わない。QR の部品は app/check/vendor/qrcode.js）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    page = """<!doctype html><meta charset="utf-8"><title>QR: {label}</title>
<style>body{{font-family:system-ui,sans-serif;text-align:center;margin:24px}}#qr svg{{width:min(80vw,420px);height:auto}}</style>
<h1>{label}</h1><p>スマホはカメラで読む。このパソコンのブラウザでログインするときは、下のリンクを押す。人に見せないでください。</p>
<div id="qr"></div><p><a id="open">このブラウザで開く</a></p>
<p><small>読んだら、このファイル（{name}）は消してかまいません。</small></p>
<script>{js}</script>
<script>const url = {url}; const q = qrcode(0, "M"); q.addData(url); q.make();
document.getElementById("qr").innerHTML = q.createSvgTag({{ cellSize: 8, margin: 4 }});
document.getElementById("open").href = url;</script>
""".format(label=html.escape(label), name=html.escape(path.name), js=QR_JS.read_text(encoding="utf-8"),
           url=json.dumps(url))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python tools/sakura.py", description="さくらでの作業を短いコマンドにする")
    ap.add_argument("--prod", action="store_true", help="本番（memo/）に対して行う。既定はステージング")
    ap.add_argument("--dry-run", action="store_true", help="実行せず、SSH のコマンドだけを表示する")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    d = sub.add_parser("deploy")
    d.add_argument("--ai", choices=["fake", "real"], default="fake")
    t = sub.add_parser("token")
    t.add_argument("label")
    t.add_argument("--show-url", action="store_true", help="QR に加えて URL も表示する（人に見せない）")
    t.add_argument("--no-open", action="store_true", help="ブラウザで QR を開かない")
    sub.add_parser("seed")
    rv = sub.add_parser("revoke")
    rv.add_argument("label")
    sub.add_parser("devices")
    sub.add_parser("status")
    r = sub.add_parser("run")
    r.add_argument("module", choices=sorted(MODULES))
    r.add_argument("args", nargs=argparse.REMAINDER)
    sub.add_parser("ls")
    c = sub.add_parser("cat")
    c.add_argument("path")
    sub.add_parser("copy-secrets")
    cl = sub.add_parser("clean")
    cl.add_argument("--yes", action="store_true")
    sub.add_parser("shell")
    args = ap.parse_args(argv)

    try:
        conf = load_config()
        s = Sakura(conf, Runner(conf["SSH_HOST"], args.dry_run), "prod" if args.prod else "staging")
        if args.cmd == "doctor":
            s.doctor()
        elif args.cmd == "deploy":
            s.deploy(args.ai)
        elif args.cmd == "token":
            s.token(args.label, args.show_url, not args.no_open)
        elif args.cmd == "revoke":
            s.revoke(args.label)
        elif args.cmd == "devices":
            s.devices()
        elif args.cmd == "status":
            s.status()
        elif args.cmd == "seed":
            s.seed()
        elif args.cmd == "run":
            s.run(args.module, args.args)
        elif args.cmd == "ls":
            s.ls()
        elif args.cmd == "cat":
            s.cat(args.path)
        elif args.cmd == "copy-secrets":
            s.copy_secrets()
        elif args.cmd == "clean":
            if not args.yes and not args.dry_run and input("ステージングのデータを消します（トークンと鍵は残す）。よいですか？ [y/N] ") != "y":
                print("やめました")
                return 1
            s.clean()
        elif args.cmd == "shell":
            s.shell()
    except SakuraError as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
