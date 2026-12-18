"""Модули обрывов P0: cliff_module ×8.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/cliffs.py

Клетка модуля 4×4 м (style.json → budgets.cliff.modular), pivot — центр клетки на уровне
земли. Линия обрыва идёт через центр клетки, плато — со стороны +Y (в glTF: −Z),
лицо обрыва смотрит в −Y. Края модуля (x = ±2 у прямых, точки выхода у углов) имеют
общий профиль без шума — модули стыкуются без щелей.

Лицо: сетка колонн × рядов, смещение наружу шумом Перлина + наклон верха назад + пласты,
треугольники со случайной диагональю, плоское затенение — гранёная скала.
Сверху — крышка к плато. Низ уходит на 0.3 м под землю.
Материал — камень с triplanar rock_cliff_01 (как у валунов).

  straight   прямой, 3 м          corner_in   внутренний угол (плато с трёх четвертей)
  high       высокий, 5.5 м       corner_out  внешний угол (выступ плато)
  low        низкий, 1.5 м        end         торец: обрыв сходит на нет
  ledge      с выступом-полкой    scree       осыпь камней у подножия
"""
import math
import os
import random
import sys

import bpy
from mathutils import Vector, noise

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import rock  # noqa: E402
import veg  # noqa: E402  (MeshBuilder)

COL_STEP = 0.3
ROW_STEP = 0.42
DEPTH_CAP = 1.2
BURY = 0.3
LEAN = 0.35        # насколько верх обрыва отступает назад, м


def rows_for(h):
    """Фиксированные ряды по высоте h (одинаковые у всех модулей этой высоты — для стыков)."""
    n = max(3, round((h + BURY) / ROW_STEP))
    return [-BURY + (h + BURY) * i / n for i in range(n + 1)]


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def sample_path(path, rng):
    """Колонны вдоль ломаной: [(s, точка, нормаль наружу (с митрой), fixed)]."""
    pts = [Vector((x, y, 0)) for x, y in path]
    segs = list(zip(pts[:-1], pts[1:]))
    out = []
    s0 = 0.0
    for si, (a, b) in enumerate(segs):
        L = (b - a).length
        t = (b - a).normalized()
        n = Vector((t.y, -t.x, 0))  # справа от направления
        cols = max(2, round(L / COL_STEP))
        for k in range(cols + (1 if si == len(segs) - 1 else 0)):
            u = k / cols
            fixed = k == 0  # концы и углы — без дрожания
            if 0 < k < cols:
                u += rng.uniform(-0.25, 0.25) / cols
            nn = n
            if k == 0 and si > 0:  # угол: митра
                pa, pb = segs[si - 1]
                tp = (pb - pa).normalized()
                np_ = Vector((tp.y, -tp.x, 0))
                m = (np_ + n).normalized()
                nn = m / max(m.dot(n), 0.3)
            out.append((s0 + u * L, a.lerp(b, u), nn, fixed or (si == len(segs) - 1 and k == cols)))
        s0 += L
    return out, s0


def wall(mb, path, height, rng, seed, ledge=None):
    """Лицо обрыва вдоль path. height(s) -> h; ledge=(z, выступ) — полка."""
    cols, total = sample_path(path, rng)
    base_h = max(height(s) for s, *_ in cols)
    zs_full = rows_for(base_h)
    if ledge:
        zl, out_l = ledge
        zs_full = sorted(set([z for z in zs_full if abs(z - zl) > 0.12] + [zl, zl + 1e-3]))
    off = Vector((seed * 3.17, seed * 1.31, seed * 0.77))
    grid = []
    for s, p, n, fixed in cols:
        h = height(s)
        w = smooth(min(s, total - s) / 0.45)  # шум вдоль обрыва гаснет к краям модуля
        col = []
        for j, z0 in enumerate(zs_full):
            z = min(z0, h) if j < len(zs_full) - 1 else h
            if z0 > h:
                z = h
            if 0 < j < len(zs_full) - 1 and not fixed:
                z += rng.uniform(-0.08, 0.08) * w
            o = -LEAN * max(z, 0) / max(base_h, 1e-3)
            # профиль по высоте общий для всех модулей (края стыкуются и не плоские):
            # пласты-ступени + мягкий шум только от z
            o += 0.13 * math.copysign(1, noise.noise(Vector((0.3, z * 1.4, 0.0))))
            o += 0.1 * noise.noise(Vector((1.7, z * 0.9, 0.0)))
            # шум вдоль обрыва — свой у модуля, гаснет к краям
            q = Vector((s * 0.55, z * 0.55, 0)) + off
            o += w * (0.26 * noise.noise(q) + 0.1 * noise.noise(q * 2.3))
            if ledge and z <= ledge[0] + 1e-4:
                o += ledge[1] * smooth(min(s, total - s) / 1.0)
            col.append(p + n * o + Vector((0, 0, z)))
        grid.append((col, p, n, h))
    # лицо
    for i in range(len(grid) - 1):
        a, b = grid[i][0], grid[i + 1][0]
        for j in range(len(a) - 1):
            q = [a[j], b[j], b[j + 1], a[j + 1]]
            if (q[0] - q[3]).length < 1e-4 and (q[1] - q[2]).length < 1e-4:
                continue
            if rng.random() < 0.5:
                mb.poly([q[0], q[1], q[2]], [(0, 0)] * 3)
                mb.poly([q[0], q[2], q[3]], [(0, 0)] * 3)
            else:
                mb.poly([q[0], q[1], q[3]], [(0, 0)] * 3)
                mb.poly([q[1], q[2], q[3]], [(0, 0)] * 3)
    # крышка к плато
    for i in range(len(grid) - 1):
        (ca, pa, na, ha), (cb, pb, nb, hb) = grid[i], grid[i + 1]
        fa, fb = ca[-1], cb[-1]
        ba = pa - na * DEPTH_CAP + Vector((0, 0, ha))
        bb = pb - nb * DEPTH_CAP + Vector((0, 0, hb))
        mb.poly([fa, fb, bb, ba], [(0, 0)] * 4)
    return grid


def foot_rocks(objs, mat, rng, n, xr, yr, size):
    for i in range(n):
        s = rng.uniform(*size)
        bm = rock.chunk_bmesh(rng, (s, s * rng.uniform(0.7, 1.0), s * 0.8), planes=7, flat_top=0.5,
                              subdiv=1, bottom=-0.5)
        objs.append(rock.bm_to_object(bm, f"foot_{len(objs)}", mat,
                                      location=(rng.uniform(*xr), rng.uniform(*yr), -0.05),
                                      rot_z=rng.uniform(0, math.pi)))


def build(name, path, height, seed, ledge=None, rocks=2, mat=None):
    rng = random.Random(seed)
    mb = veg.MeshBuilder()
    wall(mb, path, height, rng, seed, ledge)
    obj = mb.build(name + "_src", mat)
    for p in obj.data.polygons:
        p.use_smooth = False
    objs = [obj]
    if rocks:
        foot_rocks(objs, mat, rng, rocks, (-1.6, 1.6), (-0.9, -0.4), (0.3, 0.6))
    export.export_asset(objs, name, "cliff", pivot="origin")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    noise.seed_set(5)
    mat = rock.stone_material("cliff_stone")
    straight = [(-2, 0), (2, 0)]
    build("cliff_module_straight_01", straight, lambda s: 3.0, 81, mat=mat)
    build("cliff_module_high_01", straight, lambda s: 5.5, 82, mat=mat)
    build("cliff_module_low_01", straight, lambda s: 1.5, 83, rocks=3, mat=mat)
    build("cliff_module_ledge_01", straight, lambda s: 3.0, 84, ledge=(1.4, 0.7), rocks=0, mat=mat)
    build("cliff_module_end_01", straight, lambda s: 3.0 - 2.8 * smooth((s - 1.4) / 2.6), 85, rocks=1, mat=mat)
    build("cliff_module_corner_out_01", [(-2, 0), (0, 0), (0, 2)], lambda s: 3.0, 86, rocks=1, mat=mat)
    build("cliff_module_corner_in_01", [(-2, 0), (0, 0), (0, -2)], lambda s: 3.0, 87, rocks=1, mat=mat)

    # осыпь: куча гранёных обломков у подножия, выше к обрыву
    rng = random.Random(88)
    objs = []
    for i in range(16):
        t = rng.random()
        s = 0.25 + 0.55 * (1 - t) * rng.uniform(0.6, 1.0)
        bm = rock.chunk_bmesh(rng, (s, s * rng.uniform(0.7, 1.0), s * 0.75), planes=7, flat_top=0.45,
                              subdiv=1, bottom=-0.5)
        objs.append(rock.bm_to_object(bm, f"scree_{i}", mat,
                                      location=(rng.uniform(-1.8, 1.8), -0.2 - t * 1.5, -0.1 + 0.25 * (1 - t)),
                                      rot_z=rng.uniform(0, math.pi)))
    export.export_asset(objs, "cliff_module_scree_01", "cliff", pivot="origin")


main()
