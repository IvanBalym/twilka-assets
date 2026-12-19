"""Пропы деревни (реф docs/refs/village_overview.jpg).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/props_village.py [-- имя ...]

Факелы (на стене и на шесте), фонарь, бочки, ящики, мешки, телега, колодец, указатель,
скамья, костёр, лодка. Те же наборы raw/tex и COLOR_0, что у построек (lib/bld.py);
огонь — ядро со свечением fire_orange (языки пламени — VFX игры).
Pivot — центр основания (у настенного факела — низ, стена в плоскости y = 0 его исходника).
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
import rock  # noqa: E402

Z = Vector((0, 0, 1))
X = Vector((1, 0, 0))
Y = Vector((0, 1, 0))
ASSETS = {}


def asset(fn):
    ASSETS[fn.__name__] = fn
    return fn


def finish(b, name):
    return b.build(name, shade=bld.house_shade(1e3, seed=len(name) * 0.3, moss=0.3))


# --- общие детали ------------------------------------------------------------

def barrel(b, c, h=1.0, r=0.36, lid=True, sides=12):
    c = Vector(c)
    prof = [(r * 0.84, 0.0), (r * 0.95, h * 0.2), (r, h * 0.5), (r * 0.95, h * 0.8), (r * 0.84, h)]
    if lid:
        prof += [(r * 0.78, h), (r * 0.78, h - 0.04)]
    b.lathe(c, prof, "planks", sides=sides, cap=lid, cap_key="planks")
    for hz in (0.12, 0.88, 0.35, 0.65):     # обручи
        rr = r * (0.89 if hz in (0.12, 0.88) else 0.985) + 0.012
        b.lathe(c, [(rr, hz * h - 0.03), (rr, hz * h + 0.03)], "iron", sides=sides, cap=False)


def crate(b, c, s=0.7, rot=0.0, braces=True):
    c = Vector(c)
    t = Vector((math.cos(rot), math.sin(rot), 0))
    n = Vector((-t.y, t.x, 0))
    o = c - t * (s / 2) - n * (s / 2)
    b.box(o, t * s, n * s, Z * s, "planks", skip=("-z",), grain=t)
    e = 0.07
    # рёбра каркаса
    for i in (0, 1):
        for j in (0, 1):
            p = o + t * (i * (s - e)) + n * (j * (s - e)) - t * 0.01 - n * 0.01
            b.box(p, t * (e + 0.02), n * (e + 0.02), Z * s, "timber", skip=("-z",), grain=Z)
    for zz in (0, s - e):
        for (a, d) in ((t, n), (n, t)):
            for k in (0, 1):
                p = o + d * (k * (s - e)) + Z * zz - d * 0.012
                b.box(p, a * s, d * (e + 0.024), Z * e, "timber", skip=("-z",) if zz == 0 else (), grain=a)
    if braces:
        for face_n, ax in ((-n, t), (t, n)):
            base = c + face_n * (s / 2 + 0.005) - ax * (s / 2 - e)
            b.beam(base + Z * e, base + ax * (s - 2 * e) + Z * (s - e), 0.07, 0.02, face_n, "timber", back=False)


def sack(b, c, s=0.5, tilt=0.0, rng=None):
    c = Vector(c)
    a = Vector((math.sin(tilt), 0, math.cos(tilt))).normalized()
    prof = [(s * 0.42, 0.0), (s * 0.5, s * 0.25), (s * 0.46, s * 0.62), (s * 0.28, s * 0.86), (s * 0.12, s * 0.95),
            (s * 0.14, s * 1.08), (s * 0.04, s * 1.12)]
    b.lathe(c, prof, "cloth", sides=8, axis=a, cap=True, phase=(rng.random() if rng else 0) * 3)


def wheel(b, c, axis, R=0.55, w=0.1, spokes=8):
    c, axis = Vector(c), Vector(axis).normalized()
    b.lathe(c - axis * (w / 2), [(R - 0.09, 0), (R, 0), (R, w), (R - 0.09, w), (R - 0.09, 0)], "timber",
            sides=14, axis=axis, cap=False, grain=axis.cross(Z) if abs(axis.z) < 0.9 else X)
    b.lathe(c - axis * (w / 2 + 0.015), [(R + 0.012, 0), (R + 0.012, w + 0.03)], "iron", sides=14, axis=axis,
            cap=False)
    b.lathe(c - axis * 0.12, [(0.12, 0), (0.13, 0.12), (0.12, 0.24), (0.06, 0.24)], "timber", sides=8, axis=axis)
    u = bld.perp(axis) if abs(axis.z) < 0.99 else X
    u = (u - axis * u.dot(axis)).normalized()
    v = axis.cross(u)
    for k in range(spokes):
        t = 2 * math.pi * k / spokes
        d = u * math.cos(t) + v * math.sin(t)
        b.log(c + d * 0.1, c + d * (R - 0.07), 0.03, sides=4, key="timber", cap=False)


def flame_core(b, c, r=0.12, h=0.3):
    b.lathe(Vector(c), [(r, 0), (r * 0.8, h * 0.45), (0.0, h)], "glow", sides=6, cap=False)


# --- пропы ---------------------------------------------------------------------

@asset
def prop_torch_wall_01():
    b = bld.Builder(301)
    b.aabox((-0.11, 0.0, -0.22), (0.11, 0.025, 0.22), "iron", grain=Z)               # пластина на стене
    b.log(Vector((0, 0.02, -0.05)), Vector((0, -0.24, 0.05)), 0.02, key="iron", sides=4)
    b.lathe(Vector((0, -0.26, -0.05)), [(0.06, 0), (0.065, 0.06), (0.06, 0.12)], "iron", sides=8, cap=False)
    a = Vector((0, -0.12, 1.0)).normalized()
    base = Vector((0, -0.2, -0.38))
    b.lathe(base, [(0.025, 0), (0.035, 0.45), (0.05, 0.55), (0.075, 0.62), (0.07, 0.72), (0.05, 0.75)],
            "timber", sides=8, axis=a)
    flame_core(b, base + a * 0.74, 0.07, 0.24)
    return finish(b, "tw"), {}


@asset
def prop_torch_pole_01():
    b = bld.Builder(302)
    b.log(Vector((0, 0, -0.2)), Vector((0, 0, 2.2)), 0.06, sides=7, key="timber")
    for k in range(3):     # растяжки-упоры у земли
        t = 2 * math.pi * k / 3 + 0.4
        b.log(Vector((math.cos(t) * 0.45, math.sin(t) * 0.45, -0.05)), Vector((0, 0, 0.55)), 0.035, sides=5,
              key="timber")
    rings = [(0.08, 0), (0.17, 0.2), (0.2, 0.32)]
    b.lathe(Vector((0, 0, 2.15)), [(r, h) for r, h in rings], "iron", sides=8, cap=False)
    b.lathe(Vector((0, 0, 2.15)), [(r - 0.015, h) for r, h in reversed(rings)], "iron", sides=8, cap=False)
    for k in range(4):
        t = 2 * math.pi * k / 4
        b.log(Vector((math.cos(t) * 0.08, math.sin(t) * 0.08, 2.15)), Vector((math.cos(t) * 0.21, math.sin(t) * 0.21,
              2.52)), 0.018, sides=4, key="iron")
    b.lathe(Vector((0, 0, 2.2)), [(0.15, 0), (0.15, 0.08)], "log", sides=7, cap=True, cap_key="timber")
    flame_core(b, (0, 0, 2.3), 0.15, 0.4)
    return finish(b, "tp"), {}


@asset
def prop_lantern_01():
    b = bld.Builder(303)
    b.aabox((-0.25, -0.25, 0.0), (0.25, 0.25, 0.25), "masonry", skip=("-z",))
    b.aabox((-0.09, -0.09, 0.25), (0.09, 0.09, 2.9), "timber", grain=Z)
    b.aabox((-0.07, -0.95, 2.75), (0.07, 0.09, 2.87), "timber", grain=Y)
    b.beam(Vector((0, -0.05, 2.25)), Vector((0, -0.55, 2.76)), 0.06, 0.06, X, "timber")
    b.log(Vector((0, -0.8, 2.75)), Vector((0, -0.8, 2.48)), 0.012, key="iron", sides=4)
    lc = Vector((0, -0.8, 1.98))
    b.aabox(lc + Vector((-0.15, -0.15, 0)), lc + Vector((0.15, 0.15, 0.06)), "iron")
    b.aabox(lc + Vector((-0.12, -0.12, 0.06)), lc + Vector((0.12, 0.12, 0.38)), "glow", skip=("-z", "+z"))
    for sx in (-1, 1):
        for sy in (-1, 1):
            b.aabox(lc + Vector((sx * 0.125 - 0.02, sy * 0.125 - 0.02, 0.06)),
                    lc + Vector((sx * 0.125 + 0.02, sy * 0.125 + 0.02, 0.38)), "iron", skip=("-z", "+z"))
    b.pyramid((lc.x, lc.y), 0.17, 0.17, lc.z + 0.42, 0.2, "iron", th=0.04)
    b.lathe(lc + Z * 0.6, [(0.04, 0), (0.04, 0.04)], "iron", sides=6, cap=False)
    return finish(b, "ln"), {}


@asset
def prop_barrel_01():
    b = bld.Builder(311)
    barrel(b, (0, 0, 0))
    return finish(b, "br"), {}


@asset
def prop_barrel_02():
    """Пара бочек: стоячая и лежачая на подкладках."""
    b = bld.Builder(312)
    barrel(b, (-0.45, 0, 0), h=0.95, r=0.34)
    lc = Vector((0.55, 0.05, 0.36))
    # лежачая: бочка вдоль Y
    prof = [(0.29, 0.0), (0.33, 0.19), (0.35, 0.47), (0.33, 0.75), (0.29, 0.94)]
    b.lathe(lc - Y * 0.47, prof, "planks", sides=10, axis=Y, cap=True, cap_key="planks", grain=Y)
    for hz in (0.12, 0.82):
        b.lathe(lc - Y * 0.47 + Y * hz, [(0.335, 0), (0.335, 0.06)], "iron", sides=10, axis=Y, cap=False)
    for y in (-0.3, 0.3):
        b.aabox((0.25, y - 0.06, 0), (0.85, y + 0.06, 0.08), "timber", skip=("-z",), grain=X)
    return finish(b, "br2"), {}


@asset
def prop_crate_01():
    b = bld.Builder(321)
    crate(b, (0, 0, 0), 0.75)
    return finish(b, "cr"), {}


@asset
def prop_crate_02():
    """Штабель: два ящика внизу, один сверху повёрнут."""
    b = bld.Builder(322)
    crate(b, (-0.38, 0, 0), 0.7, 0.05)
    crate(b, (0.38, 0.02, 0), 0.7, -0.04)
    crate(b, (0.05, 0.0, 0.7), 0.6, 0.35, braces=False)
    return finish(b, "cr2"), {}


@asset
def prop_sack_01():
    """Куча мешков (ткань — tint)."""
    b = bld.Builder(331)
    rng = random.Random(331)
    for (x, y, z, s, t) in ((-0.3, 0, 0, 0.62, 0.1), (0.3, 0.05, 0, 0.6, -0.15), (0.0, -0.32, 0, 0.55, 0.3),
                            (0.0, 0.1, 0.42, 0.55, -0.6)):
        sack(b, (x, y, z), s, t, rng)
    return finish(b, "sk"), {}


@asset
def prop_cart_01():
    b = bld.Builder(341)
    zb = 0.75
    b.aabox((-1.0, -0.6, zb), (1.0, 0.6, zb + 0.08), "planks", grain=X)
    for sy in (-1, 1):
        b.aabox((-1.0, sy * 0.6 - 0.04, zb + 0.08), (1.0, sy * 0.6 + 0.04, zb + 0.45), "planks", grain=X)
        for x in (-0.95, -0.3, 0.35, 0.95):
            b.aabox((x - 0.05, sy * 0.6 - 0.07, zb - 0.05), (x + 0.05, sy * 0.6 + 0.07, zb + 0.5), "timber", grain=Z)
    b.aabox((-1.04, -0.6, zb + 0.08), (-0.96, 0.6, zb + 0.4), "planks", grain=Y)
    b.aabox((0.96, -0.6, zb + 0.08), (1.04, 0.6, zb + 0.3), "planks", grain=Y)
    b.aabox((-0.06, -0.85, 0.5), (0.06, 0.85, 0.62), "timber", grain=Y)           # ось
    for sy in (-1, 1):
        wheel(b, (0, sy * 0.78, 0.6), Y, R=0.6)
        b.log(Vector((0.9, sy * 0.35, zb - 0.02)), Vector((2.6, sy * 0.3, 0.38)), 0.045, sides=5, key="timber")
    b.log(Vector((2.45, -0.32, 0.4)), Vector((2.45, 0.32, 0.4)), 0.03, sides=4, key="timber")
    # груз: мешок и бочонок
    sack(b, (-0.45, 0.1, zb + 0.08), 0.5, 0.2, random.Random(1))
    barrel(b, (0.35, -0.15, zb + 0.08), h=0.6, r=0.22, sides=10)
    return finish(b, "ct"), {}


@asset
def prop_well_01():
    b = bld.Builder(351)
    ro, ri = 0.95, 0.68
    b.lathe(Vector((0, 0, -0.2)), [(ro, 0), (ro, 0.95), (ro + 0.07, 0.95), (ro + 0.07, 1.06), (ri - 0.05, 1.06),
                                   (ri - 0.05, 0.95), (ri, 0.95), (ri, 0.4)], "masonry", sides=14, cap=False)
    b.lathe(Vector((0, 0, 0.18)), [(ri, 0)], "window", sides=14, cap=True)          # тёмная вода
    for sx in (-1, 1):
        b.aabox((sx * (ro - 0.05) - 0.08, -0.08, 0.6), (sx * (ro - 0.05) + 0.08, 0.08, 2.45), "timber", grain=Z)
    b.log(Vector((-ro - 0.1, 0, 1.75)), Vector((ro + 0.1, 0, 1.75)), 0.09, sides=8, key="log")
    b.log(Vector((ro + 0.1, 0, 1.75)), Vector((ro + 0.1, -0.3, 1.75)), 0.025, key="iron", sides=4)
    b.log(Vector((ro + 0.1, -0.3, 1.75)), Vector((ro + 0.1, -0.3, 1.45)), 0.025, key="iron", sides=4)
    b.log(Vector((0.15, 0, 1.68)), Vector((0.15, 0, 1.1)), 0.012, key="cloth", sides=4)
    bucket_c = Vector((0.15, 0, 0.82))
    b.lathe(bucket_c, [(0.14, 0), (0.17, 0.28), (0.15, 0.28), (0.12, 0.05)], "planks", sides=10, cap=True,
            cap_key="window")
    b.lathe(bucket_c, [(0.175, 0.22), (0.175, 0.26)], "iron", sides=10, cap=False)
    for sgn in (-1, 1):
        b.roof_grid(Vector((-ro - 0.35, sgn * 0.9, 2.15)), Vector((2 * ro + 0.7, 0, 0)), Vector((0, -sgn * 0.9, 0.75)),
                    0.08, "planks", sag=0.04, step=0.6, nv=2)
    b.aabox((-ro - 0.25, -0.08, 2.38), (ro + 0.25, 0.08, 2.5), "timber", grain=X)
    return finish(b, "wl"), {}


def arrow_board(b, base, d, length, h=0.2, th=0.04):
    base, d = Vector(base), Vector(d).normalized()
    n = d.cross(Z)
    pts = [Vector((0, -h / 2)), Vector((length - h * 0.6, -h / 2)), Vector((length, 0)),
           Vector((length - h * 0.6, h / 2)), Vector((0, h / 2))]
    front = [base + d * p.x + Z * p.y + n * th / 2 for p in pts]
    back = [base + d * p.x + Z * p.y - n * th / 2 for p in pts]
    b.poly_dir(front, "planks", n, grain=d)
    b.poly_dir(back, "planks", -n, grain=d)
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        mid = (front[i] + front[j]) * 0.5 - (base + d * (length / 2))
        b.poly_dir([front[i], front[j], back[j], back[i]], "planks", mid - n * mid.dot(n), grain=d)


@asset
def prop_signpost_01():
    b = bld.Builder(361)
    b.log(Vector((0, 0, -0.2)), Vector((0, 0, 2.5)), 0.07, sides=7, key="timber", cap=False)
    b.pyramid((0, 0), 0.12, 0.12, 2.5, 0.16, "planks", th=0.04)
    for z, ang, L in ((2.15, 20, 0.95), (1.85, 160, 0.85), (1.55, 75, 0.8)):
        d = Vector((math.cos(math.radians(ang)), math.sin(math.radians(ang)), 0))
        arrow_board(b, Vector((0, 0, z)) + d * 0.05, d, L)
    for k in range(5):   # камни у основания
        t = 2 * math.pi * k / 5
        p = Vector((math.cos(t) * 0.22, math.sin(t) * 0.22, 0))
        b.aabox(p - Vector((0.09, 0.08, 0)), p + Vector((0.09, 0.08, 0.12)), "masonry", skip=("-z",))
    return finish(b, "sp"), {}


@asset
def prop_bench_01():
    b = bld.Builder(371)
    L = 1.7
    for x in (-L / 2 + 0.2, L / 2 - 0.2):
        for y in (-0.15, 0.12):
            b.beam(Vector((x, y, 0)), Vector((x + (0.04 if x > 0 else -0.04), y, 0.45)), 0.08, 0.08, Y, "timber")
        b.aabox((x - 0.05, -0.2, 0.36), (x + 0.05, 0.2, 0.44), "timber", grain=Y)
        b.beam(Vector((x, 0.2, 0.44)), Vector((x, 0.27, 0.95)), 0.07, 0.06, X, "timber")
    for y in (-0.12, 0.06):
        b.aabox((-L / 2, y - 0.08, 0.44), (L / 2, y + 0.08, 0.5), "planks", grain=X)
    for z in (0.68, 0.86):
        b.beam(Vector((-L / 2, 0.21 + (z - 0.44) * 0.13, z)), Vector((L / 2, 0.21 + (z - 0.44) * 0.13, z)), 0.12, 0.035,
               Y, "planks")
    return finish(b, "bn"), {}


@asset
def prop_campfire_01():
    b = bld.Builder(381)
    rng = random.Random(381)
    for k in range(7):   # шалаш из поленьев
        t = 2 * math.pi * k / 7 + rng.uniform(-0.15, 0.15)
        p = Vector((math.cos(t) * 0.42, math.sin(t) * 0.42, 0.02))
        b.log(p, Vector((math.cos(t) * 0.06, math.sin(t) * 0.06, 0.62)), 0.05, sides=6, key="log", tip_key="timber")
    for t in (0.3, 2.0):
        p = Vector((math.cos(t), math.sin(t), 0)) * 0.8
        b.log(p + Vector((0, 0, 0.07)), p + Vector((-math.sin(t), math.cos(t), 0)) * 0.6 + Vector((0, 0, 0.07)),
              0.07, sides=6, key="log")
    b.lathe(Vector((0, 0, 0)), [(0.38, 0.0), (0.3, 0.05), (0.0, 0.08)], "glow", sides=8, cap=False)  # угли
    flame_core(b, (0, 0, 0.04), 0.22, 0.55)
    obj = finish(b, "cf")
    # каменное кольцо — гранёные камни с triplanar (как валуны)
    mat = rock.stone_material("prop_stone")
    objs = [obj]
    for k in range(9):
        t = 2 * math.pi * k / 9 + rng.uniform(-0.1, 0.1)
        s = rng.uniform(0.18, 0.26)
        bm = rock.chunk_bmesh(rng, (s, s * 0.85, s * 0.7), planes=6, flat_top=0.45, subdiv=1, bottom=-0.4)
        objs.append(rock.bm_to_object(bm, f"cf_stone_{k}", mat, location=(math.cos(t) * 0.68, math.sin(t) * 0.68, 0),
                                      rot_z=rng.uniform(0, math.pi)))
    return objs, {}


@asset
def prop_boat_01():
    """Гребная лодка 4 м: корпус из досок по шпангоутам, банки, вёсла."""
    b = bld.Builder(391)
    secs = [(-1.9, 0.5), (-1.4, 0.68), (-0.7, 0.78), (0.0, 0.78), (0.7, 0.7), (1.3, 0.5), (1.72, 0.24), (1.98, 0.0)]

    def gun(x):
        return 0.58 + 0.16 * (x / 2) ** 2

    def prof(x, w, inner=False):
        g = gun(x)
        d = 0.05 if inner else 0.0
        pts = [(max(w - d, 0), g), (max(w * 0.86 - d, 0), 0.26 + d), (max(w * 0.45 - d, 0), 0.06 + d), (0, 0.0 + d)]
        full = pts + [(-y, z) for y, z in reversed(pts[:-1])]
        return [Vector((x, y, z)) for y, z in full]

    outer = [prof(x, w) for x, w in secs]
    inner = [prof(x, w, True) for x, w in secs]
    for i in range(len(secs) - 1):
        for j in range(len(outer[0]) - 1):
            a, c = outer[i][j], outer[i][j + 1]
            mid = (a + c + outer[i + 1][j]) / 3
            b.poly_dir([a, c, outer[i + 1][j + 1], outer[i + 1][j]], "planks", mid - Vector((mid.x, 0, 0.45)),
                       grain=X)
            a, c = inner[i][j], inner[i][j + 1]
            mid = (a + c + inner[i + 1][j]) / 3
            b.poly_dir([a, c, inner[i + 1][j + 1], inner[i + 1][j]], "planks", Vector((0, 0, 0.6)) - (mid - Vector((mid.x, 0, 0))),
                       grain=X)
        for j in (0, len(outer[0]) - 1):   # планширь
            b.poly_dir([outer[i][j], outer[i + 1][j], inner[i + 1][j], inner[i][j]], "timber", Z, grain=X)
    # транец
    b.poly_dir(outer[0], "planks", -X, grain=Y)
    for x in (-0.9, 0.3, 1.1):        # банки
        w = 0.74 if x < 1 else 0.55
        b.aabox((x - 0.12, -w + 0.06, 0.4), (x + 0.12, w - 0.06, 0.45), "planks", grain=Y)
    for sy in (-1, 1):                 # вёсла внутри
        b.log(Vector((-1.4, sy * 0.3, 0.42)), Vector((1.2, sy * 0.38, 0.5)), 0.025, sides=5, key="timber")
        b.box(Vector((1.2, sy * 0.38 - 0.08, 0.49)), Vector((0.55, 0.03, 0.02)), Vector((0, 0.16, 0)),
              Vector((0, 0, 0.02)), "timber", grain=X)
    return finish(b, "bt"), {}


# --- итерация 3: знамёна и свечи (замена banner_red и candle_lit KayKit) -------------

def cloth(b, tl, right, down, n, nx=5, ny=7, wave=0.05, tail=0.25, shape="swallow"):
    """Полотнище: сетка nx × ny от верхнего левого угла tl, волна по нормали n растёт к низу.
    shape: swallow — «ласточкин хвост» (вырез посередине), point — острый низ. Обе стороны."""
    tl, right, down, n = Vector(tl), Vector(right), Vector(down), Vector(n).normalized()

    def p(i, j):
        u, v = i / nx, j / ny
        k = abs(2 * u - 1)
        vmax = 1 - tail * (1 - k) if shape == "swallow" else 1 - tail * k
        vv = v * vmax
        return tl + right * u + down * vv + n * wave * math.sin(math.pi * (2 * u + vv * 1.3)) * vv

    for i in range(nx):
        for j in range(ny):
            q = [p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j + 1)]
            b.poly_dir(q, "banner", n, grain=down)
            b.poly_dir([v - n * 0.006 for v in q], "banner", -n, grain=down)


@asset
def prop_banner_01():
    """Знамя на шесте 3.4 м: перекладина, полотнище 0.9 × 1.7 м с «ласточкиным хвостом», упоры у земли."""
    b = bld.Builder(311)
    b.log(Vector((0, 0, -0.2)), Vector((0, 0, 3.3)), 0.055, sides=7, key="timber")
    b.lathe(Vector((0, 0, 3.3)), [(0.06, 0), (0.07, 0.05), (0.0, 0.28)], "iron", sides=6, cap=False)   # навершие
    b.log(Vector((-0.52, -0.15, 3.02)), Vector((0.52, -0.15, 3.02)), 0.03, sides=5, key="timber")
    b.log(Vector((0, 0, 3.02)), Vector((0, -0.17, 3.02)), 0.025, sides=4, key="iron")       # крепление к шесту
    for sx in (-1, 1):
        b.lathe(Vector((sx * 0.52, -0.15, 3.02)), [(0.04, 0), (0.0, 0.08)], "iron", sides=5, axis=Vector((sx, 0, 0)),
                cap=False)
    for k in range(3):
        t = 2 * math.pi * k / 3 + 0.5
        b.log(Vector((math.cos(t) * 0.42, math.sin(t) * 0.42, -0.05)), Vector((0, 0, 0.5)), 0.03, sides=5,
              key="timber")
    cloth(b, (-0.46, -0.15, 3.0), (0.92, 0, 0), (0, 0, -1.7), -Y, wave=0.06, tail=0.22, shape="swallow")
    return finish(b, "bn1"), {}


@asset
def prop_banner_02():
    """Настенное знамя: железная штанга на двух крюках, полотнище 0.76 × 1.4 м с острым низом.
    Стена — плоскость y = 0, знамя в −Y (как настенный факел)."""
    b = bld.Builder(312)
    for sx in (-1, 1):
        b.aabox((sx * 0.36 - 0.04, 0.0, 2.62), (sx * 0.36 + 0.04, 0.02, 2.78), "iron", grain=Z)
        b.log(Vector((sx * 0.36, 0.01, 2.7)), Vector((sx * 0.36, -0.13, 2.7)), 0.012, key="iron", sides=4)
    b.log(Vector((-0.45, -0.13, 2.7)), Vector((0.45, -0.13, 2.7)), 0.016, key="iron", sides=5)
    cloth(b, (-0.38, -0.14, 2.68), (0.76, 0, 0), (0, 0, -1.4), -Y, ny=9, wave=0.03, tail=0.22, shape="point")
    return finish(b, "bn2"), {}


def candle(b, c, r, h, rng, flame=True):
    """Свеча: ствол с наплывами у основания, лужица воска, фитиль и ядро пламени."""
    c = Vector(c)
    b.lathe(c, [(r * 1.9, 0), (r * 1.6, 0.006), (r * 1.15, 0.015)], "wax", sides=7, cap=False)     # лужица
    b.lathe(c, [(r * 1.15, 0.0), (r * 1.08, h * 0.25), (r, h * 0.6), (r * 1.03, h * 0.92), (r * 0.8, h)],
            "wax", sides=7, cap=True, phase=rng.random())
    if flame:
        b.log(c + Z * h, c + Z * (h + 0.025), 0.004, key="iron", sides=3, cap=False)
        flame_core(b, c + Z * (h + 0.02), r * 0.55, 0.075)


@asset
def prop_candles_01():
    """Свечи на плоском камне: 6 разной высоты, наплывы воска стекают на камень (кладбище, склеп)."""
    b = bld.Builder(313)
    rng = random.Random(313)
    b.aabox((-0.36, -0.26, -0.04), (0.36, 0.26, 0.1), "masonry", skip=("-z",))
    b.aabox((-0.3, -0.2, 0.1), (0.3, 0.2, 0.14), "masonry", skip=("-z",))
    spots = [(-0.18, -0.06), (-0.04, 0.08), (0.12, -0.08), (0.2, 0.09), (-0.2, 0.11), (0.03, -0.12)]
    for k, (x, y) in enumerate(spots):
        candle(b, (x, y, 0.14), rng.uniform(0.026, 0.04), rng.uniform(0.08, 0.3), rng, flame=k != 4)
    for k in range(4):   # потёки воска по краю камня
        x = rng.uniform(-0.28, 0.28)
        b.aabox((x - 0.02, -0.27, 0.0), (x + 0.02, -0.255, 0.14), "wax", skip=("-z", "+y"))
    return finish(b, "cd1"), {}


@asset
def prop_candles_02():
    """Железный канделябр 1.5 м на трёх ножках, три рожка со свечами и чашками для воска (часовня, архив)."""
    b = bld.Builder(314)
    rng = random.Random(314)
    for k in range(3):
        t = 2 * math.pi * k / 3
        b.log(Vector((math.cos(t) * 0.32, math.sin(t) * 0.32, 0.0)), Vector((0, 0, 0.32)), 0.02, sides=4, key="iron")
    b.lathe(Vector((0, 0, 0.28)), [(0.045, 0), (0.03, 0.3), (0.05, 0.36), (0.028, 0.42), (0.025, 1.12),
                                   (0.05, 1.18), (0.03, 1.22)], "iron", sides=7, cap=False)
    tops = [Vector((0, 0, 1.5))]
    for k in range(2):
        sx = -1 if k else 1
        a, m, e = Vector((0, 0, 1.2)), Vector((sx * 0.24, 0, 1.18)), Vector((sx * 0.3, 0, 1.36))
        b.log(a, m, 0.014, key="iron", sides=4)
        b.log(m, e, 0.014, key="iron", sides=4)
        tops.append(e)
    b.log(Vector((0, 0, 1.22)), tops[0], 0.016, key="iron", sides=4)
    for t in tops:
        b.lathe(t, [(0.02, -0.02), (0.08, 0.0), (0.085, 0.025)], "iron", sides=8, cap=False)   # чашка
        candle(b, t + Z * 0.005, 0.03, rng.uniform(0.16, 0.24), rng)
    return finish(b, "cd2"), {}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, fn in ASSETS.items():
        if only and name not in only:
            continue
        obj, kw = fn()
        export.export_asset(obj if isinstance(obj, list) else [obj], name, "prop", **kw)


main()
