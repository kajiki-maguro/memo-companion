# -*- coding: utf-8 -*-
"""さくらの AI Engine（OpenAI 互換）に送る。標準ライブラリだけ。Python 3.8 で動く書き方（ADR 0003）。

鍵は公開フォルダの外 ~/memo-companion-data/secrets.env（600）に置く:

    SAKURA_AI_ENGINE_API_KEY=...
    SAKURA_AI_ENGINE_BASE_URL=https://api.ai.sakura.ad.jp/v1
    SAKURA_AI_ENGINE_MODEL=gpt-oss-120b

送った回数・秒数・トークン数だけを requests.jsonl に残す（無償プランは月3,000リクエスト）。
メモの本文・返事・鍵はログに出さない。
"""
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime

NEEDED = ("SAKURA_AI_ENGINE_API_KEY", "SAKURA_AI_ENGINE_BASE_URL", "SAKURA_AI_ENGINE_MODEL")
RETRY_CODES = (429, 500, 502, 503, 504)


class AiError(Exception):
    pass


def load_secrets(path):
    env = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    missing = [k for k in NEEDED if not env.get(k)]
    if missing:
        raise AiError("secrets.env に %s がありません" % ", ".join(missing))
    return env


class Client:
    def __init__(self, env, log_path=None, temperature=0.2, timeout=300, wait=30):
        base = env["SAKURA_AI_ENGINE_BASE_URL"].rstrip("/")
        self.url = base if base.endswith("/chat/completions") else base + "/chat/completions"
        self._key = env["SAKURA_AI_ENGINE_API_KEY"]
        self.model = env["SAKURA_AI_ENGINE_MODEL"]
        self.log_path = log_path
        self.temperature = temperature
        self.timeout = timeout
        self.wait = wait
        self.calls = 0

    def chat(self, system, user, label, options=None):
        """options は送る本文に足すもの（例: {"reasoning_effort": "low"}。1時間確認で効くと分かった）。"""
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": self.temperature,
        }
        payload.update(options or {})
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.url,
            data=body,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + self._key},
            method="POST",
        )
        data = None
        for attempt in range(2):
            started = time.time()
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as res:
                    data = json.loads(res.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                self.calls += 1  # 失敗でも1リクエストとして数える（安全側）
                if e.code in RETRY_CODES and attempt == 0:
                    time.sleep(self.wait)
                    continue
                raise AiError("%s: HTTP %s" % (label, e.code))
            except urllib.error.URLError as e:
                raise AiError("%s: つながらない（%s）" % (label, e.reason))
        self.calls += 1
        content = (data["choices"][0]["message"].get("content") or "").strip()
        usage = data.get("usage") or {}
        self._log(label, round(time.time() - started, 1), usage)
        return content

    def _log(self, label, seconds, usage):
        if not self.log_path:
            return
        rec = {
            "at": datetime.now().isoformat(timespec="seconds"),
            "label": label,
            "seconds": seconds,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }
        new = not os.path.exists(self.log_path)
        with open(self.log_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if new:
            os.chmod(self.log_path, 0o600)
