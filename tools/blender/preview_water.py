"""Превью воды: река с водопадом с обрыва, омутом, мостом и причалом — шейдер как в игре.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_water.py [-- --anim [биом] | --biomes b1 b2 ...]

Кадры: previews/water_<биом>.png для neutral, village, enchanted_glade, forest_autumn.
--anim: previews/water_<биом>.mp4 (96 кадров, 4 с; рябь, пена, струя, каустика и флипбуки движутся).

Сцена (Blender Z-up, м): ряд cliff_module_high по y = 6 (лицом к −Y, к камере),
плато z = 5.5 с ручьём к кромке, водопад water_waterfall_L_01 в x = 0, омут под ним,
река течёт к −Y и изгибается, деревянный мост bld_bridge_wood_01 через реку,
причал, лодка, камни, ели. Земля — сплат (трава / мокрая грязь / галька), дно с каустикой.
Глубина воды и пена у водопада и камней запекаются в атрибуты сетки воды
(в игре глубина берётся из буфера глубины, пена — маской).
"""
import math
import os
import sys

import bpy
import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
sys.path.append(os.path.dirname(__file__))
import style  # noqa: E402
from preview_category import import_glb, triplanar_preview, tiling_preview, vertex_color_multiply  # noqa: E402

ROOT = style._ROOT
H = 5.5                 # высота обрыва (cliff_module_high)
CLIFF_Y = 6.0
WL = -0.3               # уровень воды внизу
WL_UP = H + 0.03        # уровень ручья на плато = верх ленты водопада
X0, X1, Y0, Y1 = -16.0, 16.0, -19.0, 13.0
STEP = 0.25
POOL = (0.0, 2.6, 3.9)  # центр x, y и радиус омута
BRIDGE_Y = -6.5
BRIDGE_ROT = 0.0        # пролёт bld_bridge_wood_01 вдоль X — поперёк реки
DOCK_Y = -12.0
BIOMES = ("neutral", "village", "enchanted_glade", "forest_autumn")


def xc(y):
    """Осевая линия реки ниже омута."""
    return 1.4 * math.sin((y - BRIDGE_Y) * 0.32) if y < POOL[1] else 0.0


def half_w(y):
    return 2.3 + 0.5 * math.sin(y * 0.7)


def _ss(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


rng = np.random.default_rng(5)
NOISE = rng.normal(size=(64, 64))


def noise(x, y):
    i, j = int((x - X0) * 1.3) % 64, int((y - Y0) * 1.3) % 64
    return float(NOISE[j, i])


def height(x, y):
    """Высота земли без шума; возвращает (h, вода над ней: 'low' | 'up' | None)."""
    if y > CLIFF_Y + 0.9:                       # плато с ручьём (ступень спрятана за модулями обрыва)
        d = abs(x)
        ch = 0.62 * (1 - _ss(0.9, 1.6, d))
        return H + 0.12 - ch, "up"
    if y > CLIFF_Y - 0.6:                       # внутри модулей обрыва: ниже земли, не видно
        return -0.5, "none"
    # омут
    dp = math.hypot((x - POOL[0]) / 1.15, y - POOL[1])
    pool = 1.9 * (1 - _ss(POOL[2] - 1.8, POOL[2], dp))
    # река (ниже омута)
    if y < POOL[1]:
        d = abs(x - xc(y))
        hw = half_w(y)
        river = 1.35 * (1 - _ss(hw - 1.4, hw + 0.4, d))
    else:
        river = 0.0
    return -max(pool, river), "low"


def build_terrain():
    nx, ny = int((X1 - X0) / STEP) + 1, int((Y1 - Y0) / STEP) + 1
    verts, splat, uw = [], [], []
    for j in range(ny):
        y = Y0 + j * STEP
        for i in range(nx):
            x = X0 + i * STEP
            h, zone = height(x, y)
            n = noise(x, y)
            h += 0.06 * n
            wl = WL_UP if zone == "up" else WL
            under = wl - h
            verts.append((x, y, h))
            # сплат: R — мокрая грязь у уреза, G — галька на дне
            if zone == "none":
                under = -0.3                     # под модулями обрыва — обычная земля
            r = _ss(0.45, 0.05, abs(under + 0.05)) * 0.9
            g = _ss(-0.05, 0.35, under) + (0.0 if zone == "up" else 0.25 * _ss(0.7, 1.4, n) * _ss(0.4, -0.2, -under))
            splat.append((min(r, 1.0), min(g, 1.0), 0.0, 1.0))
            uw.append(under)
    faces = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            faces.append((a, a + 1, a + nx + 1, a + nx))
    me = bpy.data.meshes.new("terrain")
    me.from_pydata(verts, [], faces)
    uvl = me.uv_layers.new(name="UVMap")
    ca = me.color_attributes.new("Splat", "FLOAT_COLOR", "POINT")
    at = me.attributes.new("Under", "FLOAT", "POINT")
    ca.data.foreach_set("color", np.array(splat, np.float32).ravel())
    at.data.foreach_set("value", np.array(uw, np.float32))
    co = np.array(verts, np.float32)
    li = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", li)
    uvl.data.foreach_set("uv", (co[li, :2] / 4.0).ravel())
    me.shade_smooth()
    obj = bpy.data.objects.new("terrain", me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def terrain_material(obj, biome):
    mat, bsdf = style.splat_material("terrain_" + biome, ["ground_grass_short", "ground_mud_wet", "ground_pebbles"])
    nt = mat.node_tree
    # мокрое: ниже уреза и полоса над ним темнее и глаже (в игре — то же по высоте над водой)
    under = style._attr(nt, "Under")
    wet = style._math(nt, "SUBTRACT", 1.0, style._math(nt, "DIVIDE", style._math(nt, "MULTIPLY", under, -1.0), 0.3),
                      clamp=True)
    link = next(l for l in nt.links if l.to_socket == bsdf.inputs["Base Color"])
    dark = style._mix_rgb(nt, style._math(nt, "MULTIPLY", wet, 0.45), link.from_socket, (0.0, 0.0, 0.0, 1.0))
    # каустика на дне: свет солнца × маска × затухание по глубине
    W = style.load()
    cs = style._img(nt, os.path.join(ROOT, "raw", "water", "water_caustics.png"))
    co = nt.nodes.new("ShaderNodeTexCoord")
    t = style._time(nt)
    uv = style._vmath(nt, "ADD", style._vmath(nt, "SCALE", co.outputs["Object"], scale=1 / 1.6),
                      style._comb(nt, style._math(nt, "MULTIPLY", t, 0.03), style._math(nt, "MULTIPLY", t, -0.05), 0.0))
    nt.links.new(uv, cs.inputs["Vector"])
    att = style._math(nt, "MULTIPLY",
                      style._math(nt, "EXPONENT", style._math(nt, "DIVIDE", style._math(nt, "MULTIPLY", under, -1.0), 1.2)),
                      style._math(nt, "MULTIPLY", under, 8.0, clamp=True))
    sun = style.hex_to_linear(W["biomes"][biome]["lighting"]["sun"])
    k = 0.9 * W["biomes"][biome]["lighting"]["sun_intensity"]
    caus = style._mix_rgb(nt, 1.0, cs.outputs["Color"], (sun[0] * k, sun[1] * k, sun[2] * k, 1.0), "MULTIPLY")
    caus = style._mix_rgb(nt, att, (0, 0, 0, 1), caus)
    nt.links.new(dark, bsdf.inputs["Base Color"])
    nt.links.new(caus, bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0
    obj.data.materials.clear()
    obj.data.materials.append(mat)


FOAM_SPOTS = []     # (x, y, радиус, сила)


def build_water(level, zone, name):
    nx, ny = int((X1 - X0) / STEP) + 1, int((Y1 - Y0) / STEP) + 1
    idx = {}
    verts, depth, foam, uvs = [], [], [], []
    keep = np.zeros((ny, nx), bool)
    for j in range(ny):
        y = Y0 + j * STEP
        for i in range(nx):
            x = X0 + i * STEP
            h, z = height(x, y)
            keep[j, i] = z == zone and h + 0.06 * noise(x, y) < level - 0.02
    faces = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            if keep[j:j + 2, i:i + 2].any():
                q = []
                for (jj, ii) in ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)):
                    if (jj, ii) not in idx:
                        x, y = X0 + ii * STEP, Y0 + jj * STEP
                        ye = y
                        if zone == "up" and y < CLIFF_Y + 0.9:
                            y = CLIFF_Y - 0.25          # передний край ручья — на кромке водопада
                            ye = CLIFF_Y + 1.0
                        h, _ = height(x, ye)
                        h += 0.06 * noise(x, y)
                        idx[(jj, ii)] = len(verts)
                        verts.append((x, y, level))
                        depth.append(level - h)
                        f = 0.0
                        for (fx, fy, fr, fk) in FOAM_SPOTS:
                            f = max(f, fk * (1 - _ss(fr * 0.3, fr, math.hypot(x - fx, y - fy))))
                        foam.append(f)
                        uvs.append((x - xc(y), y))
                    q.append(idx[(jj, ii)])
                faces.append(q)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for n, vals in (("Depth", depth), ("Foam", foam)):
        a = me.attributes.new(n, "FLOAT", "POINT")
        a.data.foreach_set("value", np.array(vals, np.float32))
    uvl = me.uv_layers.new(name="UVMap")
    li = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", li)
    uvl.data.foreach_set("uv", np.array(uvs, np.float32)[li].ravel())
    me.shade_smooth()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.visible_shadow = False
    return obj


def place(path, loc, rot=0.0, scale=1.0):
    objs = import_glb(os.path.join(ROOT, "raw", path + ".glb"))
    for o in objs:
        o.location = (o.location.x + loc[0], o.location.y + loc[1], o.location.z + loc[2])
        o.rotation_euler.z += rot
        if scale != 1.0:
            o.scale = (scale,) * 3
    return objs


def sprite(name, mat, loc, size, rot=(math.pi / 2, 0, 0), billboard=False):
    me = bpy.data.meshes.new(name)
    w, h = size
    me.from_pydata([(-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, 0, h), (-w / 2, 0, h)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = c
    ca = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    ca.data.foreach_set("color", [1.0] * 16)
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    o.location = loc
    o.rotation_euler = (rot[0] - math.pi / 2, rot[1], rot[2])
    if billboard:             # к игровой камере, как частицы в игре: локальная −Y смотрит на камеру
        from mathutils import Vector
        c = style.load()["camera"]
        p, y = math.radians(c["pitch_deg"]), math.radians(c["yaw_deg"])
        d = Vector((math.cos(p) * math.sin(y), -math.cos(p) * math.cos(y), math.sin(p)))
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = d.to_track_quat("-Y", "Z")
    bpy.context.scene.collection.objects.link(o)
    o.visible_shadow = False
    return o


def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    objs = []
    # обрыв: модули по 4 м
    for i, x in enumerate(range(-14, 15, 4)):
        objs += place("cliff/cliff_module_high_01", (x, CLIFF_Y, 0), 0.0)
    # водопад (pivot = точка сетки модуля)
    wf = place("water/water_waterfall_L_01", (0, CLIFF_Y, 0))
    objs += wf
    # мост через реку: пролёт поперёк течения (вдоль X)
    bx = xc(BRIDGE_Y)
    objs += place("bld/bld_bridge_wood_01", (bx, BRIDGE_Y, 0), BRIDGE_ROT)
    # причал и лодка
    dx = xc(DOCK_Y) + half_w(DOCK_Y) - 0.3
    objs += place("bld/bld_dock_deck_01", (dx, DOCK_Y, 0.15))
    for py in (-0.8, 0.8):
        objs += place("bld/bld_dock_piles_01", (dx - 1.6, DOCK_Y + py, WL - 0.9))
    objs += place("prop/prop_boat_01", (dx - 2.6, DOCK_Y - 2.0, WL + 0.02), 0.35)
    # камни в воде и на берегу; пена вокруг камней в русле
    rocks = [("rock/rock_boulder_L_01", (2.6, 1.2, -1.0), 0.4), ("rock/rock_boulder_M_01", (-2.8, 3.6, -0.6), 1.2),
             ("rock/rock_boulder_M_02", (xc(-1.5) - 1.2, -1.5, -0.9), 2.0),
             ("rock/rock_boulder_S_01", (xc(-10) + 1.0, -10.0, -0.95), 0.7),
             ("rock/rock_boulder_S_02", (xc(-16) - 1.3, -16.0, -0.6), 2.4),
             ("rock/rock_pebbles_01", (xc(-3.5) + 2.6, -3.5, -0.1), 0.0),
             ("rock/rock_pebbles_02", (-3.8, -0.5, -0.12), 1.0),
             ("rock/rock_pebbles_03", (xc(-14) + 2.8, -14.0, -0.1), 0.3)]
    for p, loc, r in rocks:
        objs += place(p, loc, r)
        if "boulder" in p:
            FOAM_SPOTS.append((loc[0], loc[1], 1.3, 0.75))
    # пена под водопадом: падение ленты L (кромка y≈−0.25, вылет ~1.6 м)
    FOAM_SPOTS.append((0.0, CLIFF_Y - 1.8, 2.6, 1.0))
    FOAM_SPOTS.append((0.0, CLIFF_Y - 4.5, 3.2, 0.55))
    # ели и подлесок
    trees = [("veg/veg_spruce_L_01", (-9, -3)), ("veg/veg_spruce_XL_01", (-12, 1)), ("veg/veg_spruce_M_01", (8, -1)),
             ("veg/veg_spruce_L_01", (11, 3)), ("veg/veg_spruce_M_01", (-7, 10)), ("veg/veg_spruce_L_01", (6, 10.5)),
             ("veg/veg_spruce_S_01", (-10, -14)), ("veg/veg_spruce_M_01", (10, -16)), ("veg/veg_spruce_S_01", (3, 9))]
    for k, (p, (x, y)) in enumerate(trees):
        z = H if y > CLIFF_Y else 0.0
        objs += place(p, (x, y, z), k * 1.3)
    low = [("veg/veg_fern_M_01", (-4.6, 1.5)), ("veg/veg_fern_S_01", (4.4, 3.0)), ("veg/veg_bush_M_01", (-5.5, -9)),
           ("veg/veg_grass_clump_01", (xc(-4) + 3.0, -4)), ("veg/veg_grass_clump_02", (xc(-12) - 3.0, -12)),
           ("veg/veg_fern_L_01", (7, -8)), ("veg/veg_grass_clump_03", (-3.5, -15)), ("veg/veg_bush_S_01", (5.5, 0.5)),
           ("veg/veg_fern_M_01", (2.2, 8.5)), ("veg/veg_grass_clump_04", (-2.0, 9.0))]
    for k, (p, (x, y)) in enumerate(low):
        z = H if y > CLIFF_Y else 0.0
        objs += place(p, (x, y, z), k * 2.1)

    terrain = build_terrain()
    water = build_water(WL, "low", "water_low")
    water_up = build_water(WL_UP, "up", "water_up")

    W = style.load()
    ff = sprite_list = []
    for k, (x, y, w, h, rz, ph) in enumerate(((0.0, CLIFF_Y - 2.0, 4.2, 2.4, 0.0, 0), (-1.0, CLIFF_Y - 1.7, 3.0, 1.9, 0.6, 5),
                                               (1.1, CLIFF_Y - 1.8, 3.2, 2.1, -0.5, 9),
                                               (0.2, CLIFF_Y - 2.6, 3.8, 1.5, 0.2, 13))):
        sprite_list.append((f"wf_foam_{k}", (x, y, WL - 0.15), (w, h), rz, ph))
    return objs, terrain, water, water_up, wf, sprite_list


def apply_materials(biome, terrain, water, water_up, wf, sprites):
    terrain_material(terrain, biome)
    wm = style.water_material("water_" + biome, biome)
    for o in (water, water_up):
        o.data.materials.clear()
        o.data.materials.append(wm)
    fm = style.waterfall_material("waterfall_" + biome, biome)
    for o in wf:
        o.data.materials.clear()
        o.data.materials.append(fm)
    for o in [o for o in bpy.data.objects if o.name.startswith("wf_foam_")]:
        bpy.data.objects.remove(o)
    st = style.load()
    for name, loc, size, rz, ph in sprites:
        m = style.flipbook_material(f"{name}_m", os.path.join(ROOT, "raw", "water", "waterfall_foam.png"),
                                    fps=12, color=st["albedo_colors"]["water_foam"])
        tnode = m.node_tree.nodes.get("Time")
        tnode.outputs[0].driver_remove("default_value")
        d = tnode.outputs[0].driver_add("default_value").driver
        d.expression = f"frame / 24.0 + {ph / 12.0:.3f}"
        sprite(name, m, loc, size, billboard=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    anim = "--anim" in argv
    objs, terrain, water, water_up, wf, sprites = build_scene()
    vertex_color_multiply()
    triplanar_preview()
    tiling_preview()
    scene = bpy.context.scene
    biomes = BIOMES
    if anim:
        rest = [a for a in argv if not a.startswith("--")]
        biomes = (rest[0] if rest else "village",)
    elif "--biomes" in argv:          # исходные кадры для LUT (tools/blender/lut.py)
        biomes = tuple(a for a in argv[argv.index("--biomes") + 1:] if not a.startswith("--"))
    for biome in biomes:
        apply_materials(biome, terrain, water, water_up, wf, sprites)
        cam = style.preview_scene(biome, resolution=(1280, 960) if not anim else (960, 720))
        style.frame_objects([terrain], cam, margin=0.78)
        style.apply_biome_tint(biome)
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = True
        scene.eevee.taa_render_samples = 16 if anim else 32
        if anim:
            scene.frame_start, scene.frame_end = 1, 96
            scene.render.fps = 24
            scene.render.image_settings.media_type = "VIDEO" if hasattr(scene.render.image_settings, "media_type") \
                else scene.render.image_settings.media_type
            scene.render.image_settings.file_format = "FFMPEG"
            scene.render.ffmpeg.format = "MPEG4"
            scene.render.ffmpeg.codec = "H264"
            scene.render.ffmpeg.constant_rate_factor = "HIGH"
            tmp = os.path.join(ROOT, "previews", f"_water_{biome}_")
            scene.render.filepath = tmp
            bpy.ops.render.render(animation=True)
            os.replace(f"{tmp}{scene.frame_start:04d}-{scene.frame_end:04d}.mp4",
                       os.path.join(ROOT, "previews", f"water_{biome}.mp4"))
        else:
            scene.frame_set(1)
            scene.render.filepath = os.path.join(ROOT, "previews", f"water_{biome}.png")
            bpy.ops.render.render(write_still=True)
        print("preview water", biome)


if __name__ == "__main__":
    main()
