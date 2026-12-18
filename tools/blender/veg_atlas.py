"""Атлас карточек листвы: еловая лапа, клуб листьев, вайя папоротника, пучок травы.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/veg_atlas.py

Выход: raw/veg/atlas/veg_foliage_atlas_albedo.png (1024², RGBA, alpha cutout 0.5).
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


def main():
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(veg.ATLAS_DIR, exist_ok=True)
    atlas = np.zeros((veg.ATLAS_SIZE, veg.ATLAS_SIZE, 4), np.float32)
    makers = {"sprig": tile_sprig, "leaves": tile_leaves, "fern": tile_fern, "grass": tile_grass}
    for i, (key, fn) in enumerate(makers.items()):
        rng = random.Random(100 + i)
        path = os.path.join(TMP, f"{key}.png")
        fn(rng).render(path)
        px = bleed(load_rgba(path))
        u0, v0, _, _ = veg.ATLAS[key]
        x0, y0 = int(u0 * veg.ATLAS_SIZE), int(v0 * veg.ATLAS_SIZE)
        atlas[y0:y0 + TILE, x0:x0 + TILE] = px
    rng = random.Random(7)
    swatch(atlas, veg.SWATCH["needle"], C["foliage_needle_core"], rng)
    swatch(atlas, veg.SWATCH["leaf"], C["foliage_leaf"], rng)

    img = bpy.data.images.new("atlas", veg.ATLAS_SIZE, veg.ATLAS_SIZE, alpha=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(np.clip(atlas, 0, 1).ravel())
    img.filepath_raw = veg.ATLAS_PATH
    img.file_format = "PNG"
    img.save()
    print("atlas", veg.ATLAS_PATH)


main()
