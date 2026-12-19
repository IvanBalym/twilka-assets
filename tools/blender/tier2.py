"""Ярус II (итерация 3б, шаг Б3; docs/BIOMES.md, «Минимум 2»). Рефы: docs/refs/biomes/hornwood_day.jpg,
rimewater_day.jpg, scorch_day.jpg.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/tier2.py [-- имя ...]

Hornwood (сатиры, охотники Tallymen):
  bld_satyr_hollow_01   землянка под обломанным старым дубом: холм в дёрне, деревянный фасад с круглой
                        дверью и круглыми окнами, каменная труба, корни дуба поверх холма
  bld_satyr_hollow_02   дом в дупле огромного ствола: круглая дверь, окна, соломенная шапка-крыша,
                        труба, корни веером, поленница и фонарь у входа
  bld_tent_01           навес охотников: конёк на двух шестах, полог до земли с одной стороны, фестон
                        спереди, растяжки, ящики и мешки (ткань — cloth, цвет — tint в игре)
  bld_tent_02           двускатная палатка: один полог входа откинут, внутри темно, растяжки и колышки
  prop_trophy_rack_01   стойка трофеев: козлы, перекладина, черепа с витыми рогами, рога-связки
  prop_chalice_01       каменная чаша кольца грабов: ножка, широкая чаша с тёмной водой, мох
Rimewater:
  prop_husk_shell_01    пустой панцирь Husk 2.8 м: сегменты внахлёст, голова с пустыми глазницами, лапы
  prop_husk_shell_02    такой же, полузарытый: нос в землю, двух пластин нет — видна пустота внутри
  prop_bell_spire_01    готическая колокольня, вмёрзшая в лёд (от bld_tower_01): шахта, звонница
                        со стрельчатыми арками, щипцы, пинакли, шпиль, колокол на кронштейне,
                        вздыбленные льдины у основания. pivot — уровень льда, низ на 2.4 м подо льдом
  bld_chapel_S_01       каменная часовня (Hermitage): контрфорсы, стрельчатые окна со светом, дверь
                        со ступенями, роза на фасаде, сланцевая крыша, труба, крест
The Scorch:
  veg_tree_charred_M_01, _L_01  обугленные ели (от veg_spruce_dead): сломанный ствол, обрубки
                        ветвей, в изломе L тлеют угли
  bld_still_ruin_01     сгоревшая перегонка: клёпаный котёл с рваной дырой, трубы, обгорелый каркас
                        и балки, разрушенные стены, вышка без ворота, бочки, угли в золе

Материалы — через lib/bld.py (наборы raw/tex), новые ключи: turf (дёрн по ground_moss), char
(обугленная кора), chitin (панцири), bronze (колокол), glow_ember (угли, fire_orange).
Деревья, постройки и колокольня — с LOD1 (своя упрощённая сборка, без Decimate).
"""
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector, noise

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
sys.path.append(os.path.dirname(__file__))
import bld  # noqa: E402
import export  # noqa: E402
import props_tar as pt  # noqa: E402  — трубы, бочки, каркас вышки, лужи

Z = Vector((0, 0, 1))
X = Vector((1, 0, 0))
Y = Vector((0, 1, 0))
ASSETS = {}
CAT = {"bld": "bld", "prop": "prop", "veg": "veg"}


def asset(fn):
    ASSETS[fn.__name__] = fn
    return fn


def _smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def lods(make):
    """make(detail) -> obj: LOD0 и своя упрощённая LOD1."""
    return make(True), {"lod": True, "lod1_objs": [make(False)]}


# --- общие детали -------------------------------------------------------------------

def rot_z(v, a):
    c, s = math.cos(a), math.sin(a)
    return Vector((v.x * c - v.y * s, v.x * s + v.y * c, v.z))


def rock(b, c, s, rng, key="ruin", flat=0.6):
    """Камень: искажённый параллелепипед (s — полуразмер), низ чуть в земле."""
    c = Vector(c)
    a = rng.uniform(0, math.pi)
    sx, sy, sz = s * rng.uniform(0.8, 1.2), s * rng.uniform(0.6, 1.0), s * flat
    cs = {}
    for ix in (-1, 1):
        for iy in (-1, 1):
            for iz in (-1, 1):
                q = Vector((ix * sx * (0.75 if iz > 0 else 1), iy * sy * (0.75 if iz > 0 else 1), iz * sz))
                q += Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.5, 0.5))) * s * 0.18
                cs[ix, iy, iz] = c + rot_z(q, a) + Z * (sz * 0.55)
    faces = [((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)), ((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)),
             ((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)), ((1, 1, -1), (-1, 1, -1), (-1, 1, 1), (1, 1, 1)),
             ((-1, 1, -1), (-1, -1, -1), (-1, -1, 1), (-1, 1, 1))]
    ctr = c + Z * (sz * 0.55)
    for f in faces:
        vs = [cs[k] for k in f]
        mid = sum(vs, Vector()) / 4
        b.poly_dir(vs, key, mid - ctr)


def prism(b, top, depth, key, side_key=None):
    """Плита: верхний многоугольник top (точки), толщина depth вниз по нормали верха; низ не строится."""
    top = [Vector(p) for p in top]
    n = (top[1] - top[0]).cross(top[2] - top[0]).normalized()
    if n.z < 0:
        n = -n
    b.poly_dir(top, key, n)
    ctr = sum(top, Vector()) / len(top)
    for p, q in zip(top, top[1:] + top[:1]):
        mid = (p + q) / 2
        b.poly_dir([p, q, q - n * depth, p - n * depth], side_key or key, mid - ctr)


def extrude(b, o, out, along, prof, width, key):
    """Профиль prof [(вынос по out, z)] выдавлен на width вдоль along (контрфорсы, щипцы).
    Задняя грань (к стене) не строится."""
    o, out, along = Vector(o), Vector(out).normalized(), Vector(along).normalized()
    pa = [o + out * u + Z * z - along * width / 2 for u, z in prof]
    pb = [p + along * width for p in pa]
    b.poly_dir(pa, key, -along)
    b.poly_dir(pb, key, along)
    ctr = sum(pa + pb, Vector()) / (2 * len(pa))
    n = len(prof)
    for i in range(n):
        j = (i + 1) % n
        if prof[i][0] < 1e-4 and prof[j][0] < 1e-4:
            continue     # грань по стене
        mid = (pa[i] + pa[j] + pb[i] + pb[j]) / 4
        b.poly_dir([pa[i], pa[j], pb[j], pb[i]], key, mid - ctr, grain=Z)


def pointed(w, zs, n=5, k=0.85):
    """Стрельчатая арка шириной w с пятой на zs: [(x, z)] от левой пяты через вершину к правой.
    Две дуги радиуса k·w (k > 0.5)."""
    R = k * w
    cx = R - w / 2                      # центр левой дуги в x = −w/2 + R
    pm = math.acos(cx / R)
    left = [(-w / 2 + R - R * math.cos(pm * i / n), zs + R * math.sin(pm * i / n)) for i in range(n + 1)]
    left[-1] = (0.0, left[-1][1])
    right = [(-x, z) for x, z in reversed(left[:-1])]
    return left + right


def arch_poly(b, o, t, n, w, z0, zs, key, k=0.85, seg=5, off=0.0):
    """Заполнение стрельчатого проёма (стекло, дверь, темнота) на плоскости o, t вдоль, n наружу."""
    o, t, n = Vector(o), Vector(t), Vector(n)
    pts = [(-w / 2, z0)] + pointed(w, zs, seg, k) + [(w / 2, z0)]
    b.poly_dir([o + t * x + Z * z + n * off for x, z in pts], key, n)


def arch_trim(b, o, t, n, w, z0, zs, key="masonry", wd=0.16, out=0.06, k=0.85, seg=5):
    """Обрамление стрельчатого проёма: полоса шириной wd, выступ out (косяки + архивольт)."""
    o, t, n = Vector(o), Vector(t), Vector(n)
    inner = [(-w / 2, z0)] + pointed(w, zs, seg, k) + [(w / 2, z0)]
    outer = [(-w / 2 - wd, z0)] + pointed(w + 2 * wd, zs, seg, k * w / (w + 2 * wd) + 0.06) + [(w / 2 + wd, z0)]
    # у внешней дуги та же вершина по высоте не обязательна — полоса чуть шире к замку, как у кладки
    P = lambda xz, d: o + t * xz[0] + Z * xz[1] + n * d  # noqa: E731
    for i in range(len(inner) - 1):
        a0, a1, b0, b1 = inner[i], inner[i + 1], outer[i], outer[i + 1]
        b.poly_dir([P(a0, out), P(a1, out), P(b1, out), P(b0, out)], key, n)
        b.poly_dir([P(b0, out), P(b1, out), P(b1, 0), P(b0, 0)], key,
                   (P(b0, 0) + P(b1, 0)) / 2 - (o + Z * zs))
        b.poly_dir([P(a0, out), P(a1, out), P(a1, -0.02), P(a0, -0.02)], key,
                   (o + Z * zs) - (P(a0, 0) + P(a1, 0)) / 2)


def arch_wall(b, o, t, n, W, z0, z1, aw, zs, depth, key="masonry", seg=5, sill=True):
    """Стена шириной W (z0..z1) со сквозным стрельчатым проёмом aw (пята zs, низ проёма z0):
    наружная и внутренняя грани, откосы. Для звонницы."""
    o, t, n = Vector(o), Vector(t), Vector(n)
    arch = pointed(aw, zs, seg)
    for d, nn in ((0.0, n), (-depth, -n)):
        P = lambda x, z: o + t * x + Z * z + n * d  # noqa: E731,B023
        b.poly_dir([P(-W / 2, z0), P(-aw / 2, z0), P(-aw / 2, z1), P(-W / 2, z1)], key, nn)
        b.poly_dir([P(aw / 2, z0), P(W / 2, z0), P(W / 2, z1), P(aw / 2, z1)], key, nn)
        for (xa, za), (xb, zb) in zip(arch, arch[1:]):
            b.poly_dir([P(xa, za), P(xb, zb), P(xb, z1), P(xa, z1)], key, nn)
    ctr = o + Z * zs - n * depth / 2
    jamb = [(-aw / 2, z0)] + arch + [(aw / 2, z0)]
    for (xa, za), (xb, zb) in zip(jamb, jamb[1:]):
        pa, pb = o + t * xa + Z * za, o + t * xb + Z * zb
        b.poly_dir([pa, pb, pb - n * depth, pa - n * depth], key, ctr - (pa + pb) / 2)
    if sill:
        b.box(o - t * aw / 2 + Z * (z0 - 0.08) + n * 0.1, t * aw, -n * (depth + 0.1), Z * 0.08, key, skip=("-z",))


def disc(b, c, n, r, key, sides=10):
    """Плоский круг с нормалью n."""
    c, n = Vector(c), Vector(n).normalized()
    u = bld.perp(n) if abs(n.z) < 0.99 else X.copy()
    u = (u - n * u.dot(n)).normalized()
    v = n.cross(u)
    b.poly_dir([c + (u * math.cos(2 * math.pi * i / sides) + v * math.sin(2 * math.pi * i / sides)) * r
                for i in range(sides)], key, n)


def ring_disc(b, c, axis, r, key, frame_key=None, fw=0.1, fd=0.08, sides=12, grain=None):
    """Круглая дверь/окно на стене: диск key (нормаль по axis) и рамка-кольцо frame_key."""
    c, a = Vector(c), Vector(axis).normalized()
    b.lathe(c, [(r, -0.03), (r, 0.0)], key, sides=sides, axis=a, cap=True, grain=grain)
    if frame_key:
        b.lathe(c, [(r + fw, -0.02), (r + fw, fd), (r, fd), (r, -0.02)], frame_key, sides=sides, axis=a, cap=False)


def trunk(b, c, prof, sides, key, rng, jag=0.0, top_key="wood_end", bark=0.06, hollow=0.0, lean=Vector()):
    """Ствол по профилю [(r, z)]: кольца с неровной корой; верх — рваный слом (jag), закрыт
    воронкой top_key (hollow — глубина дупла в изломе). Низ не закрывается. Возвращает кольца."""
    c = Vector(c)
    phase = rng.uniform(0, math.pi)
    wob = [rng.uniform(1 - bark, 1 + bark) for _ in range(sides)]
    rings = []
    for j, (r, z) in enumerate(prof):
        ring = []
        for i in range(sides):
            a = phase + 2 * math.pi * i / sides
            rr = r * wob[(i + j) % sides]
            q = c + Vector((math.cos(a) * rr, math.sin(a) * rr, z)) + lean * z
            if j == len(prof) - 1 and jag:
                q.z += rng.uniform(-jag, jag * 0.6)
            ring.append(q)
        rings.append(ring)
    off = (b.rng.random(), b.rng.random())
    for ra, rb in zip(rings, rings[1:]):
        for i in range(sides):
            k = (i + 1) % sides
            b.poly([ra[i], ra[k], rb[k], rb[i]], key, Z, off)
    top = rings[-1]
    zc = sum(p.z for p in top) / sides
    mid = c + lean * prof[-1][1] + Z * (min(p.z for p in top) - hollow)
    mid.z = min(mid.z, zc - hollow)
    for i in range(sides):
        b.poly([top[i], top[(i + 1) % sides], mid], top_key, Z, off)
    return rings


def root_path(b, p0, ang, length, r0, rng, ground=lambda x, y: 0.0, stop=None, segs=6, key="log", sides=6):
    """Корень от p0 по направлению ang (рад) поверх поверхности ground(x, y); stop(p) — оборвать."""
    p = Vector(p0)
    for i in range(segs):
        ang += rng.uniform(-0.3, 0.3)
        r = r0 * (1 - 0.75 * i / segs)
        q = p + Vector((math.cos(ang), math.sin(ang), 0)) * (length / segs)
        q.z = ground(q.x, q.y) + r * rng.uniform(-0.6, -0.05)
        last = i == segs - 1 or (stop is not None and stop(q))
        b.log(p - (q - p).normalized() * r * 0.2, q, r, key=key, sides=sides, point=r * 2.5 if last else 0.0,
              cap=False, tip_key=key, phase=0.3 * i)
        if last:
            return
        p = q


def soot_shade(seed, base=0.55, zspan=2.4):
    """Гарь: низ темнее, пятна копоти по шуму; угли и свет не трогаем."""
    def f(p, key, n=None):
        if key.startswith("glow"):
            return (1.0, 1.0, 1.0)
        if key == "masonry":      # кладка: копоть только понизу и пятнами
            k = 0.72 + 0.28 * _smooth(p.z / 1.5)
            k *= 1 - 0.25 * _smooth(noise.noise(Vector((p.x * 0.7 + seed, p.y * 0.7, p.z * 0.9))) * 2.0)
            return (k, k, k)
        k = base + (1 - base) * _smooth(p.z / zspan)
        nz = noise.noise(Vector((p.x * 0.9 + seed, p.y * 0.9, p.z * 0.6)))
        k *= 1 - 0.35 * _smooth(nz * 2.0 + 0.2)
        if key in ("iron", "rust"):
            k *= 0.85 + 0.15 * noise.noise(Vector((p.x * 3 + seed, p.y * 3, p.z * 3)))
        return (k, k, k)
    return f


def hollow_shade(seed, z_eave):
    """Землянки: дерево и корни — мох (deadwood_shade), дёрн — пятнами, стены — темнее у земли."""
    hs = bld.house_shade(z_eave, seed=seed, moss=0.45)
    ds = bld.deadwood_shade(seed=seed, moss=0.55, z_ground=0.0)

    def f(p, key, n=None):
        if key == "log":
            return ds(p, key, n)
        if key == "turf":
            k = 0.82 + 0.18 * noise.noise(Vector((p.x * 0.7 + seed, p.y * 0.7, p.z)))
            k *= 0.8 + 0.2 * _smooth(p.z / 0.8)
            return (k, k, k)
        if key.startswith("glow"):
            return (1.0, 1.0, 1.0)
        return hs(p, key, n)
    return f


# --- Hornwood: землянки сатиров -------------------------------------------------------

class Dome:
    """Холм-землянка: полуэллипсоид (a × bb × h) с центром (cx, cy), низ на z0, срезан плоскостью
    y = y_cut спереди (там фасад)."""

    def __init__(self, cx, cy, a, bb, h, y_cut, z0=-0.15):
        self.cx, self.cy, self.a, self.bb, self.h, self.y_cut, self.z0 = cx, cy, a, bb, h, y_cut, z0

    def z(self, x, y):
        q = 1 - ((x - self.cx) / self.a) ** 2 - ((y - self.cy) / self.bb) ** 2
        return self.z0 + (self.h - self.z0) * math.sqrt(q) if q > 0 else 0.0

    def build(self, b, key, nu, nv, bump, seed):
        def P(i, j):
            th = 2 * math.pi * i / nu - math.pi / 2
            ph = (math.pi / 2) * j / nv
            x = self.cx + self.a * math.cos(ph) * math.cos(th)
            y = self.cy + self.bb * math.cos(ph) * math.sin(th)
            z = self.z0 + (self.h - self.z0) * math.sin(ph)
            if 0 < j < nv:
                r = Vector(((x - self.cx) / self.a, (y - self.cy) / self.bb, (z - self.z0) / self.h)).normalized()
                k = bump * noise.noise(Vector((x * 0.8 + seed, y * 0.8, z * 0.8))) * _smooth((y - self.y_cut) / 0.7)
                x, y, z = x + r.x * k, y + r.y * k, z + r.z * k
            cl = y < self.y_cut
            return Vector((x, max(y, self.y_cut), z)), cl
        grid = [[P(i, j) for j in range(nv + 1)] for i in range(nu)]
        off = (b.rng.random(), b.rng.random())
        for i in range(nu):
            k = (i + 1) % nu
            for j in range(nv):
                q = [grid[i][j], grid[k][j], grid[k][j + 1], grid[i][j + 1]]
                if all(c for _, c in q):
                    continue
                b.poly([p for p, _ in q], key, X, off)

    def section(self, n=10, grow=1.04):
        """Сечение холма плоскостью фасада: [(x, z)] от левого низа через верх к правому."""
        d = (self.y_cut - self.cy) / self.bb
        u0 = abs(d)
        pts = []
        for i in range(n + 1):
            u = 1 - (1 - u0) * i / n                     # cos φ: от низа (1) к верху (u0)
            s = d / u
            x = self.a * u * math.sqrt(max(0.0, 1 - s * s))
            z = self.z0 + (self.h - self.z0) * math.sqrt(max(0.0, 1 - u * u))
            pts.append((x * grow, z * grow if z > 0 else z))
        left = [(-x, z) for x, z in pts]
        right = [(x, z) for x, z in reversed(pts[:-1])]
        return left + right


def satyr_facade(b, y, top, rng, detail, lit=True, half=1.55):
    """Деревянный фасад землянки: стойки, перемычка, круглая дверь с рамой и полосами, круглые окна,
    ступени-плиты. y — плоскость фасада, top(x) — высота сечения."""
    n = -Y
    zl = 1.92
    for sx in (-1, 1):
        b.aabox((sx * half - 0.11, y - 0.16, -0.1), (sx * half + 0.11, y + 0.06, zl), "timber", skip=("-z",), grain=Z)
    b.aabox((-half - 0.45, y - 0.22, zl), (half + 0.45, y + 0.1, zl + 0.22), "timber", grain=X)
    if detail:
        for sx in (-1, 1):   # подкосы под перемычкой
            b.beam(Vector((sx * half, y - 0.1, zl - 0.45)), Vector((sx * (half - 0.45), y - 0.1, zl)), 0.1, 0.08,
                   n, "timber")
    # дверь
    dc = Vector((0, y - 0.05, 0.82))
    ring_disc(b, dc, n, 0.7, "planks", "timber", fw=0.13, fd=0.1, sides=16 if detail else 10, grain=Z)
    if detail:
        for z in (0.5, 1.12):
            hw = math.sqrt(max(0.0, 0.7 ** 2 - (z - 0.82) ** 2)) - 0.08
            b.aabox((-hw, y - 0.1, z - 0.035), (hw * 0.4, y - 0.06, z + 0.035), "iron", skip=("+y",))
        b.lathe(dc + n * 0.08 + X * 0.38, [(0.06, 0), (0.06, 0.03)], "iron", sides=6, axis=n, cap=False)
    # окна
    for sx in (-1, 1):
        wc = Vector((sx * 1.05, y - 0.04, 1.18))
        ring_disc(b, wc, n, 0.26, "glow" if (lit and sx < 0) else "window", "timber", fw=0.08, sides=10 if detail else 8)
        if detail:
            b.aabox((wc.x - 0.02, y - 0.1, wc.z - 0.26), (wc.x + 0.02, y - 0.07, wc.z + 0.26), "timber", skip=("+y",))
            b.aabox((wc.x - 0.26, y - 0.1, wc.z - 0.02), (wc.x + 0.26, y - 0.07, wc.z + 0.02), "timber", skip=("+y",))
    # плиты дорожки
    for i, (x, dy, s) in enumerate(((0.05, -0.55, 0.42), (-0.25, -1.25, 0.36), (0.2, -1.9, 0.33),
                                    (-0.1, -2.5, 0.3))):
        if not detail and i > 1:
            break
        a = rng.uniform(0, math.pi)
        pts = [Vector((x + math.cos(a + k * 2 * math.pi / 6) * s * rng.uniform(0.8, 1.1),
                       y + dy + math.sin(a + k * 2 * math.pi / 6) * s * rng.uniform(0.7, 1.0), 0.05))
               for k in range(6)]
        prism(b, pts, 0.12, "cobble")


def satyr_hollow_01(detail):
    rng = random.Random(801)
    b = bld.Builder(801)
    d = Dome(0.0, 0.9, 3.3, 2.9, 2.8, -1.0)
    d.build(b, "turf", 18 if detail else 12, 6 if detail else 4, 0.16, 0.3)
    sec = d.section(10 if detail else 6)
    b.poly_dir([Vector((x, d.y_cut + 0.02, z)) for x, z in sec], "planks", -Y, grain=Z)
    satyr_facade(b, d.y_cut, None, rng, detail)
    # обломанный старый дуб за холмом и его корни поверх
    tc = Vector((-0.7, 2.6, 0.0))
    prof = [(1.45, -0.3), (1.12, 0.5), (0.95, 1.6), (0.86, 3.0), (0.8, 4.3)]
    if not detail:
        prof = [prof[0], prof[1], prof[3], prof[4]]
    trunk(b, tc, prof, 12 if detail else 8, "log", rng, jag=0.4, hollow=0.6, top_key="timber")
    for a, z, L in ((0.6, 3.7, 1.6), (2.6, 3.3, 1.2)) if detail else ((0.6, 3.7, 1.4),):
        dvec = Vector((math.cos(a), math.sin(a), 0.9)).normalized()
        p0 = tc + Z * z + Vector((math.cos(a), math.sin(a), 0)) * 0.6
        b.log(p0, p0 + dvec * L, 0.3, key="log", sides=7 if detail else 5, point=0.25, tip_key="timber")
    stop = lambda q: q.y < d.y_cut + 0.25 and abs(q.x) < 2.1  # noqa: E731

    def ground(x, y):
        return max(d.z(x, y), 0.0)
    roots = [(-2.2, 3.2, 0.26), (-1.55, 2.6, 0.24), (-0.9, 3.4, 0.3), (-0.2, 2.2, 0.22), (2.6, 2.5, 0.22),
             (3.6, 2.2, 0.2), (1.2, 3.0, 0.2)]
    for k, (ang, L, r0) in enumerate(roots):
        if not detail and k % 2:
            continue
        p0 = tc + Vector((math.cos(ang), math.sin(ang), 0)) * 0.95
        p0.z = ground(p0.x, p0.y) + 0.3
        root_path(b, p0, ang, L, r0, rng, ground, stop, segs=6 if detail else 3, sides=6 if detail else 4)
    # труба
    cx, cy = 1.1, 0.9
    zg = d.z(cx, cy)
    b.aabox((cx - 0.3, cy - 0.3, zg - 0.4), (cx + 0.3, cy + 0.3, zg + 0.75), "masonry", skip=("-z",))
    b.aabox((cx - 0.36, cy - 0.36, zg + 0.75), (cx + 0.36, cy + 0.36, zg + 0.88), "masonry", skip=("-z",))
    # камни у подножия
    if detail:
        for x, y, s in ((2.6, -0.7, 0.42), (3.1, -0.1, 0.3), (-2.8, -0.55, 0.36), (-3.2, 0.3, 0.26), (2.0, -1.4, 0.2)):
            rock(b, (x, y, -0.05), s, rng)
        pt.barrel(b, (1.85, -1.45, 0), h=0.6, r=0.22, sides=8)
    return b.build("sh1", shade=hollow_shade(0.8, z_eave=2.0))


def satyr_hollow_02(detail):
    rng = random.Random(802)
    b = bld.Builder(802)
    prof = [(2.35, -0.3), (1.8, 0.45), (1.62, 1.4), (1.52, 2.8), (1.46, 4.15)]

    def r_at(z):
        for (r0, z0), (r1, z1) in zip(prof, prof[1:]):
            if z0 <= z <= z1:
                return r0 + (r1 - r0) * (z - z0) / (z1 - z0)
        return prof[-1][0]
    sides = 16 if detail else 10
    trunk(b, (0, 0, 0), prof if detail else [prof[0], prof[1], prof[3], prof[4]], sides, "log", rng,
          bark=0.05, top_key="log")
    # дверь и окна на стволе
    rd = r_at(0.8)
    ring_disc(b, (0, -rd - 0.06, 0.8), -Y, 0.62, "planks", "timber", fw=0.13, fd=0.12, sides=14 if detail else 10,
              grain=Z)
    if detail:
        for z in (0.52, 1.08):
            b.aabox((-0.5, -rd - 0.13, z - 0.035), (0.2, -rd - 0.09, z + 0.035), "iron", skip=("+y",))
    for ang, z, r, lit in ((-0.95, 1.75, 0.27, True), (0.75, 2.7, 0.24, False), (2.5, 1.9, 0.25, True)):
        if not detail and ang > 2:
            continue
        rr = r_at(z)
        a = Vector((math.cos(ang - math.pi / 2), math.sin(ang - math.pi / 2), 0))
        ring_disc(b, a * (rr + 0.03) + Z * z, a, r, "glow" if lit else "window", "timber", fw=0.08,
                  sides=10 if detail else 8)
    # крыша-шапка: солома, свес за ствол
    roof = [(2.15, 3.92), (1.95, 4.2), (1.3, 5.0), (0.6, 5.85), (0.12, 6.45), (0.0, 6.6)]
    b.lathe(Vector(), roof if detail else [roof[0], roof[2], roof[4], roof[5]], "thatch", sides=sides,
            phase=0.2, cap=False)
    b.poly_dir([Vector((math.cos(2 * math.pi * i / sides + 0.2) * 2.15, math.sin(2 * math.pi * i / sides + 0.2) * 2.15,
                        3.92)) for i in range(sides)], "thatch", -Z)
    # труба сквозь скат
    b.aabox((0.75, 0.55, 4.3), (1.2, 1.0, 6.15), "masonry", skip=("-z",))
    b.aabox((0.7, 0.5, 6.15), (1.25, 1.05, 6.27), "masonry", skip=("-z",))
    # корни веером, кроме входа
    for k, ang in enumerate((0.25, 0.95, 1.65, 2.35, 3.05, 3.7, -0.45 + 2 * math.pi)):
        if not detail and k % 2:
            continue
        a = ang
        if abs(math.atan2(math.sin(a + math.pi / 2), math.cos(a + math.pi / 2))) < 0.55:
            continue
        p0 = Vector((math.cos(a) * 1.9, math.sin(a) * 1.9, 0.05))
        root_path(b, p0, a, rng.uniform(1.6, 2.4), 0.26, rng, segs=5 if detail else 3, sides=6 if detail else 4)
    # плиты, поленница, фонарь
    for i, (x, y, s) in enumerate(((0.0, -2.45, 0.4), (0.35, -3.1, 0.33), (-0.15, -3.7, 0.3))):
        if not detail and i:
            break
        pts = [Vector((x + math.cos(k * math.pi / 3 + i) * s, y + math.sin(k * math.pi / 3 + i) * s * 0.8, 0.05))
               for k in range(6)]
        prism(b, pts, 0.12, "cobble")
    if detail:
        for i in range(3):
            for j in range(3 - i):
                y0 = -0.9 + j * 0.27 + i * 0.135
                b.log(Vector((2.45, y0, 0.13 + i * 0.24)), Vector((3.25, y0, 0.13 + i * 0.24)), 0.12, sides=6,
                      tip_key="wood_end")
        post = Vector((-1.05, -2.05, 0))
        b.log(post, post + Z * 1.6, 0.06, key="timber", sides=4, tip_key="timber")
        b.log(post + Z * 1.55, post + Z * 1.55 + X * 0.35, 0.03, key="timber", sides=4)
        pt.lantern(b, post + Z * 1.12 + X * 0.3, s=0.9)
        rock(b, (2.4, 1.2, -0.05), 0.4, rng)
        rock(b, (-2.6, 0.8, -0.05), 0.3, rng)
    return b.build("sh2", shade=hollow_shade(1.7, z_eave=3.9))


@asset
def bld_satyr_hollow_01():
    return lods(satyr_hollow_01)


@asset
def bld_satyr_hollow_02():
    return lods(satyr_hollow_02)


# --- Hornwood: лагерь охотников -------------------------------------------------------------

def canvas(b, quad, nu, nv, sag, rng, key="cloth", both=False, hem=None):
    """Полог по четырём углам quad (a, b, c, d: a-b — нижний край, d-c — верхний): сетка с прогибом
    к середине и складками. both — двусторонний (видно снизу). hem(u) -> сдвиг нижнего края вниз (фестон)."""
    a, bb, c, d = [Vector(p) for p in quad]
    n = (bb - a).cross(d - a).normalized()
    if n.z < 0:
        n = -n
    seed = rng.random() * 50

    def P(u, v):
        p = (a.lerp(bb, u)).lerp(d.lerp(c, u), v)
        p += -n * sag * math.sin(math.pi * u) * math.sin(math.pi * min(v * 1.3, 1.0))
        p += n * 0.03 * noise.noise(Vector((u * 4 + seed, v * 3, 0)))
        if hem and v == 0:
            p -= Z * hem(u)
        return p
    G = [[P(i / nu, j / nv) for j in range(nv + 1)] for i in range(nu + 1)]
    for i in range(nu):
        for j in range(nv):
            q = [G[i][j], G[i + 1][j], G[i + 1][j + 1], G[i][j + 1]]
            b.poly_dir(q, key, n, grain=bb - a)
            if both:
                b.poly_dir(q, key, -n, grain=bb - a)
    return G


def cloth_shade(seed):
    """Палатки: ткань светлее вверху, грязь у земли, пятна и потёки; дерево — как у домов."""
    hs = bld.house_shade(1e3, seed=seed, moss=0.0)

    def f(p, key, n=None):
        if key != "cloth":
            return hs(p, key, n)
        k = 0.7 + 0.3 * _smooth(p.z / 0.9)
        k *= 0.86 + 0.14 * noise.noise(Vector((p.x * 1.7 + seed, p.y * 1.7, p.z * 2.5)))
        return (k, k * 0.98, k * 0.95)
    return f


def guy(b, top, peg):
    top, peg = Vector(top), Vector(peg)
    b.log(top, peg, 0.012, key="timber", sides=3, cap=False)
    b.log(peg - Z * 0.05, peg + Z * 0.14, 0.025, key="timber", sides=4)


def crate(b, c, s, rot, key="planks"):
    t = Vector((math.cos(rot), math.sin(rot), 0))
    n = Vector((-t.y, t.x, 0))
    o = Vector(c) - t * s / 2 - n * s / 2
    b.box(o, t * s, n * s, Z * s * 0.8, key, skip=("-z",), grain=t)
    b.box(o + Z * s * 0.8 - t * 0.02 - n * 0.02, t * (s + 0.04), n * (s + 0.04), Z * 0.05, "timber", skip=("-z",),
          grain=t)


def sack(b, c, s, rng):
    c = Vector(c)
    prof = [(s * 0.7, 0.0), (s * 0.86, s * 0.25), (s * 0.84, s * 0.6), (s * 0.62, s * 0.9), (s * 0.2, s * 1.05),
            (s * 0.12, s * 1.1), (s * 0.18, s * 1.25), (0.0, s * 1.27)]
    b.lathe(c, prof, "cloth", sides=7, phase=rng.random(), cap=False)
    b.lathe(c + Z * s * 1.06, [(s * 0.15, 0), (s * 0.15, s * 0.05)], "timber", sides=5, cap=False)   # завязка


@asset
def bld_tent_01():
    """Навес: конёк на двух шестах спереди, полог уходит назад к земле, спереди — короткий фестон."""
    rng = random.Random(811)
    b = bld.Builder(811)
    hx, yf, zr, yb = 1.35, -0.75, 1.95, 1.35
    for sx in (-1, 1):
        b.log(Vector((sx * hx, yf, -0.1)), Vector((sx * hx, yf, zr + 0.28)), 0.045, key="timber", sides=5)
        b.log(Vector((sx * hx, yb + 0.15, -0.1)), Vector((sx * hx * 0.98, yb - 0.1, 0.55)), 0.035, key="timber", sides=4)
    b.log(Vector((-hx - 0.2, yf, zr)), Vector((hx + 0.2, yf, zr)), 0.04, key="timber", sides=5, cap=True)
    canvas(b, [(-hx - 0.08, yb, 0.05), (hx + 0.08, yb, 0.05), (hx + 0.08, yf, zr + 0.04), (-hx - 0.08, yf, zr + 0.04)],
           6, 4, 0.12, rng, both=True)
    scallop = lambda u: 0.1 * abs(math.sin(u * math.pi * 5))  # noqa: E731
    canvas(b, [(-hx - 0.08, yf - 0.55, zr - 0.42), (hx + 0.08, yf - 0.55, zr - 0.42), (hx + 0.08, yf, zr + 0.04),
               (-hx - 0.08, yf, zr + 0.04)], 10, 1, 0.04, rng, both=True, hem=scallop)
    # боковина справа: треугольный полог от конька до земли
    p, q, r = Vector((hx + 0.08, yf, zr)), Vector((hx + 0.12, yb, 0.03)), Vector((hx + 0.3, yf - 0.1, 0.03))
    for i in range(3):
        t0, t1 = i / 3, (i + 1) / 3
        b.poly_dir([p.lerp(q, t0), p.lerp(q, t1), p.lerp(r, t1), p.lerp(r, t0)], "cloth", X)
        b.poly_dir([p.lerp(q, t0), p.lerp(q, t1), p.lerp(r, t1), p.lerp(r, t0)], "cloth", -X)
    for sx in (-1, 1):
        guy(b, (sx * hx, yf, zr + 0.2), (sx * (hx + 0.9), yf - 1.3, 0))
    # внутри и рядом: ящики, мешки, скатка
    crate(b, (-0.6, 0.45, 0), 0.55, 0.1)
    crate(b, (0.35, 0.65, 0), 0.5, -0.2)
    crate(b, (-2.15, -0.35, 0), 0.6, 0.3)
    crate(b, (-2.1, -0.4, 0.48), 0.42, 0.6)
    crate(b, (2.25, 0.4, 0), 0.62, -0.15)
    sack(b, (-1.65, -0.95, 0), 0.32, rng)
    sack(b, (1.85, -0.35, 0), 0.3, rng)
    b.lathe(Vector((0.95, 0.4, 0.16)), [(0.16, -0.5), (0.16, 0.5)], "cloth", sides=7, axis=Y, cap=True)  # скатка
    return b.build("tent1", shade=cloth_shade(1.1)), {}


@asset
def bld_tent_02():
    """Двускатная палатка: конёк по Y, вход спереди (−Y), левый полог откинут; задний щипец закрыт."""
    rng = random.Random(812)
    b = bld.Builder(812)
    L, hw, zr = 1.5, 1.15, 1.7
    for sy in (-1, 1):
        b.log(Vector((0, sy * L, -0.1)), Vector((0, sy * L, zr + 0.25)), 0.04, key="timber", sides=5)
    b.log(Vector((0, -L - 0.25, zr)), Vector((0, L + 0.25, zr)), 0.035, key="timber", sides=5, cap=True)
    for sx in (-1, 1):
        canvas(b, [(sx * (hw + 0.1), -L - 0.05, 0.03), (sx * (hw + 0.1), L + 0.05, 0.03), (0, L + 0.05, zr + 0.03),
                   (0, -L - 0.05, zr + 0.03)], 5, 3, 0.09, rng, both=True)
    # задний щипец
    b.poly_dir([Vector((-hw, L, 0.03)), Vector((hw, L, 0.03)), Vector((0, L, zr))], "cloth", Y)
    b.poly_dir([Vector((-hw, L, 0.03)), Vector((hw, L, 0.03)), Vector((0, L, zr))], "cloth", -Y)
    # передний: правая половина закрыта, левая откинута на скат
    b.poly_dir([Vector((0, -L, 0.03)), Vector((hw, -L, 0.03)), Vector((0, -L, zr))], "cloth", -Y)
    b.poly_dir([Vector((0, -L, 0.03)), Vector((hw, -L, 0.03)), Vector((0, -L, zr))], "cloth", Y)
    flap = [Vector((0, -L, zr)), Vector((-hw * 0.95, -L - 0.05, 0.25)), Vector((-hw - 0.35, -L + 0.45, 0.35))]
    b.poly_dir(flap, "cloth", -Y - X)
    b.poly_dir(flap, "cloth", Y + X)
    b.aabox((-0.95, -L + 0.05, 0.0), (0.95, L - 0.05, 0.02), "void", skip=("-z",))     # тень внутри
    b.lathe(Vector((0.4, 0.2, 0.13)), [(0.13, -0.85), (0.13, 0.85)], "cloth", sides=6, axis=Y, cap=True)  # скатка
    for sy in (-1, 1):
        guy(b, (0, sy * (L + 0.2), zr + 0.18), (0, sy * (L + 1.1), 0))
        for sx in (-1, 1):
            b.log(Vector((sx * (hw + 0.12), sy * L * 0.9, 0.04)), Vector((sx * (hw + 0.12), sy * L * 0.9, 0.2)), 0.02,
                  key="timber", sides=4)
    crate(b, (1.7, -1.0, 0), 0.5, 0.25)
    sack(b, (1.65, -0.35, 0), 0.28, rng)
    return b.build("tent2", shade=cloth_shade(2.3)), {}


def ram_skull(b, c, s, rng, facing=-Y):
    """Череп с двумя витыми рогами; c — точка подвеса (затылок), череп висит вниз мордой к facing."""
    c, f = Vector(c), Vector(facing).normalized()
    side = f.cross(Z).normalized()
    b.lathe(c - Z * 0.02 * s, [(0.08 * s, 0), (0.1 * s, 0.08 * s), (0.065 * s, 0.2 * s), (0.035 * s, 0.28 * s),
                               (0.0, 0.3 * s)], "bone", sides=7, axis=(-Z * 0.7 + f * 0.7).normalized(), cap=False)
    for sg in (-1, 1):
        p = c + side * sg * 0.08 * s
        prev = p
        turns, n = 1.15, 9
        for i in range(1, n + 1):
            t = i / n
            a = t * turns * 2 * math.pi
            rad = 0.21 * s * (1 - 0.5 * t)
            q = p + side * sg * (0.05 * s + 0.12 * s * t) + (Z * math.sin(a) - f * (1 - math.cos(a))) * rad
            r = 0.07 * s * (1 - 0.75 * t)
            b.log(prev, q, r, key="bone", sides=5, point=0.04 * s if i == n else 0.0, cap=False, tip_key="bone",
                  phase=0.4 * i)
            prev = q


@asset
def prop_trophy_rack_01():
    rng = random.Random(821)
    b = bld.Builder(821)
    H, hx = 1.65, 1.05
    for sx in (-1, 1):       # козлы на торцах
        for sy in (-1, 1):
            b.log(Vector((sx * hx, sy * 0.42, -0.05)), Vector((sx * hx, -sy * 0.08, H + 0.12)), 0.045, key="timber",
                  sides=5)
        b.log(Vector((sx * hx, -0.34, 0.45)), Vector((sx * hx, 0.34, 0.45)), 0.03, key="timber", sides=4)
    b.log(Vector((-hx - 0.25, 0, H)), Vector((hx + 0.25, 0, H)), 0.055, key="timber", sides=6)
    b.log(Vector((-hx, 0, 0.45)), Vector((hx, 0, 0.45)), 0.035, key="timber", sides=5)
    for x, s in ((-0.55, 0.9), (0.05, 1.0), (0.62, 0.85)):
        top = Vector((x, -0.05, H - 0.06))
        b.log(Vector((x, 0, H)), top - Z * 0.12, 0.01, key="timber", sides=3, cap=False)    # бечёвка
        ram_skull(b, top - Z * 0.12, s, rng)
    # связка прямых рогов и рог на земле
    for k in range(3):
        a = Vector((0.85 + 0.05 * k, 0.03 * k, H - 0.1))
        b.log(a, a + Vector((0.06 * (k - 1), -0.05, -0.55 - 0.08 * k)), 0.035, key="bone", sides=5, point=0.12,
              cap=False, tip_key="bone")
    b.log(Vector((-0.3, -0.75, 0.04)), Vector((0.25, -0.9, 0.1)), 0.05, key="bone", sides=5, point=0.2, cap=False,
          tip_key="bone")
    ds = bld.deadwood_shade(seed=2.1, moss=0.0)

    def shade(p, key, n=None):
        if key == "bone":     # старая кость: желтее и темнее к концам, грязь
            k = 0.52 + 0.1 * noise.noise(Vector((p.x * 6, p.y * 6, p.z * 6)))
            return (k, k * 0.96, k * 0.88)
        return ds(p, key, n)
    return b.build("rack", shade=shade), {}


@asset
def prop_chalice_01():
    b = bld.Builder(831)
    prof = [(0.34, 0.0), (0.34, 0.07), (0.24, 0.12), (0.12, 0.2), (0.1, 0.38), (0.15, 0.46), (0.36, 0.58),
            (0.44, 0.74), (0.45, 0.8), (0.39, 0.8), (0.33, 0.7), (0.2, 0.62), (0.0, 0.6)]
    b.lathe(Vector(), prof, "ruin", sides=14, cap=False)
    disc(b, (0, 0, 0.73), Z, 0.355, "mirror", sides=14)
    return b.build("chal", shade=bld.ruin_shade(seed=3.3, moss=0.7)), {}


# --- Rimewater -------------------------------------------------------------------------

HUSK = dict(L=2.9, W=2.0, H=0.92, n=10, over=0.14)


def husk(b, rng, detail=True, broken=None, legs=True, leg_broken=()):
    """Панцирь Husk вдоль X, голова к +X: 10 пластин внахлёст (задний край каждой лежит на следующей),
    сечение — низкий купол с отогнутыми краями; внутри пусто. broken — {пластина: (i0, i1)}: проломы
    сверху (дуги сечения i0..i1 не строятся)."""
    L, W, H, n_pl, over = HUSK["L"], HUSK["W"], HUSK["H"], HUSK["n"], HUSK["over"]
    broken = broken or {}
    th_n = 10
    x0 = -L / 2
    step = L / n_pl
    for k in range(n_pl):
        t = (k + 0.5) / n_pl
        sc = 0.5 + 0.5 * math.sin(math.pi * (0.1 + 0.84 * t)) ** 0.7     # шире в середине
        xa, xb = x0 + k * step - over, x0 + (k + 1) * step
        outer, inner = [], []
        for i in range(th_n + 1):
            th = -0.22 + (math.pi + 0.44) * i / th_n
            sn = math.sin(th)
            y = math.cos(th) * W / 2 * sc * (1.0 if sn >= 0 else 1.06)
            z = H * sc * max(sn, 0.0) ** 0.75 + 0.03
            if 0 < i < th_n:        # шершавый хитин
                z += 0.035 * noise.noise(Vector((k * 1.7 + 0.3, i * 0.9, 0.5)))
            outer.append((y, z))
            inner.append((y * 0.9, max((z - 0.03) * 0.88, 0.0) + 0.03))
        ga = 1.05     # задний край чуть шире и выше: ложится на следующую пластину
        A = [Vector((xa, y * ga, z * ga + 0.05)) for y, z in outer]
        B = [Vector((xb, y, z)) for y, z in outer]
        Ai = [Vector((xa, y * ga, z * ga + 0.05)) for y, z in inner]
        Bi = [Vector((xb, y, z)) for y, z in inner]
        gap = broken.get(k)
        for i in range(th_n):
            if gap and gap[0] <= i <= gap[1]:
                continue
            mid = (A[i] + A[i + 1]) / 2
            radial = Vector((0, mid.y, mid.z))
            b.poly_dir([A[i], A[i + 1], B[i + 1], B[i]], "chitin", radial, grain=Y)
            b.poly_dir([Ai[i], Ai[i + 1], Bi[i + 1], Bi[i]], "chitin", -radial, grain=Y)
            b.poly_dir([A[i], A[i + 1], Ai[i + 1], Ai[i]], "chitin", -X)
            if detail and (k == n_pl - 1 or gap or broken.get(k + 1)):
                b.poly_dir([B[i], B[i + 1], Bi[i + 1], Bi[i]], "chitin", X)
        for e in (0, th_n):
            b.poly_dir([A[e], B[e], Bi[e], Ai[e]], "chitin", Vector((0, A[e].y, 0)))
        if gap:          # рваные торцы пролома
            for e in (gap[0], gap[1] + 1):
                b.poly_dir([A[e], B[e], Bi[e], Ai[e]], "chitin", Vector((0, -A[e].z, A[e].y)) * (1 if e == gap[0] else -1))
    b.poly_dir([Vector((x0 + 0.1, -W * 0.36, 0.02)), Vector((x0 + L - 0.1, -W * 0.36, 0.02)),
                Vector((x0 + L - 0.1, W * 0.36, 0.02)), Vector((x0 + 0.1, W * 0.36, 0.02))], "void", Z)   # пусто внутри
    # голова: плоский щиток, пустые глазницы, жвалы, усы
    hx = x0 + L
    head = [(0.62, 0.0), (0.6, 0.12), (0.52, 0.26), (0.36, 0.36), (0.16, 0.41), (0.0, 0.42)]
    b.lathe(Vector((hx - 0.08, 0, 0.03)), head, "chitin", sides=12 if detail else 8,
            axis=(X * 0.7 + Z * 0.7).normalized(), cap=False)
    for sg in (-1, 1):
        disc(b, Vector((hx + 0.33, sg * 0.24, 0.3)), X + Z * 0.5 + Y * sg * 0.5, 0.1, "void", sides=7)
        m0 = Vector((hx + 0.45, sg * 0.16, 0.08))
        b.log(m0, m0 + Vector((0.3, -sg * 0.06, -0.03)), 0.045, key="chitin", sides=5, point=0.2, cap=False,
              tip_key="chitin")
        if detail and legs:       # ус: две дуги вперёд и в сторону (у зарытого — нет)
            a0 = Vector((hx + 0.38, sg * 0.3, 0.32))
            a1 = a0 + Vector((0.45, sg * 0.3, 0.12))
            a2 = a1 + Vector((0.4, sg * 0.45, -0.25))
            b.log(a0, a1, 0.022, key="chitin", sides=4, cap=False)
            b.log(a1, a2, 0.018, key="chitin", sides=4, point=0.1, cap=False, tip_key="chitin")
    # хвостовые придатки
    for sg in (-1, 1):
        t0 = Vector((x0 - 0.05, sg * 0.25, 0.08))
        b.log(t0, t0 + Vector((-0.4, sg * 0.18, -0.03)), 0.05, key="chitin", sides=5, point=0.15, cap=False,
              tip_key="chitin")
    if not legs:
        return
    for k in range(6):
        for sg in (-1, 1):
            x = x0 + 0.55 + k * 0.4
            hip = Vector((x, sg * W * 0.4, 0.1))
            knee = Vector((x + 0.06 * (k - 2.5), sg * (W * 0.5 + 0.35), 0.42))
            ankle = Vector((x + 0.14 * (k - 2.5), sg * (W * 0.5 + 0.75), 0.2))
            foot = Vector((x + 0.2 * (k - 2.5), sg * (W * 0.5 + 0.9), 0.0))
            sd = 5 if detail else 4
            b.log(hip, knee, 0.06, key="chitin", sides=sd, cap=False)
            if (k, sg) in leg_broken:
                b.log(knee, knee.lerp(ankle, 0.5), 0.05, key="chitin", sides=sd, point=0.05, tip_key="bone")
                continue
            b.log(knee, ankle, 0.05, key="chitin", sides=sd, cap=False)
            b.log(ankle, foot, 0.04, key="chitin", sides=sd, point=0.08, tip_key="chitin")


def husk_shade(seed):
    """Хитин: внутри (нормаль к оси) темно; на каждой пластине передний край в тени под соседней;
    к земле темнее; пятна."""
    L, n_pl, over = HUSK["L"], HUSK["n"], HUSK["over"]
    step = L / n_pl

    def f(p, key, n=None):
        if key != "chitin":
            return (1.0, 1.0, 1.0)
        radial = Vector((0, p.y, p.z - 0.15))
        k = 0.62 + 0.38 * _smooth((p.z + 0.2) / 1.0)
        u = ((p.x + L / 2 + over) / step) % 1.0
        k *= 1.0 - 0.3 * _smooth((u - 0.7) / 0.3)
        if n is not None and radial.length > 1e-3 and n.dot(radial.normalized()) < -0.2:
            k *= 0.36
        k *= 0.86 + 0.14 * noise.noise(Vector((p.x * 2.2 + seed, p.y * 2.2, p.z * 2.2)))
        return (k, k, k * 0.96)
    return f


@asset
def prop_husk_shell_01():
    part = bld.Builder(841)
    husk(part, random.Random(841), leg_broken={(1, 1), (3, -1), (4, 1), (5, -1)})
    b = bld.Builder(841)
    pt.merge(b, part, Matrix.Translation((0, 0, -0.1)))     # лежит, чуть просел в снег
    pt.recenter(b)
    return b.build("husk1", shade=husk_shade(0.4)), {"pivot": "origin"}


@asset
def prop_husk_shell_02():
    """Полузарытый: нос вниз на 20°, крен 14°, утоплен на ~40 % высоты; в двух пластинах пролом."""
    part = bld.Builder(842)
    husk(part, random.Random(842), broken={4: (4, 7), 5: (3, 6), 6: (5, 6)}, legs=False)
    b = bld.Builder(842)
    m = Matrix.Translation((0, 0, -0.2)) @ Matrix.Rotation(math.radians(14), 4, "X") @ \
        Matrix.Rotation(math.radians(20), 4, "Y")
    pt.merge(b, part, m)
    pt.recenter(b)
    return b.build("husk2", shade=husk_shade(1.2)), {"pivot": "origin"}


def bell(b, c, s=1.0):
    """Колокол: c — точка подвеса (верх)."""
    c = Vector(c)
    prof = [(0.3 * s, 0.07 * s), (0.42 * s, 0.0), (0.4 * s, 0.07 * s), (0.32 * s, 0.2 * s), (0.27 * s, 0.45 * s),
            (0.26 * s, 0.6 * s), (0.2 * s, 0.7 * s), (0.0, 0.73 * s)]
    b.lathe(c - Z * 0.73 * s, prof, "bronze", sides=12, cap=False)
    b.aabox(c + Vector((-0.12, -0.05, -0.02)) * s, c + Vector((0.12, 0.05, 0.14)) * s, "iron")


def bell_spire(detail):
    rng = random.Random(851)
    b = bld.Builder(851)
    w = 2.8
    hw = w / 2
    zb, zs1 = -2.4, 3.0
    zb2 = zs1 + 0.24
    ztop = zb2 + 2.5
    b.aabox((-hw, -hw, zb), (hw, hw, zs1), "masonry", skip=("-z", "+z"))
    if detail:
        for cx, cy, da, db in ((-hw, -hw, X, Y), (hw, -hw, Y, -X), (hw, hw, -X, -Y), (-hw, hw, -Y, X)):
            b.quoins((cx, cy, 0), da, db, -0.3, zs1, size=0.42, out=0.05)
    # дверь, наполовину ушедшая под лёд, и бойницы
    arch_poly(b, (0, -hw, 0), X, -Y, 1.2, -1.6, 0.75, "void", off=0.015)
    arch_trim(b, (0, -hw, 0), X, -Y, 1.2, -1.6, 0.75, wd=0.18 if detail else 0.14, out=0.07)
    for n, t in ((X, Y), (-X, -Y), (Y, -X)):
        arch_poly(b, n * hw, t, n, 0.32, 1.5, 2.25, "void", off=0.015, seg=3)
    b.aabox((-hw - 0.12, -hw - 0.12, zs1), (hw + 0.12, hw + 0.12, zb2), "masonry")
    # звонница
    for n, t in ((-Y, X), (X, Y), (Y, -X), (-X, -Y)):
        arch_wall(b, n * hw, t, n, w, zb2, ztop, 1.5, zb2 + 1.05, 0.45, seg=5 if detail else 3)
    b.aabox((-hw - 0.18, -hw - 0.18, ztop), (hw + 0.18, hw + 0.18, ztop + 0.2), "masonry")
    # щипцы над арками
    zg = ztop + 0.2
    for n, t in ((-Y, X), (X, Y), (Y, -X), (-X, -Y)):
        o = n * (hw + 0.05)
        prof = [(-0.95, 0.0), (0.95, 0.0), (0.0, 1.15)]
        tri = [o + t * x + Z * (zg + z) for x, z in prof]
        b.poly_dir(tri, "masonry", n)
        for (xa, za), (xb, zb_) in ((prof[0], prof[2]), (prof[2], prof[1])):
            pa, pb = o + t * xa + Z * (zg + za), o + t * xb + Z * (zg + zb_)
            b.poly_dir([pa, pb, pb - n * 1.0, pa - n * 1.0], "slate", Z + n * 0.3)
        if detail:
            ring_disc(b, o + Z * (zg + 0.45) + n * 0.01, n, 0.17, "void", "masonry", fw=0.06, sides=8)
    # пинакли на углах
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = Vector((sx * (hw - 0.05), sy * (hw - 0.05), 0))
            b.aabox(c + Vector((-0.2, -0.2, ztop - 0.6)), c + Vector((0.2, 0.2, ztop + 0.55)), "masonry", skip=("-z",))
            b.pyramid((c.x, c.y), 0.22, 0.22, ztop + 0.55, 0.85, "masonry", th=0.05)
    # шпиль и навершие
    b.pyramid((0, 0), hw - 0.08, hw - 0.08, zg - 0.05, 4.2, "slate", th=0.12)
    tip = zg - 0.05 + 4.2
    b.lathe(Vector((0, 0, tip - 0.1)), [(0.07, 0), (0.1, 0.12), (0.06, 0.24), (0.02, 0.26), (0.02, 0.8), (0.0, 0.85)],
            "iron", sides=6, cap=False)
    # колокол на кронштейне справа (как в рефе) и обломок балки внутри
    zk = zb2 + 1.35
    b.beam(Vector((hw, 0, zk)), Vector((hw + 1.25, 0, zk)), 0.09, 0.09, Y, "iron")
    b.beam(Vector((hw, 0, zk - 0.85)), Vector((hw + 0.85, 0, zk - 0.04)), 0.07, 0.07, Y, "iron")
    if detail:
        b.lathe(Vector((hw + 0.42, 0, zk - 0.26)), [(0.2, -0.03), (0.24, -0.03), (0.24, 0.03), (0.2, 0.03)], "iron",
                sides=10, axis=Y, cap=False)
    bell(b, (hw + 1.05, 0, zk - 0.05), s=1.0)
    b.log(Vector((-hw + 0.3, -0.2, zb2 + 1.4)), Vector((0.2, 0.3, zb2 + 0.1)), 0.09, key="timber", sides=4,
          point=0.15, tip_key="wood_end")
    # льдины, вздыбленные у основания
    n_ice = 12 if detail else 6
    for k in range(n_ice):
        if detail and k in (3, 8):
            continue                     # разрывы в кольце
        a = 2 * math.pi * (k + rng.uniform(-0.35, 0.35)) / n_ice
        d0 = hw + rng.uniform(-0.1, 0.9)
        size = rng.uniform(0.35, 1.0)
        tilt = math.radians(rng.uniform(4, 30))
        rad = Vector((math.cos(a), math.sin(a), 0))
        tan = Vector((-rad.y, rad.x, 0))
        pts = []
        for i in range(5):
            u = (i / 5) * 2 * math.pi
            pts.append((math.cos(u) * size * rng.uniform(0.7, 1.0), math.sin(u) * size * 0.7 * rng.uniform(0.7, 1.0)))
        top = []
        for du, dv in pts:
            r_off = du + size          # от стены наружу
            p = rad * (d0 + r_off) + tan * dv
            p.z = 0.05 + (2 * size - r_off) * math.tan(tilt) * 0.5 - 0.05
            top.append(p)
        prism(b, top, 0.35, "ice")

    def shade(p, key, n=None):
        if key in ("void", "ice") or key.startswith("glow"):
            return (1.0, 1.0, 1.0)
        k = 0.62 + 0.38 * _smooth((p.z + 0.1) / 1.6)
        nz = noise.noise(Vector((p.x * 0.6, p.y * 0.6, p.z * 0.6 + 4.0)))
        k *= 0.88 + 0.12 * nz
        return (k, k, k)
    pt.recenter(b)
    return b.build("spire" + str(detail), shade=shade)


@asset
def prop_bell_spire_01():
    obj, kw = lods(bell_spire)
    kw["pivot"] = "origin"
    return obj, kw


def chapel(detail):
    rng = random.Random(861)
    b = bld.Builder(861)
    hx, hy, zw = 2.15, 3.1, 3.05
    pitch = math.radians(56)
    tn = math.tan(pitch)
    ridge = zw + hx * tn
    b.aabox((-hx - 0.1, -hy - 0.1, -0.3), (hx + 0.1, hy + 0.1, 0.38), "masonry", skip=("-z",))
    b.aabox((-hx, -hy, 0.38), (hx, hy, zw), "masonry", skip=("-z", "+z"))
    for sy, n in ((-1, -Y), (1, Y)):
        y = sy * hy
        b.poly_dir([Vector((-hx, y, zw)), Vector((hx, y, zw)), Vector((0, y, ridge))], "masonry", n)
        # парапет-копинг по краю щипца
        for sx in (-1, 1):
            a = Vector((sx * (hx + 0.12), y - sy * 0.02, zw - 0.05))
            c = Vector((0, y - sy * 0.02, ridge + 0.14))
            b.beam(a, c, 0.26, 0.3, n, "masonry")
    ov = 0.32
    for sx in (-1, 1):
        o = Vector((sx * (hx + ov), -hy - 0.12, zw - ov * tn))
        e1 = Vector((0, 2 * hy + 0.24, 0))
        e2 = Vector((-sx * (hx + ov), 0, (hx + ov) * tn))
        if detail:
            b.roof_grid(o, e1, e2, 0.12, "slate", sag=0.05, step=0.8, nv=3)
        else:
            b.slab(o, e1, e2, 0.12, "slate")
    b.log(Vector((0, -hy - 0.12, ridge + 0.14)), Vector((0, hy + 0.12, ridge + 0.14)), 0.1, key="slate", sides=4,
          phase=math.pi / 4)
    # контрфорсы по длинным стенам и на углах фасада
    bprof = [(0.0, 0.0), (0.6, 0.0), (0.6, 1.3), (0.32, 2.05), (0.0, 2.45)]
    for sx in (-1, 1):
        for y in (-1.55, 0.0, 1.55):
            extrude(b, (sx * hx, y, 0), X * sx, Y, bprof, 0.42, "masonry")
    for sx in (-1, 1):
        extrude(b, (sx * (hx - 0.25), -hy, 0), -Y, X, bprof, 0.42, "masonry")
    # стрельчатые окна со светом
    for sx in (-1, 1):
        for y in (-0.78, 0.78):
            o = Vector((sx * hx, y, 0))
            arch_poly(b, o, Y * sx, X * sx, 0.5, 1.15, 2.05, "glow", off=0.012, seg=4)
            if detail:
                arch_trim(b, o, Y * sx, X * sx, 0.5, 1.05, 2.05, wd=0.12, out=0.05, seg=4)
    # дверь, ступени
    o = Vector((0, -hy, 0))
    arch_poly(b, o, X, -Y, 1.1, 0.38, 1.75, "planks", off=0.012, seg=5)
    arch_trim(b, o, X, -Y, 1.1, 0.38, 1.75, wd=0.2, out=0.08, seg=5 if detail else 3)
    if detail:
        arch_trim(b, o + -Y * 0.08, X, -Y, 1.5, 0.38, 1.75, wd=0.14, out=0.06, seg=5)
        for z in (0.8, 1.4):
            b.aabox((-0.5, -hy - 0.035, z - 0.03), (0.3, -hy - 0.015, z + 0.03), "iron", skip=("+y",))
    for i, (dy, z) in enumerate(((0.95, 0.13), (0.65, 0.26), (0.35, 0.38))):
        b.aabox((-0.95 + 0.05 * i, -hy - dy, 0.0), (0.95 - 0.05 * i, -hy, z), "masonry", skip=("-z",))
    # роза на фасаде, крест, труба на заднем щипце
    ring_disc(b, (0, -hy - 0.02, zw + 0.85), -Y, 0.3, "glow", "masonry", fw=0.1, sides=10 if detail else 8)
    b.aabox((-0.05, -hy - 0.12, ridge + 0.2), (0.05, -hy + 0.0, ridge + 0.95), "iron")
    b.aabox((-0.25, -hy - 0.12, ridge + 0.62), (0.25, -hy + 0.0, ridge + 0.72), "iron")
    b.aabox((-0.32, hy - 0.35, zw + 1.0), (0.32, hy + 0.25, ridge + 0.75), "masonry", skip=("-z",))
    b.aabox((-0.38, hy - 0.41, ridge + 0.75), (0.38, hy + 0.31, ridge + 0.88), "masonry", skip=("-z",))
    if detail:
        for cx, cy, da, db in ((hx, hy, -X, -Y), (-hx, hy, -Y, X)):
            b.quoins((cx, cy, 0), da, db, 0.38, zw, size=0.4, out=0.04)
        rock(b, (2.9, -2.2, -0.05), 0.32, rng)
        rock(b, (-3.0, 1.2, -0.05), 0.4, rng)
    return b.build("chapel" + str(detail), shade=bld.house_shade(zw, seed=2.6, moss=0.3))


@asset
def bld_chapel_S_01():
    return lods(chapel)


# --- The Scorch ---------------------------------------------------------------------------

def charred_tree(p, detail):
    rng = random.Random(p["seed"])
    b = bld.Builder(p["seed"])
    H, r0 = p["h"], p["r"]
    top = H * p["break"]
    prof = [(r0 * 1.5, -0.2), (r0, 0.35), (r0 * 0.72, top * 0.5), (r0 * 0.42, top)]
    lean = Vector((rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03), 0))
    trunk(b, (0, 0, 0), prof, 8 if detail else 5, "char", rng, jag=0.35, top_key="char", bark=0.1,
          hollow=0.15, lean=lean)
    if p.get("ember") and detail:
        c = lean * top + Z * (top - 0.15)
        disc(b, c, Z, r0 * 0.32, "glow_ember", sides=5)
    n = p["branches"] if detail else p["branches"] // 2
    for i in range(n):
        t = 0.25 + 0.7 * (i + rng.uniform(-0.3, 0.3)) / n
        z = top * t
        a = rng.uniform(0, 2 * math.pi)
        rz = r0 * (1 - 0.6 * t)
        L = (0.35 + 1.1 * (1 - t)) * rng.uniform(0.45, 1.0) * p["reach"]
        d = Vector((math.cos(a), math.sin(a), rng.uniform(-0.35, 0.05))).normalized()
        s = lean * z + Z * z + Vector((math.cos(a), math.sin(a), 0)) * rz * 0.8
        tip = s + d * L
        b.log(s, tip, 0.035 + 0.03 * (1 - t), key="char", sides=4 if detail else 3, point=0.08, cap=False,
              tip_key="char")
        if detail and L > 0.7 and rng.random() < 0.6:
            m = s.lerp(tip, 0.55)
            d2 = (d + Vector((-d.y, d.x, 0.4)) * rng.choice((-1, 1)) * 0.8).normalized()
            b.log(m, m + d2 * L * 0.35, 0.02, key="char", sides=3, point=0.05, cap=False, tip_key="char")
    return b.build(p["name"] + str(detail), shade=soot_shade(p["seed"] * 0.1, base=0.6, zspan=1.5))


CHARRED = {
    "M": dict(name="ch_m", h=5.2, r=0.17, seed=871, branches=12, reach=1.0, **{"break": 0.82}),
    "L": dict(name="ch_l", h=8.0, r=0.24, seed=872, branches=22, reach=1.25, ember=True, **{"break": 0.7}),
}


@asset
def veg_tree_charred_M_01():
    return lods(lambda d: charred_tree(CHARRED["M"], d))


@asset
def veg_tree_charred_L_01():
    return lods(lambda d: charred_tree(CHARRED["L"], d))


def block_wall(b, rng, a, c, top_fn, th=0.42, row=0.32, blen=(0.4, 0.75), key="masonry", gap=None, detail=True):
    """Разрушенная стена из блоков от a до c (по земле): высота top_fn(t) с рваным верхом,
    gap=(t0, t1) — пролом до земли."""
    a, c = Vector(a), Vector(c)
    L = (c - a).length
    t_ = (c - a).normalized()
    n = Vector((-t_.y, t_.x, 0))
    if not detail:
        row, blen = row * 2, (blen[0] * 2, blen[1] * 2)
    z, k = 0.0, 0
    while True:
        s = -rng.uniform(0, blen[0]) if k % 2 else 0.0
        while s < L:
            e = min(s + rng.uniform(*blen), L)
            s0 = max(s, 0.0)
            tm = (s0 + e) / 2 / L
            if gap and gap[0] < tm < gap[1] and z > 0.1:
                s = e
                continue
            if z + row <= top_fn(tm) + rng.uniform(-0.25, 0.1):
                inset = rng.uniform(-0.02, 0.03)
                b.box(a + t_ * s0 - n * (th / 2 + inset) + Z * z, t_ * (e - s0 - 0.015), n * (th + 2 * inset),
                      Z * (row - 0.015), key, skip=("-z",), grain=t_)
            s = e
        z += row
        k += 1
        if z > max(top_fn(i / 10) for i in range(11)) + 0.1:
            break


def boiler(b, c, R, L, rng, sides=14, tear=True):
    """Клёпаный котёл по X: обечайка с куполами на концах, рваная дыра сверху-спереди, внутри темно."""
    c = Vector(c)
    prof = [(0.12, -L / 2 - 0.42), (0.5, -L / 2 - 0.32), (0.8, -L / 2 - 0.12), (1.0, -L / 2)]
    hs = [h for _, h in prof] + [-L / 2 + L * i / 6 for i in range(1, 6)] + [L / 2] + [-h for _, h in reversed(prof[:-1])]
    rs = [r for r, _ in prof] + [1.0] * 5 + [1.0] + [r for r, _ in reversed(prof[:-1])]
    rings = []
    for r, h in zip(rs, hs):
        ring = []
        for i in range(sides):
            a = 2 * math.pi * i / sides
            ring.append(c + X * h + (Y * math.cos(a) + Z * math.sin(a)) * r * R)
        rings.append(ring)
    hole = set()
    if tear:
        for j in (6, 7):
            for i in (2, 3, 4):
                hole.add((j, i))
        hole.add((7, 1))
    off = (b.rng.random(), b.rng.random())
    for j in range(len(rings) - 1):
        for i in range(sides):
            k = (i + 1) % sides
            if (j, i) in hole:
                continue
            b.poly([rings[j][i], rings[j][k], rings[j + 1][k], rings[j + 1][i]], "rust", X, off)
    b.poly(rings[0][::-1], "rust", Y, off)
    b.poly(rings[-1], "rust", Y, off)
    if tear:
        # загнутые наружу «лепестки» по краю дыры и темнота внутри
        for (j, i) in sorted(hole):
            p = (rings[j][i] + rings[j + 1][(i + 1) % sides]) / 2
            radial = (p - c - X * (p - c).dot(X)).normalized()
            for e0, e1 in ((rings[j][i], rings[j][(i + 1) % sides]), (rings[j][i], rings[j + 1][i])):
                tip = (e0 + e1) / 2 + radial * rng.uniform(0.12, 0.3) + X * rng.uniform(-0.1, 0.1)
                b.poly_dir([e0, e1, tip], "rust", radial)
                b.poly_dir([e0, e1, tip], "rust", -radial)
        inner = []
        for r, h in zip(rs, hs):
            inner.append([c + X * h + (Y * math.cos(2 * math.pi * i / sides) + Z * math.sin(2 * math.pi * i / sides))
                          * r * R * 0.96 for i in range(sides)])
        for j in range(4, 10):
            for i in range(sides):
                k = (i + 1) % sides
                q = [inner[j][i], inner[j][k], inner[j + 1][k], inner[j + 1][i]]
                b.poly_dir(q, "void", c + X * hs[j] - q[0])
    for h in (-L / 2 + 0.05, -L / 6, L / 6, L / 2 - 0.05):    # клёпаные пояса
        b.lathe(c + X * (h - 0.04), [(R * 1.015, 0), (R * 1.015, 0.08)], "rust", sides=sides, axis=X, cap=False)


def still_ruin(detail):
    rng = random.Random(881)
    b = bld.Builder(881)
    # котёл на каменных ложементах
    bc = Vector((-0.6, -0.2, 1.15))
    R = 0.98
    for x in (-1.5, 0.3):
        b.aabox((bc.x + x - 0.3, bc.y - 0.7, 0), (bc.x + x + 0.3, bc.y + 0.7, 0.45), "masonry", skip=("-z",))
    boiler(b, bc, R, 2.9, rng, sides=14 if detail else 8, tear=detail)
    # трубы: колпак вверх и колено к земле, отвод к вышке, обрывок на земле
    sides = 8 if detail else 6
    cap = bc + Vector((0.6, 0.0, R))
    pt.tube(b, [cap, cap + Z * 0.55, cap + Z * 0.75 + X * 0.15, cap + Z * 0.8 + X * 0.9, cap + Z * 0.8 + X * 2.1],
            0.11, key="rust", sides=sides)
    pt.tube(b, [bc + Vector((-1.1, -0.2, R * 0.6)), bc + Vector((-1.1, -0.2, R + 0.5)),
                bc + Vector((-1.8, -0.2, R + 0.55)), bc + Vector((-2.2, -0.2, R + 0.2)),
                Vector((bc.x - 2.25, bc.y - 0.2, 0.2)), Vector((bc.x - 2.25, bc.y - 1.6, 0.2))], 0.09, key="rust", sides=sides)
    pt.tube(b, [bc + Vector((1.7, -0.75, -0.6)), bc + Vector((2.4, -1.4, -0.65)), Vector((bc.x + 3.2, bc.y - 1.6, 0.25))],
            0.1, key="rust", sides=sides, jag=0.1, rng=rng)
    if detail:
        pt.tube(b, [Vector((0.6, -2.9, 0.1)), Vector((1.7, -3.2, 0.1))], 0.1, key="rust", sides=sides, jag=0.08,
                rng=rng)
    # стены: задняя (с проломом) и правая, столб на углу
    block_wall(b, rng, (-4.2, 2.6, 0), (1.2, 2.6, 0), lambda t: 1.0 + 1.2 * abs(math.sin(t * 5.0 + 0.6)),
               gap=(0.42, 0.55), detail=detail)
    block_wall(b, rng, (3.6, 2.4, 0), (3.6, -1.6, 0), lambda t: 2.0 - 1.4 * t + 0.3 * math.sin(t * 9), detail=detail)
    b.aabox((3.25, -2.65, 0), (3.95, -1.95, 2.05), "masonry", skip=("-z",))
    b.aabox((3.18, -2.72, 2.05), (4.02, -1.88, 2.22), "masonry", skip=("-z",))
    # обгорелый каркас: стойки со сломанным верхом, балки, часть стропил
    posts = [(-4.0, -2.3, 2.4), (-4.0, 2.2, 2.9), (-1.6, -2.4, 1.6), (-1.6, 2.2, 3.0), (0.9, 2.2, 2.7), (0.9, -2.4, 2.2)]
    for x, y, h in posts:
        b.log(Vector((x, y, -0.05)), Vector((x, y, h)), 0.12, key="char", sides=4, phase=math.pi / 4,
              point=rng.uniform(0.1, 0.25), tip_key="char")
    b.log(Vector((-4.1, 2.2, 2.75)), Vector((1.05, 2.2, 2.62)), 0.1, key="char", sides=4, phase=math.pi / 4,
          point=0.15, tip_key="char")
    b.log(Vector((-4.0, -2.3, 2.25)), Vector((-1.2, -2.35, 1.3)), 0.1, key="char", sides=4, phase=math.pi / 4,
          point=0.12, tip_key="char")                                   # перекошенная балка
    b.log(Vector((-1.6, 2.2, 2.85)), Vector((-1.4, -1.0, 2.3)), 0.09, key="char", sides=4, phase=math.pi / 4,
          point=0.1, tip_key="char")
    b.log(Vector((0.9, 2.2, 2.6)), Vector((0.95, -2.4, 2.1)), 0.09, key="char", sides=4, phase=math.pi / 4)
    for k in range(7 if detail else 4):                                 # обрешётка над правой частью
        x = -1.4 + k * 0.38 * (7 / (7 if detail else 4))
        y0, y1 = 2.25, rng.uniform(-0.5, 1.2)
        b.box(Vector((x, y0, 2.78)), X * 0.18, Vector((0, y1 - y0, -0.25 * (y0 - y1) / 3)), Z * 0.05, "char",
              grain=Y)
    for (a, c) in (((-3.4, -0.4, 0.04), (-1.9, -1.4, 0.5)), ((1.3, 0.4, 0.04), (2.6, -0.5, 0.06)),
                   ((-3.6, 1.0, 0.04), (-2.4, 1.6, 0.04))):
        b.log(Vector(a), Vector(c), 0.07, key="char", sides=4, phase=math.pi / 4)
    # вышка без ворота (обгорелая)
    tw = bld.Builder(882)
    if detail:
        pt.tower(tw, H=4.6, B0=0.85, T0=0.32, ladder=False, platform=True)
    else:       # LOD1: только стойки и верхняя обвязка
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            tw.log(Vector((sx * 0.85, sy * 0.85, 0)), Vector((sx * 0.32, sy * 0.32, 4.6)), 0.11, key="timber", sides=3)
        tw.aabox((-0.42, -0.42, 4.4), (0.42, 0.42, 4.6), "timber")
    tw.polys = [(v, "char" if k in ("timber", "planks") else k, g, o) for v, k, g, o in tw.polys]
    pt.merge(b, tw, Matrix.Translation((1.95, 1.1, 0)))
    # бочки, лист железа, угли
    pt.barrel(b, (0.95, -1.35, 0), sides=8 if detail else 5)
    pt.barrel(b, (0.2, -1.75, 0.3), sides=8 if detail else 5, axis=Vector((0.9, -0.43, 0)).normalized())
    if detail:
        pt.barrel(b, (2.6, -1.9, 0), sides=8)
        b.box(Vector((-3.1, -1.9, 0.02)), Vector((0.9, 0.25, 0.0)), Vector((-0.2, 0.7, 0.08)), Z * 0.02, "iron")
        for (x, y, s) in ((2.7, 2.0, 0.24), (-2.8, 2.3, 0.2), (3.0, -0.6, 0.28), (0.4, 2.9, 0.22), (-4.4, 0.6, 0.25)):
            rock(b, (x, y, -0.03), s, rng, key="masonry", flat=0.7)
    for (x, y, r) in ((-0.5, -1.25, 0.13), (-0.2, -1.05, 0.07), (-2.7, -0.6, 0.1), (1.6, 0.3, 0.08)):
        pt.puddle(b, (x, y, 0), r, rng, n=6, z=0.025, key="glow_ember")
    return b.build("still" + str(detail), shade=soot_shade(0.9, base=0.5, zspan=3.0))


@asset
def bld_still_ruin_01():
    return lods(still_ruin)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, fn in ASSETS.items():
        if only and name not in only:
            continue
        obj, kw = fn()
        export.export_asset([obj], name, CAT[name.split("_")[0]], **kw)


if __name__ == "__main__":
    main()
