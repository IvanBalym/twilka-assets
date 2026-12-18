"""Каменные блоки уступов P1: rock_terrace_block_01..04 (реф docs/refs/enchanted_glade.jpg).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/rock_terrace.py

Крупные почти прямоугольные камни (rock.block_bmesh): ровный верх под мох (мох кладёт шейдер
игры по нормали, как у валунов), сколотые углы, низ на 15 см в земле.
01 — один блок; 02 — ряд из трёх (стенка уступа ~3 м); 03 — угол; 04 — две ступени
(задний ряд высокий, передний низкий). Материал — общий камень (triplanar rock_cliff_01).
"""
import os
import random
import sys

import bpy

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import rock  # noqa: E402

# имя: [(размер x, y, z м, (x, y), поворот рад)], seed
BLOCKS = {
    "rock_terrace_block_01": ([((1.1, 0.9, 0.8), (0, 0), 0.0)], 201),
    "rock_terrace_block_02": ([((1.05, 0.95, 0.95), (-1.0, 0.02), 0.04), ((0.95, 1.0, 1.1), (0.02, -0.03), -0.03),
                               ((1.0, 0.9, 0.85), (1.0, 0.05), 0.06)], 202),
    "rock_terrace_block_03": ([((1.0, 0.95, 0.9), (-0.5, -0.5), 0.0), ((1.0, 0.9, 1.0), (0.5, -0.48), 0.05),
                               ((0.9, 1.0, 0.95), (0.52, 0.5), -0.04)], 203),
    "rock_terrace_block_04": ([((1.0, 0.9, 1.3), (-0.5, 0.45), 0.03), ((1.0, 0.95, 1.4), (0.52, 0.48), -0.05),
                               ((0.95, 0.8, 0.55), (-0.5, -0.45), 0.0), ((1.0, 0.85, 0.6), (0.5, -0.47), 0.06)], 204),
}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mat = rock.stone_material()
    for name, (blocks, seed) in BLOCKS.items():
        rng = random.Random(seed)
        objs = []
        for k, (size, (x, y), rz) in enumerate(blocks):
            bm = rock.block_bmesh(rng, size, chips=rng.choice((2, 3)), bevel=0.05 * min(size) + 0.02)
            objs.append(rock.bm_to_object(bm, f"{name}_{k}", mat, location=(x, y, 0.0), rot_z=rz))
        export.export_asset(objs, name, "rock")


main()
