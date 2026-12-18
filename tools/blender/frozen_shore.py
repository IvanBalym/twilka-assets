"""Берег замёрзшего озера P1 (docs/refs/autumn_frost.jpg): льдины, сугробы, прибрежные камни.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/frozen_shore.py

ice_chunk_{S,M,L}_01   обломки льда у кромки воды: плоские многоугольные плиты с фаской,
                       верх — снег (triplanar ground_snow), бока — лёд, толща (COLOR_0 = ice_side_shade). M и L — несколько
                       плит, у L одна поднята на ребро (торос). Triplanar ground_ice_cracked.
snow_drift_{M,L}_01    сугробы: пологий наветренный склон, крутой подветренный, юбка уходит под землю.
                       Triplanar ground_snow, гладкое затенение.
rock_shore_{S,M,L}_01  камни в воде: приплюснутые, обкатанные (больше граней, крупная фаска),
                       низ глубоко под водой; мокрая полоса у воды — COLOR_0 = wet_shade.
                       Тот же камень, что у валунов (rock_cliff_01, stone_tint).
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import rock  # noqa: E402
import style  # noqa: E402

ST = style.load()
COL = ST["albedo_colors"]


def _lin(hex_color):
    return style.hex_to_linear(hex_color)[:3]


def paint(obj, fn):
    """COLOR_0 («Col», по углам): fn(точка, нормаль грани) -> (r, g, b) множитель."""
    me = obj.data
    attr = me.color_attributes.get("Col") or me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    for poly in me.polygons:
        for li in poly.loop_indices:
            p = me.vertices[me.loops[li].vertex_index].co
            attr.data[li].color = (*fn(p, poly.normal), 1.0)
    me.color_attributes.active_color = attr


def export_waterline(objs, name, category, water_z):
    """Pivot — центр bbox по XY на уровне воды water_z (budgets.*.waterline): игра ставит модель
    прямо на высоту воды или льда озера."""
    xs = [(o.matrix_world @ v.co).x for o in objs for v in o.data.vertices]
    ys = [(o.matrix_world @ v.co).y for o in objs for v in o.data.vertices]
    shift = Matrix.Translation((-(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2, -water_z))
    for o in objs:
        o.data.transform(shift)
    export.export_asset(objs, name, category, pivot="origin")


# --- льдины -------------------------------------------------------------------------

def ice_slab(bm, rng, rx, ry, t, corners, bevel=0.05, rings=3):
    """Многоугольная плита льда в bm: низ z = 0 (без дна), бока, фаска, верх кольцами с буграми инея."""
    angs = sorted(2 * math.pi * (i + rng.uniform(-0.3, 0.3)) / corners for i in range(corners))
    outline = [Vector((math.cos(a) * rx * rng.uniform(0.75, 1.0), math.sin(a) * ry * rng.uniform(0.75, 1.0), 0))
               for a in angs]
    c = sum(outline, Vector()) / len(outline)
    seed = rng.uniform(0, 100)

    def ring(k, z):
        return [bm.verts.new(c + (q - c) * k + Vector((0, 0, z))) for q in outline]

    def bump(v, amp):
        v.co.z += amp * noise.noise(Vector((v.co.x * 1.7, v.co.y * 1.7, seed)))

    r0 = ring(1.0, 0.0)
    r1 = ring(1.0, t - bevel)
    inset = 1 - bevel / max(min(rx, ry), 1e-3)
    loops = [r0, r1, ring(inset, t)]
    for i in range(1, rings):
        r = ring(inset * (1 - i / rings), t)
        for v in r:
            bump(v, 0.02)
        loops.append(r)
    top = bm.verts.new(c + Vector((0, 0, t)))
    bump(top, 0.02)
    n = len(outline)
    for a, b in zip(loops, loops[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    for i in range(n):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % n], top))


def ice_chunk(name, slabs, seed):
    """slabs: [(rx, ry, t, углов, (x, y), поворот z, наклон рад)]."""
    rng = random.Random(seed)
    mat = style.material("ice_chunk", "ice", base_color=COL["ice_tint"], triplanar="ground_ice_cracked")
    # верх присыпан снегом/инеем — белый, как на рефе; иначе льдина сливается со льдом озера
    top_mat = style.material("ice_chunk_top", "snow", base_color=COL["snow_tint"], triplanar="ground_snow")
    objs = []
    for k, (rx, ry, t, corners, (x, y), rz, tilt) in enumerate(slabs):
        bm = bmesh.new()
        ice_slab(bm, rng, rx, ry, t, corners)
        # наклон вокруг ребра у земли (торос): плита опирается нижним краем на z = 0
        if tilt:
            bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((-rx * 0.8, 0, 0)),
                             matrix=Matrix.Rotation(tilt, 3, "Y"))
        bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector(), matrix=Matrix.Rotation(rz, 3, "Z"))
        bmesh.ops.translate(bm, verts=bm.verts, vec=Vector((x, y, 0)))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(f"{name}_{k}")
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(me.name, me)
        bpy.context.scene.collection.objects.link(o)
        me.materials.append(mat)
        me.materials.append(top_mat)
        for poly in me.polygons:
            poly.material_index = 1 if poly.normal.z > 0.6 else 0
        uv = me.uv_layers.new(name="UVMap")    # triplanar: UV не нужны, слой ждут экспорт и игра
        for d in uv.data:
            d.uv = (0.0, 0.0)
        side = _lin(COL["ice_side_shade"])
        paint(o, lambda p, nrm: (1.0, 1.0, 1.0) if nrm.z > 0.6 else side)
        objs.append(o)
    # треть толщины главной плиты — под водой / во льду озера
    export_waterline(objs, name, "ice", slabs[0][2] * 0.35)


# --- сугробы ------------------------------------------------------------------------

def snow_drift(name, rx, ry, h, seed, rings=7, segs=20):
    """Сугроб, ветер вдоль +X: вытянут поперёк ветра (ry > rx), гребень — дуга, выгнутая по ветру,
    с наветренной стороны пологий подъём, с подветренной крутой спад. Контур неровный, к краю
    высота сходит на нет без ступеньки; юбка за краем уходит на 12 см под землю — на неровном
    террейне край не повисает."""
    rng = random.Random(seed)
    off = rng.uniform(0, 100)

    def height(x, y):
        s, q = x / rx, y / ry
        a = math.atan2(q, s)
        wob = 1 + 0.25 * noise.noise(Vector((math.cos(a) * 1.6, math.sin(a) * 1.6, off)))
        r = math.sqrt(s * s + q * q) / wob
        if r >= 1:
            return -0.12
        s2 = s - 0.35 * q * q                              # гребень-дуга
        crest = 0.3
        if s2 < crest:
            f = min(max((s2 + 1.3) / (crest + 1.3), 0.0), 1.0)
            f = f * f * (3 - 2 * f)
        else:
            f = max(1 - (s2 - crest) / 0.55, 0.0) ** 0.6
        z = h * f * (1 - r * r) ** 1.5
        z += 0.03 * h * noise.noise(Vector((x * 1.3, y * 1.3, off + 7)))
        return max(z, -0.12)

    verts, faces = [(0.0, 0.0, height(0.0, 0.0))], []
    for i in range(1, rings + 1):
        k = i / rings * 1.06                               # последнее кольцо — за краем (юбка)
        for j in range(segs):
            a = 2 * math.pi * j / segs
            x, y = math.cos(a) * rx * k, math.sin(a) * ry * k
            verts.append((x, y, height(x, y)))
    for j in range(segs):
        faces.append((0, 1 + j, 1 + (j + 1) % segs))
    for i in range(rings - 1):
        a0, b0 = 1 + i * segs, 1 + (i + 1) * segs
        for j in range(segs):
            jn = (j + 1) % segs
            faces.append((a0 + j, b0 + j, b0 + jn, a0 + jn))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.shade_smooth()
    uv = me.uv_layers.new(name="UVMap")
    for d in uv.data:
        d.uv = (0.0, 0.0)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(style.material("snow_drift", "snow", base_color=COL["snow_tint"], triplanar="ground_snow"))
    o.data.transform(Matrix.Rotation(rng.uniform(-0.3, 0.3), 4, "Z"))   # в меш: pivot по bbox
    export.export_asset([o], name, "snow")


# --- прибрежные камни ---------------------------------------------------------------

def rock_shore(name, parts, seed, z_w):
    """parts: [(размер x, y, z, (x, y))]. Камни приплюснутые и обкатанные.
    z_w — уровень воды от низа самого большого камня (общий для группы)."""
    rng = random.Random(seed)
    mat = rock.stone_material()
    wet = _lin(COL["wet_shade"])
    objs = []
    for k, ((sx, sy, sz), (x, y)) in enumerate(parts):
        bm = rock.chunk_bmesh(rng, (sx / 2, sy / 2, sz * 0.9), planes=12, flat_top=0.5, subdiv=2,
                              bottom=-0.9, bevel=0.06 * min(sx, sy, sz) + 0.01)
        rock.canonical_order(bm)
        objs.append(rock.bm_to_object(bm, f"{name}_{k}", mat, location=(x, y, 0.0),
                                      rot_z=rng.uniform(0, math.pi)))
    water = min(v.co.z for v in objs[0].data.vertices) + z_w

    def shade(p, nrm):
        # мокрая полоса: до воды и 15 см выше тёмная, дальше плавно сухая
        t = min(max((p.z - water - 0.15) / 0.15, 0.0), 1.0)
        t = t * t * (3 - 2 * t)
        return tuple(w + (1 - w) * t for w in wet)
    for o in objs:
        paint(o, shade)
    export_waterline(objs, name, "rock", water)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ice_chunk("ice_chunk_S_01", [(0.45, 0.32, 0.16, 7, (0, 0), 0.3, 0.0)], 81)
    ice_chunk("ice_chunk_M_01", [(0.85, 0.6, 0.24, 7, (0, 0), 0.0, 0.0),
                                 (0.35, 0.28, 0.16, 6, (1.05, 0.35), 0.8, 0.0)], 82)
    ice_chunk("ice_chunk_L_01", [(1.3, 1.0, 0.32, 8, (0, 0), 0.2, 0.0),
                                 (0.75, 0.55, 0.22, 7, (1.35, -0.2), 2.9, -0.45),
                                 (0.4, 0.3, 0.18, 6, (-1.2, 0.9), 1.3, 0.0)], 83)
    snow_drift("snow_drift_M_01", 1.0, 1.7, 0.45, 91, rings=8, segs=24)
    snow_drift("snow_drift_L_01", 1.5, 2.8, 0.7, 92, rings=9, segs=28)
    # уровень воды z_w — от низа большого камня (под водой ~40% его высоты)
    rock_shore("rock_shore_S_01", [((0.7, 0.55, 0.45), (0, 0))], 101, 0.2)
    rock_shore("rock_shore_M_01", [((1.4, 1.1, 0.7), (0, 0)), ((0.5, 0.4, 0.35), (0.85, 0.45))], 102, 0.3)
    rock_shore("rock_shore_L_01", [((2.4, 1.8, 1.1), (0, 0)), ((0.9, 0.7, 0.55), (1.4, -0.7)),
                                   ((0.45, 0.4, 0.3), (-1.3, 0.8))], 103, 0.45)

main()
