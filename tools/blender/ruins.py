"""Руины, склеп, надгробия, сундук (шаг 7) + святилище и рунные камни с осеннего рефа.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/ruins.py [-- имя ...]

  ruin_column_01..04   колонна целая, сломанная, пень с обломками, упавшая (барабаны)
  ruin_wall_01..03     обломки стен из тёсаных блоков: ступенчатый слом, с аркой окна, угол
  grave_stone_01..04   надгробия: скруглённое, кельтский крест, наклонённое с отколом, гробница
  prop_chest_01, _02   сундук закрытый / открытый (золото внутри — металл, без свечения)
  crypt_entrance_01    вход в склеп: подиум, портик с колоннами, арка, решётка, жаровни (spirit_cyan)
  ruin_shrine_01       ступенчатое святилище-трон (docs/refs/autumn_frost.jpg), руна spirit_cyan
  ruin_runestone_01..03 рунные камни (руны spirit_cyan / void_green)
  ruin_rubble_01, _02  груды обломков: куча тёсаных блоков и осколков; вытянутая с барабаном колонны
                       (итерация 3, замена rubble_large KayKit)
  ruin_altar_01        Алтарь Отражений: восьмигранный подиум, пьедестал, чаша с тёмной зеркальной гладью,
                       кольцо рун spirit_cyan по краю чаши (смена форм у игрока)

Камень — скала rock_cliff_01 по triplanar (как валуны), форма — поблочно, мох и затенение —
COLOR_0 (bld.ruin_shade: мох на верхних гранях и у земли). Свечение — палитра style.json.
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
import rock  # noqa: E402

Z = Vector((0, 0, 1))
X = Vector((1, 0, 0))
Y = Vector((0, 1, 0))
ASSETS = {}


def asset(cat):
    def deco(fn):
        ASSETS[fn.__name__] = (fn, cat)
        return fn
    return deco


def finish(b, name, moss=0.6, seed=0.0):
    return b.build(name, shade=bld.ruin_shade(seed=seed + len(name) * 0.37, moss=moss))


def rubble(objs, rng, n, area, size=(0.15, 0.35), name="rb"):
    """Обломки — гранёные камни (rock.chunk_bmesh), той же скалой по triplanar."""
    mat = rock.stone_material("ruin_rubble")
    (x0, x1), (y0, y1) = area
    for i in range(n):
        s = rng.uniform(*size)
        bm = rock.chunk_bmesh(rng, (s * rng.uniform(1.0, 1.5), s, s * 0.7), planes=6, flat_top=0.5, subdiv=1,
                              bottom=-0.45)
        objs.append(rock.bm_to_object(bm, f"{name}_{i}", mat, location=(rng.uniform(x0, x1), rng.uniform(y0, y1), 0),
                                      rot_z=rng.uniform(0, math.pi)))


def block(b, c, size, rot=0.0, tilt=(0.0, 0.0), key="ruin", skip=("-z",)):
    """Блок с центром основания c, размер (sx, sy, sz), поворот вокруг Z и лёгкий наклон."""
    c = Vector(c)
    m = Matrix.Rotation(rot, 3, "Z") @ Matrix.Rotation(tilt[0], 3, "X") @ Matrix.Rotation(tilt[1], 3, "Y")
    ax, ay, az = m @ (X * size[0]), m @ (Y * size[1]), m @ (Z * size[2])
    b.box(c - ax * 0.5 - ay * 0.5, ax, ay, az, key, skip=skip, grain=ax)


# --- колонны -----------------------------------------------------------------

def column_base(b, r=0.38):
    block(b, (0, 0, -0.1), (r * 2.9, r * 2.9, 0.42))
    b.lathe(Vector((0, 0, 0.32)), [(r * 1.3, 0), (r * 1.3, 0.1), (r * 1.15, 0.2), (r * 1.05, 0.28)], "ruin",
            sides=14, cap=False)


def broken_top(b, rng, r, z0, jag=0.35, sides=14):
    """Сломанный верх ствола: кольцо с рваной высотой + веер к середине."""
    ring = []
    for i in range(sides):
        t = 2 * math.pi * i / sides
        ring.append(Vector((math.cos(t) * r, math.sin(t) * r, z0 + rng.uniform(0, jag))))
    base = [Vector((p.x, p.y, z0 - 0.02)) for p in ring]
    for i in range(sides):
        j = (i + 1) % sides
        b.poly([base[i], base[j], ring[j], ring[i]], "ruin", Z)
    c = Vector((rng.uniform(-0.1, 0.1) * r, rng.uniform(-0.1, 0.1) * r, z0 + jag * 0.4))
    for i in range(sides):
        b.poly([ring[i], ring[(i + 1) % sides], c], "ruin")


def shaft(b, z0, z1, r0, r1, sides=14):
    b.lathe(Vector((0, 0, z0)), [(r0, 0), (r0 * 0.5 + r1 * 0.5 + 0.01, (z1 - z0) * 0.45), (r1, z1 - z0)], "ruin",
            sides=sides, cap=False)


@asset("ruin")
def ruin_column_01():
    """Целая колонна 4.6 м: база, ствол с энтазисом, капитель с абакой."""
    b = bld.Builder(401)
    r = 0.38
    column_base(b, r)
    shaft(b, 0.6, 3.9, r, r * 0.86)
    b.lathe(Vector((0, 0, 3.9)), [(r * 0.86, 0), (r * 0.95, 0.12), (r * 1.25, 0.32), (r * 1.3, 0.4)], "ruin",
            sides=14, cap=False)
    block(b, (0, 0, 4.3), (r * 3.0, r * 3.0, 0.3), rot=0.0, skip=())
    return [finish(b, "c1")]


@asset("ruin")
def ruin_column_02():
    """Сломанная на 2.4 м, рядом упавший барабан."""
    b = bld.Builder(402)
    rng = random.Random(402)
    r = 0.38
    column_base(b, r)
    shaft(b, 0.6, 2.2, r, r * 0.94)
    broken_top(b, rng, r * 0.94, 2.2, 0.45)
    # барабан на земле
    b.lathe(Vector((1.2, -0.5, r * 0.92)), [(r * 0.92, -0.35), (r * 0.92, 0.35)], "ruin", sides=12,
            axis=Vector((0.8, 0.6, 0)), cap=True)
    objs = [finish(b, "c2")]
    rubble(objs, rng, 5, ((-1.0, 1.0), (-1.2, -0.4)), name="c2r")
    return objs


@asset("ruin")
def ruin_column_03():
    """Пень колонны (1 м) с обломками вокруг."""
    b = bld.Builder(403)
    rng = random.Random(403)
    r = 0.4
    column_base(b, r)
    shaft(b, 0.6, 0.95, r, r * 0.98)
    broken_top(b, rng, r * 0.98, 0.95, 0.3)
    objs = [finish(b, "c3")]
    rubble(objs, rng, 8, ((-1.3, 1.3), (-1.3, 1.3)), size=(0.12, 0.3), name="c3r")
    return objs


@asset("ruin")
def ruin_column_04():
    """Упавшая колонна: три барабана вразбежку и капитель."""
    b = bld.Builder(404)
    rng = random.Random(404)
    r = 0.37
    x = -1.8
    for i in range(3):
        L = rng.uniform(0.9, 1.2)
        a = Vector((math.cos(0.08 * i), math.sin(0.12 * i - 0.1), 0)).normalized()
        c = Vector((x, rng.uniform(-0.12, 0.12), r - 0.06))
        b.lathe(c, [(r, 0), (r * 0.97, L)], "ruin", sides=12, axis=a, cap=True, phase=i)
        x += L + rng.uniform(0.08, 0.25)
    block(b, (x + 0.5, 0.2, -0.05), (1.15, 1.15, 0.45), rot=0.4, tilt=(0.12, -0.08))
    objs = [finish(b, "c4")]
    rubble(objs, rng, 4, ((-1.5, 2.0), (-0.9, 0.9)), size=(0.12, 0.25), name="c4r")
    return objs


# --- стены из блоков ---------------------------------------------------------

def block_wall(b, rng, x0, x1, top, th=0.7, row=0.42, blen=(0.55, 1.0), y=0.0, hole=None, rot=0.0, origin=(0, 0)):
    """Стена вдоль X от x0 до x1, толщина th, высота по профилю top(x). hole(x, z) -> True — блока нет.
    rot/origin — поворот всей стены вокруг Z и сдвиг (для углов)."""
    m = Matrix.Rotation(rot, 3, "Z")
    o = Vector((origin[0], origin[1], 0))
    z = 0.0
    k = 0
    while True:
        h = row * rng.uniform(0.85, 1.15)
        x = x0 - (rng.uniform(0.1, 0.45) if k % 2 else 0.0)
        placed = False
        while x < x1 - 0.05:
            L = rng.uniform(*blen)
            xa, xb = max(x, x0), min(x + L, x1)
            xc = (xa + xb) / 2
            if xb - xa > 0.15 and z + h * 0.5 < top(xc) and not (hole and hole(xc, z + h / 2)):
                last = z + h * 1.5 >= top(xc)
                jit = 0.03 if last else 0.008
                c = Vector((xc + rng.uniform(-jit, jit), y + rng.uniform(-jit, jit), z))
                block(b, o + m @ c, (xb - xa - 0.025, th + rng.uniform(-0.03, 0.03), h - 0.02),
                      rot=rot + rng.uniform(-1, 1) * (0.06 if last else 0.01),
                      tilt=(rng.uniform(-1, 1) * (0.05 if last else 0.0), 0.0))
                placed = True
            x += L
        z += h
        k += 1
        if not placed and z > 0.5:
            break


@asset("ruin")
def ruin_wall_01():
    """Обломок стены 4 м со ступенчатым сломом."""
    b = bld.Builder(411)
    rng = random.Random(411)
    block_wall(b, rng, -2, 2, lambda x: 2.7 - 1.9 * max(0, (x + 0.6) / 2.6) ** 1.3 + 0.3 * math.sin(x * 3))
    objs = [finish(b, "w1")]
    rubble(objs, rng, 6, ((0.2, 2.4), (-1.3, -0.5)), size=(0.15, 0.32), name="w1r")
    return objs


@asset("ruin")
def ruin_wall_02():
    """Стена с аркой окна, верх обрушен."""
    b = bld.Builder(412)
    rng = random.Random(412)
    R, zc = 0.7, 1.6

    def hole(x, z):
        return abs(x) < R and (z < zc or (x * x + (z - zc) ** 2) < R * R) and z > 0.85

    block_wall(b, rng, -2.2, 2.2, lambda x: 3.4 - 0.8 * max(0, x - 0.6) - 0.4 * max(0, -x - 1.2), hole=hole)
    # клинчатые камни арки
    for i in range(7):
        a = math.pi * (i + 0.5) / 7
        d = Vector((math.cos(a), 0, math.sin(a)))
        c = Vector((0, 0, zc)) + d * (R + 0.2)
        t = Vector((-d.z, 0, d.x))
        b.box(c - t * 0.15 - d * 0.2 - Y * 0.38, t * 0.3, d * 0.42, Y * 0.76, "ruin", grain=t)
    block(b, (0, 0, 0.82), (2 * R + 0.5, 0.82, 0.12))      # подоконник
    objs = [finish(b, "w2")]
    rubble(objs, rng, 5, ((0.6, 2.6), (-1.2, -0.5)), name="w2r")
    return objs


@asset("ruin")
def ruin_wall_03():
    """Низкий угол стены (L), остатки фундамента."""
    b = bld.Builder(413)
    rng = random.Random(413)
    block_wall(b, rng, -2.0, 0.35, lambda x: 1.6 - 0.9 * max(0, -x - 0.8), y=0.0)
    block_wall(b, rng, 0.35, 2.4, lambda x: 1.4 - 0.5 * max(0, x - 1.2), rot=math.pi / 2, origin=(0.0, 0.0), y=0.0)
    objs = [finish(b, "w3")]
    rubble(objs, rng, 5, ((-2.0, 0.5), (-1.2, -0.5)), name="w3r")
    return objs


# --- надгробия ---------------------------------------------------------------

def slab_profile(b, pts2, th, key="ruin", m=None, o=(0, 0, 0)):
    """Плита по контуру pts2 [(x, z)] в плоскости XZ, толщина th по Y; m — поворот, o — сдвиг."""
    m = m or Matrix.Identity(3)
    o = Vector(o)
    f = [o + m @ Vector((x, -th / 2, z)) for x, z in pts2]
    k = [o + m @ Vector((x, th / 2, z)) for x, z in pts2]
    ny = m @ Y
    b.poly_dir(f, key, -ny, grain=m @ X)
    b.poly_dir(k, key, ny, grain=m @ X)
    cen = sum(f, Vector()) / len(f)
    for i in range(len(pts2)):
        j = (i + 1) % len(pts2)
        mid = (f[i] + f[j]) * 0.5 - cen
        b.poly_dir([f[i], f[j], k[j], k[i]], key, mid - ny * mid.dot(ny), grain=f[j] - f[i])


def arch_top(w, h, n=6):
    pts = [(-w / 2, 0), (w / 2, 0), (w / 2, h - w / 2)]
    for i in range(1, n):
        a = math.pi * i / n
        pts.append((w / 2 * math.cos(a), h - w / 2 + w / 2 * math.sin(a)))
    pts.append((-w / 2, h - w / 2))
    return pts


@asset("grave")
def grave_stone_01():
    b = bld.Builder(421)
    block(b, (0, 0, -0.1), (0.85, 0.4, 0.22))
    m = Matrix.Rotation(-0.06, 3, "X")
    slab_profile(b, arch_top(0.62, 1.0, 7), 0.13, m=m, o=(0, 0, 0.1))
    # рамка-резьба на лицевой стороне
    pts = arch_top(0.46, 0.86, 6)
    for i in range(len(pts) - 1):
        (x0, z0), (x1, z1) = pts[i + 1], pts[(i + 2) % len(pts)] if i + 2 < len(pts) else pts[0]
        a = Vector((0, 0, 0.17)) + m @ Vector((x0, -0.065, z0))
        c = Vector((0, 0, 0.17)) + m @ Vector((x1, -0.065, z1))
        if (c - a).length > 0.02:
            b.beam(a, c, 0.035, 0.015, m @ -Y, "ruin", back=False)
    return [finish(b, "g1", moss=0.5)]


@asset("grave")
def grave_stone_02():
    """Кельтский крест на ступенчатом основании."""
    b = bld.Builder(422)
    block(b, (0, 0, -0.1), (0.8, 0.55, 0.25))
    block(b, (0, 0, 0.15), (0.55, 0.38, 0.18))
    w = 0.16
    block(b, (0, 0, 0.33), (w, w, 1.35), skip=())
    block(b, (0, 0, 1.12), (0.78, w, w), skip=())
    c = Vector((0, 0, 1.2))
    for i in range(12):   # кольцо
        a0, a1 = 2 * math.pi * i / 12, 2 * math.pi * (i + 1) / 12
        p0 = c + Vector((math.cos(a0), 0, math.sin(a0))) * 0.27
        p1 = c + Vector((math.cos(a1), 0, math.sin(a1))) * 0.27
        b.beam(p0 - Y * 0.05, p1 - Y * 0.05, 0.07, 0.1, Y, "ruin")
    return [finish(b, "g2", moss=0.5)]


@asset("grave")
def grave_stone_03():
    """Наклонённая плита с отколотым углом, осколок рядом."""
    b = bld.Builder(423)
    rng = random.Random(423)
    m = Matrix.Rotation(0.22, 3, "X") @ Matrix.Rotation(0.1, 3, "Y")
    pts = [(-0.34, -0.15), (0.34, -0.15), (0.34, 0.62), (0.12, 0.78), (0.05, 0.66), (-0.08, 0.9), (-0.34, 0.9)]
    slab_profile(b, pts, 0.14, m=m, o=(0, 0, 0))
    m2 = Matrix.Rotation(1.45, 3, "X") @ Matrix.Rotation(0.7, 3, "Z")
    slab_profile(b, [(0.0, 0.0), (0.26, 0.0), (0.2, 0.2), (0.04, 0.16)], 0.12, m=m2, o=(0.45, -0.45, 0.06))
    objs = [finish(b, "g3", moss=0.65)]
    rubble(objs, rng, 2, ((-0.5, 0.5), (-0.6, -0.4)), size=(0.08, 0.14), name="g3r")
    return objs


@asset("grave")
def grave_stone_04():
    """Гробница: цоколь, корпус, крышка со скосом, изголовье."""
    b = bld.Builder(424)
    block(b, (0, 0, -0.1), (2.2, 1.05, 0.25))
    block(b, (0, 0, 0.15), (1.95, 0.85, 0.45), skip=("-z",))
    block(b, (0, 0, 0.6), (2.1, 0.98, 0.1), skip=())
    b.slab(Vector((-1.0, -0.42, 0.7)), Vector((2.0, 0, 0)), Vector((0, 0.42, 0.12)), 0.04, "ruin")
    b.slab(Vector((-1.0, 0.42, 0.7)), Vector((2.0, 0, 0)), Vector((0, -0.42, 0.12)), 0.04, "ruin")
    slab_profile(b, arch_top(0.85, 1.0, 6), 0.16, m=Matrix.Rotation(math.pi / 2, 3, "Z"), o=(-1.15, 0, 0.15))
    for x in (-0.6, 0.0, 0.6):   # филёнки на боку
        for sy in (-1, 1):
            b.box(Vector((x - 0.22, sy * 0.425, 0.25)), X * 0.44, Y * sy * 0.02, Z * 0.26, "ruin", skip=("-z",))
    return [finish(b, "g4", moss=0.5)]


# --- сундук ------------------------------------------------------------------

def chest(b, open_=False):
    w, d, h = 1.0, 0.6, 0.5
    b.aabox((-w / 2, -d / 2, 0), (w / 2, d / 2, h), "planks", skip=("-z",) + (("+z",) if open_ else ()),
            grain=X)
    if open_:   # внутри — золото
        b.aabox((-w / 2 + 0.05, -d / 2 + 0.05, h - 0.12), (w / 2 - 0.05, d / 2 - 0.05, h - 0.04), "gold",
                skip=("-z",))
        for i in range(7):
            x = -0.35 + 0.11 * i
            b.lathe(Vector((x, (i % 3 - 1) * 0.12, h - 0.04)), [(0.05, 0), (0.05, 0.015)], "gold", sides=6)
    for x in (-w / 2 + 0.12, w / 2 - 0.12):    # железные полосы
        b.aabox((x - 0.04, -d / 2 - 0.012, 0), (x + 0.04, d / 2 + 0.012, h), "iron", skip=("-z", "+z"))
    for x in (-w / 2, w / 2 - 0.06):
        b.aabox((x - 0.012, -d / 2 - 0.012, 0), (x + 0.072, d / 2 + 0.012, 0.06), "iron", skip=("-z",))
    # крышка: полуцилиндр вдоль X, петли сзади (+Y)
    hinge = Vector((0, d / 2, h))
    ang = math.radians(-105) if open_ else 0.0
    m = Matrix.Rotation(ang, 3, "X")
    n = 8
    arc = [Vector((0, -d / 2 + d / 2 * (1 - math.cos(math.pi * i / n)), d / 2 * 0.6 * math.sin(math.pi * i / n)))
           for i in range(n + 1)]

    def tr(p):
        return hinge + m @ (p + Vector((0, d / 2, 0)) - Vector((0, d, 0)))

    for i in range(n):
        q = [tr(Vector((-w / 2, 0, 0)) + arc[i]), tr(Vector((w / 2, 0, 0)) + arc[i]),
             tr(Vector((w / 2, 0, 0)) + arc[i + 1]), tr(Vector((-w / 2, 0, 0)) + arc[i + 1])]
        mid = (arc[i] + arc[i + 1]) * 0.5 - Vector((0, 0, 0))
        b.poly_dir(q, "planks", m @ Vector((0, mid.y, mid.z + 0.001)), grain=X)
        for x in (-w / 2 + 0.12, w / 2 - 0.12):
            sc = 1.03
            qa = [tr(Vector((x - 0.04, 0, 0)) + arc[i] * sc), tr(Vector((x + 0.04, 0, 0)) + arc[i] * sc),
                  tr(Vector((x + 0.04, 0, 0)) + arc[i + 1] * sc), tr(Vector((x - 0.04, 0, 0)) + arc[i + 1] * sc)]
            b.poly_dir(qa, "iron", m @ Vector((0, mid.y, mid.z + 0.001)))
    for sx in (-1, 1):
        cap = [tr(Vector((sx * w / 2, 0, 0)) + a) for a in arc]
        b.poly_dir(cap, "planks", m @ (X * sx), grain=Y)
    if open_:
        inner = [tr(Vector((-w / 2, 0, 0)) + arc[0]), tr(Vector((w / 2, 0, 0)) + arc[0]),
                 tr(Vector((w / 2, 0, 0)) + arc[-1]), tr(Vector((-w / 2, 0, 0)) + arc[-1])]
        b.poly_dir(inner, "planks", m @ -Z, grain=X)
    # замок
    lp = Vector((0, -d / 2 - 0.015, h - 0.15)) if open_ else tr(Vector((0, 0, 0)) + arc[0]) - Z * 0.12 - Y * 0.015
    b.aabox(lp - Vector((0.07, 0.0, 0.0)), lp + Vector((0.07, 0.02, 0.14)), "iron", skip=("+y",))


@asset("prop")
def prop_chest_01():
    b = bld.Builder(431)
    chest(b, False)
    return [finish(b, "ch1", moss=0.0)]


@asset("prop")
def prop_chest_02():
    b = bld.Builder(432)
    chest(b, True)
    return [finish(b, "ch2", moss=0.0)]


# --- вход в склеп ------------------------------------------------------------

def crypt(b, rng, detail):
    W, D = 6.0, 7.0
    pod = 0.6
    hw = W / 2
    # подиум и ступени (фасад к −Y)
    block(b, (0, 0.5, -0.2), (W + 0.6, D, pod + 0.2), skip=("-z",))
    for i in range(3):     # ступени: верх 0.45 / 0.3 / 0.15 м
        block(b, (0, -D / 2 + 0.5 - 0.45 * (i + 0.5) - 0.0, -0.2), (2.6 + 0.4 * i, 0.45, pod + 0.2 - 0.15 * (i + 1)),
              skip=("-z",))
    zf = pod
    yf = -D / 2 + 1.6      # фасад (за портиком)
    wall_h = 3.6
    # стены: фасад с проёмом, боковые, задняя
    R, zc = 0.95, zf + 1.6

    def door_hole(x, z):
        zz = z
        return abs(x) < R and zz < zc + math.sqrt(max(R * R - x * x, 0))

    # LOD1 — те же стены крупными блоками
    sub = random.Random(rng.random())
    row, blen = (0.42, (0.55, 1.0)) if detail else (0.95, (1.4, 2.2))
    bb = bld.Builder(0)
    block_wall(bb, sub, -hw, hw, lambda x: wall_h, th=0.7, row=row, blen=blen,
               hole=lambda x, z: door_hole(x, z + zf))
    for verts, key, grain, off in bb.polys:
        b.polys.append(([v + Vector((0, yf, zf)) for v in verts], key, grain, off))
    for sx in (-1, 1):
        bb = bld.Builder(0)
        side_len = (D / 2 + 0.5 - 0.35) - (yf + 0.35)
        block_wall(bb, sub, 0, side_len, lambda x: wall_h, th=0.7, row=row, blen=blen, rot=math.pi / 2)
        for verts, key, grain, off in bb.polys:
            b.polys.append(([v + Vector((sx * (hw - 0.35), yf + 0.35, zf)) for v in verts], key, grain, off))
    b.aabox((-hw + 0.7, D / 2 + 0.5 - 0.65, zf), (hw - 0.7, D / 2 + 0.5 - 0.05, zf + wall_h), "ruin",
            skip=("-z",))
    # тёмный проём и решётка (одна створка приоткрыта)
    yd = yf + 0.2
    pts = [Vector((-R, yd, zf)), Vector((R, yd, zf))] + \
          [Vector((R * math.cos(math.pi * i / 10), yd, zc + R * math.sin(math.pi * i / 10))) for i in range(11)]
    b.poly_dir(pts[:2] + pts[2:], "window", -Y)
    nb = 8 if detail else 4
    for k in range(nb):
        x = -R + 0.15 + (2 * R - 0.3) * k / (nb - 1)
        if x > 0 and detail:
            continue
        zt = zc + math.sqrt(max(R * R - x * x, 0)) - 0.05
        b.aabox((x - 0.03, yf - 0.06 - 0.03, zf), (x + 0.03, yf - 0.06 + 0.03, zt), "iron", skip=("-z",), grain=Z)
    if detail:   # правая створка распахнута
        hinge = Vector((R - 0.05, yf - 0.06, zf))
        t = Vector((-math.cos(1.1), -math.sin(1.1), 0))
        for k in range(4):
            p = hinge + t * (0.12 + 0.22 * k)
            b.aabox(p - Vector((0.03, 0.03, 0)), p + Vector((0.03, 0.03, 2.2)), "iron", skip=("-z",), grain=Z)
        for z in (0.4, 1.4, 2.1):
            b.beam(hinge + Z * z, hinge + t * 0.85 + Z * z, 0.06, 0.04, Vector((-t.y, t.x, 0)), "iron")
        for z in (0.4, 1.4):
            b.aabox((-R, yf - 0.09, zf + z), (0, yf - 0.03, zf + z + 0.06), "iron", grain=X)
    # клинчатые камни арки
    if detail:
        for i in range(9):
            a = math.pi * (i + 0.5) / 9
            d = Vector((math.cos(a), 0, math.sin(a)))
            c = Vector((0, yf, zc)) + d * (R + 0.22)
            t = Vector((-d.z, 0, d.x))
            b.box(c - t * 0.16 - d * 0.22 - Y * 0.42, t * 0.32, d * 0.48, Y * 0.84, "ruin", grain=t)
    # портик: колонны, антаблемент, фронтон
    yp = -D / 2 + 0.55
    for sx in (-1, 1):
        x = sx * 1.85
        block(b, (x, yp, zf), (0.7, 0.7, 0.25))
        b.lathe(Vector((x, yp, zf + 0.25)), [(0.25, 0), (0.22, 2.4), (0.24, 2.55), (0.3, 2.7)], "ruin",
                sides=12 if detail else 8, cap=False)
        block(b, (x, yp, zf + 2.95), (0.72, 0.72, 0.2), skip=())
    ze = zf + 3.15
    block(b, (0, (yp + yf) / 2 - 0.1, ze), (W - 0.6, yf - yp + 1.2, 0.5), skip=())
    zr = ze + 0.5
    ridge = zr + 1.5
    tri = [Vector((-hw + 0.2, yp - 0.5, zr)), Vector((hw - 0.2, yp - 0.5, zr)), Vector((0, yp - 0.5, ridge))]
    b.poly_dir(tri, "ruin", -Y)
    # крыша — каменные плиты с прогибом
    for sgn in (-1, 1):
        o = Vector((sgn * (hw + 0.1), yp - 0.65, zr - 0.08))
        if detail:
            b.roof_grid(o, Vector((0, D / 2 + 0.5 - yp + 0.75, 0)), Vector((-sgn * (hw + 0.1), 0, ridge - zr + 0.08)),
                        0.22, "ruin", sag=0.05, step=1.0, nv=3)
        else:
            b.slab(o, Vector((0, D / 2 + 0.5 - yp + 0.75, 0)), Vector((-sgn * (hw + 0.1), 0, ridge - zr + 0.08)), 0.22,
                   "ruin")
    # коньковые камни
    nr = 6 if detail else 2
    y0, y1 = yp - 0.7, D / 2 + 0.65
    for i in range(nr):
        ya = y0 + (y1 - y0) * i / nr
        block(b, (0, ya + (y1 - y0) / nr / 2, ridge + 0.05), (0.5, (y1 - y0) / nr - 0.03, 0.28), skip=())
    # задний фронтон
    yb = D / 2 + 0.5 - 0.05
    b.poly_dir([Vector((-hw + 0.7, yb, zf + wall_h)), Vector((hw - 0.7, yb, zf + wall_h)), Vector((0, yb, ridge))],
               "ruin", Y)
    # жаровни у ступеней
    for sx in (-1, 1):
        x = sx * 2.4
        y = -D / 2 - 0.6
        block(b, (x, y, 0), (0.5, 0.5, 0.9))
        b.lathe(Vector((x, y, 0.9)), [(0.18, 0), (0.38, 0.22), (0.4, 0.3), (0.3, 0.3), (0.12, 0.12)], "ruin",
                sides=10 if detail else 6, cap=False)
        b.lathe(Vector((x, y, 1.02)), [(0.28, 0), (0.18, 0.18), (0.0, 0.42)], "glow_cyan", sides=6, cap=False)
    return zf


@asset("crypt")
def crypt_entrance_01():
    out = []
    for detail in (True, False):
        b = bld.Builder(441)
        crypt(b, random.Random(441), detail)
        out.append(finish(b, "cr" + str(detail), moss=0.55))
    return [out[0]], dict(lod=True, lod1_objs=[out[1]])


# --- святилище и рунные камни ------------------------------------------------

@asset("ruin")
def ruin_shrine_01():
    """Ступенчатое святилище-трон с осеннего рефа: три яруса плит, спинка, стела с руной."""
    b = bld.Builder(451)
    rng = random.Random(451)
    z = 0.0
    for i, (s, h) in enumerate(((3.6, 0.3), (3.0, 0.3), (2.4, 0.32))):
        n = 3 + (i == 0)
        step = s / n
        for a in range(n):
            for c in range(n):
                if 0 < a < n - 1 and 0 < c < n - 1 and i < 2:
                    continue   # середина скрыта следующим ярусом
                x = -s / 2 + step * (a + 0.5)
                y = -s / 2 + step * (c + 0.5) + 0.3 * (i > 0)
                block(b, (x, y, z - (0.1 if i == 0 else 0)), (step - 0.03, step - 0.03, h + (0.1 if i == 0 else 0) +
                      rng.uniform(-0.02, 0.03)), rot=rng.uniform(-0.02, 0.02))
        z += h
    # спинка-трон
    yb = 0.9
    block(b, (0, yb, z), (1.9, 0.6, 2.3))
    block(b, (0, yb, z + 2.3), (2.1, 0.75, 0.25), skip=())
    block(b, (0, yb, z + 2.55), (1.3, 0.55, 0.45), skip=())
    block(b, (0, yb, z + 3.0), (0.6, 0.45, 0.3), skip=())
    for sx in (-1, 1):   # «подлокотники»
        block(b, (sx * 1.05, yb - 0.45, z), (0.45, 1.5, 1.0))
        block(b, (sx * 1.05, yb - 0.45, z + 1.0), (0.55, 1.6, 0.15), skip=())
    # стела перед спинкой: панель и руна
    ys = 0.0
    block(b, (0, ys, z), (1.1, 0.5, 1.6))
    block(b, (0, ys, z + 1.6), (1.25, 0.6, 0.18), skip=())
    for (x0, z0, x1, z1) in ((-0.42, 0.15, 0.42, 0.15), (-0.42, 1.4, 0.42, 1.4), (-0.42, 0.15, -0.42, 1.4),
                             (0.42, 0.15, 0.42, 1.4)):
        b.beam(Vector((x0, ys - 0.25, z + z0)), Vector((x1, ys - 0.25, z + z1)), 0.07, 0.04, -Y, "ruin", back=False)
    rc = Vector((0, ys - 0.27, z + 0.85))
    b.lathe(rc, [(0.3, 0), (0.24, 0), (0.24, 0.012), (0.3, 0.012)], "glow_cyan", sides=16, axis=-Y, cap=False)
    b.lathe(rc, [(0.05, 0), (0.0, 0.0)], "glow_cyan", sides=6, axis=-Y, cap=False)
    b.beam(rc + Z * 0.08, rc + Z * 0.22, 0.04, 0.014, -Y, "glow_cyan", back=False)
    b.beam(rc - Z * 0.08, rc - Z * 0.3, 0.04, 0.014, -Y, "glow_cyan", back=False)
    objs = [finish(b, "sh", moss=0.75)]
    rubble(objs, rng, 4, ((-2.4, 2.4), (-2.6, -2.0)), size=(0.12, 0.25), name="shr")
    return objs


def runestone(b, rng, h, r, glow, strokes):
    ph = rng.uniform(0, 1)
    sides = 6
    prof = [(r, -0.2), (r * 1.05, h * 0.3), (r * 0.92, h * 0.8), (r * 0.6, h)]
    b.lathe(Vector((0, 0, 0)), prof, "ruin", sides=sides, cap=True, phase=ph)
    # лицевая грань — между вершинами 4 и 5 (смотрит примерно в −Y)
    t0 = ph + 2 * math.pi * 4 / sides
    t1 = ph + 2 * math.pi * 5 / sides
    face_n = Vector((math.cos((t0 + t1) / 2), math.sin((t0 + t1) / 2), 0))
    tang = Vector((math.cos(t1) - math.cos(t0), math.sin(t1) - math.sin(t0), 0)).normalized()
    apo = r * math.cos(math.pi / sides)
    for (u0, v0, u1, v1) in strokes:
        def pt(u, v):
            rr = apo * (1.05 - 0.13 * v) + 0.01
            return face_n * rr + tang * (u * r * 0.45) + Z * (h * (0.25 + 0.5 * v))
        b.beam(pt(u0, v0), pt(u1, v1), 0.05, 0.02, face_n, glow, back=False)


RUNES = [
    [(0, 0, 0, 1), (0, 0.55, 0.6, 0.85), (0, 0.3, -0.6, 0.6)],
    [(-0.5, 0, 0.5, 1), (0.5, 0, -0.5, 1), (0, 0, 0, 1)],
    [(0, 0, 0, 1), (0, 1, 0.55, 0.65), (0.55, 0.65, 0, 0.35), (0, 0.35, 0.5, 0)],
]


@asset("ruin")
def ruin_runestone_01():
    b = bld.Builder(461)
    runestone(b, random.Random(461), 2.2, 0.45, "glow_cyan", RUNES[0])
    objs = [finish(b, "rs1", moss=0.6)]
    rubble(objs, random.Random(1), 3, ((-0.8, 0.8), (-0.9, -0.5)), size=(0.1, 0.2), name="rs1r")
    return objs


@asset("ruin")
def ruin_runestone_02():
    b = bld.Builder(462)
    runestone(b, random.Random(462), 1.6, 0.4, "glow_cyan", RUNES[1])
    return [finish(b, "rs2", moss=0.6)]


@asset("ruin")
def ruin_runestone_03():
    b = bld.Builder(463)
    runestone(b, random.Random(463), 2.7, 0.5, "glow_void", RUNES[2])
    objs = [finish(b, "rs3", moss=0.6)]
    rubble(objs, random.Random(3), 3, ((-0.9, 0.9), (-1.0, -0.55)), size=(0.12, 0.22), name="rs3r")
    return objs


# --- итерация 3: груды обломков и алтарь ---------------------------------------

def heap(b, rng, n, rx, ry, h, size=(0.45, 0.8)):
    """Куча тёсаных блоков: высота блока по куполу (выше к центру), блоки наклонены и врезаны
    друг в друга — сверху читается сплошной холм, а не россыпь."""
    for k in range(n):
        a = rng.uniform(0, 2 * math.pi)
        d = math.sqrt(rng.random())
        x, y = math.cos(a) * d * rx, math.sin(a) * d * ry
        dome = max(0.0, 1 - d * d)
        s = rng.uniform(*size) * (0.75 + 0.35 * (1 - d))
        z = h * dome * rng.uniform(0.75, 1.0) - s * 0.35
        block(b, (x, y, z), (s, s * rng.uniform(0.55, 0.85), s * rng.uniform(0.4, 0.6)), rot=rng.uniform(0, math.pi),
              tilt=(rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5)), skip=())


@asset("ruin")
def ruin_rubble_01():
    """Груда обломков ~2.8 × 2.2 м, 1 м высотой: тёсаные блоки вперемешку с осколками."""
    b = bld.Builder(471)
    rng = random.Random(471)
    heap(b, rng, 26, 1.3, 1.0, 1.0)
    objs = [finish(b, "rb1", moss=0.7)]
    rubble(objs, rng, 9, ((-1.5, 1.5), (-1.2, 1.2)), size=(0.12, 0.3), name="rb1r")
    return objs


@asset("ruin")
def ruin_rubble_02():
    """Вытянутая низкая груда 3.5 м: блоки, барабан колонны, клинчатый камень арки, осколки."""
    b = bld.Builder(472)
    rng = random.Random(472)
    heap(b, rng, 18, 1.7, 0.7, 0.65, size=(0.4, 0.7))
    r = 0.36
    b.lathe(Vector((1.1, 0.5, r * 0.9)), [(r, -0.35), (r * 0.97, 0.4)], "ruin", sides=12,
            axis=Vector((0.3, 0.95, 0.1)), cap=True)
    d = Vector((0.5, 0, 0.85)).normalized()
    b.box(Vector((-1.4, 0.35, 0.0)), Vector((0.5, 0.15, 0.0)), Vector((-0.1, 0.4, 0.0)), d * 0.45, "ruin",
          grain=X)
    objs = [finish(b, "rb2", moss=0.7)]
    rubble(objs, rng, 7, ((-2.0, 2.0), (-0.9, 0.9)), size=(0.12, 0.28), name="rb2r")
    return objs


@asset("ruin")
def ruin_altar_01():
    """Алтарь Отражений: подиум в две ступени, пьедестал, чаша с тёмной гладью, руны по краю."""
    b = bld.Builder(481)
    rng = random.Random(481)
    ph = math.pi / 8
    b.lathe(Vector((0, 0, -0.12)), [(1.55, 0), (1.55, 0.34), (1.2, 0.34)], "ruin", sides=8, cap=False, phase=ph)
    b.lathe(Vector((0, 0, 0.22)), [(1.2, 0), (1.12, 0.0), (1.12, 0.26), (0.8, 0.26)], "ruin", sides=8, cap=False,
            phase=ph)
    b.lathe(Vector((0, 0, 0.48)), [(0.8, 0), (0.42, 0.0), (0.36, 0.12), (0.3, 0.62), (0.36, 0.7)], "ruin",
            sides=8, cap=False, phase=ph)
    # чаша: внешняя стенка, широкий край, внутренняя стенка вниз к глади
    top = 1.18
    b.lathe(Vector((0, 0, 0.48)), [(0.36, 0.7), (0.72, top - 0.48 - 0.12), (0.8, top - 0.48), (0.66, top - 0.48),
                                   (0.62, top - 0.48 - 0.06)], "ruin", sides=8, cap=False, phase=ph)
    b.lathe(Vector((0, 0, top - 0.06)), [(0.62, 0.0)], "mirror", sides=8, cap=True, phase=ph)
    # руны на краю чаши: короткие черты по восьми граням
    for i in range(8):
        a = ph + 2 * math.pi * (i + 0.5) / 8
        c = Vector((math.cos(a) * 0.73, math.sin(a) * 0.73, top + 0.003))
        tdir = Vector((-math.sin(a), math.cos(a), 0)) * (0.07 if i % 2 else 0.11)
        b.beam(c - tdir, c + tdir, 0.025, 0.008, Z, "glow_cyan", back=False)
    # две стелы по бокам подиума с вертикальной руной
    for sx in (-1, 1):
        c = Vector((sx * 1.3, 0.35, 0.22))
        block(b, c, (0.34, 0.3, 1.25), rot=sx * 0.35)
        block(b, c + Z * 1.25, (0.42, 0.38, 0.12), rot=sx * 0.35, skip=())
        m = Matrix.Rotation(sx * 0.35, 3, "Z")
        f = c + m @ Vector((0, -0.16, 0))
        b.beam(f + Z * 0.45, f + Z * 1.05, 0.04, 0.012, m @ -Y, "glow_cyan", back=False)
    objs = [finish(b, "alt", moss=0.55)]
    rubble(objs, rng, 4, ((-1.9, 1.9), (-1.9, -1.4)), size=(0.1, 0.22), name="altr")
    return objs


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, (fn, cat) in ASSETS.items():
        if only and name not in only:
            continue
        res = fn()
        objs, kw = (res if isinstance(res, tuple) else (res, {}))
        export.export_asset(objs, name, cat, **kw)


main()
