"""Дубы P1: veg_oak_S_01, veg_oak_M_01, veg_oak_L_01, veg_oak_L_02 (реф docs/refs/deep_forest.jpg).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_oak.py [-- имя ...]

veg_oak_S_01 — молодой дуб для луга и опушки (замена лиственных деревьев KayKit, итерация 3).

Толстый короткий ствол с корнями-контрфорсами, 3–5 главных сучьев расходятся из развилки,
от них ветви к клубам кроны. Крона — клубы как у кустов (docs/STYLE.md §3): ядро-сфера
(сплошной образец) + карточки дубовых листьев (атлас флоры, тайл «oak»), развёрнутые наружу;
у каждого клуба свой градиент и сферические нормали. Широкая раскидистая шапка, низ кроны
поднят — ствол и сучья видны в изометрии.
LOD1 — те же клубы реже и крупнее, без мелких ветвей, ствол с 4 гранями.
Плотность карточек подбирается под целевой бюджет (детерминированно), как у ели.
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

Z = Vector((0, 0, 1))
# h — высота, R — радиус кроны, r0 — радиус ствола, fork — высота развилки (доля h),
# limbs — главных сучьев, clumps — клубов кроны, target — треугольников LOD0
OAKS = {
    "veg_oak_S_01": dict(h=4.4, R=2.0, r0=0.17, fork=0.46, limbs=3, clumps=8, target=1800, seed=300),
    "veg_oak_M_01": dict(h=6.0, R=2.6, r0=0.3, fork=0.42, limbs=4, clumps=8, target=2400, seed=301),
    "veg_oak_L_01": dict(h=8.5, R=3.6, r0=0.42, fork=0.4, limbs=5, clumps=10, target=3300, seed=302),
    "veg_oak_L_02": dict(h=8.0, R=4.0, r0=0.45, fork=0.36, limbs=5, clumps=11, target=3500, seed=303),
}


def fib_dirs(n, min_z=-0.45):
    out = []
    golden = math.pi * (3 - math.sqrt(5))
    i = 0
    while len(out) < n:
        z = 1 - (i + 0.5) / (n * 1.35)
        i += 1
        if z < min_z:
            break
        r = math.sqrt(max(0.0, 1 - z * z))
        out.append(Vector((math.cos(golden * i) * r, math.sin(golden * i) * r, z)))
    return out


def crown_layout(p, rng):
    """Центры и радиусы клубов: верхушка + кольцо по краю шапки + внутренние повыше.
    Вынос кроны (кольцо + радиус клуба ≈ 0.95R) меньше ~0.6 высоты её центра: при наклоне камеры
    58° (style.json → camera) основание ствола с корнями выглядывает из-под кроны."""
    h, R = p["h"], p["R"]
    out = [(Vector((rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), h - R * 0.4)), R * 0.55)]
    n = p["clumps"] - 1
    off = rng.uniform(0, 2 * math.pi)
    for i in range(n):
        a = off + 2 * math.pi * i / n + rng.uniform(-0.2, 0.2)
        outer = i % 3 != 2
        rr = R * (rng.uniform(0.48, 0.56) if outer else rng.uniform(0.2, 0.3))
        z = h * (rng.uniform(0.66, 0.72) if outer else rng.uniform(0.78, 0.84))
        out.append((Vector((math.cos(a) * rr, math.sin(a) * rr, z)), R * rng.uniform(0.4, 0.46)))
    return out


def clump(mb, c, r, rng, cards_k, core):
    leaves = veg.FLORA["oak"]
    if core:
        u0, v0, u1, v1 = veg.FLORA_SWATCH["oak"]
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r * 0.66, location=(0, 0, 0))
        ico = bpy.context.object
        base = len(mb.verts)
        for v in ico.data.vertices:
            co = v.co.copy()
            co.z *= 0.62
            co *= rng.uniform(0.88, 1.08)
            mb.verts.append(tuple(c + co))
        for poly in ico.data.polygons:
            mb.faces.append(tuple(base + i for i in poly.vertices))
            mb.uvs.append(tuple((u0 + (u1 - u0) * rng.random(), v0 + (v1 - v0) * rng.random()) for _ in poly.vertices))
        bpy.data.objects.remove(ico)
    for d in fib_dirs(max(6, round(cards_k * r))):
        d = (d + Vector(tuple(rng.uniform(-0.15, 0.15) for _ in range(3)))).normalized()
        size = r * rng.uniform(0.9, 1.15)
        side = Matrix.Rotation(rng.uniform(0, math.pi), 3, d) @ d.orthogonal().normalized()
        up = d.cross(side).normalized()
        off = d * r * rng.uniform(0.6, 0.8)
        center = c + Vector((off.x, off.y, off.z * 0.65))      # клуб приплюснут
        veg.card(mb, center - up * size / 2, up, side, size, size, leaves, segments=1)


def bough(mb, a, b, r_a, r_b, sides, rng, bend=0.15):
    """Изогнутая ветвь от a к b: середина приподнята и смещена вбок."""
    a, b = Vector(a), Vector(b)
    d = b - a
    side = d.cross(Z)
    side = side.normalized() if side.length > 1e-4 else Vector((1, 0, 0))
    m = a + d * 0.5 + Z * d.length * bend + side * d.length * rng.uniform(-0.1, 0.1)
    veg.tube(mb, [a, m, b], [r_a, (r_a + r_b) / 2, r_b], sides)


def wood(p, layout, rng, sides, twigs):
    mb = veg.MeshBuilder()
    h, r0 = p["h"], p["r0"]
    fork = Vector((rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), h * p["fork"]))
    veg.tube(mb, [(0, 0, -0.1), (0, 0, 0.35), fork * 0.6, fork],
             [r0 * 1.7, r0 * 1.1, r0 * 0.95, r0 * 0.85], sides)
    # корни-контрфорсы: от ствола наружу и в землю
    n_roots = 5 if sides > 4 else 4
    off = rng.uniform(0, 2 * math.pi)
    for k in range(n_roots):
        a = off + 2 * math.pi * k / n_roots + rng.uniform(-0.25, 0.25)
        out = Vector((math.cos(a), math.sin(a), 0))
        veg.tube(mb, [out * r0 * 0.5 + Z * 0.55, out * r0 * 1.6 + Z * 0.12, out * r0 * rng.uniform(2.8, 3.6) - Z * 0.08],
                 [r0 * 0.5, r0 * 0.32, r0 * 0.08], max(3, sides - 2))
    # главные сучья: клубы делятся по углу между сучьями
    limbs = p["limbs"]
    loff = rng.uniform(0, 2 * math.pi)
    groups = [[] for _ in range(limbs)]
    for c, r in layout[1:]:
        a = (math.atan2(c.y, c.x) - loff) % (2 * math.pi)
        groups[int(a / (2 * math.pi) * limbs) % limbs].append((c, r))
    groups[min(range(limbs), key=lambda i: len(groups[i]))].append(layout[0])
    for g in groups:
        if not g:
            continue
        cen = sum((c for c, _ in g), Vector()) / len(g)
        end = fork + (cen - fork) * 0.55
        end.z = max(end.z, fork.z + 0.6)
        r_limb = r0 * rng.uniform(0.5, 0.6)
        bough(mb, fork, end, r_limb, r_limb * 0.6, sides, rng, bend=0.05)
        for c, r in g:
            tip = end + (c - end) * 0.8
            bough(mb, end, tip, r_limb * 0.55, 0.03, max(3, sides - 3), rng, bend=0.12)
            if twigs:
                for _ in range(2):
                    q = end + (tip - end) * rng.uniform(0.4, 0.7)
                    tw = q + (Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.2, 0.6))).normalized()
                              * r * rng.uniform(0.5, 0.8))
                    veg.tube(mb, [q, tw], [r_limb * 0.18, 0.012], 3)
    return mb


def make(name, p, cards_k, sides, twigs, core, suffix):
    rng = random.Random(p["seed"])                 # одинаковая форма у LOD0 и LOD1
    layout = crown_layout(p, rng)
    trunk = wood(p, layout, random.Random(p["seed"] + 1), sides, twigs).build(f"{name}_wood{suffix}",
                                                                              veg.bark_material("bark_oak"))
    veg.solid_colors(trunk)
    objs = [trunk]
    rng2 = random.Random(p["seed"] * 7 + sides)
    for i, (c, r) in enumerate(layout):
        mb = veg.MeshBuilder()
        clump(mb, c, r, rng2, cards_k, core)
        o = mb.build(f"{name}_crown{i}{suffix}", veg.flora_material())
        veg.finish_foliage(o, c - Vector((0, 0, r * 0.3)))
        objs.append(o)
    return objs


def build(name, p):
    def tris_for(k):
        objs = make(name, p, k, 7, True, True, "_probe")
        t = veg.tris(objs)
        for o in objs:
            bpy.data.objects.remove(o)
        return t

    lo, hi = 2.0, 80.0
    for _ in range(12):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if tris_for(mid) < p["target"] else (lo, mid)
    lod0 = make(name, p, lo, 7, True, True, "")
    lod1 = make(name, p, lo * 0.35, 4, False, True, "_l1")
    export.export_asset(lod0, name, "veg", lod=True, lod1_objs=lod1)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, p in OAKS.items():
        if not only or name in only:
            build(name, p)


main()
