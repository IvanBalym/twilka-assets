"""Декали поверх земли: лужи и разбросанные листья. Всё кодом, seed фиксирован.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/decals.py

raw/decal/
  decal_puddle_0{1,2,3}.png        512², данные (linear): R — мокрота (темнее и глаже земля),
                                   G — открытая вода (шейдер воды: отражение неба, рябь дождя),
                                   B — глубина лужи 0..1, A — покрытие декали
                                   01 круглая, 02 вытянутая колея, 03 россыпь мелких
  decal_leaves_scatter_0{1,2,3}_albedo.png  1024² на 2 × 2 м, почти нейтральный светлый —
                                   цвет в игре: tint из style.json → vegetation_tints
                                   (green / rust / dead), как у листвы. A — вырез (alpha cutout)
                                   01 редкие, 02 густые, 03 полоса вдоль тропы
  decals.json                      размеры в метрах и рекомендации
"""
import json
import math
import os
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import img  # noqa: E402
import style  # noqa: E402

OUT = os.path.join(style._ROOT, "raw", "decal")


# --- лужи -----------------------------------------------------------------------

def puddle(name, blobs, seed, n=512):
    v, u = img.grid(n)
    warp_u = img.fbm(n, beta=2.6, kmin=1, seed=seed) - 0.5
    warp_v = img.fbm(n, beta=2.6, kmin=1, seed=seed + 1) - 0.5
    uu, vv = u + warp_u * 0.16, v + warp_v * 0.16
    field = np.full((n, n), -10.0, np.float32)    # «глубина»: > 0 — вода, < 0 — суша
    for (cx, cy, rx, ry, ang, dep) in blobs:
        ca, sa = math.cos(ang), math.sin(ang)
        x, y = uu - cx, vv - cy
        xr, yr = (x * ca + y * sa) / rx, (-x * sa + y * ca) / ry
        field = np.maximum(field, dep * (1 - (xr * xr + yr * yr)))
    edge = 1 - img.smoothstep(0.0, 0.08, 0.5 - np.maximum(np.abs(u - 0.5), np.abs(v - 0.5)))  # к краю 0
    field -= edge * 0.6
    water = img.smoothstep(0.0, 0.06, field)
    wet = img.smoothstep(-0.32, 0.0, field) * (0.75 + 0.25 * img.fbm(n, beta=1.8, kmin=4, seed=seed + 2))
    wet = np.maximum(wet, water)
    depth = np.clip(field / max(field.max(), 1e-6), 0, 1)
    a = np.clip(wet * 1.1, 0, 1)
    img.write_png(os.path.join(OUT, name + ".png"), np.stack([wet, water, depth, a], -1), srgb=False)


# --- листья ---------------------------------------------------------------------

def leaf_mask(n, cx, cy, size, ang, kind, rng):
    """SDF-листок в квадрате ~size: возвращает (маска 0..1, тон 0..1) в окне вокруг центра."""
    r = int(size * n * 0.75) + 3
    x0, y0 = int(cx * n) - r, int(cy * n) - r
    ys, xs = np.mgrid[y0:y0 + 2 * r, x0:x0 + 2 * r].astype(np.float32)
    px, py = (xs + 0.5) / n - cx, (ys + 0.5) / n - cy
    ca, sa = math.cos(ang), math.sin(ang)
    lx, ly = (px * ca + py * sa) / size, (-px * sa + py * ca) / size     # лист вдоль lx, длина ~1
    if kind == 0:     # ланцет (ива, бук)
        w = 0.24 * np.sqrt(np.clip(1 - (2 * lx) ** 2, 0, 1)) * (1 - 0.25 * lx)
    elif kind == 1:   # округлый с зубцами (берёза)
        w = 0.34 * np.sqrt(np.clip(1 - (2 * lx) ** 2, 0, 1)) * (1 + 0.06 * np.sin(lx * 40))
    else:             # дубовый: волнистый край
        w = 0.3 * np.sqrt(np.clip(1 - (2 * lx) ** 2, 0, 1)) * (1 + 0.2 * np.sin(lx * 24 + 1.0))
    m = img.smoothstep(0.012, -0.012, np.abs(ly) - w) * (np.abs(lx) < 0.5)
    stem = img.stroke(img.sd_segment(ly, lx, (-0.5, 0.0), (-0.68, 0.015)), 0.022, 0.008)
    vein = np.exp(-(ly / 0.01) ** 2) * (np.abs(lx) < 0.45)
    side = (np.abs(np.sin((lx * 0.8 - np.abs(ly) * 1.2) * 28)) < 0.25) * (np.abs(ly) < w * 0.8)
    tone = 1 - 0.16 * vein - 0.06 * side - 0.12 * (np.abs(ly) / np.maximum(w, 1e-3))
    return x0, y0, np.maximum(m, stem), tone


def leaves(name, count, seed, band=None, n=1024):
    rng = np.random.default_rng(seed)
    col = np.zeros((n, n), np.float32)
    alpha = np.zeros((n, n), np.float32)
    k = 0
    while k < count:
        cx, cy = rng.uniform(0.06, 0.94, 2)
        if band is not None:
            # полоса вдоль тропы: плотность падает от оси (u = 0.5 + изгиб)
            axis = 0.5 + 0.08 * math.sin(cy * 6.0)
            if rng.random() > math.exp(-((cx - axis) / band) ** 2):
                continue
        k += 1
        size = rng.uniform(0.04, 0.075)                # 8–15 см на тайле 2 м: читается с игровой камеры
        kind = int(rng.choice(3, p=(0.45, 0.25, 0.3)))
        x0, y0, m, tone = leaf_mask(n, cx, cy, size, rng.uniform(0, 2 * math.pi), kind, rng)
        # тень-контакт по краю нового листа поверх старых: тонкая тёмная кайма
        tone = tone * (0.86 + 0.14 * img.smoothstep(0.2, 0.6, m))
        val = rng.uniform(0.82, 1.0) * tone
        # пятна гнили и подсохший край
        val = val * (1 - 0.12 * (rng.random() < 0.35))
        ys = slice(max(y0, 0), min(y0 + m.shape[0], n))
        xs = slice(max(x0, 0), min(x0 + m.shape[1], n))
        mm = m[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
        vv = val[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
        col[ys, xs] = col[ys, xs] * (1 - mm) + vv * mm
        alpha[ys, xs] = np.maximum(alpha[ys, xs], mm)
    g = 0.42 + 0.33 * col                          # sRGB ~ L 55–75 после тинта
    # лёгкая неоднородность оттенка (S < 0.25): тёплее к краю листа не делаем — цвет даёт tint
    rgb = np.stack([g * 1.03, g, g * 0.94], -1)
    a = (alpha > 0.5).astype(np.float32) * 0.999 + 0.0005
    a = np.where(alpha > 0.5, 1.0, alpha * 0.0)
    img.write_png(os.path.join(OUT, name + "_albedo.png"), np.concatenate([rgb, a[..., None]], -1))


def main():
    os.makedirs(OUT, exist_ok=True)
    puddle("decal_puddle_01", [(0.5, 0.5, 0.34, 0.3, 0.3, 1.0)], 101)
    puddle("decal_puddle_02", [(0.5, 0.4, 0.09, 0.27, 0.12, 0.9), (0.47, 0.7, 0.08, 0.16, -0.1, 0.8)], 102)
    puddle("decal_puddle_03", [(0.3, 0.32, 0.13, 0.11, 0.0, 0.8), (0.64, 0.42, 0.16, 0.12, 0.7, 1.0),
                               (0.42, 0.7, 0.11, 0.09, 0.2, 0.7), (0.76, 0.74, 0.07, 0.06, 0.0, 0.6)], 103)
    leaves("decal_leaves_scatter_01", 40, 201)
    leaves("decal_leaves_scatter_02", 150, 202)
    leaves("decal_leaves_scatter_03", 95, 203, band=0.13)
    meta = {
        "_doc": "Декали проецируются сверху на землю. Лужа — данные, листья — albedo под tint.",
        "decal_puddle": {"size_m": [2.0, 2.0], "channels": "R мокрота, G вода, B глубина, A покрытие",
                         "wet": "albedo × (1 − 0.45·R), roughness → 0.2·R",
                         "water": "где G > 0.5 — шейдер воды без толщи: отражение неба (docs/WATER.md), "
                                  "в дождь — water_ripple_flipbook"},
        "decal_leaves_scatter": {"size_m": [2.0, 2.0], "alpha": "cutout 0.5", "preset": "foliage",
                                 "tint": "vegetation_tints: green (01), rust / rust_dark (осень), dead",
                                 "variants": {"01": "редкие", "02": "густые", "03": "полоса вдоль тропы"}},
        "source": "сгенерировано кодом tools/blender/decals.py",
    }
    with open(os.path.join(OUT, "decals.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(os.path.join(OUT, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write("Декали сгенерированы кодом (tools/blender/decals.py), без сторонних исходников.\n")


main()
