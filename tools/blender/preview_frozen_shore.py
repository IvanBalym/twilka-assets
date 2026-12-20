"""Сборная сцена берега замёрзшего озера из ассетов raw/ — проверка по рефу docs/refs/autumn_frost.jpg.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_frozen_shore.py

Берег: сплат-земля (лесная подстилка + осенние листья + снег) спускается к озеру; лёд озера —
ground_ice_cracked чуть ниже берега. Святилище с рунными камнями на поляне, ели (рыжий tint биома)
и сухие ели, по кромке — прибрежные камни и льдины (pivot на уровне льда), камыш, сугробы,
брёвна, пни, ветки, грибы, сухая трава, папоротники.
Результат: previews/shore_scene_{forest_autumn,neutral,enchanted_glade}.png. Seed фиксирован.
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
ICE_Z = -0.35                                   # уровень льда озера
X0, X1, Y0, Y1 = -18.0, 14.0, -12.0, 12.0
BIOMES = ("forest_autumn", "neutral", "enchanted_glade")


def shore_x(y):
    """Линия берега: справа от неё — озеро."""
    return 3.0 + 2.2 * math.sin(y * 0.22) + 0.8 * math.sin(y * 0.6 + 1.0)


def height(x, y):
    d = x - shore_x(y)                          # < 0 — суша
    if d >= 0:
        return ICE_Z - 0.15
    k = min(max(-d / 1.6, 0.0), 1.0)
    k = k * k * (3 - 2 * k)
    return ICE_Z - 0.1 + (0.1 - ICE_Z) * k + 0.08 * noise.noise(Vector((x * 0.3, y * 0.3, 3.0))) * k


def place(name, x, y, rot_deg=0.0, cat=None, z=None):
    cat = cat or name.split("_")[0]
    if name.startswith("rock_shore"):
        cat = "rock"
    objs = pc.import_glb(os.path.join(ROOT, "raw", cat, name + ".glb"))
    for o in objs:
        o.location = (x, y, height(x, y) if z is None else z)
        o.rotation_mode = "XYZ"  # the glTF importer sets a quaternion: without this rotation_euler is ignored
        o.rotation_euler = (0, 0, math.radians(rot_deg))
    return objs


def terrain():
    step = 0.4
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
            d = co.x - shore_x(co.y)
            leaves = min(max(noise.noise(Vector((co.x * 0.18, co.y * 0.18, 1.0))) * 2.5 + 0.2, 0.0), 1.0)
            snow_n = noise.noise(Vector((co.x * 0.25, co.y * 0.25, 5.0))) * 2.0
            snow = min(max(snow_n * 0.6 + 0.9 + d * 0.22, 0.0), 1.0)       # снег к берегу и пятнами, мягко
            splat.data[li].color = (leaves * (1 - snow), snow, 0.0, 1.0)
    me.shade_smooth()
    o = bpy.data.objects.new("terrain", me)
    bpy.context.scene.collection.objects.link(o)
    mat, _ = style.splat_material("shore_splat", ["ground_forest_floor", "ground_leaves_autumn", "ground_snow"],
                                  tile_m=TILE)
    me.materials.append(mat)
    return o


def lake():
    """Лёд озера: крупные плиты (тайл ~10 м, как на рефе), пятна инея поверх.
    В игре так же: ground_ice_cracked крупнее земли + смешивание с ground_frost по шуму."""
    tile = 10.0
    step = 1.0
    xa, xb = shore_x(0) - 6.0, X1 + 12.0
    nx, ny = int((xb - xa) / step), int((Y1 - Y0) / step)
    verts, faces = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            verts.append((xa + i * step, Y0 + j * step, ICE_Z))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    me = bpy.data.meshes.new("lake")
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="UVMap")
    splat = me.color_attributes.new("Splat", "FLOAT_COLOR", "CORNER")
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co.x / tile, co.y / tile)
            f = min(max(noise.noise(Vector((co.x * 0.15, co.y * 0.15, 9.0))) * 1.6 + 0.35, 0.0), 1.0)
            splat.data[li].color = (f, 0.0, 0.0, 1.0)
    o = bpy.data.objects.new("lake", me)
    bpy.context.scene.collection.objects.link(o)
    mat, _ = style.splat_material("lake_ice", ["ground_ice_cracked", "ground_frost"], tile_m=tile)
    me.materials.append(mat)
    return o


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rng = random.Random(11)
    objs = [terrain(), lake()]
    # поляна со святилищем
    objs += place("ruin_shrine_01", -5.0, 1.0, 100)
    for name, x, y, r in (("ruin_runestone_01", -2.4, -1.6, 20), ("ruin_runestone_02", -2.6, 3.4, -30),
                          ("ruin_runestone_03", -7.8, -2.4, 60)):
        objs += place(name, x, y, r)
    # ели: плотно слева и сверху, сухие у берега
    trees = ["veg_spruce_L_01", "veg_spruce_M_01", "veg_spruce_XL_01", "veg_spruce_M_01", "veg_spruce_S_01"]
    for _ in range(40):
        x, y = rng.uniform(X0, 1.0), rng.uniform(Y0, Y1)
        if math.hypot(x + 5, y - 1) < 6.5 or x > shore_x(y) - 1.5:
            continue
        objs += place(rng.choice(trees), x, y, rng.uniform(0, 360), cat="veg")
    for x, y in ((1.0, 8.5), (0.5, -9.0), (shore_x(4.5) - 2.0, 4.5)):
        objs += place(rng.choice(["veg_spruce_dead_M_01", "veg_spruce_dead_L_01"]), x, y, rng.uniform(0, 360),
                      cat="veg")
    # кромка берега: камни в воде (pivot — уровень льда), льдины, камыш
    for y in (-10.5, -6.0, -1.5, 5.5, 9.5):
        objs += place(rng.choice(["rock_shore_S_01", "rock_shore_M_01", "rock_shore_L_01"]),
                      shore_x(y) + rng.uniform(0.3, 1.2), y, rng.uniform(0, 360), z=ICE_Z)
    for y in (-8.0, -3.5, 2.0, 7.5, 11.0):
        objs += place(rng.choice(["ice_chunk_S_01", "ice_chunk_M_01", "ice_chunk_L_01"]),
                      shore_x(y) + rng.uniform(1.5, 3.5), y, rng.uniform(0, 360), z=ICE_Z)
    for y in (-11.0, -7.0, -4.5, 0.5, 3.0, 8.0, 10.5):
        objs += place(rng.choice(["veg_reeds_M_01", "veg_reeds_L_01"]), shore_x(y) - 0.4, y,
                      rng.uniform(0, 360), cat="veg")
    # сугробы у берега и под елями
    # сугробы ставятся на снег (в игре — там, где сплат снега), иначе светлое пятно на подстилке
    for x, y, r in ((shore_x(-2.5) - 1.3, -2.5, 20), (shore_x(9.0) - 1.4, 9.0, 70), (shore_x(5.0) - 1.6, 5.0, -10)):
        objs += place(rng.choice(["snow_drift_M_01", "snow_drift_L_01"]), x, y, r, cat="snow")
    # мёртвое дерево, грибы, трава, папоротники
    for name, x, y, r in (("veg_log_L_01", -1.5, -5.0, 30), ("veg_log_M_01", -10.0, 6.5, -60),
                          ("veg_stump_M_01", -2.0, -8.0, 0), ("veg_stump_S_01", -9.5, -3.5, 40),
                          ("veg_branches_02", -3.5, -3.0, 10), ("veg_branches_01", 0.0, 2.0, 80),
                          ("veg_branches_03", -8.0, 9.0, 0), ("veg_mushroom_02", -1.8, -6.3, 0),
                          ("veg_mushroom_01", -9.0, -2.8, 0), ("rock_boulder_M_01", -12.0, -1.0, 15),
                          ("rock_boulder_S_02", -3.8, 5.6, 0), ("rock_pebbles_02", -4.0, -1.0, 0)):
        objs += place(name, x, y, r, cat="rock" if name.startswith("rock") else "veg")
    for _ in range(60):
        x, y = rng.uniform(-13, shore_x(0) - 1.0), rng.uniform(Y0 + 1, Y1 - 1)
        if math.hypot(x + 5, y - 1) < 2.8 or x > shore_x(y) - 0.8:
            continue
        objs += place(rng.choice(["veg_grass_clump_03", "veg_grass_clump_04", "veg_grass_clump_03",
                                  "veg_fern_M_01", "veg_fern_S_01"]), x, y, rng.uniform(0, 360), cat="veg")

    pc.vertex_color_multiply()
    pc.triplanar_preview()
    pc.tiling_preview()
    style.bend_foliage_material(objs)
    for o in objs:
        if o.name.startswith("veg_grass") or o.name.startswith("veg_fern") or o.name.startswith("veg_reeds"):
            o.visible_shadow = False            # как в игре: трава теней не отбрасывает (docs/DEFORM.md)

    bpy.ops.mesh.primitive_plane_add(size=1, location=(-2.0, 0, 0))
    box = bpy.context.object
    box.scale = (26, 22, 1)
    bpy.ops.object.transform_apply(scale=True)
    box.hide_render = True
    bpy.context.view_layer.update()
    os.makedirs(os.path.join(ROOT, "previews"), exist_ok=True)
    for biome in BIOMES:
        cam = style.preview_scene(biome, resolution=(1280, 960))
        style.frame_objects([box], cam, margin=1.0)
        style.apply_biome_tint(biome)
        bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", f"shore_scene_{biome}.png")
        bpy.ops.render.render(write_still=True)
        print("preview shore", biome)


main()
