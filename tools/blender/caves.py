"""Входы в данжи и логова (итерация 3, шаг 5): у каждого данжа свой вход в его стилистике.
Данжи и регионы — docs/WORLD_MAP.md («Данжи и логова»), облик регионов — docs/BIOMES.md; сводка — docs/CAVES.md.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/caves.py [-- имя ...]

Pivot у всех — порог входа на уровне нижней земли; вход смотрит в −Y (в glTF +Z). Природные входы врезаны в утёс v2
(cliffs_v2.wall с проёмом, ширина ядра 8 м, высота M 3.5 / L 7 м, тот же профиль — стыкуются с cliff_wall_*
по обе стороны). За проёмом тоннель 4 м: кольца по контуру проёма, сужаются, COLOR_0 темнеет к чёрному,
в конце плоскость cave_void. Городские входы (The Still, Undercroft) — отдельные постройки.
Точка интерактива и радиус — raw/cave/cave_entrances.json (пишется здесь же).

  cave_entrance_horns_01      Hollow of Horns (Hornwood): грот, рога-спирали барана по бокам, череп над входом,
                              тотемы с черепами и лентами, кости у входа
  cave_entrance_oldbore_01    Old Bore (Tarwell): штольня в деревянной крепи, обсадная труба со штурвалом,
                              лужа жижи, рельсы, масляный фонарь, табличка
  cave_entrance_registry_01   Sunken Registry (Rimewater): стрельчатый портал часовни во льду, фронтон,
                              створка вмёрзла приоткрытой, сургучные печати, сосульки, наледь
  cave_entrance_sluice_01     Smugglers' Sluice (Sumpmire): кирпичный водосброс, решётка поднята наполовину,
                              деревянный шлюз со штурвалом, поток жижи, мох
  cave_entrance_rootvault_01  Root Vault (Glimmerfall, L): эльфийская арка с рунами spirit_cyan, корни стекают
                              с обрыва и обнимают арку, светящиеся капли
  cave_entrance_deepbore_01   Deepbore (Mothercut, L): клёпаный железный портал с раскосами, клеть-решётка
                              откатная, рельсы, сигнальные лампы, табличка Компании (tint), копёр-лебёдка сверху
  cave_entrance_still_01      The Still (Stillyards): кирпичный цех, клёпаные двери (одна приоткрыта),
                              трубы с вентилями, медный куб перегонки, мерное стекло со светящимся маслом
  cave_entrance_undercroft_01 Undercroft (Highcroft): каменный притвор в подвалы замка, стрельчатая дверь,
                              ступени вниз, решётка распахнута, герб Vey (tint), два фонаря
  cave_entrance_lair_01       логова открытого мира (Shellyard, норы Sumps): простой грот с обломками и костями
The Ossuary — уже есть crypt_entrance_01 (ruins.py). The Hulk — вход через пробоину танкера, ждёт модель корабля.
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector, noise

HERE = os.path.dirname(__file__)
sys.path.append(os.path.join(HERE, "lib"))
sys.path.append(HERE)
import bld  # noqa: E402
import export  # noqa: E402
import rock  # noqa: E402
import veg  # noqa: E402
import cliffs_v2 as cv  # noqa: E402

X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
CORE_W = 8.0
DEPTH = 4.0
ASSETS = {}
META = {}


def asset(fn):
    ASSETS[fn.__name__] = fn
    return fn


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# --- контуры проёмов: [(x, z)] от левого низа через верх к правому низу -----------------

def arch(w, hs, n=10):
    return [(-w / 2, 0), (-w / 2, hs)] + [(-w / 2 * math.cos(math.pi * k / n), hs + w / 2 * math.sin(math.pi * k / n))
                                          for k in range(1, n)] + [(w / 2, hs), (w / 2, 0)]


def pointed(w, hs, rise, n=6):
    cx = (rise * rise - w * w / 4) / w
    R = cx + w / 2
    a1 = math.atan2(rise, -cx)
    left = [(cx - R * math.cos(a1 * k / n) * 1, hs + R * math.sin(a1 * k / n)) for k in range(n + 1)]
    left = [(cx + R * math.cos(math.pi - a1 * k / n), hs + R * math.sin(a1 * k / n)) for k in range(n + 1)]
    right = [(-x, z) for x, z in reversed(left[:-1])]
    return [(-w / 2, 0)] + left + right + [(w / 2, 0)]


def rough(w, h, rng, n=11, jag=0.09):
    pts = [(-w / 2 * 0.96, 0)]
    for k in range(n + 1):
        a = math.pi * (1 - k / n)
        j = 1 + rng.uniform(-jag, jag) if 0 < k < n else 1.0
        pts.append((w / 2 * math.cos(a) * j, max(0.35, h * math.sin(a) * j) if 0 < k < n else 0.35))
    return pts + [(w / 2 * 0.96, 0)]


def rect(w, h, top=None):
    t = top if top is not None else w
    return [(-w / 2, 0), (-t / 2, h), (t / 2, h), (w / 2, 0)]


def inside(outline, x, z, grow=0.05):
    """Точка внутри контура проёма (замкнут по низу), с запасом grow."""
    if z < 0:
        return abs(x) < max(abs(p[0]) for p in outline)
    c = 0
    pts = [(px * (1 + grow), pz * (1 + grow)) for px, pz in outline]
    for (x0, z0), (x1, z1) in zip(pts, pts[1:] + pts[:1]):
        if (z0 > z) != (z1 > z) and x < x0 + (z - z0) * (x1 - x0) / (z1 - z0):
            c += 1
    return c % 2 == 1


# --- утёс с проёмом и тоннель ----------------------------------------------------

def cliff(objs, outline, H, seed, rocks=2):
    """Лицо утёса v2 шириной ядра 8 м с проёмом по outline."""
    noise.seed_set(7)                         # как в cliffs_v2.main: тот же профиль, что у соседних модулей
    rng = random.Random(seed)
    mb = veg.MeshBuilder()
    cv.wall(mb, [(-CORE_W / 2, 0), (CORE_W / 2, 0)], lambda s: H, rng, seed,
            hole=lambda x, z: inside(outline, x, z, grow=0.12))
    mat = rock.stone_material("cave_cliff")
    o = mb.build("cliff_face", mat)
    for p in o.data.polygons:
        p.use_smooth = False
    objs.append(o)
    w = max(abs(p[0]) for p in outline)
    if rocks:
        n0 = len(objs)
        cv.foot_rocks(objs, mat, rng, rocks * 2, (-3.6, 3.6), (0.3, 0.55))
        for ob in objs[n0:]:          # камни не в проёме
            if abs(ob.location.x) < w + 0.4:
                ob.location.x = math.copysign(w + 0.6 + abs(ob.location.x) * 0.3, ob.location.x or 1)


def tunnel(b, outline, rng, key="ruin", y0=-0.1, depth=DEPTH, collar=True, apron=1.6):
    """Тоннель за проёмом: кольца по контуру (сужаются), пол, плоскость темноты в конце.
    collar — юбка от края проёма назад в утёс: закрывает щель между тоннелем и рваным краем лица."""
    rings = []
    ys = [y0, y0 + 0.9, y0 + 1.9, y0 + 2.9, y0 + depth]
    for i, y in enumerate(ys):
        s = 1.0 - 0.06 * i
        ring = []
        for k, (x, z) in enumerate(outline):
            j = 0.07 if 0 < i and 0 < k < len(outline) - 1 else 0.0
            ring.append(Vector((x * s + rng.uniform(-j, j), y, z * s + (rng.uniform(-j, j) if z > 0 else 0))))
        rings.append(ring)
    h = max(z for _, z in outline)
    for ra, rb in zip(rings, rings[1:]):
        for k in range(len(ra) - 1):
            q = [ra[k], ra[k + 1], rb[k + 1], rb[k]]
            c = sum(q, Vector()) / 4
            b.poly_dir(q, key, Vector((-c.x, 0, h * 0.4 - c.z)))
        b.poly_dir([ra[0], ra[-1], rb[-1], rb[0]], key, Z)         # пол
    b.poly_dir(rings[-1], "void", -Y)
    if apron:        # «фартук»: затенённая площадка у порога — с игровой камеры (58°) проём сжат, читается пол
        w = max(abs(x) for x, _ in outline)
        n = 7
        pts = [Vector((-w, y0, 0.015))]
        for k in range(n + 1):
            a = math.pi * k / n
            r = 1 + rng.uniform(-0.12, 0.12) if 0 < k < n else 1
            pts.append(Vector((-w * 1.25 * math.cos(a) * r, y0 - apron * math.sin(a) * r, 0.015)))
        pts.append(Vector((w, y0, 0.015)))
        b.poly_dir(pts, key, Z)
    if collar:
        front = rings[0]
        back = [Vector((p.x * 1.32 + math.copysign(0.25, p.x), 0.55, p.z * 1.18 + 0.2 if p.z > 0 else -0.2))
                for p in front]
        for k in range(len(front) - 1):
            q = [front[k], front[k + 1], back[k + 1], back[k]]
            c = sum(q, Vector()) / 4
            b.poly_dir(q, key, Vector((c.x, -1.5, c.z - h * 0.4)))
    return rings


def cave_shade(w, h, moss=0.6, seed=0.0):
    """ruin_shade + темнота: от края «фартука» COLOR_0 гаснет (край ~0.8), на пороге ~0.2,
    в 0.8 м вглубь почти чёрный. Пол и фартук без мха."""
    base = bld.ruin_shade(seed=seed, moss=moss)

    def f(p, key, n=None):
        c = base(p, key, n)
        if p.z < 0.03 and key == "ruin":          # пол и «фартук»: без мха, ровно-серый
            c = (0.55, 0.55, 0.55)
        if p.y > -2.7 and abs(p.x) < w / 2 * 1.3 + 0.6 and p.z < h + 0.3:
            d = 1 - 0.97 * smooth((p.y + 2.6) / 3.4)
            return tuple(v * d for v in c)
        return c
    return f


def dark_shade(w, h):
    """Для построек: затенение у земли (house_shade) + темнота за дверью."""
    def f(p, key, n=None):
        k = 0.65 + 0.35 * smooth(p.z / 1.0)
        if p.y > -0.2 and abs(p.x) < w / 2 + 0.3 and p.z < h + 0.2:
            k *= 1 - 0.97 * smooth((p.y + 0.2) / 1.8)
        return (k, k, k)
    return f


def meta(name, dungeon, region, cliff_h=None, radius=2.5, at=(0.0, -1.2)):
    META[name] = {"dungeon": dungeon, "region": region, "cliff": cliff_h,
                  "interact": [round(at[0], 2), 0.0, round(-at[1], 2)], "radius": radius}


# --- детали ----------------------------------------------------------------------

def bend_path(b, pts, r0, r1, key, sides=7, tip=0.0):
    """Изогнутое «бревно» по точкам с радиусом r0 → r1 (рога, корни, трубы)."""
    n = len(pts) - 1
    for i in range(n):
        r = r0 + (r1 - r0) * i / n
        last = i == n - 1
        b.log(pts[i], pts[i + 1], r, key=key, sides=sides, point=tip if last else 0.0,
              cap=last and tip == 0, tip_key=key, phase=i * 0.37)


def horn(b, root, side, s=1.0):
    """Рог барана: спираль наружу-вверх-назад-вниз, сужается, чуть вперёд."""
    pts = []
    for k in range(17):
        t = k / 16
        ph = 1.65 * math.pi * t
        R = 0.6 * s * (1 - 0.45 * t)
        pts.append(Vector(root) + X * (side * R * math.sin(ph)) + Z * (R * (1 - math.cos(ph))) - Y * (0.55 * s * t))
    bend_path(b, pts, 0.2 * s, 0.05 * s, "bone", tip=0.12 * s)


def skull(b, c, s=1.0, horns=True):
    c = Vector(c)
    b.box(c - Vector((0.24, 0.2, 0)) * s, X * 0.48 * s, Y * 0.44 * s, Z * 0.36 * s, "bone")
    b.box(c - Vector((0.13, 0.5, 0.0)) * s, X * 0.26 * s, Y * 0.32 * s, Z * 0.22 * s, "bone")
    for sx in (-1, 1):
        e = c + Vector((sx * 0.12, -0.205, 0.21)) * s
        b.poly_dir([e + Vector((-0.06, 0, -0.05)) * s, e + Vector((0.06, 0, -0.05)) * s,
                    e + Vector((0.06, 0, 0.05)) * s, e + Vector((-0.06, 0, 0.05)) * s], "void", -Y)
        if horns:
            pts = [c + Vector((sx * (0.24 + 0.22 * math.sin(a)), -0.05 - 0.1 * a, 0.25 + 0.2 * (1 - math.cos(a)))) * s
                   for a in [i * 0.55 for i in range(7)]]
            bend_path(b, pts, 0.07 * s, 0.025 * s, "bone", sides=5, tip=0.05 * s)


def bones(b, rng, n, area):
    (x0, x1), (y0, y1) = area
    for _ in range(n):
        p = Vector((rng.uniform(x0, x1), rng.uniform(y0, y1), 0.04))
        d = Vector((math.cos(rng.uniform(0, 6.3)), math.sin(rng.uniform(0, 6.3)), 0.0)) * rng.uniform(0.25, 0.5)
        b.log(p, p + d, 0.03, key="bone", sides=4, tip_key="bone")


def lantern(b, c, key="glow"):
    c = Vector(c)
    b.aabox(c + Vector((-0.11, -0.11, 0)), c + Vector((0.11, 0.11, 0.04)), "iron")
    b.aabox(c + Vector((-0.09, -0.09, 0.04)), c + Vector((0.09, 0.09, 0.3)), key, skip=("-z", "+z"))
    b.lathe(c + Z * 0.3, [(0.13, 0), (0.0, 0.12)], "iron", sides=4, cap=False, phase=math.pi / 4)


def wheel(b, c, r, axis, key="iron", spokes=4):
    """Штурвал: обод из брусков и спицы."""
    c, a = Vector(c), Vector(axis).normalized()
    u = bld.perp(a) if abs(a.z) < 0.99 else X
    u = (u - a * u.dot(a)).normalized()
    v = a.cross(u)
    pts = [c + (u * math.cos(2 * math.pi * k / 10) + v * math.sin(2 * math.pi * k / 10)) * r for k in range(11)]
    for p, q in zip(pts, pts[1:]):
        b.log(p, q, r * 0.09, key=key, sides=4, cap=False)
    for k in range(spokes):
        t = math.pi * k / spokes
        d = (u * math.cos(t) + v * math.sin(t)) * r
        b.log(c - d, c + d, r * 0.06, key=key, sides=4, cap=False)
    b.lathe(c - a * 0.05, [(r * 0.16, 0), (r * 0.16, 0.1)], key, sides=6, axis=a)


def plank_sign(b, c, w, h, key="planks"):
    c = Vector(c)
    b.aabox(c + Vector((-w / 2, -0.03, -h / 2)), c + Vector((w / 2, 0.03, h / 2)), key, grain=X)


def icicles(b, rng, a, c, n, L=(0.25, 0.6)):
    a, c = Vector(a), Vector(c)
    for k in range(n):
        p = a.lerp(c, (k + rng.random()) / n)
        b.lathe(p, [(rng.uniform(0.04, 0.08), 0), (0.0, -rng.uniform(*L))], "ice", sides=4, cap=False,
                phase=rng.random())


def voussoirs(b, outline, depth, thick, key, y0=-0.35, skip_ends=True, every=1):
    """Клинчатые камни по верхней части контура: блок между соседними точками, наружу на thick."""
    pts = outline[1:-1]
    for k in range(0, len(pts) - 1, every):
        (x0, z0), (x1, z1) = pts[k], pts[k + 1]
        a, c = Vector((x0, y0, z0)), Vector((x1, y0, z1))
        t = (c - a)
        nrm = Vector((-t.z, 0, t.x)).normalized()
        if nrm.z < 0 and abs(nrm.x) < 0.5:
            nrm = -nrm
        if Vector((a.x + c.x, 0, a.z + c.z - 1.0)).dot(nrm) < 0:
            nrm = -nrm
        b.box(a, t, nrm * thick, Y * depth, key, grain=t)


# --- входы --------------------------------------------------------------------------

@asset
def cave_entrance_horns_01():
    """Hollow of Horns: грот сатиров в дубраве Hornwood."""
    rng = random.Random(601)
    ol = rough(3.8, 2.9, rng)
    objs = []
    cliff(objs, ol, 3.5, 601)
    b = bld.Builder(601)
    tunnel(b, ol, rng)
    for sx in (-1, 1):
        horn(b, (sx * 1.85, -0.45, 1.5), sx, 1.0)
        # тотем: столб, перекладина, черепа, ленты
        p = Vector((sx * 2.9, -1.5, 0))
        b.log(p - Z * 0.2, p + Z * 2.5, 0.09, key="timber", sides=6, point=0.2)
        b.log(p + Z * 1.9 - X * 0.45, p + Z * 1.9 + X * 0.45, 0.05, key="timber", sides=5)
        skull(b, p + Z * 2.0 - Y * 0.05, 0.55)
        for dx in (-0.38, 0.38):
            q = p + Z * 1.88 + X * dx
            b.poly_dir([q - X * 0.04, q + X * 0.04, q + X * 0.06 - Z * 0.7, q - X * 0.02 - Z * 0.75], "banner", -Y)
    skull(b, (0, -0.55, 2.75), 0.9)
    bones(b, rng, 9, ((-2.2, 2.2), (-2.6, -0.8)))
    objs.append(b.build("horns", shade=cave_shade(3.8, 2.9, moss=0.5)))
    meta("cave_entrance_horns_01", "Hollow of Horns", "Hornwood", "M")
    return objs


@asset
def cave_entrance_oldbore_01():
    """Old Bore: штольня Старой Первой в Tarwell — крепь, обсадная труба, жижа."""
    rng = random.Random(602)
    ol = rect(2.8, 2.7, top=2.5)
    objs = []
    cliff(objs, ol, 3.5, 602)
    b = bld.Builder(602)
    tunnel(b, ol, rng, key="ruin")
    # крепь: стойки с наклоном внутрь, верхняк, затяжка из досок, ещё рама глубже
    for y in (-0.55, 1.2, 2.6):
        for sx in (-1, 1):
            b.log((sx * 1.45, y, -0.2), (sx * 1.3, y, 2.62), 0.12, key="log", sides=6)
        b.log((-1.65, y, 2.72), (1.65, y, 2.72), 0.13, key="log", sides=6)
    for k in range(6):
        x = -1.5 + 0.6 * k
        b.aabox((x, -0.75, 2.86), (x + 0.55, 1.3, 2.93), "planks", grain=Y)
    # рельсы и шпалы
    for k in range(7):
        y = -2.6 + 0.6 * k
        b.aabox((-0.75, y, 0.0), (0.75, y + 0.16, 0.08), "timber", grain=X)
    for sx in (-0.5, 0.5):
        b.aabox((sx - 0.035, -2.7, 0.08), (sx + 0.035, 3.0, 0.16), "iron", grain=Y)
    # обсадная труба из тоннеля, колено вверх, оголовок со штурвалом
    pipe = [Vector((1.05, 2.5, 0.3)), Vector((1.05, -1.0, 0.3)), Vector((1.25, -1.7, 0.35)),
            Vector((1.6, -2.0, 0.6)), Vector((1.6, -2.0, 1.1))]
    bend_path(b, pipe, 0.2, 0.2, "iron", sides=8)
    for y in (-0.2, 0.9):
        b.lathe(Vector((1.05, y, 0.3)), [(0.25, -0.06), (0.25, 0.06)], "iron", sides=8, axis=Y)
    b.lathe(Vector((1.6, -2.0, 1.1)), [(0.3, 0), (0.3, 0.1), (0.16, 0.1), (0.16, 0.25)], "iron", sides=8)
    wheel(b, (1.6, -2.0, 1.45), 0.32, Z)
    # жижа: лужа от трубы и потёк по крепи
    pts = [Vector((1.5 + 0.6 * math.cos(a) * (1 + 0.25 * math.sin(3 * a)), -2.25 + 0.45 * math.sin(a), 0.03))
           for a in [2 * math.pi * k / 12 for k in range(12)]]
    b.poly_dir(pts, "ooze", Z)
    b.poly_dir([Vector((1.0, -0.73, 0.0)), Vector((1.2, -0.73, 0.0)), Vector((1.15, -0.73, 2.0)),
                Vector((1.08, -0.73, 2.1))], "ooze", -Y)
    lantern(b, (-1.0, -0.62, 2.25))
    b.log((-1.0, -0.62, 2.55), (-1.0, -0.62, 2.62), 0.01, key="iron", sides=3)
    p = Vector((-2.3, -1.4, 0))
    b.log(p - Z * 0.2, p + Z * 1.6, 0.06, key="timber", sides=5)
    plank_sign(b, p + Z * 1.35 - Y * 0.08, 1.0, 0.35)
    objs.append(b.build("oldbore", shade=cave_shade(2.8, 2.7, moss=0.25)))
    meta("cave_entrance_oldbore_01", "Old Bore", "Tarwell", "M")
    return objs


@asset
def cave_entrance_registry_01():
    """Sunken Registry: портал часовни, вмёрзший в лёд Rimewater."""
    rng = random.Random(603)
    ol = pointed(2.3, 1.8, 1.2)
    objs = []
    cliff(objs, ol, 3.5, 603, rocks=1)
    b = bld.Builder(603)
    tunnel(b, ol, rng, collar=False)
    # косяки и стрельчатая арка из тёсаного камня, фронтон над утёсом
    for sx in (-1, 1):
        b.aabox((sx * 1.15 - (0.45 if sx < 0 else 0), -0.7, -0.2), (sx * 1.15 + (0.45 if sx > 0 else 0), 0.3, 1.8),
                "ruin", skip=("-z",))
        b.aabox((sx * 1.15 - (0.55 if sx < 0 else 0), -0.8, 1.8), (sx * 1.15 + (0.55 if sx > 0 else 0), 0.3, 2.0),
                "ruin")
    voussoirs(b, [(x * 1.0, z) for x, z in ol], 1.0, 0.42, "ruin", y0=-0.7)
    # фронтон: тонкий щипец над кромкой утёса, скаты обледенели
    gz = 3.1
    b.box(Vector((-1.7, -0.7, gz)), X * 3.4, Y * 0.55, Z * 0.3, "ruin")
    top = gz + 1.5
    b.poly_dir([Vector((-1.7, -0.7, gz + 0.3)), Vector((1.7, -0.7, gz + 0.3)), Vector((0, -0.7, top))], "ruin", -Y)
    for sx in (-1, 1):
        b.poly_dir([Vector((sx * 1.85, -0.8, gz + 0.22)), Vector((sx * 1.85, 0.0, gz + 0.22)),
                    Vector((0, 0.0, top + 0.12)), Vector((0, -0.8, top + 0.12))], "ice", Vector((sx, 0, 1)))
    b.lathe(Vector((0, -0.72, gz + 0.85)), [(0.36, 0), (0.3, 0.0), (0.3, 0.06)], "seal", sides=10, axis=-Y)
    # створка: вмёрзла приоткрытой, на ней печати
    hinge = Vector((-1.12, -0.35, 0.0))
    t = Vector((math.cos(-0.6), math.sin(-0.6), 0))
    b.box(hinge, t * 1.05, Vector((-t.y, t.x, 0)) * 0.08, Z * 2.3, "planks", grain=Z)
    for z in (0.5, 1.7):
        b.box(hinge + Z * z - Vector((-t.y, t.x, 0)) * 0.01, t * 1.05, Vector((-t.y, t.x, 0)) * 0.1, Z * 0.08, "iron")
    for k, z in enumerate((1.0, 1.35)):
        p = hinge + t * (0.55 + 0.2 * k) + Z * z + Vector((t.y, -t.x, 0)) * 0.05
        b.lathe(p, [(0.09, 0), (0.07, 0.03)], "seal", sides=8, axis=Vector((t.y, -t.x, 0)))
        b.poly_dir([p - Z * 0.05, p - Z * 0.05 + t * 0.04, p - Z * 0.35 + t * 0.07, p - Z * 0.33], "wax",
                   Vector((t.y, -t.x, 0)))
    # наледь: пласты льда по утёсу и у порога, сосульки с арки и карниза
    for (x, z, w, h, d) in ((-2.9, 0.0, 1.6, 2.6, 0.5), (2.6, 0.0, 1.8, 1.9, 0.45), (-3.6, 2.2, 1.3, 1.1, 0.3),
                            (3.4, 1.6, 1.2, 1.5, 0.35)):
        rot = rng.uniform(-0.15, 0.15)
        m = Matrix.Rotation(rot, 3, "Z")
        b.box(Vector((x - w / 2, -0.95, z - 0.2)), m @ (X * w), m @ (Y * d), Z * h, "ice")
    for x0, x1 in ((-2.0, -0.6), (0.6, 2.0)):
        b.box(Vector((x0, -2.0, -0.1)), X * (x1 - x0), Y * 1.3, Z * 0.22, "ice")
    icicles(b, rng, (-1.9, -0.75, gz - 0.02), (1.9, -0.75, gz - 0.02), 11)
    icicles(b, rng, (-0.9, -0.72, 2.6), (0.9, -0.72, 2.6), 6, L=(0.2, 0.45))
    objs.append(b.build("registry", shade=cave_shade(2.3, 3.0, moss=0.15)))
    meta("cave_entrance_registry_01", "Sunken Registry", "Rimewater", "M")
    return objs


@asset
def cave_entrance_sluice_01():
    """Smugglers' Sluice: кирпичный водосброс под болотом Sumpmire."""
    rng = random.Random(604)
    ol = arch(2.8, 1.3)
    objs = []
    cliff(objs, ol, 3.5, 604, rocks=1)
    b = bld.Builder(604)
    tunnel(b, ol, rng, key="masonry", collar=False)
    # оголовок: кирпичная стенка вокруг арки, кольцо клинчатого кирпича, карниз
    hw, top = 2.4, 3.3
    for sx in (-1, 1):
        b.aabox((min(sx * 1.4, sx * hw), -0.75, -0.2), (max(sx * 1.4, sx * hw), 0.2, top), "masonry", skip=("-z",))
    b.aabox((-1.4, -0.75, 2.7), (1.4, 0.2, top), "masonry")
    voussoirs(b, ol, 0.95, 0.35, "masonry", y0=-0.8)
    b.aabox((-hw - 0.15, -0.9, top), (hw + 0.15, 0.3, top + 0.18), "masonry")
    # решётка: поднята наполовину
    z0 = 1.25
    for k in range(7):
        x = -1.2 + 0.4 * k
        zt = 1.3 + math.sqrt(max(1.4 ** 2 - x * x, 0)) - 0.05
        b.aabox((x - 0.035, -0.45, z0), (x + 0.035, -0.38, zt), "iron", grain=Z)
    for z in (z0 + 0.05, z0 + 0.6, z0 + 1.15):
        b.aabox((-1.35, -0.48, z), (1.35, -0.35, z + 0.07), "iron", grain=X)
    # шлюз: рама из бруса перед аркой, щит поднят, штурвал на верхняке
    for sx in (-1, 1):
        b.aabox((sx * 1.7 - 0.13, -1.6, -0.2), (sx * 1.7 + 0.13, -1.34, 3.4), "timber", skip=("-z",), grain=Z)
    b.aabox((-1.85, -1.62, 3.4), (1.85, -1.32, 3.65), "timber", grain=X)
    b.aabox((-1.55, -1.52, 2.0), (1.55, -1.42, 3.2), "planks", grain=X)
    wheel(b, (0, -1.47, 3.95), 0.3, Y)
    b.log((0, -1.47, 3.65), (0, -1.47, 3.95), 0.04, key="iron", sides=4)
    # поток жижи из тоннеля, расширяется к болоту
    pts = []
    for k in range(8):
        y = 3.0 - 5.6 * k / 7
        w = 0.45 + 0.5 * smooth((0.5 - y) / 3.0) + 0.08 * math.sin(k * 1.7)
        pts.append((y, w))
    for (ya, wa), (yb, wb) in zip(pts, pts[1:]):
        b.poly_dir([Vector((-wa, ya, 0.05)), Vector((wa, ya, 0.05)), Vector((wb, yb, 0.05)), Vector((-wb, yb, 0.05))],
                   "ooze", Z)
    # спрятанные бочки контрабандистов
    for (x, y) in ((-3.0, -1.2), (-3.4, -0.6)):
        b.lathe(Vector((x, y, 0)), [(0.3, 0), (0.34, 0.45), (0.3, 0.9)], "planks", sides=8)
    objs.append(b.build("sluice", shade=cave_shade(2.8, 2.7, moss=0.9)))
    meta("cave_entrance_sluice_01", "Smugglers' Sluice", "Sumpmire", "M")
    return objs


@asset
def cave_entrance_rootvault_01():
    """Root Vault: эльфийская арка под каскадом Glimmerfall, корни и светящиеся капли."""
    rng = random.Random(605)
    ol = pointed(3.0, 2.6, 1.7)
    objs = []
    cliff(objs, ol, 7.0, 605, rocks=1)
    b = bld.Builder(605)
    tunnel(b, ol, rng, collar=False)
    # тонкие косяки-колонны с рунами, клинчатая арка, замковый камень
    for sx in (-1, 1):
        x0 = sx * 1.5
        b.aabox((min(x0, x0 + sx * 0.4), -0.7, -0.2), (max(x0, x0 + sx * 0.4), 0.3, 2.6), "ruin", skip=("-z",))
        b.aabox((min(x0, x0 + sx * 0.5) - 0.05, -0.8, 2.6), (max(x0, x0 + sx * 0.5) + 0.05, 0.3, 2.78), "ruin")
        b.beam(Vector((x0 + sx * 0.2, -0.71, 0.5)), Vector((x0 + sx * 0.2, -0.71, 2.2)), 0.05, 0.012, -Y, "glow_cyan",
               back=False)
    voussoirs(b, ol, 1.0, 0.4, "ruin", y0=-0.7)
    b.box(Vector((-0.22, -0.85, 4.15)), X * 0.44, Y * 1.1, Z * 0.6, "ruin")
    b.beam(Vector((0, -0.86, 4.25)), Vector((0, -0.86, 4.65)), 0.06, 0.012, -Y, "glow_cyan", back=False)
    # корни: с кромки обрыва вниз по лицу, огибают арку, уходят в землю перед входом
    for k, (x, spread) in enumerate(((-3.2, -1), (-2.3, -1), (-1.1, -1), (1.0, 1), (2.2, 1), (3.3, 1), (-0.2, 1))):
        pts = []
        r0 = rng.uniform(0.14, 0.24)
        ph = rng.uniform(0, 6.3)
        for i in range(13):
            t = i / 12
            z = 7.25 - 7.5 * t
            xx = x + 0.35 * math.sin(ph + t * 7.0) + spread * 0.6 * smooth((t - 0.75) / 0.25)
            if abs(xx) < 2.0 and -0.2 < z < 4.5:            # проём: обойти по краю арки
                xx = math.copysign(2.0 + 0.1 * math.sin(ph + t * 5), xx if abs(xx) > 1e-3 else spread)
            face = -(cv.TOE - cv.LEAN_K * max(z, 0.0))          # лицо утёса на высоте z
            yy = face - r0 * 0.8 - 1.2 * smooth((t - 0.8) / 0.2)
            if abs(xx) < 2.6 and z < 4.6:
                yy = min(yy, -0.85 - r0)                         # поверх косяков арки
            pts.append(Vector((xx, yy, max(z, -0.15))))
        bend_path(b, pts, r0, r0 * 0.45, "log", sides=6, tip=0.25)
        for i in (3, 6, 9):
            if rng.random() < 0.7:     # капли: светятся spirit_cyan
                p = pts[i] - Y * r0
                b.lathe(p - Z * 0.12, [(0.0, -0.08), (0.05, 0.0), (0.0, 0.07)], "glow_cyan", sides=5, cap=False)
    objs.append(b.build("rootvault", shade=cave_shade(3.0, 4.3, moss=1.0)))
    meta("cave_entrance_rootvault_01", "Root Vault", "Glimmerfall", "L")
    return objs


@asset
def cave_entrance_deepbore_01():
    """Deepbore: железный портал шахты Компании на дне карьера Mothercut."""
    rng = random.Random(606)
    ol = rect(3.2, 3.3)
    objs = []
    cliff(objs, ol, 7.0, 606, rocks=2)
    b = bld.Builder(606)
    tunnel(b, ol, rng, collar=False)
    # бетонные (каменные) башмаки, клёпаные стойки-коробки, ригель, раскосы
    for sx in (-1, 1):
        b.aabox((sx * 1.6 - 0.45, -1.1, -0.2), (sx * 1.6 + 0.45, 0.2, 0.5), "masonry", skip=("-z",))
        b.aabox((sx * 1.75 - 0.18, -0.95, 0.5), (sx * 1.75 + 0.18, -0.6, 3.6), "iron", grain=Z)
        b.beam(Vector((sx * 1.75, -0.78, 0.6)), Vector((sx * 0.6, -0.78, 3.35)), 0.12, 0.08, -Y, "iron")
    b.aabox((-2.1, -1.0, 3.5), (2.1, -0.55, 3.95), "iron", grain=X)
    for k in range(9):   # заклёпки
        x = -1.9 + 3.8 * k / 8
        b.aabox((x - 0.03, -1.04, 3.7), (x + 0.03, -1.0, 3.76), "iron")
    # откатная клеть: решётка на полпроёма, направляющая сверху
    b.aabox((-2.6, -1.25, 3.3), (0.6, -1.15, 3.4), "iron", grain=X)
    for k in range(8):
        x = -2.4 + 0.4 * k
        b.aabox((x - 0.025, -1.24, 0.05), (x + 0.025, -1.16, 3.3), "iron", grain=Z)
    for z in (0.15, 1.2, 2.25):
        b.aabox((-2.45, -1.25, z), (0.45, -1.15, z + 0.06), "iron", grain=X)
    # рельсы
    for k in range(8):
        y = -3.4 + 0.6 * k
        b.aabox((-0.8, y, 0.0), (0.8, y + 0.16, 0.08), "timber", grain=X)
    for sx in (-0.55, 0.55):
        b.aabox((sx - 0.035, -3.5, 0.08), (sx + 0.035, 3.6, 0.16), "iron", grain=Y)
    # сигнальные лампы и табличка Компании (цвет — tint)
    for sx in (-1, 1):
        lantern(b, (sx * 1.75, -1.0, 3.98))
    b.aabox((-1.1, -1.06, 4.05), (1.1, -0.96, 4.6), "banner", grain=X)
    # копёр-лебёдка на кромке: А-рама, шкив, трос вниз
    for sx in (-1, 1):
        b.beam(Vector((sx * 1.3, 1.6, 6.9)), Vector((0, -0.4, 8.9)), 0.12, 0.12, X, "iron")
    b.beam(Vector((0, 2.6, 6.9)), Vector((0, -0.4, 8.9)), 0.12, 0.12, X, "iron")
    b.lathe(Vector((-0.12, -0.4, 8.75)), [(0.45, 0), (0.45, 0.24)], "iron", sides=10, axis=X)
    b.log((0, -0.85, 8.75), (0, -0.85, 3.96), 0.02, key="iron", sides=3, cap=False)
    objs.append(b.build("deepbore", shade=cave_shade(3.2, 3.3, moss=0.15)))
    meta("cave_entrance_deepbore_01", "Deepbore", "Pitch Lake, Mothercut", "L")
    return objs


@asset
def cave_entrance_still_01():
    """The Still: вход в недра перегонки — кирпичный цех Stillyards."""
    rng = random.Random(607)
    b = bld.Builder(607)
    W, D, Hh = 7.0, 5.0, 4.6
    dw, dh = 2.6, 3.0
    # стены: фасад с проёмом, бока, зад; цоколь и карниз
    b.aabox((-W / 2, -0.4, -0.2), (-dw / 2, 0.0, Hh), "masonry", skip=("-z",))
    b.aabox((dw / 2, -0.4, -0.2), (W / 2, 0.0, Hh), "masonry", skip=("-z",))
    b.aabox((-dw / 2, -0.4, dh), (dw / 2, 0.0, Hh), "masonry")
    for sx in (-1, 1):
        b.aabox((min(sx * W / 2, sx * (W / 2 - 0.4)), 0.0, -0.2), (max(sx * W / 2, sx * (W / 2 - 0.4)), D, Hh),
                "masonry", skip=("-z", "-y"))
    b.aabox((-W / 2, D - 0.4, -0.2), (W / 2, D, Hh), "masonry", skip=("-z",))
    b.aabox((-W / 2 - 0.1, -0.55, Hh), (W / 2 + 0.1, D + 0.15, Hh + 0.25), "masonry")
    b.aabox((-W / 2 - 0.05, -0.5, -0.2), (W / 2 + 0.05, 0.0, 0.6), "masonry", skip=("-z",))
    # тёмный цех за дверью: пол и задник
    ol = rect(dw, dh)
    tunnel(b, ol, rng, key="masonry", y0=0.0, depth=D - 0.5, collar=False, apron=0)
    # двери: левая закрыта, правая приоткрыта, клёпаные полосы
    b.aabox((-dw / 2, -0.32, 0.0), (0.0, -0.24, dh), "iron", grain=Z)
    hinge = Vector((dw / 2, -0.28, 0.0))
    t = Vector((-math.cos(0.9), -math.sin(0.9), 0))
    nt = Vector((-t.y, t.x, 0))
    b.box(hinge, t * (dw / 2), nt * 0.08, Z * dh, "iron", grain=Z)
    for z in (0.4, 1.5, 2.6):
        b.aabox((-dw / 2, -0.36, z), (0.0, -0.32, z + 0.1), "iron", grain=X)
        b.box(hinge + Z * z - nt * 0.04, t * (dw / 2), nt * 0.04, Z * 0.1, "iron")
    # трубы по фасаду с вентилями, уходят в землю и в стену
    for (z, x0, x1) in ((3.4, -3.6, 3.6), (3.75, -3.6, 1.3)):
        b.log((x0, -0.62, z), (x1, -0.62, z), 0.12, key="iron", sides=8, cap=False)
    b.log((3.0, -0.62, 3.4), (3.0, -0.62, -0.2), 0.12, key="iron", sides=8, cap=False)
    b.log((-3.0, -0.62, 3.75), (-3.0, -0.62, -0.2), 0.1, key="iron", sides=8, cap=False)
    for x in (-2.0, 2.2):
        wheel(b, (x, -0.8, 3.4), 0.2, Y)
    # медный куб перегонки сбоку и мерное стекло со светящимся маслом
    c = Vector((-2.4, -1.7, 0.0))
    b.lathe(c, [(0.7, 0), (0.85, 0.5), (0.85, 1.3), (0.6, 1.8), (0.2, 2.0), (0.15, 2.4)], "gold", sides=10)
    bend_path(b, [c + Z * 2.4, c + Z * 2.7 + X * 0.3, c + Vector((0.6, 1.1, 3.4))], 0.09, 0.09, "gold", sides=6)
    for sx in (-1, 1):
        b.log(c + Vector((sx * 0.6, 0, -0.2)), c + Vector((sx * 0.75, 0, 0.6)), 0.05, key="iron", sides=4)
    g = Vector((1.75, -0.45, 0.8))
    b.aabox(g + Vector((-0.14, -0.1, 0)), g + Vector((0.14, 0.1, 1.6)), "iron", skip=("-y",))
    b.aabox(g + Vector((-0.08, -0.12, 0.1)), g + Vector((0.08, -0.1, 1.2)), "glow", skip=("-z", "+z"))
    # труба-дымник
    b.aabox((2.3, 3.0, Hh + 0.25), (3.1, 3.8, Hh + 2.2), "masonry")
    b.lathe(Vector((2.7, 3.4, Hh + 2.2)), [(0.3, 0), (0.3, 0.5)], "iron", sides=8)
    o = b.build("still", shade=dark_shade(dw, dh))
    meta("cave_entrance_still_01", "The Still", "Stillyards", None, radius=2.2)
    return [o]


@asset
def cave_entrance_undercroft_01():
    """Undercroft: LOD0 — фасад мелкими блоками, LOD1 — крупными, без решётки и фонарей."""
    meta("cave_entrance_undercroft_01", "Undercroft", "Highcroft", None, radius=2.0)
    return [undercroft(True)], [undercroft(False)]


def undercroft(detail):
    """Undercroft: каменный притвор подвалов замка Highcroft, герб Vey."""
    rng = random.Random(608)
    b = bld.Builder(608)
    W, D, Hh = 4.2, 4.0, 3.0
    ol = pointed(1.8, 1.6, 0.9)
    tunnel(b, ol, rng, key="masonry", y0=0.0, depth=D - 0.4, collar=False, apron=0)
    th = 0.5
    # фасад с проёмом: сетка блоков вне контура проёма
    step = 0.3 if detail else 0.7
    for i in range(int(round(W / step))):
        for j in range(int(Hh / step)):
            x, z = -W / 2 + step * (i + 0.5), step * (j + 0.5)
            if not inside(ol, x, z, grow=0.0):
                b.aabox((x - step / 2, -th, z - step / 2 - (0.2 if j == 0 else 0)), (x + step / 2, 0, z + step / 2),
                        "masonry", skip=("+y",) + (("-z",) if j == 0 else ()))
    for sx in (-1, 1):
        b.aabox((min(sx * W / 2, sx * (W / 2 - th)), 0, -0.2), (max(sx * W / 2, sx * (W / 2 - th)), D, Hh), "masonry",
                skip=("-z",))
    b.aabox((-W / 2, D - th, -0.2), (W / 2, D, Hh), "masonry", skip=("-z",))
    voussoirs(b, ol, th + 0.1, 0.3, "masonry", y0=-th - 0.05)
    # двускатная крыша сланцем
    b.roof_grid(Vector((-W / 2 - 0.3, -th - 0.3, Hh)), Vector((W / 2 + 0.3, 0, 0)), Vector((0, D + 0.6 + th, 0)), 0.1,
                "slate") if False else None
    ridge = Hh + 1.4
    for sx in (-1, 1):
        q = [Vector((sx * (W / 2 + 0.3), -th - 0.3, Hh - 0.1)), Vector((sx * (W / 2 + 0.3), D + 0.3, Hh - 0.1)),
             Vector((0, D + 0.3, ridge)), Vector((0, -th - 0.3, ridge))]
        b.poly_dir(q, "slate", Vector((sx, 0, 1)), grain=Y)
    for y in (-th, D):
        b.poly_dir([Vector((-W / 2, y, Hh)), Vector((W / 2, y, Hh)), Vector((0, y, ridge - 0.1))], "masonry",
                   Vector((0, -1 if y < 0 else 1, 0)))
    # ступени вниз за порогом (первые три видны, дальше темнота)
    for k in range(5 if detail else 2):
        b.aabox((-0.85, 0.2 + 0.55 * k, -0.09 * (k + 1)), (0.85, 0.75 + 0.55 * k, -0.09 * k), "masonry",
                skip=("-z",), grain=X)
    if not detail:
        b.poly_dir([p + Vector((0, -th - 0.06, 0)) for p in (Vector((-0.3, 0, 2.9)), Vector((0.3, 0, 2.9)),
                                                            Vector((0, 0, 2.25)))], "banner", -Y)
        return b.build("undercroft_l1", shade=dark_shade(1.8, 2.5))
    # решётка распахнута наружу
    hinge = Vector((-0.9, -th - 0.05, 0.0))
    t = Vector((math.cos(-1.9), math.sin(-1.9), 0))
    for k in range(5):
        p = hinge + t * (0.1 + 0.2 * k)
        b.aabox(p - Vector((0.025, 0.025, 0)), p + Vector((0.025, 0.025, 2.0)), "iron", skip=("-z",), grain=Z)
    for z in (0.3, 1.2, 1.9):
        b.beam(hinge + Z * z, hinge + t * 0.95 + Z * z, 0.05, 0.03, Vector((-t.y, t.x, 0)), "iron")
    # герб Vey над дверью (tint), два фонаря
    c = Vector((0, -th - 0.06, 2.65))
    shield = [c + Vector((-0.3, 0, 0.25)), c + Vector((0.3, 0, 0.25)), c + Vector((0.28, 0, -0.1)),
              c + Vector((0, 0, -0.4)), c + Vector((-0.28, 0, -0.1))]
    b.poly_dir(shield, "banner", -Y)
    b.poly_dir([p + Vector((0, 0.03, 0)) * 1 + (p - c) * 0.12 for p in shield], "iron", -Y)
    for sx in (-1, 1):
        b.aabox((sx * 1.3 - 0.04, -th - 0.25, 2.0), (sx * 1.3 + 0.04, -th, 2.06), "iron", grain=Y)
        lantern(b, (sx * 1.3, -th - 0.25, 1.65))
    return b.build("undercroft", shade=dark_shade(1.8, 2.5))


@asset
def cave_entrance_lair_01():
    """Логово открытого мира: простой грот с обломками и костями."""
    rng = random.Random(609)
    ol = rough(3.4, 2.6, rng, jag=0.14)
    objs = []
    cliff(objs, ol, 3.5, 609, rocks=3)
    b = bld.Builder(609)
    tunnel(b, ol, rng)
    bones(b, rng, 6, ((-1.6, 1.6), (-2.0, -0.6)))
    objs.append(b.build("lair", shade=cave_shade(3.4, 2.6, moss=0.6)))
    meta("cave_entrance_lair_01", "логова открытого мира", "Shellyard, Sumpmire", "M")
    return objs


def main():
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for name, fn in ASSETS.items():
        if only and name not in only:
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bld._cache.clear()
        objs = fn()
        lod1 = None
        if isinstance(objs, tuple):           # (LOD0, LOD1) — LOD1 построен явно
            objs, lod1 = objs
        export.export_asset(objs, name, "cave", lod=True, lod1_objs=lod1, pivot="origin")
    path = os.path.join(export._ROOT, "raw", "cave", "cave_entrances.json")
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    old.update(META)
    doc = {"_doc": "Входы в данжи (tools/blender/caves.py, docs/CAVES.md). interact — точка интерактива в координатах "
                   "glTF модели (Y вверх, вход смотрит в +Z), radius — радиус кнопки, м; cliff — высота утёса v2 (M 3.5 / L 7), "
                   "в который врезан вход (null — отдельная постройка)."}
    doc.update({k: old[k] for k in sorted(old) if not k.startswith("_")})
    open(path, "w", encoding="utf-8").write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


main()
