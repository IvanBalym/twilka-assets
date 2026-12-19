"""Кусты P0: veg_bush ×4 (S, M ×2, L) и цветущие veg_bush_flower_01/02 (итерация 3, замена Bush KayKit).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_bush.py [-- имя ...]

Цветущий куст — те же клубы + головки лепестков атласа флоры (PETALS) на верхней половине клубов,
повёрнуты наружу; цвет головок — множитель материала (albedo_colors.flower_*), tint биома на них
не действует (как у veg_flower).

Куст — 3–6 клубов (docs/STYLE.md §3). Клуб: ядро из грубой сферы (сплошной образец
листьев атласа) и карточки клуба листьев, развёрнутые наружу по поверхности.
Каждый клуб: градиент сверху вниз + сферические нормали от его центра.
Цвет (тёмно-синий / зелёный) — tint биома в игре.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import veg  # noqa: E402

# имя: (клубы [(x, y, z, r)], seed)
BUSHES = {
    "veg_bush_S_01": ([(0, 0, 0.32, 0.38), (0.28, 0.12, 0.26, 0.28), (-0.22, 0.18, 0.24, 0.26)], 31),
    "veg_bush_M_01": ([(0, 0, 0.55, 0.6), (0.5, 0.2, 0.42, 0.45), (-0.45, 0.25, 0.4, 0.42),
                       (0.05, -0.45, 0.38, 0.4)], 32),
    "veg_bush_M_02": ([(0, 0, 0.45, 0.5), (0.55, -0.1, 0.36, 0.38), (-0.5, -0.05, 0.34, 0.36),
                       (0.1, 0.45, 0.6, 0.42), (-0.15, -0.4, 0.3, 0.32)], 33),
    "veg_bush_L_01": ([(0, 0, 0.8, 0.85), (0.75, 0.25, 0.6, 0.62), (-0.7, 0.3, 0.55, 0.6),
                       (0.2, -0.7, 0.5, 0.55), (-0.3, 0.75, 0.95, 0.55), (0.6, -0.5, 0.4, 0.42)], 34),
}


# имя: (клубы, seed, головка, цвет, головок на 1 м радиуса клуба, размер головки м)
FLOWER_BUSHES = {
    "veg_bush_flower_01": ([(0, 0, 0.5, 0.55), (0.48, 0.15, 0.4, 0.42), (-0.42, 0.22, 0.38, 0.4),
                            (0.05, -0.42, 0.36, 0.38)], 35, "daisy", "flower_white", 22, 0.13),
    "veg_bush_flower_02": ([(0, 0, 0.4, 0.45), (0.42, -0.12, 0.32, 0.34), (-0.4, -0.05, 0.3, 0.33),
                            (0.08, 0.4, 0.34, 0.36)], 36, "round", "flower_violet", 26, 0.1),
}


def heads(mb, c, r, rng, n, size, rect):
    """Головки на верхней половине клуба: квадраты лепестков, смотрят наружу и вверх."""
    c = Vector(c)
    u0, v0, u1, v1 = rect
    for d in fib_dirs(n, min_z=0.05):
        d = (d + Vector(tuple(rng.uniform(-0.2, 0.2) for _ in range(3)))).normalized()
        nrm = (d + Vector((0, 0, 0.6))).normalized()
        a = Matrix.Rotation(rng.uniform(0, math.pi), 3, nrm) @ nrm.orthogonal().normalized()
        b = nrm.cross(a)
        s = size * rng.uniform(0.8, 1.2) / 2
        p = c + Vector((d.x, d.y, d.z * 0.8)) * r * rng.uniform(0.82, 0.95) + nrm * 0.02
        mb.poly([p - a * s - b * s, p + a * s - b * s, p + a * s + b * s, p - a * s + b * s],
                [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])


def fib_dirs(n, min_z=-0.35):
    """Равномерные направления на сфере, без самого низа клуба."""
    out = []
    golden = math.pi * (3 - math.sqrt(5))
    i = 0
    while len(out) < n:
        z = 1 - (i + 0.5) / (n * 1.3)
        i += 1
        if z < min_z:
            break
        r = math.sqrt(max(0.0, 1 - z * z))
        out.append(Vector((math.cos(golden * i) * r, math.sin(golden * i) * r, z)))
    return out


def clump(name, c, r, rng, mat, cards_k, core=True):
    mb = veg.MeshBuilder()
    c = Vector(c)
    leaves = veg.ATLAS["leaves"]
    if core:
        u0, v0, u1, v1 = veg.SWATCH["leaf"]
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r * 0.62, location=(0, 0, 0))
        ico = bpy.context.object
        for v in ico.data.vertices:
            co = v.co.copy()
            co.z *= 0.8
            co *= rng.uniform(0.88, 1.08)
            mb.verts.append(tuple(c + co))
        base = len(mb.verts) - len(ico.data.vertices)
        for p in ico.data.polygons:
            mb.faces.append(tuple(base + i for i in p.vertices))
            mb.uvs.append(tuple((u0 + (u1 - u0) * rng.random(), v0 + (v1 - v0) * rng.random()) for _ in p.vertices))
        bpy.data.objects.remove(ico)
    for d in fib_dirs(max(6, round(cards_k * r))):
        d = (d + Vector(tuple(rng.uniform(-0.15, 0.15) for _ in range(3)))).normalized()
        size = r * rng.uniform(0.85, 1.1)
        side = d.orthogonal().normalized()
        side = Matrix.Rotation(rng.uniform(0, math.pi), 3, d) @ side
        up = d.cross(side).normalized()
        center = c + d * r * rng.uniform(0.62, 0.8)
        origin = center - up * size / 2
        veg.card(mb, origin, up, side, size, size, leaves, segments=1)
    o = mb.build(name, mat)
    veg.finish_foliage(o, c - Vector((0, 0, r * 0.25)))
    return o


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mat = veg.atlas_material()
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, (clumps, seed, kind, color, per_m, size) in FLOWER_BUSHES.items():
        if only and name not in only:
            continue
        rng = random.Random(seed)
        objs = [clump(f"{name}_{i}", (x, y, z), r, rng, mat, 24, True) for i, (x, y, z, r) in enumerate(clumps)]
        mb = veg.MeshBuilder()
        for x, y, z, r in clumps:
            heads(mb, (x, y, z), r, rng, max(4, round(per_m * r)), size, veg.PETALS[kind])
        objs.append(mb.build(f"{name}_heads", veg.petal_material(color)))
        veg.bend_weights(objs)
        export.export_asset(objs, name, "veg")
    for name, (clumps, seed) in BUSHES.items():
        if only and name not in only:
            continue
        def make(cards_k, core, suffix):
            rng = random.Random(seed)
            return [clump(f"{name}_{i}{suffix}", (x, y, z), r, rng, mat, cards_k, core)
                    for i, (x, y, z, r) in enumerate(clumps)]
        objs = make(26, True, "")
        veg.bend_weights(objs)
        export.export_asset(objs, name, "veg")


main()
