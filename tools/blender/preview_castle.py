"""Сборная сцена «замок на возвышении» из ассетов raw/bld — проверка шага 5.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_castle.py

Холм с плато; ограда 32×32 м по сетке 8 м: на юге надвратная башня bld_castle_gate_01 и круглые
башни, по углам квадратные башни, на востоке и западе по круглой башне посередине, на севере
пролом. Внутри донжон. Дорога спускается от ворот, по склону ели и дубы, камни.
Как стыкуются модули (повороты: снаружи −Y у модуля по умолчанию) — образец для расстановки в игре.
Результат: previews/castle_scene_{neutral,forest_autumn,village}.png. Seed фиксирован.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector, noise

sys.path.append(os.path.dirname(__file__))
sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import preview_category as pc  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
TILE = 1024 / style.load()["texel_density_px_per_m"]["terrain"]
E = 16.0                                          # полуразмер ограды
PLATEAU, FOOT, DROP = 18.5, 30.0, 8.0             # плато, подножие (по «квадратному» радиусу), перепад
BIOMES = ("neutral", "forest_autumn", "village")


def road_x(y):
    return 1.5 * math.sin((y + 16) * 0.12)


def height(x, y):
    r = max(abs(x), abs(y) * 1.0) * 0.75 + math.hypot(x, y) * 0.25
    t = min(max((r - PLATEAU) / (FOOT - PLATEAU), 0.0), 1.0)
    z = -DROP * t * t * (3 - 2 * t)
    if y < -E and abs(x - road_x(y)) < 4.0:       # дорога: ровный пологий спуск
        k = 1 - abs(x - road_x(y)) / 4.0
        z = z * (1 - k) + (-DROP * min(max((-y - E - 2) / 18, 0.0), 1.0)) * k
    return z + 0.25 * noise.noise(Vector((x * 0.15, y * 0.15, 1.0))) * t


def place(name, x, y, rot_deg=0.0, cat="bld", z=None):
    objs = pc.import_glb(os.path.join(ROOT, "raw", cat, name + ".glb"))
    for o in objs:
        o.location = (x, y, height(x, y) if z is None else z)
        o.rotation_mode = "XYZ"  # the glTF importer sets a quaternion: without this rotation_euler is ignored
        o.rotation_euler = (0, 0, math.radians(rot_deg))
    return objs


def terrain():
    step = 0.6
    X0, X1, Y0, Y1 = -40.0, 40.0, -44.0, 38.0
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
    me.shade_smooth()
    uv = me.uv_layers.new(name="UVMap")
    splat = me.color_attributes.new("Splat", "FLOAT_COLOR", "CORNER")
    me.update()
    for poly in me.polygons:
        steep = 1 - poly.normal.z
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co.x / TILE, co.y / TILE)
            road = 0.0
            if co.y < -E + 1 and abs(co.x - road_x(co.y)) < 2.6:
                road = 1 - abs(co.x - road_x(co.y)) / 2.6
            inside = 1.0 if max(abs(co.x), abs(co.y)) < E - 1.5 else 0.0          # утоптанный двор
            cliff = min(max((steep - 0.12) * 6, 0.0), 1.0)
            r = max(road, inside * 0.7)
            splat.data[li].color = (r, cliff * (1 - r), 0.0, 1.0)
    o = bpy.data.objects.new("terrain", me)
    bpy.context.scene.collection.objects.link(o)
    mat, _ = style.splat_material("castle_splat", ["ground_grass_short", "ground_dirt_path", "rock_cliff_mossy"],
                                  tile_m=TILE)
    me.materials.append(mat)
    return o


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rng = random.Random(31)
    terrain()
    objs = []
    # юг: ворота в центре, круглые башни у их боков, стены до угловых башен
    objs += place("bld_castle_gate_01", 0, -E, 0, z=0)
    for sx in (-1, 1):
        objs += place("bld_castle_tower_round_01", sx * 8, -E, 0, z=0)
        objs += place("bld_castle_wall_straight_01", sx * 12, -E, 0, z=0)
    # углы
    for sx in (-1, 1):
        for sy in (-1, 1):
            objs += place("bld_castle_tower_square_01", sx * E, sy * E, 0, z=0)
    # восток (+X снаружи → поворот +90°) и запад (−90°): стены и круглая башня посередине
    for sx, rot in ((1, 90), (-1, -90)):
        for y in (-12, -4, 4, 12):
            objs += place("bld_castle_wall_straight_01", sx * E, y, rot, z=0)
        objs += place("bld_castle_tower_round_01", sx * E, 0, 0, z=0)
    # север (+Y снаружи → 180°): одна секция с проломом
    for x in (-12, -4, 4, 12):
        objs += place("bld_castle_wall_broken_01" if x == 4 else "bld_castle_wall_straight_01", x, E, 180, z=0)
    objs += place("bld_castle_keep_01", 2, 5, 0, z=0)
    # склон: ели, дубы, валуны
    for _ in range(46):
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(25, 38)
        x, y = math.cos(a) * r, math.sin(a) * r
        if y < -E and abs(x - road_x(y)) < 6:
            continue
        objs += place(rng.choice(["veg_spruce_L_01", "veg_spruce_M_01", "veg_oak_M_01", "veg_spruce_XL_01",
                                  "veg_oak_L_01"]), x, y, rng.uniform(0, 360), cat="veg")
    for _ in range(14):
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(22, 30)
        x, y = math.cos(a) * r, math.sin(a) * r
        if y < -E and abs(x - road_x(y)) < 5:
            continue
        objs += place(rng.choice(["rock_boulder_L_01", "rock_boulder_M_02", "rock_boulder_M_01"]), x, y,
                      rng.uniform(0, 360), cat="rock")
    for x, y in ((-3.5, -22), (3.5, -24)):
        objs += place("prop_torch_pole_01", x, y, 0, cat="prop")

    pc.vertex_color_multiply()
    pc.triplanar_preview()
    pc.tiling_preview()
    style.bend_foliage_material(objs)

    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, -4, 0))
    box = bpy.context.object
    box.scale = (52, 50, 1)
    bpy.ops.object.transform_apply(scale=True)
    box.hide_render = True
    bpy.context.view_layer.update()
    for biome in BIOMES:
        cam = style.preview_scene(biome, resolution=(1280, 960))
        style.frame_objects([box], cam, margin=1.0)
        style.apply_biome_tint(biome)
        bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", f"castle_scene_{biome}.png")
        bpy.ops.render.render(write_still=True)
        print("preview castle", biome)


main()
