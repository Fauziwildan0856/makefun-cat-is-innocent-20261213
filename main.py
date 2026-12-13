# SPDX-License-Identifier: MIT
"""One Image: The Cat Is Innocent.

A serene orange cat sits beside a birthday cake that is pristine except
for one perfect pink paw print stamped into the frosting. A trail of
pink paw prints crosses the floor and ends at the cat's own frosting-
covered paw. Flat vector illustration, no text, rendered with a
supersampled pixel buffer and a hand-written PNG encoder (stdlib only).
"""

import math
import os
import struct
import zlib
from pathlib import Path

SIZE = 1024
SS = 2  # supersampling factor for smooth edges
W = SIZE * SS
H = SIZE * SS

# Palette
TEAL = (18, 102, 107)
TEAL_LIGHT = (35, 133, 140)
FLOOR = (243, 216, 167)
FLOOR_LINE = (222, 190, 132)
RUG = (250, 240, 214)
RUG_RING = (224, 122, 95)
SHADOW = (198, 162, 110)
ORANGE = (245, 146, 44)
ORANGE_DARK = (214, 104, 26)
CREAM = (255, 243, 220)
PINK = (255, 79, 139)
PINK_LIGHT = (255, 143, 181)
PINK_DEEP = (194, 24, 91)
CHOC = (122, 72, 44)
CHOC_DARK = (94, 52, 30)
MINT = (140, 216, 190)
YELLOW = (255, 205, 66)
WHITE = (255, 255, 255)
INK = (52, 38, 32)


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def fill(self, color):
        self.buf[:] = bytes(color) * (W * H)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        start = (y * W + x0) * 3
        self.buf[start:start + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, color):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
        for yy in range(max(0, y0), min(H, y1 + 1)):
            self._span(yy, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color, rot_deg=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        if rot_deg == 0.0:
            y0, y1 = int(cy - ry), int(cy + ry)
            for yy in range(max(0, y0), min(H, y1 + 1)):
                t = (yy - cy) / ry
                if abs(t) > 1.0:
                    continue
                dx = rx * math.sqrt(1.0 - t * t)
                self._span(yy, int(cx - dx), int(cx + dx), color)
            return
        a = math.radians(rot_deg)
        u, v = math.cos(a), math.sin(a)
        ext_x = math.sqrt((rx * u) ** 2 + (ry * v) ** 2)
        ext_y = math.sqrt((rx * v) ** 2 + (ry * u) ** 2)
        # Quadratic coefficients for row-wise interval solving.
        A = (u / rx) ** 2 + (v / ry) ** 2
        for yy in range(max(0, int(cy - ext_y)), min(H, int(cy + ext_y) + 1)):
            dy = yy - cy
            B = 2.0 * dy * u * v * (1.0 / rx ** 2 - 1.0 / ry ** 2)
            C = (dy * v / rx) ** 2 + (dy * u / ry) ** 2 - 1.0
            disc = B * B - 4.0 * A * C
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x_lo = cx + (-B - root) / (2.0 * A)
            x_hi = cx + (-B + root) / (2.0 * A)
            self._span(yy, int(x_lo), int(x_hi), color)

    def polygon(self, points, color):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        y0, y1 = max(0, int(min(ys))), min(H - 1, int(max(ys)))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            nodes = []
            for i in range(n):
                x1, y1e = pts[i]
                x2, y2e = pts[(i + 1) % n]
                if (y1e <= yy < y2e) or (y2e <= yy < y1e):
                    nodes.append(x1 + (yy - y1e) / (y2e - y1e) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(nodes[i]), int(nodes[i + 1]), color)

    def capsule(self, x1, y1, x2, y2, r, color):
        x1, y1, x2, y2, r = x1 * SS, y1 * SS, x2 * SS, y2 * SS, r * SS
        minx, maxx = int(min(x1, x2) - r), int(max(x1, x2) + r)
        miny, maxy = int(min(y1, y2) - r), int(max(y1, y2) + r)
        dx, dy = x2 - x1, y2 - y1
        length_sq = dx * dx + dy * dy or 1.0
        r_sq = r * r
        for yy in range(max(0, miny), min(H, maxy + 1)):
            run_start = None
            for xx in range(max(0, minx), min(W, maxx + 1)):
                t = ((xx - x1) * dx + (yy - y1) * dy) / length_sq
                t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                px, py = x1 + t * dx, y1 + t * dy
                inside = (xx - px) ** 2 + (yy - py) ** 2 <= r_sq
                if inside and run_start is None:
                    run_start = xx
                elif not inside and run_start is not None:
                    self._span(yy, run_start, xx - 1, color)
                    run_start = None
            if run_start is not None:
                self._span(yy, run_start, min(W - 1, maxx), color)

    def polyline(self, points, r, color):
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            self.capsule(x1, y1, x2, y2, r, color)
        for x, y in points:
            self.ellipse(x, y, r, r, color)


def bezier_shape(segments, steps=24):
    """Sample a closed shape from cubic Bezier segments.

    Each segment is (p0, p1, p2, p3); consecutive segments share endpoints.
    """
    points = []
    for p0, p1, p2, p3 in segments:
        for i in range(steps):
            t = i / steps
            mt = 1.0 - t
            x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
                 + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
            y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
                 + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
            points.append((x, y))
    return points


def paw_print(cv, cx, cy, scale, rot_deg, color):
    """A paw print: one main pad plus four toe beans, rotated as a group."""
    a = math.radians(rot_deg)
    ca, sa = math.cos(a), math.sin(a)

    def place(dx, dy):
        return (cx + (dx * ca - dy * sa) * scale,
                cy + (dx * sa + dy * ca) * scale)

    mx, my = place(0, 10)
    cv.ellipse(mx, my, 26 * scale, 20 * scale, color, rot_deg)
    for dx, dy in ((-30, -14), (-11, -24), (11, -24), (30, -14)):
        tx, ty = place(dx, dy)
        cv.ellipse(tx, ty, 10 * scale, 13 * scale, color, rot_deg)


def draw_cake(cv):
    # Stand
    cv.ellipse(255, 806, 120, 20, CHOC_DARK)
    cv.rect(238, 742, 34, 58, CHOC_DARK)
    cv.ellipse(255, 744, 215, 30, WHITE)
    cv.ellipse(255, 738, 215, 30, (238, 232, 222))
    # Layers (bottom to top), pristine and untouched
    cv.rect(95, 648, 320, 82, CHOC)
    cv.rect(95, 648, 320, 16, CHOC_DARK)
    cv.rect(118, 578, 274, 72, MINT)
    cv.rect(118, 578, 274, 14, (108, 192, 164))
    cv.rect(142, 516, 226, 64, CREAM)
    # Candles behind the top surface
    for x, col in ((178, TEAL_LIGHT), (255, YELLOW), (332, TEAL_LIGHT)):
        cv.rect(x - 9, 438, 18, 66, col)
        cv.ellipse(x, 420, 13, 22, YELLOW)
        cv.ellipse(x, 426, 6, 11, ORANGE)
    # Pink frosting top with drips
    cv.rect(142, 516, 226, 20, PINK_LIGHT)
    for x, length in ((160, 34), (205, 48), (255, 30), (305, 44), (350, 32)):
        cv.capsule(x, 528, x, 528 + length, 11, PINK_LIGHT)
    cv.ellipse(255, 516, 113, 26, PINK_LIGHT)
    # THE evidence: one perfect paw print stamped into the frosting
    paw_print(cv, 255, 512, 1.05, -18, PINK_DEEP)
    # Sprinkles kept away from the print so the stamp stays legible
    for x, y, col in ((168, 502, YELLOW), (196, 528, TEAL_LIGHT),
                      (322, 500, YELLOW), (344, 526, MINT)):
        cv.capsule(x - 7, y, x + 7, y - 5, 4, col)


def draw_cat(cv):
    # Sitting body: a calm teardrop
    body = bezier_shape([
        ((705, 452), (560, 470), (492, 620), (500, 770)),
        ((500, 770), (506, 872), (590, 902), (705, 902)),
        ((705, 902), (820, 902), (904, 872), (910, 770)),
        ((910, 770), (918, 620), (850, 470), (705, 452)),
    ])
    cv.polygon(body, ORANGE)
    # Cream belly
    cv.ellipse(705, 762, 92, 132, CREAM)
    # Side stripes
    for x, y, ang in ((548, 640, 24), (540, 706, 18),
                      (862, 640, -24), (870, 706, -18)):
        cv.ellipse(x, y, 34, 11, ORANGE_DARK, ang)
    # Tail wrapped around the front of the base, tip pointing at the trail
    tail = [(892, 752), (922, 842), (848, 902), (700, 920),
            (562, 912), (486, 884)]
    cv.polyline(tail, 29, ORANGE)
    cv.capsule(540, 888, 528, 928, 9, ORANGE_DARK)
    cv.capsule(606, 894, 600, 936, 9, ORANGE_DARK)

    # Front legs, neatly together like a cat with nothing to hide
    cv.capsule(648, 636, 648, 838, 40, (233, 125, 33))
    cv.capsule(762, 636, 762, 838, 40, (233, 125, 33))
    # Clean paw (viewer right)
    cv.ellipse(762, 852, 52, 34, CREAM)
    for dx in (-18, 0, 18):
        cv.capsule(762 + dx, 832, 762 + dx, 852, 4, ORANGE_DARK)
    # Guilty paw (viewer left): coated in pink frosting, still dripping
    cv.ellipse(648, 852, 58, 38, PINK)
    cv.ellipse(626, 836, 17, 8, WHITE, -18)
    for dx in (-20, 0, 20):
        cv.capsule(648 + dx, 830, 648 + dx, 850, 4, PINK_DEEP)
    cv.capsule(612, 838, 606, 880, 10, PINK)
    cv.capsule(684, 840, 690, 874, 9, PINK)
    cv.ellipse(606, 886, 11, 9, PINK)
    cv.ellipse(690, 880, 10, 8, PINK)

    # Ears
    cv.polygon([(566, 300), (548, 128), (700, 216)], ORANGE)
    cv.polygon([(844, 300), (862, 128), (710, 216)], ORANGE)
    cv.polygon([(584, 272), (574, 172), (664, 224)], PINK_LIGHT)
    cv.polygon([(826, 272), (836, 172), (746, 224)], PINK_LIGHT)

    # Head, chin held high
    cv.ellipse(705, 338, 182, 168, ORANGE)
    # Forehead stripes
    for dx in (-52, 0, 52):
        cv.capsule(705 + dx, 186, 705 + dx, 232, 10, ORANGE_DARK)
    # Cheek stripes
    cv.ellipse(548, 392, 30, 10, ORANGE_DARK, 18)
    cv.ellipse(862, 392, 30, 10, ORANGE_DARK, -18)
    # Cream muzzle
    cv.ellipse(705, 424, 96, 64, CREAM)

    # Serene closed eyes: the face of innocence
    left_eye = [(578 + 13 * i, 338 + 16 * math.sin(math.pi * i / 6))
                for i in range(7)]
    right_eye = [(754 + 13 * i, 338 + 16 * math.sin(math.pi * i / 6))
                 for i in range(7)]
    cv.polyline(left_eye, 8, INK)
    cv.polyline(right_eye, 8, INK)
    # Nose and a small, unbothered mouth
    cv.polygon([(688, 398), (722, 398), (705, 418)], PINK_DEEP)
    mouth_l = [(705 - 6 * i, 424 + 12 * math.sin(math.pi * i / 5))
               for i in range(6)]
    mouth_r = [(705 + 6 * i, 424 + 12 * math.sin(math.pi * i / 5))
               for i in range(6)]
    cv.polyline(mouth_l, 6, INK)
    cv.polyline(mouth_r, 6, INK)
    # Whiskers
    for y0, y1 in ((396, 384), (416, 416), (436, 448)):
        cv.capsule(612, y0, 478, y1, 5, WHITE)
        cv.capsule(798, y0, 932, y1, 5, WHITE)


def render():
    cv = Canvas()
    cv.fill(TEAL)
    # Soft spotlight disc behind the suspect
    cv.ellipse(705, 452, 348, 348, TEAL_LIGHT)
    # Floor and baseboard
    cv.rect(0, 768, SIZE, SIZE - 768, FLOOR)
    cv.rect(0, 752, SIZE, 16, FLOOR_LINE)
    for x in range(64, SIZE, 128):
        cv.rect(x, 768, 5, SIZE - 768, FLOOR_LINE)
    # Rug
    cv.ellipse(512, 902, 492, 104, RUG_RING)
    cv.ellipse(512, 902, 462, 92, RUG)
    # Ground shadows
    cv.ellipse(255, 818, 150, 18, SHADOW)
    cv.ellipse(705, 908, 252, 30, SHADOW)

    draw_cake(cv)

    # The trail: pink paw prints arcing across the foreground rug,
    # from beneath the cake stand up to the cat's own paw
    paw_print(cv, 338, 884, 0.95, 52, PINK)
    paw_print(cv, 442, 932, 1.02, 78, PINK)
    paw_print(cv, 548, 916, 1.02, 58, PINK)

    draw_cat(cv)
    return cv


def downsample(cv):
    """Box-average the supersampled buffer down to SIZE x SIZE."""
    out = bytearray(SIZE * SIZE * 3)
    src = cv.buf
    for y in range(SIZE):
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        dst = y * SIZE * 3
        for x in range(SIZE):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            o = dst + 3 * x
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3] + 2) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1]
                          + src[i1 + 4] + 2) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2]
                          + src[i1 + 5] + 2) >> 2
    return bytes(out)


def encode_png(rgb):
    stride = SIZE * 3
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # filter: none
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    png = encode_png(downsample(render()))
    out_path = out_dir / "entry.png"
    out_path.write_bytes(png)

    # Read-back verification: dimensions from the PNG header, size gate.
    data = out_path.read_bytes()
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (SIZE, SIZE), (width, height)
    assert len(data) <= 1024 * 1024, len(data)
    print(f"entry.png: {width}x{height}, {len(data)} bytes")


if __name__ == "__main__":
    main()
