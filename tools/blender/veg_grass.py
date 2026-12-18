"""Пучки травы P0: veg_grass_clump ×4.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_grass.py

01 обычный, 02 высокий, 03 «сухой» (редкий, разлапистый), 04 «заиндевевший» (низкий, плотный).
Цвет (зелёный / сухой / иней) — tint биома в игре; варианты отличаются формой.
Пучок — скрещённые вертикальные карточки (2 сегмента, лёгкий изгиб) с тайлом «grass».
Атрибут _BEND (0 у корня → 1 на кончике) — приминание персонажами и ветер (docs/DEFORM.md).
Нормали почти вверх (центр сферы глубоко под землёй): трава освещается как земля.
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

# имя: (карточек, высота м, наклон, разброс основания м, seed)
GRASS = {
    "veg_grass_clump_01": (5, 0.45, 0.15, 0.06, 51),
    "veg_grass_clump_02": (6, 0.9, 0.12, 0.08, 52),
    "veg_grass_clump_03": (5, 0.55, 0.45, 0.12, 53),
    "veg_grass_clump_04": (6, 0.3, 0.2, 0.05, 54),
}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mat = veg.atlas_material()
    rect = veg.ATLAS["grass"]
    for name, (n, h, lean, spread, seed) in GRASS.items():
        rng = random.Random(seed)
        mb = veg.MeshBuilder()
        for i in range(n):
            a = math.pi * i / n + rng.uniform(-0.2, 0.2)
            side = Vector((math.cos(a), math.sin(a), 0))
            out = Vector((-math.sin(a), math.cos(a), 0)) * rng.choice((-1, 1))
            d = (Vector((0, 0, 1)) + out * lean * rng.uniform(0.5, 1.2)).normalized()
            origin = Vector((rng.uniform(-spread, spread), rng.uniform(-spread, spread), 0))
            hh = h * rng.uniform(0.8, 1.1)
            veg.card(mb, origin, d, side, hh, hh * 0.95, rect, segments=2, bend=lean * 0.5)
        o = mb.build(name, mat)
        veg.finish_foliage(o, (0, 0, -6.0))
        veg.bend_weights([o])
        export.export_asset([o], name, "veg")


main()
