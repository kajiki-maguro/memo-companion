# -*- coding: utf-8 -*-
"""相談のときに、関係しそうな過去のメモを拾う（ADR 0007）。

いまは文字の2文字ずつ（bigram）の BM25。AI Engine へのリクエストを増やさず、手元でテストできる。
埋め込み（multilingual-e5-large）に替えるのは、さくらで API を確かめてから。
"""
import math
import re

_DROP = re.compile(r"[\s、。，．,.!?！？「」『』（）()\[\]【】・…ー〜~:：;；\"'❓]+")
K1 = 1.2
B = 0.75


def grams(text):
    """記号と空白で区切り、各かたまりの2文字ずつ（1文字だけのかたまりはそのまま）。"""
    out = []
    for chunk in _DROP.split(text.lower()):
        if not chunk:
            continue
        if len(chunk) == 1:
            out.append(chunk)
            continue
        out.extend(chunk[i:i + 2] for i in range(len(chunk) - 1))
    return out


def rank(query, memos, k=8):
    """memos（{"id", "text", …}）のうち、query に近い順に k 件。点が0のものは入れない。"""
    docs = [grams(m["text"]) for m in memos]
    n = len(docs)
    if n == 0:
        return []
    avg = sum(len(d) for d in docs) / float(n) or 1.0
    df = {}
    for d in docs:
        for g in set(d):
            df[g] = df.get(g, 0) + 1
    q = set(grams(query))
    scored = []
    for m, d in zip(memos, docs):
        if not d:
            continue
        tf = {}
        for g in d:
            if g in q:
                tf[g] = tf.get(g, 0) + 1
        s = 0.0
        for g, f in tf.items():
            idf = math.log(1 + (n - df[g] + 0.5) / (df[g] + 0.5))
            s += idf * f * (K1 + 1) / (f + K1 * (1 - B + B * len(d) / avg))
        if s > 0:
            scored.append((s, m))
    scored.sort(key=lambda x: -x[0])
    return [m for _, m in scored[:k]]
