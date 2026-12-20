"""VFX-текстуры P1 (белые/серые, цвет и HDR — в шейдере, docs/VFX.md). Всё кодом, seed фиксирован.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/vfx_p1.py

raw/fx/
  fx_lightning.png       1024², 4 молнии 256×1024 (столбцы), сверху вниз, с ветвями; ядро 1.0, ореол ~0.35
  fx_electric_arc.png    512², 4 дуги 512×128 (строки), слева направо, концы в u = 0 и u = 1
  fx_snowflake.png       512², 2×2: кристалл, звезда, мягкая точка, россыпь
  fx_leaf_falling.png    1024², 4×4 листья (дуб, овал, клён, берёза × 4), светлый серый под tint
                         vegetation_tints; A — вырез. Свет в превью/игре — как у листвы (lit, не additive)
  fx_godray.png          256×1024, луч: яркий верх, гаснет вниз, волокна вдоль
  fx_circle_portal.png   1024², рунический круг портала/спавна (rune_gold — только маркеры)
  fx_vortex.png          512², спираль-воронка с 4 рукавами: вращение спрайта (spin) без шва
  fx_beam.png            512×128, тайлится по U: волокна энергии, яркая середина
  fx_beam_core.png       256×64, тайлится по U: плотное ядро луча
  fx_ghost_trail.png     512×128, тайлится по U: рваные полупрозрачные клочья (лента призрака)
  fx_ooze_drip.png       512², флипбук 4×4: капля набухает (0–7), отрывается и падает (8–11), шлепок (12–15);
                         R — тон с бликом, A — покрытие (shader alpha: тёмная жижа, не additive)
"""
import math
import os
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import img  # noqa: E402
import style  # noqa: E402

OUT = os.path.join(style._ROOT, "raw", "fx")


def save(name, a, alpha=None):
    a = np.clip(a, 0, 1)
    al = a if alpha is None else np.clip(alpha, 0, 1)
    img.write_png(os.path.join(OUT, name + ".png"), np.stack([a, a, a, al], -1), srgb=False)


def polar(n):
    v, u = img.grid(n)
    x, y = u - 0.5, v - 0.5
    return x, y, np.sqrt(x * x + y * y), np.arctan2(y, x)


# --- молнии и дуги ---------------------------------------------------------------

def zigzag(rng, p0, p1, rough, levels):
    """Срединное смещение: ломаная от p0 к p1 (координаты в пикселях)."""
    pts = [np.array(p0, float), np.array(p1, float)]
    amp = rough * np.linalg.norm(pts[1] - pts[0])
    for _ in range(levels):
        new = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            d = b - a
            nrm = np.array([-d[1], d[0]]) / max(np.linalg.norm(d), 1e-6)
            new += [(a + b) / 2 + nrm * rng.normal(0, amp), b]
        pts = new
        amp *= 0.52
    return pts


def draw_poly(canvas, pts, width, glow, k=1.0):
    """Ломаная: ядро шириной width (пиксели) + ореол glow; только в рамке каждого отрезка."""
    h, w = canvas.shape
    for a, b in zip(pts, pts[1:]):
        x0, x1 = int(max(min(a[0], b[0]) - glow * 3, 0)), int(min(max(a[0], b[0]) + glow * 3 + 1, w))
        y0, y1 = int(max(min(a[1], b[1]) - glow * 3, 0)), int(min(max(a[1], b[1]) + glow * 3 + 1, h))
        if x1 <= x0 or y1 <= y0:
            continue
        ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32) + 0.5
        d = img.sd_segment(ys, xs, a, b)
        val = (np.clip(1 - (d - width * 0.5), 0, 1) + 0.35 * np.exp(-(d / glow) ** 2)) * k
        canvas[y0:y1, x0:x1] = np.maximum(canvas[y0:y1, x0:x1], val)


def bolt(h, w, p0, p1, rng, rough, levels, width, glow, branches):
    c = np.zeros((h, w), np.float32)
    main = zigzag(rng, p0, p1, rough, levels)
    draw_poly(c, main, width, glow)
    for _ in range(branches):
        i = int(rng.integers(len(main) // 8, len(main) * 3 // 4))
        a = main[i]
        d = np.array(p1, float) - np.array(p0, float)
        ln = np.linalg.norm(d) * rng.uniform(0.12, 0.3)
        ang = math.atan2(d[1], d[0]) + rng.choice([-1, 1]) * rng.uniform(0.4, 0.9)
        b = a + ln * np.array([math.cos(ang), math.sin(ang)])
        br = zigzag(rng, a, b, rough, levels - 2)
        draw_poly(c, br, width * 0.55, glow * 0.6, 0.75)
    return np.clip(c, 0, 1)


def lightning():
    rng = np.random.default_rng(901)
    cols = []
    for i in range(4):
        x0 = 128 + rng.uniform(-30, 30)
        x1 = 128 + rng.uniform(-50, 50)
        cols.append(bolt(1024, 256, (x0, 1010), (x1, 14), rng, 0.09, 7, 3.0 - i * 0.3, 10, 3 + i))
    save("fx_lightning", np.concatenate(cols, 1))


def electric_arc():
    rng = np.random.default_rng(911)
    rows = []
    for i in range(4):
        rows.append(bolt(128, 512, (4, 64 + rng.uniform(-10, 10)), (508, 64 + rng.uniform(-10, 10)), rng,
                         0.06 + 0.01 * i, 6, 2.2, 6, 1 + i % 2))
    save("fx_electric_arc", np.concatenate(rows[::-1], 0))       # строка 0 картинки — низ


# --- снег и листья ---------------------------------------------------------------

def snowflake():
    n = 256
    x, y, r, th = polar(n)
    rr = r / 0.5
    # 0: кристалл — 6 лучей с боковыми веточками
    arm = np.zeros_like(r)
    for k in range(6):
        a = k * math.pi / 3
        ca, sa = math.cos(a), math.sin(a)
        along = x * ca + y * sa
        across = -x * sa + y * ca
        arm = np.maximum(arm, img.stroke(np.abs(across), 0.022, 0.01) * (along > 0) * (along < 0.42))
        for t in (0.16, 0.28):
            for s in (-1, 1):
                b = math.radians(60) * s
                bx, by = math.cos(a + b), math.sin(a + b)
                px, py = x - ca * t, y - sa * t
                al = px * bx + py * by
                ac = -px * by + py * bx
                arm = np.maximum(arm, img.stroke(np.abs(ac), 0.016, 0.008) * (al > 0) * (al < 0.11 - t * 0.15))
    t0 = np.clip(arm + np.exp(-(rr / 0.15) ** 2) * 0.6, 0, 1)
    # 1: звезда
    t1 = np.clip(np.exp(-(rr / 0.12) ** 2) + (np.abs(np.cos(3 * th)) ** 24) * np.exp(-(rr / 0.6) ** 2) * 0.9, 0, 1)
    # 2: мягкая точка (размытая снежинка вблизи камеры)
    t2 = np.exp(-(rr / 0.45) ** 2)
    # 3: россыпь мелких точек
    rng = np.random.default_rng(921)
    t3 = np.zeros_like(r)
    for _ in range(7):
        cx, cy, s = rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0.03, 0.07)
        t3 = np.maximum(t3, np.exp(-(((x - cx) ** 2 + (y - cy) ** 2) / s ** 2)))
    tiles = [t0, t1, t2, t3]
    rgba = [np.stack([t, t, t, t], -1) for t in tiles]
    img.write_png(os.path.join(OUT, "fx_snowflake.png"), img.atlas(rgba, 2), srgb=False)


def leaf_tile(n, kind, rng):
    v, u = img.grid(n)
    x, y = (u - 0.5) * 2, (v - 0.5) * 2              # лист вдоль y, черешок внизу
    ang = rng.uniform(-0.5, 0.5)
    ca, sa = math.cos(ang), math.sin(ang)
    x, y = x * ca - y * sa, x * sa + y * ca
    t = np.clip((y + 0.8) / 1.6, 0, 1)                # 0 у черешка, 1 у кончика
    if kind == 0:                                     # дуб: лопасти
        half = 0.42 * np.sin(math.pi * t) ** 0.8 * (0.75 + 0.25 * np.cos(t * 6 * math.pi))
    elif kind == 1:                                   # овал
        half = 0.4 * np.sin(math.pi * t) ** 0.7
    elif kind == 2:                                   # клён: 5 зубцов по углу
        r = np.sqrt(x ** 2 + (y + 0.25) ** 2)
        th = np.arctan2(x, y + 0.25)
        lim = 0.72 * (0.55 + 0.45 * np.abs(np.cos(th * 2.5)) ** 0.6) * (np.abs(th) < 2.4)
        half = None
        body = img.smoothstep(0.02, -0.02, r - lim)
    else:                                             # берёза: сердцевидный, зубчатый край
        half = 0.38 * np.sin(math.pi * t ** 0.8) ** 0.9 * (1 + 0.05 * np.sin(t * 60))
    if half is not None:
        body = img.smoothstep(0.02, -0.02, np.abs(x) - half) * (y > -0.8) * (y < 0.8)
    stem = img.stroke(np.abs(x), 0.03, 0.01) * (y > -0.95) * (y < -0.6)
    a = np.clip(body + stem, 0, 1)
    vein = img.stroke(np.abs(x), 0.025, 0.012) * (y > -0.8) * (y < 0.75)
    for k in range(5):
        y0 = -0.5 + k * 0.28
        side = img.stroke(np.abs((y - y0) - np.abs(x) * 0.7), 0.018, 0.01) * (np.abs(x) < 0.4)
        vein = np.maximum(vein, side * 0.7)
    tone = 0.74 + 0.08 * (img.fbm(n, beta=2.0, kmin=3, seed=int(rng.integers(1 << 20))) - 0.5) - 0.1 * vein
    tone = tone - 0.06 * np.abs(x)                     # к краю чуть темнее (без запечённого света)
    return np.stack([tone, tone, tone, (a > 0.5).astype(np.float32)], -1)


def leaf_falling():
    rng = np.random.default_rng(931)
    tiles = [leaf_tile(256, k % 4, rng) for k in range(16)]
    img.write_png(os.path.join(OUT, "fx_leaf_falling.png"), img.atlas(tiles, 4), srgb=False)


# --- лучи, круги, воронка --------------------------------------------------------------

def godray():
    h, w = 1024, 256
    v, u = img.grid(h, w)
    across = np.exp(-((u - 0.5) / 0.22) ** 2)
    streak = img.fbm(h, w, beta=2.0, kmin=2, seed=941, aniso=(0.06, 1.0))
    along = img.smoothstep(0.0, 0.35, v) * (1 - img.smoothstep(0.9, 1.0, v)) * (0.35 + 0.65 * v)
    a = np.clip(across * (0.45 + 0.75 * streak) * along, 0, 1) * 0.8
    save("fx_godray", a)


def glyph(rng, size):
    """Руна: 3–4 штриха по точкам сетки 3×3 (координаты в долях клетки)."""
    pts = [(i / 2 - 0.5, j / 2 - 0.5) for i in range(3) for j in range(3)]
    segs = []
    cur = pts[int(rng.integers(9))]
    for _ in range(int(rng.integers(3, 5))):
        nxt = pts[int(rng.integers(9))]
        if nxt != cur:
            segs.append((cur, nxt))
        cur = nxt
    return [((a[0] * size, a[1] * size * 1.4), (b[0] * size, b[1] * size * 1.4)) for a, b in segs]


def circle_portal():
    n = 1024
    x, y, r, th = polar(n)
    rr = r / 0.5
    a = np.zeros_like(r)
    for rad, wd, k in ((0.97, 0.008, 1.0), (0.9, 0.004, 0.8), (0.72, 0.006, 0.9), (0.66, 0.003, 0.7),
                       (0.36, 0.005, 0.8)):
        a = np.maximum(a, img.stroke(np.abs(rr - rad), wd * 2, 0.004) * k)
    ticks = (np.abs(np.sin(th * 36)) > 0.96) * (rr > 0.9) * (rr < 0.97)
    a = np.maximum(a, ticks * 0.7)
    rng = np.random.default_rng(951)
    nglyph = 16
    for i in range(nglyph):                            # руны по кольцу 0.72–0.9
        ang = 2 * math.pi * i / nglyph
        cx, cy = 0.81 * 0.5 * math.cos(ang), 0.81 * 0.5 * math.sin(ang)
        ca, sa = math.cos(ang - math.pi / 2), math.sin(ang - math.pi / 2)
        for (p, q) in glyph(rng, 0.045):
            pa = (cx + p[0] * ca - p[1] * sa, cy + p[0] * sa + p[1] * ca)
            qa = (cx + q[0] * ca - q[1] * sa, cy + q[0] * sa + q[1] * ca)
            d = img.sd_segment(y, x, pa, qa)
            a = np.maximum(a, img.stroke(d, 0.006, 0.0025))
    # внутренняя звезда (гексаграмма) и мягкое свечение центра
    for k in range(6):
        a0, a1 = k * math.pi / 3, (k + 2) * math.pi / 3
        p = (0.33 * math.cos(a0), 0.33 * math.sin(a0))
        q = (0.33 * math.cos(a1), 0.33 * math.sin(a1))
        a = np.maximum(a, img.stroke(img.sd_segment(y, x, p, q), 0.005, 0.003) * 0.85)
    a = np.maximum(a, np.exp(-(rr / 0.3) ** 2) * 0.25)
    save("fx_circle_portal", a * (rr < 1.0))


def vortex():
    n = 512
    x, y, r, th = polar(n)
    rr = r / 0.5
    arms = 4
    spiral = np.cos(arms * th + 9.0 * np.log(rr + 0.05))
    a = img.smoothstep(0.2, 0.95, spiral * 0.5 + 0.5)
    nz = img.fbm(n, beta=2.2, kmin=3, seed=961)
    a = a * (0.6 + 0.6 * nz) * img.smoothstep(1.0, 0.7, rr) * img.smoothstep(0.02, 0.18, rr)
    a = np.clip(a + np.exp(-(rr / 0.12) ** 2) * 0.6, 0, 1)
    save("fx_vortex", a)


def beam():
    h, w = 128, 512
    v, u = img.grid(h, w)
    f1 = img.fbm(h, w, beta=2.0, kmin=2, seed=971, aniso=(1.0, 0.15))
    f2 = img.fbm(h, w, beta=1.6, kmin=4, seed=972, aniso=(1.0, 0.3))
    across = np.exp(-((v - 0.5) / 0.2) ** 2)
    core = np.exp(-((v - 0.5) / 0.05) ** 2)
    a = np.clip(across * (0.35 + 0.8 * f1 * f2 * 1.6) + core * 0.6, 0, 1) * img.smoothstep(0.0, 0.12, 0.5 - np.abs(v - 0.5))
    save("fx_beam", a)
    h, w = 64, 256
    v, u = img.grid(h, w)
    f = img.fbm(h, w, beta=1.8, kmin=3, seed=973, aniso=(1.0, 0.2))
    a = np.exp(-((v - 0.5) / 0.12) ** 2) * (0.85 + 0.15 * f)
    save("fx_beam_core", np.clip(a * 1.1, 0, 1))


def ghost_trail():
    h, w = 128, 512
    v, u = img.grid(h, w)
    f1 = img.fbm(h, w, beta=2.4, kmin=2, seed=981, aniso=(1.0, 0.2))
    f2 = img.fbm(h, w, beta=2.0, kmin=3, seed=982, aniso=(1.0, 0.5))
    across = np.exp(-((v - 0.5 + (f2 - 0.5) * 0.3) / 0.26) ** 2)
    a = np.clip((f1 - 0.35) * 2.2, 0, 1) * across * img.smoothstep(0.0, 0.15, 0.5 - np.abs(v - 0.5))
    save("fx_ghost_trail", a * 0.85)


def ooze_drip():
    n = 128
    frames = []
    v, u = img.grid(n)
    x, y = (u - 0.5), v                                # y: 0 низ, 1 верх кадра
    for f in range(16):
        if f < 8:                                      # набухает под потолком (верх кадра)
            t = (f + 1) / 8
            neck = 0.065 + 0.03 * t                       # thicker and bigger than v1: read at game scale
            ln = 0.15 + 0.35 * t
            cy = 1 - ln
            rad = 0.08 + 0.1 * t
            drop = np.sqrt(x ** 2 + ((y - cy) / 1.1) ** 2) - rad
            # перешеек сужается к капле; гладкое объединение — капля «вытекает», а не висит на палке
            stalk = np.abs(x) - neck * (0.25 + 0.75 * img.smoothstep(cy, 1.0, y) ** 0.7)
            stalk = np.where(y > cy, stalk, 1.0)
            k = 0.05
            hh = np.clip(0.5 + 0.5 * (stalk - drop) / k, 0, 1)
            d = stalk * (1 - hh) + drop * hh - k * hh * (1 - hh)
            hl = np.exp(-(((x + rad * 0.35) ** 2 + (y - cy - rad * 0.35) ** 2) / (rad * 0.25) ** 2))
        elif f < 12:                                   # капля падает (вытянутая)
            t = (f - 8) / 4
            cy = 0.62 - 0.4 * t
            rad = 0.11
            d = np.sqrt(x ** 2 + ((y - cy) / (1.3 + 0.3 * t)) ** 2) - rad
            d = np.minimum(d, np.where(y > cy, np.abs(x) - 0.02 * (1 - (y - cy) / 0.3), 1.0) + (y > cy + 0.3))
            hl = np.exp(-(((x + 0.03) ** 2 + (y - cy - 0.03) ** 2) / 0.02 ** 2))
        else:                                          # шлепок: лужица и брызги
            t = (f - 12 + 1) / 4
            d = np.sqrt((x / (0.24 + 0.18 * t)) ** 2 + ((y - 0.08) / 0.065) ** 2) - 1   # ≤ 0.42: stays inside the frame
            d = d * 0.05
            rng = np.random.default_rng(990 + f)
            for _ in range(6):
                bx = rng.uniform(-0.3, 0.3) * (0.5 + t)
                by = 0.1 + rng.uniform(0.05, 0.3) * (1 - t) * (t * 3)
                d = np.minimum(d, np.sqrt((x - bx) ** 2 + (y - by) ** 2) - 0.018 * (1.2 - t))
            hl = np.exp(-(((x + 0.06) ** 2 + (y - 0.1) ** 2) / 0.03 ** 2)) * (1 - t)
        a = img.smoothstep(0.006, -0.006, d)
        tone = np.clip(0.72 + 0.28 * hl, 0, 1) * a + 0.0      # was 0.55: the drip read as a black hole
        frames.append(np.stack([tone, tone, tone, a], -1))
    img.write_png(os.path.join(OUT, "fx_ooze_drip.png"), img.atlas(frames, 4), srgb=False)


def main():
    os.makedirs(OUT, exist_ok=True)
    lightning()
    electric_arc()
    snowflake()
    leaf_falling()
    godray()
    circle_portal()
    vortex()
    beam()
    ghost_trail()
    ooze_drip()


main()
