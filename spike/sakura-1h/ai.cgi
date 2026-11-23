#!/usr/local/bin/python3
# -*- coding: utf-8 -*-
# 確認 #3 #4 #10: CGI から AI Engine に HTTPS で送れるか、何秒かかるか、reasoning_effort が効くか
#
# 鍵は公開フォルダの外 ~/memo-companion-data/secrets.env に置く（chmod 600）:
#   SAKURA_AI_ENGINE_API_KEY=...
#   SAKURA_AI_ENGINE_BASE_URL=https://api.ai.sakura.ad.jp/v1
#   SAKURA_AI_ENGINE_MODEL=gpt-oss-120b
#   SPIKE_PASS=（適当な長い文字列。URL の ?pass= と一致したときだけ送る）
#
# 使い方（1回 = 1リクエスト）:
#   ai.cgi?pass=...&effort=low
#   ai.cgi?pass=...&effort=high
#   ai.cgi?pass=...&effort=low&long=1   （長めの出力で CGI の時間制限を見る）
# 確認が終わったら、このファイルは消す（鍵を第三者に使わせないため）。
import json
import os
import pwd
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def reply(status, text):
    sys.stdout.buffer.write(("Status: %s\r\n" % status).encode("ascii"))
    sys.stdout.buffer.write(b"Content-Type: text/plain; charset=utf-8\r\n\r\n")
    sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    sys.exit(0)


def load_secrets(path):
    env = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


home = pwd.getpwuid(os.getuid()).pw_dir
try:
    env = load_secrets(os.path.join(home, "memo-companion-data", "secrets.env"))
except Exception as e:  # noqa: BLE001
    reply("500 Internal Server Error", "secrets.env が読めない: %r" % (e,))

q = urllib.parse.parse_qs(os.environ.get("QUERY_STRING", ""))
if not env.get("SPIKE_PASS") or q.get("pass", [""])[0] != env["SPIKE_PASS"]:
    reply("403 Forbidden", "forbidden")

effort = q.get("effort", ["low"])[0]
long_out = q.get("long", ["0"])[0] == "1"
if long_out:
    user = "メモを書くだけで育つAI相談相手の良さを、技術者でない人向けに1500字程度で説明してください。"
else:
    user = "「記録」と「相談」を1つの画面にまとめる利点を、日本語で3行で答えてください。"

base = env["SAKURA_AI_ENGINE_BASE_URL"].rstrip("/")
url = base if base.endswith("/chat/completions") else base + "/chat/completions"
payload = {
    "model": env["SAKURA_AI_ENGINE_MODEL"],
    "messages": [{"role": "user", "content": user}],
    "reasoning_effort": effort,
}
req = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + env["SAKURA_AI_ENGINE_API_KEY"]},
    method="POST",
)

started = time.time()
try:
    with urllib.request.urlopen(req, timeout=170) as res:
        data = json.loads(res.read().decode("utf-8"))
except urllib.error.HTTPError as e:
    reply("502 Bad Gateway", "HTTP %d %s（%.1f秒）" % (e.code, e.read().decode("utf-8", "replace")[:300], time.time() - started))
except Exception as e:  # noqa: BLE001
    reply("502 Bad Gateway", "送れない: %r（%.1f秒）" % (e, time.time() - started))

sec = time.time() - started
msg = data["choices"][0]["message"]
usage = data.get("usage", {})
details = usage.get("completion_tokens_details") or {}
lines = [
    "== 結果 ==",
    "effort=%s long=%s" % (effort, long_out),
    "秒数: %.1f" % sec,
    "入力 %s / 出力 %s トークン（うち推論 %s）"
    % (usage.get("prompt_tokens"), usage.get("completion_tokens"), details.get("reasoning_tokens")),
    "推論テキストの長さ: %d字" % len(msg.get("reasoning_content") or msg.get("reasoning") or ""),
    "本文の長さ: %d字" % len(msg.get("content") or ""),
    "",
    msg.get("content") or "(本文なし)",
]
reply("200 OK", "\n".join(lines))
