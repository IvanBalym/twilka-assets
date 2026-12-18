"""Фахверковые дома деревни (реф docs/refs/village_overview.jpg).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/bld_houses.py

Каменный цоколь, оштукатуренные стены в тёмном брусе (стойки, раскосы, андреевские
кресты), нависающий второй этаж с торцами балок, крутая сланцевая крыша, фронтоны,
труба, мансарда; часть окон светится fire_orange. Текстуры — наборы raw/tex по UV.
LOD1 — та же постройка без мелочей (раскосы, рамы окон, ставни, торцы балок).
"""
import os
import random
import sys

import bpy

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import bld  # noqa: E402
import export  # noqa: E402

HOUSES = {
    # имя: (L, D, этажей, сид, параметры)
    "bld_house_M_01": (7.0, 5.0, 2, 61, dict(stone_ground=True, dormer=False, lit=0.5)),
}


def make(name, L, D, floors, seed, kw, detail):
    b = bld.Builder(seed)
    bld.gable_house(b, L, D, floors, random.Random(seed), detail=detail, **kw)
    return b.build(name + ("_l0" if detail else "_l1")), b.tris()


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, (L, D, floors, seed, kw) in HOUSES.items():
        if only and name not in only:
            continue
        o0, t0 = make(name, L, D, floors, seed, kw, True)
        o1, t1 = make(name, L, D, floors, seed, kw, False)
        print(f"{name}: LOD0 {t0}, LOD1 {t1} ({t1 / t0:.2f})")
        export.export_asset([o0], name, "bld", lod=True, lod1_objs=[o1])


main()
