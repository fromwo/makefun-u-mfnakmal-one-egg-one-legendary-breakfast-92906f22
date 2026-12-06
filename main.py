#!/usr/bin/env python3
"""One Egg, One Legendary Breakfast -- make.fun entry renderer.

Pure standard library. Renders a stylised illustration of a plated
single-egg breakfast (sunny-side-up egg, bacon, toast, tomato, mushrooms)
on a warm wooden table, and writes a deterministic 1024x1024 PNG to
$MAKEFUN_OUTPUT_DIR/entry.png (default /output).

Determinism: fixed RNG seed, no time / network / environment-dependent
values in the pixels, zlib level 9, filter 0.
"""

import math
import os
import random
import struct
import zlib

W = H = 1024
SEED = 20261206

# ---------------------------------------------------------------- canvas

buf = bytearray(W * H * 3)


def _idx(x, y):
    return (y * W + x) * 3


def blend_px(x, y, r, g, b, a):
    """Alpha-blend one pixel (a in 0..1)."""
    if 0 <= x < W and 0 <= y < H:
        i = _idx(x, y)
        ia = 1.0 - a
        buf[i] = int(buf[i] * ia + r * a + 0.5)
        buf[i + 1] = int(buf[i + 1] * ia + g * a + 0.5)
        buf[i + 2] = int(buf[i + 2] * ia + b * a + 0.5)


def stamp_circle(cx, cy, rad, color, alpha=1.0):
    """Filled circle, constant colour, optional alpha."""
    r, g, b = color
    rad = int(rad)
    if rad <= 0:
        return
    x0 = max(0, cx - rad)
    x1 = min(W - 1, cx + rad)
    y0 = max(0, cy - rad)
    y1 = min(H - 1, cy + rad)
    rr = rad * rad
    if alpha >= 1.0:
        for y in range(y0, y1 + 1):
            dy = y - cy
            dxm = int(math.sqrt(rr - dy * dy))
            lo = max(x0, cx - dxm)
            hi = min(x1, cx + dxm)
            i = _idx(lo, y)
            n = hi - lo + 1
            buf[i:i + n * 3] = bytes((r, g, b)) * n
    else:
        for y in range(y0, y1 + 1):
            dy = y - cy
            dxm = int(math.sqrt(rr - dy * dy))
            for x in range(max(x0, cx - dxm), min(x1, cx + dxm) + 1):
                blend_px(x, y, r, g, b, alpha)


def fill_poly(points, color):
    """Scanline fill of a polygon given as [(x, y), ...] (floats)."""
    rows = {}
    n = len(points)
    for k in range(n):
        x1, y1 = points[k]
        x2, y2 = points[(k + 1) % n]
        if y1 == y2:
            continue
        if y1 > y2:
            x1, y1, x2, y2 = x2, y2, x1, y1
        # iterate every integer row the edge actually crosses
        for y in range(math.ceil(y1), math.floor(y2) + 1):
            t = (y - y1) / (y2 - y1)
            x = x1 + t * (x2 - x1)
            rows.setdefault(y, []).append(x)
    r, g, b = color
    for y, xs in rows.items():
        if not (0 <= y < H):
            continue
        lo = max(0, int(min(xs)))
        hi = min(W - 1, int(max(xs)))
        if hi < lo:
            continue
        i = _idx(lo, y)
        buf[i:i + (hi - lo + 1) * 3] = bytes((r, g, b)) * (hi - lo + 1)


def poly_points(cx, cy, radius_fn, steps=720):
    pts = []
    for k in range(steps):
        th = 2.0 * math.pi * k / steps
        rr = radius_fn(th)
        pts.append((cx + rr * math.cos(th), cy + rr * math.sin(th)))
    return pts


rng = random.Random(SEED)

# ---------------------------------------------------------------- wood table

# Smooth value-noise field (256x256), sampled bilinearly for the wood.
NF = 256
nfield = [rng.uniform(-1.0, 1.0) for _ in range(NF * NF)]


def vnoise(x, y):
    """Bilinear value noise; x, y in field-cell coordinates."""
    xi = int(math.floor(x))
    yi = int(math.floor(y))
    xf = x - xi
    yf = y - yi
    u = xf * xf * (3.0 - 2.0 * xf)
    v = yf * yf * (3.0 - 2.0 * yf)
    x0 = xi % NF
    x1 = (xi + 1) % NF
    y0 = (yi % NF) * NF
    y1 = ((yi + 1) % NF) * NF
    a = nfield[y0 + x0]
    b = nfield[y0 + x1]
    c = nfield[y1 + x0]
    d = nfield[y1 + x1]
    return (a + (b - a) * u) + ((c + (d - c) * u) - (a + (b - a) * u)) * v


PLANK_H = 146
plank_base = []
plank_phase = []
for p in range(H // PLANK_H + 2):
    warm = rng.uniform(-1.0, 1.0)
    plank_base.append((138 + 16 * warm, 90 + 11 * warm, 52 + 7 * warm))
    plank_phase.append(rng.uniform(0.0, 6.28))

for y in range(H):
    p = y // PLANK_H
    br, bg, bb = plank_base[p]
    ph = plank_phase[p]
    # plank seam shadow near the bottom edge of each plank
    seam = 1.0
    dseam = y % PLANK_H
    if dseam >= PLANK_H - 4:
        seam = 0.72
    elif dseam < 3:
        seam = 0.86
    row = y * W * 3
    ny = y * 0.02
    for x in range(W):
        n = vnoise(x * 0.02, ny)
        grain = 0.5 + 0.5 * math.sin(y * 0.10 + 1.8 * math.sin(x * 0.011 + ph) + 1.3 * n)
        f = (1.0 - 0.11 * grain) * seam
        speck = vnoise(x * 0.11 + 40.0, ny * 5.5 + 17.0) * 2.0
        i = row + x * 3
        buf[i] = max(0, min(255, int(br * f + speck)))
        buf[i + 1] = max(0, min(255, int(bg * f + speck)))
        buf[i + 2] = max(0, min(255, int(bb * f + speck)))

# warm light pooling from upper centre
for y in range(H):
    dy = (y - 380) / 700.0
    row = y * W * 3
    for x in range(W):
        dx = (x - 512) / 700.0
        d2 = dx * dx + dy * dy
        if d2 < 1.0:
            f = 1.0 + 0.10 * (1.0 - d2)
            i = row + x * 3
            buf[i] = min(255, int(buf[i] * f))
            buf[i + 1] = min(255, int(buf[i + 1] * f))
            buf[i + 2] = min(255, int(buf[i + 2] * f))

# ---------------------------------------------------------------- plate

PCX, PCY, PR = 512, 548, 382

# soft drop shadow under the plate
for y in range(PCY - PR + 14, PCY + PR + 40):
    dy = y - (PCY + 16)
    row = y * W * 3
    for x in range(PCX - PR - 20, PCX + PR + 20):
        dx = x - PCX
        d = math.sqrt(dx * dx + dy * dy) / (PR + 6)
        if d < 1.0:
            a = 0.34 * (1.0 - d) * (1.0 - d)
            i = row + x * 3
            buf[i] = int(buf[i] * (1 - a))
            buf[i + 1] = int(buf[i + 1] * (1 - a))
            buf[i + 2] = int(buf[i + 2] * (1 - a))

# plate body: radial gradient, bright centre, warm rim
for y in range(PCY - PR, PCY + PR + 1):
    dy = y - PCY
    dxm = int(math.sqrt(PR * PR - dy * dy))
    row = y * W * 3
    for x in range(PCX - dxm, PCX + dxm + 1):
        dx = x - PCX
        d = math.sqrt(dx * dx + dy * dy) / PR
        # centre #fdfaf3 -> mid #f3ede0 -> rim #e6dcc8
        if d < 0.55:
            t = d / 0.55
            r = 253 - 6 * t
            g = 250 - 9 * t
            b = 243 - 11 * t
        else:
            t = (d - 0.55) / 0.45
            r = 247 - 21 * t
            g = 241 - 25 * t
            b = 232 - 32 * t
        i = row + x * 3
        buf[i] = int(r)
        buf[i + 1] = int(g)
        buf[i + 2] = int(b)

# rim ring + inner well shading
for k in range(720):
    th = 2.0 * math.pi * k / 720
    for rr, col, al in ((352, (196, 182, 158), 0.55),
                        (330, (214, 202, 180), 0.35)):
        x = int(PCX + rr * math.cos(th))
        y = int(PCY + rr * math.sin(th))
        blend_px(x, y, col[0], col[1], col[2], al)

# top-left rim highlight
for k in range(160):
    th = math.pi * (0.95 + 0.55 * k / 160.0)
    x = int(PCX + 366 * math.cos(th))
    y = int(PCY + 366 * math.sin(th))
    stamp_circle(x, y, 3, (255, 255, 250), 0.35)

# ---------------------------------------------------------------- tomato + mushrooms

# grilled tomato half, top-left
TCX, TCY, TR = 322, 342, 66
for y in range(TCY - TR, TCY + TR + 1):
    dy = y - TCY
    dxm = int(math.sqrt(TR * TR - dy * dy))
    for x in range(TCX - dxm, TCX + dxm + 1):
        dx = x - TCX
        d = math.sqrt(dx * dx + dy * dy) / TR
        t = d
        r = 214 - 58 * t
        g = 74 + 26 * t
        b = 44 + 22 * t
        blend_px(x, y, int(r), int(g), int(b), 1.0)
# inner flesh wedges
for w in range(5):
    a0 = -math.pi / 2 + w * (2 * math.pi / 5) + 0.22
    a1 = a0 + 0.55
    pts = [(TCX, TCY)]
    for s in range(9):
        a = a0 + (a1 - a0) * s / 8
        pts.append((TCX + 46 * math.cos(a), TCY + 46 * math.sin(a)))
    fill_poly(pts, (240, 138, 94))
# seeds
for w in range(5):
    a = -math.pi / 2 + w * (2 * math.pi / 5) + 0.5
    stamp_circle(int(TCX + 30 * math.cos(a)), int(TCY + 30 * math.sin(a)),
                 5, (246, 217, 168), 0.9)
# char marks on the tomato
for (cx, cy, rr) in ((300, 292, 7), (338, 300, 6), (352, 330, 5)):
    stamp_circle(cx, cy, rr, (96, 38, 20), 0.55)

# mushrooms, top-right
def mushroom(cx, cy, s):
    # soft shadow under the mushroom: small, tucked under the cap
    stamp_circle(cx, int(cy + 24 * s), int(22 * s), (120, 100, 80), 0.12)
    # stem
    pts = [(cx - 10 * s, cy + 6 * s), (cx + 10 * s, cy + 6 * s),
           (cx + 7 * s, cy + 34 * s), (cx - 7 * s, cy + 34 * s)]
    fill_poly(pts, (232, 214, 186))
    # cap dome
    for y in range(int(cy - 26 * s), int(cy + 8 * s) + 1):
        dy = (y - cy) / (26 * s)
        if abs(dy) > 1.0:
            continue
        dxm = int(34 * s * math.sqrt(1 - dy * dy))
        for x in range(cx - dxm, cx + dxm + 1):
            d = abs(x - cx) / (34 * s)
            r = 150 - 52 * d
            g = 104 - 36 * d
            b = 62 - 22 * d
            blend_px(x, y, int(r), int(g), int(b), 1.0)
    # gills
    for gx in range(cx - 24, cx + 25, 6):
        gy = cy + 8 * s
        blend_px(int(gx * s + cx * (1 - s)) if False else gx, int(gy), 214, 196, 168, 0.8)


mushroom(688, 322, 1.15)
mushroom(766, 374, 0.95)

# ---------------------------------------------------------------- toast fingers

def toast(cx, cy, ang_deg, length=195, width=92):
    ang = math.radians(ang_deg)
    ca, sa = math.cos(ang), math.sin(ang)

    def rot(px, py):
        return (cx + px * ca - py * sa, cy + px * sa + py * ca)

    # crust (outer rounded rect via polygon + end circles)
    hl, hw = length / 2, width / 2
    corners = [rot(-hl, -hw), rot(hl, -hw), rot(hl, hw), rot(-hl, hw)]
    fill_poly(corners, (176, 110, 44))
    stamp_circle(int(rot(-hl, 0)[0]), int(rot(-hl, 0)[1]), int(hw), (176, 110, 44))
    stamp_circle(int(rot(hl, 0)[0]), int(rot(hl, 0)[1]), int(hw), (176, 110, 44))
    # crumb
    hl2, hw2 = hl - 9, hw - 9
    corners = [rot(-hl2, -hw2), rot(hl2, -hw2), rot(hl2, hw2), rot(-hl2, hw2)]
    fill_poly(corners, (243, 214, 154))
    stamp_circle(int(rot(-hl2, 0)[0]), int(rot(-hl2, 0)[1]), int(hw2), (243, 214, 154))
    stamp_circle(int(rot(hl2, 0)[0]), int(rot(hl2, 0)[1]), int(hw2), (243, 214, 154))
    # toast speckles inside crumb
    for _ in range(46):
        px = rng.uniform(-hl2 + 8, hl2 - 8)
        py = rng.uniform(-hw2 + 8, hw2 - 8)
        x, y = rot(px, py)
        stamp_circle(int(x), int(y), rng.randint(1, 2), (214, 164, 96), 0.7)
    # melting butter slab: smaller, warmer, tucked on the toast
    bl, bw = 48, 20
    bcx, bcy = rot(-18, -6)
    corners = []
    for px, py in ((-bl, -bw), (bl, -bw), (bl, bw), (-bl, bw)):
        corners.append(rot(px - 18, py - 6))
    fill_poly(corners, (255, 226, 150))
    # butter gloss
    stamp_circle(int(bcx - 20), int(bcy - 6), 7, (255, 250, 220), 0.6)


toast(680, 700, -24)
toast(790, 640, -38)

# ---------------------------------------------------------------- bacon strips

def bacon(x0, y0, x1, y1, phase):
    steps = 26
    for s in range(steps + 1):
        t = s / steps
        cx = int(x0 + (x1 - x0) * t + 14 * math.sin(t * 6.9 + phase))
        cy = int(y0 + (y1 - y0) * t)
        wob = 1.0 + 0.16 * math.sin(t * 12.0 + phase * 2.0)
        # meat
        stamp_circle(cx, cy, int(27 * wob), (156, 58, 36), 1.0)
        stamp_circle(cx, cy, int(21 * wob), (178, 74, 46), 1.0)
    # fat streaks along the strip: sparse short vertical dashes
    for s in range(steps + 1):
        t = s / steps
        if s % 5:
            continue
        cx = int(x0 + (x1 - x0) * t + 14 * math.sin(t * 6.9 + phase))
        cy = int(y0 + (y1 - y0) * t)
        side = 1 if (s // 5) % 2 == 0 else -1
        for k in range(-1, 2):
            stamp_circle(cx + side * 9, cy + k * 6, 4, (233, 166, 141), 0.8)
    # charred tips
    stamp_circle(x0 + 6, y0 + 4, 9, (96, 32, 18), 0.6)
    stamp_circle(x1 - 4, y1 - 6, 9, (96, 32, 18), 0.6)


bacon(212, 428, 262, 716, 0.4)
bacon(302, 440, 330, 700, 2.1)

# ---------------------------------------------------------------- fried egg

ECX, ECY = 512, 505
YOLK_R = 100


def white_radius(th):
    return 188 * (1.0 + 0.075 * math.sin(3 * th + 1.3)
                  + 0.05 * math.sin(5 * th + 0.7)
                  + 0.03 * math.sin(8 * th + 2.1))


# crispy golden rim: slightly larger blob underneath (per-pixel test)
for y in range(ECY - 205, ECY + 205 + 1):
    dy = y - ECY
    row = y * W * 3
    for x in range(ECX - 205, ECX + 205 + 1):
        dx = x - ECX
        d = math.sqrt(dx * dx + dy * dy)
        if d <= white_radius(math.atan2(dy, dx)) + 7:
            i = row + x * 3
            buf[i] = 216
            buf[i + 1] = 160
            buf[i + 2] = 90

# egg white: per-pixel blob test, colour by distance from yolk
for y in range(ECY - 200, ECY + 200 + 1):
    dy = y - ECY
    row = y * W * 3
    for x in range(ECX - 200, ECX + 200 + 1):
        dx = x - ECX
        d = math.sqrt(dx * dx + dy * dy)
        if d > white_radius(math.atan2(dy, dx)):
            continue
        # translucent near the edge, golden where it crisps
        edge = max(0.0, (d - 150) / 45.0)
        r = 255 - 14 * edge
        g = 253 - 22 * edge
        b = 246 - 46 * edge
        i = row + x * 3
        buf[i] = int(r)
        buf[i + 1] = int(g)
        buf[i + 2] = int(b)

# crisp brown speckles near the white edge
for _ in range(70):
    th = rng.uniform(0, 2 * math.pi)
    rr = white_radius(th) - rng.uniform(2, 16)
    x = int(ECX + rr * math.cos(th))
    y = int(ECY + rr * math.sin(th))
    stamp_circle(x, y, rng.randint(1, 3), (196, 138, 66), rng.uniform(0.35, 0.7))

# yolk: radial gradient dome
for y in range(ECY - YOLK_R, ECY + YOLK_R + 1):
    dy = y - (ECY - 6)
    dxm = int(math.sqrt(max(0, YOLK_R * YOLK_R - dy * dy)))
    row = y * W * 3
    for x in range(ECX - dxm, ECX + dxm + 1):
        dx = x - ECX
        d = math.sqrt(dx * dx + dy * dy) / YOLK_R
        if d < 0.45:
            t = d / 0.45
            r = 255 - 8 * t
            g = 207 - 26 * t
            b = 61 - 20 * t
        else:
            t = (d - 0.45) / 0.55
            r = 247 - 42 * t
            g = 181 - 66 * t
            b = 41 - 18 * t
        i = row + x * 3
        buf[i] = int(r)
        buf[i + 1] = int(g)
        buf[i + 2] = int(b)

# yolk gloss highlight, upper-left
for y in range(ECY - 78, ECY - 6):
    dy = y - (ECY - 46)
    dxm = int(math.sqrt(max(0, 52 * 52 - dy * dy * 2.4)))
    for x in range(ECX - 52 - dxm, ECX - 52 + dxm + 1):
        dx = x - (ECX - 52)
        d = math.sqrt(dx * dx + dy * dy * 2.4) / 52.0
        if d < 1.0:
            a = 0.55 * (1.0 - d) * (1.0 - d)
            blend_px(x, y, 255, 246, 214, a)

# yolk lower rim light
for k in range(120):
    th = math.pi * (0.15 + 0.7 * k / 120.0)
    x = int(ECX + 88 * math.cos(th))
    y = int(ECY - 6 + 88 * math.sin(th))
    stamp_circle(x, y, 3, (255, 214, 120), 0.4)

# ---------------------------------------------------------------- garnish

# chopped chives on the white: longer, brighter, two pixels wide
for _ in range(36):
    th = rng.uniform(0, 2 * math.pi)
    rr = YOLK_R + 14 + rng.uniform(0, 1) * (white_radius(th) - YOLK_R - 26)
    x = int(ECX + rr * math.cos(th))
    y = int(ECY + rr * math.sin(th))
    a = rng.uniform(0, math.pi)
    ln = rng.uniform(9, 17)
    for s in range(9):
        t = s / 8
        px = int(x + ln * math.cos(a) * t)
        py = int(y + ln * math.sin(a) * t)
        blend_px(px, py, 86, 138, 52, 0.95)
        blend_px(px + 1, py, 110, 165, 70, 0.8)

# a few chives on the plate
for _ in range(10):
    th = rng.uniform(0, 2 * math.pi)
    rr = rng.uniform(300, 360)
    x = int(PCX + rr * math.cos(th))
    y = int(PCY + rr * math.sin(th))
    a = rng.uniform(0, math.pi)
    ln = rng.uniform(5, 10)
    for s in range(6):
        t = s / 5
        blend_px(int(x + ln * math.cos(a) * t), int(y + ln * math.sin(a) * t),
                 74, 122, 44, 0.9)

# black pepper: sparse, fine
for _ in range(60):
    th = rng.uniform(0, 2 * math.pi)
    rr = rng.uniform(YOLK_R + 10, white_radius(th) - 8)
    x = int(ECX + rr * math.cos(th))
    y = int(ECY + rr * math.sin(th))
    stamp_circle(x, y, 1, (43, 33, 24), rng.uniform(0.5, 0.9))
for _ in range(24):
    th = rng.uniform(0, 2 * math.pi)
    rr = rng.uniform(0, YOLK_R - 8)
    x = int(ECX + rr * math.cos(th))
    y = int(ECY + rr * math.sin(th))
    stamp_circle(x, y, 1, (90, 52, 16), 0.55)

# ---------------------------------------------------------------- steam

def steam(x0, y0, height, phase, drift):
    steps = 46
    for s in range(steps + 1):
        t = s / steps
        y = int(y0 - t * height)
        x = int(x0 + 15 * math.sin(t * 5.6 + phase) + drift * t)
        rad = int(9 + 7 * t)
        a = 0.10 * (1.0 - t) * (1.0 - t * 0.4)
        stamp_circle(x, y, rad, (255, 252, 246), a)


steam(462, 330, 150, 0.3, -14)
steam(516, 318, 165, 2.0, 2)
steam(566, 332, 140, 4.1, 16)

# ---------------------------------------------------------------- vignette

for y in range(H):
    dy = (y - 512) / 512.0
    row = y * W * 3
    for x in range(W):
        dx = (x - 512) / 512.0
        d2 = dx * dx + dy * dy
        if d2 > 0.55:
            f = max(0.70, 1.0 - 0.20 * ((d2 - 0.55) / 0.45) ** 1.5)
            i = row + x * 3
            buf[i] = int(buf[i] * f)
            buf[i + 1] = int(buf[i + 1] * f)
            buf[i + 2] = int(buf[i + 2] * f)

# ---------------------------------------------------------------- PNG encode


def chunk(tag, data):
    c = struct.pack(">I", len(data)) + tag + data
    c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return c


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += buf[y * W * 3:(y + 1) * W * 3]
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(png)
    print("wrote %s (%d bytes)" % (path, len(png)))


if __name__ == "__main__":
    main()
