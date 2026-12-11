"""앱 아이콘: 어두운 둥근 사각형 위에 금색 '루트(경로)' — 출발점 → 꺾인 길 → 도착 표시.

외부 프로그램 없이 코드로 그린다. 창 아이콘은 실행 중에, exe 아이콘(.ico)은 빌드할 때 만든다.
"""

import math
import struct

from .pngutil import encode_png, hex_rgba

BG = hex_rgba("#15181e")
EDGE = hex_rgba("#2c313b")
GOLD = hex_rgba("#f0b232")

# 0~1 좌표계
PATH = [(0.27, 0.73), (0.42, 0.47), (0.60, 0.60), (0.73, 0.31)]


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _rrect_dist(px, py, r):
    qx, qy = abs(px - 0.5) - (0.5 - r), abs(py - 0.5) - (0.5 - r)
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r


def _over(dst, src, a):
    """dst(RGBA 0~1) 위에 src 색을 a만큼 덮는다."""
    if a <= 0:
        return dst
    da = dst[3]
    oa = a + da * (1 - a)
    if oa <= 0:
        return (0, 0, 0, 0)
    return tuple((src[i] * a + dst[i] * da * (1 - a)) / oa for i in range(3)) + (oa,)


def render(size: int) -> bytes:
    """size×size 아이콘 PNG."""
    px1 = 1.0 / size  # 한 픽셀 = 정규화 좌표 길이
    # 작은 크기에서는 선을 상대적으로 굵게 해서 뭉개지지 않게
    stroke = 0.075 if size >= 48 else 0.10
    start_r = 0.075 if size >= 48 else 0.095
    ring_out, ring_in = (0.125, 0.065) if size >= 48 else (0.14, 0.06)
    bg = tuple(c / 255 for c in BG[:3])
    edge = tuple(c / 255 for c in EDGE[:3])
    gold = tuple(c / 255 for c in GOLD[:3])

    def cov(d):  # 거리(정규화) → 픽셀 덮임 정도
        return max(0.0, min(1.0, 0.5 - d / px1))

    out = bytearray()
    for y in range(size):
        for x in range(size):
            u, v = (x + 0.5) / size, (y + 0.5) / size
            d_bg = _rrect_dist(u, v, 0.23)
            a_bg = cov(d_bg)
            px = (0.0, 0.0, 0.0, 0.0)
            if a_bg > 0:
                # 1) 바탕: 바깥은 얇은 테두리색, 안쪽은 바탕색
                px = _over(px, edge, a_bg)
                px = _over(px, bg, cov(d_bg + max(px1, 0.012)))
                # 2) 금색 길 + 출발점 (도착 고리 주변에서는 끊어서 여백을 둔다)
                d_path = min(_seg_dist(u, v, *PATH[i], *PATH[i + 1]) for i in range(len(PATH) - 1))
                d_gold = min(d_path - stroke / 2, math.hypot(u - PATH[0][0], v - PATH[0][1]) - start_r)
                ex, ey = PATH[-1]
                d_end = math.hypot(u - ex, v - ey)
                gap = 1 - cov(d_end - (ring_out + 0.04))
                px = _over(px, gold, cov(d_gold) * gap)
                # 3) 도착 지점: 금색 고리 + 가운데 점
                px = _over(px, gold, cov(max(d_end - ring_out, ring_in - d_end)))
                px = _over(px, gold, cov(d_end - ring_in * 0.5))
            out += bytes((round(px[0] * 255), round(px[1] * 255), round(px[2] * 255), round(px[3] * 255)))
    return encode_png(size, size, out)


def make_ico(sizes=(256, 64, 48, 32, 24, 16)) -> bytes:
    """여러 크기를 담은 .ico (PNG 방식)."""
    pngs = [render(s) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, body = b"", b""
    for s, png in zip(sizes, pngs):
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(png), offset + len(body))
        body += png
    return header + entries + body
