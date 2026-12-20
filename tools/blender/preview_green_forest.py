"""Сборная сцена лесной поляны из ассетов raw/ — проверка шага 4 по рефам forest и enchanted_glade.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_green_forest.py

Поляна (сплат: короткая трава, мох, тропа, подстилка) с уступом на севере: край уступа —
блоки rock_terrace_block, за ними земля на метр выше. Пруд с кувшинками и камышом, дубы с
корнями у основания, ели по краю, кусты, папоротники, цветы, клевер, валуны, бревно, грибы.
Результат: previews/forest_scene_{enchanted_glade,forest,neutral}.png и крупный кадр
forest_closeup_enchanted_glade.png (игровая дистанция). Seed фиксирован.
"""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector, noise

sys.path.append(os.path.dirname(__file__))
sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import preview_category as pc  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
TILE = 1024 / style.load()["texel_density_px_per_m"]["terrain"]
X0, X1, Y0, Y1 = -15.0, 15.0, -12.0, 13.0
LEDGE_H = 1.0
POND = (5.0, -4.0, 3.2, 2.2)                     # центр x, y, полуоси
WATER_Z = -0.12
BIOMES = ("enchanted_glade", "forest", "neutral")


def ledge_y(x):
    """Кромка уступа: севернее неё земля выше на LEDGE_H."""
    return 4.5 + 0.9 * math.sin(x * 0.25) + 0.3 * math.sin(x * 0.7 + 1)


def pond_d(x, y):
    cx, cy, ax, ay = POND
    return math.hypot((x - cx) / ax, (y - cy) / ay)          # < 1 — внутри пруда


def height(x, y):
    z = 0.06 * noise.noise(Vector((x * 0.3, y * 0.3, 2.0)))
    t = min(max((y - ledge_y(x) - 0.2) / 0.6, 0.0), 1.0)     # уступ: подъём за блоками
    z += LEDGE_H * t * t * (3 - 2 * t)
    d = pond_d(x, y)
    if d < 1.25:
        k = min(max((1.25 - d) / 0.6, 0.0), 1.0)
        z -= 0.55 * k * k * (3 - 2 * k)
    return z


def place(name, x, y, rot_deg=0.0, cat=None, z=None):
    cat = cat or name.split("_")[0]
    objs = pc.import_glb(os.path.join(ROOT, "raw", cat, name + ".glb"))
    for o in objs:
        o.location = (x, y, height(x, y) if z is None else z)
        o.rotation_mode = "XYZ"  # the glTF importer sets a quaternion: without this rotation_euler is ignored
        o.rotation_euler = (0, 0, math.radians(rot_deg))
    return objs


def terrain():
    step = 0.3
    nx, ny = int((X1 - X0) / step), int((Y1 - Y0) / step)
    verts, faces = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x, y = X0 + i * step, Y0 + j * step
            verts.append((x, y, height(x, y)))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    me = bpy.data.meshes.new("terrain")
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="UVMap")
    splat = me.color_attributes.new("Splat", "FLOAT_COLOR", "CORNER")
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co.x / TILE, co.y / TILE)
            path = max(0.0, 1 - abs(co.x + 2.0 + 2.5 * math.sin(co.y * 0.2)) / 1.3)          # тропа с юга на север
            moss = min(max(noise.noise(Vector((co.x * 0.2, co.y * 0.2, 4.0))) * 2 + 0.3, 0.0), 1.0)
            mud = min(max((1.35 - pond_d(co.x, co.y)) / 0.3, 0.0), 1.0)                    # берег пруда
            floor = min(max(abs(co.x) / 4 - 2.4, 0.0), 1.0)                                # подстилка у краёв
            r, g, b = path, moss * (1 - path), max(mud, floor) * (1 - path)
            splat.data[li].color = (r, g, b, 1.0)
    me.shade_smooth()
    o = bpy.data.objects.new("terrain", me)
    bpy.context.scene.collection.objects.link(o)
    mat, _ = style.splat_material("forest_splat", ["ground_grass_short", "ground_dirt_path", "ground_moss",
                                                   "ground_mud_wet"], tile_m=TILE)
    me.materials.append(mat)
    return o


def pond():
    cx, cy, ax, ay = POND
    verts, faces, depth = [], [], []
    n, rings = 32, 6
    for k in range(rings + 1):
        t = k / rings * 1.3
        for i in range(n):
            a = 2 * math.pi * i / n
            x, y = cx + math.cos(a) * ax * t, cy + math.sin(a) * ay * t
            verts.append((x, y, WATER_Z))
            depth.append(max(WATER_Z - height(x, y), 0.0))
    for k in range(rings):
        for i in range(n):
            a, b = k * n + i, k * n + (i + 1) % n
            faces.append((a, b, b + n, a + n))
    me = bpy.data.meshes.new("pond")
    me.from_pydata(verts, [], faces)
    a = me.attributes.new("Depth", "FLOAT", "POINT")
    a.data.foreach_set("value", np.array(depth, np.float32))
    f = me.attributes.new("Foam", "FLOAT", "POINT")
    f.data.foreach_set("value", np.zeros(len(verts), np.float32))
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uvl.data[li].uv = (co.x, co.y)
    me.shade_smooth()
    o = bpy.data.objects.new("pond", me)
    bpy.context.scene.collection.objects.link(o)
    o.visible_shadow = False
    return o


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rng = random.Random(21)
    terr, water = terrain(), pond()
    objs = []
    # уступ: блоки по кромке, шаг ~1 м, повороты по касательной
    x = X0 + 0.5
    while x < X1 - 0.5:
        if abs(x + 2.0 + 2.5 * math.sin(ledge_y(x) * 0.2)) < 1.2:         # проход для тропы
            x += 1.0
            continue
        y = ledge_y(x)
        ang = math.degrees(math.atan(0.9 * 0.25 * math.cos(x * 0.25) + 0.3 * 0.7 * math.cos(x * 0.7 + 1)))
        name = rng.choice(["rock_terrace_block_02", "rock_terrace_block_01", "rock_terrace_block_04"])
        w = 3.0 if name.endswith("02") else (2.0 if name.endswith("04") else 1.1)
        objs += place(name, x + w / 2 - 0.5, y, ang, cat="rock", z=height(x, y - 0.6))
        x += w
    # пруд
    for (dx, dy, r) in ((-1.2, 0.4, 20), (0.8, -0.6, 120), (1.6, 0.9, 260), (-0.3, -1.1, 300)):
        objs += place(rng.choice(["veg_lilypad_01", "veg_lilypad_02"]), POND[0] + dx, POND[1] + dy, r, cat="veg",
                      z=WATER_Z)
    for a in (2.3, 2.9, 3.6, 5.6):
        objs += place(rng.choice(["veg_reeds_M_01", "veg_reeds_L_01"]), POND[0] + math.cos(a) * POND[2] * 1.05,
                      POND[1] + math.sin(a) * POND[3] * 1.05, rng.uniform(0, 360), cat="veg")
    # дубы с корнями, ели по краям
    for name, x, y, r in (("veg_oak_L_01", -9.5, -3.0, 10), ("veg_oak_M_01", 9.5, 2.0, 80),
                          ("veg_oak_L_02", -7.0, 9.0, 200), ("veg_oak_M_01", 10.5, 9.5, 300),
                          ("veg_oak_L_01", 0.5, -10.5, 140)):
        objs += place(name, x, y, r, cat="veg")
        objs += place(rng.choice(["veg_roots_01", "veg_roots_02", "veg_roots_03"]), x + 0.3, y - 0.2,
                      rng.uniform(0, 360), cat="veg")
    for x, y in ((-13.5, 2.0), (13.5, -7.0), (-13.0, -9.5), (3.0, 11.5), (13.0, 12.0)):
        objs += place(rng.choice(["veg_spruce_L_01", "veg_spruce_M_01"]), x, y, rng.uniform(0, 360), cat="veg")
    # кусты, валуны, бревно, грибы
    for name, x, y, r in (("veg_bush_M_01", -11.0, 5.0, 0), ("veg_bush_L_01", 12.0, -2.5, 40),
                          ("veg_bush_S_01", -4.5, -8.0, 90), ("rock_boulder_M_01", -6.0, 1.5, 30),
                          ("rock_boulder_S_02", 1.0, 2.5, 0), ("rock_boulder_L_02", 8.5, -9.0, 60),
                          ("veg_log_M_01", -5.0, -5.0, 70), ("veg_mushroom_02", -4.2, -4.3, 0),
                          ("veg_mushroom_01", 9.0, 1.0, 0), ("veg_stump_S_01", 6.0, 8.0, 0)):
        objs += place(name, x, y, r, cat="rock" if name.startswith("rock") else "veg")
    # мелочь: цветы куртинами, клевер, папоротники, трава
    flowers = ["veg_flower_0%d" % i for i in range(1, 7)]
    for _ in range(14):
        cx, cy = rng.uniform(-12, 12), rng.uniform(-10, 11)
        if pond_d(cx, cy) < 1.3 or abs(cx + 2.0 + 2.5 * math.sin(cy * 0.2)) < 1.4:
            continue
        kind = rng.choice(flowers)
        for _ in range(rng.randint(2, 4)):
            objs += place(kind, cx + rng.uniform(-0.6, 0.6), cy + rng.uniform(-0.6, 0.6), rng.uniform(0, 360),
                          cat="veg")
    # клумбы у пруда — для крупного кадра (игровая дистанция)
    for cx, cy, kinds in ((1.2, -1.5, (1, 4, 6)), (8.6, -2.0, (2, 3, 5))):
        for k in range(9):
            a, r = rng.uniform(0, 2 * math.pi), 1.1 * math.sqrt(rng.random())
            objs += place(flowers[kinds[k % 3] - 1], cx + math.cos(a) * r, cy + math.sin(a) * r,
                          rng.uniform(0, 360), cat="veg")
    for _ in range(90):
        x, y = rng.uniform(-13, 13), rng.uniform(-11, 12)
        if pond_d(x, y) < 1.2 or abs(x + 2.0 + 2.5 * math.sin(y * 0.2)) < 1.0 or abs(y - ledge_y(x)) < 0.9:
            continue
        objs += place(rng.choice(["veg_groundcover_01", "veg_groundcover_02", "veg_fern_M_01", "veg_fern_S_01",
                                  "veg_grass_clump_01", "veg_grass_clump_02", "veg_groundcover_01"]),
                      x, y, rng.uniform(0, 360), cat="veg")

    pc.vertex_color_multiply()
    pc.triplanar_preview()
    pc.tiling_preview()
    style.bend_foliage_material(objs)
    for o in objs:
        if any(o.name.startswith(p) for p in ("veg_grass", "veg_fern", "veg_reeds", "veg_flower", "veg_groundcover")):
            o.visible_shadow = False            # как в игре: трава теней не отбрасывает (docs/DEFORM.md)

    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0.5, 0))
    box = bpy.context.object
    box.scale = (24, 21, 1)
    bpy.ops.object.transform_apply(scale=True)
    box.hide_render = True
    bpy.context.view_layer.update()
    for biome in BIOMES:
        cam = style.preview_scene(biome, resolution=(1280, 960))
        style.frame_objects([box], cam, margin=1.0)
        style.apply_biome_tint(biome)
        water.data.materials.clear()
        water.data.materials.append(style.water_material("pond_" + biome, biome))
        bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", f"forest_scene_{biome}.png")
        bpy.ops.render.render(write_still=True)
        print("preview forest", biome)
    # крупный кадр ~12 м в ширину — как с игровой камеры (style.json → camera)
    biome = "enchanted_glade"
    cam = style.preview_scene(biome, resolution=(1280, 960))
    box.scale = (12 / 24, 9 / 21, 1)
    box.location = (4.5, -2.5, 0)
    bpy.context.view_layer.update()
    style.frame_objects([box], cam, margin=1.0)
    style.apply_biome_tint(biome)
    water.data.materials.clear()
    water.data.materials.append(style.water_material("pond_close", biome))
    bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", f"forest_closeup_{biome}.png")
    bpy.ops.render.render(write_still=True)
    print("preview forest closeup", biome)


main()
