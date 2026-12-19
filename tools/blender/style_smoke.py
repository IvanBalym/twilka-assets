"""Смоук-тест стиля: камень + куст + столб с руной во всех биомах style.json (или в перечисленных).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/style_smoke.py [-- биом ...]

Результат: previews/_style_test_<биом>.png и общий лист previews/_style_test_all.png. Если все картинки выглядят как
одна игра в разное время суток — стиль и lib/style.py работают.
"""
import math
import os
import random
import sys

import bpy

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import style  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)

# земля
bpy.ops.mesh.primitive_plane_add(size=8)
ground = bpy.context.object
ground.data.materials.append(style.material("t_ground", "dirt", base_color="#7a6a55"))

# камень: крупные грани
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.9, location=(-1.6, 0.4, 0.5))
rock = bpy.context.object
for v in rock.data.vertices:
    v.co *= 0.85 + random.random() * 0.3
rock.scale.z = 0.7
rock.data.materials.append(style.material("t_rock", "stone", base_color="#8c8c86", seed=1))

# куст: три клуба с градиентом и сферическими нормалями
bush_parts = []
for i, (x, y, z, r) in enumerate([(1.4, 0.0, 0.6, 0.7), (1.9, 0.5, 0.5, 0.55), (1.0, 0.6, 0.45, 0.5)]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=r, location=(x, y, z))
    bush_parts.append(bpy.context.object)
bpy.ops.object.select_all(action="DESELECT")
for o in bush_parts:
    o.select_set(True)
bpy.context.view_layer.objects.active = bush_parts[0]
bpy.ops.object.join()
bush = bpy.context.object
bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
style.foliage_gradient(bush)
style.spherical_normals(bush)
bush.data.materials.append(style.material("t_foliage", "foliage", base_color="#b4b8ac",
                                          tintable=True, vertex_gradient=True))

# столб с рунным свечением
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.25, depth=1.6, location=(0.1, -1.4, 0.8))
pillar = bpy.context.object
pillar.data.materials.append(style.material("t_rune", "stone", base_color="#8a8a80",
                                            emissive_key="spirit_cyan", emissive_strength=0.4))

objs = [ground, rock, bush, pillar]
os.makedirs(os.path.join(ROOT, "previews"), exist_ok=True)
_argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
_all = [k for k, v in style.load()["biomes"].items() if isinstance(v, dict)]
for biome in (_argv or _all):
    cam = style.preview_scene(biome, resolution=(768, 768))
    style.frame_objects(objs, cam, margin=0.9)
    style.apply_biome_tint(biome)
    bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", f"_style_test_{biome}.png")
    bpy.ops.render.render(write_still=True)
    print("rendered", biome)

if not _argv:
    # общий лист: биомы в порядке style.json, 3 в ряд (img.atlas: кадр 0 — верхний левый)
    import img  # noqa: E402
    frames = [img.read_png(os.path.join(ROOT, "previews", f"_style_test_{b}.png"))[::2, ::2] for b in _all]
    img.write_png(os.path.join(ROOT, "previews", "_style_test_all.png"), img.atlas(frames, 3), srgb=False)
