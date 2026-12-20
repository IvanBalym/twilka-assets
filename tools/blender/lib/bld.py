"""Общий код построек деревни (реф docs/refs/village_overview.jpg).

Поверхности — тайлящиеся наборы raw/tex (style.material(tiling=...)): у glb нет своих
текстур, UV в тайлах (1 = TILE_M метров, texel density buildings из style.json).
Каждая грань получает планарную UV по своей плоскости: ось u идёт вдоль «волокна»
(для бруса — вдоль бруса, для стены — по горизонтали), плюс случайный сдвиг, чтобы
соседние брусья не повторяли один и тот же участок текстуры.

Builder копит грани по ключам материалов (MATS), build() даёт один объект со слотами.
Задние грани, прижатые к стене, и низ на земле не строятся — камера сверху.
"""
import math
import random

import bmesh
import bpy
from mathutils import Vector, noise

import style

TILE_M = 1024 / style.load()["texel_density_px_per_m"]["buildings"]
Z = Vector((0, 0, 1))

# ключ: (пресет style.json, цвет-множитель из albedo_colors, набор raw/tex или None)
MATS = {
    "timber":  ("wood_old", "timber_tint", "tex/tex_wood_planks"),
    "planks":  ("wood_old", "plank_tint", "tex/tex_wood_planks"),
    "plaster": ("plaster", "plaster_tint", "tex/tex_plaster"),
    "masonry": ("stone", "masonry_tint", "tex/tex_stone_wall"),
    "slate":   ("roof_tile", "roof_slate_tint", "tex/tex_roof_slate"),
    "thatch":  ("thatch_roof", "thatch_tint", "tex/tex_thatch"),
    "log":     ("bark", "log_tint", "tex/tex_log_bark"),
    "window":  ("wood", "window_dark", None),
    "cobble":  ("stone", "stone_tint", "ground/ground_cobble"),
    "cloth":   ("cloth", "cloth_tint", None),       # навесы лавок; цвет — tint в игре
    "iron":    ("iron_rusty", "iron_tint", None),
    # лес и берег (veg_deadwood.py, veg_mushroom.py)
    "wood_end":  ("wood", "wood_end_tint", None),        # спил / слом: светлая древесина
    "mush_cap":  ("mushroom", "mushroom_cap", None),
    "mush_stem": ("mushroom", "mushroom_stem", None),
    # добыча жижи (props_oil.py)
    "ooze":      ("ooze", "ooze_black", None),
    "crust":     ("mud_wet", "tar_crust", None),       # корка вокруг смоляного кармана (props_tar.py)
    # итерация 3: знамёна и свечи (props_village.py)
    "banner":    ("cloth", "banner_cloth", None),    # ткань знамени: цвет фракции — tint в игре
    "wax":       ("wax", "candle_wax", None),
    "mirror":    ("ice", "mirror_dark", None),       # гладь чаши Алтаря Отражений: тёмная, почти зеркальная
    # входы в данжи (caves.py)
    "bone":      ("bone", "bone_tint", None),
    "void":      ("stone", "cave_void", None),        # дно тоннеля: темнота
    "seal":      ("wax", "seal_wax", None),           # сургуч печатей
    # ярус II (tier2.py)
    "turf":      ("moss", "turf_tint", "ground/ground_moss"),    # дёрн на холме землянки
    "char":      ("bark", "bark_charred", "tex/tex_log_bark"),   # обугленная кора и брус
    "chitin":    ("bone", "chitin_tint", None),                  # панцири Husks
    "bronze":    ("iron", "bell_bronze", None),                  # колокол
    "rust":      ("iron_rusty", "rust_tint", None),              # ржавая медь котла (bld_still_ruin)
}
TINTABLE = {"cloth", "banner"}
GLOW = {"glow_cyan": "spirit_cyan", "glow_void": "void_green", "glow_ooze": "ooze_violet",
        "glow_ooze_dim": "ooze_violet", "glow_ember": "fire_orange"}
GLOW_STRENGTH = {"glow_ooze_dim": 0.5, "glow_ember": 1.2}   # отлив на глади смоляных луж и карманов (props_tar.py): блик, не лампа
# масштаб UV: сколько тайлов на TILE_M (сланец в рефе мельче, чем в скане)
UV_SCALE = {"slate": 2.0, "thatch": 1.5}
_cache = {}


def mat(key):
    if key in _cache and _cache[key].name in bpy.data.materials:
        return _cache[key]
    st = style.load()
    if key == "glow":   # освещённое окно: тёплое свечение очага
        m = style.material("bld_window_lit", "wood", base_color=st["albedo_colors"]["window_dark"],
                           emissive_key="fire_orange", emissive_strength=1.5)
    elif key in GLOW:   # руны, жаровни: свечение по палитре style.json → emissive
        m = style.material("bld_" + key, "stone", base_color=st["albedo_colors"]["window_dark"],
                           emissive_key=GLOW[key], emissive_strength=GLOW_STRENGTH.get(key, 2.0))
    elif key == "ruin":  # тёсаный камень руин: та же скала, что у валунов (triplanar), мох — COLOR_0
        m = style.material("bld_ruin", "stone", base_color=st["albedo_colors"]["ruin_tint"],
                           triplanar="rock_cliff_01")
    elif key == "ice":   # лёд: тот же набор, что у льдин (frozen_shore.py), triplanar
        m = style.material("bld_ice", "ice", base_color=st["albedo_colors"]["ice_tint"], triplanar="ground_ice_cracked")
    elif key == "gold":
        m = style.material("bld_gold", "gold", base_color=st["albedo_colors"]["gold_tint"])
    else:
        preset, tint, til = MATS[key]
        m = style.material("bld_" + key, preset, base_color=st["albedo_colors"][tint], tiling=til,
                           tintable=key in TINTABLE)
    _cache[key] = m
    return m


def perp(n):
    t = Z.cross(n)
    if t.length < 1e-4:
        t = Vector((1, 0, 0))
    return t.normalized()


class Builder:
    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.polys = []  # (verts, key, grain, (du, dv))

    # --- примитивы -----------------------------------------------------
    def poly(self, verts, key, grain=None, off=None):
        verts = [Vector(v) for v in verts]
        # вырожденные вершины (нос лодки, конец профиля на оси) — выбросить
        clean = []
        for v in verts:
            if not clean or (v - clean[-1]).length > 1e-6:
                clean.append(v)
        if len(clean) > 1 and (clean[0] - clean[-1]).length < 1e-6:
            clean.pop()
        if len(clean) < 3:
            return
        verts = clean
        if off is None:
            off = (self.rng.random(), self.rng.random())
        self.polys.append((verts, key, grain, off))

    def box(self, o, ax, ay, az, key, skip=(), grain=None):
        """Параллелепипед: угол o, рёбра-векторы ax, ay, az (правая тройка).
        skip — грани, которые не строить: '-x','+x','-y','+y','-z','+z'."""
        o, ax, ay, az = Vector(o), Vector(ax), Vector(ay), Vector(az)
        if ax.cross(ay).dot(az) < 0:  # левая тройка: отражаем по ax, чтобы нормали смотрели наружу
            sw = {"-x": "+x", "+x": "-x"}
            skip = tuple(sw.get(k, k) for k in skip)
            o, ax = o + ax, -ax
        c = [o + ax * i + ay * j + az * k for k in (0, 1) for j in (0, 1) for i in (0, 1)]
        faces = {"-z": (0, 2, 3, 1), "+z": (4, 5, 7, 6), "-y": (0, 1, 5, 4),
                 "+y": (2, 6, 7, 3), "-x": (0, 4, 6, 2), "+x": (1, 3, 7, 5)}
        off = (self.rng.random(), self.rng.random())
        g = grain if grain is not None else ax
        for k, f in faces.items():
            if k not in skip:
                self.poly([c[i] for i in f], key, g, off)

    def aabox(self, lo, hi, key, skip=(), grain=None):
        lo, hi = Vector(lo), Vector(hi)
        d = hi - lo
        self.box(lo, (d.x, 0, 0), (0, d.y, 0), (0, 0, d.z), key, skip, grain)

    def beam(self, a, b, w, d, n, key, back=True, ends=True):
        """Брус от a до b: ширина w в плоскости (перпендикулярно n), толщина d наружу по n.
        Задняя грань (к стене) не строится, если back=False."""
        a, b, n = Vector(a), Vector(b), Vector(n).normalized()
        u = b - a
        v = n.cross(u).normalized() * w
        skip = set()
        if not back:
            skip.add("-z")          # оси: ax = u (вдоль), ay = v (ширина), az = n·d; −z — к стене
        if not ends:
            skip |= {"-x", "+x"}
        if u.cross(v).dot(n) < 0:
            v = -v
        self.box(a - v * 0.5, u, v, n * d, key, skip, grain=u)

    def poly_dir(self, verts, key, hint, grain=None, off=None):
        """Face whose normal points towards hint (winding flips itself).
        The normal is Newell's (area-weighted over the whole polygon), not the first three vertices: a concave first
        corner (puddles, irregular slabs) used to flip the face."""
        verts = [Vector(v) for v in verts]
        n = Vector((0.0, 0.0, 0.0))
        for p, q in zip(verts, verts[1:] + verts[:1]):
            n += p.cross(q)
        if n.dot(Vector(hint)) < 0:
            verts = verts[::-1]
        self.poly(verts, key, grain, off)

    def log(self, a, c, r, key="log", sides=7, point=0.0, cap=True, tip_key="timber", phase=0.0):
        """Бревно от a до c радиуса r; point > 0 — заострённый конец длиной point.
        Низ (у a) не закрывается — он в земле или прижат."""
        a, c = Vector(a), Vector(c)
        d = (c - a).normalized()
        u = perp(d) if abs(d.z) < 0.99 else Vector((1, 0, 0))
        u = (u - d * u.dot(d)).normalized()
        v = d.cross(u)
        ra, rc = [], []
        for i in range(sides):
            t = phase + 2 * math.pi * i / sides
            rr = r * (1 + 0.06 * math.sin(3 * t + phase * 7))
            w = u * (math.cos(t) * rr) + v * (math.sin(t) * rr)
            ra.append(a + w)
            rc.append(c + w)
        off = (self.rng.random(), self.rng.random())
        for i in range(sides):
            j = (i + 1) % sides
            self.poly([ra[i], ra[j], rc[j], rc[i]], key, d, off)
        if point > 0:
            tip = c + d * point
            for i in range(sides):
                j = (i + 1) % sides
                self.poly([rc[i], rc[j], tip], tip_key, d, off)
        elif cap:
            self.poly(rc, tip_key, u)

    def lathe(self, center, profile, key, sides=12, axis=Z, cap=True, cap_key=None, phase=0.0, grain=None):
        """Тело вращения: profile — [(r, h)] вдоль оси axis от center. Нормали наружу по ходу
        профиля (вверх снаружи, вниз внутри — как у стенок колодца). cap — крышка последнего
        кольца (если r > 0)."""
        center, a = Vector(center), Vector(axis).normalized()
        u = perp(a) if abs(a.z) < 0.99 else Vector((1, 0, 0))
        u = (u - a * u.dot(a)).normalized()
        v = a.cross(u)
        rings = []
        for r, h in profile:
            ring = []
            for i in range(sides):
                t = phase + 2 * math.pi * i / sides
                ring.append(center + a * h + (u * math.cos(t) + v * math.sin(t)) * r)
            rings.append(ring)
        off = (self.rng.random(), self.rng.random())
        g = grain if grain is not None else a
        for j in range(len(rings) - 1):
            ra, rb = rings[j], rings[j + 1]
            for i in range(sides):
                k = (i + 1) % sides
                self.poly([ra[i], ra[k], rb[k], rb[i]], key, g, off)
        if cap and profile[-1][0] > 1e-4:
            self.poly(rings[-1], cap_key or key, u, off)
        return rings

    def pyramid(self, center, hx, hy, z, h, key, th=0.15):
        """Шатровая крыша: карниз — прямоугольник ±hx × ±hy на высоте z, вершина на z + h."""
        cx, cy = center[0], center[1]
        cs = [Vector((cx - hx, cy - hy, z)), Vector((cx + hx, cy - hy, z)),
              Vector((cx + hx, cy + hy, z)), Vector((cx - hx, cy + hy, z))]
        apex = Vector((cx, cy, z + h))
        off = (self.rng.random(), self.rng.random())
        for i in range(4):
            a, c = cs[i], cs[(i + 1) % 4]
            mid = (a + c) * 0.5 - Vector((cx, cy, z))
            self.poly_dir([a, c, apex], key, mid + Z * 0.5, grain=c - a, off=off)
            self.poly_dir([a - Z * th, c - Z * th, c, a], key, mid, grain=c - a, off=off)

    def merlons(self, a, c, n, z, h=0.7, w=0.6, gap=0.45, d=0.5, key="masonry"):
        """Зубцы вдоль стены от a до c (по верху z), толщина d внутрь от наружной плоскости
        (n — наружу)."""
        a, c, n = Vector(a), Vector(c), Vector(n)
        L = (c - a).length
        t = (c - a).normalized()
        k = max(1, int((L + gap) / (w + gap)))
        step = L / k
        for i in range(k):
            p0 = a + t * (i * step + (step - w) / 2)
            self.box(p0 - n * d + Z * z, t * w, n * d, Z * h, key, skip=("-z",))

    def quoins(self, corner, da, db, z0, z1, size=0.45, out=0.05, key="masonry"):
        """Угловые блоки кладки: чередуются длинной стороной по da и db, выступают на out."""
        corner, da, db = Vector(corner), Vector(da).normalized(), Vector(db).normalized()
        z = z0
        k = 0
        while z + size * 0.6 < z1:
            h = min(size * 0.62, z1 - z)
            la, lb = (size * 1.3, size * 0.7) if k % 2 == 0 else (size * 0.7, size * 1.3)
            o = corner - da * out - db * out + Z * z
            self.box(o, da * (la + out), db * (lb + out), Z * (h - 0.04), key, skip=("-z",))
            z += h
            k += 1

    def slab(self, o, e1, e2, th, key):
        """Плита (скат крыши): угол o, e1 — вдоль карниза (волокно), e2 — вверх по скату,
        толщина th в сторону верхней нормали."""
        e1, e2 = Vector(e1), Vector(e2)
        n = e1.cross(e2).normalized()
        if n.z < 0:
            n = -n
        self.box(o, e1, e2, n * th, key, grain=e1)

    def roof_grid(self, o, e1, e2, th, key, sag=0.08, wobble=0.025, step=0.9, nv=3):
        """Скат с прогибом: верх — сетка (прогиб к середине по e1 и к коньку, мелкая неровность),
        торцы толщиной th по всем четырём краям, низ не строится (камера сверху).
        Возвращает функцию top(u, v) -> точка верха (для конька и мансард)."""
        o, e1, e2 = Vector(o), Vector(e1), Vector(e2)
        n = e1.cross(e2).normalized()
        flip = n.z < 0          # обход граней должен давать нормаль наружу (вверх)
        if flip:
            n = -n
        nu = max(3, round(e1.length / step))
        seed = self.rng.random() * 100

        def disp(u, v):
            d = -sag * math.sin(math.pi * u) * (0.35 + 0.65 * v)
            if 0 < u < 1:
                d += wobble * noise.noise(Vector((u * nu * 0.9, v * 2.1, seed)))
            return d

        def top(u, v):
            return o + e1 * u + e2 * v + n * (th + disp(u, v))

        def low(u, v):
            return o + e1 * u + e2 * v + n * disp(u, v)

        off = (self.rng.random(), self.rng.random())

        def emit(q, g):
            self.poly(q[::-1] if flip else q, key, g, off)

        us = [i / nu for i in range(nu + 1)]
        vs = [j / nv for j in range(nv + 1)]
        for i in range(nu):
            for j in range(nv):
                q = [top(us[i], vs[j]), top(us[i + 1], vs[j]), top(us[i + 1], vs[j + 1]), top(us[i], vs[j + 1])]
                emit(q, e1)
        # торцы: карниз (v=0), конёк (v=1), фронтонные края (u=0, u=1)
        for i in range(nu):
            a, c = us[i], us[i + 1]
            emit([low(a, 0), low(c, 0), top(c, 0), top(a, 0)], e1)
            emit([top(a, 1), top(c, 1), low(c, 1), low(a, 1)], e1)
        for j in range(nv):
            a, c = vs[j], vs[j + 1]
            emit([low(0, c), low(0, a), top(0, a), top(0, c)], e2)
            emit([low(1, a), low(1, c), top(1, c), top(1, a)], e2)
        return top

    # --- сборка ----------------------------------------------------------
    def tris(self):
        return sum(len(p[0]) - 2 for p in self.polys)

    def build(self, name, shade=None):
        """shade(p, key) -> (r, g, b): множитель цвета вершины (COLOR_0): затенение у земли,
        под свесом, мох. glTF умножает COLOR_0 на base color — так же сделает игра."""
        keys = []
        bm = bmesh.new()
        uvl = bm.loops.layers.uv.new("UVMap")
        coll = bm.loops.layers.float_color.new("Col") if shade else None
        for verts, key, grain, off in self.polys:
            if key not in keys:
                keys.append(key)
            vs = [bm.verts.new(v) for v in verts]
            try:
                f = bm.faces.new(vs)
            except ValueError:
                continue
            f.material_index = keys.index(key)
            n = (verts[1] - verts[0]).cross(verts[2] - verts[0])
            if n.length < 1e-9 and len(verts) > 3:
                n = (verts[2] - verts[0]).cross(verts[3] - verts[0])
            n = n.normalized()
            g = Vector(grain) if grain is not None else perp(n)
            t = g - n * g.dot(n)
            t = t.normalized() if t.length > 1e-4 else perp(n)
            bt = n.cross(t)
            k = UV_SCALE.get(key, 1.0) / TILE_M
            for loop in f.loops:
                p = loop.vert.co
                loop[uvl].uv = (p.dot(t) * k + off[0], p.dot(bt) * k + off[1])
                if coll:
                    loop[coll] = (*shade(p, key, n), 1.0)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = False
        if shade:
            me.color_attributes.active_color = me.color_attributes["Col"]
        obj = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(obj)
        for k in keys:
            me.materials.append(mat(k))
        return obj


# --- затенение и мох ------------------------------------------------------

def _smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


WALLS = {"plaster", "masonry", "timber", "planks", "log", "window"}
ROOFS = {"slate", "thatch"}


def house_shade(z_eave, seed=0.0, moss=0.35):
    """Вершинный множитель для построек: темнее у земли (грязь, AO), под свесом крыши,
    на крышах — пятна мха/копоти к карнизу. Цвета из style.json → albedo_colors."""
    st = style.load()["albedo_colors"]
    mc = style.hex_to_linear(st["moss_tint"])[:3]

    def f(p, key, n=None):
        if key in ROOFS:
            nz = noise.noise(Vector((p.x * 0.45, p.y * 0.45, p.z * 0.45 + seed)))
            m = _smooth((nz + 0.15) * 2.2) * moss * (1.0 - 0.6 * _smooth((p.z - z_eave) / 3.0))
            return tuple(1 - m + m * c for c in mc)
        if key in WALLS:
            k = 0.62 + 0.38 * _smooth(p.z / 1.3)
            k *= 1.0 - 0.22 * _smooth((p.z - (z_eave - 0.9)) / 0.9) if p.z <= z_eave + 0.05 else 1.0
            return (k, k, k)
        return (1.0, 1.0, 1.0)
    return f


def ruin_shade(seed=0.0, moss=0.6, z_ground=0.0):
    """Камень руин: мох на верхних гранях и пятнами у земли (по нормали и шуму), низ темнее.
    Дерево и железо — только затенение у земли."""
    st = style.load()["albedo_colors"]
    mc = style.hex_to_linear(st["ruin_moss_tint"])[:3]   # светлый: COLOR_0 только умножает

    def f(p, key, n=None):
        k = 0.6 + 0.4 * _smooth((p.z - z_ground) / 1.2)
        if key != "ruin":
            return (k, k, k)
        up = max(n.z, 0.0) if n is not None else 0.0
        nz = noise.noise(Vector((p.x * 0.8, p.y * 0.8, p.z * 0.8 + seed)))
        m = moss * _smooth(up * 1.5 + nz * 1.0 - 0.1)
        m = max(m, moss * 0.7 * _smooth(nz * 1.5 + 0.2 - (p.z - z_ground) * 1.2))  # мох у земли
        return tuple(k * (1 - m + m * c) for c in mc)
    return f


def deadwood_shade(seed=0.0, moss=0.5, z_ground=0.0):
    """Брёвна, пни, коряги: темнее у земли, мох на верхних гранях коры (по нормали и шуму).
    Спил — только затенение у земли. Цвета — style.json → albedo_colors (ruin_moss_tint:
    COLOR_0 только умножает, поэтому мох светлый, зелень даёт умножение на кору)."""
    st = style.load()["albedo_colors"]
    mc = style.hex_to_linear(st["ruin_moss_tint"])[:3]

    def f(p, key, n=None):
        k = 0.65 + 0.35 * _smooth((p.z - z_ground) / 0.5)
        if key != "log":
            return (k, k, k)
        up = max(n.z, 0.0) if n is not None else 0.0
        nz = noise.noise(Vector((p.x * 1.6, p.y * 1.6, p.z * 1.6 + seed)))
        m = moss * _smooth(up * 1.6 + nz * 1.2 - 0.35)
        return tuple(k * (1 - m + m * c) for c in mc)
    return f


# --- фахверковый дом -------------------------------------------------------

def _rect(cx, cy, hx, hy):
    """Углы прямоугольника против часовой: (точка, нормаль наружу стены после неё)."""
    return [Vector((cx - hx, cy - hy, 0)), Vector((cx + hx, cy - hy, 0)),
            Vector((cx + hx, cy + hy, 0)), Vector((cx - hx, cy + hy, 0))]


def window(b, p, t, n, w, h, lit, detail, shutters=False):
    """Окно на стене: p — низ-центр проёма на плоскости стены, t — ось вдоль стены, n — наружу."""
    hw = w / 2
    pane = [p - t * hw + n * 0.012, p + t * hw + n * 0.012,
            p + t * hw + Z * h + n * 0.012, p - t * hw + Z * h + n * 0.012]
    b.poly(pane, "glow" if lit else "window")
    if not detail:
        return
    fw, fd = 0.09, 0.07
    b.beam(p - t * (hw + fw / 2), p - t * (hw + fw / 2) + Z * h, fw, fd, n, "timber", back=False)
    b.beam(p + t * (hw + fw / 2), p + t * (hw + fw / 2) + Z * h, fw, fd, n, "timber", back=False)
    b.beam(p - t * (hw + fw) + Z * (h + fw / 2), p + t * (hw + fw) + Z * (h + fw / 2), fw, fd, n, "timber", back=False)
    # подоконник шире и толще
    b.beam(p - t * (hw + 0.14) - Z * 0.05, p + t * (hw + 0.14) - Z * 0.05, 0.1, 0.12, n, "timber", back=False)
    # средник и перекладина
    b.beam(p + Z * 0.0 + n * 0.012, p + Z * h + n * 0.012, 0.04, 0.03, n, "timber", back=False, ends=False)
    b.beam(p - t * hw + Z * (h * 0.55) + n * 0.012, p + t * hw + Z * (h * 0.55) + n * 0.012, 0.04, 0.03, n,
           "timber", back=False, ends=False)
    if shutters:
        for sgn in (-1, 1):
            a = math.radians(60)  # распахнуты наружу
            d = t * sgn * math.cos(a) + n * math.sin(a)
            o = p + t * sgn * (hw + fw) + n * 0.02
            b.box(o, d * (hw * 0.95), Z * h, d.cross(Z).normalized() * (0.04 * sgn), "planks", grain=Z)


def door(b, p, t, n, w, h, detail, canopy=True):
    """Дверь: p — низ-центр проёма (порог) на плоскости стены. Ступени до земли (z=0)."""
    hw = w / 2
    o = p - t * hw + n * 0.01
    b.box(o, t * w, n * 0.05, Z * h, "planks", skip=("-y", "-z"), grain=Z)
    zg = p.z
    if zg > 0.05:
        g = p - Z * zg
        b.box(g - t * (hw + 0.2), t * (w + 0.4), n * 0.4, Z * zg, "masonry", skip=("-y", "-z"))
        if zg > 0.3:
            b.box(g - t * (hw + 0.3) + n * 0.4, t * (w + 0.6), n * 0.35, Z * (zg * 0.5), "masonry",
                  skip=("-y", "-z"))
    if detail:
        fw, fd = 0.12, 0.09
        b.beam(p - t * (hw + fw / 2), p - t * (hw + fw / 2) + Z * (h + fw), fw, fd, n, "timber", back=False)
        b.beam(p + t * (hw + fw / 2), p + t * (hw + fw / 2) + Z * (h + fw), fw, fd, n, "timber", back=False)
        b.beam(p - t * (hw + fw) + Z * (h + fw / 2), p + t * (hw + fw) + Z * (h + fw / 2), fw, fd, n, "timber", back=False)
        # козырёк над дверью
        if canopy:
            b.slab(p - t * (hw + 0.35) + Z * (h + 0.75), t * (w + 0.7), -n * 0.0 + n * 0.75 - Z * 0.35, 0.07, "planks")


def gable_house(b, L, D, floors, rng, *, floor_h=2.5, plinth=0.55, stone_ground=False, jetty=0.25,
                pitch=52, overhang=0.35, gable_over=0.3, lit=0.5, chimney=True, dormer=False,
                roof="slate", detail=True, panel=1.25, walls="plaster", porch=False, sign=False,
                gable_windows=True):
    """Фахверковый дом с двускатной крышей, конёк вдоль X. Фасад с дверью — к −Y.
    L × D — габарит первого этажа, floors — этажей до чердака."""
    tw, td = 0.16, 0.06          # брус фахверка: ширина, вынос от стены
    z = 0.0
    hx, hy = L / 2, D / 2
    # цоколь
    b.aabox((-hx - 0.06, -hy - 0.06, -0.3), (hx + 0.06, hy + 0.06, plinth), "masonry", skip=("-z",))
    z = plinth
    windows = []
    for fl in range(floors):
        e = jetty * fl
        x0, x1, y0, y1 = -hx - e, hx + e, -hy - e, hy + e
        z0, z1 = z, z + floor_h
        stone = stone_ground and fl == 0
        wall_key = "masonry" if stone else walls
        b.aabox((x0, y0, z0), (x1, y1, z1), wall_key, skip=("-z", "+z"),
                grain=Z if wall_key == "planks" else None)
        framed = not stone and walls == "plaster"
        if fl > 0:
            # выносной пояс (балки перекрытия) под нависанием
            b.aabox((x0 - 0.02, y0 - 0.02, z0 - 0.18), (x1 + 0.02, y1 + 0.02, z0 + 0.02), "timber",
                    skip=("+z",), grain=Vector((1, 0, 0)))
            if detail:
                # торцы балок перекрытия под нависанием (спереди и сзади)
                nj = max(3, int(L / 0.7))
                for sx in range(nj + 1):
                    x = -hx + 0.2 + sx * (L - 0.4) / nj
                    b.aabox((x - 0.07, y0 - 0.04, z0 - 0.32), (x + 0.07, y0 + jetty, z0 - 0.18), "timber",
                            skip=("+z", "+y"), grain=Vector((0, 1, 0)))
                    b.aabox((x - 0.07, y1 - jetty, z0 - 0.32), (x + 0.07, y1 + 0.04, z0 - 0.18), "timber",
                            skip=("+z", "-y"), grain=Vector((0, 1, 0)))
        sides = [  # (начало, конец, нормаль)
            (Vector((x0, y0, z0)), Vector((x1, y0, z0)), Vector((0, -1, 0))),
            (Vector((x1, y0, z0)), Vector((x1, y1, z0)), Vector((1, 0, 0))),
            (Vector((x1, y1, z0)), Vector((x0, y1, z0)), Vector((0, 1, 0))),
            (Vector((x0, y1, z0)), Vector((x0, y0, z0)), Vector((-1, 0, 0))),
        ]
        for wi, (a, c, n) in enumerate(sides):
            t = (c - a).normalized()
            wl = (c - a).length
            np_ = max(2, round(wl / panel))
            pw = wl / np_
            h = floor_h
            if framed:
                # нижний и верхний брус, угловые стойки
                b.beam(a + n * 0.0, c, tw, td, n, "timber", back=False)
                b.beam(a + Z * (h - tw / 2), c + Z * (h - tw / 2), tw, td, n, "timber", back=False)
                b.beam(a + t * (tw / 2), a + t * (tw / 2) + Z * h, tw, td + 0.02, n, "timber", back=False)
                b.beam(c - t * (tw / 2), c - t * (tw / 2) + Z * h, tw, td + 0.02, n, "timber", back=False)
            for k in range(np_):
                pa = a + t * (k * pw)
                pc = pa + t * (pw / 2)
                if framed and k > 0:
                    b.beam(pa, pa + Z * h, tw * 0.85, td, n, "timber", back=False)
                is_door = fl == 0 and wi == 0 and k == np_ // 2
                is_win = not is_door and ((wi in (0, 2) and k % 2 == 1) or (wi in (1, 3) and k == np_ // 2))
                if is_door:
                    door(b, pc, t, n, min(1.05, pw - 0.3), 2.0, detail, canopy=not porch)
                elif is_win:
                    ww = min(0.8, pw - 0.42)
                    if framed:
                        b.beam(pa + Z * 0.8, pa + t * pw + Z * 0.8, tw * 0.75, td, n, "timber", back=False,
                               ends=False)
                    windows.append((pc + Z * 0.9, t, n, ww, 1.05, fl))
                elif detail and framed:
                    # раскос или андреевский крест
                    m = 0.1
                    p0, p1 = pa + t * m + Z * m, pa + t * (pw - m) + Z * (h - m)
                    q0, q1 = pa + t * (pw - m) + Z * m, pa + t * m + Z * (h - m)
                    if fl > 0 and rng.random() < 0.6:
                        b.beam(p0, p1, tw * 0.75, td * 0.9, n, "timber", back=False)
                        b.beam(q0, q1, tw * 0.75, td * 0.8, n, "timber", back=False)
                    else:
                        b.beam(*(rng.choice(((p0, p1), (q0, q1)))), tw * 0.75, td * 0.9, n, "timber", back=False)
        z = z1
    for (p, t, n, ww, wh, fl) in windows:
        window(b, p, t, n, ww, wh, rng.random() < lit, detail, shutters=detail and fl == 0 and rng.random() < 0.6)

    # крыша
    e = jetty * (floors - 1)
    hxr, hyr = hx + e, hy + e
    zt = z
    rise = (hyr + overhang) * math.tan(math.radians(pitch))
    ridge = zt + hyr * math.tan(math.radians(pitch))
    zeave = ridge - rise
    xa, xb = -hxr - gable_over, hxr + gable_over
    th = 0.22 if roof == "thatch" else 0.14
    tops = []
    for sgn in (-1, 1):
        ea = Vector((xa, sgn * (hyr + overhang), zeave))
        if detail:
            tops.append(b.roof_grid(ea, Vector((xb - xa, 0, 0)), Vector((0, -sgn * (hyr + overhang), ridge - zeave)),
                                    th, roof, sag=0.06 + 0.01 * L, nv=3))
        else:   # LOD1: тот же прогиб на грубой сетке
            tops.append(b.roof_grid(ea, Vector((xb - xa, 0, 0)), Vector((0, -sgn * (hyr + overhang), ridge - zeave)),
                                    th, roof, sag=0.06 + 0.01 * L, wobble=0.0, step=1.6, nv=2))
    # конёк: по прогибу скатов
    nseg = max(3, round((xb - xa) / (0.9 if detail else 1.6)))
    for i in range(nseg):
        u0, u1 = i / nseg, (i + 1) / nseg
        a = (tops[0](u0, 1) + tops[1](u0, 1)) * 0.5
        c = (tops[0](u1, 1) + tops[1](u1, 1)) * 0.5
        b.beam(a - Z * 0.06, c - Z * 0.06, 0.3, 0.14, Z, "timber" if roof == "slate" else roof, back=False,
               ends=i in (0, nseg - 1))
    # фронтоны
    for sx in (-1, 1):
        x = sx * hxr
        tri = [Vector((x, -hyr, zt)), Vector((x, hyr, zt)), Vector((x, 0, ridge))]
        if sx < 0:
            tri = tri[::-1]
        b.poly(tri, "plaster" if walls == "plaster" else walls, grain=Z if walls == "planks" else None)
        n = Vector((sx, 0, 0))
        if detail and walls == "plaster":
            # стойка над окном, ригель, ветровые доски по краю крыши
            b.beam(Vector((x, 0, zt + 1.45)), Vector((x, 0, ridge - 0.1)), tw, td, n, "timber", back=False)
            yc = hyr * 0.5
            zc = zt + (hyr - yc) * math.tan(math.radians(pitch))
            b.beam(Vector((x, -yc, zc)), Vector((x, yc, zc)), tw, td, n, "timber", back=False)
            b.beam(Vector((x, -hyr, zt)), Vector((x, hyr, zt)), tw, td, n, "timber", back=False)
            for sgn in (-1, 1):
                b.beam(Vector((sx * (hxr + gable_over), sgn * (hyr + overhang), zeave)),
                       Vector((sx * (hxr + gable_over), 0, ridge)) , 0.22, 0.05, n, "planks", back=True)
        if gable_windows and ridge - zt > 2.0:
            window(b, Vector((x, 0.0, zt + 0.5)), Vector((0, -sx, 0)), n, 0.6, 0.8, rng.random() < lit, detail)
    # труба
    if chimney:
        cx = hxr * 0.55
        cy = hyr * 0.35
        b.aabox((cx - 0.32, cy - 0.32, zt + 0.5), (cx + 0.32, cy + 0.32, ridge + 0.9), "masonry",
                skip=("-z",))
        if detail:
            b.aabox((cx - 0.4, cy - 0.4, ridge + 0.9), (cx + 0.4, cy + 0.4, ridge + 1.02), "masonry",
                    skip=())
    # мансардное окно на переднем скате
    if dormer:
        tp = math.tan(math.radians(pitch))
        dw, ydor = 1.4, -hyr * 0.62
        zroof = ridge - (-ydor) * tp            # поверхность ската над фасадом мансарды
        zb, zr = zroof - 0.1, zroof + 1.05
        depth = (zr - zroof) / tp + 0.3         # до пересечения со скатом
        b.aabox((-dw / 2, ydor, zb), (dw / 2, ydor + depth, zr), "plaster", skip=("-z", "+y", "+z"))
        window(b, Vector((0, ydor, zb + 0.2)), Vector((1, 0, 0)), Vector((0, -1, 0)), 0.6, 0.7,
               rng.random() < lit + 0.3, detail)
        rr, rh = dw / 2 + 0.18, 0.6
        for sgn in (-1, 1):
            b.slab(Vector((sgn * rr, ydor - 0.25, zr - 0.08)), Vector((0, depth + 0.25, 0)),
                   Vector((-sgn * rr, 0, rh)), 0.1, roof)
        b.poly([Vector((-dw / 2, ydor, zr)), Vector((dw / 2, ydor, zr)), Vector((0, ydor, zr + rh - 0.08))],
               "plaster")
    # крыльцо-навес вдоль фасада (таверна): столбы и односкатная крыша
    if porch:
        pd, ph = 1.8, plinth + 2.55
        y0 = -hy
        b.aabox((-hx + 0.3, y0 - pd, 0.0), (hx - 0.3, y0, plinth * 0.6), "planks", skip=("-z", "+y"),
                grain=Vector((1, 0, 0)))
        npst = max(2, round((L - 0.6) / 2.2))
        for i in range(npst + 1):
            x = -hx + 0.45 + i * (L - 0.9) / npst
            b.aabox((x - 0.09, y0 - pd + 0.1, 0.0), (x + 0.09, y0 - pd + 0.28, ph - 0.2), "timber",
                    grain=Z)
        b.aabox((-hx + 0.3, y0 - pd + 0.08, ph - 0.32), (hx - 0.3, y0 - pd + 0.3, ph - 0.14), "timber",
                grain=Vector((1, 0, 0)))
        o = Vector((-hx + 0.15, y0 - pd - 0.25, ph - 0.35))
        if detail:
            b.roof_grid(o, Vector((L - 0.3, 0, 0)), Vector((0, pd + 0.25, 0.8)), 0.1, roof, sag=0.05, nv=1)
        else:
            b.slab(o, Vector((L - 0.3, 0, 0)), Vector((0, pd + 0.25, 0.8)), 0.1, roof)
    # вывеска на кронштейне у угла фасада
    if sign:
        x = -hx - 0.05
        zs = plinth + floor_h + 0.6
        b.aabox((x - 1.0, -hy - 0.06, zs), (x, -hy + 0.06, zs + 0.1), "timber", grain=Vector((1, 0, 0)))
        b.aabox((x - 0.95, -hy - 0.03, zs - 0.75), (x - 0.15, -hy + 0.03, zs - 0.05), "planks",
                grain=Vector((1, 0, 0)))
    return {"ridge": ridge, "z_eave": zt}
