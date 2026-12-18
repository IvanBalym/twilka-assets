"""Мёртвое дерево P1: брёвна, пни, ветки на земле (реф docs/refs/autumn_frost.jpg, лес).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_deadwood.py

veg_log_{M,L}_01      упавшее бревно, слегка изогнутое, мшистое; спилы / слом — светлая древесина,
                      у L на одном конце выворотень (корни веером). Кора — tiling tex_log_bark (UV в тайлах).
veg_stump_{S,M}_01    пень: S спилен ровно, M обломан зубцами; корни уходят в землю.
veg_branches_0{1,2,3} сухие ветки на земле: 01 — несколько веток, 02 — большая развилка, 03 — куча.
Мох и затенение у земли — COLOR_0 (bld.deadwood_shade). Seed фиксирован.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import bld  # noqa: E402
import export  # noqa: E402
import veg  # noqa: E402

Z = Vector((0, 0, 1))


def rot_z(v, a):
    return Matrix.Rotation(a, 3, "Z") @ Vector(v)


# --- брёвна ---------------------------------------------------------------------

def log_half(b, center, d, length, r, rng, segs=3, sides=8):
    """Половина бревна от центра в направлении d: сегменты с лёгким изгибом и сужением,
    на конце — спил (wood_end)."""
    p = Vector(center)
    d = Vector(d).normalized()
    for i in range(segs):
        rr = r * (1 - 0.12 * (i + 1) / segs)
        d = (Matrix.Rotation(rng.uniform(-0.07, 0.07), 3, "Z") @ d).normalized()
        q = p + d * length / segs
        last = i == segs - 1
        # сегменты чуть перекрываются, чтобы на изгибе не было щели
        b.log(p - d * r * 0.08, q, rr, key="log", sides=sides, cap=last, tip_key="wood_end",
              phase=0.3)
        p = q
    return p


def log(name, length, r, seed, rootball=False, moss=0.55):
    rng = random.Random(seed)
    b = bld.Builder(seed)
    c = Vector((0, 0, r * 0.85))                         # бревно чуть просело в землю
    d = Vector((1, 0, 0))
    end_a = log_half(b, c, d, length / 2, r, rng)
    end_b = log_half(b, c, -d, length / 2, r * 1.05, rng)
    # обломанные сучья
    for _ in range(3):
        t = rng.uniform(-0.35, 0.35) * length
        side = rng.choice((-1, 1))
        a0 = c + d * t
        out = (Vector((0, side * 0.8, 0.6 + rng.uniform(0, 0.4)))).normalized()
        b.log(a0, a0 + out * r * rng.uniform(1.6, 2.6), r * 0.22, key="log", sides=5,
              point=r * 0.5, tip_key="log")
    if rootball:
        # выворотень на конце end_b: корни веером в плоскости спила, концы уходят в землю
        n = 6
        for k in range(n):
            # веер в стороны и вниз (верхних корней нет — выворотень лежит на боку)
            a = math.pi * (-0.15 + 1.3 * k / (n - 1)) + rng.uniform(-0.12, 0.12)
            radial = Vector((0, math.cos(a), -abs(math.sin(a)) * 0.6 + 0.25))
            tip = end_b + radial * r * rng.uniform(1.8, 2.5) - d * r * 0.6
            tip.z = max(tip.z, -0.05)
            b.log(end_b + d * r * 0.3, tip, r * 0.3, key="log", sides=5, point=r * 0.6, tip_key="log")
    o = b.build(name, shade=bld.deadwood_shade(seed=seed * 0.37, moss=moss))
    o.data.transform(Matrix.Rotation(rng.uniform(-0.4, 0.4), 4, "Z"))   # в меш: pivot по bbox
    export.export_asset([o], name, "veg")


# --- пни ------------------------------------------------------------------------

def stump(name, r, h, seed, broken=False, moss=0.4):
    rng = random.Random(seed)
    b = bld.Builder(seed)
    sides = 9
    prof = [(r * 1.4, -0.05), (r * 1.18, 0.07), (r * 1.03, 0.22), (r, h * 0.6), (r * 0.97, h)]
    rings = b.lathe((0, 0, 0), prof, "log", sides=sides, cap=False, phase=0.2)
    top = rings[-1]
    if not broken:
        b.poly(top, "wood_end", Vector((1, 0, 0)))
    else:
        # слом: зубцы по кругу, середина ниже — щепа
        mid = Vector((0, 0, h + r * 0.15))
        spikes = []
        for i in range(sides):
            a = top[i]
            # зубцы через один: низкие и высокие, щепа сходится к середине чуть выше края
            hi = r * rng.uniform(0.45, 0.8) if i % 2 == 0 else r * rng.uniform(0.0, 0.15)
            spikes.append(a + Vector((0, 0, hi)) - Vector((a.x, a.y, 0)) * 0.12)
        for i in range(sides):
            j = (i + 1) % sides
            b.poly([top[i], top[j], spikes[j], spikes[i]], "log")          # кора до зубца
            b.poly([spikes[i], spikes[j], mid], "wood_end")                # щепа внутри
    # корни: пологие, заострённые, уходят под землю
    n = 5
    for k in range(n):
        a = 2 * math.pi * k / n + rng.uniform(-0.25, 0.25)
        out = Vector((math.cos(a), math.sin(a), 0))
        p0 = out * r * 0.75 + Vector((0, 0, r * 0.7))
        p1 = out * r * rng.uniform(1.6, 2.1) + Vector((0, 0, -0.04))
        b.log(p0, p1, r * 0.38, key="log", sides=5, point=r * 0.35, tip_key="log")
    o = b.build(name, shade=bld.deadwood_shade(seed=seed * 0.41, moss=moss))
    export.export_asset([o], name, "veg")


# --- ветки на земле ---------------------------------------------------------------

def stick(mb, start, d, length, radius, rng, twigs=1):
    d = Vector(d).normalized()
    side = d.cross(Z).normalized()
    pts = [Vector(start)]
    for _ in range(3):
        d = (Matrix.Rotation(rng.uniform(-0.25, 0.25), 3, "Z") @ d).normalized()
        pts.append(pts[-1] + d * length / 3)
    for p in pts:
        p.z = radius + rng.uniform(0, radius * 0.5)
    veg.tube(mb, pts, [radius, radius * 0.8, radius * 0.5, radius * 0.2], 3)
    for _ in range(twigs):
        t = rng.uniform(0.25, 0.75)
        p0 = pts[0].lerp(pts[-1], t)
        td = (d + side * rng.choice((-1, 1)) * rng.uniform(0.5, 1.0)).normalized()
        p1 = p0 + td * length * rng.uniform(0.2, 0.35)
        p1.z = radius * 0.4
        veg.tube(mb, [p0, p1], [radius * 0.45, radius * 0.1], 3)


def branches(name, sticks, seed):
    """sticks: [(старт (x, y), угол, длина, радиус, сучков)]."""
    rng = random.Random(seed)
    mb = veg.MeshBuilder()
    for (x, y), a, length, radius, tw in sticks:
        stick(mb, (x, y, 0), rot_z((1, 0, 0), a), length, radius, rng, tw)
    o = mb.build(name, veg.bark_material("bark"))      # сухие, но не седые: читаются на подстилке
    export.export_asset([o], name, "veg")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    log("veg_log_M_01", 2.4, 0.17, 111)
    log("veg_log_L_01", 3.6, 0.27, 112, rootball=True, moss=0.7)
    stump("veg_stump_S_01", 0.2, 0.35, 121)
    stump("veg_stump_M_01", 0.32, 0.55, 122, broken=True, moss=0.55)
    branches("veg_branches_01", [((-0.4, -0.2), 0.3, 0.9, 0.04, 1), ((0.1, 0.25), -0.5, 0.7, 0.035, 1),
                                 ((-0.1, -0.45), 1.9, 0.6, 0.03, 0), ((0.35, -0.1), 2.6, 0.5, 0.028, 1)], 131)
    branches("veg_branches_02", [((-0.8, 0), 0.1, 1.7, 0.06, 2), ((-0.1, 0.05), 0.7, 0.8, 0.04, 1),
                                 ((0.3, -0.02), -0.6, 0.6, 0.035, 1)], 132)
    branches("veg_branches_03", [((-0.5 + 0.15 * i, -0.3 + 0.1 * (i % 3)), 0.4 * i - 1.2, 0.8 + 0.1 * (i % 3),
                                  0.035, i % 2) for i in range(7)], 133)


main()
