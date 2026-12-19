"""Добыча чёрной жижи (лор): вышка, качалка, хранилище. Средневековая «нефтянка» из бруса и железа.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/props_oil.py [-- имя ...]

prop_oil_rig_01  буровая вышка ~6.6 м: четыре наклонные стойки на каменных опорах, раскосы, площадка,
                 лестница, шкив с канатом и ведром, обсадная труба в колодце; лужа жижи у устья
prop_oil_rig_02  насос-качалка 5 м: рама на полозьях, стойка-«козлы», балансир с «головой», кривошип
                 с противовесами и шатунами, устье с тройником, труба в сторону хранилища
prop_oil_rig_03  хранилище: бочарный бак с крышкой и кранами, бочки, труба на козлах, натёки и лужи
Материалы — наборы raw/tex через lib/bld.py; жижа — пресет ooze (почти чёрная, мокрый блеск),
в устье — слабое свечение ooze_violet (glow_ooze). COLOR_0: брус темнее у земли, пятна копоти/жижи.
Pivot — центр основания.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector, noise

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import bld  # noqa: E402
import export  # noqa: E402

Z = Vector((0, 0, 1))
X = Vector((1, 0, 0))
Y = Vector((0, 1, 0))
ASSETS = {}
DIRTY = {"timber", "planks", "masonry", "iron", "log"}


def asset(fn):
    ASSETS[fn.__name__] = fn
    return fn


def _smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def oil_shade(seed):
    """Множитель COLOR_0: брус и камень темнее у земли (грязь, AO) и с натёками жижи — тёмные
    пятна по шуму, гуще внизу. Жижа и свечение не трогаются."""
    def f(p, key, n=None):
        if key not in DIRTY:
            return (1.0, 1.0, 1.0)
        k = 0.66 + 0.34 * _smooth(p.z / 1.4)
        nz = noise.noise(Vector((p.x * 1.3 + seed, p.y * 1.3, p.z * 0.35)))
        stain = _smooth((nz + 0.1) * 2.5) * (1 - _smooth(p.z / 3.5)) * 0.3
        k *= 1 - stain
        return (k, k, k)
    return f


def finish(b, name, seed):
    return b.build(name, shade=oil_shade(seed))


def puddle(b, c, r, rng, n=14, z=0.015):
    """Лужа жижи: неровный многоугольник на земле."""
    c = Vector(c)
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        rr = r * rng.uniform(0.65, 1.15)
        pts.append(c + Vector((math.cos(t) * rr, math.sin(t) * rr, z)))
    b.poly_dir(pts, "ooze", Z)


def barrel(b, c, h=0.95, r=0.34, sides=10, tilt=None):
    c = Vector(c)
    ax = tilt or Z
    prof = [(r * 0.84, 0.0), (r * 0.96, h * 0.22), (r, h * 0.5), (r * 0.96, h * 0.78), (r * 0.84, h),
            (r * 0.78, h), (r * 0.78, h - 0.04)]
    b.lathe(c, prof, "planks", sides=sides, axis=ax, cap=True, cap_key="planks")
    for hz in (0.12, 0.88):
        rr = r * 0.9 + 0.012
        b.lathe(c + ax * (hz * h - 0.03), [(rr, 0), (rr, 0.06)], "iron", sides=sides, axis=ax, cap=False)


def lerp(a, b, t):
    return a + (b - a) * t


@asset
def prop_oil_rig_01():
    b = bld.Builder(601)
    rng = random.Random(601)
    H, B0, T0 = 6.2, 1.25, 0.38          # высота короны, полуширина основания и верха
    feet = [Vector((sx * B0, sy * B0, 0.34)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    tops = [Vector((sx * T0, sy * T0, H)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for f in feet:                      # каменные опоры
        b.aabox(f + Vector((-0.28, -0.28, -0.34)), f + Vector((0.28, 0.28, 0.0)), "masonry", skip=("-z",))
    for f, t in zip(feet, tops):        # стойки
        b.log(f, t, 0.11, key="timber", sides=4, phase=math.pi / 4)

    def leg(i, z):
        f, t = feet[i], tops[i]
        return lerp(f, t, (z - f.z) / (t.z - f.z))

    levels = [0.9, 2.95, 4.75, H - 0.05]
    for i in range(4):                  # обвязка и раскосы по граням
        j = (i + 1) % 4
        for z in levels[1:]:
            b.log(leg(i, z), leg(j, z), 0.06, key="timber", sides=4, phase=math.pi / 4)
        for z0, z1 in zip(levels[:-1], levels[1:-1] + [levels[-1]]):
            if z1 - z0 < 0.5:
                continue
            b.log(leg(i, z0), leg(j, z1), 0.045, key="timber", sides=4, phase=math.pi / 4)
            b.log(leg(j, z0), leg(i, z1), 0.045, key="timber", sides=4, phase=math.pi / 4)
    # площадка на 3 м (с вырезом не возимся: труба проходит сквозь доски в центре)
    zp = levels[1]
    w = leg(1, zp).x + 0.18
    b.aabox((-w, -w, zp + 0.06), (w, w, zp + 0.14), "planks", grain=X)
    for sx in (-1, 1):                  # перила с двух сторон
        b.log(Vector((sx * w, -w, zp + 0.14)), Vector((sx * w, -w, zp + 1.0)), 0.035, key="timber", sides=4)
        b.log(Vector((sx * w, w, zp + 0.14)), Vector((sx * w, w, zp + 1.0)), 0.035, key="timber", sides=4)
        b.log(Vector((sx * w, -w, zp + 0.95)), Vector((sx * w, w, zp + 0.95)), 0.03, key="timber", sides=4)
    # лестница на грани −Y
    la, lb = Vector((-0.28, -B0 - 0.25, 0.0)), Vector((-0.28, -w - 0.02, zp + 0.1))
    for dx in (0.0, 0.5):
        b.log(la + X * dx, lb + X * dx, 0.035, key="timber", sides=4)
    for k in range(1, 8):
        p = lerp(la, lb, k / 8)
        b.log(p, p + X * 0.5, 0.022, key="timber", sides=4)
    # корона и шкив
    b.aabox((-T0 - 0.12, -T0 - 0.12, H), (T0 + 0.12, T0 + 0.12, H + 0.16), "timber", grain=X)
    pc = Vector((0, 0, H + 0.5))
    for sx in (-1, 1):
        b.aabox(pc + Vector((sx * 0.14 - 0.04, -0.06, -0.5)), pc + Vector((sx * 0.14 + 0.04, 0.06, 0.12)), "timber")
    b.lathe(pc - X * 0.07, [(0.34, 0), (0.34, 0.14)], "planks", sides=10, axis=X, cap=True)
    b.lathe(pc - X * 0.09, [(0.05, 0), (0.05, 0.18)], "iron", sides=6, axis=X, cap=False)
    # канат и ведро
    b.log(pc + Vector((0, 0.34, 0)), Vector((0, 0.34, 1.65)), 0.02, key="timber", sides=3)
    barrel(b, (0, 0.34, 1.05), h=0.55, r=0.2, sides=8)
    b.log(pc + Vector((0, -0.34, 0)), Vector((0, -0.34, zp + 0.9)), 0.02, key="timber", sides=3)
    # устье: каменный оголовок, обсадная труба, жижа и свечение внутри
    b.lathe(Vector((0, 0, 0)), [(0.62, 0.0), (0.6, 0.42), (0.44, 0.46), (0.42, 0.38)], "masonry", sides=10, cap=False)
    b.lathe(Vector((0, 0, 0.36)), [(0.42, 0.0), (0.0, 0.0)], "ooze", sides=10, cap=False)
    b.lathe(Vector((0, 0, 0.37)), [(0.2, 0.0), (0.0, 0.0)], "glow_ooze", sides=8, cap=False)
    b.lathe(Vector((0, 0, 0.3)), [(0.1, 0.0), (0.1, 2.75), (0.14, 2.8), (0.14, 2.95)], "iron", sides=8, cap=True)
    puddle(b, (0.35, -0.25, 0), 1.05, rng)
    puddle(b, (-1.15, 0.9, 0), 0.4, rng, n=9)
    return finish(b, "or1", 1.3), {}


@asset
def prop_oil_rig_02():
    b = bld.Builder(602)
    rng = random.Random(602)
    for sy in (-0.55, 0.55):            # полозья
        b.aabox((-2.6, sy - 0.12, 0.0), (2.0, sy + 0.12, 0.22), "timber", skip=("-z",), grain=X)
    for x in (-2.3, -0.9, 0.6, 1.7):    # поперечины
        b.aabox((x - 0.1, -0.7, 0.22), (x + 0.1, 0.7, 0.34), "timber", grain=Y)
    # стойка-«козлы» под ось балансира
    piv = Vector((0.15, 0, 2.75))
    for sx in (-1, 1):
        for sy in (-1, 1):
            b.log(Vector((piv.x + sx * 0.75, sy * 0.55, 0.22)), piv + Vector((sx * 0.08, sy * 0.16, -0.1)), 0.075,
                  key="timber", sides=4, phase=math.pi / 4)
        b.log(Vector((piv.x + sx * 0.5, -0.5, 1.1)), Vector((piv.x + sx * 0.5, 0.5, 1.1)), 0.05, key="timber", sides=4)
    b.lathe(piv - Y * 0.24, [(0.09, 0), (0.09, 0.48)], "iron", sides=8, axis=Y, cap=True)
    # балансир и «голова»
    z0 = piv.z + 0.02
    b.aabox((-1.75, -0.14, z0), (2.05, 0.14, z0 + 0.32), "timber", grain=X)
    hx, hr = 2.05, 0.95                 # дуга головы: центр на оси, радиус до троса
    arc = [Vector((hx + math.sin(t) * hr * 0.42 - 0.05, 0, z0 + 0.16 + math.cos(t) * hr)) for t in
           [math.radians(a) for a in range(-80, 101, 20)]]
    inner = Vector((hx - 0.1, 0, z0 + 0.16))
    for sy in (-0.16, 0.16):
        pts = [inner + Y * sy] + [a + Y * sy for a in arc]
        b.poly_dir(pts, "planks", Y * sy, grain=Z)
    for a, c in zip(arc, arc[1:]):
        b.poly_dir([a - Y * 0.16, c - Y * 0.16, c + Y * 0.16, a + Y * 0.16], "iron",
                   ((a + c) / 2 - inner), grain=Y)
    # подвеска, полированный шток, устье с тройником и задвижкой
    rod_x = arc[-2].x + 0.02
    b.log(Vector((rod_x, 0, arc[-2].z)), Vector((rod_x, 0, 1.0)), 0.018, key="iron", sides=4)
    b.aabox((rod_x - 0.14, -0.05, 1.0), (rod_x + 0.14, 0.05, 1.08), "iron")
    b.log(Vector((rod_x, 0, 1.0)), Vector((rod_x, 0, 0.5)), 0.03, key="iron", sides=6)
    b.lathe(Vector((rod_x, 0, 0)), [(0.48, 0.0), (0.46, 0.3), (0.3, 0.32)], "masonry", sides=10, cap=False)
    b.lathe(Vector((rod_x, 0, 0.3)), [(0.3, 0.0), (0.0, 0.0)], "ooze", sides=10, cap=False)
    b.lathe(Vector((rod_x, 0, 0.3)), [(0.12, 0.0), (0.12, 0.3), (0.16, 0.32), (0.16, 0.42), (0.1, 0.44)], "iron",
            sides=8, cap=True)
    b.log(Vector((rod_x, 0, 0.5)), Vector((rod_x, -1.6, 0.5)), 0.07, key="iron", sides=6)       # отвод
    b.log(Vector((rod_x, -1.6, 0.5)), Vector((rod_x, -1.6, 0.1)), 0.07, key="iron", sides=6)
    b.log(Vector((rod_x, -1.6, 0.1)), Vector((rod_x - 2.6, -1.6, 0.1)), 0.07, key="iron", sides=6)
    b.lathe(Vector((rod_x, -0.75, 0.5)), [(0.12, -0.08), (0.12, 0.08)], "iron", sides=6, axis=Y, cap=False)
    # кривошип с противовесами и шатунами
    cr = Vector((-2.0, 0, 0.95))
    b.aabox((cr.x - 0.35, -0.3, 0.34), (cr.x + 0.35, 0.3, cr.z - 0.05), "planks", grain=X)    # редуктор
    for sy in (-0.42, 0.42):
        b.lathe(cr + Vector((0, sy - 0.04, 0)), [(0.55, 0), (0.55, 0.08)], "iron", sides=10, axis=Y, cap=True)
        b.box(cr + Vector((-0.75, sy - 0.07, -0.28)), Vector((0.5, 0, 0)), Vector((0, 0.14, 0)), Vector((0, 0, 0.56)),
              "iron")                                                                                # противовес
        pin = cr + Vector((0.42, sy, 0.22))
        b.log(pin, Vector((-1.68, sy * 0.45, z0)), 0.04, key="iron", sides=4)                       # шатун
    b.log(cr - Y * 0.5, cr + Y * 0.5, 0.06, key="iron", sides=6)
    b.aabox((-1.85, -0.3, z0 - 0.08), (-1.6, 0.3, z0), "iron", grain=Y)                            # траверса
    puddle(b, (rod_x + 0.1, 0.2, 0), 0.8, rng)
    puddle(b, (rod_x - 0.6, -1.2, 0), 0.35, rng, n=9)
    return finish(b, "or2", 2.1), {}


@asset
def prop_oil_rig_03():
    b = bld.Builder(603)
    rng = random.Random(603)
    # бочарный бак на каменном цоколе
    tc = Vector((0.0, 0.4, 0.0))
    b.lathe(tc, [(1.25, 0.0), (1.25, 0.3), (1.12, 0.32)], "masonry", sides=14, cap=False)
    R, Ht = 1.05, 2.1
    b.lathe(tc + Z * 0.3, [(R, 0.0), (R * 1.03, Ht * 0.5), (R, Ht), (R * 0.4, Ht + 0.45), (0.12, Ht + 0.55)],
            "planks", sides=14, cap=True, cap_key="planks")
    for hz in (0.15, 0.5, 0.85):
        rr = R * (1.03 if hz == 0.5 else 1.01) + 0.015
        b.lathe(tc + Z * (0.3 + hz * Ht - 0.04), [(rr, 0), (rr, 0.08)], "iron", sides=14, cap=False)
    # кран и натёк
    sp = tc + Vector((0, -R - 0.02, 0.62))
    b.log(sp, sp - Y * 0.3, 0.05, key="iron", sides=6)
    b.log(sp - Y * 0.28, sp - Y * 0.28 - Z * 0.14, 0.04, key="iron", sides=6)
    puddle(b, sp - Y * 0.45 - Z * sp.z, 0.55, rng, n=11)
    b.poly_dir([sp + Vector((-0.08, -0.005, -0.02)), sp + Vector((0.08, -0.005, -0.02)),
                sp + Vector((0.05, -0.005, -0.32)), sp + Vector((-0.03, -0.005, -0.36))], "ooze", -Y)
    # труба от качалки: на козлах к баку
    for x in (2.2, 3.4):
        for sy in (-1, 1):
            b.log(Vector((x, 0.4 + sy * 0.25, 0.0)), Vector((x, 0.4, 0.75)), 0.04, key="timber", sides=4)
    b.log(Vector((4.2, 0.4, 0.75)), Vector((R + 0.05, 0.4, 0.75)), 0.08, key="iron", sides=6)
    b.lathe(Vector((R + 0.02, 0.4, 0.75)), [(0.14, 0.0), (0.14, 0.1)], "iron", sides=8, axis=X, cap=False)
    # бочки: стоящие, лежащая, одна опрокинута в лужу
    for (x, y) in ((-1.7, -0.6), (-2.35, -0.25), (-1.95, 0.35)):
        barrel(b, (x, y, 0), sides=10)
    barrel(b, (-1.5, -1.55, 0.34), tilt=Vector((0.92, 0.39, 0)).normalized(), sides=10)
    puddle(b, (-0.6, -1.45, 0), 0.6, rng, n=10)
    # ящик с ковшами/воронкой
    b.aabox((1.3, -1.25, 0.0), (1.95, -0.6, 0.55), "planks", skip=("-z",), grain=X)
    b.lathe(Vector((1.62, -0.92, 0.55)), [(0.03, 0.0), (0.2, 0.3)], "iron", sides=8, cap=False)
    return finish(b, "or3", 3.7), {}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, fn in ASSETS.items():
        if only and name not in only:
            continue
        obj, kw = fn()
        export.export_asset(obj if isinstance(obj, list) else [obj], name, "prop", **kw)


main()
