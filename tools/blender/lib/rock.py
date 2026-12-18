"""Гранёные камни для генераторов (docs/STYLE.md §3: крупные грани, чуть плоский верх).

chunk() — icosphere, срезанная случайными плоскостями: каждая плоскость даёт плоскую
грань. Копланарные треугольники сливаются (dissolve_limit), затем триангуляция,
плоское затенение. Материал — style.material("stone", triplanar=...): детали даёт
triplanar-текстура обрыва, мох — шейдер игры по нормали.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import style


def stone_material(name="rock_stone"):
    st = style.load()
    return style.material(name, "stone", base_color=st["albedo_colors"]["stone_tint"],
                          triplanar="rock_cliff_01")


def chunk_bmesh(rng, size, planes=9, flat_top=0.55, subdiv=2, bottom=-0.6, bevel=0.0):
    """Гранёный камень в единичных координатах * size (x, y, z), низ срезан на bottom.
    bevel — фаска рёбер граней в метрах (ловит свет, читается на телефоне)."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    cuts = []
    for _ in range(planes):
        # направления в основном вбок и вверх: видимые грани, 3–7 на сторону
        z = rng.uniform(-0.3, 0.85)
        a = rng.uniform(0, 2 * math.pi)
        r = math.sqrt(1 - z * z)
        cuts.append((Vector((math.cos(a) * r, math.sin(a) * r, z)), rng.uniform(0.62, 0.86)))
    cuts.append((Vector((0, 0, 1)), flat_top + rng.uniform(-0.05, 0.05)))   # плоский верх под мох
    cuts.append((Vector((0, 0, -1)), -bottom))                               # низ под землёй
    for v in bm.verts:
        for n, d in cuts:
            k = v.co.dot(n) - d
            if k > 0:
                v.co -= n * k
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(3), verts=bm.verts, edges=bm.edges)
    sx, sy, sz = size
    bmesh.ops.scale(bm, vec=Vector((sx, sy, sz)), verts=bm.verts)
    if bevel > 0:
        bm.normal_update()  # после масштаба нормали граней устарели
        # фаска только на рёбрах между гранями с заметным углом
        sharp = [e for e in bm.edges if len(e.link_faces) == 2
                 and e.link_faces[0].normal.angle(e.link_faces[1].normal, 0) > math.radians(20)]
        bmesh.ops.bevel(bm, geom=sharp, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    return bm


def block_bmesh(rng, size, chips=3, bevel=0.06, bottom=0.15):
    """Каменный блок уступа: почти прямоугольный, грани чуть наклонены, углы сколоты.
    size — полные размеры (x, y, z) м; низ на bottom м под землёй. Тем же срезанием
    икосферы плоскостями, что chunk_bmesh, но плоскости — по осям блока."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    j = lambda k: rng.uniform(-k, k)  # noqa: E731
    cuts = []
    h = 0.58                                   # полуразмер куба: угол (0.58·√3 ≈ 1.0) внутри сферы — рёбра острые
    for n in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)):
        cuts.append((Vector((n[0] + j(0.07), n[1] + j(0.07), j(0.08))).normalized(), h + j(0.02)))
    cuts.append((Vector((j(0.05), j(0.05), 1)).normalized(), h))                    # верх почти ровный
    cuts.append((Vector((0, 0, -1)), h))
    for _ in range(chips):                                                         # сколы рёбер и углов
        a = rng.choice((1, 3, 5, 7)) * math.pi / 4 + j(0.25)
        z = rng.uniform(0.0, 0.6)
        r = math.sqrt(1 - z * z)
        reach = h * (abs(math.cos(a)) * r + abs(math.sin(a)) * r + z)           # где лежит угол по нормали
        cuts.append((Vector((math.cos(a) * r, math.sin(a) * r, z)), reach * rng.uniform(0.8, 0.9)))
    for v in bm.verts:
        for n, d in cuts:
            k = v.co.dot(n) - d
            if k > 0:
                v.co -= n * k
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(3), verts=bm.verts, edges=bm.edges)
    sx, sy, sz = size
    ext = [max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts) for i in range(3)]
    bmesh.ops.scale(bm, vec=Vector((sx / ext[0], sy / ext[1], (sz + bottom) / ext[2])), verts=bm.verts)
    zmin = min(v.co.z for v in bm.verts)
    bmesh.ops.translate(bm, vec=Vector((0, 0, -zmin - bottom)), verts=bm.verts)
    if bevel > 0:
        bm.normal_update()
        sharp = [e for e in bm.edges if len(e.link_faces) == 2
                 and e.link_faces[0].normal.angle(e.link_faces[1].normal, 0) > math.radians(20)]
        bmesh.ops.bevel(bm, geom=sharp, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    canonical_order(bm)
    return bm


def canonical_order(bm):
    """Порядок вершин и граней по координатам: dissolve_limit/bevel при равных углах иногда
    выдают те же грани в другом порядке, и glb побайтно расходится между запусками.
    Вызывать в новых генераторах после chunk_bmesh (старые ассеты не трогаем, чтобы не менять их байты)."""
    key = lambda co: (round(co.x, 5), round(co.y, 5), round(co.z, 5))  # noqa: E731
    # BMElemSeq.sort принимает только числовой ключ: ранг из обычной сортировки
    rank = {v: i for i, v in enumerate(sorted(bm.verts, key=lambda v: key(v.co)))}
    bm.verts.sort(key=lambda v: rank[v])
    rank = {f: i for i, f in enumerate(sorted(
        bm.faces, key=lambda f: (key(f.calc_center_median()), sorted(key(v.co) for v in f.verts))))}
    bm.faces.sort(key=lambda f: rank[f])
    bm.verts.index_update()
    bm.faces.index_update()


def bm_to_object(bm, name, material, location=(0, 0, 0), rot_z=0.0):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    me.transform(Matrix.Translation(Vector(location)) @ Matrix.Rotation(rot_z, 4, "Z"))
    uv = me.uv_layers.new(name="UVMap")  # UV не нужны (triplanar), но слой ждут экспорт и игра
    for d in uv.data:
        d.uv = (0.0, 0.0)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    me.materials.append(material)
    return obj


def tris(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)
