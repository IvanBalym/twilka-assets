"""Дома и сараи деревни (реф docs/refs/village_overview.jpg).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/bld_houses.py [-- имя ...]

Каменный цоколь, оштукатуренные стены в тёмном брусе (стойки, раскосы, андреевские
кресты), нависающий второй этаж с торцами балок, крутая сланцевая крыша с прогибом,
фронтоны, труба, мансарда; часть окон светится fire_orange. Сараи — дощатые, под камышом.
COLOR_0: темнее у земли и под свесом, мох на крышах (bld.house_shade).
Текстуры — наборы raw/tex по UV. LOD1 — та же постройка без мелочей.
"""
import os
import random
import sys

import bpy

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import bld  # noqa: E402
import export  # noqa: E402

HOUSES = {
    # имя: (L, D, этажей, сид, параметры gable_house)
    "bld_house_S_01": (5.0, 4.2, 1, 60, dict(pitch=55, lit=0.5, plinth=0.45)),
    "bld_house_M_01": (7.0, 5.0, 2, 61, dict(stone_ground=True, lit=0.5)),
    "bld_house_M_02": (6.5, 5.0, 1, 62, dict(dormer=True, lit=0.6, pitch=56, floor_h=2.7)),
    "bld_house_L_01": (8.5, 6.0, 2, 63, dict(jetty=0.3, dormer=True, lit=0.55, panel=1.35)),
    "bld_tavern_L_01": (10.0, 7.0, 2, 64, dict(stone_ground=True, porch=True, sign=True, dormer=True,
                                               lit=0.85, panel=1.4, floor_h=2.7, pitch=50)),
    "bld_shed_S_01": (4.0, 3.0, 1, 65, dict(walls="planks", roof="thatch", chimney=False, lit=0.0,
                                            pitch=45, plinth=0.2, floor_h=2.2, gable_windows=False)),
    "bld_shed_M_01": (5.5, 4.0, 1, 66, dict(walls="planks", roof="thatch", chimney=False, lit=0.3,
                                            pitch=48, plinth=0.25, floor_h=2.4, overhang=0.55, panel=1.8)),
}


def make(name, L, D, floors, seed, kw, detail):
    b = bld.Builder(seed)
    info = bld.gable_house(b, L, D, floors, random.Random(seed), detail=detail, **kw)
    shade = bld.house_shade(info["z_eave"], seed=seed * 0.37,
                            moss=0.5 if kw.get("roof") == "thatch" else 0.35)
    return b.build(name + ("_l0" if detail else "_l1"), shade=shade), b.tris()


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
