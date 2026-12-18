"""Бурые лесные грибы P1: veg_mushroom_01 (семейка из трёх), veg_mushroom_02 (россыпь с крупным).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_mushroom.py

Ножка и шляпка — тела вращения (bld.Builder.lathe), цвета — albedo_colors.mushroom_cap / _stem,
пресет mushroom. Низ шляпки и ножка у земли темнее (COLOR_0). Светящиеся грибы — отдельно (P2).
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import bld  # noqa: E402
import export  # noqa: E402


def mushroom(b, base, h, cap_r, lean, rng, sides=8):
    """Гриб в точке base: ножка высотой h, шляпка радиуса cap_r, наклон lean (вектор)."""
    base = Vector(base)
    axis = (Vector((0, 0, 1)) + Vector(lean)).normalized()
    stem_r = cap_r * 0.28
    b.lathe(base, [(stem_r * 1.25, -0.01), (stem_r, h * 0.5), (stem_r * 0.85, h)], "mush_stem",
            sides=sides, axis=axis, cap=False, phase=rng.uniform(0, 1))
    ch = cap_r * rng.uniform(0.55, 0.75)
    c = base + axis * h
    # профиль снизу (у ножки) наружу и вверх к макушке: нормали наружу
    b.lathe(c, [(stem_r * 0.9, -0.005), (cap_r * 0.92, 0.0), (cap_r, ch * 0.3),
                (cap_r * 0.7, ch * 0.8), (cap_r * 0.25, ch * 0.98), (0.0, ch)],
            "mush_cap", sides=sides, axis=axis, cap=False, phase=rng.uniform(0, 1))


def shade(p, key, n=None):
    k = 0.7 + 0.3 * min(max(p.z / 0.06, 0.0), 1.0)
    if key == "mush_cap" and n is not None and n.z < -0.2:      # пластинки под шляпкой
        k *= 0.6
    return (k, k, k)


def build(name, items, seed):
    """items: [(x, y, высота ножки, радиус шляпки)]."""
    rng = random.Random(seed)
    b = bld.Builder(seed)
    for x, y, h, r in items:
        a = math.atan2(y, x) if (x or y) else rng.uniform(0, 2 * math.pi)
        lean = (math.cos(a) * 0.2, math.sin(a) * 0.2, 0)        # семейка расходится от центра
        mushroom(b, (x, y, 0), h, r, lean, rng, sides=8 if r > 0.05 else 7)
    o = b.build(name, shade=shade)
    export.export_asset([o], name, "veg")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build("veg_mushroom_01", [(0, 0, 0.11, 0.06), (0.07, 0.03, 0.08, 0.045), (-0.03, 0.07, 0.06, 0.035)], 151)
    build("veg_mushroom_02", [(0, 0, 0.17, 0.09), (0.16, 0.05, 0.07, 0.04), (0.12, -0.12, 0.06, 0.035),
                              (-0.14, 0.1, 0.08, 0.04), (-0.2, -0.08, 0.05, 0.03), (0.05, 0.2, 0.06, 0.03)], 152)


main()
