"""Сухие лиственные деревья: veg_tree_dead_M_01, veg_tree_dead_L_01 (итерация 3, замена Tree_Bare KayKit).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_tree_dead.py [-- имя ...]

Проклятый лес, Lantern Hill, The Scorch: корявый голый ствол с корнями-контрфорсами, развилка
на 3–4 сука, каждый ветвится до 4 уровней с изломами («скрюченные пальцы»), часть веток
обломана. Без листвы: только кора bark_dead (style.json → albedo_colors), затенение у земли —
COLOR_0 (veg.solid_colors).
Форма — дерево сучьев, построенное один раз из seed; LOD0 рисует все уровни и 7 граней ствола,
LOD1 — без последнего уровня и с 4 гранями: силуэт тот же.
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
# h — высота развилки, r0 — радиус ствола, limbs — главных сучьев, depth — уровней ветвления,
# lean — наклон ствола, spread — раскрытие сучьев (рад)
TREES = {
    "veg_tree_dead_M_01": dict(h=2.2, r0=0.24, limbs=3, depth=4, L=2.4, lean=0.12, spread=1.0, seed=501),
    "veg_tree_dead_L_01": dict(h=2.8, r0=0.34, limbs=4, depth=4, L=3.0, lean=0.08, spread=1.05, seed=502),
}


def rotate_toward(d, axis, a):
    return (Matrix.Rotation(a, 3, axis) @ d).normalized()


def perp(d, rng):
    p = d.cross(Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))))
    return p.normalized() if p.length > 1e-4 else d.orthogonal().normalized()


def gnarled(p0, d, L, rng, segs=3, kink=0.35, up=0.0):
    """Точки изломанной ветви: на каждом отрезке направление поворачивается на случайный угол."""
    pts = [Vector(p0)]
    for _ in range(segs):
        d = rotate_toward(d, perp(d, rng), rng.uniform(-kink, kink))
        d = (d + Z * up).normalized()
        pts.append(pts[-1] + d * L / segs)
    return pts, d


def grow(p):
    """Список ветвей: (точки, радиус начала, радиус конца, уровень). Ствол — уровень 0."""
    rng = random.Random(p["seed"])
    out = []
    lean = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0)).normalized() * p["lean"]
    trunk, d = gnarled(Vector((0, 0, -0.15)), (Z + lean).normalized(), p["h"] + 0.15, rng, segs=4, kink=0.12)
    out.append((trunk, p["r0"], p["r0"] * 0.8, 0))
    # корни-контрфорсы
    off = rng.uniform(0, 2 * math.pi)
    for k in range(5):
        a = off + 2 * math.pi * k / 5 + rng.uniform(-0.3, 0.3)
        o = Vector((math.cos(a), math.sin(a), 0))
        out.append(([o * p["r0"] * 0.5 + Z * 0.5, o * p["r0"] * 1.5 + Z * 0.1, o * p["r0"] * rng.uniform(2.6, 3.4) - Z * 0.1],
                     p["r0"] * 0.5, p["r0"] * 0.08, 1))

    def branch(start, d, L, r, level):
        broken = level >= 2 and rng.random() < 0.15
        if broken:
            L *= rng.uniform(0.25, 0.4)
        # вверх тянутся нижние уровни, концы — вбок и чуть вниз («пальцы»)
        up = 0.12 if level <= 1 else (-0.12 if level >= 3 else 0.0)
        pts, d_end = gnarled(start, d, L, rng, segs=3, kink=0.3 + 0.08 * level, up=up)
        r_end = r * (0.78 if not broken else 0.9)
        out.append((pts, r, r_end, level))
        if broken or level >= p["depth"]:
            return
        n = rng.choice((2, 2, 3))
        for j in range(n):
            t = rng.uniform(0.55, 0.95) if j < n - 1 else 1.0
            k = min(int(t * (len(pts) - 1)), len(pts) - 2)
            q = pts[k].lerp(pts[k + 1], t * (len(pts) - 1) - k)
            nd = rotate_toward(d_end, perp(d_end, rng), rng.uniform(0.35, 0.8))
            branch(q, nd, L * rng.uniform(0.58, 0.75), max(r_end * rng.uniform(0.72, 0.88), 0.018), level + 1)

    top = trunk[-1]
    a0 = rng.uniform(0, 2 * math.pi)
    for i in range(p["limbs"]):
        a = a0 + 2 * math.pi * i / p["limbs"] + rng.uniform(-0.3, 0.3)
        dd = (Z * math.cos(p["spread"]) + Vector((math.cos(a), math.sin(a), 0)) * math.sin(p["spread"])).normalized()
        branch(top - Z * rng.uniform(0, 0.4), dd, p["L"] * rng.uniform(0.8, 1.0), p["r0"] * rng.uniform(0.6, 0.7), 1)
    return out


def make(name, branches, max_level, sides0, suffix):
    mb = veg.MeshBuilder()
    for pts, ra, rb, level in branches:
        if level > max_level:
            continue
        sides = max(3, sides0 - level)
        radii = [ra + (rb - ra) * i / (len(pts) - 1) for i in range(len(pts))]
        veg.tube(mb, pts, radii, sides)
    o = mb.build(f"{name}{suffix}", veg.bark_material("bark_dead"))
    veg.solid_colors(o)
    return [o]


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, p in TREES.items():
        if only and name not in only:
            continue
        br = grow(p)
        lod0 = make(name, br, p["depth"], 7, "")
        lod1 = make(name, br, p["depth"] - 1, 4, "_l1")
        export.export_asset(lod0, name, "veg", lod=True, lod1_objs=lod1)


main()
