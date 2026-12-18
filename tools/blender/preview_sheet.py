"""Контакт-лист 2D-текстур (вода, VFX, декали) на тёмном фоне.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_sheet.py -- <out.png> <png> [<png> ...]
  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_sheet.py -- --all

Normal-карты (в имени normal/ripple) — как есть, остальные — RGB × A поверх фона,
каждая плитка 512², по 4 в ряд. --all: previews/{water_tex,fx,decal}.png.
"""
import glob
import os
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import img  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
BG = np.array([0.08, 0.12, 0.14], np.float32)


def tile(path, size=512):
    a = img.read_png(path)
    h, w = a.shape[:2]
    k = max(h, w) / size
    ys = np.minimum((np.arange(int(h / k)) * k).astype(int), h - 1)
    xs = np.minimum((np.arange(int(w / k)) * k).astype(int), w - 1)
    a = a[ys][:, xs]
    name = os.path.basename(path)
    rgb = a[..., :3] if ("normal" in name or "ripple" in name) else a[..., :3] * a[..., 3:4] + BG * (1 - a[..., 3:4])
    t = np.tile(BG, (size, size, 1))
    y0 = size - rgb.shape[0]                        # строка 0 — низ: прижимаем к верху плитки
    t[y0:, :rgb.shape[1]] = rgb
    return t


def sheet(out, files):
    img.write_png(out, img.atlas([tile(f) for f in files], 4))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    if argv[0] == "--all":
        for name, pat in (("water_tex", "raw/water/*.png"), ("fx", "raw/fx/*.png"), ("decal", "raw/decal/*.png")):
            files = sorted(glob.glob(os.path.join(ROOT, pat)))
            if files:
                sheet(os.path.join(ROOT, "previews", f"{name}.png"), files)
    else:
        sheet(os.path.abspath(argv[0]), [os.path.abspath(f) for f in argv[1:]])


main()
