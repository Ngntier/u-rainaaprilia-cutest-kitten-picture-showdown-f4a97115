"""Cutest Kitten Picture Showdown -- entry program.

Draws one 1024x1024 PNG of a cream kitten peeking over a soft blanket,
a tiny butterfly resting on one ear. Pure stdlib, deterministic.
Writes /output/entry.png (or $MAKEFUN_OUTPUT_DIR/entry.png).
"""

import math
import os
import struct
import zlib

SS = 2
W = 1024
H = 1024
SW = W * SS
SH = H * SS

BUF = bytearray(SW * SH * 3)


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def _mix(a, b, t):
    return int(a + (b - a) * t + 0.5)


def set_px(x, y, color, alpha=1.0):
    if x < 0 or x >= SW or y < 0 or y >= SH:
        return
    i = (y * SW + x) * 3
    if alpha >= 1.0:
        BUF[i] = color[0]
        BUF[i + 1] = color[1]
        BUF[i + 2] = color[2]
    elif alpha > 0.0:
        BUF[i] = _mix(BUF[i], color[0], alpha)
        BUF[i + 1] = _mix(BUF[i + 1], color[1], alpha)
        BUF[i + 2] = _mix(BUF[i + 2], color[2], alpha)


def fill_span(y, x0, x1, color, alpha=1.0):
    if y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW - 1, x1)
    if x1 < x0:
        return
    if alpha >= 1.0:
        row = y * SW * 3
        n = x1 - x0 + 1
        BUF[row + x0 * 3: row + (x1 + 1) * 3] = bytes(color) * n
    else:
        for x in range(x0, x1 + 1):
            set_px(x, y, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0):
    """Filled ellipse, centre/radii in final-image px (scaled by SS)."""
    cx *= SS
    cy *= SS
    rx *= SS
    ry *= SS
    y0 = int(cy - ry - 2)
    y1 = int(cy + ry + 2)
    for y in range(max(0, y0), min(SH - 1, y1) + 1):
        dy = (y + 0.5 - cy) / ry
        if abs(dy) > 1.0:
            continue
        half = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
        x0 = int(math.ceil(cx - half))
        x1 = int(math.floor(cx + half))
        fill_span(y, x0, x1, color, alpha)
        # soften the rim by one pixel on each side
        edge = 1.0 - abs(dy)
        if edge < 0.08:
            continue
        for x in (x0 - 1, x1 + 1):
            set_px(x, y, color, alpha * 0.45)


def circle(cx, cy, r, color, alpha=1.0):
    ellipse(cx, cy, r, r, color, alpha)


def polygon(points, color, alpha=1.0):
    """Scanline-filled polygon, points in final-image px."""
    pts = [(px * SS, py * SS) for (px, py) in points]
    ys = [p[1] for p in pts]
    y0 = int(min(ys))
    y1 = int(max(ys))
    n = len(pts)
    for y in range(max(0, y0), min(SH - 1, y1) + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                t = (yc - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        if len(xs) >= 2:
            xs.sort()
            fill_span(y, int(math.ceil(xs[0])), int(math.floor(xs[-1])),
                      color, alpha)


def curve(p0, p1, p2, color, width=2.0, alpha=1.0, steps=60):
    """Quadratic bezier stroke, width in final-image px."""
    r = max(1.0, width * SS * 0.5)
    prev = None
    for s in range(steps + 1):
        t = s / steps
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        if prev is not None:
            dx = x - prev[0]
            dy = y - prev[1]
            dist = max(1.0, math.hypot(dx, dy))
            nseg = int(dist * SS) + 1
            for k in range(nseg + 1):
                ix = prev[0] + dx * k / nseg
                iy = prev[1] + dy * k / nseg
                circle(ix, iy, r / SS, color, alpha)
        prev = (x, y)


def line(p0, p1, color, width=2.0, alpha=1.0):
    curve(p0, ((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0), p1,
          color, width, alpha, steps=24)


def hash01(x, y):
    h = (x * 374761393 + y * 668265263) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 1274126177) & 0xFFFFFFFF
    h ^= h >> 16
    return h / 4294967296.0


def draw_background():
    top = (253, 238, 216)
    bottom = (247, 208, 172)
    for y in range(SH):
        t = y / (SH - 1)
        color = (_mix(top[0], bottom[0], t),
                 _mix(top[1], bottom[1], t),
                 _mix(top[2], bottom[2], t))
        row = y * SW * 3
        BUF[row: row + SW * 3] = bytes(color) * SW
    # warm sun glow, upper left (centred off-frame so no hard edge shows)
    ellipse(150, 40, 760, 520, (255, 246, 224), 0.4)
    ellipse(150, 40, 430, 320, (255, 250, 236), 0.35)
    # soft floor shadow band near the bottom
    ellipse(512, 1010, 560, 90, (238, 190, 150), 0.35)


def draw_blanket():
    rose = (233, 179, 168)
    rose_dark = (222, 158, 148)
    # main blanket body from a soft mound down to the bottom edge
    ellipse(512, 830, 640, 150, rose)
    for y in range(int(800 * SS), SH):
        row = y * SW * 3
        BUF[row: row + SW * 3] = bytes(rose) * SW
    # gentle fold shading
    ellipse(300, 900, 260, 46, rose_dark, 0.18)
    ellipse(760, 950, 300, 50, rose_dark, 0.15)
    ellipse(512, 815, 620, 42, (244, 200, 188), 0.4)
    # stitched edge along the blanket top
    for x in range(60, 965, 34):
        circle(x, 806 + 14 * math.sin(x / 90.0), 3.5, (250, 214, 200), 0.8)


def draw_ear(cx, tip_x, tip_y, inner_color):
    # wide outer ear with a short flat tip, overlapping the head
    base_y = 360
    polygon([(cx - 125, base_y), (tip_x - 26, tip_y + 44),
             (tip_x + 26, tip_y + 44), (cx + 125, base_y)],
            (247, 221, 186))
    polygon([(cx - 72, base_y - 22), (tip_x - 16, tip_y + 78),
             (tip_x + 16, tip_y + 78), (cx + 72, base_y - 22)],
            inner_color)


def draw_eye(cx, cy):
    # white of the eye
    circle(cx, cy, 80, (255, 253, 248))
    # iris: warm amber with a darker rim
    circle(cx, cy, 54, (196, 122, 44))
    circle(cx, cy, 46, (216, 146, 58))
    # radial iris fibres, deterministic
    for k in range(36):
        ang = k * math.pi / 18.0
        x1 = cx + 12 * math.cos(ang)
        y1 = cy + 12 * math.sin(ang)
        x2 = cx + 44 * math.cos(ang)
        y2 = cy + 44 * math.sin(ang)
        line((x1, y1), (x2, y2), (176, 104, 34), 2.0, 0.35)
    # pupil
    circle(cx, cy, 27, (38, 24, 18))
    circle(cx - 6, cy - 6, 20, (52, 34, 24))
    # catchlights: one big, one small
    circle(cx - 20, cy - 22, 15, (255, 255, 255))
    circle(cx + 16, cy + 16, 7, (255, 255, 255), 0.9)
    # upper lid: only a whisper of shadow so the eyes stay wide open
    ellipse(cx, cy - 74, 84, 16, (247, 221, 186), 0.55)


def draw_butterfly(cx, cy, scale=1.0):
    orange = (240, 148, 58)
    dark = (120, 70, 40)
    # wings
    ellipse(cx - 26 * scale, cy - 14 * scale, 26 * scale, 20 * scale, orange)
    ellipse(cx + 26 * scale, cy - 14 * scale, 26 * scale, 20 * scale, orange)
    ellipse(cx - 20 * scale, cy + 16 * scale, 18 * scale, 13 * scale,
            (246, 176, 96))
    ellipse(cx + 20 * scale, cy + 16 * scale, 18 * scale, 13 * scale,
            (246, 176, 96))
    # wing spots
    circle(cx - 30 * scale, cy - 14 * scale, 6 * scale, (255, 240, 210), 0.9)
    circle(cx + 30 * scale, cy - 14 * scale, 6 * scale, (255, 240, 210), 0.9)
    # body + antennae
    ellipse(cx, cy, 5 * scale, 14 * scale, dark)
    curve((cx - 2, cy - 12), (cx - 12, cy - 30), (cx - 16, cy - 34),
          dark, 2.0, 0.9, steps=12)
    curve((cx + 2, cy - 12), (cx + 12, cy - 30), (cx + 16, cy - 34),
          dark, 2.0, 0.9, steps=12)


def draw_kitten():
    fur = (247, 221, 186)
    fur_dark = (238, 205, 164)
    cream = (255, 244, 224)
    # ears first (behind the head)
    draw_ear(340, 268, 128, (244, 178, 168))
    draw_ear(684, 756, 128, (244, 178, 168))
    # head
    ellipse(512, 470, 292, 272, fur_dark)
    ellipse(512, 470, 282, 262, fur)
    # forehead tuft: two small fur-coloured spikes
    polygon([(478, 232), (500, 196), (516, 232)], fur)
    polygon([(508, 232), (530, 200), (548, 232)], fur)
    # muzzle
    ellipse(512, 566, 152, 102, cream)
    # blush
    ellipse(330, 566, 46, 28, (244, 170, 158), 0.4)
    ellipse(694, 566, 46, 28, (244, 170, 158), 0.4)
    # eyes
    draw_eye(398, 448)
    draw_eye(626, 448)
    # nose
    polygon([(488, 528), (536, 528), (512, 556)], (232, 128, 138))
    circle(500, 536, 5, (255, 190, 196), 0.9)
    # mouth: tiny w shape under the nose
    curve((512, 556), (496, 574), (484, 566), (74, 52, 44), 3.0, 0.85,
          steps=16)
    curve((512, 556), (528, 574), (540, 566), (74, 52, 44), 3.0, 0.85,
          steps=16)
    # whiskers
    whisk = (122, 92, 70)
    for dy, spread in ((-14, 1.0), (2, 1.05), (18, 0.95)):
        line((392, 556 + dy), (392 - 96 * spread, 542 + dy * 2.2),
             whisk, 2.5, 0.55)
        line((632, 556 + dy), (632 + 96 * spread, 542 + dy * 2.2),
             whisk, 2.5, 0.55)
    # soft fur speckles on the cheeks and forehead
    for gx in range(240, 790, 9):
        for gy in range(230, 700, 9):
            dx = (gx - 512) / 282.0
            dy = (gy - 470) / 262.0
            if dx * dx + dy * dy > 0.92:
                continue
            if hash01(gx, gy) < 0.14:
                circle(gx, gy, 2.2, (232, 196, 152), 0.22)
    # butterfly resting on the right ear tip
    draw_butterfly(742, 168, 0.9)


def draw_paws():
    fur = (247, 221, 186)
    cream = (255, 244, 224)
    for cx in (388, 636):
        ellipse(cx, 800, 84, 34, (222, 158, 148), 0.35)
        ellipse(cx, 776, 84, 50, fur)
        ellipse(cx, 770, 72, 40, cream)
        # short curved toe lines, fanned slightly outward
        for off in (-28, 0, 28):
            curve((cx + off, 754), (cx + off * 1.15, 774),
                  (cx + off * 1.3, 786),
                  (150, 112, 84), 2.5, 0.55, steps=10)


def draw_heart(cx, cy, s, color):
    circle(cx - 11 * s, cy - 4 * s, 12 * s, color)
    circle(cx + 11 * s, cy - 4 * s, 12 * s, color)
    polygon([(cx - 22 * s, cy - 2 * s), (cx + 22 * s, cy - 2 * s),
             (cx, cy + 22 * s)], color)


def write_png(path):
    rows = []
    for y in range(H):
        # 2x2 box downsample with a gentle vignette
        out = bytearray(W * 3)
        cy = (y + 0.5) / H - 0.5
        for x in range(W):
            cx = (x + 0.5) / W - 0.5
            d2 = cx * cx + cy * cy
            vig = 1.0 - 0.16 * max(0.0, d2 - 0.08) / 0.42
            vig = _clamp(vig, 0.84, 1.0)
            s = 0
            acc = [0, 0, 0]
            for oy in (0, 1):
                base = ((y * SS + oy) * SW + x * SS) * 3
                for ox in (0, 1):
                    i = base + ox * 3
                    acc[0] += BUF[i]
                    acc[1] += BUF[i + 1]
                    acc[2] += BUF[i + 2]
                    s += 1
            o = x * 3
            out[o] = _clamp(int(acc[0] / s * vig + 0.5), 0, 255)
            out[o + 1] = _clamp(int(acc[1] / s * vig + 0.5), 0, 255)
            out[o + 2] = _clamp(int(acc[2] / s * vig + 0.5), 0, 255)
        rows.append(b"\x00" + bytes(out))
    raw = b"".join(rows)
    comp = zlib.compress(raw, 6)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw_background()
    draw_kitten()
    draw_blanket()
    draw_paws()
    draw_heart(830, 905, 0.9, (226, 138, 138))
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path)
    print("wrote %s (%d bytes)" % (path, size))


if __name__ == "__main__":
    main()
