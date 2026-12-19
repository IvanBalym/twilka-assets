"""Лист биомов карты Blackwick (итерация 3б, шаг Б1): тестовая сцена в свете биома с его LUT | реф.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_biomes_world.py

Вход: previews/water_<биом>.png — кадр сцены воды в свете биома без LUT
  (preview_water.py -- --biomes ...; недостающие кадры скрипт рендерит сам),
  raw/lut/<lut>.cube (tools/blender/lut.py), style.json → biomes.<биом>.ref.
Выход: previews/biomes_world.png — сетка 3×3, в каждой ячейке «сцена с LUT | реф»,
  порядок биомов — BIOMES ниже (слева направо, сверху вниз).
"""
import os
import subprocess
import sys

import bpy
import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import img  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
BIOMES = ("quarry", "city", "undercity",
          "ash_heath", "seep_marsh", "salt_coast",
          "tar_lake", "glacier", "catacomb")
H = 300          # высота ячейки
GAP = 6


def read_cube(path):
    rows = []
    n = 0
    for line in open(path, encoding="ascii"):
        p = line.split()
        if not p or p[0].startswith("#") or p[0] in ("TITLE", "DOMAIN_MIN", "DOMAIN_MAX"):
            continue
        if p[0] == "LUT_3D_SIZE":
            n = int(p[1])
            continue
        rows.append([float(v) for v in p])
    return np.array(rows).reshape(n, n, n, 3)          # [b, g, r]


def apply_cube(rgb, lut):
    n = lut.shape[0]
    x = np.clip(rgb, 0, 1) * (n - 1)
    i0 = np.minimum(np.floor(x).astype(int), n - 2)
    f = x - i0
    out = np.zeros_like(rgb)
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                w = (f[..., 0] if dr else 1 - f[..., 0]) * (f[..., 1] if dg else 1 - f[..., 1]) \
                    * (f[..., 2] if db else 1 - f[..., 2])
                out += w[..., None] * lut[i0[..., 2] + db, i0[..., 1] + dg, i0[..., 0] + dr]
    return out


def fit(a, h, w=None):
    """Ближайший сосед; w — обрезать по центру до ширины."""
    ys = (np.arange(h) * a.shape[0] / h).astype(int)
    ww = int(a.shape[1] * h / a.shape[0])
    xs = (np.arange(ww) * a.shape[1] / ww).astype(int)
    a = a[ys][:, xs]
    if w and a.shape[1] > w:
        x0 = (a.shape[1] - w) // 2
        a = a[:, x0:x0 + w]
    return a


def main():
    st = style.load()
    missing = [b for b in BIOMES if not os.path.exists(os.path.join(ROOT, "previews", f"water_{b}.png"))]
    if missing:
        subprocess.run([bpy.app.binary_path, "-b", "--python-exit-code", "1", "-P",
                        os.path.join(os.path.dirname(__file__), "preview_water.py"), "--", "--biomes", *missing],
                       check=True)
    cells = []
    for b in BIOMES:
        B = st["biomes"][b]
        # read_png/write_png — строки снизу вверх (порядок Blender): переворачиваем на входе и на выходе
        frame = img.read_png(os.path.join(ROOT, "previews", f"water_{b}.png"))[::-1, :, :3].astype(np.float64)
        graded = apply_cube(frame, read_cube(os.path.join(ROOT, "raw", "lut", f"{B['lut']}.cube")))
        ref = img.read_png(os.path.join(ROOT, B["ref"]))[::-1, :, :3].astype(np.float64)
        scene = fit(graded, H)
        pair = np.concatenate([scene, np.ones((H, GAP, 3)), fit(ref, H, w=int(H * 0.75))], 1)
        cells.append(pair)
    w = max(c.shape[1] for c in cells)
    cells = [np.pad(c, ((0, 0), (0, w - c.shape[1]), (0, 0)), constant_values=1) for c in cells]
    rows = []
    for r in range(3):
        row = []
        for c in cells[r * 3:r * 3 + 3]:
            row += [c, np.ones((H, GAP * 3, 3))]
        rows += [np.concatenate(row[:-1], 1), np.ones((GAP * 3, sum(x.shape[1] for x in row[:-1]), 3))]
    sheet = np.concatenate(rows[:-1], 0)
    out = os.path.join(ROOT, "previews", "biomes_world.png")
    img.write_png(out, sheet[::-1].astype(np.float32), alpha=False)
    print("лист", out, sheet.shape)


main()
