"""Сборная сцена деревни из готовых ассетов raw/ — проверка в духе рефа village_overview.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_village.py

Площадь с костром и лавками по кругу, дома лицом к площади, частокол с воротами и
башнями на юге, вышка, ели по краю. Свет — биом village (и neutral для сравнения).
Результат: previews/village_scene_<биом>.png. Сцена фиксирована (seed), в игру не идёт.
"""
import json
import math
import os
import random
import sys

import bpy

sys.path.append(os.path.dirname(__file__))
sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import preview_category as pc  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
_cache = {}


def place(name, x, y, rot_deg=0.0, cat=None):
    cat = cat or name.split("_")[0]
    objs = pc.import_glb(os.path.join(ROOT, "raw", cat, name + ".glb"))
    for o in objs:
        o.location = (x, y, 0)
        o.rotation_mode = "XYZ"
        o.rotation_euler = (0, 0, math.radians(rot_deg))
    return objs


def ground(set_id, size, loc=(0, 0, 0), disc=False):
    gd = os.path.join(ROOT, "raw", "ground", set_id)
    tile = 1024 / style.load()["texel_density_px_per_m"]["terrain"]
    if disc:
        bpy.ops.mesh.primitive_circle_add(vertices=48, radius=size / 2, fill_type="NGON", location=loc)
        g = bpy.context.object
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.uv.cube_project(cube_size=tile)
        bpy.ops.object.mode_set(mode="OBJECT")
    else:
        bpy.ops.mesh.primitive_plane_add(size=size, location=loc)
        g = bpy.context.object
        for uv in g.data.uv_layers.active.data:
            uv.uv = (uv.uv[0] * size / tile, uv.uv[1] * size / tile)
    preset = json.load(open(os.path.join(gd, f"{set_id}.json")))["preset"]
    g.data.materials.append(style.material("ground_" + set_id, preset,
                                           albedo=os.path.join(gd, f"{set_id}_albedo.png"),
                                           normal=os.path.join(gd, f"{set_id}_normal.png"),
                                           orm=os.path.join(gd, f"{set_id}_orm.png")))
    return g


def facing_center(r, deg):
    t = math.radians(deg)
    return r * math.cos(t), r * math.sin(t), deg - 90


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rng = random.Random(7)
    objs = []
    # площадь
    objs += place("prop_campfire_01", 0, 0)
    for i, deg in enumerate((25, 70, 115, 160, 200, 340)):
        x, y, r = facing_center(7.3, deg)
        objs += place("bld_market_stall_0%d" % (1 + i % 2), x, y, r)
    for name, x, y, r in (("prop_barrel_02", 3.2, -4.6, 30), ("prop_crate_02", -4.2, -4.0, -20),
                          ("prop_sack_01", 8.4, 1.5, 0), ("prop_cart_01", -9.0, -3.0, 70),
                          ("prop_bench_01", 2.0, 2.6, 180), ("prop_bench_01", -2.4, 2.2, 200),
                          ("prop_well_01", 10.5, -6.5, 20), ("prop_barrel_01", -8.0, 4.5, 0),
                          ("prop_crate_01", 7.5, 4.8, 15), ("prop_signpost_01", 2.6, -10.5, 0)):
        objs += place(name, x, y, r)
    # дома лицом к площади
    for name, r, deg in (("bld_tavern_L_01", 17, 90), ("bld_house_L_01", 17, 45), ("bld_house_M_01", 17, 135),
                         ("bld_house_M_02", 16, 180), ("bld_house_S_01", 15, 0), ("bld_house_M_01", 17, 215),
                         ("bld_house_L_01", 17, 325), ("bld_shed_M_01", 22, 160), ("bld_shed_S_01", 21, 20),
                         ("bld_house_S_01", 24, 110), ("bld_house_M_02", 25, 65)):
        x, y, rr = facing_center(r, deg)
        objs += place(name, x, y, rr + rng.uniform(-6, 6))
    for x, y in ((-3.0, 9.0), (3.0, 9.0)):
        objs += place("prop_torch_pole_01", x, y)
    for x in (-1.6, 1.6):
        objs += place("prop_lantern_01", x, -14.0, 0 if x < 0 else 180)
    # частокол на юге: башни, ворота, модули по 4 м
    yw = -26.0
    for x in range(-22, 23, 4):
        if x in (-10, -6, 6, 10, -2, 2):
            continue
        objs += place("bld_palisade_broken_01" if x == 18 else "bld_palisade_straight_01", x, yw)
    for x in (-8, 8):
        objs += place("bld_tower_01", x, yw)
    objs += place("bld_palisade_straight_01", -4, yw)
    objs += place("bld_palisade_straight_01", 4, yw)
    objs += place("bld_gate_01", 0, yw)
    objs += place("bld_gate_leaf_01", -1.98, yw, 95)
    for o in place("bld_gate_leaf_01", 1.98, yw, 0):
        o.scale = (-1, 1, 1)
        o.rotation_euler = (0, 0, math.radians(-95))
        objs.append(o)
    objs += place("bld_watchtower_01", -21, 6, 0)
    for x in (-22, 22):
        objs += place("bld_palisade_corner_01", x, yw, 0 if x > 0 else 90)
    # ели и кусты по краю
    trees = ["veg_spruce_L_01", "veg_spruce_M_01", "veg_spruce_XL_01", "veg_spruce_S_01", "veg_spruce_dead_M_01"]
    for i in range(26):
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(30, 38)
        x, y = r * math.cos(a), r * math.sin(a)
        if y < -24:
            y = rng.uniform(-36, -31)
        objs += place(rng.choice(trees), x, y, rng.uniform(0, 360), cat="veg")
    for i in range(14):
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(19, 26)
        objs += place(rng.choice(["veg_bush_M_01", "veg_bush_S_01", "veg_fern_M_01", "veg_grass_clump_02"]),
                      r * math.cos(a), r * math.sin(a), rng.uniform(0, 360), cat="veg")

    pc.vertex_color_multiply()
    pc.triplanar_preview()
    pc.tiling_preview()
    ground("ground_grass_short", 90)
    ground("ground_dirt_path", 30, loc=(0, -14, 0.005), disc=True)
    ground("ground_cobble", 24, loc=(0, 0, 0.01), disc=True)

    bpy.context.view_layer.update()
    focus = [o for o in objs if not o.name.startswith("veg_")]
    for biome in ("village", "neutral"):
        cam = style.preview_scene(biome, resolution=(1600, 1000))
        style.frame_objects(focus, cam, margin=0.95)
        style.apply_biome_tint(biome)
        bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", f"village_scene_{biome}.png")
        bpy.ops.render.render(write_still=True)
        print("preview village_scene", biome)


main()
