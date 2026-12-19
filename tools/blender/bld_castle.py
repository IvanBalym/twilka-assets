"""Замок на возвышении P1: стены, башни, донжон — в масштабе надвратной башни bld_castle_gate_01.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/bld_castle.py [-- имя ...]

  bld_castle_wall_straight_01  прямая стена, модуль 8 м (x −4..4); снаружи −Y, внутри +Y
  bld_castle_wall_corner_01    угол: плечи (−4,0)→(0,0)→(0,4), снаружи −Y и +X
  bld_castle_wall_end_01       торец: стена (−4,0)→(0,0), закрытый конец с угловой кладкой
  bld_castle_wall_broken_01    прямая с проломом: обвал до 1–3 м, обломки снаружи и внутри
  bld_castle_tower_round_01    круглая башня с машикулями и зубцами (ставится на точку сетки)
  bld_castle_tower_square_01   квадратная башня 5.2 м с угловой кладкой
  bld_castle_keep_01           донжон: корпус 11×9 м, угловые башенки с шатрами, сланцевая
                               кровля за парапетом, вход по ступеням, знамя (ткань — tint)

Стена: высота боевого хода 7 м, толщина 2.4 м, откос цоколя снаружи, парапет с зубцами снаружи
и низкий бортик внутри, пояс и бойницы. Стены — модули сетки 8 м (budgets.bld_castle_wall.modular,
pivot — точка сетки). Башни и донжон — с _LOD1. Кладка — tex_stone_wall (bld MATS «masonry»),
затенение у земли — bld.house_shade. Seed фиксирован.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import bld  # noqa: E402
import export  # noqa: E402

Z = Vector((0, 0, 1))
X = Vector((1, 0, 0))
Y = Vector((0, 1, 0))
NO_EAVE = 1e3
T = 1.2          # полутолщина стены
H = 7.0          # боевой ход
ASSETS = {}


def asset(fn):
    ASSETS[fn.__name__] = fn
    return fn


def finish(b, name, z_eave=NO_EAVE, moss=0.4):
    return b.build(name, shade=bld.house_shade(z_eave, seed=len(name) * 0.7, moss=moss))


def v2(x, y, z=0.0):
    return Vector((x, y, z))


# --- стена ---------------------------------------------------------------------

def offsets(path, d):
    """Смещённая полилиния: d > 0 — наружу (справа по ходу), углы — по биссектрисе (митра)."""
    pts = [v2(*p) for p in path]
    ns = []
    for i in range(len(pts) - 1):
        t = (pts[i + 1] - pts[i]).normalized()
        ns.append(Vector((t.y, -t.x, 0)))
    out = []
    for i, p in enumerate(pts):
        if i == 0:
            n = ns[0]
        elif i == len(pts) - 1:
            n = ns[-1]
        else:
            n = (ns[i - 1] + ns[i]) / (1 + ns[i - 1].dot(ns[i]))     # митра: d вдоль обеих нормалей
        out.append(p + n * d)
    return out, ns


def wall_run(b, rng, path, detail, h=H, cap_start=False, cap_end=False):
    """Стена по полилинии path [(x, y)]: снаружи справа по ходу."""
    outer, ns = offsets(path, T)
    inner, _ = offsets(path, -T)
    foot, _ = offsets(path, T + 0.4)            # низ откоса цоколя
    zb, zs = -0.3, 1.6                          # низ, верх откоса
    for i in range(len(path) - 1):
        n = ns[i]
        t = (outer[i + 1] - outer[i]).normalized()
        oa, oc, ia, ic, fa, fc = outer[i], outer[i + 1], inner[i], inner[i + 1], foot[i], foot[i + 1]
        b.poly_dir([fa + Z * zb, fc + Z * zb, oc + Z * zs, oa + Z * zs], "masonry", n + Z * 0.3, grain=t)
        b.poly_dir([oa + Z * zs, oc + Z * zs, oc + Z * h, oa + Z * h], "masonry", n, grain=t)
        b.poly_dir([ia + Z * zb, ic + Z * zb, ic + Z * h, ia + Z * h], "masonry", -n, grain=t)
        b.poly_dir([ia + Z * h, ic + Z * h, oc + Z * h, oa + Z * h], "masonry", Z, grain=t)
        # парапет с зубцами снаружи
        L = (oc - oa).length
        b.box(oa + Z * h, t * L, -n * 0.5, Z * 1.0, "masonry", skip=("-z",), grain=t)
        b.merlons(oa, oc, n, h + 1.0, h=0.8, w=0.75 if detail else 1.2, gap=0.55 if detail else 0.8, d=0.5)
        if detail:
            # бортик внутри, пояс снаружи, бойницы
            b.box(ia + Z * h, t * L, n * 0.35, Z * 0.6, "masonry", skip=("-z",), grain=t)
            b.box(oa + Z * (h - 0.7), t * L, n * 0.14, Z * 0.28, "masonry", grain=t)
            k = max(1, int(L / 2.7))
            for j in range(k):
                p = oa + t * (L * (j + 0.5) / k) + n * 0.01 + Z * 3.4
                b.poly_dir([p - t * 0.12, p + t * 0.12, p + t * 0.12 + Z * 1.0, p - t * 0.12 + Z * 1.0], "window", n)
    for cap, k, sgn in ((cap_start, 0, -1), (cap_end, -1, 1)):
        if not cap:
            continue
        i0 = 0 if k == 0 else len(path) - 1
        t = (outer[1] - outer[0]).normalized() if k == 0 else (outer[-1] - outer[-2]).normalized()
        d = t * sgn
        o, ii, f = outer[i0], inner[i0], foot[i0]
        b.poly_dir([ii + Z * (-0.3), f + Z * (-0.3), o + Z * 1.6, o + Z * H, ii + Z * H], "masonry", d)
        b.poly_dir([o + Z * (h + 1.0), o - (o - ii).normalized() * 0.5 + Z * (h + 1.0),
                    o - (o - ii).normalized() * 0.5 + Z * h, o + Z * h], "masonry", d)
        if detail:   # угловая кладка торца
            b.quoins(o, -d, ii - o, 1.6, h - 0.2, size=0.55)


def rubble(b, rng, center, spread, n, size=(0.35, 0.9)):
    for _ in range(n):
        a, r = rng.uniform(0, 2 * math.pi), spread * math.sqrt(rng.random())
        s = rng.uniform(*size)
        p = Vector(center) + v2(math.cos(a) * r * 1.4, math.sin(a) * r)
        ang = rng.uniform(0, math.pi)
        e1 = v2(math.cos(ang), math.sin(ang)) * s
        e2 = v2(-math.sin(ang), math.cos(ang)) * s * rng.uniform(0.6, 1.0)
        b.box(p - e1 / 2 - e2 / 2 + Z * (-0.15), e1, e2, Z * s * rng.uniform(0.45, 0.75), "masonry", skip=("-z",))


@asset
def bld_castle_wall_straight_01():
    b = bld.Builder(401)
    wall_run(b, random.Random(401), [(-4, 0), (4, 0)], True)
    return finish(b, "cw"), dict(pivot="origin")


@asset
def bld_castle_wall_corner_01():
    b = bld.Builder(402)
    wall_run(b, random.Random(402), [(-4, 0), (0, 0), (0, 4)], True)
    # угловая кладка на внешнем углу
    b.quoins(v2(T, -T), -X, Y, 1.6, H - 0.2, size=0.55)
    return finish(b, "cw"), dict(pivot="origin")


@asset
def bld_castle_wall_end_01():
    b = bld.Builder(403)
    wall_run(b, random.Random(403), [(-4, 0), (0, 0)], True, cap_end=True)
    return finish(b, "cw"), dict(pivot="origin")


@asset
def bld_castle_wall_broken_01():
    b = bld.Builder(404)
    rng = random.Random(404)
    x0, x1 = -1.4, 1.8                                   # пролом
    wall_run(b, rng, [(-4, 0), (x0, 0)], True, cap_end=True)
    wall_run(b, rng, [(x1, 0), (4, 0)], True, cap_start=True)
    # обвал: ступенчатые остатки кладки, к середине ниже
    k = 6
    for i in range(k):
        xa = x0 + (x1 - x0) * i / k
        xb = x0 + (x1 - x0) * (i + 1) / k
        m = abs((i + 0.5) / k - 0.5) * 2                  # 0 в середине, 1 у краёв
        top = 0.9 + 3.2 * m ** 1.5 + rng.uniform(-0.3, 0.3)
        d = rng.uniform(-0.25, 0.25)
        b.aabox((xa, -T + d * 0.5, -0.3), (xb + 0.02, T - 0.1 + d, top), "masonry", skip=("-z",), grain=X)
    rubble(b, rng, v2(0.2, -2.6), 1.4, 9)
    rubble(b, rng, v2(0.3, 2.4), 1.1, 6)
    return finish(b, "cw"), dict(pivot="origin")


# --- башни -----------------------------------------------------------------------

def round_tower(b, rng, detail, R=3.2, h=12.0):
    sides = 20 if detail else 10
    ph = math.pi / sides
    rt = R + 0.45                                            # выступ машикулей
    b.lathe(v2(0, 0), [(R + 0.55, -0.3), (R + 0.1, 1.8), (R, 2.0), (R, h - 1.1)], "masonry",
            sides=sides, cap=False, phase=ph)
    b.lathe(v2(0, 0), [(R, h - 1.1), (rt, h - 0.6), (rt, h)], "masonry", sides=sides, cap=True, phase=ph)
    ring = [v2(math.cos(ph + 2 * math.pi * i / sides) * rt, math.sin(ph + 2 * math.pi * i / sides) * rt)
            for i in range(sides)]
    for i in range(sides):
        a, c = ring[i], ring[(i + 1) % sides]
        n = ((a + c) / 2).normalized()
        if i % 2 == 0:
            b.merlons(a, c, n, h, h=0.85, w=(c - a).length * 0.98, gap=0.0, d=0.45)
        else:
            b.box(a - n * 0.45 + Z * h, c - a, n * 0.45, Z * 0.35, "masonry", skip=("-z",))
        if detail:   # кронштейны машикулей
            t = (c - a).normalized()
            m = (a + c) / 2 - n * 0.45
            b.box(m - t * 0.14 + Z * (h - 1.7), t * 0.28, n * 0.45, Z * 0.6, "masonry", skip=("+z",))
    if detail:
        for z, off in ((3.6, 0.0), (6.8, 0.4), (9.4, 0.8)):
            for k in range(4):
                a = off + k * math.pi / 2
                n = v2(math.cos(a), math.sin(a))
                t = v2(-n.y, n.x)
                p = n * (R + 0.02) + Z * z
                b.poly_dir([p - t * 0.13, p + t * 0.13, p + t * 0.13 + Z * 1.0, p - t * 0.13 + Z * 1.0], "window", n)
        # пояс под машикулями
        b.lathe(v2(0, 0), [(R + 0.12, h - 2.3), (R + 0.12, h - 2.05)], "masonry", sides=sides, cap=False, phase=ph)


def square_tower(b, rng, detail, s=5.2, h=12.5):
    hs = s / 2
    b.aabox((-hs - 0.35, -hs - 0.35, -0.3), (hs + 0.35, hs + 0.35, 1.4), "masonry", skip=("-z",))
    b.aabox((-hs, -hs, 1.4), (hs, hs, h - 0.6), "masonry", skip=("-z", "+z"))
    e = 0.4
    b.aabox((-hs - e, -hs - e, h - 0.6), (hs + e, hs + e, h), "masonry", grain=X)
    corners = [v2(-hs - e, -hs - e), v2(hs + e, -hs - e), v2(hs + e, hs + e), v2(-hs - e, hs + e)]
    for i in range(4):
        a, c = corners[i], corners[(i + 1) % 4]
        n = ((a + c) / 2).normalized()
        b.merlons(a, c, n, h, h=0.85, w=0.7 if detail else 1.1, gap=0.5 if detail else 0.8, d=0.45)
        if detail:
            t = (c - a).normalized()
            L = (c - a).length
            for k in range(int(L / 0.7)):
                p = a + t * (0.35 + k * 0.7) - n * e + Z * (h - 1.3)
                b.box(p - t * 0.12, t * 0.24, n * e, Z * 0.7, "masonry", skip=("+z",))
    for qx in (-hs, hs):           # угловая кладка; в LOD1 — крупными блоками, как у надвратной башни
        for qy in (-hs, hs):
            b.quoins(v2(qx, qy), v2(1 if qx < 0 else -1, 0), v2(0, 1 if qy < 0 else -1), 1.4, h - 1.4,
                     size=0.6 if detail else 1.3)
    if detail:
        for z in (3.8, 7.2, 10.0):
            for n, t in ((-Y, X), (Y, -X), (X, Y), (-X, -Y)):
                p = n * (hs + 0.01) + Z * z
                b.poly_dir([p - t * 0.13, p + t * 0.13, p + t * 0.13 + Z * 1.0, p - t * 0.13 + Z * 1.0], "window", n)


@asset
def bld_castle_tower_round_01():
    out = []
    for detail in (True, False):
        b = bld.Builder(411)
        round_tower(b, random.Random(411), detail)
        out.append(finish(b, "ct" + str(detail)))
    return out[0], dict(lod=True, lod1_objs=[out[1]])


@asset
def bld_castle_tower_square_01():
    out = []
    for detail in (True, False):
        b = bld.Builder(412)
        square_tower(b, random.Random(412), detail)
        out.append(finish(b, "ct" + str(detail)))
    return out[0], dict(lod=True, lod1_objs=[out[1]])


# --- донжон ------------------------------------------------------------------------

def keep(b, rng, detail, hx=5.5, hy=4.5, h=14.0):
    """Корпус с парапетом, сланцевый шатёр внутри парапета, четыре угловые башенки с шатрами."""
    b.aabox((-hx - 0.35, -hy - 0.35, -0.3), (hx + 0.35, hy + 0.35, 1.2), "masonry", skip=("-z",))
    b.aabox((-hx, -hy, 1.2), (hx, hy, h), "masonry", skip=("-z",))
    e = 0.35
    b.aabox((-hx - e, -hy - e, h - 0.5), (hx + e, hy + e, h + 0.05), "masonry", grain=X)
    corners = [v2(-hx - e, -hy - e), v2(hx + e, -hy - e), v2(hx + e, hy + e), v2(-hx - e, hy + e)]
    for i in range(4):
        a, c = corners[i], corners[(i + 1) % 4]
        n = ((a + c) / 2)
        n = v2(0, 1 if n.y > 0 else -1) if abs(n.y) > abs(n.x) else v2(1 if n.x > 0 else -1, 0)
        t = (c - a).normalized()
        # зубцы между башенками
        b.merlons(a + t * 1.6, c - t * 1.6, n, h + 0.05, h=0.8, w=0.7 if detail else 0.9,
                  gap=0.5 if detail else 0.6, d=0.4)
    b.pyramid((0, 0), hx - 0.6, hy - 0.6, h, 4.2, "slate", th=0.2)
    sides = 12 if detail else 8
    rt = 1.6
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = v2(sx * hx, sy * hy)
            b.lathe(c, [(rt + 0.3, -0.3), (rt, 1.4), (rt, h + 2.2), (rt + 0.3, h + 2.6)], "masonry",
                    sides=sides, cap=False)
            b.lathe(c, [(rt + 0.45, h + 2.6), (0.0, h + 6.4)], "slate", sides=sides, cap=False)
            if detail:
                for z in (8.5, h + 0.9):
                    n = v2(sx, sy).normalized()
                    t = v2(-n.y, n.x)
                    p = c + n * (rt + 0.02) + Z * z
                    b.poly_dir([p - t * 0.13, p + t * 0.13, p + t * 0.13 + Z * 1.0, p - t * 0.13 + Z * 1.0],
                               "window", n)
    # окна по фасадам (две строки), вход с юга по ступеням
    for n, t, half, other in ((-Y, X, hx, hy), (Y, -X, hx, hy), (X, Y, hy, hx), (-X, -Y, hy, hx)):
        k = 3 if half > 5 else 2
        for j in range(k):
            off = (j - (k - 1) / 2) * (2 * half - 4.0) / max(k - 1, 1)
            for z in (6.0, 10.0):
                if n == -Y and z == 6.0 and abs(off) < 1.5:
                    continue
                p = n * (other + 0.01) + t * off + Z * z
                bld.window(b, p, t, n, 0.6, 1.3, lit=False, detail=detail)
    bld.door(b, v2(0, -hy, 1.2), X, -Y, 1.8, 2.8, detail, canopy=False)
    if detail:
        b.quoins(v2(-1.4, -hy), X, Y, 1.2, 4.6, size=0.45)
        b.quoins(v2(1.4, -hy), -X, Y, 1.2, 4.6, size=0.45)
        y = -hy - 0.04
        b.poly_dir([v2(-0.6, y, h - 0.8), v2(0.6, y, h - 0.8), v2(0.6, y, h - 4.4), v2(0, y, h - 3.9),
                    v2(-0.6, y, h - 4.4)], "cloth", -Y)
        b.aabox((-0.7, y - 0.08, h - 0.82), (0.7, y, h - 0.72), "timber", grain=X)
    return h


@asset
def bld_castle_keep_01():
    out = []
    for detail in (True, False):
        b = bld.Builder(421)
        ze = keep(b, random.Random(421), detail)
        out.append(finish(b, "ck" + str(detail), z_eave=ze))
    return out[0], dict(lod=True, lod1_objs=[out[1]])


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, fn in ASSETS.items():
        if only and name not in only:
            continue
        obj, kw = fn()
        export.export_asset([obj], name, "bld", **kw)


main()
