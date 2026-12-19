"""Сцены регионов рядом с рефами из ассетов raw/: мотив смолы (итерация 3б, шаг Б2) — Tarwell и Pitchwood,
ярус II (шаг Б3) — Hornwood, Rimewater, Scorch.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_tar_scenes.py [-- tarwell|pitchwood|hornwood|...]

tarwell   двор Old Number One (реф docs/refs/biomes/tarwell_dusk.jpg, биом village): вышка с воротом над
          устьем, труба уходит на запад (прямые, колено, опоры, задвижка), штабель бочек, смоляные
          карманы, мощёная площадка с костром, дом, частокол с воротами, ели за ним
pitchwood ельник (реф pitchwood_night.jpg, биом cursed_forest): сломанная вышка с котлом, прорванная
          труба, смоляные карманы, стоянка лесорубов (сарай, брёвна, пни), валуны, папоротник
hornwood  дубрава сатиров (реф hornwood_day.jpg, биом forest): землянка под дубом, дом в дупле, лагерь
          охотников (две палатки, стойка трофеев, костёр, ящики), тропа, дубы и ели, папоротник, корни
rimewater замёрзшее озеро (реф rimewater_day.jpg, биом forest_autumn): колокольня во льду, часовня
          на берегу, панцири Husks, рунный камень, ели, береговые камни, сугробы
scorch    пепелище (реф scorch_day.jpg, биом ash_heath): сгоревшая перегонка, обугленные ели, сухостой,
          валежник, валуны; земля — ground_ash (угли — маска, в превью не светятся)
Кадр — игровая камера (style.json → camera), ширина ~18 м, портрет как у рефа.
Результат: previews/world_<сцена>_<биом>.png (без LUT) и previews/world_<сцена>_vs_ref.png
(кадр с LUT биома | реф). Seed фиксирован.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector, noise

sys.path.append(os.path.dirname(__file__))
sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import lut_io  # noqa: E402
import preview_category as pc  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
TILE = 1024 / style.load()["texel_density_px_per_m"]["terrain"]
X0, X1, Y0, Y1 = -14.0, 14.0, -16.0, 18.0
RES = (900, 1280)


def height(x, y):
    return 0.08 * noise.noise(Vector((x * 0.25, y * 0.25, 3.0)))


def place(name, x, y, rot_deg=0.0, z=None):
    cat = name.split("_")[0]
    objs = pc.import_glb(os.path.join(ROOT, "raw", cat, name + ".glb"))
    for o in objs:
        o.location = (x, y, height(x, y) if z is None else z)
        o.rotation_mode = "XYZ"           # импортёр glTF ставит кватернион — иначе rotation_euler не действует
        o.rotation_euler = (0, 0, math.radians(rot_deg))
    return objs


def terrain(sets, weights):
    """Сетка земли со сплатом: sets — 4 набора raw/ground (база + R, G, B), weights(x, y) → (r, g, b)."""
    step = 0.35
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
            r, g, b = weights(co.x, co.y)
            splat.data[li].color = (r, g, b, 1.0)
    me.shade_smooth()
    o = bpy.data.objects.new("terrain", me)
    bpy.context.scene.collection.objects.link(o)
    mat, _ = style.splat_material("tar_splat", sets, tile_m=TILE)
    me.materials.append(mat)
    return o


def clamp01(v):
    return min(max(v, 0.0), 1.0)


# --- Tarwell -------------------------------------------------------------------------------

def tarwell(rng):
    def w(x, y):
        mud = clamp01(1.6 - math.hypot(x + 0.5, y) / 3.2) + clamp01(1 - abs(y) / 1.3) * (x < 0) * 0.8
        cob = clamp01((5.5 - math.hypot(x - 8.0, y - 4.0)) / 1.2)
        path = clamp01(1 - abs(x + 4.5 + 2.0 * math.sin(y * 0.18)) / 1.8) * (y > 4)
        mud *= 1 - cob
        n = noise.noise(Vector((x * 0.4, y * 0.4, 7.0))) * 0.3
        return clamp01(mud + n), cob, clamp01(path - cob) * (1 - clamp01(mud))
    terrain(["ground_grass_short", "ground_mud_wet", "ground_cobble", "ground_dirt_path"], w)
    o = []
    o += place("prop_derrick_01", 0.0, 0.0, 0)
    # труба от устья на запад: прямая, задвижка, колено на юг; опоры под стыками
    o += place("prop_pipe_straight_01", -2.6, 0.0, 0)        # входит в оголовок устья
    o += place("prop_pipe_valve_01", -6.1, 0.0, 0)
    o += place("prop_pipe_elbow_01", -9.6, 0.0, 180)         # вход с +X, выход в −Y
    for x in (-4.35, -7.85):
        o += place("prop_pipe_support_01", x, 0.0, 90)
    o += place("prop_barrel_stack_01", 3.6, -1.8, 15)
    o += place("prop_seep_pocket_S_01", 1.8, -3.2, 40)
    o += place("prop_seep_pocket_S_01", -2.5, -2.6, 200)
    o += place("prop_crate_02", -1.8, 3.6, 20)
    o += place("prop_barrel_01", 2.3, 3.4, 0)
    # площадка у дома: костёр, скамья, дом, бочки
    o += place("prop_campfire_01", 8.0, 3.4, 0)
    o += place("prop_bench_01", 10.4, 2.2, 80)
    o += place("bld_house_M_01", 9.5, 10.5, 180)
    o += place("prop_barrel_02", 5.3, 7.3, 30)
    o += place("prop_crate_01", 12.0, 5.8, 10)
    # частокол с воротами на севере, факелы, ели за ним
    for x in (-12.0, -8.0, 0.5, 4.5):
        o += place("bld_palisade_straight_01", x, 13.5, 0)
    o += place("bld_gate_01", -3.6, 13.5, 0)
    for x in (-6.6, -0.6):
        o += place("prop_torch_pole_01", x, 12.4, 0)
    for x, y in ((-12, 17), (-6, 16.5), (1, 17.5), (7, 16.8), (12.5, 16.5)):
        o += place(rng.choice(["veg_spruce_L_01", "veg_spruce_XL_01", "veg_spruce_M_01"]), x, y, rng.uniform(0, 360))
    # мелочь: трава, папоротник, камни по краям двора
    for _ in range(40):
        x, y = rng.uniform(-13, 13), rng.uniform(-15, 12)
        if math.hypot(x, y) < 4.5 or math.hypot(x - 8, y - 4) < 5 or abs(y) < 1.2 and x < 0:
            continue
        o += place(rng.choice(["veg_grass_clump_01", "veg_grass_clump_02", "veg_fern_S_01", "rock_boulder_S_01"]),
                   x, y, rng.uniform(0, 360))
    return o, (1.5, 3.5), "village", "docs/refs/biomes/tarwell_dusk.jpg"


# --- Pitchwood -----------------------------------------------------------------------------

def pitchwood(rng):
    def w(x, y):
        mud = clamp01(1.3 - math.hypot(x - 1.0, y + 1.0) / 3.0) + clamp01(1.2 - math.hypot(x + 6, y - 6) / 2.2)
        path = clamp01(1 - abs(x - 5.5 - 2.0 * math.sin(y * 0.15)) / 1.6)
        peb = clamp01(noise.noise(Vector((x * 0.3, y * 0.3, 9.0))) * 2.5 - 0.2) * (1 - path)
        return clamp01(mud) * (1 - path), peb * (1 - clamp01(mud)), path
    terrain(["ground_forest_floor", "ground_mud_wet", "ground_pebbles", "ground_dirt_path"], w)
    o = []
    o += place("prop_derrick_broken_01", 0.0, 0.0, 20)
    o += place("prop_pipe_straight_01", -6.0, -5.5, 0)
    o += place("prop_pipe_burst_01", -2.5, -5.5, 0)
    o += place("prop_pipe_support_01", -4.25, -5.5, 90)
    o += place("prop_seep_pocket_L_01", -6.0, 6.0, 0)
    o += place("prop_seep_pocket_S_01", 3.2, -4.0, 70)
    o += place("prop_seep_pocket_S_01", -9.0, 1.0, 160)
    # стоянка лесорубов
    o += place("bld_shed_S_01", 8.5, 9.5, 200)
    o += place("veg_log_L_01", 6.0, 5.0, 30)
    o += place("veg_log_M_01", 9.5, 4.5, 70)
    o += place("veg_stump_M_01", 3.5, 8.5, 0)
    o += place("prop_campfire_01", 5.5, 11.5, 0)
    o += place("prop_barrel_01", 11.0, 7.0, 0)
    # лес: ели густо, кроме поляны и тропы; сухие ели; валуны и папоротник
    for _ in range(60):
        x, y = rng.uniform(-14, 14), rng.uniform(-16, 18)
        if math.hypot(x, y) < 7.5 or math.hypot(x - 7, y - 8) < 5.5 or abs(x - 5.5 - 2 * math.sin(y * 0.15)) < 2.2 \
                or math.hypot(x + 6, y - 6) < 3 or abs(y + 5.5) < 1.5 and x < 1:
            continue
        kind = rng.choices(["veg_spruce_M_01", "veg_spruce_L_01", "veg_spruce_S_01", "veg_spruce_dead_M_01"],
                           [3, 2, 1, 1])[0]
        o += place(kind, x, y, rng.uniform(0, 360))
    for name, x, y in (("rock_boulder_M_01", -3.5, 3.5), ("rock_boulder_L_01", 10.5, -6.0),
                       ("rock_boulder_S_02", -10.0, -8.0)):
        o += place(name, x, y, rng.uniform(0, 360))
    for _ in range(45):
        x, y = rng.uniform(-13, 13), rng.uniform(-15, 16)
        if math.hypot(x, y) < 3.5 or abs(x - 5.5 - 2 * math.sin(y * 0.15)) < 1.0 or math.hypot(x + 6, y - 6) < 2.4:
            continue
        o += place(rng.choice(["veg_fern_M_01", "veg_fern_S_01", "veg_branches_03", "veg_grass_clump_03"]),
                   x, y, rng.uniform(0, 360))
    return o, (1.0, 2.0), "cursed_forest", "docs/refs/biomes/pitchwood_night.jpg"


# --- Hornwood (ярус II) ----------------------------------------------------------------------

def scatter(o, rng, n, names, area, keep_out, weights=None):
    """n попыток поставить случайную модель из names в прямоугольник area, кроме зон keep_out(x, y)."""
    for _ in range(n):
        x, y = rng.uniform(area[0], area[1]), rng.uniform(area[2], area[3])
        if keep_out(x, y):
            continue
        name = rng.choices(names, weights or [1] * len(names))[0]
        o += place(name, x, y, rng.uniform(0, 360))


def hornwood(rng):
    def path_x(y):
        return -0.5 + 2.2 * math.sin(y * 0.18 + 0.6)

    def w(x, y):
        path = clamp01(1.2 - abs(x - path_x(y)) / 1.3) + clamp01(1.3 - math.hypot(x - 2.5, y + 1.0) / 2.6) \
            + clamp01(1.2 - math.hypot(x + 3.5, y - 4.0) / 1.8)
        moss = clamp01(noise.noise(Vector((x * 0.25, y * 0.25, 2.0))) * 2.2 + 0.1) * (1 - clamp01(path))
        grass = clamp01(noise.noise(Vector((x * 0.2, y * 0.2, 5.0))) * 2.0 + 0.3) * (1 - clamp01(path)) * 0.8
        return moss, clamp01(path), grass
    terrain(["ground_forest_floor", "ground_moss", "ground_dirt_path", "ground_grass_short"], w)
    o = []
    # землянка у дуба, загон, дом в дупле дальше по тропе
    o += place("bld_satyr_hollow_01", -4.0, 7.5, 0)
    o += place("veg_oak_L_02", -4.7, 10.1, 40)        # живой дуб из обломанного ствола землянки
    o += place("bld_fence_straight_01", 0.2, 5.0, 90)
    o += place("bld_fence_corner_01", 0.2, 8.5, 0)
    o += place("bld_satyr_hollow_02", 6.5, 12.5, -30)
    # лагерь охотников
    o += place("bld_tent_01", 4.6, 0.8, -8)
    o += place("prop_campfire_01", 2.2, -1.6, 0)
    o += place("prop_trophy_rack_01", 4.4, -4.2, 12)
    o += place("prop_crate_01", 2.0, 1.6, 20)
    o += place("prop_sack_01", 2.8, 0.6, 0)
    o += place("bld_tent_02", 8.6, -2.0, 25)
    o += place("prop_chalice_01", -5.5, -7.5, 0)
    for k in range(5):     # кольцо грабов вокруг чаши — молодые дубы
        a = 2 * math.pi * k / 5 + 0.3
        o += place("veg_oak_S_01", -5.5 + math.cos(a) * 2.8, -7.5 + math.sin(a) * 2.8, rng.uniform(0, 360))
    for x, y, n in ((-9.0, 11.0, "veg_oak_L_01"), (9.5, 4.5, "veg_oak_L_02"), (-9.5, 0.5, "veg_oak_M_01"),
                    (8.5, -9.5, "veg_oak_M_01")):
        o += place(n, x, y, rng.uniform(0, 360))
    for x, y in ((-10.0, -5.5), (1.5, 15.0), (11.5, 14.0), (-1.0, -13.5), (11.0, -14.0), (-10.5, 16.0)):
        o += place(rng.choice(["veg_spruce_L_01", "veg_spruce_M_01", "veg_spruce_XL_01"]), x, y, rng.uniform(0, 360))
    for name, x, y in (("veg_log_L_01", -8.0, -2.5), ("veg_roots_02", -2.5, -10.0), ("veg_roots_01", 7.5, 7.0),
                       ("rock_boulder_M_01", -7.5, 3.5), ("rock_boulder_M_02", 1.5, 10.5),
                       ("rock_boulder_S_02", 9.0, 1.0), ("veg_stump_M_01", 1.5, -7.0)):
        o += place(name, x, y, rng.uniform(0, 360))

    def busy(x, y):
        return (abs(x - path_x(y)) < 1.4 or math.hypot(x + 4, y - 7.5) < 4.6 or math.hypot(x - 6.5, y - 12.5) < 3.4
                or math.hypot(x - 4.5, y + 1.2) < 4.0 or math.hypot(x - 8.6, y + 2) < 2.0
                or math.hypot(x + 5.5, y + 7.5) < 1.4)
    scatter(o, rng, 90, ["veg_fern_M_01", "veg_fern_S_01", "veg_fern_L_01", "veg_flower_02", "veg_groundcover_01",
                         "veg_grass_clump_01", "veg_mushroom_01", "veg_branches_01"], (-11, 11, -14, 16), busy,
            [3, 3, 1, 1, 2, 2, 1, 1])
    return o, (0.0, 1.5), "forest", "docs/refs/biomes/hornwood_day.jpg"


# --- Rimewater (ярус II) ---------------------------------------------------------------------

def shore(x, y):
    """> 0 — берег (суша), < 0 — лёд: береговая линия по диагонали, мыс к центру."""
    return (x - y) * 0.55 + 4.0 + 1.5 * math.sin(y * 0.3) + noise.noise(Vector((x * 0.3, y * 0.3, 4.0))) * 1.2


def rimewater(rng):
    def w(x, y):
        land = clamp01(shore(x, y) / 1.2)
        snow = clamp01(noise.noise(Vector((x * 0.35, y * 0.35, 6.0))) * 2.5 - 0.1) * land
        frost = clamp01(1 - abs(shore(x, y)) / 1.5)
        return land * (1 - snow), clamp01(snow + frost * 0.6), 0.0
    terrain(["ground_ice_cracked", "ground_grass_dry", "ground_snow", "ground_pebbles"], w)
    o = []
    o += place("prop_bell_spire_01", -5.5, 10.0, 0, z=0.0)
    o += place("bld_chapel_S_01", 4.5, 7.0, -15)
    o += place("prop_husk_shell_01", -1.5, -1.5, 35)
    o += place("prop_husk_shell_02", 5.0, -6.5, -60)
    o += place("ruin_runestone_01", 5.5, 0.5, 0)
    for x, y in ((9.5, 11.5), (10.0, 4.5), (1.5, 13.0), (-5.0, -10.0), (9.5, -9.5), (-4.5, -4.5)):
        if shore(x, y) > 1.0:
            o += place(rng.choice(["veg_spruce_L_01", "veg_spruce_M_01", "veg_spruce_XL_01"]), x, y,
                       rng.uniform(0, 360))
    for _ in range(26):       # береговые камни по кромке
        x, y = rng.uniform(-14, 14), rng.uniform(-16, 18)
        if abs(shore(x, y)) < 0.8 and math.hypot(x - 4.5, y - 7) > 4:
            o += place(rng.choice(["rock_shore_M_01", "rock_shore_S_01", "rock_shore_L_01"]), x, y,
                       rng.uniform(0, 360))
    for _ in range(14):
        x, y = rng.uniform(-14, 0), rng.uniform(-16, 18)
        if shore(x, y) < -2 and math.hypot(x + 5.5, y - 10) > 4:
            o += place(rng.choice(["ice_chunk_S_01", "ice_chunk_M_01"]), x, y, rng.uniform(0, 360), z=0.0)

    def busy(x, y):
        return (shore(x, y) < 0.8 or math.hypot(x - 4.5, y - 7) < 5.0 or math.hypot(x + 1.5, y + 1.5) < 3.0
                or math.hypot(x - 5, y + 6.5) < 3.0)
    scatter(o, rng, 60, ["veg_grass_clump_04", "veg_grass_clump_03", "snow_drift_M_01", "veg_fern_S_01",
                         "rock_boulder_S_01"], (-14, 14, -16, 18), busy, [4, 2, 1, 1, 1])
    return o, (1.0, 2.0), "forest_autumn", "docs/refs/biomes/rimewater_day.jpg"


# --- The Scorch (ярус II) ---------------------------------------------------------------------

def scorch(rng):
    def w(x, y):
        rust = clamp01(noise.noise(Vector((x * 0.18, y * 0.18, 8.0))) * 2.2 - 0.25) * 0.8
        grav = clamp01(1.3 - math.hypot(x, y - 2) / 5.0) * 0.8
        grass = clamp01(noise.noise(Vector((x * 0.4, y * 0.4, 11.0))) * 3.0 - 1.0)
        return rust * (1 - grav), grav, grass * (1 - grav)
    terrain(["ground_ash", "ground_dirt_path", "ground_gravel", "ground_grass_dry"], w)
    o = []
    o += place("bld_still_ruin_01", 0.0, 2.0, 0)

    def busy(x, y):
        return math.hypot(x, y - 2) < 6.0
    scatter(o, rng, 28, ["veg_tree_charred_M_01", "veg_tree_charred_L_01", "veg_spruce_dead_M_01",
                         "veg_tree_dead_M_01"], (-14, 14, -16, 18), busy, [4, 3, 1, 1])
    scatter(o, rng, 30, ["veg_log_M_01", "veg_stump_M_01", "rock_boulder_M_01", "rock_boulder_S_02",
                         "veg_branches_03", "veg_grass_clump_03", "veg_fern_S_01"], (-14, 14, -16, 18), busy,
            [2, 2, 1, 2, 2, 3, 1])
    return o, (0.5, 1.5), "ash_heath", "docs/refs/biomes/scorch_day.jpg"


SCENES = {"tarwell": tarwell, "pitchwood": pitchwood, "hornwood": hornwood, "rimewater": rimewater, "scorch": scorch}
SEEDS = {"tarwell": 31, "pitchwood": 47, "hornwood": 53, "rimewater": 59, "scorch": 61}


def render(name, fn):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    objs, center, biome, ref = fn(random.Random(SEEDS[name]))
    pc.vertex_color_multiply()
    pc.triplanar_preview()
    pc.tiling_preview()
    style.bend_foliage_material(objs)
    for o in objs:
        if any(o.name.startswith(p) for p in ("veg_grass", "veg_fern", "veg_branches")):
            o.visible_shadow = False
    bpy.ops.mesh.primitive_plane_add(size=1, location=(center[0], center[1], 0))
    box = bpy.context.object
    box.scale = (20, 28, 1)
    box.hide_render = True
    bpy.context.view_layer.update()
    cam = style.preview_scene(biome, resolution=RES)
    style.frame_objects([box], cam, margin=0.72)
    style.apply_biome_tint(biome)
    if hasattr(bpy.context.scene.eevee, "use_raytracing"):
        bpy.context.scene.eevee.use_raytracing = True
    out = os.path.join(ROOT, "previews", f"world_{name}_{biome}.png")
    bpy.context.scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    B = style.load()["biomes"][biome]
    frame = lut_io.read_rgb(out)
    graded = lut_io.apply_cube(frame, lut_io.read_cube(os.path.join(ROOT, "raw", "lut", B["lut"] + ".cube")))
    sheet = lut_io.side_by_side([graded, lut_io.read_rgb(os.path.join(ROOT, ref))], 900)
    lut_io.write_rgb(os.path.join(ROOT, "previews", f"world_{name}_vs_ref.png"), sheet)
    print("сцена", name, biome, "→", os.path.relpath(out, ROOT))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, fn in SCENES.items():
        if argv and name not in argv:
            continue
        render(name, fn)


main()
