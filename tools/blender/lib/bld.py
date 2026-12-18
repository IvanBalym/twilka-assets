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
from mathutils import Vector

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
}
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
    else:
        preset, tint, til = MATS[key]
        m = style.material("bld_" + key, preset, base_color=st["albedo_colors"][tint], tiling=til)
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

    def slab(self, o, e1, e2, th, key):
        """Плита (скат крыши): угол o, e1 — вдоль карниза (волокно), e2 — вверх по скату,
        толщина th в сторону верхней нормали."""
        e1, e2 = Vector(e1), Vector(e2)
        n = e1.cross(e2).normalized()
        if n.z < 0:
            n = -n
        self.box(o, e1, e2, n * th, key, grain=e1)

    # --- сборка ----------------------------------------------------------
    def tris(self):
        return sum(len(p[0]) - 2 for p in self.polys)

    def build(self, name):
        keys = []
        bm = bmesh.new()
        uvl = bm.loops.layers.uv.new("UVMap")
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
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = False
        obj = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(obj)
        for k in keys:
            me.materials.append(mat(k))
        return obj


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


def door(b, p, t, n, w, h, detail):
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
        b.slab(p - t * (hw + 0.35) + Z * (h + 0.75), t * (w + 0.7), -n * 0.0 + n * 0.75 - Z * 0.35, 0.07, "planks")


def gable_house(b, L, D, floors, rng, *, floor_h=2.5, plinth=0.55, stone_ground=False, jetty=0.25,
                pitch=52, overhang=0.35, gable_over=0.3, lit=0.5, chimney=True, dormer=False,
                roof="slate", detail=True, panel=1.25):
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
        b.aabox((x0, y0, z0), (x1, y1, z1), "masonry" if stone else "plaster", skip=("-z", "+z"))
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
        walls = [  # (начало, конец, нормаль)
            (Vector((x0, y0, z0)), Vector((x1, y0, z0)), Vector((0, -1, 0))),
            (Vector((x1, y0, z0)), Vector((x1, y1, z0)), Vector((1, 0, 0))),
            (Vector((x1, y1, z0)), Vector((x0, y1, z0)), Vector((0, 1, 0))),
            (Vector((x0, y1, z0)), Vector((x0, y0, z0)), Vector((-1, 0, 0))),
        ]
        for wi, (a, c, n) in enumerate(walls):
            t = (c - a).normalized()
            wl = (c - a).length
            np_ = max(2, round(wl / panel))
            pw = wl / np_
            h = floor_h
            if not stone:
                # нижний и верхний брус, угловые стойки
                b.beam(a + n * 0.0, c, tw, td, n, "timber", back=False)
                b.beam(a + Z * (h - tw / 2), c + Z * (h - tw / 2), tw, td, n, "timber", back=False)
                b.beam(a + t * (tw / 2), a + t * (tw / 2) + Z * h, tw, td + 0.02, n, "timber", back=False)
                b.beam(c - t * (tw / 2), c - t * (tw / 2) + Z * h, tw, td + 0.02, n, "timber", back=False)
            for k in range(np_):
                pa = a + t * (k * pw)
                pc = pa + t * (pw / 2)
                if not stone and k > 0:
                    b.beam(pa, pa + Z * h, tw * 0.85, td, n, "timber", back=False)
                is_door = fl == 0 and wi == 0 and k == np_ // 2
                is_win = not is_door and ((wi in (0, 2) and k % 2 == 1) or (wi in (1, 3) and k == np_ // 2))
                if is_door:
                    door(b, pc, t, n, min(1.05, pw - 0.3), 2.0, detail)
                elif is_win:
                    ww = min(0.8, pw - 0.42)
                    if not stone:
                        b.beam(pa + Z * 0.8, pa + t * pw + Z * 0.8, tw * 0.75, td, n, "timber", back=False,
                               ends=False)
                    windows.append((pc + Z * 0.9, t, n, ww, 1.05, fl))
                elif detail and not stone:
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
    th = 0.14
    up = Z * th
    for sgn in (-1, 1):
        ea = Vector((xa, sgn * (hyr + overhang), zeave))
        b.slab(ea, Vector((xb - xa, 0, 0)), Vector((0, -sgn * (hyr + overhang), ridge - zeave)), th, roof)
    # конёк
    b.aabox((xa - 0.02, -0.1, ridge + th * 0.6), (xb + 0.02, 0.1, ridge + th * 1.6), "timber",
            grain=Vector((1, 0, 0)))
    # фронтоны
    for sx in (-1, 1):
        x = sx * hxr
        tri = [Vector((x, -hyr, zt)), Vector((x, hyr, zt)), Vector((x, 0, ridge))]
        if sx < 0:
            tri = tri[::-1]
        b.poly(tri, "plaster")
        n = Vector((sx, 0, 0))
        if detail:
            # стойка над окном, ригель, ветровые доски по краю крыши
            b.beam(Vector((x, 0, zt + 1.45)), Vector((x, 0, ridge - 0.1)), tw, td, n, "timber", back=False)
            yc = hyr * 0.5
            zc = zt + (hyr - yc) * math.tan(math.radians(pitch))
            b.beam(Vector((x, -yc, zc)), Vector((x, yc, zc)), tw, td, n, "timber", back=False)
            b.beam(Vector((x, -hyr, zt)), Vector((x, hyr, zt)), tw, td, n, "timber", back=False)
            for sgn in (-1, 1):
                b.beam(Vector((sx * (hxr + gable_over), sgn * (hyr + overhang), zeave)),
                       Vector((sx * (hxr + gable_over), 0, ridge)) , 0.22, 0.05, n, "planks", back=True)
            win_y = 0.0
            window(b, Vector((x, win_y, zt + 0.5)), Vector((0, -sx, 0)), n, 0.6, 0.8, rng.random() < lit, detail)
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
    return ridge
