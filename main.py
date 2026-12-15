#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Loaf Achieved: a tiny flour-dusted kitchen robot hoisting a sagging boule.

Pure-stdlib renderer. Every shape is an analytic signed-distance / height
field; normals come from the fields, then a small film-style lighting model
(warm wrap key, cool fill, cool rim, Blinn specular, AO) is applied. Edges
are anti-aliased from the distance fields. The PNG is encoded by hand with
zlib + struct. Output: $MAKEFUN_OUTPUT_DIR/entry.png (default /output).
"""
import math
import os
import struct
import zlib
from array import array

W = H = 1024
N = W * H
R = array('f', bytes(4 * N))
G = array('f', bytes(4 * N))
B = array('f', bytes(4 * N))

exp = math.exp
sqrt = math.sqrt
sin = math.sin
cos = math.cos
floor = math.floor


# ----------------------------------------------------------------- helpers
def clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def smoothstep(a, b, x):
    t = (x - a) / (b - a)
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return t * t * (3.0 - 2.0 * t)


def mix3(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def hash2(ix, iy):
    h = (ix * 374761393 + iy * 668265263) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) * (1.0 / 65535.0)


def vnoise(x, y):
    ix = floor(x)
    iy = floor(y)
    fx = x - ix
    fy = y - iy
    ix = int(ix)
    iy = int(iy)
    u = fx * fx * (3.0 - 2.0 * fx)
    v = fy * fy * (3.0 - 2.0 * fy)
    a = hash2(ix, iy)
    b = hash2(ix + 1, iy)
    c = hash2(ix, iy + 1)
    d = hash2(ix + 1, iy + 1)
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v


class Rng:
    """Tiny deterministic LCG so output never depends on Python's random."""

    def __init__(self, seed):
        self.s = seed & 0xFFFFFFFF

    def f(self):
        self.s = (self.s * 1664525 + 1013904223) & 0xFFFFFFFF
        return self.s / 4294967296.0

    def r(self, a, b):
        return a + (b - a) * self.f()


def _norm(x, y, z):
    l = sqrt(x * x + y * y + z * z)
    return x / l, y / l, z / l


LX, LY, LZ = _norm(-0.58, -0.62, 0.55)      # warm window key, upper left
HX, HY, HZ = _norm(LX, LY, LZ + 1.0)         # Blinn half vector (view = +z)


def shade(cr, cg, cb, nx, ny, nz, spec=0.3, shin=24.0, rim=0.5, ao=1.0):
    d = nx * LX + ny * LY + nz * LZ
    w = (d + 0.3) * (1.0 / 1.3)
    if w < 0.0:
        w = 0.0
    sky = 0.5 - 0.5 * ny
    h = nx * HX + ny * HY + nz * HZ
    s = spec * (h ** shin) if h > 0.0 else 0.0
    rf = 1.0 - nz
    rf = rf * rf * clamp01(0.75 * nx + 0.15 * ny + 0.35) * rim
    r = cr * ((1.08 * w + 0.20 + 0.06 * sky) * ao) + s + rf * 0.40
    g = cg * ((0.90 * w + 0.20 + 0.08 * sky) * ao) + s * 0.93 + rf * 0.78
    b = cb * ((0.68 * w + 0.24 + 0.12 * sky) * ao) + s * 0.82 + rf * 0.95
    return r, g, b


def draw(bx0, by0, bx1, by1, fn):
    """Alpha-composite fn(x, y) -> (a, r, g, b) | None over a bbox."""
    x0 = max(0, int(bx0))
    x1 = min(W, int(bx1) + 1)
    y0 = max(0, int(by0))
    y1 = min(H, int(by1) + 1)
    Rl, Gl, Bl = R, G, B
    for y in range(y0, y1):
        py = y + 0.5
        row = y * W
        for x in range(x0, x1):
            res = fn(x + 0.5, py)
            if res is None:
                continue
            a, r, g, b = res
            i = row + x
            if a >= 0.999:
                Rl[i] = r
                Gl[i] = g
                Bl[i] = b
            elif a > 0.0:
                ia = 1.0 - a
                Rl[i] = Rl[i] * ia + r * a
                Gl[i] = Gl[i] * ia + g * a
                Bl[i] = Bl[i] * ia + b * a


def soft_blob(cx, cy, rx, ry, col, alpha, mode='over', lit=False):
    """Gaussian-ish soft blob; mode 'over', 'add' or 'mul' (shadow)."""
    x0 = max(0, int(cx - rx * 2.2))
    x1 = min(W, int(cx + rx * 2.2) + 1)
    y0 = max(0, int(cy - ry * 2.2))
    y1 = min(H, int(cy + ry * 2.2) + 1)
    irx = 1.0 / rx
    iry = 1.0 / ry
    cr, cg, cb = col
    for y in range(y0, y1):
        dy = (y + 0.5 - cy) * iry
        row = y * W
        for x in range(x0, x1):
            dx = (x + 0.5 - cx) * irx
            q = dx * dx + dy * dy
            if q > 4.8:
                continue
            a = alpha * exp(-q * 1.6)
            i = row + x
            if mode == 'add':
                R[i] += cr * a
                G[i] += cg * a
                B[i] += cb * a
            elif mode == 'mul':
                R[i] *= 1.0 - a * (1.0 - cr)
                G[i] *= 1.0 - a * (1.0 - cg)
                B[i] *= 1.0 - a * (1.0 - cb)
            else:
                k = 1.0
                if lit:
                    k = 0.86 + 0.22 * clamp01(0.5 - 0.5 * (dx + dy))
                ia = 1.0 - a
                R[i] = R[i] * ia + cr * k * a
                G[i] = G[i] * ia + cg * k * a
                B[i] = B[i] * ia + cb * k * a


def rbox_sdf(px, py, bx, by, r):
    """Rounded box SDF + outward gradient (local coords)."""
    ax = px if px > 0 else -px
    ay = py if py > 0 else -py
    qx = ax - bx + r
    qy = ay - by + r
    sx = 1.0 if px >= 0 else -1.0
    sy = 1.0 if py >= 0 else -1.0
    if qx > 0.0 and qy > 0.0:
        l = sqrt(qx * qx + qy * qy)
        if l < 1e-6:
            return -r, 0.0, 0.0
        return l - r, sx * qx / l, sy * qy / l
    if qx > qy:
        return qx - r, sx, 0.0
    return qy - r, 0.0, sy


def pillow_normal(gx, gy, depth, band, bulx, buly):
    t = depth / band
    if t > 1.0:
        t = 1.0
    if t < 0.0:
        t = 0.0
    e = 1.0 - t
    nz = sqrt(max(0.0, 1.0 - e * e))
    nx = gx * e + bulx
    ny = gy * e + buly
    l = sqrt(nx * nx + ny * ny + nz * nz) + 1e-9
    return nx / l, ny / l, nz / l


def seg_dist(px, py, ax, ay, bx, by):
    dx = bx - ax
    dy = by - ay
    l2 = dx * dx + dy * dy
    t = ((px - ax) * dx + (py - ay) * dy) / l2 if l2 > 0 else 0.0
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    ox = px - (ax + dx * t)
    oy = py - (ay + dy * t)
    return sqrt(ox * ox + oy * oy), ox, oy, t


def capsule(ax, ay, bx, by, rad, col, spec=0.35, shin=30.0, rim=0.6, ao=1.0):
    cr, cg, cb = col

    def fn(x, y):
        d, ox, oy, _ = seg_dist(x, y, ax, ay, bx, by)
        if d > rad + 1.0:
            return None
        a = clamp01(rad - d + 0.5)
        nx = ox / rad
        ny = oy / rad
        nz = sqrt(max(0.0, 1.0 - nx * nx - ny * ny))
        r, g, b = shade(cr, cg, cb, nx, ny, nz, spec, shin, rim, ao)
        return a, r, g, b
    draw(min(ax, bx) - rad - 2, min(ay, by) - rad - 2,
         max(ax, bx) + rad + 2, max(ay, by) + rad + 2, fn)


def sphere(cx, cy, rx, ry, col, spec=0.4, shin=30.0, rim=0.6, extra=None):
    cr, cg, cb = col
    m = min(rx, ry)

    def fn(x, y):
        dx = (x - cx) / rx
        dy = (y - cy) / ry
        q = dx * dx + dy * dy
        if q > 1.3:
            return None
        sd = (sqrt(q) - 1.0) * m
        a = clamp01(0.5 - sd)
        if a <= 0.0:
            return None
        nz = sqrt(max(0.0, 1.0 - q))
        r, g, b = shade(cr, cg, cb, dx, dy, nz, spec, shin, rim)
        if extra is not None:
            r, g, b = extra(x, y, r, g, b)
        return a, r, g, b
    draw(cx - rx - 2, cy - ry - 2, cx + rx + 2, cy + ry + 2, fn)


def rot(px, py, cx, cy, ca, sa):
    """World -> local for a frame rotated by angle (cos ca, sin sa)."""
    dx = px - cx
    dy = py - cy
    return dx * ca + dy * sa, -dx * sa + dy * ca


def unrot(nx, ny, ca, sa):
    return nx * ca - ny * sa, nx * sa + ny * ca


# ------------------------------------------------------------- scene setup
TEAL = (0.16, 0.60, 0.62)
TEAL_D = (0.11, 0.43, 0.47)
APRON = (1.0, 0.985, 0.95)
FLOUR = (1.0, 0.985, 0.95)
GLOW = (0.50, 1.0, 0.93)

# board (tilted, sliding to the right)
BC = (510.0, 498.0)
BANG = math.radians(7.5)
BCA, BSA = cos(BANG), sin(BANG)
BHL, BHT = 235.0, 13.0


def board_top(x):
    return BC[1] + (x - BC[0]) * (BSA / BCA) - BHT / BCA


BOARD_END_X = BC[0] + BHL * BCA

# robot frame
HEAD_C = (478.0, 612.0)
HANG = math.radians(-9.0)
HCA, HSA = cos(HANG), sin(HANG)
BODY_C = (505.0, 742.0)
BANG2 = math.radians(-6.0)
BOCA, BOSA = cos(BANG2), sin(BANG2)


# --------------------------------------------------------------- background
def background():
    # separable gaussian factors
    def gx(c, s):
        return [exp(-((x + 0.5 - c) ** 2) / (2 * s * s)) for x in range(W)]

    def gy(c, s):
        return [exp(-((y + 0.5 - c) ** 2) / (2 * s * s)) for y in range(H)]
    winx, winy = gx(210, 300), gy(290, 300)
    bkx, bky = gx(520, 260), gy(400, 230)
    shx, shy = gx(610, 210), gy(420, 150)
    rsx, rsy = gx(600, 90), gy(730, 120)
    ctx, cty = gx(512, 150), gy(866, 9)
    COUNTER_Y = 848.0
    FRONT_Y = 880.0
    wl0, wl1, wt0, wt1 = 72.0, 328.0, 120.0, 440.0
    for y in range(H):
        py = y + 0.5
        row = y * W
        vy = py / H
        wy = winy[y]
        by_ = bky[y]
        sy_ = shy[y]
        ry_ = rsy[y]
        cy_ = cty[y]
        for x in range(W):
            px = x + 0.5
            i = row + x
            if py < COUNTER_Y:
                t = winx[x] * wy
                bk = bkx[x] * by_
                r = 0.46 + 0.50 * t + 0.14 * bk - 0.08 * vy
                g = 0.29 + 0.43 * t + 0.11 * bk - 0.06 * vy
                b = 0.21 + 0.30 * t + 0.07 * bk - 0.04 * vy
                # faint subway tiles on lower wall
                if py > 600.0:
                    ty = (py - 600.0) % 34.0
                    off = 0.0 if int((py - 600.0) / 34.0) % 2 == 0 else 34.0
                    tx = (px + off) % 68.0
                    e = min(ty, 34.0 - ty, tx, 68.0 - tx)
                    if e < 1.6:
                        k = 0.93 + 0.04 * e
                        r *= k
                        g *= k
                        b *= k
                    else:
                        k = 1.0 + 0.03 * clamp01(1.0 - ty / 10.0)
                        r *= k
                        g *= k
                        b *= k
                # soft shadow of loaf + robot cast on the wall
                s = 1.0 - 0.20 * shx[x] * sy_ - 0.14 * rsx[x] * ry_
                r *= s
                g *= s
                b *= s * 1.02
                # window
                if wl0 - 16 < px < wl1 + 16 and wt0 - 16 < py < wt1 + 30:
                    dxw = max(wl0 - px, px - wl1, 0.0)
                    dyw = max(wt0 - py, py - wt1, 0.0)
                    dout = sqrt(dxw * dxw + dyw * dyw)
                    if dout < 14.0:
                        # frame
                        fr, fg, fb = 0.93, 0.76, 0.56
                        inner = (px > wl0 + 12 and px < wl1 - 12 and
                                 py > wt0 + 12 and py < wt1 - 12)
                        mull = (abs(px - (wl0 + wl1) * 0.5) < 5.0 or
                                abs(py - (wt0 + wt1) * 0.48) < 5.0)
                        if inner and not mull:
                            k = (py - wt0) / (wt1 - wt0)
                            fr = 1.12
                            fg = 1.02 - 0.12 * k
                            fb = 0.80 - 0.22 * k
                        a = clamp01((14.0 - dout) / 2.0)
                        r = r + (fr - r) * a
                        g = g + (fg - g) * a
                        b = b + (fb - b) * a
                    if wt1 + 10 < py < wt1 + 26 and wl0 - 16 < px < wl1 + 16:
                        k = 1.0 - (py - wt1 - 10) / 16.0
                        r, g, b = 0.80 * (0.8 + 0.3 * k), 0.58 * (0.8 + 0.3 * k), 0.40 * (0.8 + 0.3 * k)
                # god rays from the window
                ddx = px - 200.0
                ddy = py - 260.0
                if ddx > 0:
                    ang = math.atan2(ddy, ddx)
                    if -0.1 < ang < 1.15:
                        k = 0.5 + 0.5 * sin(ang * 26.0 + 1.3)
                        k = k * k * k
                        fade = exp(-(ddx * ddx + ddy * ddy) / (2 * 520.0 ** 2))
                        e = smoothstep(-0.1, 0.25, ang) * (1.0 - smoothstep(0.8, 1.15, ang))
                        a = 0.10 * k * fade * e
                        r += a
                        g += a * 0.85
                        b += a * 0.6
            elif py < FRONT_Y:
                # butcher-block counter top
                k = (py - COUNTER_Y) / (FRONT_Y - COUNTER_Y)
                grain = 0.04 * sin(px * 0.045 + 3.0 * sin(px * 0.011))
                r = 0.80 - 0.10 * k + grain
                g = 0.57 - 0.08 * k + grain * 0.7
                b = 0.35 - 0.06 * k + grain * 0.4
                lit = 0.85 + 0.25 * winx[x]
                r *= lit
                g *= lit
                b *= lit
                if py < COUNTER_Y + 2.0:
                    r += 0.12
                    g += 0.10
                    b += 0.07
                cs = 1.0 - 0.55 * ctx[x] * cy_
                r *= cs
                g *= cs
                b *= cs
            else:
                k = (py - FRONT_Y) / (H - FRONT_Y)
                r = 0.42 - 0.16 * k
                g = 0.25 - 0.10 * k
                b = 0.18 - 0.06 * k
                if py < FRONT_Y + 6:
                    r *= 0.7
                    g *= 0.7
                    b *= 0.7
                seam = abs(py - 968.0)
                if seam < 1.5:
                    r *= 0.75
                    g *= 0.75
                    b *= 0.75
                lit = 0.85 + 0.3 * winx[x]
                r *= lit
                g *= lit
                b *= lit
            R[i] = r
            G[i] = g
            B[i] = b


def utensils():
    haze = (0.62, 0.43, 0.33)
    cop = (0.58, 0.34, 0.22)
    wood = (0.55, 0.38, 0.24)

    def hz(c):
        return mix3(c, haze, 0.35)
    capsule(700, 150, 992, 150, 5, hz((0.45, 0.30, 0.22)), 0.3, 20, 0.2)
    # ladle
    capsule(752, 156, 752, 300, 5, hz(cop), 0.5, 30, 0.2)
    sphere(752, 322, 26, 22, hz(cop), 0.6, 30, 0.3)
    # whisk
    capsule(832, 156, 832, 236, 6, hz(wood), 0.2, 20, 0.2)
    wc = hz((0.70, 0.62, 0.55))
    for rx in (6.0, 14.0, 22.0):
        def fw(x, y, rx=rx):
            dx = (x - 832.0) / rx
            dy = (y - 290.0) / 54.0
            q = sqrt(dx * dx + dy * dy)
            d = abs(q - 1.0) * rx
            if d > 2.5 or y < 240:
                return None
            a = clamp01(1.8 - d) * 0.9
            return a, wc[0], wc[1], wc[2]
        draw(832 - rx - 3, 234, 832 + rx + 3, 346, fw)
    # spatula
    capsule(910, 156, 910, 270, 5, hz(wood), 0.2, 20, 0.2)
    sc = hz((0.50, 0.34, 0.22))

    def fs(x, y):
        d, gxx, gyy = rbox_sdf(x - 910.0, y - 306.0, 19.0, 34.0, 9.0)
        if d > 1.0:
            return None
        nx, ny, nz = pillow_normal(gxx, gyy, -d, 8.0, 0.0, 0.0)
        r, g, b = shade(sc[0], sc[1], sc[2], nx, ny, nz, 0.2, 20, 0.2)
        return clamp01(0.5 - d), r, g, b
    draw(888, 270, 932, 344, fs)
    # wooden spoon
    capsule(966, 156, 966, 300, 4, hz(wood), 0.2, 20, 0.2)
    sphere(966, 322, 13, 22, hz(wood), 0.3, 20, 0.2)


# ------------------------------------------------------------------- robot
def legs():
    leg = TEAL_D
    soft_blob(515, 866, 120, 10, (0.25, 0.15, 0.10), 0.55, 'mul')
    # bent, bow-legged knees: straining under the load
    for hip, knee, ank in (((470, 792), (418, 822), (446, 850)),
                           ((548, 796), (606, 826), (582, 852))):
        capsule(hip[0], hip[1], knee[0], knee[1], 13, leg, 0.4, 30, 0.6)
        capsule(knee[0], knee[1], ank[0], ank[1], 12, leg, 0.4, 30, 0.6)
        sphere(knee[0], knee[1], 15, 15, TEAL, 0.6, 40, 0.6)
    # feet: on tiptoe, toes pressed down
    for fx, fy, ang in ((440, 858, 0.35), (590, 860, -0.35)):
        ca, sa = cos(ang), sin(ang)

        def ff(x, y, fx=fx, fy=fy, ca=ca, sa=sa):
            u, v = rot(x, y, fx, fy, ca, sa)
            d, gx_, gy_ = rbox_sdf(u, v, 30.0, 12.0, 11.0)
            if d > 1.0:
                return None
            nx, ny, nz = pillow_normal(gx_, gy_, -d, 10.0, 0.0, 0.0)
            nx, ny = unrot(nx, ny, ca, sa)
            r, g, b = shade(0.17, 0.21, 0.25, nx, ny, nz, 0.5, 40, 0.5)
            return clamp01(0.5 - d), r, g, b
        draw(fx - 36, fy - 26, fx + 36, fy + 26, ff)


def body():
    cx, cy = BODY_C
    ca, sa = BOCA, BOSA

    def fb(x, y):
        u, v = rot(x, y, cx, cy, ca, sa)
        d, gx_, gy_ = rbox_sdf(u, v, 84.0, 64.0, 38.0)
        if d > 1.0:
            return None
        nx, ny, nz = pillow_normal(gx_, gy_, -d, 34.0, u / 260.0, v / 260.0)
        nx, ny = unrot(nx, ny, ca, sa)
        r, g, b = shade(TEAL[0], TEAL[1], TEAL[2], nx, ny, nz, 0.55, 40, 0.7)
        return clamp01(0.5 - d), r, g, b
    draw(cx - 100, cy - 90, cx + 100, cy + 90, fb)


def print_sdf(u, v):
    """Flour hand-print of a round robot mitt: palm + 3 fingers + thumb."""
    d = sqrt(u * u + (v - 3.0) ** 2) - 12.0
    for fx, fy, fr in ((-10.0, -15.0, 5.0), (0.0, -19.0, 5.5),
                       (10.0, -15.0, 5.0), (-16.0, 2.0, 4.5)):
        dd = sqrt((u - fx) ** 2 + (v - fy) ** 2) - fr
        if dd < d:
            d = dd
    return d


def apron():
    cx, cy = BODY_C
    ca, sa = BOCA, BOSA
    top, bot = -44.0, 80.0

    def fa(x, y):
        u, v = rot(x, y, cx, cy, ca, sa)
        k = (v - top) / (bot - top)
        hw = 50.0 + 30.0 * clamp01(k) ** 0.8
        d = max(abs(u) - hw, top - v, v - bot)
        if d > 1.0:
            return None
        a = clamp01(0.5 - d)
        # follow body curvature + cloth folds in the skirt
        fold = 0.0
        if v > 0:
            fold = 0.22 * sin(u * 0.11 + 0.6) * clamp01(v / 50.0)
        nx = u / 150.0 + fold
        ny = v / 260.0 - 0.05
        nz = 1.0
        l = sqrt(nx * nx + ny * ny + 1.0)
        nx, ny = unrot(nx / l, ny / l, ca, sa)
        nz = 1.0 / l
        cr, cg, cb = APRON
        # waist tie band
        if abs(v - 2.0) < 4.0:
            cr, cg, cb = 0.88, 0.84, 0.78
        # pocket seam
        pd, _, _ = rbox_sdf(u - 4.0, v - 42.0, 30.0, 20.0, 6.0)
        if abs(pd) < 1.2 and v > 26.0:
            cr, cg, cb = cr * 0.80, cg * 0.78, cb * 0.75
        r, g, b = shade(cr, cg, cb, nx, ny, nz, 0.08, 10, 0.4, 1.12)
        # flour: hand prints
        fl = 0.0
        for pu, pv, pa in ((-26.0, -12.0, 0.25), (30.0, 40.0, -0.4)):
            pc, ps = cos(pa), sin(pa)
            qu = (u - pu) * pc + (v - pv) * ps
            qv = -(u - pu) * ps + (v - pv) * pc
            dd = print_sdf(qu, qv)
            if dd < 3.0:
                n = vnoise(x * 0.35, y * 0.35)
                edge = clamp01(0.6 - dd * 0.45)
                if dd < 0.0:
                    fl = max(fl, 0.75 + 0.25 * n)
                else:
                    fl = max(fl, edge * n)
                # dusty darker rim to make white-on-white read
                if 0.0 < dd < 3.0:
                    kk = 1.0 - 0.10 * (1.0 - abs(dd - 1.5) / 1.5)
                    r *= kk
                    g *= kk
                    b *= kk
        # dusted hem
        if v > bot - 22.0:
            n = vnoise(x * 0.25, y * 0.25)
            hem = smoothstep(bot - 22.0, bot - 2.0, v)
            fl = max(fl, clamp01(hem * 1.3 - 0.6 + n * 0.8))
        if fl > 0.0:
            r = r + (1.08 - r) * fl
            g = g + (1.06 - g) * fl
            b = b + (1.02 - b) * fl
        return a, r, g, b
    draw(cx - 110, cy - 60, cx + 110, cy + 100, fa)
    # neck straps
    for su in (-40.0, 40.0):
        ax, ay = unrot(su, top + 2, ca, sa)
        bx, by = unrot(su * 0.65, top - 34, ca, sa)
        capsule(cx + ax, cy + ay, cx + bx, cy + by, 5, APRON, 0.05, 10, 0.3)


def arms():
    # upper arms, elbows, forearms (hands drawn later, over the board)
    for sh, el, ha in (((432, 700), (338, 640), (330, 486)),
                       ((582, 706), (692, 640), (662, 532))):
        capsule(sh[0], sh[1], el[0], el[1], 21, TEAL, 0.5, 36, 0.7)
        capsule(el[0], el[1], ha[0], ha[1], 20, TEAL, 0.5, 36, 0.7)
        sphere(el[0], el[1], 23, 23, TEAL_D, 0.6, 40, 0.6)
        sphere(sh[0], sh[1], 24, 24, TEAL_D, 0.6, 40, 0.6)


def hands():
    def dust(x, y, r, g, b):
        n = vnoise(x * 0.3, y * 0.3)
        if n > 0.55:
            k = (n - 0.55) * 1.6
            return r + (1.05 - r) * k, g + (1.03 - g) * k, b + (1.0 - b) * k
        return r, g, b
    for hx, hy in ((330, 492), (662, 538)):
        sphere(hx, hy, 25, 23, (0.93, 0.90, 0.84), 0.3, 20, 0.5, dust)


def antenna():
    # squashed sideways under the board: bent stalk + glowing bulb
    cx, cy = HEAD_C
    pts = []
    for u, v in ((-6.0, -82.0), (-12.0, -98.0), (-46.0, -104.0)):
        ox, oy = unrot(u, v, HCA, HSA)
        pts.append((cx + ox, cy + oy))
    capsule(pts[0][0], pts[0][1], pts[1][0], pts[1][1], 4, (0.6, 0.66, 0.68), 0.6, 40, 0.5)
    capsule(pts[1][0], pts[1][1], pts[2][0], pts[2][1], 4, (0.6, 0.66, 0.68), 0.6, 40, 0.5)
    ex, ey = pts[2]
    soft_blob(ex, ey, 22, 22, (1.0, 0.62, 0.25), 0.45, 'add')
    sphere(ex, ey, 9, 9, (1.0, 0.78, 0.40), 0.8, 50, 0.3,
           lambda x, y, r, g, b: (r + 0.45, g + 0.30, b + 0.10))


def head():
    cx, cy = HEAD_C
    ca, sa = HCA, HSA
    # glow features in visor-local coordinates (visor centre = (0, 4))
    WEX, WEY = 36.0, -8.0          # wide eye
    SEX, SEY = -36.0, 0.0          # squinting eye (arc centre)
    gr, gg, gb = GLOW

    def feature(u, v):
        """Return (emissive rgb, mouth_dark_alpha) at visor-local point."""
        er = eg = eb = 0.0
        # wide eye
        dx = (u - WEX) / 18.0
        dy = (v - WEY) / 22.0
        de = (sqrt(dx * dx + dy * dy) - 1.0) * 18.0
        if de < 0:
            c = smoothstep(0.0, -10.0, de)
            a = clamp01(0.5 - de)
            er += a * (gr + (1.0 - gr) * c * 0.8)
            eg += a * (gg + (1.0 - gg) * c * 0.8)
            eb += a * (gb + (1.0 - gb) * c * 0.8)
            # catch-light
            hd = sqrt((u - WEX + 6) ** 2 + (v - WEY + 9) ** 2) - 4.5
            if hd < 0.5:
                k = clamp01(0.5 - hd)
                er += k * 0.6
                eg += k * 0.6
                eb += k * 0.6
        else:
            k = 0.55 * exp(-de / 7.0)
            er += gr * k
            eg += gg * k
            eb += gb * k
        # squint: proud upward arc  ^
        su = u - SEX
        sv = v - SEY
        rr = 17.0
        if sv < 0.0:
            ds = abs(sqrt(su * su + sv * sv) - rr) - 4.8
        else:
            ds = min(sqrt((su - rr) ** 2 + sv * sv), sqrt((su + rr) ** 2 + sv * sv)) - 4.8
        if ds < 0:
            a = clamp01(0.5 - ds)
            c = smoothstep(0.0, -3.5, ds)
            er += a * (gr + (1.0 - gr) * c * 0.6)
            eg += a * (gg + (1.0 - gg) * c * 0.6)
            eb += a * (gb + (1.0 - gb) * c * 0.6)
        else:
            k = 0.5 * exp(-ds / 6.0)
            er += gr * k
            eg += gg * k
            eb += gb * k
        # open proud smile (D shape)
        mu = u
        mv = v - 22.0
        qx = mu / 28.0
        qy = mv / 22.0
        dm = max((sqrt(qx * qx + qy * qy) - 1.0) * 22.0, -mv)
        mdark = 0.0
        if dm < 0:
            if dm > -3.5:
                a = 1.0
                er += gr * a
                eg += gg * a
                eb += gb * a
            else:
                mdark = 1.0
                # tongue
                td = sqrt((mu / 14.0) ** 2 + ((mv - 18.0) / 9.0) ** 2) - 1.0
                if td < 0:
                    er += 1.0 * 0.85
                    eg += 0.45 * 0.85
                    eb += 0.55 * 0.85
                else:
                    er += 0.05
                    eg += 0.28
                    eb += 0.32
        else:
            k = 0.45 * exp(-dm / 6.0)
            er += gr * k
            eg += gg * k
            eb += gb * k
        # blush
        for bu in (-62.0, 62.0):
            q = ((u - bu) / 16.0) ** 2 + ((v - 24.0) / 9.0) ** 2
            if q < 4.0:
                k = 0.55 * exp(-q * 1.2)
                er += 1.0 * k
                eg += 0.38 * k
                eb += 0.50 * k
        return er, eg, eb, mdark

    def fh(x, y):
        u, v = rot(x, y, cx, cy, ca, sa)
        d, gx_, gy_ = rbox_sdf(u, v, 110.0, 84.0, 50.0)
        if d > 1.0:
            # ear discs
            for eu in (-114.0, 114.0):
                qx = (u - eu) / 13.0
                qy = (v - 6.0) / 24.0
                q = qx * qx + qy * qy
                if q < 1.1:
                    a = clamp01((1.0 - sqrt(q)) * 13.0 + 0.5)
                    nz = sqrt(max(0.0, 1.0 - q))
                    nx, ny = unrot(qx, qy, ca, sa)
                    r, g, b = shade(TEAL_D[0], TEAL_D[1], TEAL_D[2], nx, ny, nz, 0.7, 40, 0.6)
                    return a, r, g, b
            return None
        a = clamp01(0.5 - d)
        nx, ny, nz = pillow_normal(gx_, gy_, -d, 40.0, u / 300.0, v / 300.0)
        nx, ny = unrot(nx, ny, ca, sa)
        # AO from the board pressing on top of the head
        ao = 1.0 - 0.35 * smoothstep(-40.0, -84.0, v)
        r, g, b = shade(TEAL[0], TEAL[1], TEAL[2], nx, ny, nz, 0.6, 40, 0.7, ao)
        # flour sprinkled on the head top
        if v < -50.0:
            n = vnoise(x * 0.28, y * 0.28)
            k = clamp01((n - 0.58) * 3.0) * smoothstep(-50.0, -75.0, v)
            r += (1.0 - r) * k
            g += (0.98 - g) * k
            b += (0.94 - b) * k
        # visor
        vu = u
        vv = v - 4.0
        dv, vgx, vgy = rbox_sdf(vu, vv, 90.0, 62.0, 40.0)
        if dv < 4.0:
            if dv > 0.0:
                k = 1.0 - 0.45 * (1.0 - dv / 4.0)  # dark gasket
                return a, r * k, g * k, b * k
            vnx, vny, vnz = pillow_normal(vgx, vgy, -dv, 30.0, vu / 220.0, vv / 220.0)
            vnx, vny = unrot(vnx, vny, ca, sa)
            t = (vv + 62.0) / 124.0
            br = 0.05 + 0.03 * t
            bg = 0.08 + 0.05 * t
            bb = 0.13 + 0.06 * t
            vr, vg, vb = shade(br, bg, bb, vnx, vny, vnz, 1.4, 70, 1.0)
            er, eg, eb, md = feature(vu, vv)
            vr += er
            vg += eg
            vb += eb
            # window reflection in the glass
            if -86.0 < vu < -40.0 and -52.0 < vv < -26.0:
                if abs(vu + 63.0) > 2.0 and abs(vv + 39.0) > 2.0:
                    e = min(vu + 86.0, -40.0 - vu, vv + 52.0, -26.0 - vv)
                    k = 0.28 * clamp01(e / 3.0)
                    vr += k
                    vg += k * 0.95
                    vb += k * 0.85
            # top sheen arc
            if vv < -30.0:
                k = 0.10 * smoothstep(-30.0, -58.0, vv) * clamp01(1.0 - abs(vu) / 80.0)
                vr += k
                vg += k
                vb += k
            ka = clamp01(0.5 - dv)
            r = r + (vr - r) * ka
            g = g + (vg - g) * ka
            b = b + (vb - b) * ka
        return a, r, g, b
    draw(cx - 150, cy - 110, cx + 150, cy + 110, fh)

    # flour paw-print smudged on the right cheek
    pu0, pv0, pa = 74.0, 26.0, 0.5
    pc, ps = cos(pa), sin(pa)

    def fp(x, y):
        u, v = rot(x, y, cx, cy, ca, sa)
        qu = (u - pu0) * pc + (v - pv0) * ps
        qv = -(u - pu0) * ps + (v - pv0) * pc
        dd = print_sdf(qu * 1.15, qv * 1.15) / 1.15
        if dd > 3.0:
            return None
        n = vnoise(x * 0.4, y * 0.4)
        if dd < 0:
            a = 0.70 + 0.25 * n
        else:
            a = clamp01(0.6 - dd * 0.4) * n
        return a, 1.0, 0.98, 0.94
    draw(cx + 20, cy - 30, cx + 120, cy + 70, fp)


def board():
    cx, cy = BC
    ca, sa = BCA, BSA

    def fb(x, y):
        u, v = rot(x, y, cx, cy, ca, sa)
        d, gx_, gy_ = rbox_sdf(u, v, BHL, BHT, 8.0)
        if d > 1.0:
            return None
        # handle hole near the left end
        hd = sqrt((u + 205.0) ** 2 + v * v) - 6.0
        if hd < 0.5:
            k = clamp01(0.5 - hd)
            a = clamp01(0.5 - d) * (1.0 - k * 0.0)
            return a, 0.18, 0.10, 0.07
        nx, ny, nz = pillow_normal(gx_, gy_, -d, 7.0, 0.0, 0.0)
        nx, ny = unrot(nx, ny, ca, sa)
        gn = vnoise(u * 0.02, v * 0.25)
        grain = 0.5 + 0.5 * sin(u * 0.09 + gn * 9.0 + v * 0.3)
        cr = 0.66 + 0.08 * grain
        cg = 0.43 + 0.05 * grain
        cb = 0.24 + 0.03 * grain
        r, g, b = shade(cr, cg, cb, nx, ny, nz, 0.25, 20, 0.5)
        # flour dust along the top edge
        if v < -6.0:
            n = vnoise(x * 0.3, y * 0.3)
            k = clamp01((n - 0.5) * 2.0) * smoothstep(-6.0, -12.0, v)
            r += (1.0 - r) * k
            g += (0.97 - g) * k
            b += (0.92 - b) * k
        return clamp01(0.5 - d), r, g, b
    draw(cx - BHL - 10, cy - 50, cx + BHL + 10, cy + 50, fb)


# -------------------------------------------------------------------- loaf
LOAF_BLOBS = [
    # cx, cy, rx, ry  (round dome, lopsided hump, slump, sagging brim, drip)
    (486.0, 330.0, 214.0, 178.0),
    (392.0, 300.0, 112.0, 118.0),
    (642.0, 432.0, 112.0, 90.0),
    (738.0, 474.0, 74.0, 60.0),
    (790.0, 560.0, 54.0, 66.0),
    (800.0, 632.0, 38.0, 38.0),
]
LOAF_K = 7.0
LOAF_BBOX = (240, 150, 880, 690)
SPIRAL_C = (478.0, 312.0)


def fbm(x, y):
    return 0.6 * vnoise(x, y) + 0.4 * vnoise(x * 2.3 + 17.0, y * 2.3 + 5.0)


def loaf():
    blobs = [(cx, cy, 1.0 / (rx * rx), 1.0 / (ry * ry)) for cx, cy, rx, ry in LOAF_BLOBS]
    K = LOAF_K
    iK = 1.0 / K
    log = math.log
    atan2 = math.atan2
    RZ = 170.0
    x0b, y0b, x1b, y1b = LOAF_BBOX
    tanb = BSA / BCA
    btop0 = BC[1] - BHT / BCA
    GOLD = (0.84, 0.53, 0.24)
    DARK = (0.40, 0.19, 0.07)
    PALE = (1.0, 0.88, 0.62)
    SP = 42.0                      # spiral groove spacing (px)
    SB = SP / (2.0 * math.pi)
    scx, scy = SPIRAL_C

    def fl(x, y):
        s = 0.0
        gx = 0.0
        gy = 0.0
        wd = 0.0
        for idx, (cx, cy, irx, iry) in enumerate(blobs):
            dx = x - cx
            dy = y - cy
            f = 1.0 - dx * dx * irx - dy * dy * iry
            if f < -3.0:
                continue
            e = exp(K * f)
            s += e
            gx -= e * 2.0 * dx * irx
            gy -= e * 2.0 * dy * iry
            if idx >= 4:
                wd += e
        if s <= 0.0:
            return None
        f = log(s) * iK
        gx /= s
        gy /= s
        gl = sqrt(gx * gx + gy * gy) + 1e-9
        sd = f / gl
        if sd < -1.0:
            return None
        a = clamp01(sd + 0.5)
        # hidden behind the board where the loaf sits on it
        bt = btop0 + (x - BC[0]) * tanb
        xl = BOARD_END_X - 4.0 - 0.25 * (y - bt)
        dc = min(y - bt - 1.0, xl - x)
        if dc > -0.5:
            a *= clamp01(0.5 - dc)
            if a <= 0.0:
                return None
        ff = f if f > 1e-4 else 1e-4
        sf = sqrt(ff)
        kz = RZ / (2.0 * sf)
        nx = -gx * kz
        ny = -gy * kz
        l = sqrt(nx * nx + ny * ny + 1.0)
        nx /= l
        ny /= l
        nz = 1.0 / l
        droop = wd / s
        up = -ny
        n1 = fbm(x * 0.03, y * 0.03)
        n2 = vnoise(x * 0.11, y * 0.11)
        bake = clamp01(0.50 + 0.32 * up + 0.5 * (n1 - 0.5) + 0.12 * (n2 - 0.5) - 0.2 * droop)
        cr, cg, cb = mix3(GOLD, DARK, bake)
        spec = 0.25
        # spiral scoring, seen in perspective on the dome; it stretches and
        # fades as the dough slumps off the board
        sx = x - scx
        sy = (y - scy) / 0.78
        rr = sqrt(sx * sx + sy * sy)
        flour_k = 0.0
        if 8.0 < rr < 165.0 and droop < 0.5:
            ph = atan2(sy, sx)
            t = (rr + 7.0 * (n1 - 0.5) - SB * ph) % SP
            o = t if t < SP * 0.5 else t - SP
            ao_ = o if o > 0 else -o
            w = 4.8 * (1.0 - smoothstep(120.0, 165.0, rr)) * (1.0 - 2.0 * droop)
            if w > 0.5:
                if ao_ < w:
                    q = ao_ / w
                    cr, cg, cb = mix3(PALE, GOLD, q * 0.55)
                    flour_k = 0.35 * (1.0 - q)
                    spec = 0.08
                elif ao_ < w + 4.5:
                    k = 1.0 - (ao_ - w) / 4.5
                    if o > 0:      # shadowed lip
                        cr *= 1.0 - 0.5 * k
                        cg *= 1.0 - 0.55 * k
                        cb *= 1.0 - 0.55 * k
                    else:          # lifted ear catches light
                        cr += (1.0 - cr) * 0.3 * k
                        cg += (0.82 - cg) * 0.3 * k
                        cb += (0.58 - cb) * 0.3 * k
        # stretch cracks on the sagging brim
        if droop > 0.25:
            c = abs(sin((x * 0.9 + y * 0.35) * 0.09 + 3.0 * n1))
            if c < 0.12:
                k = (1.0 - c / 0.12) * smoothstep(0.25, 0.6, droop)
                cr += (PALE[0] - cr) * k * 0.7
                cg += (PALE[1] - cg) * k * 0.7
                cb += (PALE[2] - cb) * k * 0.7
        ao = 1.0 - 0.45 * exp(-max(0.0, bt - y) / 14.0) * (1.0 if x < BOARD_END_X - 30 else 0.3)
        ao *= 0.88 + 0.12 * clamp01(sd / 30.0)
        r, g, b = shade(cr, cg, cb, nx, ny, nz, spec, 18.0, 0.22, ao)
        sss = (1.0 - nz) ** 2 * 0.35
        r += 0.95 * sss
        g += 0.45 * sss
        b += 0.12 * sss
        # flour dusting, heavier on top, soft-edged
        fd = clamp01((n1 + 0.55 * up - 0.70) * 2.6) * (1.0 - 0.7 * droop)
        fd = max(fd, flour_k)
        if fd > 0.0:
            fd *= 0.85 + 0.15 * n2
            lr, lg, lb = shade(1.0, 0.97, 0.92, nx, ny, nz, 0.0, 1.0, 0.2, ao)
            r += (lr - r) * fd
            g += (lg - g) * fd
            b += (lb - b) * fd
        return a, r, g, b
    draw(x0b, y0b, x1b, y1b, fl)


# ----------------------------------------------------------------- effects
def steam():
    rng = Rng(7)
    for sx, sy, ph in ((410.0, 215.0, 0.0), (500.0, 205.0, 2.0), (590.0, 230.0, 4.0)):
        for k in range(46):
            t = k / 45.0
            x = sx + 16.0 * sin(t * 7.0 + ph) * (0.4 + t)
            y = sy - t * 150.0
            a = 0.16 * sin(math.pi * t) + 0.01
            soft_blob(x, y, 9 + 9 * t, 9 + 9 * t, (1.0, 0.97, 0.92), a, 'over')
    _ = rng


def flour_cloud():
    rng = Rng(42)
    puffs = [(515, 868, 95, 34), (420, 856, 60, 34), (612, 858, 62, 34),
             (340, 866, 44, 24), (692, 866, 46, 24), (468, 834, 38, 26),
             (566, 832, 40, 26), (300, 848, 26, 18), (734, 846, 28, 18),
             (400, 822, 22, 16), (636, 820, 24, 16)]
    for cx, cy, rx, ry in puffs:
        soft_blob(cx, cy, rx, ry, FLOUR, 0.72, 'over', lit=True)
    # burst specks flying out
    for _ in range(40):
        ang = rng.r(math.pi * 1.05, math.pi * 1.95)
        dist = rng.r(110, 260)
        x = 515 + cos(ang) * dist * 1.25
        y = 860 + sin(ang) * dist * 0.22
        rad = rng.r(1.5, 4.0)
        sphere(x, y, rad, rad, FLOUR, 0.0, 1, 0.2)
    # flour pouring off the drooping tip
    for k in range(26):
        t = k / 25.0
        x = 802 + rng.r(-6, 6) * (1 + t * 3)
        y = 672 + t * 165
        rad = rng.r(1.5, 3.5)
        sphere(x, y, rad, rad, FLOUR, 0.0, 1, 0.2)
    soft_blob(806, 848, 44, 14, FLOUR, 0.4, 'over', lit=True)


def flour_snow():
    rng = Rng(1234)
    for _ in range(170):
        x = rng.r(20, 1004)
        y = rng.r(30, 840)
        rad = rng.r(1.2, 3.4)
        a = rng.r(0.35, 0.85)

        def fs(px, py, x=x, y=y, rad=rad, a=a):
            d = sqrt((px - x) ** 2 + (py - y) ** 2) - rad
            if d > 1.5:
                return None
            return a * clamp01(0.5 - d * 0.6), 1.0, 0.98, 0.94
        draw(x - rad - 3, y - rad - 3, x + rad + 3, y + rad + 3, fs)


def comic_marks():
    # sweat drop of effort
    cx, cy = HEAD_C
    sphere(cx + 128, cy - 66, 7, 10, (0.60, 0.90, 1.0), 1.0, 60, 0.4)
    # strain ticks by the right arm and wobble arcs under the droop
    col = (1.0, 0.95, 0.85)
    for (ax, ay, bx, by) in ((856, 590, 880, 580), (862, 614, 888, 614), (856, 638, 880, 648)):
        def fm(x, y, ax=ax, ay=ay, bx=bx, by=by):
            d, _, _, _ = seg_dist(x, y, ax, ay, bx, by)
            if d > 3.5:
                return None
            return clamp01(3.0 - d) * 0.8, col[0], col[1], col[2]
        draw(min(ax, bx) - 5, min(ay, by) - 5, max(ax, bx) + 5, max(ay, by) + 5, fm)


def post_and_encode(path):
    # tone map LUT on 0..2 range
    lut = bytes(int(255.0 * (v / 1023.0 * 2.0 if v / 1023.0 * 2.0 < 0.82 else
                 0.82 + 0.18 * (1.0 - exp(-(v / 1023.0 * 2.0 - 0.82) / 0.18))) + 0.5)
                for v in range(1024))
    raw = bytearray()
    cx = W * 0.5
    cy = H * 0.46
    inv = 1.0 / (0.72 * W) ** 2
    for y in range(H):
        row = y * W
        dy2 = (y + 0.5 - cy) ** 2
        line = bytearray(3 * W)
        for x in range(W):
            i = row + x
            q = ((x + 0.5 - cx) ** 2 + dy2) * inv
            vg = 1.0 - 0.42 * q * q - 0.10 * q
            k = vg * 511.5
            r = int(R[i] * k)
            g = int(G[i] * k)
            b = int(B[i] * k)
            j = 3 * x
            line[j] = lut[0 if r < 0 else (1023 if r > 1023 else r)]
            line[j + 1] = lut[0 if g < 0 else (1023 if g > 1023 else g)]
            line[j + 2] = lut[0 if b < 0 else (1023 if b > 1023 else b)]
        # Sub filter
        filt = bytearray(3 * W)
        filt[0:3] = line[0:3]
        for j in range(3, 3 * W):
            filt[j] = (line[j] - line[j - 3]) & 0xFF
        raw.append(1)
        raw += filt
    comp = zlib.compress(bytes(raw), 9)

    def chunk(t, data):
        c = struct.pack('>I', len(data)) + t + data
        return c + struct.pack('>I', zlib.crc32(t + data) & 0xFFFFFFFF)
    png = (b'\x89PNG\r\n\x1a\n' +
           chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)) +
           chunk(b'IDAT', comp) + chunk(b'IEND', b''))
    with open(path, 'wb') as fh:
        fh.write(png)
    return len(png)


def main():
    out_dir = os.environ.get('MAKEFUN_OUTPUT_DIR') or '/output'
    os.makedirs(out_dir, exist_ok=True)
    background()
    utensils()
    legs()
    body()
    apron()
    arms()
    antenna()
    head()
    board()
    hands()
    loaf()
    steam()
    comic_marks()
    flour_cloud()
    flour_snow()
    post_and_encode(os.path.join(out_dir, 'entry.png'))


if __name__ == '__main__':
    main()
