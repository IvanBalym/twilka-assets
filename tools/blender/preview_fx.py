"""Превью эффектов: ролик и лист ключевых кадров, ровно то, что насчитал lib/fx.py.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_fx.py -- fx_fireball [--biome forest_autumn]
        [--mp4] [--cams game,cine] [--fps 30] [--dim 0.3]

По умолчанию — только листы ключевых кадров; --mp4 — ещё и ролик. Биом, сумерки (dim), камеры, точка
кадра и моменты листа — из блока "preview" эффекта (аргументы их перекрывают).

previews/fx/<id>_<cam>.mp4           игровая камера (как в игре) и низкий кинематографичный ракурс;
                                     --dim 0.3 — сумерки (свет биома × 0.3), эффект — главный свет кадра
previews/fx/<id>_<cam>_<biome>.png   лист ключевых кадров (8 моментов эффекта)

Частицы — плоскости с материалами-рецептами docs/VFX.md (флипбук с плавным смешиванием кадров,
градиент-карта огня, эрозия по толщине, аддитивные искры, лента шлейфа, декаль с тлением),
свет эффекта — точечные лампы, bloom — Glare в композиторе. Экранное искажение (shader "distort")
в превью не рисуется: оно в игре делается пост-эффектом.
"""
import math
import os
import re
import subprocess
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
sys.path.append(os.path.dirname(__file__))
import fx  # noqa: E402
import img  # noqa: E402
import preview_category as pc  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
FXDIR = os.path.join(ROOT, "raw", "fx")
OUT = os.path.join(ROOT, "previews", "fx")


def B(p):
    """Координаты эффекта (Y вверх) → Blender (Z вверх)."""
    return Vector((p[0], -p[2], p[1]))


# --- материалы ------------------------------------------------------------------

def _img_node(nt, name, non_color=True):
    path = os.path.join(FXDIR, name + ".png")
    if not os.path.exists(path):
        path = os.path.join(ROOT, "raw", "decal", name + ".png")
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(path, check_existing=True)
    t.image.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
    t.extension = "CLIP"
    t.interpolation = "Linear"
    return t


def _prop(nt, name):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_type = "OBJECT"
    a.attribute_name = name
    return a


def _m(nt, op, a, b=None, clamp=False):
    return style._math(nt, op, a, b, clamp=clamp)


def _sep(nt, vec):
    s = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(vec, s.inputs[0])
    return s


def _blended(mat):
    mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = False
    if hasattr(mat, "use_transparent_shadow"):
        mat.use_transparent_shadow = False


def _flipbook_uv(nt, frame, grid):
    """frame (сокет) → UV кадра в сетке cols×rows; кадр 0 — левый верхний."""
    cols, rows = grid
    uv = nt.nodes.new("ShaderNodeUVMap")
    uvs = _sep(nt, uv.outputs["UV"])
    col = _m(nt, "MODULO", frame, float(cols))
    row = _m(nt, "FLOOR", _m(nt, "DIVIDE", frame, float(cols)))
    u = _m(nt, "DIVIDE", _m(nt, "ADD", uvs.outputs["X"], col), float(cols))
    v = _m(nt, "DIVIDE", _m(nt, "ADD", uvs.outputs["Y"], _m(nt, "SUBTRACT", float(rows - 1), row)), float(rows))
    return style._comb(nt, u, v, 0.0)


def _sample_flipbook(nt, tex, grid, frames):
    """Два соседних кадра со смешиванием (как в игре: frame blending), возвращает (rgb, alpha)."""
    pf = _sep(nt, _prop(nt, "fx_f").outputs["Vector"])
    f = _m(nt, "MINIMUM", pf.outputs["X"], float(frames - 1))
    f0 = _m(nt, "FLOOR", f)
    f1 = _m(nt, "MINIMUM", _m(nt, "ADD", f0, 1.0), float(frames - 1))
    k = _m(nt, "SUBTRACT", f, f0)
    t0 = _img_node(nt, tex)
    t1 = _img_node(nt, tex)
    nt.links.new(_flipbook_uv(nt, f0, grid), t0.inputs["Vector"])
    nt.links.new(_flipbook_uv(nt, f1, grid), t1.inputs["Vector"])
    rgb = style._mix_rgb(nt, k, t0.outputs["Color"], t1.outputs["Color"])
    a = nt.nodes.new("ShaderNodeMix")
    a.data_type = "FLOAT"
    nt.links.new(k, style._sock(a.inputs, "Factor", "VALUE"))
    nt.links.new(t0.outputs["Alpha"], style._sock(a.inputs, "A", "VALUE"))
    nt.links.new(t1.outputs["Alpha"], style._sock(a.inputs, "B", "VALUE"))
    return rgb, style._sock(a.outputs, "Result", "VALUE"), pf


def _out(nt, alpha, emission_color):
    """Премультиплицированный вывод: alpha — покрытие, emission_color — излучаемый цвет (уже × alpha)."""
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(emission_color, em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    hold = nt.nodes.new("ShaderNodeMixShader")       # прозрачность ← покрытие
    nt.links.new(alpha, hold.inputs[0])
    nt.links.new(tr.outputs[0], hold.inputs[1])
    hold2 = nt.nodes.new("ShaderNodeBsdfTransparent")
    hold2.inputs["Color"].default_value = (0, 0, 0, 1)
    nt.links.new(hold2.outputs[0], hold.inputs[2])
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(hold.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])


def pack_material(name, tex, book, st, ramp_name, smoke_name, fire=True):
    """Огонь/дым из pack-флипбука: R дым (свет), G свечение → градиент-карта, B эрозия, A покрытие.
    Пропы объекта: fx_f = (кадр, эрозия, альфа), fx_t = (температура, яркость, lit), fx_c = свет эффекта."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    rgb, A, pf = _sample_flipbook(nt, tex, book["grid"], book["frames"])
    ch = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(rgb, ch.inputs["Color"])
    R, G, Bth = ch.outputs["Red"], ch.outputs["Green"], ch.outputs["Blue"]
    # эрозия: клуб тает с тонких краёв к плотной середине
    ero = pf.outputs["Y"]
    soft = _m(nt, "DIVIDE", _m(nt, "SUBTRACT", _m(nt, "ADD", Bth, 0.2), _m(nt, "MULTIPLY", ero, 1.2)), 0.2, clamp=True)
    alpha = _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", A, soft), pf.outputs["Z"], clamp=True)
    pt = _sep(nt, _prop(nt, "fx_t").outputs["Vector"])
    # дым: тень → свет по R + свет эффекта (огонь подсвечивает собственный дым)
    sh, li = (style.hex_to_linear(c) for c in st["emissive"]["smoke"][smoke_name])
    smoke = nt.nodes.new("ShaderNodeMix")
    smoke.data_type = "RGBA"
    nt.links.new(R, style._sock(smoke.inputs, "Factor", "VALUE"))
    style._sock(smoke.inputs, "A").default_value = sh
    style._sock(smoke.inputs, "B").default_value = li
    fxl = _prop(nt, "fx_c").outputs["Color"]
    lit_k = _m(nt, "MULTIPLY", _m(nt, "ADD", _m(nt, "MULTIPLY", R, 0.7), 0.3), pt.outputs["Z"])
    smoke_c = style._mix_rgb(nt, 1.0, style._sock(smoke.outputs, "Result"),
                             _vec_scale(nt, fxl, lit_k), "ADD")
    col = smoke_c
    if fire:
        g = _m(nt, "MULTIPLY", G, pt.outputs["X"], clamp=True)
        stops = st["emissive"]["ramps"][ramp_name]
        hmax = max(s[2] for s in stops)
        cr = nt.nodes.new("ShaderNodeValToRGB")
        ir = nt.nodes.new("ShaderNodeValToRGB")
        for node, fn in ((cr, lambda s: style.hex_to_linear(s[1])), (ir, lambda s: (s[2] / hmax,) * 3 + (1,))):
            els = node.color_ramp.elements
            while len(els) > 1:
                els.remove(els[-1])
            els[0].position = stops[0][0]
            els[0].color = fn(stops[0])
            for s in stops[1:]:
                e = els.new(s[0])
                e.color = fn(s)
        nt.links.new(g, cr.inputs["Fac"])
        nt.links.new(g, ir.inputs["Fac"])
        hdr = _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", ir.outputs["Color"], hmax), pt.outputs["Y"])
        emis = cr.outputs["Color"]
        # огонь гасит дым под собой: горячие места светятся, а не серые
        hot = _m(nt, "MULTIPLY", g, 2.5, clamp=True)
        col = style._mix_rgb(nt, hot, smoke_c, (0, 0, 0, 1))
        col = style._mix_rgb(nt, 1.0, col, _vec_scale(nt, emis, hdr), "ADD")
    _out(nt, alpha, _premul(nt, col, alpha))
    _blended(mat)
    return mat


def _vec_scale(nt, color, k):
    """Цвет × скаляр (HDR): ColorRamp отдаёт 0..1, яркость — отдельным множителем."""
    v = nt.nodes.new("ShaderNodeVectorMath")
    v.operation = "SCALE"
    nt.links.new(color, v.inputs[0])
    nt.links.new(k, v.inputs["Scale"])
    return v.outputs[0]


def _premul(nt, color, alpha):
    return _vec_scale(nt, color, alpha)


def add_material(name, tex, ribbon=False, grid=None, frames=1, tiled=False):
    """Аддитивный серый спрайт × цвет/яркость из fx_c (уже HDR), альфа из fx_f.z.
    grid/frames — атлас вариантов (кадр — fx_f.x); tiled — полоса луча: U × fx_t.x + fx_t.y (повтор и скролл)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    if grid and frames > 1:
        rgb, _, pf = _sample_flipbook(nt, tex, grid, frames)
        k = rgb
    else:
        t = _img_node(nt, tex)
        uv = nt.nodes.new("ShaderNodeUVMap")
        pf = _sep(nt, _prop(nt, "fx_f").outputs["Vector"])
        if ribbon:
            t.extension = "REPEAT"
            s_ = _sep(nt, uv.outputs["UV"])
            u = _m(nt, "ADD", s_.outputs["X"], pf.outputs["X"])        # скролл по ходу
            nt.links.new(style._comb(nt, u, s_.outputs["Y"], 0.0), t.inputs["Vector"])
            fade = nt.nodes.new("ShaderNodeAttribute")                  # хвост гаснет: атрибут Fade
            fade.attribute_name = "Fade"
            k = _m(nt, "MULTIPLY", t.outputs["Color"], fade.outputs["Fac"])
        elif tiled:
            t.extension = "REPEAT"
            s_ = _sep(nt, uv.outputs["UV"])
            pt = _sep(nt, _prop(nt, "fx_t").outputs["Vector"])
            u = _m(nt, "ADD", _m(nt, "MULTIPLY", s_.outputs["X"], pt.outputs["X"]), pt.outputs["Y"])
            nt.links.new(style._comb(nt, u, s_.outputs["Y"], 0.0), t.inputs["Vector"])
            # торцы луча мягкие (иначе виден край плоскости)
            x = s_.outputs["X"]
            ends = _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", x, 12.0, clamp=True),
                      _m(nt, "MULTIPLY", _m(nt, "SUBTRACT", 1.0, x), 12.0, clamp=True))
            k = _m(nt, "MULTIPLY", t.outputs["Color"], ends)
        else:
            nt.links.new(uv.outputs["UV"], t.inputs["Vector"])
            k = t.outputs["Color"]
    lum = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(k, lum.inputs["Color"])
    a = _m(nt, "MULTIPLY", lum.outputs["Red"], pf.outputs["Z"])
    col = _vec_scale(nt, _prop(nt, "fx_c").outputs["Color"], a)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(col, em.inputs["Color"])
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(tr.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    return mat


def lit_material(name, tex, grid, frames, soft=False):
    """Освещённый спрайт (листья, снег, бабочки): серая текстура × цвет fx_c, альфа — вырез × fx_f.z;
    soft — мягкая альфа A × fx_f.z (полупрозрачные крылья стрекозы)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    rgb, A, pf = _sample_flipbook(nt, tex, grid, frames)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(style._mix_rgb(nt, 1.0, rgb, _prop(nt, "fx_c").outputs["Color"], "MULTIPLY"), bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = sum(style.load()["materials"]["foliage"]["roughness"]) / 2 \
        if isinstance(style.load()["materials"]["foliage"]["roughness"], list) else 0.7
    a = _m(nt, "MULTIPLY", A if soft else _m(nt, "GREATER_THAN", A, 0.5), pf.outputs["Z"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(a, mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(bsdf.outputs[0], mix.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    _blended(mat)
    return mat


def alpha_material(name, tex, grid, frames, soft_edge=False):
    """Непрозрачная жидкость (жижа), туман: unlit, цвет fx_c × R (тон с бликом), альфа A × fx_f.z;
    soft_edge — альфа × (1 − smoothstep(0.3, 0.5, расстояние от центра кадра)), без квадратного края."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    rgb, A, pf = _sample_flipbook(nt, tex, grid, frames)
    alpha = _m(nt, "MULTIPLY", A, pf.outputs["Z"])
    if soft_edge:
        uv = _sep(nt, nt.nodes.new("ShaderNodeUVMap").outputs["UV"])
        dx = _m(nt, "SUBTRACT", uv.outputs["X"], 0.5)
        dy = _m(nt, "SUBTRACT", uv.outputs["Y"], 0.5)
        r = _m(nt, "SQRT", _m(nt, "ADD", _m(nt, "MULTIPLY", dx, dx), _m(nt, "MULTIPLY", dy, dy)))
        k = _m(nt, "SUBTRACT", 1.0, _m(nt, "MULTIPLY", _m(nt, "SUBTRACT", r, 0.3), 5.0, clamp=True))
        alpha = _m(nt, "MULTIPLY", alpha, _m(nt, "MULTIPLY", k, k))
    col = style._mix_rgb(nt, 1.0, rgb, _prop(nt, "fx_c").outputs["Color"], "MULTIPLY")
    _out(nt, alpha, _premul(nt, col, alpha))
    _blended(mat)
    return mat


def decal_material(name, tex):
    """Ожог: albedo (с освещением), A — покрытие × fx_f.z; тление: _emissive × fx_c."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    ta = _img_node(nt, tex + "_albedo", non_color=False)
    te = _img_node(nt, tex + "_emissive")
    pf = _sep(nt, _prop(nt, "fx_f").outputs["Vector"])
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = sum(style.load()["materials"]["dirt"]["roughness"]) / 2
    ec = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(te.outputs["Color"], ec.inputs["Color"])
    glow = _m(nt, "POWER", ec.outputs["Red"], 1.6)
    nt.links.new(_vec_scale(nt, _prop(nt, "fx_c").outputs["Color"], glow), bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0
    a = _m(nt, "MULTIPLY", ta.outputs["Alpha"], pf.outputs["Z"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(a, mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(bsdf.outputs[0], mix.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    _blended(mat)
    return mat


# --- сцена ------------------------------------------------------------------------

def quad_mesh(name, aspect=1.0):
    me = bpy.data.meshes.new(name)
    h = 0.5 * aspect
    me.from_pydata([(-0.5, -h, 0), (0.5, -h, 0), (0.5, h, 0), (-0.5, h, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for i, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[i].uv = c
    return me


def build_ground(biome):
    sets = {"forest_autumn": ["ground_leaves_autumn", "ground_frost", "ground_dirt_path"],
            "enchanted_glade": ["ground_grass_short", "ground_moss", "ground_dirt_path"]}.get(
        biome, ["ground_grass_short", "ground_dirt_path", "ground_pebbles"])
    tile = 4.0
    n, ext = 48, 24.0
    verts, faces = [], []
    for j in range(n + 1):
        for i in range(n + 1):
            verts.append((-ext + 2 * ext * i / n - 3, -ext + 2 * ext * j / n, 0.0))
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            faces.append((a, a + 1, a + n + 2, a + n + 1))
    me = bpy.data.meshes.new("ground")
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="UVMap")
    sp = me.color_attributes.new("Splat", "FLOAT_COLOR", "CORNER")
    rng = np.random.default_rng(3)
    nz = img.fbm(n + 1, beta=2.6, kmin=1, seed=4)
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            co = me.vertices[vi].co
            uv.data[li].uv = (co.x / tile, co.y / tile)
            j, i = divmod(vi, n + 1)
            path = max(0.0, 1 - abs(co.y - 0.25 * co.x - 1.0) / 2.2)
            sp.data[li].color = (float(nz[j, i] > 0.55) * 0.8, path, 0, 1)
    o = bpy.data.objects.new("ground", me)
    bpy.context.scene.collection.objects.link(o)
    mat, _ = style.splat_material("fx_ground_" + biome, sets, tile_m=tile)
    me.materials.append(mat)
    del rng
    return o


def props():
    objs = []
    for name, cat, x, y, rot in (("rock_boulder_L_01", "rock", 4.2, 2.2, 30),
                                 ("rock_boulder_M_02", "rock", -4.0, 4.4, 110),
                                 ("rock_boulder_M_01", "rock", 3.0, -3.6, 200),
                                 ("veg_spruce_L_01", "veg", -9.0, 6.0, 0), ("veg_oak_L_01", "veg", 2.5, 9.0, 0),
                                 ("veg_spruce_XL_01", "veg", -3.0, 10.0, 70),
                                 ("veg_spruce_M_01", "veg", 7.5, 5.0, 40),
                                 ("prop_torch_pole_01", "prop", -8.6, -2.6, 0)):
        p = os.path.join(ROOT, "raw", cat, name + ".glb")
        if not os.path.exists(p):
            continue
        for o in pc.import_glb(p):
            o.location = (x, y, 0)
            o.rotation_mode = "XYZ"  # the glTF importer sets a quaternion: without this rotation_euler is ignored
            o.rotation_euler = (0, 0, math.radians(rot))
            objs.append(o)
    pc.vertex_color_multiply()
    for o in objs:
        if o.name.endswith("_LOD1") or "LOD1" in o.name:
            o.hide_render = True
    return objs


def post(scene):
    """Bloom: свечение HDR-частиц растекается, как в игровом пост-эффекте."""
    ng = bpy.data.node_groups.new("FxPost", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")
    g = ng.nodes.new("CompositorNodeGlare")
    for k, v in (("Type", "Bloom"), ("Quality", "High")):
        try:
            g.inputs[k].default_value = v
        except (TypeError, ValueError) as e:
            print("glare", k, e)
    for k, v in (("Threshold", 1.0), ("Strength", 0.55), ("Size", 0.75), ("Saturation", 1.0)):
        if k in g.inputs:
            g.inputs[k].default_value = v
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(rl.outputs["Image"], g.inputs["Image"])
    ng.links.new(g.outputs[0], out.inputs[0])
    scene.compositing_node_group = ng


class Pool:
    """Объекты-плоскости по материалам; переиспользуются от кадра к кадру."""

    def __init__(self, mat, mesh):
        self.mat, self.mesh, self.objs, self.used = mat, mesh, [], 0

    def get(self):
        if self.used == len(self.objs):
            o = bpy.data.objects.new(self.mat.name, self.mesh)
            o.active_material = self.mat
            o.material_slots[0].link = "OBJECT"
            o.material_slots[0].material = self.mat
            o.visible_shadow = False                       # частицы теней не отбрасывают (как в игре)
            bpy.context.scene.collection.objects.link(o)
            self.objs.append(o)
        o = self.objs[self.used]
        self.used += 1
        o.hide_render = False
        return o

    def finish(self):
        for o in self.objs[self.used:]:
            o.hide_render = True
        self.used = 0


def set_props(o, f=(0, 0, 1), t=(1, 1, 1), c=(1, 1, 1)):
    o["fx_f"] = [float(x) for x in f]
    o["fx_t"] = [float(x) for x in t]
    o["fx_c"] = [float(x) for x in c]
    o.update_tag()


def fx_light_at(lights, p):
    """Свет эффекта в точке (для подсветки дыма): как в игре — сумма ламп с квадратичным спадом."""
    c = [0.0, 0.0, 0.0]
    for L in lights:
        d = math.dist(p, L["pos"])
        k = max(0.0, 1 - d / L["radius"]) ** 2 * min(L["intensity"], 900) / 1800.0
        c = [c[i] + L["rgb"][i] * k for i in range(3)]
    return c


class Renderer:
    def __init__(self, eff, st, biome):
        self.eff, self.st = eff, st
        self.pools = {}
        self.lamps = []
        self.ribbon_obj = None
        books = eff.books
        quad = quad_mesh("fx_quad")
        ember = quad_mesh("fx_quad_ember", 4.0)
        for e in eff.data["emitters"]:
            key = (e.get("shader", "add"), e["texture"])
            if key in self.pools or e.get("type") == "ribbon" or key[0] == "distort":
                continue
            book = books.get(e["texture"], {})
            grid = book.get("grid", e.get("grid"))
            frames = book.get("frames", e.get("frames", 1))
            if key[0] in ("fire", "smoke"):
                mat = pack_material(f"{e['texture']}_{key[0]}", e["texture"], book, st,
                                    e.get("ramp", "fire"), e.get("smoke", "fire_smoke"), fire=key[0] == "fire")
            elif key[0] == "lit":
                mat = lit_material(f"{e['texture']}_lit", e["texture"], grid, frames,
                                   soft=e.get("alpha_mode") == "blend")
            elif key[0] == "alpha":
                mat = alpha_material(f"{e['texture']}_alpha", e["texture"], grid, frames,
                                     soft_edge=e.get("soft_edge", False))
            else:
                mat = add_material(f"{e['texture']}_add", e["texture"], grid=grid, frames=frames,
                                   tiled=e.get("type") == "beam" and e.get("uv_along", "u") == "u" and not grid)
            self.pools[key] = Pool(mat, ember if e["texture"] == "fx_ember" else quad)
        for d in eff.data.get("decals", []):
            self.pools[("decal", d["texture"])] = Pool(decal_material(d["texture"] + "_decal", d["texture"]), quad)
        for e in eff.data["emitters"]:
            if e.get("type") == "ribbon":
                me = bpy.data.meshes.new("ribbon")
                self.ribbon_obj = bpy.data.objects.new("ribbon", me)
                self.ribbon_obj.visible_shadow = False
                bpy.context.scene.collection.objects.link(self.ribbon_obj)
                self.ribbon_mat = add_material("ribbon_add", e["texture"], ribbon=True)
        self.peak = 0

    def lamp(self, i):
        while len(self.lamps) <= i:
            ld = bpy.data.lights.new(f"fxlamp{i}", "POINT")
            o = bpy.data.objects.new(f"fxlamp{i}", ld)
            bpy.context.scene.collection.objects.link(o)
            self.lamps.append(o)
        return self.lamps[i]

    def update(self, snap, cam):
        cm = cam.matrix_world
        right = (cm.to_3x3() @ Vector((1, 0, 0))).normalized()
        up = (cm.to_3x3() @ Vector((0, 1, 0))).normalized()
        fwd = (cm.to_3x3() @ Vector((0, 0, -1))).normalized()
        sprites = snap["sprites"]
        self.peak = max(self.peak, len(sprites))
        for s in sprites:
            if s["shader"] == "distort":
                continue
            key = ("fire" if s["shader"] == "fire" else s["shader"], s["texture"])
            pool = self.pools.get(key)
            if pool is None:
                continue
            o = pool.get()
            p = B(s["pos"])
            size = s["size"]
            tile = (1.0, 0.0, 0.0)
            if s["type"] == "beam":
                p1 = B(s["p1"])
                ax = p1 - p
                side = ax.cross(fwd)
                side = side.normalized() * size if side.length > 1e-6 else right * size
                c = (p + p1) * 0.5
                if s["uv_along"] == "v":         # текстура вдоль V: верх (v = 1) — у начала луча
                    cx, cy = side, p - p1
                else:                            # вдоль U: u = 0 — у начала, тайлится по длине
                    cx, cy = p1 - p, side
                    tile = (ax.length / max(size * 4.0, 1e-3), s["t"] * s["scroll"], 0.0)
                n = cx.cross(cy).normalized()
                mw = Matrix(((cx.x, cy.x, n.x, c.x), (cx.y, cy.y, n.y, c.y), (cx.z, cy.z, n.z, c.z), (0, 0, 0, 1)))
            elif s["type"] == "ground":
                mw = Matrix.Translation((p.x, p.y, 0.05)) @ Matrix.Rotation(s["rot"], 4, "Z") @ Matrix.Scale(size, 4)
            else:
                a = s["rot"]
                r = right * math.cos(a) + up * math.sin(a)
                u = -right * math.sin(a) + up * math.cos(a)
                sx = sy = size
                if s.get("face") == "velocity":      # головой по ходу (насекомые)
                    v = B(s["vel"])
                    vp = v - fwd * v.dot(fwd)
                    if vp.length > 1e-4:
                        u = vp.normalized()
                        r = u.cross(fwd).normalized()
                if s["stretch"]:
                    v = B(s["vel"])
                    vp = v - fwd * v.dot(fwd)
                    if vp.length > 1e-4:
                        u = vp.normalized()
                        r = u.cross(fwd).normalized()
                        sy = size + vp.length * s["stretch"] / 4.0
                if s["flutter"]:                 # лист переворачивается в падении
                    sx *= 0.2 + 0.8 * abs(math.cos(s["flutter"] * s["age"] + s["seed"] * 6.283))
                pu, pv = s["pivot"]
                c = p + r * (0.5 - pu) * sx + u * (0.5 - pv) * sy
                n = r.cross(u)
                mw = Matrix(((r.x * sx, u.x * sy, n.x, c.x), (r.y * sx, u.y * sy, n.y, c.y),
                             (r.z * sx, u.z * sy, n.z, c.z), (0, 0, 0, 1)))
            o.matrix_world = mw
            if s["shader"] in ("fire", "smoke"):
                lit = fx_light_at(snap["lights"], s["pos"])
                set_props(o, (s["frame"], s["erosion"], s["alpha"]), (s["temp"], s["intensity"], s["lit"]), lit)
            else:
                set_props(o, (s["frame"], 0, s["alpha"]), tile, s["rgb"])
        for d in snap["decals"]:
            o = self.pools[("decal", d["texture"])].get()
            p = B(d["pos"])
            o.matrix_world = Matrix.Translation((p.x, p.y, 0.02)) @ Matrix.Rotation(d["rot"], 4, "Z") @ \
                Matrix.Scale(d["size"], 4)
            set_props(o, (0, 0, d["alpha"]), (0, 0, 0), [x * d["emissive"] for x in d["emissive_color"]])
        for pool in self.pools.values():
            pool.finish()
        # лента
        if self.ribbon_obj:
            me = self.ribbon_obj.data
            me.clear_geometry()
            rb = snap["ribbons"]
            if rb:
                r0 = rb[0]
                pts = [B(q) for q in r0["points"]][::-1]       # от головы к хвосту
                ages = r0["ages"][::-1]
                verts, faces, fade = [], [], []
                for i, q in enumerate(pts):
                    tng = (pts[max(i - 1, 0)] - pts[min(i + 1, len(pts) - 1)])
                    tng = tng.normalized() if tng.length > 1e-6 else Vector((1, 0, 0))
                    side = tng.cross(fwd).normalized()
                    k = min(1.0, ages[i] / r0["length_s"])
                    w = r0["width"] * (1 - 0.7 * k) * 0.5
                    verts += [q + side * w, q - side * w]
                    fade += [(1 - k) ** 1.5] * 2
                for i in range(len(pts) - 1):
                    faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
                me.from_pydata([tuple(v) for v in verts], [], faces)
                uv = me.uv_layers.new(name="UVMap")
                at = me.attributes.new("Fade", "FLOAT", "POINT")
                at.data.foreach_set("value", fade)
                for poly in me.polygons:
                    for li in poly.loop_indices:
                        vi = me.loops[li].vertex_index
                        uv.data[li].uv = (ages[vi // 2] / r0["length_s"] * 0.5, float(vi % 2))
                me.materials.append(self.ribbon_mat)
                set_props(self.ribbon_obj, (r0["t"] * r0["scroll"][0] * -0.25, 0, 1), (0, 0, 0), r0["rgb"])
            self.ribbon_obj.hide_render = not rb
        # свет
        for i, L in enumerate(snap["lights"]):
            o = self.lamp(i)
            o.hide_render = False
            o.location = B(L["pos"])
            o.data.color = L["rgb"]
            o.data.energy = L["intensity"] * 1.6
            o.data.shadow_soft_size = 0.25
            if hasattr(o.data, "use_custom_distance"):
                o.data.use_custom_distance = True
                o.data.cutoff_distance = L["radius"] * 2.5
        for o in self.lamps[len(snap["lights"]):]:
            o.hide_render = True


def place_camera(cam, kind, st, target, cine_dist=9.5):
    if kind == "game":
        c = st["camera"]
        pitch, yaw, dist = math.radians(c["pitch_deg"]), math.radians(c["yaw_deg"]), c["distance_m"]
        cam.data.angle = math.radians(c["fov_deg"])
    else:
        pitch, yaw, dist = math.radians(9), math.radians(-12), cine_dist
        cam.data.angle = math.radians(42)
    d = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
    cam.location = target + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    return cam.location.copy()


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    fx_id = argv[0] if argv and not argv[0].startswith("--") else "fx_fireball"
    biome = argv[argv.index("--biome") + 1] if "--biome" in argv else "forest_autumn"
    cams = argv[argv.index("--cams") + 1].split(",") if "--cams" in argv else ["game", "cine"]
    fps = int(argv[argv.index("--fps") + 1]) if "--fps" in argv else 30
    sheet_only = "--sheet-only" in argv or "--mp4" not in argv
    dim = float(argv[argv.index("--dim") + 1]) if "--dim" in argv else 1.0
    st = style.load()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    path = os.path.join(FXDIR, "effects", fx_id + ".json")
    eff = fx.Effect(path, FXDIR, st)
    pv = eff.data.get("preview", {})
    if "--biome" not in argv and "biome" in pv:
        biome = pv["biome"]
    if "--dim" not in argv and "dim" in pv:
        dim = pv["dim"]
    if "--cams" not in argv and "cams" in pv:
        cams = pv["cams"]
    build_ground(biome)
    props()
    res = (1280, 720)
    cam = style.preview_scene(biome, resolution=res)
    scene.eevee.taa_render_samples = 24
    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = False
    if dim != 1.0:                 # сумерки для кинематографичного ролика: эффект — главный свет кадра
        for o in scene.objects:
            if o.type == "LIGHT" and o.name.startswith("Style"):
                o.data.energy *= dim
        bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
        bg.inputs["Strength"].default_value *= dim
    post(scene)
    rend = Renderer(eff, st, biome)
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, "_frames")
    os.makedirs(tmp, exist_ok=True)
    tg = B(pv.get("target", [-2.4, 0.6, 0.4]))
    targets = {"game": tg, "cine": tg + Vector(pv.get("cine_offset", (0, 0.4, 0.7)))}
    dur = eff.data["duration"]
    keys = pv.get("times", [dur * (i + 0.5) / 8 for i in range(8)])
    for kind in cams:
        base = place_camera(cam, kind, st, targets[kind], pv.get("cine_dist", 9.5))
        times = keys if sheet_only else [i / fps for i in range(int(dur * fps))]
        eff = fx.Effect(path, FXDIR, st)
        eff.biome = biome
        rend.eff = eff
        files = []
        for fi, t in enumerate(times):
            eff.advance_to(t)
            snap = eff.snapshot()
            sh = snap["shake"]
            cam.location = base + B(sh) * (0.6 if kind == "game" else 1.0)
            bpy.context.view_layer.update()
            rend.update(snap, cam)
            f = os.path.join(tmp, f"{kind}_{fi:04d}.png")
            scene.render.filepath = f
            bpy.ops.render.render(write_still=True)
            files.append(f)
        if sheet_only:
            sheet(files, os.path.join(OUT, f"{fx_id}_{kind}_{biome}.png"), times)
        else:
            mp4 = os.path.join(OUT, f"{fx_id}_{kind}.mp4")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i",
                            os.path.join(tmp, f"{kind}_%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-crf", "18", mp4], check=True)
            print("mp4", os.path.relpath(mp4, ROOT))
            pick = [files[min(int(round(t * fps)), len(files) - 1)] for t in keys]
            if pick:
                sheet(pick, os.path.join(OUT, f"{fx_id}_{kind}_{biome}.png"), keys)
        for f in files:
            os.remove(f)
    os.rmdir(tmp)
    write_budget(path, st)


def write_budget(path, st):
    """Пик живых частиц за весь эффект (шаг симуляции 1/60 с) — в budget.peak_particles текстом,
    чтобы не переформатировать файл."""
    eff = fx.Effect(path, FXDIR, st)
    eff.advance_to(eff.data["duration"])
    txt = open(path, encoding="utf-8").read()
    txt = re.sub(r'"peak_particles": \d+', f'"peak_particles": {eff.peak}', txt, count=1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(txt)
    print("peak particles", eff.peak)


def sheet(files, out, times):
    """4×2 ключевых кадра, уменьшенных вдвое."""
    tiles = []
    for f in files:
        a = img.read_png(f)
        h, w = a.shape[:2]
        a = a[: h // 2 * 2, : w // 2 * 2].reshape(h // 2, 2, w // 2, 2, 4).mean((1, 3))
        tiles.append(a)
    h, w = tiles[0].shape[:2]
    cols, rows = 4, (len(tiles) + 3) // 4
    canvas = np.zeros((rows * h, cols * w, 4), np.float32)
    canvas[..., 3] = 1
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        y0 = (rows - 1 - r) * h            # строка 0 картинки — низ (img.write_png)
        canvas[y0:y0 + h, c * w:(c + 1) * w] = t
    # read_png уже линейный? bpy отдаёт пиксели как в файле для 8-битных PNG — пишем как sRGB без пересчёта
    img.write_png(out, canvas, srgb=True)
    print("sheet", os.path.relpath(out, ROOT), [round(t, 2) for t in times])


main()
