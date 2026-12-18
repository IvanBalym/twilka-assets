"""Валуны и галька P0: rock_boulder ×6 (S×2, M×2, L×2), rock_pebbles ×4.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/rocks.py

Валун — гранёный chunk (lib/rock.py): 3–7 крупных граней на сторону, плоский верх
под мох (мох кладёт шейдер игры по нормали), низ на 10–20% под землёй.
Галька — россыпь 6–12 мелких chunk-ов в пятне ~0.6–1 м, сплющенных.
Цвет камня один на все биомы (холодный серый): style.json → albedo_colors.stone_tint
поверх triplanar rock_cliff_01.
"""
import math
import os
import random
import sys

import bpy

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import rock  # noqa: E402

# имя: (размер x, y, z м, плоскостей, seed)
BOULDERS = {
    "rock_boulder_S_01": ((0.55, 0.45, 0.38), 8, 61),
    "rock_boulder_S_02": ((0.45, 0.5, 0.45), 9, 62),
    "rock_boulder_M_01": ((1.1, 0.9, 0.75), 10, 63),
    "rock_boulder_M_02": ((1.0, 1.05, 0.6), 11, 64),
    "rock_boulder_L_01": ((2.2, 1.8, 1.5), 12, 65),
    "rock_boulder_L_02": ((2.0, 2.3, 1.1), 13, 66),
}
# имя: (камешков, радиус пятна м, размер камешка м, seed)
PEBBLES = {
    "rock_pebbles_01": (7, 0.35, (0.06, 0.12), 71),
    "rock_pebbles_02": (10, 0.5, (0.05, 0.1), 72),
    "rock_pebbles_03": (6, 0.45, (0.1, 0.18), 73),
    "rock_pebbles_04": (12, 0.6, (0.04, 0.14), 74),
}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mat = rock.stone_material()
    for name, (size, planes, seed) in BOULDERS.items():
        rng = random.Random(seed)
        sx, sy, sz = (s / 2 for s in size)
        bm = rock.chunk_bmesh(rng, (sx, sy, sz * 1.6), planes=planes, flat_top=0.6,
                              subdiv=2, bottom=-0.75, bevel=0.03 * min(size) + 0.01)
        obj = rock.bm_to_object(bm, name + "_src", mat, rot_z=rng.uniform(0, math.pi))
        export.export_asset([obj], name, "rock")
    for name, (n, spread, (smin, smax), seed) in PEBBLES.items():
        rng = random.Random(seed)
        objs = []
        for i in range(n):
            s = rng.uniform(smin, smax)
            a, r = rng.uniform(0, 2 * math.pi), spread * math.sqrt(rng.random())
            bm = rock.chunk_bmesh(rng, (s, s * rng.uniform(0.7, 1.0), s * 0.9), planes=6,
                                  flat_top=0.5, subdiv=2, bottom=-0.45)
            objs.append(rock.bm_to_object(bm, f"{name}_{i}", mat,
                                          location=(math.cos(a) * r, math.sin(a) * r, 0.0),
                                          rot_z=rng.uniform(0, math.pi)))
        export.export_asset(objs, name, "rock")


main()
