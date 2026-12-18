"""Цветы, клевер и кувшинки P1 (лиственный лес, волшебная поляна).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_flowers.py

veg_flower_01..06     фиолетовый, синий, розовая лилия, белый, жёлтый, светящийся голубой.
                      Куст стеблей — 3 скрещённые карточки тайла «stem» (tint биома), головки —
                      горизонтальные карточки лепестков атласа флоры; цвет головки — множитель
                      материала (albedo_colors.flower_*), у 06 свечение spirit_cyan.
veg_groundcover_01    клевер: пятно почти лежащих карточек тайла «clover».
veg_groundcover_02    мелкие листья: то же из клуба листьев первого атласа.
veg_lilypad_01/02     кувшинки: листья — плоские диски с вырезом (геометрия, tint биома),
                      у 02 — розовый цветок. Pivot на уровне воды (z = 0 — поверхность).
Цветы и почвопокровные — с _BEND (bend.models.veg_flower / veg_groundcover).
"""
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import style  # noqa: E402
import veg  # noqa: E402

Z = Vector((0, 0, 1))
# имя: (головка, цвет, свечение, головок, размер головки м, высота м, seed)
FLOWERS = {
    "veg_flower_01": ("lily",  "flower_violet", None, 5, 0.24, 0.70, 161),
    "veg_flower_02": ("round", "flower_blue",   None, 8, 0.16, 0.55, 162),
    "veg_flower_03": ("lily",  "flower_pink",   None, 3, 0.36, 0.80, 163),
    "veg_flower_04": ("daisy", "flower_white",  None, 6, 0.22, 0.60, 164),
    "veg_flower_05": ("round", "flower_yellow", None, 7, 0.16, 0.50, 165),
    "veg_flower_06": ("star",  "flower_glow",   "spirit_cyan", 5, 0.26, 0.75, 166),
}
STEM_X = [0.18 + 0.16 * i for i in range(5)]      # стебли в тайле «stem» (veg_atlas.tile_stem)


def head(mb, c, size, rect, rng):
    """Головка: квадрат лепестков, смотрит вверх с наклоном до ~25°."""
    n = (Z + Vector((rng.uniform(-0.45, 0.45), rng.uniform(-0.45, 0.45), 0))).normalized()
    a = n.orthogonal().normalized()
    a = Matrix.Rotation(rng.uniform(0, math.pi), 3, n) @ a
    b = n.cross(a)
    h = size / 2
    u0, v0, u1, v1 = rect
    c = Vector(c)
    mb.poly([c - a * h - b * h, c + a * h - b * h, c + a * h + b * h, c - a * h + b * h],
            [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])


def flower(name, kind, color, glow, heads, size, h, seed):
    rng = random.Random(seed)
    stems = veg.MeshBuilder()
    rect = veg.FLORA["stem"]
    w = h * 0.95
    tops = []
    for k in range(3):                         # три карточки через 60°
        a = math.pi * k / 3 + rng.uniform(-0.2, 0.2)
        side = Vector((math.cos(a), math.sin(a), 0))
        veg.card(stems, Vector((0, 0, -0.01)), Z, side, h, w, rect, segments=3,
                 bend=rng.uniform(-0.05, 0.05))
        for x in STEM_X:
            tops.append(side * (x - 0.5) * w + Vector((0, 0, h * rng.uniform(0.82, 0.92))))
    so = stems.build(name + "_stems", veg.flora_material())
    veg.finish_foliage(so, (0, 0, -h))
    hb = veg.MeshBuilder()
    rng.shuffle(tops)
    for c in tops[:heads]:
        head(hb, c, size * rng.uniform(0.85, 1.1), veg.PETALS[kind], rng)
    ho = hb.build(name + "_heads", veg.petal_material(color, glow))
    veg.solid_colors(ho)
    objs = [so, ho]
    veg.bend_weights(objs)
    export.export_asset(objs, name, "veg")


def groundcover(name, rect, material, cards, spread, seed):
    """Пятно почти лежащих карточек: высота 2–8 см, наклон 10–30°, внахлёст."""
    rng = random.Random(seed)
    mb = veg.MeshBuilder()
    for i in range(cards):
        a = rng.uniform(0, 2 * math.pi)
        r = spread * math.sqrt(rng.random()) * (0.2 if i == 0 else 1.0)
        c = Vector((math.cos(a) * r, math.sin(a) * r, rng.uniform(0.02, 0.06)))
        size = rng.uniform(0.35, 0.5)
        tilt = math.radians(rng.uniform(10, 30))
        yaw = rng.uniform(0, 2 * math.pi)
        side = Vector((math.cos(yaw), math.sin(yaw), 0))
        fwd = Z.cross(side)
        d = (fwd * math.cos(tilt) + Z * math.sin(tilt)).normalized()
        origin = c - d * size / 2
        origin.z = max(origin.z, 0.005)
        veg.card(mb, origin, d, side, size, size, rect, segments=2, bend=0.15)
    o = mb.build(name, material)
    veg.finish_foliage(o, (0, 0, -0.3))
    veg.bend_weights([o])
    export.export_asset([o], name, "veg")


def pad(verts, faces, c, r, rng, sides=10):
    """Лист кувшинки: веер треугольников от центра, вырез-клин ~26°, край чуть приподнят."""
    c = Vector(c)
    notch = rng.uniform(0, 2 * math.pi)
    gap = math.radians(26)
    base = len(verts)
    verts.append((c.x, c.y, 0.01))
    ring = []
    for i in range(sides + 1):
        a = notch + gap / 2 + (2 * math.pi - gap) * i / sides
        rr = r * rng.uniform(0.94, 1.04)
        verts.append((c.x + math.cos(a) * rr, c.y + math.sin(a) * rr, 0.02))
        ring.append(base + 1 + i)
    for i in range(sides):
        faces.append((base, ring[i], ring[i + 1]))


def lilypad(name, pads, flower_at, seed):
    rng = random.Random(seed)
    verts, faces = [], []
    for x, y, r in pads:
        pad(verts, faces, (x, y), r, rng)
    me = bpy.data.meshes.new(name + "_pads")
    me.from_pydata(verts, [], faces)
    me.uv_layers.new(name="UVMap")
    # нормали вверх (обход против часовой сверху)
    for p in me.polygons:
        if p.normal.z < 0:
            p.flip()
    leaf = style.material("veg_lilypad", "foliage", base_color=style.load()["albedo_colors"]["foliage_leaf"],
                          tintable=True, vertex_gradient=True)
    me.materials.append(leaf)
    o = bpy.data.objects.new(name + "_pads", me)
    bpy.context.scene.collection.objects.link(o)
    # COLOR_0: середина листа чуть темнее края
    layer = style.load()["foliage_shading"]["vertex_color_layer"]
    col = me.color_attributes.new(layer, "BYTE_COLOR", "CORNER")
    for poly in me.polygons:
        for k, li in enumerate(poly.loop_indices):
            v = 0.82 if k == 0 else 1.0
            col.data[li].color = (v, v, v, 1.0)
    objs = [o]
    if flower_at:
        hb = veg.MeshBuilder()
        x, y = flower_at
        rect = veg.PETALS["lily"]
        u0, v0, u1, v1 = rect
        for k, (z, s) in enumerate(((0.04, 0.32), (0.08, 0.22))):   # два яруса лепестков
            a = Vector((math.cos(k * 0.5), math.sin(k * 0.5), 0)) * s / 2
            b = Vector((-a.y, a.x, 0))
            c = Vector((x, y, z))
            hb.poly([c - a - b, c + a - b, c + a + b, c - a + b], [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
        ho = hb.build(name + "_flower", veg.petal_material("flower_pink"))
        veg.solid_colors(ho)
        objs.append(ho)
    export.export_asset(objs, name, "veg")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name, args in FLOWERS.items():
        flower(name, *args)
    groundcover("veg_groundcover_01", veg.FLORA["clover"], veg.flora_material(), 7, 0.35, 171)
    groundcover("veg_groundcover_02", veg.ATLAS["leaves"], veg.atlas_material(), 6, 0.3, 172)
    lilypad("veg_lilypad_01", [(0, 0, 0.32), (0.55, 0.2, 0.24), (-0.3, 0.5, 0.2), (0.15, -0.5, 0.18)], None, 181)
    lilypad("veg_lilypad_02", [(0, 0, 0.36), (-0.6, -0.15, 0.26), (0.35, 0.55, 0.2)], (0.05, 0.02), 182)


main()
