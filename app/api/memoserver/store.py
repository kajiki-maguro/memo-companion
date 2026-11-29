# -*- coding: utf-8 -*-
"""サーバ上の保存先。データは公開フォルダの外 ~/memo-companion-data/ に置く（ADR 0003）。

    memo-companion-data/
      memos/YYYY-MM.md   本人のメモ（月ごと。書いた時刻の暦で分ける）
      tokens.txt         端末ごとのログイン（トークンのハッシュ）
      secrets.env        AI Engine の鍵など

ステージング（docs/staging.md）では、zip に入れた memo-staging/api/instance.json がデータの置き場を
~/memo-companion-staging-data/ に替える。本番の zip には instance.json を入れない（既定のまま）。
"""
import json
import os
import re
from contextlib import contextmanager

from . import memofile

try:  # さくらのサーバ（FreeBSD）にはある。Windows の手元のテストでは無いので、ロックを省く。
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

DEFAULT_DATA = "memo-companion-data"
_INSTANCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "instance.json")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def instance():
    """インスタンスの設定（{"name", "data_dir_name", "ai": "real" | "fake", "fake_delay"}）。無ければ {}（本番）。

    MEMO_COMPANION_INSTANCE があれば、そのファイルを読む（テスト用）。
    """
    path = os.environ.get("MEMO_COMPANION_INSTANCE") or _INSTANCE
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def data_dir():
    """MEMO_COMPANION_DATA があればそこ（テスト用）。なければホームの下。CGI では HOME が空なので pwd で取る。"""
    env = os.environ.get("MEMO_COMPANION_DATA")
    if env:
        return env
    name = instance().get("data_dir_name") or DEFAULT_DATA
    if not isinstance(name, str) or not _NAME.match(name):
        raise ValueError("instance.json の data_dir_name が違う")
    import pwd  # Unix だけにある（Windows の手元のテストでは MEMO_COMPANION_DATA か root を渡す）

    return os.path.join(pwd.getpwuid(os.getuid()).pw_dir, name)


def _ensure_dir(path):
    if not os.path.isdir(path):
        os.makedirs(path, 0o700)


@contextmanager
def _locked(directory):
    """同じ時刻に2台の端末から送られても、ファイルが混ざらないようにする。"""
    _ensure_dir(directory)
    f = open(os.path.join(directory, ".lock"), "a")
    try:
        if fcntl:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        if fcntl:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        f.close()


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def existing_ids(memos_dir):
    ids = set()
    if not os.path.isdir(memos_dir):
        return ids
    for name in os.listdir(memos_dir):
        if name.endswith(".md"):
            ids |= memofile.ids_in(_read(os.path.join(memos_dir, name)))
    return ids


def append_memos(root, memos):
    """検証済みのメモ（tz つき）を月のファイルに追記する。

    戻り値は (saved, already)。同じ ID がすでにあれば書かない（送り直しても二重にならない）。
    ファイルの中は送られた順。並べ替えは読む側（format.js の compareMemos、まとめ処理）で行う。
    """
    memos_dir = os.path.join(root, "memos")
    saved, already = [], []
    with _locked(memos_dir):
        have = existing_ids(memos_dir)
        by_month = {}
        for m in memos:
            if m["id"] in have:
                already.append(m["id"])
                continue
            have.add(m["id"])
            when = memofile.local_time(m["ts"], m["tz"])
            by_month.setdefault(when.strftime("%Y-%m"), []).append(memofile.block(m, when))
            saved.append(m["id"])
        for month, blocks in sorted(by_month.items()):
            path = os.path.join(memos_dir, month + ".md")
            if os.path.exists(path):
                old = _read(path)
                lead = "" if old.endswith("\n") else "\n"
                chunk = lead + "".join("\n" + b for b in blocks)
            else:
                chunk = memofile.month_title(month) + "".join("\n" + b for b in blocks)
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(chunk)
            os.chmod(path, 0o600)
    return saved, already


def append_reply(root, reply):
    """AI の返事（author: ai, re: 問いの ID）を、ID を決めて追記する。戻り値は ID を入れた返事。

    ID は a-YYYYMMDD-HHMM（同じ分に2件目があれば -2, -3 …。format.js の makeId と同じ）。ロックの中で決める。
    """
    memos_dir = os.path.join(root, "memos")
    with _locked(memos_dir):
        have = existing_ids(memos_dir)
        when = memofile.local_time(reply["ts"], reply["tz"])
        base = "a-" + when.strftime("%Y%m%d-%H%M")
        rid, n = base, 2
        while rid in have:
            rid = "%s-%d" % (base, n)
            n += 1
        out = dict(reply, id=rid)
        path = os.path.join(memos_dir, when.strftime("%Y-%m") + ".md")
        block = memofile.block(out, when)
        if os.path.exists(path):
            old = _read(path)
            chunk = ("" if old.endswith("\n") else "\n") + "\n" + block
        else:
            chunk = memofile.month_title(when.strftime("%Y-%m")) + "\n" + block
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(chunk)
        os.chmod(path, 0o600)
    return out
