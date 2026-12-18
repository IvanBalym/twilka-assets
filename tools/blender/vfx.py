"""VFX-текстуры: белые/серые с альфой, цвет — в шейдере (style.json → emissive.palette).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/vfx.py

raw/fx/ (флипбуки: кадр 0 — левый верхний, по строкам):
  fx_rain_streak.png        64×256   капля-штрих
  fx_rain_splash.png        512²     4×4  корона брызг от капли
  fx_fog_noise.png          512²     тайлящийся шум для слоёв тумана (RGB = A = плотность)
  fx_smoke_soft.png         1024²    8×8  мягкий клуб дыма/пара, зациклен по форме
  fx_glow_dot.png           64²      мягкая точка
  fx_firefly.png            64²      светлячок: ядро + ореол + слабые лучи
  fx_circle_cast.png        1024²    круг под кастующим: кольца, пояс рун, гексаграмма
  fx_circle_target.png      1024²    кольцо цели (рефы): пояс рун, 4 шипа-ромба, засечки
  fx_slash_arc_01.png       1024×512 дуга удара (серп) — U вдоль дуги, для трейла/меша-дуги
  fx_slash_arc_02.png       1024×512 широкая дуга с рваным краем и «волокнами»
  fx_impact_flash.png       1024²    4×4  вспышка удара: ядро, лучи, кольцо
  fx_spark.png              128²     искра-звёздочка
  fx_dissolve_noise.png     512²     тайлящийся шум растворения (порог в шейдере)
  fx_rune_marker.png        1024²    2×2  руны в круге (осенний реф), по 512² — P1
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
    """a — яркость (H, W); alpha — альфа (по умолчанию = яркость)."""
    a = np.clip(a, 0, 1)
    al = a if alpha is None else np.clip(alpha, 0, 1)
    img.write_png(os.path.join(OUT, name + ".png"), np.stack([a, a, a, al], -1), srgb=False)


def glow(d, width, soft, halo=0.0, halo_r=0.05):
    """Линия по SDF + ореол."""
    core = img.stroke(d, width, soft)
    return np.clip(core + halo * np.exp(-(d / halo_r) ** 2), 0, 1)


def polar(n):
    v, u = img.grid(n)
    x, y = u - 0.5, v - 0.5
    return x, y, np.sqrt(x * x + y * y), np.arctan2(y, x)


# --- глифы рун: ломаные в единичном квадрате [-1, 1] ------------------------------------------
GLYPHS = [
    [[(0, -1), (0, 1)], [(0, 0.45), (0.6, 0.95)], [(0, 0.1), (-0.6, 0.6)]],            # ᛉ-подобная
    [[(-0.6, -1), (0, 1), (0.6, -1)], [(-0.75, -0.2), (0.75, -0.2)], [(0.2, -0.65), (0.75, 0.1)]],  # «А с крестом»
    [[(0, -1), (0, 0.35)], [(-0.35, 0.65), (0, 1), (0.35, 0.65), (0, 0.3), (-0.35, 0.65)]],  # «замочная скважина»
    [[(-0.5, -1), (-0.5, 1), (0.5, 0.3), (-0.5, -0.1)], [(0.5, -1), (0.5, 0.0)]],      # ᚱ-подобная
    [[(-0.6, 1), (0.6, -1)], [(0.6, 1), (-0.6, -1)], [(-0.6, 0), (0.6, 0)]],           # звезда
    [[(0, -1), (0, 1)], [(-0.6, 1), (0, 0.4), (0.6, 1)]],                               # ᛘ-подобная
    [[(-0.5, -1), (-0.5, 1)], [(-0.5, 1), (0.5, 0.4), (-0.5, -0.2)], [(-0.5, -0.2), (0.5, -1)]],
    [[(0.5, 1), (-0.5, 0.3), (0.5, -0.3), (-0.5, -1)]],                                 # зигзаг
]


def glyph_sdf(x, y, g, cx, cy, size, ang=0.0):
    """Расстояние до глифа g, поставленного в (cx, cy) размером size, повёрнутого на ang."""
    ca, sa = math.cos(ang), math.sin(ang)
    d = np.full(x.shape, 9.0, np.float32)
    for line in g:
        pts = [(cx + (px * ca - py * sa) * size, cy + (px * sa + py * ca) * size) for px, py in line]
        for a, b in zip(pts, pts[1:]):
            d = np.minimum(d, img.sd_segment(y, x, a, b))
    return d


# --- погода ----------------------------------------------------------------------

def rain_streak():
    h, w = 256, 64
    v, u = img.grid(h, w)
    across = np.exp(-((u - 0.5) / 0.09) ** 2)
    along = img.smoothstep(0.0, 0.85, v) * img.smoothstep(1.0, 0.92, v)   # хвост сверху тоньше
    a = across * along ** 1.5
    save("fx_rain_streak", 0.8 + 0.2 * a, a * 0.9)


def rain_splash():
    n, frames = 128, 16
    rng = np.random.default_rng(7)
    v, u = img.grid(n)
    drops = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.5, 1.0)) for _ in range(10)]
    out = []
    for f in range(frames):
        t = (f + 0.5) / frames
        # кольцо на поверхности (вид под углом: эллипс) + капли короны
        rr = np.sqrt(((u - 0.5) / 1.0) ** 2 + ((v - 0.25) / 0.38) ** 2)
        R = 0.05 + 0.4 * t ** 0.7
        a = np.exp(-((rr - R) / 0.025) ** 2) * (1 - t) ** 1.2
        for ang, sp in drops:
            x = 0.5 + math.cos(ang) * sp * 0.32 * t
            y = 0.25 + math.sin(ang) * sp * 0.12 * t + 1.6 * sp * t * (0.55 - t) * 0.9
            if t < 0.85 and y > 0.05:
                a = np.maximum(a, img.stroke(np.sqrt((u - x) ** 2 + (v - y) ** 2), 0.03 * (1 - t), 0.012) * (1 - t))
        out.append(np.stack([np.ones_like(a) * 0.95] * 3 + [np.clip(a, 0, 1)], -1))
    img.write_png(os.path.join(OUT, "fx_rain_splash.png"), img.atlas(out, 4), srgb=False)


def fog_noise():
    n = img.fbm(512, beta=3.4, kmin=1, seed=301)                 # крупные мягкие клубы
    d = img.fbm(512, beta=2.6, kmin=4, kmax=40, seed=302)        # детали без зерна
    a = np.clip(img.smoothstep(0.3, 0.85, n * 0.85 + d * 0.25), 0, 1)
    save("fx_fog_noise", a)


def smoke_soft():
    n, frames = 128, 64
    noise = img.fbm_loop(n, frames, beta=2.8, kmin=2, seed=311, speed=(1, 2))
    fine = img.fbm_loop(n, frames, beta=2.4, kmin=4, kmax=24, seed=312, speed=(1, 3))
    _, _, r, _ = polar(n)
    out = []
    for f in range(frames):
        t = (f + 0.5) / frames
        R = 0.22 + 0.2 * t                                # клуб растёт
        body = 1 - img.smoothstep(R * 0.35, R, r + (noise[f] - 0.5) * 0.22)
        dens = body * (0.6 + 0.4 * fine[f]) * (1 - t) ** 0.8 * img.smoothstep(0.0, 0.12, t)
        dens = img.blur_wrap(dens, 2)
        g = 0.75 + 0.25 * fine[f]                         # серый объём, свет даёт шейдер
        out.append(np.stack([g, g, g, np.clip(dens, 0, 1)], -1))
    img.write_png(os.path.join(OUT, "fx_smoke_soft.png"), img.atlas(out, 8), srgb=False)


def glow_dot():
    _, _, r, th = polar(64)
    save("fx_glow_dot", np.exp(-(r / 0.16) ** 2))
    core = np.exp(-(r / 0.05) ** 2)
    halo = np.exp(-(r / 0.22) ** 2) * 0.45
    rays = np.exp(-(r / 0.3) ** 2) * (np.abs(np.cos(th * 2)) ** 40) * 0.35
    save("fx_firefly", np.clip(core + halo + rays, 0, 1))


# --- круги ------------------------------------------------------------------------

def rune_band(x, y, r0, r1, count, seed, rot=0.0):
    """Пояс рун между радиусами r0..r1: глифы по окружности, повернуты «низом» к центру."""
    rng = np.random.default_rng(seed)
    rm = (r0 + r1) / 2
    size = (r1 - r0) * 0.36
    d = np.full(x.shape, 9.0, np.float32)
    for k in range(count):
        a = rot + 2 * math.pi * k / count
        g = GLYPHS[int(rng.integers(len(GLYPHS)))]
        cx, cy = rm * math.cos(a), rm * math.sin(a)
        # окно вокруг глифа — считаем только рядом (ускорение)
        d = np.minimum(d, glyph_sdf(x, y, g, cx, cy, size, a - math.pi / 2))
    return d


def circle_cast():
    n = 1024
    x, y, r, th = polar(n)
    px = 1.0 / n
    d = np.abs(r - 0.47)
    d = np.minimum(d, np.abs(r - 0.445))
    d = np.minimum(d, np.abs(r - 0.33))
    d = np.minimum(d, np.abs(r - 0.31))
    d = np.minimum(d, np.abs(r - 0.1))
    runes = rune_band(x, y, 0.335, 0.44, 16, 401)
    # гексаграмма, вписанная в r = 0.31
    hexa = np.full(x.shape, 9.0, np.float32)
    for k0 in (0, 1):
        pts = [(0.31 * math.cos(math.pi / 2 + k0 * math.pi / 3 + 2 * math.pi * k / 3),
                0.31 * math.sin(math.pi / 2 + k0 * math.pi / 3 + 2 * math.pi * k / 3)) for k in range(4)]
        for a, b in zip(pts, pts[1:]):
            hexa = np.minimum(hexa, img.sd_segment(y, x, a, b))
    # засечки по внешнему поясу
    ticks = np.where((r > 0.448) & (r < 0.467) & (np.abs(np.sin(th * 36)) < 0.08), 0.0, 9.0)
    lines = glow(np.minimum(d, ticks), 3 * px, 1.5 * px, 0.35, 0.006)
    lines = np.maximum(lines, glow(runes, 3.5 * px, 1.5 * px, 0.4, 0.006))
    lines = np.maximum(lines, glow(hexa, 2.5 * px, 1.5 * px, 0.25, 0.006) * 0.85)
    inner = np.exp(-(r / 0.3) ** 2) * 0.12 * (r < 0.31)          # лёгкая заливка — «магическая лужица»
    a = np.clip(lines + inner, 0, 1) * (r < 0.5)
    save("fx_circle_cast", a)


def circle_target():
    n = 1024
    x, y, r, th = polar(n)
    px = 1.0 / n
    band = (r > 0.34) & (r < 0.43)
    fill = band * 0.22
    d = np.minimum(np.abs(r - 0.43), np.abs(r - 0.34))
    d = np.minimum(d, np.abs(r - 0.455))
    runes = rune_band(x, y, 0.345, 0.425, 20, 411, rot=math.pi / 20)
    # 4 шипа-ромба наружу (С, В, Ю, З) + короткие внутрь
    spikes = np.full(x.shape, 9.0, np.float32)
    for k in range(4):
        a = k * math.pi / 2
        ca, sa = math.cos(a), math.sin(a)
        for r0, r1, w in ((0.43, 0.5, 0.022), (0.27, 0.34, 0.016)):
            rm = (r0 + r1) / 2
            pts = [(r0 * ca, r0 * sa), (rm * ca - w * sa, rm * sa + w * ca), (r1 * ca, r1 * sa),
                   (rm * ca + w * sa, rm * sa - w * ca), (r0 * ca, r0 * sa)]
            for p0, p1 in zip(pts, pts[1:]):
                spikes = np.minimum(spikes, img.sd_segment(y, x, p0, p1))
    # маленькие ромбы-разделители в поясе на диагоналях
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        cx, cy = 0.385 * math.cos(a), 0.385 * math.sin(a)
        spikes = np.minimum(spikes, np.abs(np.abs(x - cx) + np.abs(y - cy) - 0.022))
    lines = glow(d, 4 * px, 1.5 * px, 0.35, 0.007)
    lines = np.maximum(lines, glow(runes, 4 * px, 1.5 * px, 0.3, 0.006))
    lines = np.maximum(lines, glow(spikes, 3.5 * px, 1.5 * px, 0.35, 0.007))
    a = np.clip(lines + fill, 0, 1) * (r < 0.5)
    save("fx_circle_target", a)


def rune_marker():
    n = 512
    x, y, r, th = polar(n)
    px = 1.0 / n
    out = []
    for k, g in enumerate((GLYPHS[1], GLYPHS[2], GLYPHS[0], GLYPHS[3])):
        d = np.abs(r - 0.4)
        # кольцо с разрывами и точками (как на осеннем рефе)
        gap = (np.abs(np.sin(th * 2 + k)) < 0.18)
        d = np.where(gap, 9.0, d)
        dots = np.full(x.shape, 9.0, np.float32)
        for j in range(4):
            a = j * math.pi / 2 + k + math.pi / 4
            dots = np.minimum(dots, np.sqrt((x - 0.44 * math.cos(a)) ** 2 + (y - 0.44 * math.sin(a)) ** 2) - 0.008)
        gd = glyph_sdf(x, y, g, 0.0, 0.0, 0.22)
        a = np.maximum(glow(d, 6 * px, 2 * px, 0.4, 0.012), glow(np.maximum(dots, 0), 4 * px, 2 * px, 0.3, 0.01))
        a = np.maximum(a, glow(gd, 12 * px, 3 * px, 0.45, 0.02))
        out.append(np.stack([np.clip(a, 0, 1)] * 4, -1))
    img.write_png(os.path.join(OUT, "fx_rune_marker.png"), img.atlas(out, 2), srgb=False)


# --- бой ---------------------------------------------------------------------------

def slash_arc(name, ragged, seed):
    """Дуга-серп в развёртке: U — вдоль дуги (0 начало, 1 конец), V — поперёк (0 внутр., 1 внешн.).
    Это текстура для меша-дуги/трейла: шейдер скроллит/обрезает по U."""
    h, w = 512, 1024
    v, u = img.grid(h, w)
    rng = np.random.default_rng(seed)
    # профиль толщины: тонко в начале, толще к 2/3, острый конец
    thick = np.sin(np.clip(u, 0, 1) ** 0.8 * math.pi) ** 0.7
    edge = 0.92 - 0.0 * u                              # внешний край ярче и резче
    inner = edge - (0.12 + 0.3 * (1 + ragged)) * thick   # серп: толщина ≤ 0.4–0.55 по V
    n = img.fbm(h, w, beta=2.6, kmin=2, kmax=60, seed=seed, aniso=(0.15, 1.0)) - 0.5  # волокна вдоль U
    inner_n = inner + n * ragged * 0.6
    body = img.smoothstep(inner_n, inner_n + 0.12, v) * (1 - img.smoothstep(edge - 0.01, edge + 0.02, v))
    core = np.exp(-((v - (edge - 0.03)) / 0.025) ** 2) * thick
    a = np.clip(body * (0.15 + 0.85 * img.smoothstep(inner, edge, v) ** 1.5) + core, 0, 1)
    a *= img.smoothstep(0.0, 0.08, u) * (1 - img.smoothstep(0.9, 1.0, u)) ** 0.5
    if ragged > 0.3:
        streaks = img.smoothstep(0.55, 0.8, img.fbm(h, w, beta=2.4, kmin=4, kmax=30, seed=seed + 1, aniso=(0.08, 1.0)))
        a = np.clip(a + streaks * body * 0.25 - (1 - streaks) * body * 0.12, 0, 1)
    save(name, 0.85 + 0.15 * a, a)


def impact_flash():
    n, frames = 256, 16
    x, y, r, th = polar(n)
    rng = np.random.default_rng(501)
    rays = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.6, 1.0), rng.uniform(0.008, 0.02)) for _ in range(14)]
    out = []
    for f in range(frames):
        t = (f + 0.5) / frames
        core = np.exp(-(r / (0.06 + 0.12 * t)) ** 2) * (1 - t) ** 2
        ring = np.exp(-((r - 0.08 - 0.36 * t ** 0.6) / (0.012 + 0.02 * t)) ** 2) * (1 - t) ** 1.5
        a = core + ring * 0.8
        for ang, ln, wd in rays:
            r1 = (0.12 + 0.36 * ln) * min(1, t * 3)
            r0 = r1 * min(1, t * 1.4) * 0.7
            p0 = (0.5 * 0 + r0 * math.cos(ang), r0 * math.sin(ang))
            p1 = (r1 * math.cos(ang), r1 * math.sin(ang))
            d = img.sd_segment(y, x, p0, p1)
            a = np.maximum(a, img.stroke(d, wd * 2 * (1 - t), 0.004) * (1 - t) ** 1.2)
        a = np.clip(a, 0, 1)
        out.append(np.stack([a, a, a, a], -1))
    img.write_png(os.path.join(OUT, "fx_impact_flash.png"), img.atlas(out, 4), srgb=False)


def spark():
    _, _, r, th = polar(128)
    star = np.exp(-(r / 0.04) ** 2)
    arms = (np.abs(np.cos(th * 2)) ** 30) * np.exp(-(r / 0.38) ** 1.5)
    arms2 = (np.abs(np.cos(th * 2 + math.pi / 2)) ** 60) * np.exp(-(r / 0.18) ** 1.5) * 0.6
    save("fx_spark", np.clip(star + arms + arms2 * 0.0 + 0.0, 0, 1) * (r < 0.5))


def dissolve_noise():
    a = img.fbm(512, beta=2.2, kmin=2, seed=601)
    b = img.worley(512, 12, seed=602)[0]
    m = np.clip(a * 0.75 + (b / b.max()) * 0.25, 0, 1)
    # равномерная гистограмма: порог в шейдере растворяет линейно по времени
    flat = np.argsort(np.argsort(m.ravel())).reshape(m.shape).astype(np.float32) / m.size
    save("fx_dissolve_noise", flat, np.ones_like(flat))


def main():
    os.makedirs(OUT, exist_ok=True)
    rain_streak()
    rain_splash()
    fog_noise()
    smoke_soft()
    glow_dot()
    circle_cast()
    circle_target()
    rune_marker()
    slash_arc("fx_slash_arc_01", 0.08, 701)
    slash_arc("fx_slash_arc_02", 0.45, 702)
    impact_flash()
    spark()
    dissolve_noise()
    with open(os.path.join(OUT, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write("VFX-текстуры сгенерированы кодом (tools/blender/vfx.py), без сторонних исходников.\n")


main()
