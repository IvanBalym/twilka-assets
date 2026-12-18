"""Штампы следов для карты следов (docs/DEFORM.md). Всё кодом, seed фиксирован.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/trail.py

raw/trail/
  trail_stamps.png   512², атлас 2 × 2 по 256 px, данные (linear), кадр 0 — левый верхний:
                     0 boot (сапог), 1 hoof (копыто), 2 paw (лапа), 3 body (мягкий круг тела)
                     R — вдавливание 0..1, G — бортик выдавленного 0..1, B — примятость травы 0..1
                     Носок — вверх по V; правая нога = левая с U → 1 − U.
  trail.json         всё из style.json → deformation + раскладка атласа (для игры одним файлом)
  LICENSE.txt

Размеры штампа в метрах — style.json → deformation.stamps.<id>.size_m (квад целиком, с полем под бортик).
"""
import json
import math
import os
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import img  # noqa: E402
import style  # noqa: E402

OUT = os.path.join(style._ROOT, "raw", "trail")
N = 256


def sd_ellipse(u, v, cx, cy, rx, ry, ang=0.0):
    """Приближённое SDF эллипса (в единицах ячейки): < 0 внутри."""
    ca, sa = math.cos(ang), math.sin(ang)
    x, y = u - cx, v - cy
    xr, yr = x * ca + y * sa, -x * sa + y * ca
    k = np.sqrt((xr / rx) ** 2 + (yr / ry) ** 2)
    return (k - 1.0) * min(rx, ry)


def smin(a, b, k):
    """Гладкое объединение SDF."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def channels(sd, depth_mod, rim_w, rim_bias, press_grow, soft=0.012):
    """SDF формы → (R вдавливание, G бортик, B примятость).
    rim_bias (H, W) — где бортик выше (снег выдавливается вперёд по ходу)."""
    inside = 1 - img.smoothstep(-soft, soft, sd)
    # профиль дна: у края мягкий спуск, дальше — модуляция (протектор, пятка глубже)
    floor = img.smoothstep(0.0, 0.05, -sd)
    r = inside * (0.35 + 0.65 * floor) * depth_mod
    d_out = np.maximum(sd, 0)
    g = np.exp(-((d_out - rim_w * 0.6) / (rim_w * 0.5)) ** 2) * (1 - inside) * rim_bias
    b = 1 - img.smoothstep(-0.02, press_grow, sd)
    return np.stack([np.clip(r, 0, 1), np.clip(g, 0, 1), np.clip(b, 0, 1)], -1)


def boot(seed=1):
    v, u = img.grid(N)
    # левый сапог: носок вверх, подъём стопы чуть внутрь (к +U)
    # в метрах (квад 0.16 × 0.32): носок ≈ 0.10 шириной, длина подошвы ≈ 0.27
    fore = sd_ellipse(u, v, 0.5, 0.62, 0.31, 0.27, ang=-0.08)
    heel = sd_ellipse(u, v, 0.53, 0.2, 0.25, 0.14)
    waist = sd_ellipse(u, v, 0.55, 0.4, 0.18, 0.18)
    sd = smin(smin(fore, heel, 0.05), waist, 0.06)
    tread = 0.86 + 0.14 * (np.sin(v * math.pi * 26) > 0.2)          # поперечный протектор
    gap = 1 - 0.4 * img.smoothstep(0.03, 0.0, np.abs(v - 0.4))        # каблук отделён ступенькой
    weight = 0.82 + 0.18 * img.smoothstep(0.55, 0.2, v)               # пятка глубже
    noise = 0.92 + 0.08 * img.fbm(N, beta=2.2, kmin=4, seed=seed)
    rim_bias = 0.55 + 0.45 * img.smoothstep(0.4, 0.95, v)             # снег выдавлен вперёд
    return channels(sd, tread * gap * weight * noise, 0.06, rim_bias, 0.05)


def hoof(seed=2):
    v, u = img.grid(N)
    # раздвоенное копыто: две половинки-полумесяца с щелью по центру
    left = sd_ellipse(u, v, 0.37, 0.5, 0.16, 0.3, ang=0.12)
    right = sd_ellipse(u, v, 0.63, 0.5, 0.16, 0.3, ang=-0.12)
    sd = np.minimum(left, right)
    sd = np.maximum(sd, -(np.abs(u - 0.5) - 0.025))                   # щель
    sd = np.maximum(sd, v - 0.8)                                       # плоский пяточный край не нужен — срез носка
    rim_edge = 1 - img.smoothstep(0.0, 0.08, -sd)                     # копыто режет — край глубже центра
    noise = 0.9 + 0.1 * img.fbm(N, beta=2.2, kmin=4, seed=seed)
    depth = (0.85 + 0.15 * rim_edge) * noise
    rim_bias = 0.6 + 0.4 * img.smoothstep(0.4, 0.95, v)
    return channels(sd, depth, 0.07, rim_bias, 0.06)


def paw(seed=3):
    v, u = img.grid(N)
    pad = sd_ellipse(u, v, 0.5, 0.33, 0.22, 0.17)
    pad = smin(pad, sd_ellipse(u, v, 0.5, 0.24, 0.13, 0.08), 0.04)   # трёхлопастная пятка
    sd = pad
    toes = [(0.25, 0.62, -0.35), (0.41, 0.72, -0.12), (0.59, 0.72, 0.12), (0.75, 0.62, 0.35)]
    claws = np.full((N, N), 9.0, np.float32)
    for (cx, cy, a) in toes:
        sd = np.minimum(sd, sd_ellipse(u, v, cx, cy, 0.075, 0.1, ang=a))
        tx, ty = cx - math.sin(a) * 0.15, cy + math.cos(a) * 0.15
        claws = np.minimum(claws, img.sd_segment(v, u, (cx - math.sin(a) * 0.09, cy + math.cos(a) * 0.09), (tx, ty)) - 0.012)
    sd = np.minimum(sd, claws)
    noise = 0.9 + 0.1 * img.fbm(N, beta=2.2, kmin=4, seed=seed)
    depth = np.where(claws < 0.0, 1.0, 0.85) * noise
    rim_bias = 0.6 + 0.4 * img.smoothstep(0.4, 0.95, v)
    return channels(sd, depth, 0.05, rim_bias, 0.05, soft=0.008)


def body():
    v, u = img.grid(N)
    r = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2) / 0.5                # 1 — край квада
    bowl = np.clip(1 - r / 0.7, 0, 1)
    R = bowl * bowl * (3 - 2 * bowl)                                   # мягкая чаша (падение, волочение)
    G = np.exp(-((r - 0.78) / 0.1) ** 2)                               # валик вокруг
    B = 1 - img.smoothstep(0.55, 0.98, r)                              # примятость — шире чаши
    return np.stack([R, G, B], -1).astype(np.float32)


def main():
    st = style.load()["deformation"]
    cells = {"boot": boot(), "hoof": hoof(), "paw": paw(), "body": body()}
    order = sorted(cells, key=lambda k: st["stamps"][k]["cell"])
    frames = []
    for k in order:
        f = cells[k]
        # поле по краю ячейки — ноль, чтобы mip-уровни не протекали в соседей
        v, u = img.grid(N)
        edge = img.smoothstep(0.0, 0.03, np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v)))
        frames.append(np.concatenate([f * edge[..., None], np.ones((N, N, 1), np.float32)], -1))
    cols = st["stamps"]["grid"][0]
    os.makedirs(OUT, exist_ok=True)
    img.write_png(os.path.join(OUT, "trail_stamps.png"), img.atlas(frames, cols), srgb=False, alpha=False)

    meta = {"_doc": "Собрано tools/blender/trail.py из style.json → deformation. Рецепт — docs/DEFORM.md.",
            **{k: v for k, v in st.items() if k != "_doc"}}
    meta["stamps"] = dict(meta["stamps"], atlas="trail_stamps.png", size_px=[N * cols, N * cols])
    with open(os.path.join(OUT, "trail.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(os.path.join(OUT, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write("Штампы следов сгенерированы кодом (tools/blender/trail.py), без сторонних исходников.\n")
    print("trail: ok", order)


main()
