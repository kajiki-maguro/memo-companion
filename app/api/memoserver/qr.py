# -*- coding: utf-8 -*-
"""QR コードを作って、端末（SSH の画面）に文字で描く。標準ライブラリだけ（Python 3.8）。

最初の端末のログイン（`tokens add`）で、URL をそのままスマホのカメラで読めるようにするため。
外のサービスやライブラリを使わない（トークンを外に出さない・pip を要らなくする）。

- バイトモード、誤り訂正 M、型番 1〜20（約660バイトまで。ログインの URL は約90バイトで型番6〜7）。
- 描き方は、既定が「1マス＝空白2文字を背景色で塗る」（文字の形に頼らない）。`--qr-compact` で
  半分のブロック（▀ ▄ █）を使った小さい描き方。どちらも ANSI で白地に黒に固定する
  （画面の配色が暗くても明るくても同じに見える）。

    python3 -B -m memoserver.qr "https://example.com/"                 # 試しに描く
    python3 -B -m memoserver.qr "https://example.com/" --qr-compact    # 小さく描く
"""
import sys

# 誤り訂正 M の、型番ごとの (1ブロックの誤り訂正の語数, [(ブロック数, 1ブロックのデータの語数), ...])
_BLOCKS_M = {
    1: (10, [(1, 16)]),
    2: (16, [(1, 28)]),
    3: (26, [(1, 44)]),
    4: (18, [(2, 32)]),
    5: (24, [(2, 43)]),
    6: (16, [(4, 27)]),
    7: (18, [(4, 31)]),
    8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
    11: (30, [(1, 50), (4, 51)]),
    12: (22, [(6, 36), (2, 37)]),
    13: (22, [(8, 37), (1, 38)]),
    14: (24, [(4, 40), (5, 41)]),
    15: (24, [(5, 41), (5, 42)]),
    16: (28, [(7, 45), (3, 46)]),
    17: (28, [(10, 46), (1, 47)]),
    18: (26, [(9, 43), (4, 44)]),
    19: (26, [(3, 44), (11, 45)]),
    20: (26, [(3, 41), (13, 42)]),
}

_ALIGN = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
    7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
    11: [6, 30, 54], 12: [6, 32, 58], 13: [6, 34, 62],
    14: [6, 26, 46, 66], 15: [6, 26, 48, 70], 16: [6, 26, 50, 74],
    17: [6, 30, 54, 78], 18: [6, 30, 56, 82], 19: [6, 30, 58, 86], 20: [6, 34, 62, 90],
}

_EC_M = 0  # 形式情報での誤り訂正 M の2ビット（00）

# --- GF(256) と Reed-Solomon -------------------------------------------------
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_generator(n):
    g = [1]
    for i in range(n):
        nxt = [0] * (len(g) + 1)
        for j, c in enumerate(g):
            nxt[j] ^= c
            nxt[j + 1] ^= _gf_mul(c, _EXP[i])
        g = nxt
    return g


def _rs_remainder(data, n):
    gen = _rs_generator(n)
    rem = list(data) + [0] * n
    for i in range(len(data)):
        c = rem[i]
        if c:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], c)
    return rem[len(data):]


# --- データの語を作る ---------------------------------------------------------
def _capacity(version):
    _, groups = _BLOCKS_M[version]
    return sum(n * k for n, k in groups)


def _count_bits(version):
    return 8 if version <= 9 else 16


def _pick_version(nbytes):
    for v in range(1, 21):
        bits = 4 + _count_bits(v) + 8 * nbytes
        if bits <= _capacity(v) * 8:
            return v
    raise ValueError("QR にするには長すぎます（%d バイト）" % nbytes)


def _codewords(data, version):
    bits = []

    def put(value, length):
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)

    put(0b0100, 4)  # バイトモード
    put(len(data), _count_bits(version))
    for b in data:
        put(b, 8)
    total = _capacity(version) * 8
    put(0, min(4, total - len(bits)))  # 終端
    while len(bits) % 8:
        bits.append(0)
    words = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0
    while len(words) < _capacity(version):
        words.append(0xEC if pad % 2 == 0 else 0x11)
        pad += 1

    ec_len, groups = _BLOCKS_M[version]
    blocks, ecs, pos = [], [], 0
    for n, k in groups:
        for _ in range(n):
            blk = words[pos:pos + k]
            pos += k
            blocks.append(blk)
            ecs.append(_rs_remainder(blk, ec_len))
    out = []
    for i in range(max(len(b) for b in blocks)):
        for b in blocks:
            if i < len(b):
                out.append(b[i])
    for i in range(ec_len):
        for e in ecs:
            out.append(e[i])
    return out


# --- 模様を置く ---------------------------------------------------------------
def _bch(value, gen, gen_bits):
    v = value << (gen_bits - 1)
    while v.bit_length() >= gen_bits:
        v ^= gen << (v.bit_length() - gen_bits)
    return v


def _format_bits(mask):
    data = (_EC_M << 3) | mask
    return ((data << 10) | _bch(data, 0x537, 11)) ^ 0x5412


def _version_bits(version):
    return (version << 12) | _bch(version, 0x1F25, 13)


_MASKS = [
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
]


def _base(version):
    size = version * 4 + 17
    m = [[None] * size for _ in range(size)]

    def finder(r0, c0):
        for r in range(-1, 8):
            for c in range(-1, 8):
                rr, cc = r0 + r, c0 + c
                if 0 <= rr < size and 0 <= cc < size:
                    on = (0 <= r <= 6 and c in (0, 6)) or (0 <= c <= 6 and r in (0, 6)) or (2 <= r <= 4 and 2 <= c <= 4)
                    m[rr][cc] = on

    finder(0, 0)
    finder(0, size - 7)
    finder(size - 7, 0)
    pos = _ALIGN[version]
    for r in pos:
        for c in pos:
            if m[r][c] is not None:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    m[r + dr][c + dc] = max(abs(dr), abs(dc)) != 1
    for i in range(8, size - 8):
        if m[6][i] is None:
            m[6][i] = i % 2 == 0
        if m[i][6] is None:
            m[i][6] = i % 2 == 0
    m[size - 8][8] = True  # 暗いモジュール
    # 形式情報と型番情報の場所を先に取っておく（あとで書く）
    for i in range(9):
        if m[8][i] is None:
            m[8][i] = False
        if m[i][8] is None:
            m[i][8] = False
    for i in range(8):
        if m[8][size - 1 - i] is None:
            m[8][size - 1 - i] = False
        if m[size - 1 - i][8] is None:
            m[size - 1 - i][8] = False
    if version >= 7:
        for i in range(6):
            for j in range(3):
                m[i][size - 11 + j] = False
                m[size - 11 + j][i] = False
    return m


def _place_data(m, words, version):
    size = len(m)
    reserved = [[v is not None for v in row] for row in m]
    bits = []
    for w in words:
        for i in range(7, -1, -1):
            bits.append((w >> i) & 1)
    idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for c in (col, col - 1):
                if not reserved[r][c]:
                    m[r][c] = bool(bits[idx]) if idx < len(bits) else False
                    idx += 1
        upward = not upward
        col -= 2
    return reserved


def _write_info(m, mask, version):
    size = len(m)
    f = _format_bits(mask)
    for i in range(15):
        on = (f >> i) & 1 == 1
        # 左上（縦）と、左下・右上
        if i < 6:
            m[i][8] = on
        elif i < 8:
            m[i + 1][8] = on
        else:
            m[size - 15 + i][8] = on
        if i < 8:
            m[8][size - i - 1] = on
        elif i < 9:
            m[8][15 - i - 1 + 1] = on
        else:
            m[8][15 - i - 1] = on
    m[size - 8][8] = True
    if version >= 7:
        v = _version_bits(version)
        for i in range(18):
            on = (v >> i) & 1 == 1
            m[i // 3][i % 3 + size - 11] = on
            m[i % 3 + size - 11][i // 3] = on


def _penalty(m):
    size = len(m)
    score = 0
    for grid in (m, [list(col) for col in zip(*m)]):
        for row in grid:
            run, prev = 0, None
            for v in row:
                if v == prev:
                    run += 1
                else:
                    if run >= 5:
                        score += run - 2
                    run, prev = 1, v
            if run >= 5:
                score += run - 2
            s = "".join("1" if v else "0" for v in row)
            for pat in ("10111010000", "00001011101"):
                start = s.find(pat)
                while start != -1:
                    score += 40
                    start = s.find(pat, start + 1)
    for r in range(size - 1):
        for c in range(size - 1):
            v = m[r][c]
            if v == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]:
                score += 3
    dark = sum(sum(1 for v in row if v) for row in m)
    score += abs(dark * 20 - size * size * 10) // (size * size) * 10
    return score


def make(text, mask=None):
    """QR の模様（True が黒）を返す。mask を渡すとその模様に固定する（テスト用）。"""
    data = text.encode("utf-8")
    version = _pick_version(len(data))
    words = _codewords(data, version)
    best, best_score = None, None
    for k in ([mask] if mask is not None else range(8)):
        m = _base(version)
        reserved = _place_data(m, words, version)
        for r in range(len(m)):
            for c in range(len(m)):
                if not reserved[r][c] and _MASKS[k](r, c):
                    m[r][c] = not m[r][c]
        _write_info(m, k, version)
        if mask is not None:
            return m
        s = _penalty(m)
        if best_score is None or s < best_score:
            best, best_score = m, s
    return best


BLACK_BG = "\x1b[40m"
WHITE_BG = "\x1b[107m"
RESET = "\x1b[0m"


def render(matrix, quiet=4, color=True, compact=False):
    """端末に描く文字列。

    既定（compact=False）は、1マスを空白2文字にして背景色だけで塗る。文字の形（▀ ▄）や
    フォント・行の高さに左右されないので、どの端末でも読めることが多い（推測）。そのかわり大きい
    （ログインの URL で 約100桁 × 50行）。
    compact=True は、半分のブロック（▀ ▄ █）で1文字に縦2マスを描く（約50桁 × 25行）。
    color=True なら白地に黒で固定する（画面の配色によらない）。color=False は試験用。
    """
    size = len(matrix)
    full = size + quiet * 2

    def dark(r, c):
        r -= quiet
        c -= quiet
        return 0 <= r < size and 0 <= c < size and matrix[r][c]

    lines = []
    if not compact:
        for r in range(full):
            if not color:
                lines.append("".join("##" if dark(r, c) else "  " for c in range(full)))
                continue
            parts, prev = [], None
            for c in range(full):
                d = dark(r, c)
                if d != prev:
                    parts.append(BLACK_BG if d else WHITE_BG)
                    prev = d
                parts.append("  ")
            lines.append("".join(parts) + RESET)
        return "\n".join(lines)
    for r in range(0, full, 2):
        row = []
        for c in range(full):
            top, bottom = dark(r, c), (r + 1 < full and dark(r + 1, c))
            row.append("█" if top and bottom else "▀" if top else "▄" if bottom else " ")
        line = "".join(row)
        lines.append("\x1b[30;107m" + line + RESET if color else line)
    return "\n".join(lines)


def main(argv):
    compact = "--qr-compact" in argv
    argv = [a for a in argv if a != "--qr-compact"]
    if not argv:
        print('使い方: python3 -B -m memoserver.qr "文字列" [--qr-compact]')
        return 2
    print(render(make(argv[0]), compact=compact))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
