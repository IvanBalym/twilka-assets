"""Папоротник P0: veg_fern ×3 (S, M, L).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_fern.py

Розетка вай-арок: каждая вайя — изогнутая карточка (3 сегмента) с тайлом «fern»
атласа, UV только по видимой части вайи (меньше прозрачной площади).
Градиент сверху вниз + сферические нормали от точки под центром розетки.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import veg  # noqa: E402

# имя: (вай, длина вайи м, seed)
FERNS = {
    "veg_fern_S_01": (7, 0.55, 41),
    "veg_fern_M_01": (9, 0.85, 42),
    "veg_fern_L_01": (11, 1.15, 43),
}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mat = veg.atlas_material()
    rect = veg.sub_rect(veg.ATLAS["fern"], veg.FERN_U[0], 0.0, veg.FERN_U[1], 1.0)
    width_k = veg.FERN_U[1] - veg.FERN_U[0]
    for name, (n, length, seed) in FERNS.items():
        rng = random.Random(seed)
        mb = veg.MeshBuilder()
        off = rng.uniform(0, 2 * math.pi)
        for i in range(n):
            a = off + 2 * math.pi * (i + rng.uniform(-0.25, 0.25)) / n
            radial = Vector((math.cos(a), math.sin(a), 0))
            tangent = Vector((-math.sin(a), math.cos(a), 0))
            elev = math.radians(rng.uniform(45, 68))
            d = (radial * math.cos(elev) + Vector((0, 0, math.sin(elev)))).normalized()
            L = length * rng.uniform(0.8, 1.1)
            veg.card(mb, radial * 0.04, d, tangent, L, L * width_k, rect, segments=3,
                     bend=rng.uniform(0.32, 0.45), twist=rng.uniform(-0.25, 0.25))
        o = mb.build(name, mat)
        veg.finish_foliage(o, (0, 0, -length * 0.4))
        veg.bend_weights([o])
        export.export_asset([o], name, "veg")


main()
