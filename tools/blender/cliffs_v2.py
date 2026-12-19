"""Утёсы-конструктор v2 под шаг мира 3.5 м (итерация 3, шаг 4). Правила расстановки — docs/CLIFFS.md.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/cliffs_v2.py [-- имя ...]

Размеры: M — 3.5 м (один уровень утёса игры), L — 7 м (два уровня). Pivot — точка контура на уровне
нижней земли; локально контур идёт вдоль +X, плато слева (+Y), лицо смотрит в −Y (как у стен замка).
Полоса модуля поперёк контура: от y ≈ −0.7 (подошва с шумом) до y = +CAP_Y (крышка под землёй плато).

Профиль лица по высоте o(z) общий для всех модулей (пласты + наклон назад LEAN_K·z), шум вдоль контура —
свой у модуля и гаснет к краям ядра, поэтому любой стык без шва. У прямых и углов за краями ядра —
перекрытие OVER = 0.3 м, утопленное на RECESS внутрь: на прямой его закрывает сосед, на изломе до ~30°
закрывает шов без щели (дальше — joint или угол).

  cliff_wall_M_01..03, _L_01..03          прямой, ядро 4 м (−2..2)
  cliff_corner_out_M/L_01                  внешний угол 90° (выступ плато): плечи 2 м по +X и по +Y
  cliff_corner_in_M/L_01                   внутренний угол 90°: плечи 2 м по +X и по −Y
  cliff_corner45_out_M/L_01, _in_          углы 45°: второе плечо под 45° влево / вправо
  cliff_joint_M/L_01                       контрфорс 1.8 м: закрывает излом 5–30° (ставится по биссектрисе)
  cliff_end_M/L_01, _02                    обрыв сходит на нет за 4 м (01 — к +X, 02 — к −X)
  cliff_ramp_side_M_01/_02, _L_01/_02      боковина пандуса: высота линейно H → 0 на длине пандуса
                                           (M 7 м, L 12 м); 01 — высокий конец у −X, 02 — у +X
  cliff_ledge_L_01                         прямой 7 м с полкой-выступом на 3.5 м
  cliff_scree_M_01, cliff_scree_L_01       осыпь у подножия (ставится поверх прямого, в −Y)
Материал — камень triplanar rock_cliff_01 (как у валунов); мох сверху — шейдер игры по нормали.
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

H = {"M": 3.5, "L": 7.0}
COL_STEP = 0.3
ROW_STEP = 0.42
BURY = 0.45        # низ лица под землёй
TOE = 0.3          # подошва выступает за контур наружу
LEAN_K = 0.1       # верх отступает назад на 0.1 м на метр высоты
CAP_Y = 2.0        # задний край крышки за контуром (вглубь плато)
CAP_DROP = 0.2     # задний край крышки ниже кромки — земля плато его закрывает
OVER = 0.3         # перекрытие за краями ядра
RECESS = 0.12      # насколько утоплено перекрытие
RAMP_L = {"M": 7.0, "L": 12.0}


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def profile(z):
    """Общий профиль лица по высоте (наружу, м): подошва, наклон назад, пласты."""
    o = TOE - LEAN_K * max(z, 0.0)
    o += 0.12 * math.copysign(1, noise.noise(Vector((0.3, z * 1.4, 0.0))))
    o += 0.09 * noise.noise(Vector((1.7, z * 0.9, 0.0)))
    return o


def sample_path(path, ext0, ext1):
    """Колонны вдоль ломаной с продлением ext0/ext1 за концы: [(s, точка, нормаль наружу)], длина ядра."""
    pts = [Vector((x, y, 0)) for x, y in path]
    d0 = (pts[1] - pts[0]).normalized()
    d1 = (pts[-1] - pts[-2]).normalized()
    pts[0] = pts[0] - d0 * ext0
    pts[-1] = pts[-1] + d1 * ext1
    segs = list(zip(pts[:-1], pts[1:]))
    out = []
    s0 = 0.0
    for si, (a, b) in enumerate(segs):
        L = (b - a).length
        t = (b - a).normalized()
        n = Vector((t.y, -t.x, 0))
        cols = max(2, round(L / COL_STEP))
        for k in range(cols + (1 if si == len(segs) - 1 else 0)):
            u = k / cols
            nn = n
            if k == 0 and si > 0:            # излом: митра
                pa, pb = segs[si - 1]
                tp = (pb - pa).normalized()
                m = (Vector((tp.y, -tp.x, 0)) + n).normalized()
                nn = m / max(m.dot(n), 0.3)
            out.append((s0 + u * L, a.lerp(b, u), nn))
        s0 += L
    return out, s0


def wall(mb, path, height, rng, seed, ext=(OVER, OVER), bulge=0.0, ledge=None, noise_amp=1.0, hole=None):
    """Лицо + крышка вдоль path. height(s_core) — высота от s ядра (0 у первой точки path).
    hole(x, z) -> True — ячейка лица выбрасывается (проём входа в пещеру, caves.py); x — от середины ядра."""
    cols, total = sample_path(path, *ext)
    core0, core1 = ext[0], total - ext[1]
    hmax = max(height(min(max(s - core0, 0), core1 - core0)) for s, *_ in cols)
    n_rows = max(3, round((hmax + BURY) / ROW_STEP))
    zs = [-BURY + (hmax + BURY) * i / n_rows for i in range(n_rows + 1)]
    if ledge:
        zs = sorted(set([z for z in zs if abs(z - ledge[0]) > 0.15] + [ledge[0], ledge[0] + 0.02]))
    off = Vector((seed * 3.17, seed * 1.31, seed * 0.77))
    grid = []
    for s, p, n in cols:
        sc = s - core0
        h = height(min(max(sc, 0), core1 - core0))
        w = smooth(min(sc, core1 - s) / 0.5) * noise_amp       # шум вдоль контура гаснет к краям ядра
        rec = RECESS * (smooth(-sc / OVER) + smooth((s - core1) / OVER))
        mid = (core1 - core0) / 2
        bul = bulge * max(0.0, math.cos(math.pi * (sc - mid) / max(core1 - core0, 1e-3))) if bulge else 0.0
        col = []
        for j, z0 in enumerate(zs):
            z = min(z0, h)
            if 0 < j < len(zs) - 1 and z0 < h and w > 0:
                z += rng.uniform(-0.07, 0.07) * w
            q = Vector((s * 0.55, z * 0.55, 0)) + off
            o = profile(z) + w * (0.24 * noise.noise(q) + 0.09 * noise.noise(q * 2.3)) - rec + bul
            if ledge and z <= ledge[0] + 1e-4:
                o += ledge[1] * smooth(min(sc, core1 - s) / 1.0)
            col.append(p + n * o + Vector((0, 0, z)))
        grid.append((col, p, n, h))
    xs = [s - core0 - (core1 - core0) / 2 for s, *_ in cols]
    for i in range(len(grid) - 1):
        a, b = grid[i][0], grid[i + 1][0]
        for j in range(len(a) - 1):
            q = [a[j], b[j], b[j + 1], a[j + 1]]
            if hole and hole((xs[i] + xs[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2):
                continue
            if (q[0] - q[3]).length < 1e-4 and (q[1] - q[2]).length < 1e-4:
                continue
            if rng.random() < 0.5:
                mb.poly([q[0], q[1], q[2]], [(0, 0)] * 3)
                mb.poly([q[0], q[2], q[3]], [(0, 0)] * 3)
            else:
                mb.poly([q[0], q[1], q[3]], [(0, 0)] * 3)
                mb.poly([q[1], q[2], q[3]], [(0, 0)] * 3)
    for i in range(len(grid) - 1):         # крышка: кромка → вглубь плато, задний край ниже кромки
        (ca, pa, na, ha), (cb, pb, nb, hb) = grid[i], grid[i + 1]
        if ha < 0.05 and hb < 0.05:
            continue
        ba = pa - na * CAP_Y + Vector((0, 0, max(ha - CAP_DROP, 0)))
        bb = pb - nb * CAP_Y + Vector((0, 0, max(hb - CAP_DROP, 0)))
        for tri in ((ca[-1], cb[-1], bb), (ca[-1], bb, ba)):     # треугольниками, каждый нормалью вверх:
            nz = (tri[1] - tri[0]).cross(tri[2] - tri[0]).z       # у излома четырёхугольник перекручен
            if abs(nz) < 1e-6:
                continue
            mb.poly(list(tri) if nz > 0 else list(tri[::-1]), [(0, 0)] * 3)


def foot_rocks(objs, mat, rng, n, xr, size):
    for _ in range(n):
        s = rng.uniform(*size)
        bm = rock.chunk_bmesh(rng, (s, s * rng.uniform(0.7, 1.0), s * 0.8), planes=7, flat_top=0.5,
                              subdiv=1, bottom=-0.5)
        objs.append(rock.bm_to_object(bm, f"foot_{len(objs)}", mat,
                                      location=(rng.uniform(*xr), rng.uniform(-0.75, -0.45), -0.05),
                                      rot_z=rng.uniform(0, math.pi)))


def scree(mat, seed, size, depth, n):
    rng = random.Random(seed)
    objs = []
    for i in range(n):
        t = rng.random()
        s = size * (0.35 + 0.65 * (1 - t)) * rng.uniform(0.6, 1.0)
        bm = rock.chunk_bmesh(rng, (s, s * rng.uniform(0.7, 1.0), s * 0.75), planes=7, flat_top=0.45,
                              subdiv=1, bottom=-0.5)
        objs.append(rock.bm_to_object(bm, f"scree_{i}", mat,
                                      location=(rng.uniform(-1.9, 1.9), -0.4 - t * depth, -0.1 + 0.35 * (1 - t)),
                                      rot_z=rng.uniform(0, math.pi)))
    return objs


S2 = math.sqrt(2)


def modules():
    """имя: (path, height(s), seed, kw для wall, камней у подножия)."""
    m = {}
    for sz, h in H.items():
        base = 900 if sz == "M" else 950
        for v in range(3):
            m[f"cliff_wall_{sz}_0{v + 1}"] = ([(-2, 0), (2, 0)], lambda s, h=h: h, base + v, {}, 2)
        m[f"cliff_corner_out_{sz}_01"] = ([(-2, 0), (0, 0), (0, 2)], lambda s, h=h: h, base + 10, {}, 1)
        m[f"cliff_corner_in_{sz}_01"] = ([(-2, 0), (0, 0), (0, -2)], lambda s, h=h: h, base + 11, {}, 1)
        m[f"cliff_corner45_out_{sz}_01"] = ([(-2, 0), (0, 0), (S2, S2)], lambda s, h=h: h, base + 12, {}, 1)
        m[f"cliff_corner45_in_{sz}_01"] = ([(-2, 0), (0, 0), (S2, -S2)], lambda s, h=h: h, base + 13, {}, 1)
        m[f"cliff_joint_{sz}_01"] = ([(-0.9, 0), (0.9, 0)], lambda s, h=h: h + 0.15, base + 14,
                                     {"ext": (0, 0), "bulge": 0.4, "noise_amp": 1.3}, 0)
        m[f"cliff_end_{sz}_01"] = ([(-2, 0), (2, 0)], lambda s, h=h: h * (1 - smooth((s - 0.3) / 3.5)) + 0.02,
                                   base + 15, {"ext": (OVER, 0)}, 1)
        m[f"cliff_end_{sz}_02"] = ([(-2, 0), (2, 0)], lambda s, h=h: h * smooth((s - 0.2) / 3.5) + 0.02,
                                   base + 16, {"ext": (0, OVER)}, 1)
        rl = RAMP_L[sz]
        m[f"cliff_ramp_side_{sz}_01"] = ([(-rl / 2, 0), (rl / 2, 0)], lambda s, h=h, rl=rl: h * (1 - s / rl) + 0.02,
                                         base + 17, {"ext": (OVER, 0)}, 0)
        m[f"cliff_ramp_side_{sz}_02"] = ([(-rl / 2, 0), (rl / 2, 0)], lambda s, h=h, rl=rl: h * s / rl + 0.02,
                                         base + 18, {"ext": (0, OVER)}, 0)
    m["cliff_ledge_L_01"] = ([(-2, 0), (2, 0)], lambda s: 7.0, 970, {"ledge": (3.5, 0.8)}, 0)
    return m


def main():
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    bpy.ops.wm.read_factory_settings(use_empty=True)
    noise.seed_set(7)
    mat = rock.stone_material("cliff_stone")
    for name, (path, height, seed, kw, nrocks) in modules().items():
        if only and name not in only:
            continue
        rng = random.Random(seed)
        mb = veg.MeshBuilder()
        wall(mb, path, height, rng, seed, **kw)
        obj = mb.build(name + "_src", mat)
        for p in obj.data.polygons:
            p.use_smooth = False
        objs = [obj]
        if nrocks:
            foot_rocks(objs, mat, rng, nrocks, (-1.4, 1.4), (0.3, 0.55))
        export.export_asset(objs, name, "cliff", pivot="origin")
    for name, seed, size, depth, n in (("cliff_scree_M_01", 991, 0.7, 1.6, 14), ("cliff_scree_L_01", 992, 1.0, 2.4, 18)):
        if only and name not in only:
            continue
        export.export_asset(scree(mat, seed, size, depth, n), name, "cliff", pivot="origin")


if __name__ == "__main__":
    main()
