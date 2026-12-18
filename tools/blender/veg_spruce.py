"""Ели P0: veg_spruce S/M/L/XL и сухие veg_spruce_dead ×2.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_spruce.py

Живая ель (docs/STYLE.md §3): конусные ярусы лап из изогнутых карточек атласа, острая
макушка из двух скрещённых карточек, рваный край (разброс длины лап), внутренние
конусы-ядра (сплошной образец хвои) — чтобы крона не просвечивала.
Крона одним объектом: градиент сверху вниз + сферические нормали (style.py).
LOD1 строится отдельно: меньше лап, крупнее, проще — Decimate ломает карточки.

Сухая ель: ствол и голые ветви-трубки с отростками, без листвы.
Результат: raw/veg/veg_spruce_<размер>_01.glb, raw/veg/veg_spruce_dead_<размер>_01.glb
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

# размер: высота м, радиус нижнего яруса м, ярусов, целевые треугольники LOD0
SPRUCE = {
    "S":  dict(h=3.0,  r=0.8, tiers=8,  target=1600, seed=11),
    "M":  dict(h=5.0,  r=1.25, tiers=10, target=2200, seed=12),
    "L":  dict(h=8.0,  r=1.85, tiers=13, target=3000, seed=13),
    "XL": dict(h=12.0, r=2.6, tiers=16, target=3800, seed=14),
}
DEAD = {
    "M": dict(h=5.5, r=1.3, tiers=12, broken=False, seed=21),
    "L": dict(h=8.5, r=1.9, tiers=15, broken=True,  seed=22),
}


def trunk(h, r0, sides, broken=False, rng=None):
    mb = veg.MeshBuilder()
    top = h * (0.78 if broken else 0.92)
    pts = [(0, 0, -0.05), (0, 0, 0.25), (0, 0, top * 0.5), (0, 0, top)]
    radii = [r0 * 1.45, r0, r0 * 0.62, r0 * (0.35 if broken else 0.12)]
    if broken:  # слом с наклоном
        pts[-1] = (rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1), top)
    veg.tube(mb, pts, radii, sides)
    return mb


def tier_layout(p, rng):
    """[(z, радиус)] ярусов снизу вверх."""
    h, r, n = p["h"], p["r"], p["tiers"]
    z0, z1 = h * 0.14, h * 0.86
    out = []
    for i in range(n):
        t = i / (n - 1)
        z = z0 + (z1 - z0) * t + rng.uniform(-0.15, 0.15) * (z1 - z0) / n
        rr = r * (1 - t) ** 0.9 + 0.18 * r * (1 - t) + 0.12
        out.append((z, rr))
    return out


def skirt(mb, z, rr, z_top, r_top, teeth, rng):
    """Юбка яруса: выпуклый усечённый конус с зубчатым нижним краем.
    Возвращает точки зубцов (для карточек) и (z_низ, z_верх) яруса."""
    uv = veg.SWATCH["needle"]
    u0, v0, u1, v1 = uv
    n = teeth * 2
    off = rng.uniform(0, 2 * math.pi)
    droop = 0.22 * rr
    rings = []
    tips = []
    for ring_t in (0.0, 0.55, 1.0):  # верх, середина, край
        ring = []
        for k in range(n):
            a = off + 2 * math.pi * k / n
            if ring_t == 1.0:
                tooth = k % 2 == 0
                r = rr * (rng.uniform(0.95, 1.08) if tooth else rng.uniform(0.72, 0.84))
                zz = z - droop * (1.0 if tooth else 0.55) + rng.uniform(-0.05, 0.05) * rr
            elif ring_t == 0.55:
                r = r_top + (rr - r_top) * 0.68
                zz = z_top + (z - z_top) * 0.5 + 0.06 * rr
            else:
                r, zz = r_top, z_top
            p = Vector((math.cos(a) * r, math.sin(a) * r, zz))
            ring.append(p)
            if ring_t == 1.0 and k % 2 == 0:
                tips.append((p, a))
        rings.append(ring)
    for i in range(2):
        for k in range(n):
            k2 = (k + 1) % n
            # обход против часовой, если смотреть снаружи: нормаль наружу
            q = [rings[i][k], rings[i + 1][k], rings[i + 1][k2], rings[i][k2]]
            mb.poly(q, [(u0, v1), (u0, v0), (u1, v0), (u1, v1)])
    z_low = min(p.z for p in rings[2])
    return tips, (z_low, z_top)


def crown(p, tiers, extra, card_segments, card_scale, teeth_k, rng):
    mb = veg.MeshBuilder()
    sprig = veg.ATLAS["sprig"]
    bands = []
    for i, (z, rr) in enumerate(tiers):
        last = i + 1 == len(tiers)
        z_next = tiers[i + 1][0] if not last else p["h"] * 0.97
        z_top = z + (z_next - z) * (1.0 if last else 1.45)
        r_top = 0.0 if last else rr * 0.22
        teeth = max(5, round(teeth_k * rr))
        tips, band = skirt(mb, z, rr, z_top, r_top, teeth, rng)
        bands.append(band)
        # лапы: по одной с каждого зубца + extra на ярус — мягкий рваный край
        anchors = [(tp, a) for tp, a in tips]
        for _ in range(round(extra * rr)):
            a = rng.uniform(0, 2 * math.pi)
            t = rng.uniform(0.55, 0.95)
            anchors.append((Vector((math.cos(a) * rr * t, math.sin(a) * rr * t, z - 0.15 * rr * t)), a))
        for tp, a in anchors:
            radial = Vector((math.cos(a), math.sin(a), 0))
            tangent = Vector((-math.sin(a), math.cos(a), 0))
            L = rr * rng.uniform(0.42, 0.6) * card_scale
            d = (radial + Vector((0, 0, rng.uniform(-0.2, 0.12)))).normalized()
            origin = tp - radial * L * 0.45
            veg.card(mb, origin, d, tangent, L, L * 0.8 * card_scale, sprig, segments=card_segments,
                     bend=0.22 / card_segments, twist=rng.uniform(-0.5, 0.5))
    # макушка: две скрещённые вертикальные лапы над вершиной последней юбки
    ztop = tiers[-1][0]
    L = p["h"] - ztop + 0.05
    for a in (0.0, math.pi / 2):
        veg.card(mb, (0, 0, ztop), (0, 0, 1), (math.cos(a), math.sin(a), 0), L, L * 0.5, sprig, segments=2)
    return mb, bands


def build_spruce(size, p):
    mat_leaf, mat_bark = veg.atlas_material(), veg.bark_material("bark")

    def make(extra, segments, scale, sides, teeth_k, suffix):
        rng = random.Random(p["seed"])  # одинаковые ярусы у LOD0 и LOD1
        tiers = tier_layout(p, rng)
        rng2 = random.Random(p["seed"] * 7 + segments)
        mb, bands = crown(p, tiers, extra, segments, scale, teeth_k, rng2)
        cr = mb.build(f"crown{suffix}", mat_leaf)
        veg.finish_foliage(cr, (0, 0, tiers[0][0] + (p["h"] - tiers[0][0]) * 0.35), bands=bands)
        tr = trunk(p["h"], 0.05 + 0.022 * p["h"], sides).build(f"trunk{suffix}", mat_bark)
        veg.solid_colors(tr)
        return [tr, cr]

    def tris_for(extra):
        objs = make(extra, 2, 1.0, 6, 7.0, "_probe")
        t = veg.tris(objs)
        for o in objs:
            bpy.data.objects.remove(o)
        return t

    # плотность лап подбирается под целевой бюджет (детерминированно)
    lo, hi = 0.0, 80.0
    for _ in range(14):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if tris_for(mid) < p["target"] else (lo, mid)
    extra = lo
    lod0 = make(extra, 2, 1.0, 6, 7.0, "")
    lod1 = make(extra * 0.3, 1, 1.15, 4, 5.0, "_l1")
    export.export_asset(lod0, f"veg_spruce_{size}_01", "veg", lod=True, lod1_objs=lod1)


def branch(mb, start, direction, length, radius, rng, twigs=True):
    d = Vector(direction).normalized()
    side = d.cross(Vector((0, 0, 1)))
    if side.length < 1e-3:
        side = Vector((1, 0, 0))
    side.normalize()
    pts = [Vector(start)]
    for k in range(2):
        d = (Matrix.Rotation(-rng.uniform(0.15, 0.35), 3, side) @ d).normalized()
        pts.append(pts[-1] + d * length / 2)
    veg.tube(mb, pts, [radius, radius * 0.55, radius * 0.15], 3)
    if twigs:
        for _ in range(rng.choice((1, 2))):
            t = rng.uniform(0.35, 0.75)
            p0 = pts[0].lerp(pts[-1], t)
            td = (d + side * rng.choice((-1, 1)) * rng.uniform(0.6, 1.0) + Vector((0, 0, rng.uniform(-0.1, 0.3))))
            veg.tube(mb, [p0, p0 + td.normalized() * length * rng.uniform(0.25, 0.4)], [radius * 0.4, radius * 0.08], 3)


def build_dead(size, p):
    mat = veg.bark_material("bark_dead")

    def make(per_tier, twigs, sides, suffix):
        rng = random.Random(p["seed"])
        tiers = tier_layout(p, rng)
        mb = trunk(p["h"], 0.06 + 0.024 * p["h"], sides, broken=p["broken"], rng=random.Random(p["seed"]))
        top = p["h"] * (0.78 if p["broken"] else 0.92)
        for z, rr in tiers:
            if z > top - 0.2:
                continue
            n = max(3, round(per_tier * (0.5 + rr / p["r"] * 0.5)))
            off = rng.uniform(0, 2 * math.pi)
            for j in range(n):
                if rng.random() < 0.18:  # обломанные — пропуски
                    continue
                a = off + 2 * math.pi * (j + rng.uniform(-0.25, 0.25)) / n
                d = Vector((math.cos(a), math.sin(a), rng.uniform(-0.15, 0.2)))
                L = rr * rng.uniform(0.55, 1.0) * (0.6 if rng.random() < 0.25 else 1.0)
                branch(mb, (0, 0, z), d, L, 0.025 + 0.012 * rr, rng, twigs=twigs)
        o = mb.build(f"dead{suffix}", mat)
        veg.solid_colors(o)
        return [o]

    lod0 = make(10, True, 6, "")
    lod1 = make(5, False, 4, "_l1")
    export.export_asset(lod0, f"veg_spruce_dead_{size}_01", "veg", lod=True, lod1_objs=lod1)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for size, p in SPRUCE.items():
        build_spruce(size, p)
    for size, p in DEAD.items():
        build_dead(size, p)


main()
