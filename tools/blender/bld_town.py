"""Городские постройки деревни (реф docs/refs/village_overview.jpg).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/bld_town.py [-- имя ...]

  bld_palisade_*     частокол на клетке 4 м: straight, corner, end, broken (pivot — точка сетки,
                     снаружи −Y, внутри города +Y)
  bld_gate_01        ворота в частоколе (рама) + bld_gate_leaf_01 (створка, pivot — петля)
  bld_tower_01       сторожевая башня: каменный низ, деревянный верх, шатёр, флаг
  bld_watchtower_01  вышка на сваях с площадкой, навесом и лестницей
  bld_market_stall_* лавки с тканевым навесом (ткань tintable — цвет в игре)
  bld_bridge_*       каменный арочный мост: пролёт и въезд (клетка 8 м), деревянный мост
  bld_dock_*         причал: настил, лестница к воде, куст свай (вода на z = 0)
  bld_fence_*        забор из штакетника: прямой, угол, калитка
  bld_castle_gate_01 надвратная башня замка с опущенной решёткой (MVP: замок закрыт)

Всё — через lib/bld.py: наборы raw/tex по UV, COLOR_0 (затенение у земли, мох на крышах).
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
ASSETS = {}


def asset(fn):
    ASSETS[fn.__name__] = fn
    return fn


def finish(b, name, z_eave=NO_EAVE, moss=0.35):
    return b.build(name, shade=bld.house_shade(z_eave, seed=len(name) * 0.7, moss=moss))


# --- частокол ----------------------------------------------------------------

def palisade_run(b, rng, path, inside_left=True, gaps=(), short=(), lean=(), rails=True, struts=True):
    """Брёвна вдоль ломаной path; внутренняя сторона (рейки, подкосы) — слева по ходу."""
    pts = [Vector((x, y, 0)) for x, y in path]
    idx = 0
    for si in range(len(pts) - 1):
        a, c = pts[si], pts[si + 1]
        t = (c - a).normalized()
        inn = Vector((-t.y, t.x, 0)) * (1 if inside_left else -1)
        L = (c - a).length
        n = max(1, round(L / 0.31))
        for k in range(n):
            idx += 1
            if idx in gaps:
                continue
            p = a + t * ((k + 0.5) * L / n)
            r = rng.uniform(0.14, 0.17)
            h = rng.uniform(3.2, 3.75)
            if idx in short:
                h = rng.uniform(1.0, 2.2)
            top = p + Z * h
            if idx in lean:
                top += t * rng.uniform(-0.5, 0.5) - inn * 0.6
            b.log(p - Z * 0.3, top, r, sides=7, point=0 if idx in short else rng.uniform(0.35, 0.5),
                  cap=True, phase=rng.random() * 6.28)
        if rails:
            for zr in (0.9, 2.5):
                b.log(a + inn * 0.27 + Z * zr - t * 0.0, c + inn * 0.27 + Z * zr, 0.08, sides=5, cap=False,
                      phase=zr)
        if struts:
            m = (a + c) * 0.5
            b.log(m + inn * 1.4 - Z * 0.2, m + inn * 0.3 + Z * 2.45, 0.09, sides=5, cap=True)


@asset
def bld_palisade_straight_01():
    b = bld.Builder(201)
    palisade_run(b, random.Random(201), [(-2, 0), (2, 0)])
    return finish(b, "pal"), dict(pivot="origin")


@asset
def bld_palisade_corner_01():
    b = bld.Builder(202)
    palisade_run(b, random.Random(202), [(-2, 0), (0, 0), (0, 2)], struts=False)
    return finish(b, "pal"), dict(pivot="origin")


@asset
def bld_palisade_end_01():
    b = bld.Builder(203)
    rng = random.Random(203)
    palisade_run(b, rng, [(-2, 0), (0.6, 0)])
    b.log(Vector((0.95, 0, -0.3)), Vector((0.95, 0, 4.0)), 0.26, sides=8, point=0.5)   # торцевой столб
    return finish(b, "pal"), dict(pivot="origin")


@asset
def bld_palisade_broken_01():
    b = bld.Builder(204)
    rng = random.Random(204)
    palisade_run(b, rng, [(-2, 0), (2, 0)], gaps={6, 7, 8}, short={5, 9}, lean={4, 10}, struts=False)
    # упавшие брёвна снаружи
    b.log(Vector((-0.6, -0.5, 0.15)), Vector((1.2, -2.6, 0.15)), 0.16, sides=7, point=0.4)
    b.log(Vector((0.4, -0.35, 0.14)), Vector((-0.4, -2.9, 0.14)), 0.15, sides=7, point=0.4)
    return finish(b, "pal"), dict(pivot="origin")


# --- ворота ------------------------------------------------------------------

@asset
def bld_gate_01():
    """Рама ворот на клетке 4 м: два столба, перекладина, двускатный козырёк из досок."""
    b = bld.Builder(211)
    for sx in (-1, 1):
        b.log(Vector((sx * 2.05, 0, -0.3)), Vector((sx * 2.05, 0, 4.5)), 0.27, sides=8, point=0.45)
        b.log(Vector((sx * 2.05, 1.2, -0.2)), Vector((sx * 2.05, 0.25, 2.6)), 0.1, sides=5)  # подкос
    b.log(Vector((-2.4, 0, 3.75)), Vector((2.4, 0, 3.75)), 0.2, sides=7)
    for sgn in (-1, 1):
        b.slab(Vector((-2.6, sgn * 0.85, 3.95)), Vector((5.2, 0, 0)), Vector((0, -sgn * 0.85, 0.7)), 0.06, "planks")
    return finish(b, "gate"), dict(pivot="origin")


@asset
def bld_gate_leaf_01():
    """Створка 1.95 × 3.3 м, pivot — ось петли (x = 0), створка уходит в +X; снаружи — −Y."""
    b = bld.Builder(212)
    w, h, th = 1.95, 3.3, 0.1
    b.aabox((0.03, -th / 2, 0.0), (w, th / 2, h), "planks", grain=Z)
    for z in (0.5, 1.7, 2.9):    # поперечины изнутри
        b.aabox((0.1, th / 2, z), (w - 0.08, th / 2 + 0.06, z + 0.18), "timber", skip=("-y",), grain=X)
    b.beam(Vector((0.2, th / 2, 0.68)), Vector((w - 0.2, th / 2, 1.7)), 0.16, 0.05, Y, "timber", back=False)
    b.beam(Vector((0.2, th / 2, 1.88)), Vector((w - 0.2, th / 2, 2.9)), 0.16, 0.05, Y, "timber", back=False)
    for z in (0.55, 2.95):       # железные полосы петель снаружи
        b.aabox((0.0, -th / 2 - 0.02, z), (w * 0.7, -th / 2, z + 0.1), "iron", skip=("+y",), grain=X)
    return finish(b, "leaf"), dict(pivot="origin")


# --- башни -------------------------------------------------------------------

def tower(b, rng, detail, base=4.0, stone_h=6.0, wood_h=2.2, roof_h=3.2):
    hb = base / 2
    b.aabox((-hb - 0.15, -hb - 0.15, -0.3), (hb + 0.15, hb + 0.15, 0.5), "masonry", skip=("-z",))
    b.aabox((-hb, -hb, 0.5), (hb, hb, stone_h), "masonry", skip=("-z",))
    for cx in (-1, 1):     # LOD1 — те же углы крупными блоками
        for cy in (-1, 1):
            b.quoins(Vector((cx * hb, cy * hb, 0)), Vector((-cx, 0, 0)), Vector((0, -cy, 0)), 0.5, stone_h,
                     size=0.5 if detail else 1.2)
    # дверь в город (+Y) и бойницы
    bld.door(b, Vector((0, hb, 0.5)), Vector((-1, 0, 0)), Y, 1.0, 2.0, detail, canopy=False)
    for n, t in ((-Y, X), (X, Y), (-X, -Y)):
        p = n * hb + Z * 2.6
        b.poly_dir([p - t * 0.1 + n * 0.01, p + t * 0.1 + n * 0.01, p + t * 0.1 + Z * 0.8 + n * 0.01,
                    p - t * 0.1 + Z * 0.8 + n * 0.01], "window", n)
    # деревянный верх с выносом
    ho = hb + 0.35
    z0, z1 = stone_h, stone_h + wood_h
    b.aabox((-ho - 0.05, -ho - 0.05, z0), (ho + 0.05, ho + 0.05, z0 + 0.2), "timber", grain=X)
    b.aabox((-ho, -ho, z0 + 0.2), (ho, ho, z1), "planks", skip=("-z", "+z"), grain=Z)
    sides = ((-Y, X), (X, Y), (Y, -X), (-X, -Y))
    for n, t in sides:
        # проём-галерея: тёмная щель с подоконной доской
        c = n * ho + Z * (z0 + 1.15)
        b.poly_dir([c - t * 1.3 + n * 0.01, c + t * 1.3 + n * 0.01, c + t * 1.3 + Z * 0.7 + n * 0.01,
                    c - t * 1.3 + Z * 0.7 + n * 0.01], "glow" if rng.random() < 0.35 else "window", n)
        b.beam(c - t * 1.45, c + t * 1.45, 0.12, 0.08, n, "timber", back=False)
        b.beam(c - t * 1.45 + Z * 0.72, c + t * 1.45 + Z * 0.72, 0.1, 0.06, n, "timber", back=False)
        if detail:
            for k in (-1, 0, 1):
                b.beam(c + t * (k * 0.65 + 0.33) , c + t * (k * 0.65 + 0.33) + Z * 0.7, 0.07, 0.04, n, "timber",
                       back=False, ends=False)
            # подкосы под выносом
            for s in (-1, 1):
                p = n * hb + t * (s * hb * 0.55)
                b.beam(p + Z * (z0 - 0.9), p + n * 0.35 + Z * (z0 - 0.02), 0.14, 0.14, t, "timber")
    if detail:
        for cx in (-1, 1):
            for cy in (-1, 1):
                b.aabox((cx * ho - 0.1, cy * ho - 0.1, z0 + 0.2), (cx * ho + 0.1, cy * ho + 0.1, z1),
                        "timber", grain=Z)
    b.pyramid((0, 0), ho + 0.55, ho + 0.55, z1 + 0.1, roof_h, "planks", th=0.14)
    b.aabox((-ho - 0.1, -ho - 0.1, z1), (ho + 0.1, ho + 0.1, z1 + 0.12), "timber", skip=("-z",), grain=X)
    top = z1 + 0.1 + roof_h
    b.log(Vector((0, 0, top - 0.3)), Vector((0, 0, top + 1.6)), 0.05, sides=5, key="timber")
    if detail:  # флаг: два треугольника ткани (цвет — tint)
        f0 = Vector((0, 0, top + 1.55))
        b.poly_dir([f0, f0 + X * 1.1 - Z * 0.3 + Y * 0.12, f0 - Z * 0.6], "cloth", -Y)
        b.poly_dir([f0, f0 - Z * 0.6, f0 + X * 1.1 - Z * 0.3 + Y * 0.12], "cloth", Y)
    return z1


@asset
def bld_tower_01():
    out = []
    for detail in (True, False):
        b = bld.Builder(221)
        ze = tower(b, random.Random(221), detail)
        out.append(finish(b, "tower" + str(detail), z_eave=ze))
    return out[0], dict(lod=True, lod1_objs=[out[1]])


def watchtower(b, rng, detail):
    hp = 5.0
    legs = [(sx, sy) for sx in (-1, 1) for sy in (-1, 1)]
    for sx, sy in legs:
        b.log(Vector((sx * 1.5, sy * 1.5, -0.3)), Vector((sx * 1.15, sy * 1.15, hp + 2.4)), 0.17, sides=7)
    if detail:
        for i in range(4):     # X-связи на двух ярусах
            (ax, ay), (cx, cy) = [(-1, -1), (1, -1), (1, 1), (-1, 1)][i], [(-1, -1), (1, -1), (1, 1), (-1, 1)][(i + 1) % 4]
            for z0, z1 in ((0.4, 2.6), (2.6, 4.8)):
                ra = 1.5 - 0.35 * (z0 + 0.3) / (hp + 2.7)
                rc = 1.5 - 0.35 * (z1 + 0.3) / (hp + 2.7)
                b.log(Vector((ax * ra, ay * ra, z0)), Vector((cx * rc, cy * rc, z1)), 0.07, sides=5)
                b.log(Vector((cx * ra, cy * ra, z0)), Vector((ax * rc, ay * rc, z1)), 0.07, sides=5)
    # площадка, ограждение
    b.aabox((-1.65, -1.65, hp - 0.2), (1.65, 1.65, hp), "planks", grain=X)
    for n, t in ((-Y, X), (X, Y), (Y, -X), (-X, -Y)):
        c = n * 1.6 + Z * hp
        gap = n.y > 0   # лаз с лестницы — с внутренней стороны
        b.box(c - t * 1.6, t * (1.2 if gap else 3.2), -n * 0.06, Z * 1.05, "planks", skip=("-z",), grain=Z)
        if gap:
            b.box(c + t * 0.4, t * 1.2, -n * 0.06, Z * 1.05, "planks", skip=("-z",), grain=Z)
        b.beam(c - t * 1.65 + Z * 1.1, c + t * 1.65 + Z * 1.1, 0.12, 0.1, n, "timber")
    b.pyramid((0, 0), 2.0, 2.0, hp + 2.45, 1.9, "planks", th=0.12)
    # лестница к лазу
    for sx in (-0.3, 0.3):
        b.aabox((sx - 0.05, 2.75, -0.1), (sx + 0.05, 2.85, 0.0), "timber")
        b.beam(Vector((sx, 2.8, 0)), Vector((sx, 1.7, hp + 0.9)), 0.08, 0.08, Y, "timber")
    if detail:
        for k in range(1, 15):
            f = k / 15
            p = Vector((0, 2.8 - 1.1 * f, (hp + 0.9) * f))
            b.log(p - X * 0.3, p + X * 0.3, 0.03, sides=4, cap=False)
    return hp + 2.45


@asset
def bld_watchtower_01():
    out = []
    for detail in (True, False):
        b = bld.Builder(231)
        ze = watchtower(b, random.Random(231), detail)
        out.append(finish(b, "wt" + str(detail), z_eave=ze))
    return out[0], dict(lod=True, lod1_objs=[out[1]])


# --- лавки -------------------------------------------------------------------

def crate(b, rng, p, s, rot=0.0):
    t = Vector((math.cos(rot), math.sin(rot), 0))
    n = Vector((-t.y, t.x, 0))
    o = Vector(p) - t * s / 2 - n * s / 2
    b.box(o, t * s, n * s, Z * s * 0.85, "planks", skip=("-z",), grain=t)


def sack(b, rng, p, s):
    b.log(Vector(p), Vector(p) + Z * s, s * 0.45, key="cloth", sides=6, point=s * 0.25, tip_key="cloth",
          phase=rng.random() * 6)


def stall(b, rng, w, d, gable=False, goods=6):
    hw, hd = w / 2, d / 2
    hf, hb = 2.3, 2.9
    for sx in (-1, 1):
        for sy, h in ((-1, hf), (1, hb if not gable else hf)):
            b.aabox((sx * hw - 0.07, sy * hd - 0.07, 0), (sx * hw + 0.07, sy * hd + 0.07, h + 0.15), "timber",
                    grain=Z)
    # прилавок
    b.aabox((-hw + 0.1, -hd + 0.05, 0), (hw - 0.1, -hd + 0.65, 0.95), "planks", skip=("-z",), grain=X)
    b.aabox((-hw + 0.02, -hd - 0.08, 0.95), (hw - 0.02, -hd + 0.75, 1.02), "timber", grain=X)
    # навес
    if gable:
        zr = hf + 0.9
        for sgn in (-1, 1):
            b.roof_grid(Vector((-hw - 0.25, sgn * (hd + 0.4), hf + 0.05)), Vector((w + 0.5, 0, 0)),
                        Vector((0, -sgn * (hd + 0.4), zr - hf - 0.05)), 0.03, "cloth", sag=0.12, step=0.7, nv=2)
        edges = [(-hd - 0.4, -1), (hd + 0.4, 1)]
    else:
        b.roof_grid(Vector((-hw - 0.25, -hd - 0.55, hf - 0.05)), Vector((w + 0.5, 0, 0)),
                    Vector((0, d + 0.75, hb - hf + 0.15)), 0.03, "cloth", sag=0.14, step=0.6, nv=2)
        edges = [(-hd - 0.55, -1)]
    # фестоны по переднему краю
    for y, sgn in edges:
        n = max(4, round((w + 0.5) / 0.45))
        zt = hf - 0.05 if not gable else hf + 0.05
        for k in range(n):
            x0 = -hw - 0.25 + (w + 0.5) * k / n
            x1 = -hw - 0.25 + (w + 0.5) * (k + 1) / n
            b.poly_dir([Vector((x0, y, zt)), Vector((x1, y, zt)), Vector(((x0 + x1) / 2, y, zt - 0.28))],
                       "cloth", Vector((0, sgn, 0)))
    # товар
    for i in range(goods):
        x = -hw + 0.35 + (w - 0.7) * (i + 0.5) / goods
        if i % 3 == 0:
            sack(b, rng, (x, -hd + 0.35, 1.02), 0.32)
        else:
            crate(b, rng, (x, -hd + 0.35, 1.02), rng.uniform(0.26, 0.36), rng.uniform(-0.3, 0.3))
    crate(b, rng, (hw + 0.4, hd - 0.3, 0), 0.55, 0.2)
    crate(b, rng, (hw + 0.45, hd - 0.35, 0.47), 0.42, -0.25)
    sack(b, rng, (-hw - 0.35, -hd + 0.4, 0), 0.6)


@asset
def bld_market_stall_01():
    b = bld.Builder(241)
    stall(b, random.Random(241), 3.0, 2.0)
    return finish(b, "st"), {}


@asset
def bld_market_stall_02():
    b = bld.Builder(242)
    stall(b, random.Random(242), 3.4, 2.4, gable=True, goods=7)
    return finish(b, "st"), {}


# --- мосты -------------------------------------------------------------------

def arch_face(b, y, sgn, x0, x1, zb, zt, xc, R, spring, key, seg=12):
    """Плоскость y (наружу sgn·Y) от x0 до x1, zb..zt, с аркой радиуса R над spring."""
    n = Vector((0, sgn, 0))

    def zarch(x):
        return spring + math.sqrt(max(R * R - (x - xc) ** 2, 0))
    if x0 < xc - R:
        b.poly_dir([Vector((x0, y, zb)), Vector((xc - R, y, zb)), Vector((xc - R, y, zt)), Vector((x0, y, zt))], key, n,
                   grain=X)
    if x1 > xc + R:
        b.poly_dir([Vector((xc + R, y, zb)), Vector((x1, y, zb)), Vector((x1, y, zt)), Vector((xc + R, y, zt))], key, n,
                   grain=X)
    # над аркой: от уровня пят до верха, колонками
    for i in range(seg):
        a0 = math.pi * (1 - i / seg)
        a1 = math.pi * (1 - (i + 1) / seg)
        xa, xb = xc + R * math.cos(a0), xc + R * math.cos(a1)
        b.poly_dir([Vector((xa, y, spring + R * math.sin(a0))), Vector((xb, y, spring + R * math.sin(a1))),
                    Vector((xb, y, zt)), Vector((xa, y, zt))], key, n, grain=X)
    return zarch


def arch_vault(b, y0, y1, xc, R, spring, zb, key, seg=12, ring=0.45, ring_key="masonry"):
    """Свод (низ арки), стенки пят и выступающее кольцо клинчатых камней на обоих фасадах."""
    for i in range(seg):
        a0 = math.pi * (1 - i / seg)
        a1 = math.pi * (1 - (i + 1) / seg)
        p0 = Vector((xc + R * math.cos(a0), 0, spring + R * math.sin(a0)))
        p1 = Vector((xc + R * math.cos(a1), 0, spring + R * math.sin(a1)))
        mid = (p0 + p1) * 0.5
        inward = Vector((xc, 0, spring)) - mid
        b.poly_dir([p0 + Y * y0, p0 + Y * y1, p1 + Y * y1, p1 + Y * y0], key, inward, grain=Y)
        # кольцо
        q0 = Vector((xc + (R + ring) * math.cos(a0), 0, spring + (R + ring) * math.sin(a0)))
        q1 = Vector((xc + (R + ring) * math.cos(a1), 0, spring + (R + ring) * math.sin(a1)))
        for yy, sg in ((y0, -1), (y1, 1)):
            e = yy + sg * 0.07
            b.poly_dir([p0 + Y * e, p1 + Y * e, q1 + Y * e, q0 + Y * e], ring_key, Vector((0, sg, 0)), grain=q0 - p0)
            b.poly_dir([q0 + Y * yy, q1 + Y * yy, q1 + Y * e, q0 + Y * e], ring_key, mid - Vector((xc, 0, spring)))
            b.poly_dir([p0 + Y * yy, p1 + Y * yy, p1 + Y * e, p0 + Y * e], ring_key, inward)
    for xs, nx in ((xc - R, 1), (xc + R, -1)):
        b.poly_dir([Vector((xs, y0, zb)), Vector((xs, y1, zb)), Vector((xs, y1, spring)), Vector((xs, y0, spring))],
                   key, Vector((nx, 0, 0)), grain=Y)


def parapets(b, x0, x1, z0, z1, hw, detail=True):
    """Парапеты вдоль ±Y по наклонной линии z0 (x0) → z1 (x1)."""
    for sgn in (-1, 1):
        y = sgn * hw
        a, c = Vector((x0, y - sgn * 0.4, z0)), Vector((x1, y - sgn * 0.4, z1))
        b.box(a, c - a, Y * sgn * 0.4, Z * 0.85, "masonry", skip=("-z", "-x", "+x"))
        b.box(a + Z * 0.85 - Y * sgn * 0.05, c - a, Y * sgn * 0.5, Z * 0.12, "masonry", skip=("-z",))


@asset
def bld_bridge_span_01():
    """Пролёт каменного моста на клетке 8 м по X: арка R = 3 м, проезжая часть 4 м, верх на 4.2 м.
    Торцы (x = ±4) не закрыты — к ним примыкают соседние модули."""
    b = bld.Builder(251)
    hw, top, R, spring = 2.0, 4.2, 2.9, 0.7
    for sgn in (-1, 1):
        arch_face(b, sgn * hw, sgn, -4, 4, -0.4, top, 0, R, spring, "masonry")
    arch_vault(b, -hw, hw, 0, R, spring, -0.4, "masonry")
    b.aabox((-4, -hw + 0.4, top - 0.1), (4, hw - 0.4, top), "cobble", skip=("-z", "-x", "+x", "-y", "+y"),
            grain=X)
    parapets(b, -4, 4, top, top, hw)
    # волнорезы у опор (половинки на краях модуля)
    for xs in (-4, 4):
        for sgn in (-1, 1):
            y = sgn * hw
            tip = Vector((xs, y + sgn * 0.9, 0))
            side = -1 if xs > 0 else 1
            xa = xs + side * 0.95
            b.poly_dir([Vector((xa, y, -0.4)), tip + Z * -0.4, tip + Z * 2.0, Vector((xa, y, 2.0))], "masonry",
                       Vector((side * 0.5, sgn, 0)))
            b.poly_dir([Vector((xa, y, 2.0)), tip + Z * 2.0, Vector((xs, y, 2.6))], "masonry", Vector((0, sgn, 1)))
    return finish(b, "br"), dict(pivot="origin")


@asset
def bld_bridge_end_01():
    """Въезд на мост: от верха пролёта (x = −4, z = 4.2) вниз до земли (x = +4, z = 0.3)."""
    b = bld.Builder(252)
    hw, top, low = 2.0, 4.2, 0.3
    for sgn in (-1, 1):
        y = sgn * hw
        b.poly_dir([Vector((-4, y, -0.4)), Vector((4, y, -0.4)), Vector((4, y, low)), Vector((-4, y, top))], "masonry",
                   Vector((0, sgn, 0)), grain=X)
    b.poly_dir([Vector((-4, -hw + 0.4, top)), Vector((4, -hw + 0.4, low)), Vector((4, hw - 0.4, low)),
                Vector((-4, hw - 0.4, top))], "cobble", Z, grain=X)
    b.poly_dir([Vector((4, -hw, -0.4)), Vector((4, hw, -0.4)), Vector((4, hw, low)), Vector((4, -hw, low))],
               "masonry", X, grain=Y)
    parapets(b, -4, 3.4, top, low + (top - low) * 0.6 / 8, hw)
    for sgn in (-1, 1):   # тумбы в начале перил
        y = sgn * (hw - 0.2)
        b.aabox((3.2, y - 0.3, -0.2), (3.8, y + 0.3, low + 1.3), "masonry", skip=("-z",))
        b.aabox((3.15, y - 0.35, low + 1.3), (3.85, y + 0.35, low + 1.45), "masonry", skip=("-z",))
    return finish(b, "bre"), dict(pivot="origin")


@asset
def bld_bridge_wood_01():
    """Деревянный мост 7 × 2.6 м на сваях, настил на 1.2 м над водой (z = 0)."""
    b = bld.Builder(253)
    rng = random.Random(253)
    L, hw, zd = 7.0, 1.3, 1.2
    for x in (-2.8, 0, 2.8):
        for sy in (-1, 1):
            b.log(Vector((x, sy * 1.05, -0.5)), Vector((x, sy * 1.05, zd - 0.15)), 0.14, sides=6)
        b.aabox((x - 0.12, -1.35, zd - 0.42), (x + 0.12, 1.35, zd - 0.2), "timber", grain=Y)
    for sy in (-0.7, 0.7):
        b.aabox((-L / 2, sy - 0.12, zd - 0.2), (L / 2, sy + 0.12, zd - 0.05), "timber", skip=("-x", "+x"), grain=X)
    n = int(L / 0.28)
    for k in range(n):
        x = -L / 2 + (k + 0.5) * L / n
        dz = rng.uniform(-0.02, 0.02)
        b.aabox((x - 0.12, -hw + rng.uniform(-0.08, 0.05), zd - 0.05 + dz), (x + 0.12, hw + rng.uniform(-0.05, 0.08),
                zd + 0.03 + dz), "planks", skip=("-z",), grain=Y)
    for sy in (-1, 1):
        y = sy * (hw - 0.08)
        for x in (-3.3, -1.1, 1.1, 3.3):
            b.aabox((x - 0.07, y - 0.07, zd), (x + 0.07, y + 0.07, zd + 1.0), "timber", grain=Z)
        b.log(Vector((-3.4, y, zd + 0.95)), Vector((3.4, y, zd + 0.95)), 0.06, sides=5, key="timber")
        b.log(Vector((-3.4, y, zd + 0.5)), Vector((3.4, y, zd + 0.5)), 0.045, sides=4, key="timber")
    return finish(b, "brw"), dict(pivot="origin")


# --- причал ------------------------------------------------------------------

@asset
def bld_dock_deck_01():
    """Настил причала 4 × 2 м (X × Y), верх на 0.6 м над водой (z = 0), сваи по углам."""
    b = bld.Builder(261)
    rng = random.Random(261)
    zd = 0.6
    for x in (-1.8, 1.8):
        for y in (-0.85, 0.85):
            h = zd + (0.55 if y < 0 else -0.05)
            b.log(Vector((x, y, -0.5)), Vector((x, y, h)), 0.13, sides=6)
    for x in (-1.8, 1.8):
        b.aabox((x - 0.1, -1.0, zd - 0.32), (x + 0.1, 1.0, zd - 0.1), "timber", grain=Y)
    for y in (-0.6, 0.6):
        b.aabox((-2.0, y - 0.1, zd - 0.12), (2.0, y + 0.1, zd - 0.04), "timber", skip=("-x", "+x"), grain=X)
    n = 14
    for k in range(n):
        x = -2.0 + (k + 0.5) * 4.0 / n
        dz = rng.uniform(-0.015, 0.015)
        b.aabox((x - 0.13, -1.0 + rng.uniform(-0.03, 0.04), zd - 0.04 + dz), (x + 0.13, 1.0 + rng.uniform(-0.04, 0.03),
                zd + dz), "planks", skip=("-z",), grain=Y)
    return finish(b, "dock"), dict(pivot="origin")


@asset
def bld_dock_stairs_01():
    """Сходни от настила (z = 0.6, y = +1) вниз к воде."""
    b = bld.Builder(262)
    for sx in (-0.55, 0.55):
        b.beam(Vector((sx, 1.0, 0.55)), Vector((sx, -0.6, -0.3)), 0.08, 0.2, X, "timber")
        b.log(Vector((sx, -0.6, -0.5)), Vector((sx, -0.6, 0.9)), 0.08, sides=5)
    for k in range(5):
        f = (k + 0.5) / 5
        y, z = 1.0 - 1.6 * f, 0.55 - 0.85 * f
        b.aabox((-0.6, y - 0.14, z), (0.6, y + 0.14, z + 0.06), "planks", grain=X)
    return finish(b, "dst"), dict(pivot="origin")


@asset
def bld_dock_piles_01():
    """Куст из трёх свай, перевязанных верёвкой (швартовка)."""
    b = bld.Builder(263)
    for i, (x, y, h) in enumerate(((0, 0, 1.5), (0.3, 0.1, 1.25), (0.12, 0.3, 1.1))):
        b.log(Vector((x, y, -0.5)), Vector((x * 0.7, y * 0.7, h)), 0.14, sides=7, phase=i)
    b.log(Vector((-0.2, -0.2, 0.9)), Vector((0.45, 0.25, 0.9)), 0.05, key="cloth", sides=4, tip_key="cloth")
    return finish(b, "pile"), dict(pivot="origin")


# --- забор -------------------------------------------------------------------

def picket_run(b, rng, a, c, gate=False):
    a, c = Vector(a), Vector(c)
    t = (c - a).normalized()
    L = (c - a).length
    nposts = max(2, round(L / 2.0) + 1)
    for i in range(nposts):
        p = a + t * (L * i / (nposts - 1))
        b.log(p - Z * 0.2, p + Z * 1.25, 0.07, sides=4, point=0.12, phase=math.pi / 4, key="timber")
    n = max(2, round(L / 0.19))
    for k in range(n):
        p = a + t * ((k + 0.5) * L / n)
        if gate and abs(k - n / 2) < n * 0.3:
            continue
        h = 0.95 + rng.uniform(-0.05, 0.05)
        b.log(p - Z * 0.05 + Vector((-t.y, t.x, 0)) * 0.06, p + Z * h + Vector((-t.y, t.x, 0)) * 0.06,
              0.045, sides=4, point=0.1, phase=math.pi / 4 + rng.uniform(-0.1, 0.1), key="planks", tip_key="planks")
    for zr in (0.3, 0.8):
        b.beam(a + Z * zr, c + Z * zr, 0.08, 0.05, Vector((-t.y, t.x, 0)), "timber")


@asset
def bld_fence_straight_01():
    b = bld.Builder(271)
    picket_run(b, random.Random(271), (-2, 0, 0), (2, 0, 0))
    return finish(b, "fn"), {}


@asset
def bld_fence_corner_01():
    b = bld.Builder(272)
    rng = random.Random(272)
    picket_run(b, rng, (-2, 0, 0), (0, 0, 0))
    picket_run(b, rng, (0, 0, 0), (0, 2, 0))
    return finish(b, "fn"), {}


@asset
def bld_fence_gate_01():
    b = bld.Builder(273)
    rng = random.Random(273)
    picket_run(b, rng, (-2, 0, 0), (2, 0, 0), gate=True)
    # калитка приоткрыта
    hinge = Vector((-0.6, 0, 0))
    ang = math.radians(35)
    t = Vector((math.cos(ang), -math.sin(ang), 0))
    for k in range(6):
        p = hinge + t * (0.1 + k * 0.19)
        b.log(p + Z * 0.08, p + Z * 1.0, 0.045, sides=4, point=0.1, phase=math.pi / 4, key="planks",
              tip_key="planks")
    n = Vector((-t.y, t.x, 0))
    for zr in (0.3, 0.8):
        b.beam(hinge + Z * zr + n * 0.05, hinge + t * 1.15 + Z * zr + n * 0.05, 0.08, 0.04, n, "timber")
    b.beam(hinge + Z * 0.3 + n * 0.05, hinge + t * 1.1 + Z * 0.8 + n * 0.05, 0.07, 0.04, n, "timber")
    return finish(b, "fn"), {}


# --- ворота замка ------------------------------------------------------------

def castle_gate(b, rng, detail):
    tw, th = 4.4, 11.0          # башни
    gw, gh, gd = 5.0, 8.5, 4.0  # надвратный корпус
    R, spring = 1.7, 2.7
    hx = gw / 2 + tw
    # корпус с аркой
    for sgn in (-1, 1):
        arch_face(b, sgn * gd / 2, sgn, -gw / 2, gw / 2, -0.3, gh, 0, R, spring, "masonry")
    arch_vault(b, -gd / 2, gd / 2, 0, R, spring, -0.3, "masonry", ring=0.5)
    b.aabox((-gw / 2, -gd / 2, gh - 0.05), (gw / 2, gd / 2, gh), "masonry", skip=("-z", "-y", "+y", "-x", "+x"))
    # башни
    for sx in (-1, 1):
        x0 = sx * gw / 2
        x1 = sx * (gw / 2 + tw)
        lo, hi = min(x0, x1), max(x0, x1)
        b.aabox((lo - 0.25 if sx < 0 else lo, -tw / 2 - 0.25, -0.3), (hi if sx < 0 else hi + 0.25, tw / 2 + 0.25, 1.2),
                "masonry", skip=("-z",))
        b.aabox((lo, -tw / 2, 1.2), (hi, tw / 2, th), "masonry", skip=("-z",))
        # пояс и зубцы башни
        b.aabox((lo - 0.15, -tw / 2 - 0.15, th - 0.1), (hi + 0.15, tw / 2 + 0.15, th + 0.15), "masonry", grain=X)
        cx = (lo + hi) / 2
        corners = [Vector((lo - 0.15, -tw / 2 - 0.15, 0)), Vector((hi + 0.15, -tw / 2 - 0.15, 0)),
                   Vector((hi + 0.15, tw / 2 + 0.15, 0)), Vector((lo - 0.15, tw / 2 + 0.15, 0))]
        for i in range(4):
            a, c = corners[i], corners[(i + 1) % 4]
            n = (a + c) * 0.5 - Vector((cx, 0, 0))
            n.z = 0
            n.normalize()
            if detail:
                b.merlons(a, c, n, th + 0.15, h=0.85, w=0.7, gap=0.5, d=0.45)
                # кронштейны (машикули) под поясом
                t = (c - a).normalized()
                L = (c - a).length
                for k in range(int(L / 0.6)):
                    p = a + t * (0.3 + k * 0.6) + n * 0.15 + Z * (th - 0.55)
                    b.box(p - t * 0.1 - n * 0.3, t * 0.2, n * 0.3, Z * 0.45, "masonry")
            else:
                b.merlons(a, c, n, th + 0.15, h=0.85, w=1.0, gap=0.7, d=0.45)
        for qx in (lo, hi):
            for qy in (-tw / 2, tw / 2):
                b.quoins(Vector((qx, qy, 0)), Vector((1 if qx == lo else -1, 0, 0)),
                             Vector((0, 1 if qy < 0 else -1, 0)), 1.2, th - 0.6, size=0.55 if detail else 1.3)
        if detail:   # бойницы
            for z in (3.5, 6.5, 9.0):
                for n, t, p in ((-Y, X, Vector((cx, -tw / 2, z))), (Y, -X, Vector((cx, tw / 2, z)))):
                    b.poly_dir([p - t * 0.12 + n * 0.01, p + t * 0.12 + n * 0.01, p + t * 0.12 + Z * 0.9 + n * 0.01,
                                p - t * 0.12 + Z * 0.9 + n * 0.01], "window", n)
    # зубцы над воротами (обе стороны)
    for sgn in (-1, 1):
        y = sgn * gd / 2
        if detail:
            b.merlons(Vector((-gw / 2, y, 0)), Vector((gw / 2, y, 0)), Vector((0, sgn, 0)), gh, h=0.8, w=0.65,
                      gap=0.5, d=0.4)
        else:
            b.box(Vector((-gw / 2, y, gh)), X * gw, Vector((0, -sgn * 0.4, 0)), Z * 0.55, "masonry", skip=("-z",))
    if detail:   # знамёна по сторонам арки (ткань — tint)
        for sx in (-1, 1):
            x = sx * (R + 0.75)
            y = -gd / 2 - 0.04
            b.poly_dir([Vector((x - 0.45, y, gh - 0.6)), Vector((x + 0.45, y, gh - 0.6)), Vector((x + 0.45, y, gh - 3.4)),
                        Vector((x, y, gh - 3.0)), Vector((x - 0.45, y, gh - 3.4))], "cloth", -Y)
            b.aabox((x - 0.55, y - 0.08, gh - 0.62), (x + 0.55, y, gh - 0.52), "timber", grain=X)
    # опущенная решётка (снаружи, чуть внутри арки) и тёмный проём за ней
    yb = -gd / 2 + 0.5
    b.poly_dir([Vector((-R, yb + 0.3, -0.3)), Vector((R, yb + 0.3, -0.3)), Vector((R, yb + 0.3, spring + R)),
                Vector((-R, yb + 0.3, spring + R))], "window", -Y)
    nb = 7 if detail else 4
    for k in range(nb):
        x = -R + 0.25 + (2 * R - 0.5) * k / (nb - 1)
        zt = spring + math.sqrt(max(R * R - x * x, 0)) + 0.1
        b.aabox((x - 0.05, yb - 0.05, 0.0), (x + 0.05, yb + 0.05, zt), "iron", skip=("-z",), grain=Z)
    for z in ((0.6, 1.5, 2.4, 3.3) if detail else (1.2, 3.0)):
        hw = math.sqrt(max(R * R - max(z - spring, 0) ** 2, 0))
        b.aabox((-hw, yb - 0.08, z), (hw, yb + 0.08, z + 0.09), "iron", grain=X)
    return th


@asset
def bld_castle_gate_01():
    out = []
    for detail in (True, False):
        b = bld.Builder(281)
        castle_gate(b, random.Random(281), detail)
        out.append(finish(b, "cg" + str(detail)))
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
