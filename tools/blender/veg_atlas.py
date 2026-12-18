"""Атлас карточек листвы: еловая лапа, клуб листьев, вайя папоротника, пучок травы.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_atlas.py

Выход: raw/veg/atlas/veg_foliage_atlas_albedo.png (1024², RGBA, alpha cutout 0.5) — хвоя, листья,
папоротник, трава; raw/veg/atlas/veg_flora_atlas_albedo.png — дуб, клевер, стебли, лепестки (veg.FLORA).
Каждый тайл — рендер плоской 2D-геометрии ортокамерой (EEVEE, emission, прозрачный фон).
Цвета — style.json → albedo_colors (светлые, почти нейтральные: цвет даёт tint биома).
Прозрачные пиксели заливаются средним цветом тайла, чтобы на mip-уровнях не было тёмной каймы.
"""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import style  # noqa: E402
import veg  # noqa: E402

TILE = veg.ATLAS_SIZE // 2
TMP = os.path.join(style._ROOT, "cache", "veg_atlas")
C = style.load()["albedo_colors"]


def srgb(hex_color, k=1.0):
    h = hex_color.lstrip("#")
    return [min(1.0, int(h[i:i + 2], 16) / 255 * k) for i in (0, 2, 4)]


def lin(c):
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]


class Canvas:
    """Плоские полигоны в квадрате 0..1 с цветом на грань; z — порядок наложения."""

    def __init__(self):
        self.verts, self.faces, self.cols = [], [], []

    def poly(self, pts, color, z):
        base = len(self.verts)
        self.verts += [(x, y, z) for x, y in pts]
        self.faces.append(tuple(range(base, base + len(pts))))
        self.cols.append(lin(color) + [1.0])

    def blade(self, p0, p1, w0, w1, color, z, bend=0.0, steps=3):
        """Сужающаяся полоса от p0 к p1 (ширина w0 -> w1), с изгибом вбок."""
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        n = Vector((-d.y, d.x)).normalized()
        pts_l, pts_r = [], []
        for i in range(steps + 1):
            t = i / steps
            c = p0 + d * t + n * bend * math.sin(t * math.pi / 2) * d.length
            w = w0 + (w1 - w0) * t
            pts_l.append(c - n * w / 2)
            pts_r.append(c + n * w / 2)
        self.poly([tuple(p) for p in pts_l + pts_r[::-1]], color, z)

    def ellipse(self, c, rx, ry, ang, color, z, n=10):
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for i in range(n):
            t = 2 * math.pi * i / n
            x, y = rx * math.cos(t), ry * math.sin(t)
            pts.append((c[0] + x * ca - y * sa, c[1] + x * sa + y * ca))
        self.poly(pts, color, z)

    def render(self, path):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        me = bpy.data.meshes.new("canvas")
        me.from_pydata(self.verts, [], self.faces)
        attr = me.color_attributes.new("c", "FLOAT_COLOR", "CORNER")
        for poly, col in zip(me.polygons, self.cols):
            for li in poly.loop_indices:
                attr.data[li].color = col
        obj = bpy.data.objects.new("canvas", me)
        scene.collection.objects.link(obj)
        mat = bpy.data.materials.new("flat")
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = "c"
        nt.links.new(at.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        me.materials.append(mat)

        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        scene.collection.objects.link(cam)
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = 1.0
        cam.location = (0.5, 0.5, 10)
        scene.camera = cam
        for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                scene.render.engine = eng
                break
            except TypeError:
                continue
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 16
        scene.render.resolution_x = scene.render.resolution_y = TILE
        scene.render.film_transparent = True
        scene.view_settings.view_transform = "Standard"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)


# --- тайлы --------------------------------------------------------------

def tile_sprig(rng):
    """Еловая лапа: стебель снизу вверх, хвоинки под углом вперёд, боковые веточки, рваный край."""
    cv = Canvas()
    needle, dark, stem = C["foliage_needle"], C["foliage_needle_dark"], C["foliage_stem"]
    cv.blade((0.5, 0.03), (0.5, 0.97), 0.022, 0.006, srgb(stem), 0.0, bend=0.02)
    twigs = [((0.5, 0.05 + i * 0.07), (-1) ** i) for i in range(13)]
    for (x, y), side in twigs:
        length = 0.34 * (1 - y) ** 0.7 + 0.05
        ang = math.radians(rng.uniform(35, 55)) * side
        end = (x + math.sin(ang) * length, y + math.cos(ang) * length)
        cv.blade((x, y), end, 0.012, 0.004, srgb(stem), 0.01)
        _needles(cv, rng, (x, y), end, density=int(190 * length / 0.3) + 20, needle=needle, dark=dark)
    _needles(cv, rng, (0.5, 0.04), (0.5, 0.98), density=260, needle=needle, dark=dark)
    return cv


def _needles(cv, rng, a, b, density, needle, dark):
    a, b = Vector(a), Vector(b)
    d = b - a
    n = Vector((-d.y, d.x)).normalized()
    for _ in range(density):
        t = rng.random()
        p = a + d * t
        side = rng.choice((-1, 1))
        L = rng.uniform(0.035, 0.065) * (1.0 - 0.4 * t)
        dirv = (n * side * 0.8 + d.normalized() * 0.6).normalized()
        dirv = dirv.lerp(Vector((rng.uniform(-1, 1), rng.uniform(-1, 1))), 0.25).normalized()
        tip = p + dirv * L
        # хвоинки ближе к стеблю чуть темнее (мягкая cavity, не больше ~20%)
        k = rng.uniform(0.88, 1.06)
        col = srgb(dark if rng.random() < 0.35 else needle, k)
        cv.blade(tuple(p), tuple(tip), 0.013, 0.004, col, 0.02 + rng.random() * 0.01, steps=1)


def tile_leaves(rng):
    """Клуб листьев: перекрывающиеся эллипсы в неровном круге, с прожилкой."""
    cv = Canvas()
    leaf, vein = C["foliage_leaf"], C["foliage_leaf_vein"]
    for i in range(260):
        r = 0.42 * math.sqrt(rng.random())
        a = rng.uniform(0, 2 * math.pi)
        c = (0.5 + r * math.cos(a), 0.5 + r * math.sin(a))
        ang = a + rng.uniform(-0.6, 0.6)
        rx, ry = rng.uniform(0.035, 0.06), rng.uniform(0.016, 0.026)
        k = rng.uniform(0.86, 1.06) * (1.0 - 0.10 * (1 - r / 0.42))
        z = 0.01 + i * 1e-4
        cv.ellipse(c, rx, ry, ang, srgb(leaf, k), z)
        p0 = (c[0] - math.cos(ang) * rx * 0.8, c[1] - math.sin(ang) * rx * 0.8)
        p1 = (c[0] + math.cos(ang) * rx * 0.8, c[1] + math.sin(ang) * rx * 0.8)
        cv.blade(p0, p1, 0.004, 0.002, srgb(vein, k), z + 5e-5, steps=1)
    return cv


def tile_fern(rng):
    """Вайя: изогнутый черешок, пары перьев, укорачивающихся к кончику. Занимает u 0.27..0.73."""
    cv = Canvas()
    fern, stem = C["foliage_fern"], C["foliage_stem"]
    pts = [Vector((0.5 + 0.03 * math.sin(t * 2.2), 0.03 + 0.94 * t)) for t in np.linspace(0, 1, 30)]
    for i in range(len(pts) - 1):
        cv.blade(tuple(pts[i]), tuple(pts[i + 1]), 0.012 * (1 - i / 30) + 0.003, 0.003, srgb(stem), 0.0, steps=1)
    for i in range(3, len(pts) - 1):
        t = i / (len(pts) - 1)
        p = pts[i]
        d = (pts[i + 1] - pts[i]).normalized()
        L = 0.2 * math.sin(math.pi * min(1.0, t * 1.1)) ** 0.8 + 0.02
        for side in (-1, 1):
            n = Vector((-d.y, d.x)) * side
            tip = p + (n * 0.9 + d * 0.45).normalized() * L
            cv.blade(tuple(p), tuple(tip), 0.03 * (1 - 0.5 * t), 0.006, srgb(fern, rng.uniform(0.9, 1.05)),
                     0.01 + rng.random() * 0.005, bend=0.08 * side, steps=3)
    return cv


def tile_grass(rng):
    """Пучок травинок от общего основания, разной высоты и наклона."""
    cv = Canvas()
    grass = C["foliage_grass"]
    for i in range(34):
        x0 = 0.5 + rng.uniform(-0.12, 0.12)
        h = rng.uniform(0.45, 0.96)
        lean = rng.uniform(-0.28, 0.28)
        cv.blade((x0, 0.0), (x0 + lean * h, h), rng.uniform(0.022, 0.034), 0.002,
                 srgb(grass, rng.uniform(0.86, 1.06)), 0.01 + i * 1e-3, bend=rng.uniform(-0.15, 0.15), steps=4)
    return cv


def load_rgba(path):
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    px = np.empty(len(img.pixels), np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(TILE, TILE, 4)


def bleed(px):
    """Прозрачное -> средний цвет непрозрачного: без тёмной каймы на mip-уровнях."""
    solid = px[..., 3] >= 0.5
    mean = px[solid][:, :3].mean(0) if solid.any() else np.full(3, 0.5)
    out = px.copy()  # PNG из рендера — straight alpha
    out[..., :3] = np.where(out[..., 3:4] >= 0.02, out[..., :3], mean)
    return out


def swatch(atlas, rect, color_hex, rng):
    u0, v0, u1, v1 = rect
    x0, x1 = int(u0 * veg.ATLAS_SIZE), int(u1 * veg.ATLAS_SIZE)
    y0, y1 = int(v0 * veg.ATLAS_SIZE), int(v1 * veg.ATLAS_SIZE)
    base = np.array(srgb(color_hex), np.float32)
    noise = np.array([[rng.uniform(0.9, 1.05) for _ in range(x1 - x0)] for _ in range(y1 - y0)], np.float32)
    atlas[y0:y1, x0:x1, :3] = base * noise[..., None]
    atlas[y0:y1, x0:x1, 3] = 1.0


# --- тайлы второго атласа (флора лиственного леса) ------------------------

def _lobed_leaf(cv, c, length, ang, col, vein, z):
    """Дубовый лист: центральный эллипс и 3 пары лопастей вдоль жилки."""
    ca, sa = math.cos(ang), math.sin(ang)
    cv.ellipse(c, length * 0.5, length * 0.2, ang, col, z)
    for j, t in enumerate((-0.25, 0.05, 0.32)):
        r = length * (0.15 - 0.03 * j)
        for side in (-1, 1):
            off = (t * length * ca - side * length * 0.17 * sa, t * length * sa + side * length * 0.17 * ca)
            cv.ellipse((c[0] + off[0], c[1] + off[1]), r, r * 0.75, ang + side * 0.6, col, z + 1e-5)
    p0 = (c[0] - ca * length * 0.5, c[1] - sa * length * 0.5)
    p1 = (c[0] + ca * length * 0.45, c[1] + sa * length * 0.45)
    cv.blade(p0, p1, 0.005, 0.002, vein, z + 3e-5, steps=1)


def tile_oak(rng):
    """Клуб дубовых листьев: крупные лопастные листья в неровном круге."""
    cv = Canvas()
    leaf, vein = C["foliage_leaf"], C["foliage_leaf_vein"]
    for i in range(110):
        r = 0.4 * math.sqrt(rng.random())
        a = rng.uniform(0, 2 * math.pi)
        c = (0.5 + r * math.cos(a), 0.5 + r * math.sin(a))
        k = rng.uniform(0.86, 1.06) * (1.0 - 0.1 * (1 - r / 0.4))
        _lobed_leaf(cv, c, rng.uniform(0.085, 0.12), a + rng.uniform(-0.7, 0.7), srgb(leaf, k), srgb(vein, k),
                    0.01 + i * 1e-4)
    return cv


def tile_clover(rng):
    """Пятно клевера сверху: тройчатые листья из сердечек, разного размера, внахлёст."""
    cv = Canvas()
    leaf, vein = C["foliage_leaf"], C["foliage_leaf_vein"]
    for i in range(70):
        r = 0.42 * math.sqrt(rng.random())
        a = rng.uniform(0, 2 * math.pi)
        c = Vector((0.5 + r * math.cos(a), 0.5 + r * math.sin(a)))
        s = rng.uniform(0.028, 0.045)
        rot = rng.uniform(0, 2 * math.pi)
        k = rng.uniform(0.85, 1.06)
        z = 0.01 + i * 1e-4
        for j in range(3):
            t = rot + 2 * math.pi * j / 3
            d = Vector((math.cos(t), math.sin(t)))
            n = Vector((-d.y, d.x))
            for side in (-1, 1):            # сердечко: два эллипса с выемкой на конце
                q = c + d * s * 0.95 + n * side * s * 0.38
                cv.ellipse(tuple(q), s * 0.62, s * 0.5, t + side * 0.35, srgb(leaf, k), z)
            cv.blade(tuple(c), tuple(c + d * s * 1.3), 0.004, 0.002, srgb(vein, k), z + 5e-5, steps=1)
    return cv


def tile_stem(rng):
    """Пять стеблей с ланцетными листьями, вид сбоку: под головки цветов и розетки."""
    cv = Canvas()
    grass, dark = C["foliage_grass"], C["foliage_leaf_vein"]
    for i in range(5):
        x0 = 0.18 + 0.16 * i + rng.uniform(-0.03, 0.03)
        h = rng.uniform(0.78, 0.96)
        lean = rng.uniform(-0.06, 0.06)
        cv.blade((x0, 0.0), (x0 + lean, h), 0.018, 0.01, srgb(grass, 0.92), 0.01 + i * 1e-3, bend=0.03, steps=4)
        for j in range(3):
            t = 0.12 + 0.22 * j + rng.uniform(-0.04, 0.04)
            p = (x0 + lean * t, h * t)
            side = (-1) ** (i + j)
            L = rng.uniform(0.14, 0.2) * (1 - 0.3 * t)
            tip = (p[0] + side * L * 0.8, p[1] + L * 0.7)
            cv.blade(p, tip, 0.05, 0.006, srgb(grass, rng.uniform(0.9, 1.05)), 0.02 + i * 1e-3 + j * 1e-4,
                     bend=0.06 * side, steps=3)
            cv.blade(p, tip, 0.004, 0.001, srgb(dark), 0.021 + i * 1e-3 + j * 1e-4, bend=0.06 * side, steps=3)
    return cv


def tile_petals(rng):
    """2×2 головки цветов сверху (veg.PETALS): ромашка, пять круглых, лилия, звезда.
    Лепестки почти белые, к основанию чуть темнее; серединка — кремовая."""
    cv = Canvas()
    pet, ctr = C["flower_petal"], C["flower_center"]
    for (ox, oy), kind in (((0.25, 0.75), "daisy"), ((0.75, 0.75), "round"),
                           ((0.25, 0.25), "lily"), ((0.75, 0.25), "star")):
        c = Vector((ox, oy))
        off = rng.uniform(0, 1)
        if kind == "daisy":
            n = 18
            for j in range(n):
                a = 2 * math.pi * (j + off) / n
                d = Vector((math.cos(a), math.sin(a)))
                cv.ellipse(tuple(c + d * 0.12), 0.1, 0.022, a, srgb(pet, rng.uniform(0.92, 1.0)), 0.01 + j * 1e-4)
            cv.ellipse(tuple(c), 0.055, 0.055, 0, srgb(ctr), 0.02, n=12)
        elif kind == "round":
            for j in range(5):
                a = 2 * math.pi * (j + off) / 5
                d = Vector((math.cos(a), math.sin(a)))
                cv.ellipse(tuple(c + d * 0.11), 0.115, 0.095, a, srgb(pet, 0.97), 0.01 + j * 1e-4, n=14)
                cv.ellipse(tuple(c + d * 0.05), 0.05, 0.035, a, srgb(pet, 0.85), 0.015 + j * 1e-4)
            cv.ellipse(tuple(c), 0.035, 0.035, 0, srgb(ctr), 0.02, n=10)
        elif kind == "lily":
            for j in range(6):
                a = 2 * math.pi * (j + off) / 6
                d = Vector((math.cos(a), math.sin(a)))
                cv.blade(tuple(c), tuple(c + d * 0.23), 0.03, 0.002, srgb(pet, 0.95 if j % 2 else 1.0),
                         0.01 + j * 1e-4, bend=0.0, steps=1)
                cv.ellipse(tuple(c + d * 0.1), 0.1, 0.045, a, srgb(pet, 0.95 if j % 2 else 1.0), 0.01 + j * 1e-4)
                cv.blade(tuple(c), tuple(c + d * 0.14), 0.006, 0.002, srgb(pet, 0.8), 0.016 + j * 1e-4, steps=1)
            for j in range(6):           # тычинки
                a = 2 * math.pi * (j + off + 0.5) / 6
                d = Vector((math.cos(a), math.sin(a)))
                cv.blade(tuple(c), tuple(c + d * 0.09), 0.005, 0.004, srgb(ctr, 0.85), 0.02, steps=1)
                cv.ellipse(tuple(c + d * 0.09), 0.012, 0.009, a, srgb(ctr, 0.8), 0.021)
        else:
            for j in range(5):
                a = 2 * math.pi * (j + off) / 5
                d = Vector((math.cos(a), math.sin(a)))
                cv.blade(tuple(c), tuple(c + d * 0.22), 0.07, 0.004, srgb(pet, 0.97), 0.01 + j * 1e-4, steps=2)
            cv.ellipse(tuple(c), 0.03, 0.03, 0, srgb(ctr), 0.02, n=10)
    return cv


def build_atlas(path, layout, makers, swatches, seed0, swatch_seed):
    atlas = np.zeros((veg.ATLAS_SIZE, veg.ATLAS_SIZE, 4), np.float32)
    for i, (key, fn) in enumerate(makers.items()):
        rng = random.Random(seed0 + i)
        tmp = os.path.join(TMP, f"{key}.png")
        fn(rng).render(tmp)
        px = bleed(load_rgba(tmp))
        u0, v0, _, _ = layout[key]
        x0, y0 = int(u0 * veg.ATLAS_SIZE), int(v0 * veg.ATLAS_SIZE)
        atlas[y0:y0 + TILE, x0:x0 + TILE] = px
    rng = random.Random(swatch_seed)
    for rect, color in swatches:
        swatch(atlas, rect, color, rng)
    img = bpy.data.images.new("atlas", veg.ATLAS_SIZE, veg.ATLAS_SIZE, alpha=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(np.clip(atlas, 0, 1).ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    print("atlas", path)


def main():
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(veg.ATLAS_DIR, exist_ok=True)
    build_atlas(veg.ATLAS_PATH, veg.ATLAS,
                {"sprig": tile_sprig, "leaves": tile_leaves, "fern": tile_fern, "grass": tile_grass},
                [(veg.SWATCH["needle"], C["foliage_needle_core"]), (veg.SWATCH["leaf"], C["foliage_leaf"])], 100, 7)
    build_atlas(veg.FLORA_PATH, veg.FLORA,
                {"oak": tile_oak, "clover": tile_clover, "stem": tile_stem, "petals": tile_petals},
                [(veg.FLORA_SWATCH["oak"], C["foliage_leaf"])], 200, 8)


main()
