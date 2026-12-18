"""Смоук-тест lib/export.py + tools/validate.py.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/export_smoke.py

Собирает в cache/export_test/ (не в raw/) «ель» с LOD и листвой и камень без LOD,
сдвинутые и повёрнутые — экспортёр обязан привести их к pivot в центре основания.
Затем запускает валидатор; код выхода 1, если он нашёл ошибки.
"""
import math
import os
import random
import subprocess
import sys

import bpy

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
OUT = os.path.join(ROOT, "cache", "export_test")
random.seed(3)
bpy.ops.wm.read_factory_settings(use_empty=True)

# «ель»: ствол + три конуса-яруса, всё смещено от начала координат
bark = style.material("t_bark", "bark", base_color="#6b5a48")
leaf = style.material("t_needles", "foliage", base_color="#b4b8ac", tintable=True, vertex_gradient=True)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.18, depth=2.0, location=(5, 3, 1.0))
trunk = bpy.context.object
trunk.data.materials.append(bark)
tiers = []
for i, (r, z) in enumerate([(1.6, 1.4), (1.2, 2.4), (0.8, 3.3)]):
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=r, depth=1.6, location=(5, 3, z))
    c = bpy.context.object
    bpy.ops.object.modifier_add(type="SUBSURF")
    c.modifiers[-1].levels = 1
    c.data.materials.append(leaf)
    style.foliage_gradient(c)
    tiers.append(c)
# карточка листвы с альфой: проверяет, что alpha clip из style.material уходит в glTF как MASK
os.makedirs(OUT, exist_ok=True)
img = bpy.data.images.new("t_card", 64, 64, alpha=True)
px = []
for y in range(64):
    for x in range(64):
        inside = (x - 32) ** 2 + (y - 32) ** 2 < 28 ** 2
        px += [0.7, 0.72, 0.68, 1.0 if inside else 0.0]
img.pixels = px
img.filepath_raw = os.path.join(OUT, "t_card_albedo.png")
img.file_format = "PNG"
img.save()
card_mat = style.material("t_card", "foliage", albedo=img.filepath_raw, tintable=True)
bpy.ops.mesh.primitive_plane_add(size=1.2, location=(5, 3, 4.2), rotation=(math.radians(90), 0, 0))
card = bpy.context.object
card.data.materials.append(card_mat)
tree = [trunk] + tiers + [card]
for o in tree:
    o.rotation_euler.z = math.radians(30)

# камень
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.7, location=(-4, 2, 3))
rock = bpy.context.object
for v in rock.data.vertices:
    v.co *= 0.8 + random.random() * 0.4
rock.scale = (1.3, 1.0, 0.6)
rock.data.materials.append(style.material("t_stone", "stone", base_color="#8c8c86"))

export.export_asset(tree, "veg_spruce_M_99", "veg", lod=True, out_dir=OUT)
export.export_asset([rock], "rock_boulder_M_99", "rock", out_dir=OUT)

r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "validate.py"), OUT])
sys.exit(r.returncode)
