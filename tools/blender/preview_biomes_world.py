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
import lut_io  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
BIOMES = ("quarry", "city", "undercity",
          "ash_heath", "seep_marsh", "salt_coast",
          "tar_lake", "glacier", "catacomb")
H = 300          # высота ячейки
GAP = 6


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
        frame = lut_io.read_rgb(os.path.join(ROOT, "previews", f"water_{b}.png"))
        graded = lut_io.apply_cube(frame, lut_io.read_cube(os.path.join(ROOT, "raw", "lut", f"{B['lut']}.cube")))
        ref = lut_io.read_rgb(os.path.join(ROOT, B["ref"]))
        scene = lut_io.fit(graded, H)
        pair = np.concatenate([scene, np.ones((H, GAP, 3)), lut_io.fit(ref, H, w=int(H * 0.75))], 1)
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
    lut_io.write_rgb(out, sheet)
    print("лист", out, sheet.shape)


main()
