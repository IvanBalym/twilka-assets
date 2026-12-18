"""Камыш у воды P1: veg_reeds_{M,L}_01.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_reeds.py

Пучок высоких узких карточек из тайла «grass» атласа листвы (tintable, как трава) и несколько
стеблей рогоза с бурыми початками (свой материал, цвет — albedo_colors.cattail_head).
Атрибут _BEND по всей модели — приминание и ветер (docs/DEFORM.md, bend.models.veg_reeds).
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import style  # noqa: E402
import veg  # noqa: E402

# имя: (карточек, высота м, разброс основания м, рогоза, seed)
REEDS = {
    "veg_reeds_M_01": (9, 1.1, 0.18, 3, 141),
    "veg_reeds_L_01": (13, 1.6, 0.3, 5, 142),
}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    leaf = veg.atlas_material()
    head_mat = style.material("veg_cattail", "bark", base_color=style.load()["albedo_colors"]["cattail_head"])
    rect = veg.ATLAS["grass"]
    for name, (n, h, spread, heads, seed) in REEDS.items():
        rng = random.Random(seed)
        mb = veg.MeshBuilder()
        for i in range(n):
            a = math.pi * i / n + rng.uniform(-0.25, 0.25)
            side = Vector((math.cos(a), math.sin(a), 0))
            out = Vector((-math.sin(a), math.cos(a), 0)) * rng.choice((-1, 1))
            d = (Vector((0, 0, 1)) + out * rng.uniform(0.05, 0.2)).normalized()
            origin = Vector((rng.uniform(-spread, spread), rng.uniform(-spread, spread), 0))
            hh = h * rng.uniform(0.75, 1.05)
            # узкие длинные листья: тайл травы, растянутый по высоте, с наклоном макушки
            veg.card(mb, origin, d, side, hh, hh * 0.28, rect, segments=3, bend=rng.uniform(0.08, 0.2))
        leaves = mb.build(name + "_leaves", leaf)
        veg.finish_foliage(leaves, (0, 0, -6.0))

        hb = veg.MeshBuilder()
        for k in range(heads):
            p0 = Vector((rng.uniform(-spread, spread) * 0.7, rng.uniform(-spread, spread) * 0.7, 0))
            tilt = Vector((rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08), 1)).normalized()
            top = h * rng.uniform(1.0, 1.15)
            stem_top = p0 + tilt * top
            veg.tube(hb, [p0, p0 + tilt * top * 0.5, stem_top], [0.008, 0.007, 0.005], 3)
            # початок: утолщение под макушкой стебля
            c0 = p0 + tilt * (top - 0.26)
            veg.tube(hb, [c0, c0 + tilt * 0.04, c0 + tilt * 0.18, c0 + tilt * 0.21],
                     [0.012, 0.024, 0.024, 0.01], 5)
        cat = hb.build(name + "_heads", head_mat)
        veg.solid_colors(cat)                  # слой Col есть у всех частей: COLOR_0 не чернит початки
        veg.bend_weights([leaves, cat])
        export.export_asset([leaves, cat], name, "veg")


main()
