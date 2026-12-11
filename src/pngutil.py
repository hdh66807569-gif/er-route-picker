"""외부 라이브러리 없이 PNG를 읽고/쓰고, 부드러운(안티에일리어싱) 둥근 도형을 만드는 도구.

tkinter는 PNG의 투명도는 그대로 그려주지만 크기 조절·둥근 모서리는 못 한다.
그래서 실험체 아이콘 축소, 둥근 카드 배경 같은 것을 여기서 직접 만든다.
"""

import math
import struct
import zlib

RGBA = tuple[int, int, int, int]


# ---------------- PNG 읽기 ----------------
def decode_png(data: bytes) -> tuple[int, int, bytearray]:
    """→ (가로, 세로, RGBA 바이트). 8비트 그레이/RGB/팔레트/알파 PNG 지원."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("PNG가 아닙니다")
    pos, idat, palette, trns = 8, bytearray(), b"", b""
    width = height = depth = ctype = interlace = 0
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"PLTE":
            palette = chunk
        elif kind == b"tRNS":
            trns = chunk
        elif kind == b"IDAT":
            idat += chunk
        elif kind == b"IEND":
            break
    if depth != 8 or interlace:
        raise ValueError("지원하지 않는 PNG 형식")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    stride = width * channels
    raw = zlib.decompress(bytes(idat))

    rows: list[bytearray] = []
    prev = bytearray(stride)
    i = 0
    for _ in range(height):
        ftype = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        if ftype == 1:
            for x in range(channels, stride):
                line[x] = (line[x] + line[x - channels]) & 0xFF
        elif ftype == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif ftype == 3:
            for x in range(stride):
                left = line[x - channels] if x >= channels else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif ftype == 4:
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                b = prev[x]
                c = prev[x - channels] if x >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pred) & 0xFF
        rows.append(line)
        prev = line

    out = bytearray(width * height * 4)
    o = 0
    for line in rows:
        if ctype == 6:
            out[o:o + width * 4] = line
            o += width * 4
            continue
        for x in range(width):
            if ctype == 2:
                r, g, b = line[x * 3:x * 3 + 3]
                a = 255
            elif ctype == 0:
                r = g = b = line[x]
                a = 255
            elif ctype == 4:
                r = g = b = line[x * 2]
                a = line[x * 2 + 1]
            else:  # 팔레트
                idx = line[x]
                r, g, b = palette[idx * 3:idx * 3 + 3]
                a = trns[idx] if idx < len(trns) else 255
            out[o:o + 4] = bytes((r, g, b, a))
            o += 4
    return width, height, out


# ---------------- PNG 쓰기 ----------------
def encode_png(width: int, height: int, rgba: bytes | bytearray) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    stride = width * 4
    raw = b"".join(b"\x00" + bytes(rgba[y * stride:(y + 1) * stride]) for y in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6))
            + chunk(b"IEND", b""))


# ---------------- 크기 조절 ----------------
def resize_area(w: int, h: int, rgba: bytearray, nw: int, nh: int) -> bytearray:
    """면적 평균 방식 축소 (알파를 고려해 가장자리 색이 번지지 않게)."""
    sx, sy = w / nw, h / nh
    out = bytearray(nw * nh * 4)

    def spans(n_out, scale, n_in):
        res = []
        for o in range(n_out):
            a, b = o * scale, (o + 1) * scale
            parts = []
            for s in range(int(a), min(math.ceil(b), n_in)):
                wgt = min(b, s + 1) - max(a, s)
                if wgt > 0:
                    parts.append((s, wgt))
            res.append(parts)
        return res

    xs, ys = spans(nw, sx, w), spans(nh, sy, h)
    for oy, yparts in enumerate(ys):
        for ox, xparts in enumerate(xs):
            r = g = b = a = tw = 0.0
            for syi, wy in yparts:
                base = syi * w
                for sxi, wx in xparts:
                    wgt = wx * wy
                    p = (base + sxi) * 4
                    pa = rgba[p + 3] * wgt
                    r += rgba[p] * pa
                    g += rgba[p + 1] * pa
                    b += rgba[p + 2] * pa
                    a += pa
                    tw += wgt
            q = (oy * nw + ox) * 4
            if a > 0:
                out[q] = min(255, round(r / a))
                out[q + 1] = min(255, round(g / a))
                out[q + 2] = min(255, round(b / a))
            out[q + 3] = min(255, round(a / tw)) if tw else 0
    return out


# ---------------- 둥근 도형 ----------------
def _sdf_round_rect(px: float, py: float, w: float, h: float, r: float) -> float:
    """점에서 둥근 사각형 테두리까지의 거리 (안쪽이면 음수)."""
    qx = abs(px - w / 2) - (w / 2 - r)
    qy = abs(py - h / 2) - (h / 2 - r)
    ox, oy = max(qx, 0.0), max(qy, 0.0)
    return math.hypot(ox, oy) + min(max(qx, qy), 0.0) - r


def _cov(d: float) -> float:
    return 0.0 if d >= 0.5 else (1.0 if d <= -0.5 else 0.5 - d)


def round_mask(rgba: bytearray, w: int, h: int, r: float) -> bytearray:
    """이미지 모서리를 둥글게 깎는다 (알파에 곱함)."""
    out = bytearray(rgba)
    for y in range(h):
        if r <= y < h - r:
            continue
        for x in list(range(0, math.ceil(r) + 1)) + list(range(w - math.ceil(r) - 1, w)):
            if 0 <= x < w:
                c = _cov(_sdf_round_rect(x + 0.5, y + 0.5, w, h, r))
                p = (y * w + x) * 4 + 3
                out[p] = round(out[p] * c)
    return out


def round_rect(w: int, h: int, r: float, fill: RGBA | None, border: RGBA | None = None,
               border_w: float = 1.0) -> bytes:
    """부드러운 둥근 사각형 PNG (채우기 + 선택적 테두리)."""
    fill = fill or (0, 0, 0, 0)
    border = border or (0, 0, 0, 0)
    bw = border_w if border[3] else 0.0

    def pixel(x: int, y: int) -> bytes:
        d = _sdf_round_rect(x + 0.5, y + 0.5, w, h, r)
        a_out = _cov(d)
        a_in = _cov(d + bw) if bw else a_out
        fa = fill[3] / 255 * a_in
        ba = border[3] / 255 * (a_out - a_in)
        ta = fa + ba
        if ta <= 0:
            return b"\x00\x00\x00\x00"
        return bytes((round((fill[0] * fa + border[0] * ba) / ta),
                      round((fill[1] * fa + border[1] * ba) / ta),
                      round((fill[2] * fa + border[2] * ba) / ta),
                      min(255, round(ta * 255))))

    # 모서리 폭(edge)만 픽셀마다 계산하고, 가운데 구간은 같은 픽셀을 반복한다 (빠르게).
    edge = math.ceil(max(r, bw)) + 2
    mid_n = max(0, w - 2 * edge)
    out = bytearray()
    for y in range(h):
        out += b"".join(pixel(x, y) for x in range(min(edge, w)))
        out += pixel(w // 2, y) * mid_n
        out += b"".join(pixel(x, y) for x in range(max(edge, w - edge), w))
    return encode_png(w, h, out)


def circle(d: int, fill: RGBA | None, border: RGBA | None = None, border_w: float = 1.0) -> bytes:
    return round_rect(d, d, d / 2, fill, border, border_w)


def hex_rgba(color: str, alpha: int = 255) -> RGBA:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16), alpha
