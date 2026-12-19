"""VFX-текстуры частиц биомов (шаг 6): серые, цвет — tint частицы (style.json → albedo_colors).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/vfx_biome.py

raw/fx/
  fx_butterfly.png   1024², 4×4: строка — вид крыльев (капустница, парусник, павлиний глаз, голубянка),
                     столбец — взмах (0 раскрыты → 3 почти сложены). Вид сверху, голова вверх (v = 1).
                     R — тон (кайма и пятна темнее, тело тёмное), A — вырез. Shader lit, кадр — flipbook "flap".
  fx_dragonfly.png   512², 2×2: взмах двух пар крыльев (4 кадра). Тело светлое с кольцами (tint даёт отлив), крылья светлые
                     и полупрозрачные (A ≈ 0.55, жилки плотнее). Shader lit + alpha_mode "blend".
"""
import math
import os
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import img  # noqa: E402
import style  # noqa: E402

OUT = os.path.join(style._ROOT, "raw", "fx")
N = 256
FLAP = (1.0, 0.72, 0.4, 0.14)          # ширина крыла по кадрам взмаха (вид сверху)


def xy(n):
    v, u = img.grid(n)
    return (u - 0.5) * 2, (v - 0.5) * 2


def ell(x, y, cx, cy, rx, ry, ang=0.0):
    """Нормированное расстояние эллипса: < 1 внутри."""
    c, s = math.cos(ang), math.sin(ang)
    dx, dy = x - cx, y - cy
    px, py = dx * c + dy * s, -dx * s + dy * c
    return (px / rx) ** 2 + (py / ry) ** 2


def body(x, y, length=(-0.42, 0.5), w=0.055):
    """Тело и усики: (тон, покрытие)."""
    t = np.clip((y - length[0]) / (length[1] - length[0]), 0, 1)
    half = w * (0.55 + 0.45 * np.maximum(np.sin(math.pi * t), 0) ** 0.5)
    b = img.smoothstep(0.01, -0.01, np.abs(x) - half) * (y > length[0]) * (y < length[1])
    head = img.smoothstep(0.012, -0.012, np.sqrt(x ** 2 + (y - length[1] - 0.02) ** 2) - w * 1.1)
    ant = np.zeros_like(x)
    for s in (-1, 1):
        ax = x - s * (y - length[1]) * 0.45
        ant = np.maximum(ant, img.stroke(np.abs(ax), 0.02, 0.008) * (y > length[1]) * (y < length[1] + 0.3))
    a = np.clip(b + head + ant, 0, 1)
    return a


def butterfly_tile(kind, flap, rng):
    x, y = xy(N)
    ax = np.abs(x) / flap                       # крыло сжимается к телу при взмахе
    # передние и задние крылья: (центр x, центр y, rx, ry, угол)
    shapes = {
        0: ((0.42, 0.22, 0.42, 0.33, 0.35), (0.34, -0.25, 0.3, 0.27, -0.3)),    # капустница: округлые
        1: ((0.45, 0.25, 0.5, 0.26, 0.55), (0.3, -0.3, 0.26, 0.3, -0.5)),      # парусник: острые + хвостики
        2: ((0.44, 0.2, 0.46, 0.36, 0.3), (0.36, -0.27, 0.34, 0.3, -0.25)),    # павлиний глаз: широкие
        3: ((0.36, 0.18, 0.35, 0.28, 0.3), (0.28, -0.2, 0.25, 0.22, -0.3)),    # голубянка: маленькие
    }[kind]
    fe = ell(ax, y, *shapes[0])
    he = ell(ax, y, *shapes[1])
    wing = (fe < 1) | (he < 1)
    if kind == 1:                                # хвостик на заднем крыле
        tail = img.stroke(np.abs(ax - 0.42 - (y + 0.5) * 0.25), 0.07, 0.01) * (y < -0.4) * (y > -0.85)
        wing = wing | (tail > 0.5)
    tone = np.full_like(x, 0.88)
    edge = np.where(fe < 1, fe, he)              # кайма у края
    tone = np.where(edge > 0.62, 0.88 - 0.42 * img.smoothstep(0.62, 0.8, edge), tone)
    if kind == 0:                                # тёмные кончики и точки
        tone = np.where((fe < 1) & (ax > 0.62) & (y > 0.3), 0.35, tone)
        tone = np.where(ell(ax, y, 0.5, 0.12, 0.06, 0.06) < 1, 0.3, tone)
    elif kind == 1:                              # полосы поперёк
        stripes = (np.sin((ax * 0.8 + y * 0.6) * 22) > 0.55) & (fe < 1)
        tone = np.where(stripes, 0.38, tone)
    elif kind == 2:                              # «глаза»: светлое кольцо, тёмный центр
        for cx, cy, r in ((0.62, 0.32, 0.13), (0.42, -0.3, 0.1)):
            d = np.sqrt((ax - cx) ** 2 + (y - cy) ** 2)
            tone = np.where(d < r, 0.97, tone)
            tone = np.where(d < r * 0.6, 0.22, tone)
    else:                                        # голубянка: светлая кромка, мелкие точки
        tone = np.where(edge > 0.8, 0.95, tone)
        for _ in range(4):
            cx, cy = rng.uniform(0.2, 0.5), rng.uniform(-0.3, 0.3)
            tone = np.where(ell(ax, y, cx, cy, 0.035, 0.035) < 1, 0.4, tone)
    shade = 1 - 0.18 * (1 - flap)                # сложенное крыло видно ребром — чуть темнее
    tone = tone * shade
    b = body(x, y)
    a = np.clip(wing.astype(np.float32) + b, 0, 1)
    tone = np.where(b > 0.5, 0.2, tone)
    return np.stack([tone, tone, tone, (a > 0.5).astype(np.float32)], -1)


def butterfly():
    rng = np.random.default_rng(941)
    tiles = [butterfly_tile(k, f, rng) for k in range(4) for f in FLAP]
    img.write_png(os.path.join(OUT, "fx_butterfly.png"), img.atlas(tiles, 4), srgb=False)


def dragonfly_tile(phase):
    x, y = xy(N)
    # тело: голова, грудь, длинное тонкое брюшко
    head = np.sqrt(x ** 2 + (y - 0.66) ** 2) < 0.075
    thorax = ell(x, y, 0.0, 0.46, 0.07, 0.15) < 1
    t = np.clip((0.32 - y) / 1.22, 0, 1)
    abdomen = (np.abs(x) < 0.032 * (1 - 0.35 * t) + 0.006) & (y < 0.34) & (y > -0.9)
    bodym = head | thorax | abdomen
    tone = np.zeros_like(x)
    alpha = np.zeros_like(x)
    # крылья: передняя пара у y = 0.5, задняя у y = 0.38; угол качается по фазе
    a1 = math.radians(8 + 16 * math.sin(phase))
    a2 = math.radians(-6 + 16 * math.sin(phase + 1.6))
    for cy, ang, ln in ((0.52, a1, 0.86), (0.38, a2, 0.8)):
        for s in (-1, 1):
            cx = s * ln * 0.5 * math.cos(ang)
            yy = cy + ln * 0.5 * math.sin(ang)
            e = ell(x, y, cx, yy, ln * 0.5, 0.1, s * ang)
            w = e < 1
            vein = (np.abs(np.sin((x * math.cos(ang) * s + y * math.sin(ang)) * 60)) > 0.92) | (e > 0.72)
            alpha = np.where(w, np.where(vein, 0.85, 0.55), alpha)
            tone = np.where(w, np.where(vein, 0.7, 0.95), tone)
    tone = np.where(bodym, 0.62 + 0.2 * (np.sin(y * 40) > 0.6), tone)   # кольца брюшка
    alpha = np.where(bodym, 1.0, alpha)
    return np.stack([tone, tone, tone, alpha], -1)


def dragonfly():
    tiles = [dragonfly_tile(i * math.pi / 2) for i in range(4)]
    img.write_png(os.path.join(OUT, "fx_dragonfly.png"), img.atlas(tiles, 2), srgb=False)


butterfly()
dragonfly()
print("ok fx_butterfly fx_dragonfly")
