"""Превью следов и приминания (рецепт игры — docs/DEFORM.md).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_deform.py

Сцена 8 × 6 м: слева снег (ground_snow, mode displace), справа трава (ground_grass_short, press)
с пучками veg_grass_clump. Карта следов собирается так же, как в игре: штампы из
raw/trail/trail_stamps.png в RGBA-карту с разрешением render_target (size_high / world_m).
  - тропа сапог: S-образно через снег и траву, по ней каждые 0.15 м штамп body в B (тело);
    в начале тропы следы слабее — так выглядит восстановление (recover_s);
  - след зверя (paw) и копыт (hoof) — только по снегу.
Снег: вершины сетки 0.125 м опускаются по R/G (как vertex shader), детали — bump по пикселю.
Трава: вершины каждого пучка сдвигаются по атрибуту _BEND и B карты (как vertex shader травы).
→ previews/deform_{neutral,forest_autumn,enchanted_glade}.png + deform_closeup_forest_autumn.png (стык
  снега и травы на тропе); карта следов — cache/deform_rt.png
"""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
sys.path.append(os.path.dirname(__file__))
import img  # noqa: E402
import style  # noqa: E402
from preview_category import import_glb, vertex_color_multiply  # noqa: E402

ROOT = style._ROOT
DEF = style.load()["deformation"]
RT_RES = DEF["render_target"]["world_m"] / DEF["render_target"]["size_high"]   # м на пиксель
X0, Y0, SIZE = -4.0, -4.0, 8.0                                                  # область карты
N = int(round(SIZE / RT_RES))
BIOMES = ("neutral", "forest_autumn", "enchanted_glade")


# --- карта следов ----------------------------------------------------------------

def load_cells():
    st = DEF["stamps"]
    a = img.read_png(os.path.join(ROOT, "raw", st["atlas"]))[..., :3]
    c = st["cell_px"]
    rows = st["grid"][1]
    cells = {}
    for k, v in st.items():
        if isinstance(v, dict) and "cell" in v:
            r, cc = divmod(v["cell"], st["grid"][0])
            y0 = (rows - 1 - r) * c
            cells[k] = a[y0:y0 + c, cc * c:(cc + 1) * c]
    return cells


def stamp(rt, cell, pos, heading, size, mirror=False, k=1.0, mask=(1, 1, 1)):
    """Штамп в карту: max по каналам. heading — направление носка (рад от +Y), size = (ширина, длина) м."""
    w, l = size
    rad = 0.5 * math.hypot(w, l)
    i0 = max(int((pos[0] - rad - X0) / RT_RES), 0)
    i1 = min(int((pos[0] + rad - X0) / RT_RES) + 2, N)
    j0 = max(int((pos[1] - rad - Y0) / RT_RES), 0)
    j1 = min(int((pos[1] + rad - Y0) / RT_RES) + 2, N)
    if i0 >= i1 or j0 >= j1:
        return
    jj, ii = np.meshgrid(np.arange(j0, j1), np.arange(i0, i1), indexing="ij")
    x = X0 + (ii + 0.5) * RT_RES - pos[0]
    y = Y0 + (jj + 0.5) * RT_RES - pos[1]
    ca, sa = math.cos(heading), math.sin(heading)
    side = x * ca + y * sa            # вправо от направления
    fwd = -x * sa + y * ca            # вперёд
    u = side / w + 0.5
    v = fwd / l + 0.5
    if mirror:
        u = 1 - u
    inside = (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
    c = cell.shape[0]
    fu = np.clip(u * c - 0.5, 0, c - 1.001)
    fv = np.clip(v * c - 0.5, 0, c - 1.001)
    iu, iv = fu.astype(int), fv.astype(int)
    tu, tv = (fu - iu)[..., None], (fv - iv)[..., None]
    s = (cell[iv, iu] * (1 - tu) * (1 - tv) + cell[iv, iu + 1] * tu * (1 - tv)
         + cell[iv + 1, iu] * (1 - tu) * tv + cell[iv + 1, iu + 1] * tu * tv)
    s = s * inside[..., None] * k * np.array(mask, np.float32)
    rt[j0:j1, i0:i1, :3] = np.maximum(rt[j0:j1, i0:i1, :3], s)
    if mask[2]:                       # A — направление движения: замена там, где штамп примял
        a = rt[j0:j1, i0:i1, 3]
        rt[j0:j1, i0:i1, 3] = np.where(s[..., 2] > 0.3, (heading / (2 * math.pi)) % 1.0, a)


def walk(rt, cells, path, kind, gait_w, k0=0.35, body=False):
    """Следы по ломаной path: шаг stride/2, ноги попеременно слева/справа на gait_w от оси."""
    st = DEF["stamps"][kind]
    pts = [Vector(p) for p in path]
    seg = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    total = sum((b - a).length for a, b in seg)
    step = st["stride_m"] / 2
    s, n = 0.0, 0
    while s < total:
        acc, p, d = 0.0, None, None
        for a, b in seg:
            L = (b - a).length
            if acc + L >= s:
                d = (b - a).normalized()
                p = a + d * (s - acc)
                break
            acc += L
        heading = math.atan2(-d.x, d.y)
        right = Vector((d.y, -d.x, 0))
        left_foot = n % 2 == 0
        off = right * (gait_w * (-1 if left_foot else 1))
        k = k0 + (1 - k0) * s / total          # в начале тропы — старые, полувосстановленные следы
        stamp(rt, cells[kind], (p + off).to_2d(), heading, st["size_m"], mirror=not left_foot, k=k,
              mask=(1, 1, 0))
        s += step
        n += 1
    if body:                                   # тело: примятость травы (B) непрерывно по пути
        s = 0.0
        while s < total:
            acc = 0.0
            for a, b in seg:
                L = (b - a).length
                if acc + L >= s:
                    d = (b - a).normalized()
                    p = a + d * (s - acc)
                    break
                acc += L
            k = k0 + (1 - k0) * s / total
            stamp(rt, cells["body"], p.to_2d(), math.atan2(-d.x, d.y), (0.9, 0.9), k=k, mask=(0, 0, 1))
            s += 0.15


def curve(f, x0, x1, n=60):
    return [(x0 + (x1 - x0) * i / n, f(x0 + (x1 - x0) * i / n), 0.0) for i in range(n + 1)]


def build_rt():
    cells = load_cells()
    rt = np.zeros((N, N, 4), np.float32)
    walk(rt, cells, curve(lambda x: 1.1 * math.sin(x * 0.7) - 0.3, -3.8, 3.8), "boot", 0.09, body=True)
    walk(rt, cells, curve(lambda x: -2.0 + 0.35 * x, -3.8, -0.3), "paw", 0.11)
    walk(rt, cells, curve(lambda x: 2.1 + 0.15 * math.sin(x * 2), -3.8, -0.4), "hoof", 0.1)
    return rt


def sample(rt, x, y):
    """Билинейная выборка карты в мировой точке (как texture() в шейдере)."""
    fx = np.clip((x - X0) / RT_RES - 0.5, 0, N - 1.001)
    fy = np.clip((y - Y0) / RT_RES - 0.5, 0, N - 1.001)
    i, j = int(fx), int(fy)
    tx, ty = fx - i, fy - j
    return (rt[j, i] * (1 - tx) * (1 - ty) + rt[j, i + 1] * tx * (1 - ty)
            + rt[j + 1, i] * (1 - tx) * ty + rt[j + 1, i + 1] * tx * ty)


# --- сцена -----------------------------------------------------------------------

def ground_patch(name, set_id, x0, x1, y0, y1, step, rt_blur, rt_png):
    cfg = DEF["surfaces"][set_id]
    nx, ny = int(round((x1 - x0) / step)), int(round((y1 - y0) / step))
    verts, faces = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x, y = x0 + i * step, y0 + j * step
            z = 0.0
            if cfg["mode"] == "displace":           # vertex shader: дно вниз, бортик вверх
                r, g = sample(rt_blur, x, y)[:2]
                z = g * cfg["rim_m"] - r * cfg["depth_m"]
            verts.append((x, y, z))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="UVMap")             # для касательных normal map: UV = XY / тайл
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co.x / 4.0, co.y / 4.0)
    me.shade_smooth()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(style.trail_ground_material(name + "_mat", set_id, rt_png, (X0, Y0, SIZE)))
    return o


def bend_instance(src, loc, rot, rt_b, cfg):
    """Копия пучка, примятая как в vertex shader травы: кончик уходит от центра следа и ложится."""
    me = src.data.copy()
    attr = me.attributes.get(DEF["bend"]["attribute"])
    if attr is None:
        raise SystemExit(f"{src.name}: нет атрибута {DEF['bend']['attribute']} после импорта glb")
    b = float(sample(rt_b, loc.x, loc.y)[2])
    # направление «от тропы» — минус градиент B у корня
    e = 0.1
    gx = float(sample(rt_b, loc.x + e, loc.y)[2] - sample(rt_b, loc.x - e, loc.y)[2])
    gy = float(sample(rt_b, loc.x, loc.y + e)[2] - sample(rt_b, loc.x, loc.y - e)[2])
    out = Vector((-gx, -gy, 0))
    out = out.normalized() if out.length > 1e-4 else Vector((0.0, 0.0, 0.0))
    # по ходу: канал A без фильтрации (texelFetch), угол от +Y против часовой
    ang = float(rt_b[int(np.clip((loc.y - Y0) / RT_RES, 0, N - 1)), int(np.clip((loc.x - X0) / RT_RES, 0, N - 1)), 3]) * 2 * math.pi
    along = Vector((-math.sin(ang), math.cos(ang), 0))
    push = out * (1 - b) + along * b
    push = push.normalized() if push.length > 1e-4 else push
    h = max(v.co.z for v in me.vertices)
    ca, sa = math.cos(rot), math.sin(rot)
    p0, p1 = DEF["bend"]["push_curve"]
    bp = float(img.smoothstep(p0, p1, np.float32(b)))                  # наклон вбок насыщается рано
    for v, w in zip(me.vertices, (d.value for d in attr.data)):
        x, y = v.co.x * ca - v.co.y * sa, v.co.x * sa + v.co.y * ca     # поворот инстанса
        x += push.x * cfg["push"] * h * w * bp
        y += push.y * cfg["push"] * h * w * bp
        z = v.co.z * (1 - cfg["flatten"] * w * b)
        v.co = (x, y, z)
    col = me.color_attributes.get(style.load()["foliage_shading"]["vertex_color_layer"]) or \
        (me.color_attributes[0] if len(me.color_attributes) else None)
    if col is not None and cfg.get("darken"):     # примятое темнее (в игре — множитель в шейдере)
        bend = [d.value for d in attr.data]
        vidx = [lp.vertex_index for lp in me.loops] if col.domain == "CORNER" else range(len(me.vertices))
        for d, vi in zip(col.data, vidx):
            k = 1 - cfg["darken"] * b * math.sqrt(bend[vi])
            r, g, bl, a = d.color
            d.color = (r * k, g * k, bl * k, a)
    o = bpy.data.objects.new(src.name + "_i", me)
    o.location = loc
    o.visible_shadow = False   # как в игре: трава теней не отбрасывает (иначе поле — в тёмных веерах)
    bpy.context.scene.collection.objects.link(o)
    return o


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rt = build_rt()
    os.makedirs(os.path.join(ROOT, "cache"), exist_ok=True)
    rt_png = os.path.join(ROOT, "cache", "deform_rt.png")
    img.write_png(rt_png, rt, srgb=False, alpha=True)
    rt_blur = rt.copy()
    rt_blur[..., :3] = img.blur_wrap(rt[..., :3], 2)   # вершины берут сглаженную карту (как mip)

    objs = [ground_patch("snow", "ground_snow", -4.0, 0.0, -3.0, 3.0, 0.125, rt_blur, rt_png),
            ground_patch("grass", "ground_grass_short", 0.0, 4.0, -3.0, 3.0, 0.5, rt_blur, rt_png)]

    srcs = []
    for n in ("veg_grass_clump_01", "veg_grass_clump_03"):   # низкие пучки: тропу видно
        srcs += import_glb(os.path.join(ROOT, "raw", "veg", n + ".glb"))
    vertex_color_multiply()
    cfg = DEF["bend"]["models"]["veg_grass_clump"]
    rng = random.Random(7)
    sp = 0.35
    y = -2.9
    while y < 2.9:
        x = 0.15
        while x < 3.9:
            loc = Vector((x + rng.uniform(-0.1, 0.1), y + rng.uniform(-0.1, 0.1), 0))
            objs.append(bend_instance(rng.choice(srcs), loc, rng.uniform(0, 2 * math.pi), rt, cfg))
            x += sp
        y += sp
    for s in srcs:
        s.hide_render = True
    style.bend_foliage_material(objs)

    for biome in BIOMES:
        cam = style.preview_scene(biome, resolution=(1280, 960))
        style.frame_objects(objs[:2], cam, margin=1.0)
        style.apply_biome_tint(biome)
        bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", f"deform_{biome}.png")
        bpy.ops.render.render(write_still=True)
        print("preview deform", biome)
    # крупный план: стык снега и травы на тропе (рамка — невидимая плоскость)
    bpy.ops.mesh.primitive_plane_add(size=2.6, location=(-0.2, -0.4, 0))
    box = bpy.context.object
    box.hide_render = True
    cam = style.preview_scene("forest_autumn", resolution=(1280, 960))
    style.frame_objects([box], cam, margin=1.0)
    style.apply_biome_tint("forest_autumn")
    bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", "deform_closeup_forest_autumn.png")
    bpy.ops.render.render(write_still=True)


main()
