"""Превью утёсов v2: кольцо плато по ломаному контуру с пандусом, раскладка — эталонный алгоритм
docs/CLIFFS.md (layout()), его же можно переносить в игру.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_cliffs.py [-- --ramp]

Контур: изломы 90° наружу и внутрь, 45°, ±20° (joint), карман, пандус шириной 4 м с боковинами;
длины рёбер не кратны 4 м — прямые растягиваются по X (0.75–1.25). Земля плато и пандус — простые меши
на уровне 3.5 м. Выход: previews/cliff_ring_<биом>.png (neutral, enchanted_glade, forest_autumn);
с --ramp — крупный план пандуса previews/cliff_ramp_<биом>.png.
"""
import math
import os
import random
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector

HERE = os.path.dirname(__file__)
sys.path.append(os.path.join(HERE, "lib"))
sys.path.append(HERE)
import style  # noqa: E402
import preview_category as pc  # noqa: E402

ROOT = style._ROOT
H = {"M": 3.5, "L": 7.0}
RAMP_L = {"M": 7.0, "L": 12.0}
ARM = 2.0
CORE = 4.0


def turn(d0, d1):
    """Знаковый угол поворота d0 → d1, градусы (влево +)."""
    return math.degrees(math.atan2(d0.x * d1.y - d0.y * d1.x, d0.dot(d1)))


def layout(verts, kinds, size="M", seed=1):
    """Расстановка модулей вдоль замкнутого контура (плато слева, обход против часовой).
    verts — вершины [(x, y)], kinds[i] — ребро i → i+1: wall | ramp_down | ramp_up | open.
    Возвращает [(модель, x, y, угол рад, растяжение по X)]."""
    rng = random.Random(seed)
    n = len(verts)
    V = [Vector((x, y)) for x, y in verts]
    D = [(V[(i + 1) % n] - V[i]).normalized() for i in range(n)]
    L = [(V[(i + 1) % n] - V[i]).length for i in range(n)]
    out = []
    arm = [0.0] * n                                  # плечо, занятое модулем угла в вершине i
    for i in range(n):
        if kinds[i - 1] == "open" or kinds[i] == "open":
            continue
        d_in, d_out = D[i - 1], D[i]
        th = turn(d_in, d_out)
        a = math.atan2(d_in.y, d_in.x)
        if abs(th) < 5:
            continue
        if abs(th) <= 30:
            b = (d_in + d_out).normalized()
            out.append((f"cliff_joint_{size}_01", V[i].x, V[i].y, math.atan2(b.y, b.x), 1.0))
            continue
        kind = ("corner45" if abs(th) <= 67.5 else "corner") + ("_out" if th > 0 else "_in")
        out.append((f"cliff_{kind}_{size}_01", V[i].x, V[i].y, a, 1.0))
        arm[i] = ARM
    for i in range(n):
        k = kinds[i]
        if k == "open":
            continue
        d, a = D[i], math.atan2(D[i].y, D[i].x)
        s0, s1 = arm[i], L[i] - arm[(i + 1) % n]
        u = s1 - s0
        if k == "wall":
            m = max(1, round(u / CORE))
            sx = u / (CORE * m)
            for j in range(m):
                c = V[i] + d * (s0 + CORE * sx * (j + 0.5))
                out.append((f"cliff_wall_{size}_0{rng.randrange(3) + 1}", c.x, c.y, a, sx))
        else:
            rl = RAMP_L[size]
            c = V[i] + d * (s0 + u / 2)
            var = "01" if k == "ramp_down" else "02"
            out.append((f"cliff_ramp_side_{size}_{var}", c.x, c.y, a, u / rl))
    return out


def inset_polygon(verts, dist):
    """Контур, сдвинутый влево (внутрь плато) на dist[i] для ребра i; вершины — пересечения."""
    n = len(verts)
    V = [Vector((x, y)) for x, y in verts]
    lines = []
    for i in range(n):
        d = (V[(i + 1) % n] - V[i]).normalized()
        left = Vector((-d.y, d.x))
        lines.append((V[i] + left * dist[i], d))
    out = []
    for i in range(n):
        (p0, d0), (p1, d1) = lines[i - 1], lines[i]
        den = d0.x * d1.y - d0.y * d1.x
        if abs(den) < 1e-6:
            out.append(p1)
            continue
        t = ((p1.x - p0.x) * d1.y - (p1.y - p0.y) * d1.x) / den
        out.append(p0 + d0 * t)
    return out


def fill_mesh(name, polys, mat, tile):
    bm = bmesh.new()
    for poly in polys:
        vs = [bm.verts.new(v) for v in poly]
        if len(poly) == 4 and abs(poly[0][2] - poly[2][2]) > 1e-3:
            bm.faces.new(vs)
            continue
        edges = [bm.edges.new((vs[k], vs[(k + 1) % len(vs)])) for k in range(len(vs))]
        bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=edges)
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    uv = bm.loops.layers.uv.new()
    for f in bm.faces:
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x / tile, lp.vert.co.y / tile)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


# контур плато (против часовой, плато слева) и типы рёбер
RING = [(-17.861, -8), (0, -8), (0, -17), (4, -17), (4, -8), (12, -8), (17.657, -2.343), (17.657, 9.657),
        (7.657, 9.657), (0.139, 12.393), (-9.861, 12.393), (-9.861, 20.393), (-17.861, 20.393)]
KINDS = ["wall", "ramp_down", "open", "ramp_up", "wall", "wall", "wall", "wall", "wall", "wall", "wall", "wall",
         "wall"]


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    place = layout(RING, KINDS, "M")
    protos = {}
    for m in sorted({p[0] for p in place} | {"cliff_scree_M_01"}):
        objs = pc.import_glb(os.path.join(ROOT, "raw", "cliff", m + ".glb"))
        protos[m] = [(o.data, o.matrix_world.copy()) for o in objs]
        for o in objs:
            bpy.data.objects.remove(o)
    pc.vertex_color_multiply()
    pc.triplanar_preview()
    objs = []
    walls = [p for p in place if p[0].startswith("cliff_wall")]
    for k, (m, x, y, a, sx) in enumerate(place + [("cliff_scree_M_01",) + w[1:4] + (1.0,) for w in walls[::3]]):
        M = Matrix.Translation((x, y, 0)) @ Matrix.Rotation(a, 4, "Z") @ Matrix.Diagonal((sx, 1, 1, 1))
        for data, mw in protos[m]:
            o = bpy.data.objects.new(f"{m}_{k}", data)
            o.matrix_world = M @ mw
            bpy.context.scene.collection.objects.link(o)
            objs.append(o)
    print("модулей:", len(place), {m: sum(1 for p in place if p[0] == m) for m in sorted({p[0] for p in place})})

    gid = "ground_forest_floor"
    gd = os.path.join(ROOT, "raw", "ground", gid)
    tile = 1024 / style.load()["texel_density_px_per_m"]["terrain"]
    gmat = style.material("preview_ground", "dirt", albedo=os.path.join(gd, f"{gid}_albedo.png"),
                          normal=os.path.join(gd, f"{gid}_normal.png"), orm=os.path.join(gd, f"{gid}_orm.png"))
    h = H["M"]
    plateau = [v for i, v in enumerate(RING) if i not in (2, 3)]          # без выреза пандуса
    dist = [0.0 if (i == 1) else 0.6 for i in range(len(plateau))]       # ребро 1 — устье пандуса
    top = [(v.x, v.y, h) for v in inset_polygon(plateau, dist)]
    ramp = [[(0, -8, h), (4, -8, h), (4, -10, h), (0, -10, h)],
            [(0, -10, h), (4, -10, h), (4, -17, 0), (0, -17, 0)]]
    fill_mesh("plateau", [top] + ramp, gmat, tile)
    fill_mesh("ground", [[(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)]], gmat, tile)
    ramp = "--ramp" in sys.argv                 # крупный план пандуса
    out = "cliff_ramp" if ramp else "cliff_ring"
    frame = [o for o in objs if "ramp" in o.name or "corner_in" in o.name and o.location.y < -7] if ramp else objs
    for biome in ("neutral", "enchanted_glade", "forest_autumn"):
        cam = style.preview_scene(biome, resolution=(1280, 960))
        style.frame_objects(frame, cam, margin=1.3 if ramp else 1.05)
        style.apply_biome_tint(biome)
        bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", f"{out}_{biome}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
