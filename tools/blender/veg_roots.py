"""Наземные корни P1: veg_roots_01..03 (реф docs/refs/deep_forest.jpg — корни поверх тропы и мха).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_roots.py

Корень — цепочка коротких брёвен (bld.Builder.log) с сужением и заострённым концом; ось лежит
ниже земли на треть радиуса, наружу торчит горб. Ответвления — тем же способом.
01 — один длинный корень с развилкой, 02 — три корня веером от места, где стоит ствол,
03 — два переплетённых корня. Кора — тот же материал, что у брёвен (bld MATS «log»),
затенение у земли и мох — bld.deadwood_shade. Seed фиксирован.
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


def root(b, start, ang, length, r0, rng, forks=1, segs=5):
    """Корень от start под углом ang (рад) по земле; извивается; возвращает точки оси."""
    p = Vector(start)
    pts = [p.copy()]
    for i in range(segs):
        t = (i + 1) / segs
        ang += rng.uniform(-0.35, 0.35)
        r = r0 * (1 - 0.8 * (i / segs))
        q = p + Vector((math.cos(ang), math.sin(ang), 0)) * length / segs
        q.z = -r * 0.35 + rng.uniform(-0.25, 0.15) * r      # горб то выныривает, то уходит в землю
        last = i == segs - 1
        b.log(p - (q - p).normalized() * r * 0.15, q, r, key="log", sides=6,
              point=r * 2.5 if last else 0.0, cap=False, tip_key="log", phase=0.2 * i)
        pts.append(q)
        if forks and 0 < i < segs - 1 and rng.random() < 0.5:
            forks -= 1
            root(b, q, ang + rng.choice((-1, 1)) * rng.uniform(0.5, 0.9), length * (1 - t) * 0.7, r * 0.6, rng,
                 forks=0, segs=3)
        p = q
    return pts


def build(name, roots, seed, moss=0.45):
    rng = random.Random(seed)
    b = bld.Builder(seed)
    for (x, y), ang, length, r0, forks in roots:
        root(b, (x, y, -r0 * 0.2), ang, length, r0, rng, forks)
    o = b.build(name, shade=bld.deadwood_shade(seed=seed * 0.29, moss=moss, z_ground=-0.05))
    export.export_asset([o], name, "veg")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build("veg_roots_01", [((-1.1, 0), 0.1, 2.4, 0.11, 1)], 191)
    build("veg_roots_02", [((0, 0), a, L, 0.14, 1) for a, L in ((0.2, 1.8), (2.3, 1.5), (4.3, 1.7))], 192, moss=0.6)
    build("veg_roots_03", [((-0.9, -0.3), 0.35, 2.0, 0.1, 1), ((-0.8, 0.4), -0.3, 1.9, 0.08, 0)], 193)


main()
