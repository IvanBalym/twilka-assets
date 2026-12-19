"""Мотив смолы (итерация 3б, шаг Б2; docs/BIOMES.md, «Минимум 1»): трубы, вышки, смоляные карманы,
фонари на могилы, штабель бочек, кран-журавль, вагонетка и рельсы. Рефы: docs/refs/biomes/tarwell_*.jpg,
shelves_*.jpg, pitchwood_*.jpg, sumpmire_*.jpg.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/props_tar.py [-- имя ...]

Трубы — модули шага мира 3.5 м (pivot = центр клетки на земле, ось трубы вдоль X на высоте PIPE_Z):
  prop_pipe_straight_01  прямая x −1.75…+1.75, на двух деревянных подкладках; полуфланцы на концах
  prop_pipe_elbow_01     колено: вход с −X, выход в +Y (x = 0) через дугу R = 0.6 м
  prop_pipe_tee_01       тройник: прямая по X + отвод в +Y
  prop_pipe_valve_01     прямая с задвижкой и штурвалом посередине
  prop_pipe_burst_01     прорыв: рваные концы, смола хлещет на землю и разливается
  prop_pipe_support_01   опора-ложемент с хомутом и камнем: ставится под стык модулей (x = ±1.75)
Вышки (от prop_oil_rig_01):
  prop_derrick_01        целая: ворот с барабаном и рукоятью, бадья на канате, фонари на стойках, бочки
  prop_derrick_broken_01 сломанная: низ стоит, верх рухнул рядом, ржавый котёл у устья (Pitchwood)
  prop_derrick_sunk_01   утонувшая по пояс в болоте: накренена, pivot на уровне воды (Sumpmire)
Смола и прочее:
  prop_seep_pocket_S_01, _L_01  смоляной карман: чёрная гладь с пузырями, корка-кромка, фиолетовый отлив
  prop_grave_lantern_01  фонарь на столбике у могилы (Lantern Hill), свет fire_orange
  prop_barrel_stack_01   штабель бочек смолы на лагах с потёком
  prop_crane_01          деревянный кран-журавль с воротом и ящиком на канате (Shelves, Wharf)
  prop_minecart_01       вагонетка с двумя бочками; колёса на высоте головки рельса RAIL_TOP
  prop_rail_straight_01  рельсы x −1.75…+1.75 (колея RAIL_GAUGE), pivot — центр клетки
  prop_rail_curve_01     поворот 90°: вход с −X в (−1.75, 0), выход в +Y в (3.5, 5.25), R = 5.25 м
Материалы — наборы raw/tex через lib/bld.py; смола — пресет ooze, отлив на глади — glow_ooze_dim (слабый), в устье — glow_ooze, корка кармана — tar_crust.
COLOR_0: брус и камень темнее у земли и в пятнах смолы, железо труб — в саже.
"""
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector, noise

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import bld  # noqa: E402
import export  # noqa: E402

Z = Vector((0, 0, 1))
X = Vector((1, 0, 0))
Y = Vector((0, 1, 0))
ASSETS = {}
CELL = 3.5
PIPE_R, PIPE_Z = 0.17, 0.43
RAIL_GAUGE, RAIL_TOP = 0.62, 0.16
DIRTY = {"timber", "planks", "masonry", "log", "iron", "crust"}


def asset(fn):
    ASSETS[fn.__name__] = fn
    return fn


def _smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def tar_shade(seed, soot=0.72, z0=0.0):
    """COLOR_0: темнее у земли (грязь, AO), пятна смолы по шуму гуще внизу; железо — в саже (soot)."""
    def f(p, key, n=None):
        if key not in DIRTY:
            return (1.0, 1.0, 1.0)
        z = p.z - z0
        k = 0.66 + 0.34 * _smooth(z / 1.4)
        nz = noise.noise(Vector((p.x * 1.3 + seed, p.y * 1.3, p.z * 0.35)))
        k *= 1 - _smooth((nz + 0.1) * 2.5) * (1 - _smooth(z / 3.5)) * 0.3
        if key == "iron":
            k *= soot * (0.9 + 0.1 * noise.noise(Vector((p.x * 3 + seed, p.y * 3, p.z * 3))))
        return (k, k, k)
    return f


def lerp(a, b, t):
    return a + (b - a) * t


def merge(b, part, m):
    """Грани другого Builder-а с преобразованием m (обломки, утонувшая вышка)."""
    for verts, key, grain, off in part.polys:
        g = (m.to_3x3() @ Vector(grain)) if grain is not None else None
        b.polys.append(([m @ v for v in verts], key, g, off))


def recenter(b, keep_z=True):
    """Сдвиг граней так, чтобы центр bbox по X/Y был в 0 (для pivot="origin" не по сетке)."""
    vs = [v for p in b.polys for v in p[0]]
    cx = (min(v.x for v in vs) + max(v.x for v in vs)) / 2
    cy = (min(v.y for v in vs) + max(v.y for v in vs)) / 2
    d = Vector((-cx, -cy, 0))
    b.polys = [([v + d for v in verts], k, g, o) for verts, k, g, o in b.polys]


# --- общие детали -------------------------------------------------------------------

def tube(b, pts, r, key="iron", sides=10, jag=None, rng=None):
    """Труба по ломаной pts (кольца с параллельным переносом рамки). jag — рваный последний край:
    вершины последнего кольца сдвигаются назад по оси на rng.uniform(0, jag)."""
    pts = [Vector(p) for p in pts]
    tans = []
    for i in range(len(pts)):
        a = pts[max(i - 1, 0)]
        c = pts[min(i + 1, len(pts) - 1)]
        tans.append((c - a).normalized())
    d0 = tans[0]
    u = bld.perp(d0) if abs(d0.z) < 0.99 else X.copy()
    rings = []
    for i, (p, d) in enumerate(zip(pts, tans)):
        u = (u - d * u.dot(d)).normalized()
        v = d.cross(u)
        ring = []
        for k in range(sides):
            t = 2 * math.pi * k / sides
            q = p + (u * math.cos(t) + v * math.sin(t)) * r
            if jag and i == len(pts) - 1:
                q = q - d * rng.uniform(0, jag)
            ring.append(q)
        rings.append(ring)
    off = (b.rng.random(), b.rng.random())
    for j in range(len(rings) - 1):
        ra, rb = rings[j], rings[j + 1]
        g = pts[j + 1] - pts[j]
        for k in range(sides):
            m = (k + 1) % sides
            b.poly([ra[k], ra[m], rb[m], rb[k]], key, g, off)
    return rings


def flange(b, c, axis, r=PIPE_R, w=0.07, half=0, sides=10):
    """Фланец на трубе: кольцо 1.4 r. half=+1/−1 — только половина толщины в сторону ±axis (стык модулей)."""
    a = Vector(axis).normalized()
    h0, h1 = (-w / 2, w / 2) if half == 0 else ((0, w / 2) if half > 0 else (-w / 2, 0))
    prof = [(r, h0), (r * 1.4, h0), (r * 1.4, h1), (r, h1)]
    if half > 0:
        prof = prof[1:]
    elif half < 0:
        prof = prof[:-1]
    b.lathe(Vector(c), prof, "iron", sides=sides, axis=a, cap=False)


def chock(b, x, y=0.0, along=X):
    """Деревянная подкладка под трубу (поперёк оси)."""
    a = Vector(along)
    n = Z.cross(a)
    c = Vector((x, y, 0)) if a == X else Vector((y, x, 0))
    b.box(c - a * 0.11 - n * 0.27, a * 0.22, n * 0.54, Z * (PIPE_Z - PIPE_R + 0.01), "timber", skip=("-z",), grain=n)


def flat_up(b, pts, key):
    """Горизонтальная грань нормалью вверх. Обход — по знаку площади (формула шнурка), а не по
    первым трём вершинам: у вогнутой лужи первый угол бывает вогнутым, и poly_dir перевернул бы грань."""
    area = sum(p.x * q.y - q.x * p.y for p, q in zip(pts, pts[1:] + pts[:1]))
    b.poly(pts if area > 0 else pts[::-1], key)


def puddle(b, c, r, rng, n=14, z=0.015, key="ooze", squash=1.0):
    c = Vector(c)
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        rr = r * rng.uniform(0.65, 1.15)
        pts.append(c + Vector((math.cos(t) * rr, math.sin(t) * rr * squash, z)))
    flat_up(b, pts, key)


def barrel(b, c, h=0.95, r=0.34, sides=8, axis=Z):
    c, a = Vector(c), Vector(axis)
    prof = [(r * 0.84, 0.0), (r * 0.96, h * 0.22), (r, h * 0.5), (r * 0.96, h * 0.78), (r * 0.84, h),
            (r * 0.78, h), (r * 0.78, h - 0.04)]
    b.lathe(c, prof, "planks", sides=sides, axis=a, cap=True, cap_key="planks")
    for hz in (0.12, 0.88):
        rr = r * 0.9 + 0.012
        b.lathe(c + a * (hz * h - 0.03), [(rr, 0), (rr, 0.06)], "iron", sides=sides, axis=a, cap=False)


def drip(b, top, length, w=0.06, normal=-Y):
    """Потёк смолы по вертикальной грани: капля вниз от top, нормаль наружу normal."""
    top = Vector(top)
    n = Vector(normal)
    s = Z.cross(n).normalized() * w
    eps = n * 0.006
    b.poly_dir([top - s + eps, top + s + eps, top + s * 0.6 - Z * length * 0.7 + eps,
                top - Z * length + eps, top - s * 0.6 - Z * length * 0.7 + eps], "ooze", n)


def lantern(b, c, s=1.0):
    """Фонарь: дно, светящееся стекло, стойки, шатровая крыша, кольцо (c — низ)."""
    c = Vector(c)
    h, w = 0.26 * s, 0.09 * s
    b.aabox(c + Vector((-w - 0.02, -w - 0.02, 0)), c + Vector((w + 0.02, w + 0.02, 0.04 * s)), "iron")
    b.aabox(c + Vector((-w, -w, 0.04 * s)), c + Vector((w, w, 0.04 * s + h)), "glow", skip=("-z", "+z"))
    for sx in (-1, 1):
        for sy in (-1, 1):
            b.aabox(c + Vector((sx * w - 0.015, sy * w - 0.015, 0.04 * s)),
                    c + Vector((sx * w + 0.015, sy * w + 0.015, 0.04 * s + h)), "iron", skip=("-z", "+z"))
    b.pyramid((c.x, c.y), w + 0.03, w + 0.03, c.z + 0.04 * s + h, 0.13 * s, "iron", th=0.03)
    return c + Z * (0.04 * s + h + 0.13 * s)


def bubbles(b, rng, c, r, k, z, rmin=0.04, rmax=0.13):
    """Пузыри смолы: полусферы на глади в радиусе r от c."""
    c = Vector(c)
    for _ in range(k):
        a, d = rng.uniform(0, 2 * math.pi), r * math.sqrt(rng.random())
        rb = rng.uniform(rmin, rmax)
        p = c + Vector((math.cos(a) * d, math.sin(a) * d, z - rb * 0.25))
        prof = [(rb * math.cos(t), rb * math.sin(t)) for t in (0.0, 0.7, 1.25)] + [(0.0, rb)]
        b.lathe(p, prof, "ooze", sides=7, cap=False)


# --- трубы ----------------------------------------------------------------------------

def pipe_x(b, x0, x1, ends=(True, True)):
    tube(b, [Vector((x0, 0, PIPE_Z)), Vector((x1, 0, PIPE_Z))], PIPE_R)
    if ends[0]:
        flange(b, (x0, 0, PIPE_Z), X, half=+1)
    if ends[1]:
        flange(b, (x1, 0, PIPE_Z), X, half=-1)


def pipe_finish(b, name, seed):
    return b.build(name, shade=tar_shade(seed, soot=0.62)), {"pivot": "origin"}


@asset
def prop_pipe_straight_01():
    b = bld.Builder(701)
    h = CELL / 2
    pipe_x(b, -h, h)
    flange(b, (0, 0, PIPE_Z), X, w=0.05)            # муфта посередине
    for x in (-1.05, 1.05):
        chock(b, x)
    return pipe_finish(b, "pp1", 0.7)


@asset
def prop_pipe_elbow_01():
    b = bld.Builder(702)
    h, R = CELL / 2, 0.6
    pts = [Vector((-h, 0, PIPE_Z)), Vector((-R - 0.35, 0, PIPE_Z))]
    for i in range(7):
        t = math.radians(-90 + 90 * i / 6)
        pts.append(Vector((-R + math.cos(t) * R, R + math.sin(t) * R, PIPE_Z)))
    pts += [Vector((0, R + 0.35, PIPE_Z)), Vector((0, h, PIPE_Z))]
    tube(b, pts, PIPE_R)
    flange(b, (-h, 0, PIPE_Z), X, half=+1)
    flange(b, (0, h, PIPE_Z), Y, half=-1)
    flange(b, (-R - 0.35, 0, PIPE_Z), X, w=0.05)
    flange(b, (0, R + 0.35, PIPE_Z), Y, w=0.05)
    chock(b, -1.25)
    chock(b, 1.25, along=Y)
    return pipe_finish(b, "pp2", 1.4)


@asset
def prop_pipe_tee_01():
    b = bld.Builder(703)
    h = CELL / 2
    pipe_x(b, -h, h)
    tube(b, [Vector((0, PIPE_R * 0.6, PIPE_Z)), Vector((0, h, PIPE_Z))], PIPE_R * 0.8)
    flange(b, (0, h, PIPE_Z), Y, r=PIPE_R * 0.8, half=-1)
    b.lathe(Vector((-0.32, 0, PIPE_Z)), [(PIPE_R * 1.25, 0), (PIPE_R * 1.25, 0.64)], "iron", sides=10, axis=X,
            cap=False)                                                                 # корпус тройника
    flange(b, (0, PIPE_R * 1.25 + 0.03, PIPE_Z), Y, r=PIPE_R * 0.8, w=0.06)
    for x in (-1.2, 1.2):
        chock(b, x)
    chock(b, 1.2, along=Y)
    return pipe_finish(b, "pp3", 2.1)


@asset
def prop_pipe_valve_01():
    b = bld.Builder(704)
    h = CELL / 2
    pipe_x(b, -h, h)
    for x in (-0.28, 0.28):
        flange(b, (x, 0, PIPE_Z), X, w=0.06)
    b.aabox((-0.25, -0.24, PIPE_Z - 0.26), (0.25, 0.24, PIPE_Z + 0.3), "iron")       # корпус задвижки
    b.aabox((-0.12, -0.12, PIPE_Z + 0.3), (0.12, 0.12, PIPE_Z + 0.48), "iron")        # крышка-сальник
    top = Vector((0, 0, PIPE_Z + 0.86))
    b.lathe(Vector((0, 0, PIPE_Z + 0.48)), [(0.03, 0), (0.03, 0.42)], "iron", sides=6, cap=True)   # шпиндель
    b.lathe(top - Z * 0.03, [(0.27, 0), (0.32, 0), (0.32, 0.05), (0.27, 0.05), (0.27, 0)], "iron",
            sides=12, cap=False)                                                         # штурвал
    for a in (0.0, math.pi / 2):
        d = Vector((math.cos(a), math.sin(a), 0)) * 0.28
        b.log(top - d, top + d, 0.018, key="iron", sides=4)
    for x in (-1.1, 1.1):
        chock(b, x)
    return pipe_finish(b, "pp4", 2.8)


@asset
def prop_pipe_burst_01():
    b = bld.Builder(705)
    rng = random.Random(705)
    h = CELL / 2
    # левый кусок цел, правый просел и повернулся; рваные края навстречу друг другу
    tube(b, [Vector((-h, 0, PIPE_Z)), Vector((-0.8, 0, PIPE_Z)), Vector((-0.22, 0, PIPE_Z - 0.01))], PIPE_R,
         jag=0.16, rng=rng)
    flange(b, (-h, 0, PIPE_Z), X, half=+1)
    rp = [Vector((h, 0, PIPE_Z)), Vector((1.4, 0, PIPE_Z)), Vector((0.9, 0.02, PIPE_Z - 0.05)),
          Vector((0.26, 0.09, PIPE_Z - 0.2))]
    tube(b, rp, PIPE_R, jag=0.18, rng=rng)
    flange(b, (h, 0, PIPE_Z), X, half=-1)
    # смола в рваных устьях
    b.lathe(Vector((-0.3, 0, PIPE_Z)), [(PIPE_R * 0.95, 0), (0, 0)], "ooze", sides=10, axis=X, cap=False)
    b.lathe(Vector((0.34, 0.08, PIPE_Z - 0.18)), [(PIPE_R * 0.95, 0), (0, 0)], "ooze", sides=10,
            axis=(rp[3] - rp[2]).normalized(), cap=False)
    # струя: лента из щели вниз и вперёд, на земле — разлив с отливом и пузырями
    s0 = Vector((-0.22, 0, PIPE_Z - 0.05))
    strip = [s0 + Vector((0.05 * i, -0.06 * i * i, -0.1 * i)) for i in range(5)]
    for p, q in zip(strip, strip[1:]):
        b.poly_dir([p - Y * 0.07, p + Y * 0.07, q + Y * 0.09, q - Y * 0.09], "ooze", -X + Z * 0.3)
        b.poly_dir([p - Y * 0.07, p + Y * 0.07, q + Y * 0.09, q - Y * 0.09], "ooze", X - Z * 0.3)
    puddle(b, (0.05, -0.15, 0), 1.25, rng, n=16, squash=0.75)
    puddle(b, (0.15, -0.2, 0.02), 0.16, rng, n=7, key="glow_ooze_dim")
    puddle(b, (1.05, 0.55, 0), 0.35, rng, n=9)
    bubbles(b, rng, (0.05, -0.2, 0), 0.7, 5, 0.02)
    chock(b, -1.1)
    chock(b, 1.15)
    return pipe_finish(b, "pp5", 3.5)


@asset
def prop_pipe_support_01():
    b = bld.Builder(706)
    b.aabox((-0.3, -0.42, 0), (0.3, 0.42, 0.14), "masonry", skip=("-z",))                       # камень
    zc = PIPE_Z - PIPE_R - 0.04
    for sy in (-1, 1):                                                                           # стойки ложемента
        b.aabox((-0.1, sy * 0.3 - 0.06, 0.14), (0.1, sy * 0.3 + 0.06, zc + 0.18), "timber", grain=Z)
    b.aabox((-0.13, -0.38, zc - 0.06), (0.13, 0.38, zc), "timber", grain=Y)                     # перекладина
    # хомут: полоса по дуге над трубой, концы — на стойки
    rr = PIPE_R + 0.035
    arc = [Vector((0, math.cos(t) * rr, PIPE_Z + math.sin(t) * rr)) for t in
           [math.radians(a) for a in range(-20, 201, 20)]]
    for p, q in zip(arc, arc[1:]):
        m = (p + q) / 2 - Vector((0, 0, PIPE_Z))
        b.poly_dir([p - X * 0.05, q - X * 0.05, q + X * 0.05, p + X * 0.05], "iron", m)
        b.poly_dir([p - X * 0.05 - m.normalized() * 0.012, q - X * 0.05 - m.normalized() * 0.012,
                    q + X * 0.05 - m.normalized() * 0.012, p + X * 0.05 - m.normalized() * 0.012], "iron", -m)
    for sy in (-1, 1):
        b.aabox((-0.05, sy * (rr + 0.02) - 0.03, zc - 0.02), (0.05, sy * (rr + 0.02) + 0.03, PIPE_Z), "iron")
    return b.build("ps", shade=tar_shade(4.2, soot=0.7)), {}


# --- вышки ------------------------------------------------------------------------------

def tower(b, H=6.2, B0=1.25, T0=0.38, z_cut=None, ladder=True, platform=True):
    """Каркас вышки (как prop_oil_rig_01). z_cut — сломать стойки выше этой отметки (рваные торцы)."""
    rng = random.Random(b.rng.random())
    feet = [Vector((sx * B0, sy * B0, 0.34)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    tops = [Vector((sx * T0, sy * T0, H)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for f in feet:
        b.aabox(f + Vector((-0.28, -0.28, -0.34)), f + Vector((0.28, 0.28, 0.0)), "masonry", skip=("-z",))

    def leg(i, z):
        f, t = feet[i], tops[i]
        return lerp(f, t, (z - f.z) / (t.z - f.z))

    for i, (f, t) in enumerate(zip(feet, tops)):
        if z_cut is None:
            b.log(f, t, 0.11, key="timber", sides=4, phase=math.pi / 4)
        else:
            zc = z_cut + rng.uniform(-0.3, 0.7)
            b.log(f, leg(i, zc), 0.11, key="timber", sides=4, phase=math.pi / 4, point=rng.uniform(0.12, 0.3),
                  tip_key="wood_end")
    levels = [0.9, 2.95, 4.75, H - 0.05]
    top_z = H if z_cut is None else z_cut
    for i in range(4):
        j = (i + 1) % 4
        for z in levels[1:]:
            if z <= top_z:
                b.log(leg(i, z), leg(j, z), 0.06, key="timber", sides=4, phase=math.pi / 4)
        for z0, z1 in zip(levels[:-1], levels[1:]):
            if z1 - z0 < 0.5 or z1 > top_z + 0.01:
                continue
            b.log(leg(i, z0), leg(j, z1), 0.045, key="timber", sides=4, phase=math.pi / 4)
            b.log(leg(j, z0), leg(i, z1), 0.045, key="timber", sides=4, phase=math.pi / 4)
    zp = levels[1]
    w = leg(1, zp).x + 0.18
    if platform:
        b.aabox((-w, -w, zp + 0.06), (w, w, zp + 0.14), "planks", grain=X)
    if ladder:
        la, lb = Vector((0.3, -B0 - 0.25, 0.0)), Vector((0.3, -w - 0.02, zp + 0.1))
        for dx in (0.0, 0.5):
            b.log(la + X * dx, lb + X * dx, 0.035, key="timber", sides=4)
        for k in range(1, 8):
            p = lerp(la, lb, k / 8)
            b.log(p, p + X * 0.5, 0.022, key="timber", sides=4)
    return leg, levels


def crown(b, H=6.2, T0=0.38):
    b.aabox((-T0 - 0.12, -T0 - 0.12, H), (T0 + 0.12, T0 + 0.12, H + 0.16), "timber", grain=X)
    pc = Vector((0, 0, H + 0.5))
    for sx in (-1, 1):
        b.aabox(pc + Vector((sx * 0.14 - 0.04, -0.06, -0.5)), pc + Vector((sx * 0.14 + 0.04, 0.06, 0.12)), "timber")
    b.lathe(pc - X * 0.07, [(0.34, 0), (0.34, 0.14)], "planks", sides=10, axis=X, cap=True)
    b.lathe(pc - X * 0.09, [(0.05, 0), (0.05, 0.18)], "iron", sides=6, axis=X, cap=False)
    return pc


def wellhead(b, glow=True):
    """Каменный оголовок скважины с чёрной гладью и обсадной трубой."""
    b.lathe(Vector((0, 0, 0)), [(0.72, 0.0), (0.7, 0.46), (0.52, 0.5), (0.5, 0.4)], "masonry", sides=10, cap=False)
    b.lathe(Vector((0, 0, 0.38)), [(0.5, 0.0), (0.0, 0.0)], "ooze", sides=10, cap=False)
    if glow:
        b.lathe(Vector((0, 0, 0.385)), [(0.12, 0.0), (0.0, 0.0)], "glow_ooze", sides=6, cap=False)


def winch(b, c, along=X, L=1.1):
    """Ворот: две A-стойки, барабан с канатом и рукоять. c — центр на земле, барабан вдоль along."""
    c, a = Vector(c), Vector(along).normalized()
    n = Z.cross(a)
    zd = 0.85
    for s in (-1, 1):
        p = c + a * (s * L / 2)
        for t in (-1, 1):
            b.log(p + n * (t * 0.42), p + Z * (zd + 0.08), 0.05, key="timber", sides=4, phase=math.pi / 4)
        b.log(p - n * 0.48, p + n * 0.48, 0.05, key="timber", sides=4, phase=math.pi / 4)
    d0 = c + Z * zd - a * (L / 2 - 0.08)
    b.lathe(d0, [(0.22, 0), (0.22, 0.06), (0.16, 0.06), (0.16, L - 0.22), (0.22, L - 0.22), (0.22, L - 0.16)],
            "planks", sides=10, axis=a, cap=False)
    b.lathe(d0 + a * 0.06, [(0.175, 0), (0.175, L - 0.28)], "iron", sides=10, axis=a, cap=False)     # канат
    b.lathe(d0 - a * 0.1, [(0.035, 0), (0.035, L + 0.2)], "iron", sides=6, axis=a, cap=False)       # ось
    e = d0 + a * (L + 0.1)
    b.log(e, e + Z * 0.38, 0.025, key="iron", sides=4)
    b.log(e + Z * 0.38, e + Z * 0.38 + a * 0.22, 0.025, key="timber", sides=4)
    return d0 + a * (L / 2 - 0.08) + Z * 0.17


@asset
def prop_derrick_01():
    b = bld.Builder(711)
    rng = random.Random(711)
    leg, levels = tower(b)
    pc = crown(b)
    wellhead(b)
    b.lathe(Vector((0, 0, 0.3)), [(0.1, 0.0), (0.1, 2.75), (0.14, 2.8), (0.14, 2.95)], "iron", sides=8, cap=True)
    # бадья на канате над устьем, второй конец каната — на барабан ворота
    b.log(pc + Vector((0, 0.34, 0)), Vector((0, 0.34, 1.75)), 0.02, key="timber", sides=3)
    barrel(b, (0, 0.34, 1.1), h=0.6, r=0.22)
    rope_end = winch(b, (-0.2, -2.35, 0), along=X)
    b.log(pc + Vector((0, -0.34, 0)), rope_end, 0.02, key="timber", sides=3)
    # фонари на двух стойках
    for i, z in ((1, 2.35), (3, 2.1)):
        p = leg(i, z)
        o = Vector((p.x, p.y, 0)).normalized() * 0.32
        b.log(p, p + o, 0.025, key="iron", sides=4)
        b.log(p + o, p + o - Z * 0.14, 0.01, key="iron", sides=3)
        lantern(b, p + o - Z * 0.56, 0.9)
    for (x, y) in ((1.55, -0.55), (1.95, -0.05), (1.65, 0.55)):
        barrel(b, (x, y, 0))
    puddle(b, (0.55, -0.85, 0), 1.0, rng)
    puddle(b, (-1.3, 1.0, 0), 0.45, rng, n=9)
    return b.build("dk1", shade=tar_shade(1.1)), {}


@asset
def prop_derrick_broken_01():
    b = bld.Builder(712)
    rng = random.Random(712)
    tower(b, z_cut=3.3, ladder=False)
    wellhead(b, glow=False)
    b.lathe(Vector((0, 0, 0.3)), [(0.1, 0.0), (0.1, 0.9)], "iron", sides=8, cap=False)       # обрубок обсадной
    # верх рухнул: отдельный каркас (4.75 м → корона), положен наискось на землю рядом
    top = bld.Builder(7121)
    H, B0, T0 = 6.2, 1.25, 0.38

    def legp(sx, sy, z):
        f = Vector((sx * B0, sy * B0, 0.34))
        t = Vector((sx * T0, sy * T0, H))
        return lerp(f, t, (z - 0.34) / (H - 0.34))

    corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    for sx, sy in corners:
        top.log(legp(sx, sy, 3.6), legp(sx, sy, H), 0.11, key="timber", sides=4, phase=math.pi / 4)
    for i in range(4):
        (ax, ay), (cx, cy) = corners[i], corners[(i + 1) % 4]
        for z in (4.75, H - 0.05):
            top.log(legp(ax, ay, z), legp(cx, cy, z), 0.06, key="timber", sides=4, phase=math.pi / 4)
        top.log(legp(ax, ay, 4.75), legp(cx, cy, H - 0.05), 0.045, key="timber", sides=4, phase=math.pi / 4)
    crown(top)
    # положить рядом: ось вышки → вдоль +X от края основания, лёгкий поворот и наклон
    m = Matrix.Translation((1.5, 0.5, 0.62)) @ Matrix.Rotation(math.radians(18), 4, "Z") @ \
        Matrix.Rotation(math.radians(84), 4, "Y") @ Matrix.Translation((0, 0, -3.6))
    merge(b, top, m)
    # доски площадки и брус россыпью
    for k in range(5):
        a = rng.uniform(0, math.pi)
        c = Vector((rng.uniform(-2.2, -0.9), rng.uniform(-1.8, 1.6), 0.04 + 0.05 * k % 0.1))
        d = Vector((math.cos(a), math.sin(a), 0))
        b.box(c - d * 0.9 - Z.cross(d) * 0.11, d * 1.8, Z.cross(d) * 0.22, Z * 0.05, "planks", skip=("-z",), grain=d)
    # ржавый котёл на камнях у устья, смола переливается через край
    kc = Vector((-1.6, -1.6, 0.0))
    for a in (0.3, 2.4, 4.4):
        b.aabox(kc + Vector((math.cos(a) * 0.5 - 0.14, math.sin(a) * 0.5 - 0.14, 0)),
                kc + Vector((math.cos(a) * 0.5 + 0.14, math.sin(a) * 0.5 + 0.14, 0.22)), "masonry", skip=("-z",))
    b.lathe(kc + Z * 0.2, [(0.3, 0), (0.55, 0.2), (0.6, 0.5), (0.56, 0.72), (0.5, 0.72), (0.5, 0.66)], "iron",
            sides=12, cap=False)
    b.lathe(kc + Z * 0.86, [(0.5, 0), (0.0, 0)], "ooze", sides=12, cap=False)
    drip(b, kc + Vector((0, -0.57, 0.88)), 0.45, normal=-Y)
    drip(b, kc + Vector((0.4, -0.4, 0.88)), 0.3, normal=Vector((0.7, -0.7, 0)).normalized())
    puddle(b, kc + Vector((0.3, -0.6, 0)), 0.65, rng, n=11)
    puddle(b, (0.4, -0.6, 0), 1.1, rng)
    return b.build("dk2", shade=tar_shade(2.2)), {}


@asset
def prop_derrick_sunk_01():
    """Утонула по пояс: каркас накренён на 11°, низ на 1.8 м под водой (pivot — уровень воды, z = 0)."""
    b = bld.Builder(713)
    rng = random.Random(713)
    tw = bld.Builder(7131)
    tower(tw, ladder=False, platform=True)
    pc = crown(tw)
    tw.log(pc + Vector((0, 0.34, 0)), Vector((0, 0.34, 3.6)), 0.02, key="timber", sides=3)
    barrel(tw, (0, 0.34, 3.0), h=0.55, r=0.2)
    # под водой ниже −1.0 ничего не видно: срезаем грани, что целиком глубже (экономия треугольников)
    m = Matrix.Translation((0, 0, -1.8)) @ Matrix.Rotation(math.radians(11), 4, Vector((1, 0.4, 0)).normalized())
    merge(b, tw, m)
    b.polys = [p for p in b.polys if max(v.z for v in p[0]) > -1.0]
    # смоляная плёнка вокруг стоек на воде, плавающие доски
    puddle(b, (0.2, 0.1, 0.01), 1.7, rng, n=16)
    puddle(b, (0.0, 0.3, 0.02), 0.22, rng, n=7, key="glow_ooze_dim")
    for k in range(3):
        a = rng.uniform(0, math.pi)
        c = Vector((rng.uniform(-1.6, 1.6), rng.uniform(-1.8, -1.2), 0.0))
        d = Vector((math.cos(a), math.sin(a), 0))
        b.box(c - d * 0.7 - Z.cross(d) * 0.1, d * 1.4, Z.cross(d) * 0.2, Z * 0.05, "planks", skip=("-z",), grain=d)
    recenter(b)
    return b.build("dk3", shade=tar_shade(3.3, z0=-1.8)), {"pivot": "origin"}


# --- смоляные карманы --------------------------------------------------------------------

def seep(b, rng, R, n=16):
    """Карман: неровная чаша — корка-кромка (tar_crust) вокруг чёрной глади с отливом и пузырями."""
    radii = [R * (0.8 + 0.35 * noise.noise(Vector((math.cos(2 * math.pi * i / n) * 1.3,
                                                     math.sin(2 * math.pi * i / n) * 1.3, R * 3)))) +
             R * rng.uniform(-0.06, 0.06) for i in range(n)]
    ring = lambda k, z: [Vector((math.cos(2 * math.pi * i / n) * radii[i] * k,  # noqa: E731
                                 math.sin(2 * math.pi * i / n) * radii[i] * k, z)) for i in range(n)]
    outer, crest, inner = ring(1.22, 0.0), ring(1.06, 0.09), ring(0.98, 0.045)
    for a, c in ((outer, crest), (crest, inner)):
        for i in range(n):
            j = (i + 1) % n
            b.poly([a[i], a[j], c[j], c[i]], "crust", None)
    flat_up(b, ring(0.98, 0.045), "ooze")
    gl = [Vector((v.x * 0.22 + R * 0.15, v.y * 0.18 - R * 0.1, 0.05)) for v in ring(1.0, 0)]
    flat_up(b, gl, "glow_ooze_dim")
    bubbles(b, rng, (0, 0, 0), R * 0.7, max(3, int(R * 5)), 0.05)
    return radii


@asset
def prop_seep_pocket_S_01():
    b = bld.Builder(721)
    rng = random.Random(721)
    seep(b, rng, 0.75, n=14)
    return b.build("sp1", shade=tar_shade(5.1)), {}


@asset
def prop_seep_pocket_L_01():
    b = bld.Builder(722)
    rng = random.Random(722)
    seep(b, rng, 1.6, n=20)
    # ржавый обруч бочки и коряга тонут в кармане, камень на кромке
    b.lathe(Vector((0.6, -0.4, 0.1)), [(0.32, 0), (0.32, 0.12)], "iron", sides=10,
            axis=Vector((0.3, 0.2, 1)).normalized(), cap=False)
    b.log(Vector((-1.2, 0.7, 0.02)), Vector((-0.3, 0.2, 0.18)), 0.07, key="log", sides=5, tip_key="wood_end")
    b.log(Vector((-0.75, 0.45, 0.1)), Vector((-0.6, 0.95, 0.32)), 0.035, key="log", sides=4, tip_key="wood_end")
    b.aabox((1.55, 0.6, 0), (2.0, 1.05, 0.28), "masonry", skip=("-z",))
    return b.build("sp2", shade=tar_shade(5.7)), {}


# --- фонарь, бочки -------------------------------------------------------------------------

@asset
def prop_grave_lantern_01():
    b = bld.Builder(731)
    b.aabox((-0.13, -0.13, 0.0), (0.13, 0.13, 0.12), "masonry", skip=("-z",))
    b.aabox((-0.05, -0.05, 0.12), (0.05, 0.05, 1.18), "timber", grain=Z)
    b.pyramid((0, 0), 0.07, 0.07, 1.18, 0.07, "timber", th=0.03)
    b.aabox((-0.025, -0.36, 1.06), (0.025, 0.05, 1.1), "iron", grain=Y)                          # кронштейн
    b.log(Vector((0, -0.05, 0.86)), Vector((0, -0.24, 1.06)), 0.012, key="iron", sides=4)
    b.log(Vector((0, -0.31, 1.06)), Vector((0, -0.31, 0.96)), 0.008, key="iron", sides=3)
    lantern(b, (0, -0.31, 0.6), 0.85)
    return b.build("gl", shade=tar_shade(6.3)), {}


@asset
def prop_barrel_stack_01():
    b = bld.Builder(741)
    rng = random.Random(741)
    h, r = 0.95, 0.34
    for sx in (-0.85, 0.85):                                                                      # лаги
        b.aabox((sx - 0.1, -0.6, 0), (sx + 0.1, 0.6, 0.12), "timber", skip=("-z",), grain=Y)
    rows = [(-0.72, 0.0), (0.0, 0.0), (0.72, 0.0)], [(-0.36, 1), (0.36, 1)], [(0.0, 2)]
    for row in rows:
        for x, lvl in row:
            z = 0.12 + r + lvl * r * 1.72
            barrel(b, (x, -h / 2, z), h=h, r=r, axis=Y)
    for x in (-1.45, 1.4):                                                                       # стоячие по бокам
        barrel(b, (x, rng.uniform(-0.25, 0.25), 0), h=h, r=r)
    drip(b, Vector((0.0, -h / 2 - 0.02, 0.12 + r * 3.9)), 0.55, w=0.07, normal=-Y)
    drip(b, Vector((-0.72, -h / 2 - 0.02, 0.12 + r * 1.6)), 0.35, w=0.05, normal=-Y)
    puddle(b, (-0.3, -0.85, 0), 0.55, rng, n=11)
    return b.build("bs", shade=tar_shade(7.4)), {}


# --- кран, вагонетка, рельсы ------------------------------------------------------------------

@asset
def prop_crane_01():
    b = bld.Builder(751)
    rng = random.Random(751)
    # крестовина основания с камнями-грузами
    for a in (X, Y):
        b.box(-a * 1.3 - Z.cross(a) * 0.12, a * 2.6, Z.cross(a) * 0.24, Z * 0.22, "timber", skip=("-z",), grain=a)
    for p in ((1.1, 0.0), (-1.1, 0.0), (0.0, 1.1), (0.0, -1.1)):
        b.aabox((p[0] - 0.2, p[1] - 0.2, 0.22), (p[0] + 0.2, p[1] + 0.2, 0.46), "masonry", skip=("-z",))
    Hm = 4.6
    b.aabox((-0.13, -0.13, 0.22), (0.13, 0.13, Hm), "timber", grain=Z)                         # мачта
    for a in (X, -X, Y, -Y):                                                                       # подкосы
        b.log(a * 1.0 + Z * 0.22, a * 0.13 + Z * 1.7, 0.06, key="timber", sides=4, phase=math.pi / 4)
    # стрела на оголовке: вылет в +X 2.9 м, хвост в −X с противовесом, подкос
    zb = Hm - 0.1
    b.aabox((-1.2, -0.1, zb), (2.9, 0.1, zb + 0.22), "timber", grain=X)
    b.log(Vector((0.13, 0, zb - 1.3)), Vector((1.7, 0, zb)), 0.06, key="timber", sides=4, phase=math.pi / 4)
    b.aabox((-1.2, -0.22, zb - 0.5), (-0.75, 0.22, zb), "masonry")                              # противовес
    b.aabox((-0.2, -0.2, Hm), (0.2, 0.2, Hm + 0.12), "iron")                                      # поворотный узел
    # блок на конце стрелы, канат, ящик
    tip = Vector((2.75, 0, zb - 0.05))
    for sy in (-1, 1):
        b.aabox(tip + Vector((-0.05, sy * 0.12 - 0.03, -0.35)), tip + Vector((0.05, sy * 0.12 + 0.03, 0.02)), "iron")
    b.lathe(tip + Vector((0, -0.05, -0.25)), [(0.13, 0), (0.13, 0.1)], "planks", sides=8, axis=Y, cap=True)
    hz = 1.55
    b.log(tip - Z * 0.3, Vector((tip.x, 0, hz + 0.65)), 0.018, key="timber", sides=3)
    for a in (-1, 1):
        b.log(Vector((tip.x, 0, hz + 0.65)), Vector((tip.x + a * 0.3, a * 0.0, hz + 0.45)), 0.012, key="timber",
              sides=3)
    c = Vector((tip.x, 0, hz))
    b.box(c - Vector((0.32, 0.32, 0)), X * 0.64, Y * 0.64, Z * 0.45, "planks", grain=X)
    for k in (0.04, 0.41):
        b.aabox(c + Vector((-0.34, -0.34, k)), c + Vector((0.34, 0.34, k + 0.04)), "timber", grain=X)
    # ворот у мачты, канат к блоку
    rope = winch(b, (-0.2, -1.0, 0.22), along=X, L=0.8)
    b.log(rope, Vector((0.0, -0.13, zb)), 0.016, key="timber", sides=3)
    b.log(Vector((0.0, 0, zb + 0.22)), tip + Z * 0.0, 0.016, key="timber", sides=3)
    _ = rng
    return b.build("cr", shade=tar_shade(8.1)), {}


def wheel(b, c, r=0.17):
    c = Vector(c)
    b.lathe(c - Y * 0.035, [(r * 0.35, 0), (r, 0), (r, 0.07), (r * 0.35, 0.07)], "iron", sides=10, axis=Y,
            cap=False)
    b.lathe(c - Y * 0.035, [(r * 0.35, 0.0), (0, 0.0)], "iron", sides=10, axis=-Y, cap=False)
    b.lathe(c + Y * 0.035, [(r * 0.35, 0.0), (0, 0.0)], "iron", sides=10, axis=Y, cap=False)


@asset
def prop_minecart_01():
    b = bld.Builder(761)
    r = 0.17
    zc = r
    for sx in (-0.38, 0.38):
        for sy in (-1, 1):
            wheel(b, (sx, sy * RAIL_GAUGE / 2, zc), r)
        b.lathe(Vector((sx, -RAIL_GAUGE / 2, zc)), [(0.03, 0), (0.03, RAIL_GAUGE)], "iron", sides=6, axis=Y,
                cap=False)
    b.aabox((-0.62, -0.3, zc + 0.02), (0.62, 0.3, zc + 0.12), "iron", grain=X)                  # рама
    lo, hi = Vector((-0.62, -0.42, zc + 0.12)), Vector((0.62, 0.42, zc + 0.68))
    # кузов: стенки из досок (без дна снаружи — оно над рамой), углы в железе
    t = 0.05
    for (a, c) in (((lo.x, lo.y), (hi.x, lo.y + t)), ((lo.x, hi.y - t), (hi.x, hi.y)),
                   ((lo.x, lo.y), (lo.x + t, hi.y)), ((hi.x - t, lo.y), (hi.x, hi.y))):
        b.aabox((a[0], a[1], lo.z), (c[0], c[1], hi.z), "planks", skip=("-z",), grain=X)
    b.aabox((lo.x + t, lo.y + t, lo.z), (hi.x - t, hi.y - t, lo.z + 0.05), "planks", skip=("-z",), grain=X)
    for sx in (-1, 1):
        for sy in (-1, 1):
            p = Vector((sx * (hi.x + 0.01), sy * (hi.y + 0.01), 0))
            b.aabox((p.x - 0.04, p.y - 0.04, lo.z), (p.x + 0.04, p.y + 0.04, hi.z + 0.02), "iron")
    for z in (lo.z + 0.12, hi.z - 0.1):
        for sy in (-1, 1):
            b.aabox((lo.x, sy * (hi.y + 0.005) - 0.012, z), (hi.x, sy * (hi.y + 0.005) + 0.012, z + 0.05), "iron",
                    grain=X)
    for x in (-0.27, 0.27):                                                                      # бочки смолы
        barrel(b, (x, 0, lo.z + 0.05), h=0.72, r=0.25)
    b.log(Vector((hi.x, 0, zc + 0.07)), Vector((hi.x + 0.22, 0, zc + 0.07)), 0.03, key="iron", sides=5)  # сцепка
    return b.build("mc", shade=tar_shade(9.2)), {}


def rails(b, path, tie_step=0.58):
    """Колея по ломаной path (центр колеи на земле): шпалы поперёк, два рельса-полосы."""
    path = [Vector(p) for p in path]
    segs = list(zip(path, path[1:]))
    L = sum((q - p).length for p, q in segs)
    # шпалы — через равный шаг по длине
    n = max(2, round(L / tie_step))
    acc = 0.0
    k = 0
    targets = [(i + 0.5) * L / n for i in range(n)]
    for p, q in segs:
        s = (q - p).length
        while k < n and targets[k] <= acc + s:
            t = (targets[k] - acc) / s
            c = lerp(p, q, t)
            d = (q - p).normalized()
            nn = Z.cross(d)
            b.box(c - d * 0.09 - nn * 0.55, d * 0.18, nn * 1.1, Z * 0.08, "timber", skip=("-z",), grain=nn)
            k += 1
        acc += s
    # рельсы: головка 0.06 × 0.08 над шпалами, по каждой стороне — лента из коробок
    for side in (-1, 1):
        for p, q in segs:
            d = (q - p).normalized()
            nn = Z.cross(d)
            o = nn * side * RAIL_GAUGE / 2
            b.box(p + o - nn * 0.03 + Z * 0.08, (q - p), nn * 0.06, Z * (RAIL_TOP - 0.08), "iron", skip=("-z",),
                  grain=d)


@asset
def prop_rail_straight_01():
    b = bld.Builder(771)
    h = CELL / 2
    rails(b, [(-h, 0, 0), (h, 0, 0)])
    return b.build("rs", shade=tar_shade(10.1, soot=0.8)), {"pivot": "origin"}


@asset
def prop_rail_curve_01():
    b = bld.Builder(772)
    R = CELL * 1.5
    c = Vector((-CELL / 2, R, 0))
    pts = [c + Vector((math.cos(t) * R, math.sin(t) * R, 0)) for t in
           [math.radians(-90 + 90 * i / 10) for i in range(11)]]
    rails(b, pts)
    return b.build("rc", shade=tar_shade(10.7, soot=0.8)), {"pivot": "origin"}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, fn in ASSETS.items():
        if only and name not in only:
            continue
        obj, kw = fn()
        export.export_asset(obj if isinstance(obj, list) else [obj], name, "prop", **kw)


if __name__ == "__main__":   # tier2.py берёт отсюда трубы, бочки и каркас вышки
    main()
