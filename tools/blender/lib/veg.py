"""Общий код генераторов растительности: атлас листвы, сборка мешей из карточек.

Атлас raw/veg/atlas/veg_foliage_atlas_albedo.png (1024², RGBA, alpha cutout) рисует
tools/blender/veg_atlas.py. Раскладка — ATLAS ниже: прямоугольники в UV (0..1, v снизу).
Все генераторы листвы берут один материал atlas_material(), поэтому лес — один draw call
на листву.
"""
import math
import os

import bpy
from mathutils import Matrix, Vector

import style

ROOT = style._ROOT
ATLAS_DIR = os.path.join(ROOT, "raw", "veg", "atlas")
ATLAS_PATH = os.path.join(ATLAS_DIR, "veg_foliage_atlas_albedo.png")
ATLAS_SIZE = 1024

# тайлы атласа: (u0, v0, u1, v1)
ATLAS = {
    "sprig":        (0.0, 0.5, 0.5, 1.0),    # еловая лапа: основание снизу, кончик сверху
    "leaves":       (0.5, 0.5, 1.0, 1.0),    # клуб листьев для кустов, круглый
    "fern":         (0.0, 0.0, 0.5, 0.5),    # вайя папоротника: основание снизу
    "grass":        (0.5, 0.0, 1.0, 0.5),    # пучок травинок: корни снизу
}
# сплошные (непрозрачные) образцы в углах тайлов — для внутренних «ядер» крон
SWATCH = {
    "needle": (0.42, 0.92, 0.49, 0.99),
    "leaf":   (0.92, 0.92, 0.99, 0.99),
}
# видимая часть вайи папоротника по u внутри тайла (остальное прозрачно)
FERN_U = (0.27, 0.73)

# второй атлас — флора лиственного леса (veg_atlas.py): дуб, клевер, стебли цветов, лепестки.
# Листва в нём tintable, как в первом; лепестки почти белые, цвет — множитель материала.
FLORA_PATH = os.path.join(ATLAS_DIR, "veg_flora_atlas_albedo.png")
FLORA = {
    "oak":    (0.0, 0.5, 0.5, 1.0),    # клуб дубовых листьев (лопастные), круглый
    "clover": (0.5, 0.5, 1.0, 1.0),    # пятно клевера, вид сверху, круглое
    "stem":   (0.0, 0.0, 0.5, 0.5),    # стебли с листьями, вид сбоку: основание снизу
    "petals": (0.5, 0.0, 1.0, 0.5),    # 2×2 головки цветов, вид сверху (PETALS)
}
FLORA_SWATCH = {"oak": (0.42, 0.92, 0.49, 0.99)}


def sub_rect(rect, u0, v0, u1, v1):
    """Часть тайла: u0..u1, v0..v1 в долях тайла -> прямоугольник в UV атласа."""
    a, b, c, d = rect
    return (a + (c - a) * u0, b + (d - b) * v0, a + (c - a) * u1, b + (d - b) * v1)


PETALS = {
    "daisy": sub_rect(FLORA["petals"], 0.0, 0.5, 0.5, 1.0),   # ромашка: много узких лепестков
    "round": sub_rect(FLORA["petals"], 0.5, 0.5, 1.0, 1.0),   # пять круглых лепестков
    "lily":  sub_rect(FLORA["petals"], 0.0, 0.0, 0.5, 0.5),   # лилия: шесть острых лепестков
    "star":  sub_rect(FLORA["petals"], 0.5, 0.0, 1.0, 0.5),   # звезда: пять тонких лучей
}


class MeshBuilder:
    """Накопитель вершин/граней/UV; один меш на объект."""

    def __init__(self):
        self.verts, self.faces, self.uvs = [], [], []

    def quad_strip(self, rows, uvs):
        """rows: список пар (левая, правая) вершин снизу вверх; uvs: такие же пары UV."""
        base = len(self.verts)
        for (l, r) in rows:
            self.verts += [tuple(l), tuple(r)]
        for i in range(len(rows) - 1):
            a, b = base + 2 * i, base + 2 * i + 1
            c, d = a + 2, b + 2
            self.faces.append((a, b, d, c))
            self.uvs.append((uvs[i][0], uvs[i][1], uvs[i + 1][1], uvs[i + 1][0]))

    def poly(self, verts, uvs):
        base = len(self.verts)
        self.verts += [tuple(v) for v in verts]
        self.faces.append(tuple(range(base, base + len(verts))))
        self.uvs.append(tuple(uvs))

    def tris(self):
        return sum(len(f) - 2 for f in self.faces)

    def build(self, name, material=None):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.verts, [], self.faces)
        uv = me.uv_layers.new(name="UVMap")
        i = 0
        for poly, fuv in zip(me.polygons, self.uvs):
            for li, t in zip(poly.loop_indices, fuv):
                uv.data[li].uv = t
                i += 1
        me.validate()
        obj = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(obj)
        if material is not None:
            me.materials.append(material)
        return obj


def card(mb, origin, direction, side, length, width, rect, segments=2, bend=0.0, twist=0.0):
    """Изогнутая карточка-лента от origin вдоль direction.

    side — направление ширины, bend — сколько радиан добавляется к изгибу на сегмент
    (положительный загибает к земле), rect — UV-прямоугольник,
    v=0 у основания, v=1 на кончике.
    """
    d = Vector(direction).normalized()
    s = Vector(side).normalized()
    if twist:
        s = Matrix.Rotation(twist, 3, d) @ s
    seg = length / segments
    p = Vector(origin)
    rows, uvs = [], []
    u0, v0, u1, v1 = rect
    for i in range(segments + 1):
        t = i / segments
        rows.append((p - s * width / 2, p + s * width / 2))
        vv = v0 + (v1 - v0) * t
        uvs.append(((u0, vv), (u1, vv)))
        if i < segments:
            # изгиб к земле: ось — d × (0,0,-1); у вертикальных карточек — вбок вокруг s
            axis = d.cross(Vector((0, 0, -1)))
            axis = axis.normalized() if axis.length > 1e-3 else s
            d = (Matrix.Rotation(bend, 3, axis) @ d).normalized()
            p = p + d * seg
    mb.quad_strip(rows, uvs)


def cone(mb, base_center, radius, height, sides, uv_rect, rng, jitter=0.0):
    """Боковая поверхность конуса без дна, UV — внутри сплошного образца."""
    c = Vector(base_center)
    apex = c + Vector((0, 0, height))
    u0, v0, u1, v1 = uv_rect
    ring = []
    for i in range(sides):
        a = 2 * math.pi * i / sides
        r = radius * (1 + rng.uniform(-jitter, jitter))
        ring.append(c + Vector((math.cos(a) * r, math.sin(a) * r, rng.uniform(-jitter, jitter) * radius * 0.5)))
    for i in range(sides):
        a, b = ring[i], ring[(i + 1) % sides]
        mb.poly([a, b, apex], [(u0, v0), (u1, v0), ((u0 + u1) / 2, v1)])


def atlas_material():
    return style.material("veg_foliage", "foliage", albedo=ATLAS_PATH, tintable=True,
                          vertex_gradient=True)


def flora_material():
    """Листва второго атласа (дуб, клевер, стебли): tint биома, как atlas_material()."""
    return style.material("veg_flora", "foliage", albedo=FLORA_PATH, tintable=True, vertex_gradient=True)


def petal_material(color_key, emissive_key=None):
    """Головки цветов: белые лепестки атласа × albedo_colors[color_key]; без tint биома."""
    c = style.load()["albedo_colors"][color_key]
    return style.material(f"veg_{color_key}", "foliage", albedo=FLORA_PATH, color_mul=c,
                          emissive_key=emissive_key, emissive_strength=1.5)


def bark_material(kind="bark"):
    return style.material(f"veg_{kind}", "bark", base_color=style.load()["albedo_colors"][kind])


def finish_foliage(obj, center, bands=None):
    """Градиент сверху вниз + сферические нормали от центра клуба (style.py).
    bands — ярусы (z_низ, z_верх): полосы светотени и смешанные нормали."""
    style.foliage_gradient(obj, bands=bands)
    style.spherical_normals(obj, Vector(center), tiered=bool(bands))


def bend_weights(objs):
    """Вес изгиба для приминания и ветра (style.json → deformation.bend): атрибут вершин
    _BEND = ((z − z_низ) / высота)^power по всей модели. glTF пишет его как _BEND
    (export_attributes), в игре — geometry.attributes._bend. 0 у корня — корень не двигается."""
    cfg = style.load()["deformation"]["bend"]
    meshes = [o for o in objs if o.type == "MESH"]
    zs = [(o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices]
    z0, span = min(zs), max(max(zs) - min(zs), 1e-6)
    for o in meshes:
        me = o.data
        attr = me.attributes.get(cfg["attribute"]) or me.attributes.new(cfg["attribute"], "FLOAT", "POINT")
        w = [min(max(((o.matrix_world @ v.co).z - z0) / span, 0.0), 1.0) ** cfg["power"] for v in me.vertices]
        attr.data.foreach_set("value", w)


def solid_colors(obj, v=1.0):
    """Белый (или серый v) vertex color для не-листвы: при слиянии с листвой в один меш
    слой Col есть у всех частей, и glTF COLOR_0 не затемнит кору."""
    layer = style.load()["foliage_shading"]["vertex_color_layer"]
    me = obj.data
    attr = me.color_attributes.get(layer) or me.color_attributes.new(layer, "BYTE_COLOR", "CORNER")
    for d in attr.data:
        d.color = (v, v, v, 1.0)
    me.color_attributes.active_color = attr


def tube(mb, points, radii, sides, uv_x=(0.0, 1.0)):
    """Трубка по ломаной points с радиусами radii (сужение к концу), без торцов."""
    pts = [Vector(p) for p in points]
    rings = []
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = d.orthogonal().normalized()
        b = d.cross(a).normalized()
        rings.append([p + (a * math.cos(2 * math.pi * k / sides) + b * math.sin(2 * math.pi * k / sides)) * radii[i]
                      for k in range(sides)])
    n = len(pts)
    for i in range(n - 1):
        v0, v1 = i / (n - 1), (i + 1) / (n - 1)
        for k in range(sides):
            k2 = (k + 1) % sides
            u0 = uv_x[0] + (uv_x[1] - uv_x[0]) * k / sides
            u1 = uv_x[0] + (uv_x[1] - uv_x[0]) * (k + 1) / sides
            mb.poly([rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]],
                    [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])


def tris(objs):
    return sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)
