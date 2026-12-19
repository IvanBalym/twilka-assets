"""Декали поверх земли: лужи и разбросанные листья. Всё кодом, seed фиксирован.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/decals.py

raw/decal/
  decal_puddle_0{1,2,3}.png        512², данные (linear): R — мокрота (темнее и глаже земля),
                                   G — открытая вода (шейдер воды: отражение неба, рябь дождя),
                                   B — глубина лужи 0..1, A — покрытие декали
                                   01 круглая, 02 вытянутая колея, 03 россыпь мелких
  decal_leaves_scatter_0{1,2,3}_albedo.png  1024² на 2 × 2 м, почти нейтральный светлый —
                                   цвет в игре: tint из style.json → vegetation_tints
                                   (green / rust / dead), как у листвы. A — вырез (alpha cutout)
                                   01 редкие, 02 густые, 03 полоса вдоль тропы
  decal_scorch_01_albedo.png       512² на 3 × 3 м: выжженное пятно взрыва (копоть, лучи выброса)
  decal_scorch_01_emissive.png     маска тлеющих трещин (серая, цвет fire_orange в шейдере)
  decal_cracks_0{1,2}_{albedo,normal}.png   512² на 1.5 м: трещины камня (01) и плит (02)
  decal_roots_0{1,2}_{albedo,normal}.png    1024² на 3 м: корни сверху (01 от края, 02 вокруг пня)
  decal_blood_ooze_0{1,2}_{albedo,emissive}.png 512² на 2 м: чёрная жижа (01), светящаяся кровь (02)
  decal_tar_stain_0{1,2,3}_albedo.png  512² на 2 м: смола — пятно (01), потёки по стене (02), капли (03)
  decals.json                      размеры в метрах и рекомендации
"""
import json
import math
import os
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import img  # noqa: E402
import style  # noqa: E402

OUT = os.path.join(style._ROOT, "raw", "decal")


# --- лужи -----------------------------------------------------------------------

def puddle(name, blobs, seed, n=512):
    v, u = img.grid(n)
    warp_u = img.fbm(n, beta=2.6, kmin=1, seed=seed) - 0.5
    warp_v = img.fbm(n, beta=2.6, kmin=1, seed=seed + 1) - 0.5
    uu, vv = u + warp_u * 0.16, v + warp_v * 0.16
    field = np.full((n, n), -10.0, np.float32)    # «глубина»: > 0 — вода, < 0 — суша
    for (cx, cy, rx, ry, ang, dep) in blobs:
        ca, sa = math.cos(ang), math.sin(ang)
        x, y = uu - cx, vv - cy
        xr, yr = (x * ca + y * sa) / rx, (-x * sa + y * ca) / ry
        field = np.maximum(field, dep * (1 - (xr * xr + yr * yr)))
    edge = 1 - img.smoothstep(0.0, 0.08, 0.5 - np.maximum(np.abs(u - 0.5), np.abs(v - 0.5)))  # к краю 0
    field -= edge * 0.6
    water = img.smoothstep(0.0, 0.06, field)
    wet = img.smoothstep(-0.32, 0.0, field) * (0.75 + 0.25 * img.fbm(n, beta=1.8, kmin=4, seed=seed + 2))
    wet = np.maximum(wet, water)
    depth = np.clip(field / max(field.max(), 1e-6), 0, 1)
    a = np.clip(wet * 1.1, 0, 1)
    img.write_png(os.path.join(OUT, name + ".png"), np.stack([wet, water, depth, a], -1), srgb=False)


# --- листья ---------------------------------------------------------------------

def leaf_mask(n, cx, cy, size, ang, kind, rng):
    """SDF-листок в квадрате ~size: возвращает (маска 0..1, тон 0..1) в окне вокруг центра."""
    r = int(size * n * 0.75) + 3
    x0, y0 = int(cx * n) - r, int(cy * n) - r
    ys, xs = np.mgrid[y0:y0 + 2 * r, x0:x0 + 2 * r].astype(np.float32)
    px, py = (xs + 0.5) / n - cx, (ys + 0.5) / n - cy
    ca, sa = math.cos(ang), math.sin(ang)
    lx, ly = (px * ca + py * sa) / size, (-px * sa + py * ca) / size     # лист вдоль lx, длина ~1
    if kind == 0:     # ланцет (ива, бук)
        w = 0.24 * np.sqrt(np.clip(1 - (2 * lx) ** 2, 0, 1)) * (1 - 0.25 * lx)
    elif kind == 1:   # округлый с зубцами (берёза)
        w = 0.34 * np.sqrt(np.clip(1 - (2 * lx) ** 2, 0, 1)) * (1 + 0.06 * np.sin(lx * 40))
    else:             # дубовый: волнистый край
        w = 0.3 * np.sqrt(np.clip(1 - (2 * lx) ** 2, 0, 1)) * (1 + 0.2 * np.sin(lx * 24 + 1.0))
    m = img.smoothstep(0.012, -0.012, np.abs(ly) - w) * (np.abs(lx) < 0.5)
    stem = img.stroke(img.sd_segment(ly, lx, (-0.5, 0.0), (-0.68, 0.015)), 0.022, 0.008)
    vein = np.exp(-(ly / 0.01) ** 2) * (np.abs(lx) < 0.45)
    side = (np.abs(np.sin((lx * 0.8 - np.abs(ly) * 1.2) * 28)) < 0.25) * (np.abs(ly) < w * 0.8)
    tone = 1 - 0.16 * vein - 0.06 * side - 0.12 * (np.abs(ly) / np.maximum(w, 1e-3))
    return x0, y0, np.maximum(m, stem), tone


def leaves(name, count, seed, band=None, n=1024):
    rng = np.random.default_rng(seed)
    col = np.zeros((n, n), np.float32)
    alpha = np.zeros((n, n), np.float32)
    k = 0
    while k < count:
        cx, cy = rng.uniform(0.06, 0.94, 2)
        if band is not None:
            # полоса вдоль тропы: плотность падает от оси (u = 0.5 + изгиб)
            axis = 0.5 + 0.08 * math.sin(cy * 6.0)
            if rng.random() > math.exp(-((cx - axis) / band) ** 2):
                continue
        k += 1
        size = rng.uniform(0.04, 0.075)                # 8–15 см на тайле 2 м: читается с игровой камеры
        kind = int(rng.choice(3, p=(0.45, 0.25, 0.3)))
        x0, y0, m, tone = leaf_mask(n, cx, cy, size, rng.uniform(0, 2 * math.pi), kind, rng)
        # тень-контакт по краю нового листа поверх старых: тонкая тёмная кайма
        tone = tone * (0.86 + 0.14 * img.smoothstep(0.2, 0.6, m))
        val = rng.uniform(0.82, 1.0) * tone
        # пятна гнили и подсохший край
        val = val * (1 - 0.12 * (rng.random() < 0.35))
        ys = slice(max(y0, 0), min(y0 + m.shape[0], n))
        xs = slice(max(x0, 0), min(x0 + m.shape[1], n))
        mm = m[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
        vv = val[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
        col[ys, xs] = col[ys, xs] * (1 - mm) + vv * mm
        alpha[ys, xs] = np.maximum(alpha[ys, xs], mm)
    g = 0.42 + 0.33 * col                          # sRGB ~ L 55–75 после тинта
    # лёгкая неоднородность оттенка (S < 0.25): тёплее к краю листа не делаем — цвет даёт tint
    rgb = np.stack([g * 1.03, g, g * 0.94], -1)
    a = (alpha > 0.5).astype(np.float32) * 0.999 + 0.0005
    a = np.where(alpha > 0.5, 1.0, alpha * 0.0)
    img.write_png(os.path.join(OUT, name + "_albedo.png"), np.concatenate([rgb, a[..., None]], -1))


# --- ожог ------------------------------------------------------------------------

def scorch(name, seed, n=512):
    """Выжженное пятно взрыва: угольный центр, лучи выброса, рваный край, тлеющие трещины.
    _albedo — цвет (тёмный, почти нейтральный; копоть), _emissive — маска тления (серая; игра гасит
    её за секунды, цвет — fire_orange)."""
    v, u = img.grid(n)
    x, y = u - 0.5, v - 0.5
    r = np.sqrt(x * x + y * y) / 0.5
    th = np.arctan2(y, x)
    rng = np.random.default_rng(seed)
    warp = img.fbm(n, beta=2.4, kmin=2, seed=seed) - 0.5
    rays = np.zeros_like(r)
    for _ in range(22):
        a0, ln, wd = rng.uniform(-math.pi, math.pi), rng.uniform(0.55, 1.0), rng.uniform(0.04, 0.12)
        d = np.angle(np.exp(1j * (th - a0)))
        rays = np.maximum(rays, np.exp(-(d / wd) ** 2) * img.smoothstep(ln, ln * 0.35, r))
    burn = img.smoothstep(0.95, 0.25, r + warp * 0.35)               # сплошной ожог
    burn = np.maximum(burn, rays * 0.75 * img.smoothstep(1.0, 0.5, r))
    soot = img.fbm(n, beta=1.6, kmin=8, seed=seed + 1)
    # цвет: копоть от почти чёрного в центре к серо-бурому краю
    st = style.load()["albedo_colors"]
    c_core = np.array(style.hex_to_linear(st["scorch_core"])[:3])
    c_edge = np.array(style.hex_to_linear(st["scorch_edge"])[:3])
    k = np.clip(r * 1.1 + (soot - 0.5) * 0.4, 0, 1)[..., None]
    rgb = c_core * (1 - k) + c_edge * k
    rgb = rgb * (0.85 + 0.3 * soot[..., None])
    rgb = np.clip(rgb, 0, 1) ** (1 / 2.2)                              # PNG sRGB
    a = np.clip(burn * (0.75 + 0.25 * soot), 0, 1)
    img.write_png(os.path.join(OUT, name + "_albedo.png"), np.concatenate([rgb, a[..., None]], -1))
    # тлеющие трещины: ячейки на искривлённых координатах (не сотами), рвутся шумом, гуще к центру
    f1, f2 = img.worley(n, 7, seed=seed + 2)
    wu = img.fbm(n, beta=2.2, kmin=3, seed=seed + 3) - 0.5
    wv = img.fbm(n, beta=2.2, kmin=3, seed=seed + 4) - 0.5
    iu = np.clip(((u + wu * 0.12) * n).astype(int), 0, n - 1)
    iv = np.clip(((v + wv * 0.12) * n).astype(int), 0, n - 1)
    edge = (f2 - f1)[iv, iu]
    brk = img.smoothstep(0.45, 0.7, img.fbm(n, beta=2.0, kmin=5, seed=seed + 5))
    cracks = img.smoothstep(0.05, 0.0, edge) * brk * img.smoothstep(0.7, 0.05, r + warp * 0.3)
    embers = img.smoothstep(0.82, 0.95, img.fbm(n, beta=1.2, kmin=20, seed=seed + 6)) * img.smoothstep(0.8, 0.2, r)
    glow = np.clip(cracks * (0.5 + 0.7 * soot) + embers * 0.7 + np.exp(-(r / 0.22) ** 2) * 0.45, 0, 1)
    img.write_png(os.path.join(OUT, name + "_emissive.png"), np.stack([glow, glow, glow, a], -1), srgb=False)


# --- трещины, корни, жижа ---------------------------------------------------------

def _zigzag(rng, p0, p1, rough, levels):
    pts = [np.array(p0, float), np.array(p1, float)]
    amp = rough * np.linalg.norm(pts[1] - pts[0])
    for _ in range(levels):
        new = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            d = b - a
            nrm = np.array([-d[1], d[0]]) / max(np.linalg.norm(d), 1e-6)
            new += [(a + b) / 2 + nrm * rng.normal(0, amp), b]
        pts = new
        amp *= 0.5
    return pts


def _tube(hgt, pts, w0, w1):
    """Ломаная-«трубка» в карту высот (пиксели): высота полуцилиндра, ширина от w0 к w1 вдоль."""
    h, w = hgt.shape
    n = len(pts) - 1
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        r = (w0 + (w1 - w0) * i / max(n, 1)) * 0.5
        x0, x1 = int(max(min(a[0], b[0]) - r - 2, 0)), int(min(max(a[0], b[0]) + r + 3, w))
        y0, y1 = int(max(min(a[1], b[1]) - r - 2, 0)), int(min(max(a[1], b[1]) + r + 3, h))
        if x1 <= x0 or y1 <= y0:
            continue
        ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32) + 0.5
        d = img.sd_segment(ys, xs, a, b)
        val = np.sqrt(np.clip(1 - (d / max(r, 0.5)) ** 2, 0, 1)) * r
        hgt[y0:y1, x0:x1] = np.maximum(hgt[y0:y1, x0:x1], val)


def _colors(*keys):
    st = style.load()["albedo_colors"]
    return [np.array(style.hex_to_linear(st[k])[:3]) for k in keys]


def _write_albedo(name, rgb_lin, a):
    rgb = np.clip(rgb_lin, 0, 1) ** (1 / 2.2)
    img.write_png(os.path.join(OUT, name + "_albedo.png"), np.concatenate([rgb, a[..., None]], -1))


def _write_normal(name, hgt, strength, a):
    nm = img.height_to_normal(hgt, strength, wrap=False)
    img.write_png(os.path.join(OUT, name + "_normal.png"), np.concatenate([nm, a[..., None]], -1), srgb=False)


def cracks(name, seed, tiles=False, n=512):
    """Трещины: _albedo (тёмная щель, светлая пыль-скол у края, A — маска), _normal (щель вдавлена)."""
    rng = np.random.default_rng(seed)
    depth = np.zeros((n, n), np.float32)
    if tiles:      # плиты: длинные почти прямые трещины по швам и поперёк + сколы
        lines = [((0.05, 0.38), (0.95, 0.45)), ((0.62, 0.05), (0.55, 0.95)), ((0.15, 0.85), (0.5, 0.42))]
        rough, lev = 0.03, 6
    else:          # камень: лучи от точки удара
        c = (0.5 + rng.uniform(-0.05, 0.05), 0.5 + rng.uniform(-0.05, 0.05))
        lines = []
        for k in range(5):
            ang = k * 2 * math.pi / 5 + rng.uniform(-0.4, 0.4)
            ln = rng.uniform(0.3, 0.46)
            lines.append((c, (c[0] + math.cos(ang) * ln, c[1] + math.sin(ang) * ln)))
        rough, lev = 0.08, 6
    for (p0, p1) in lines:
        pts = _zigzag(rng, np.array(p0) * n, np.array(p1) * n, rough, lev)
        _tube(depth, pts, 7.0, 1.2)
        for _ in range(3):
            i = int(rng.integers(len(pts) // 6, len(pts) * 3 // 4))
            d = pts[-1] - pts[0]
            ang = math.atan2(d[1], d[0]) + rng.choice([-1, 1]) * rng.uniform(0.5, 1.1)
            ln = np.linalg.norm(d) * rng.uniform(0.15, 0.35)
            br = _zigzag(rng, pts[i], pts[i] + ln * np.array([math.cos(ang), math.sin(ang)]), rough * 1.5, lev - 2)
            _tube(depth, br, 3.5, 0.8)
    depth /= max(depth.max(), 1e-6)
    rim = np.clip(img.blur_wrap(depth, 4) * 3 - depth * 2, 0, 1)
    nz = img.fbm(n, beta=1.6, kmin=8, seed=seed + 1)
    dark, light = _colors("crack_dark", "crack_rim")
    k = np.clip(depth * 1.5, 0, 1)[..., None]
    rgb = light * (1 - k) + dark * k
    rgb = rgb * (0.9 + 0.2 * nz[..., None])
    a = np.clip(np.maximum(img.smoothstep(0.03, 0.15, depth), rim * 0.6 * (nz > 0.45)), 0, 1)
    _write_albedo(name, rgb, a)
    _write_normal(name, -depth, 6.0, a)


def roots(name, seed, from_edge, n=1024):
    """Корни на земле сверху: ветвящиеся трубки, сужаются к концам. _albedo (кора, A — вырез), _normal."""
    rng = np.random.default_rng(seed)
    hgt = np.zeros((n, n), np.float32)

    def grow(p, ang, w, ln, depth_):
        end = p + ln * np.array([math.cos(ang), math.sin(ang)])
        pts = _zigzag(rng, p, end, 0.05, 5)
        _tube(hgt, pts, w, w * 0.55)
        if depth_ <= 0 or w < 4:
            return
        for _ in range(2 if depth_ > 1 else 3):
            i = int(rng.integers(len(pts) // 3, len(pts) - 1))
            grow(pts[i], ang + rng.choice([-1, 1]) * rng.uniform(0.35, 0.9), w * rng.uniform(0.45, 0.6),
                 ln * rng.uniform(0.4, 0.65), depth_ - 1)

    if from_edge:      # корни уходят от ствола за краем декали (верх)
        for k in range(4):
            p = np.array([n * (0.3 + 0.13 * k + rng.uniform(-0.03, 0.03)), n * 0.99])
            grow(p, -math.pi / 2 + rng.uniform(-0.6, 0.6), rng.uniform(40, 58), n * rng.uniform(0.5, 0.7), 3)
    else:              # вокруг пня в центре
        for k in range(6):
            ang = k * math.pi / 3 + rng.uniform(-0.3, 0.3)
            p = np.array([n / 2, n / 2]) + 70 * np.array([math.cos(ang), math.sin(ang)])
            grow(p, ang, rng.uniform(38, 52), n * rng.uniform(0.3, 0.42), 2)
    hn = hgt / max(hgt.max(), 1e-6)
    a = (hgt > 0.6).astype(np.float32)
    grain = img.fbm(n, beta=2.2, kmin=4, seed=seed + 1, aniso=(1.0, 0.3))
    bark, dark = _colors("bark_oak", "root_dark")
    k = np.clip(0.35 + (grain - 0.5) * 0.9 - hn * 0.2, 0, 1)[..., None]
    rgb = bark * (1 - k) + dark * k
    rgb *= (0.85 + 0.15 * np.clip(hn * 3, 0, 1))[..., None]     # мягкий AO у земли (≤ 0.15)
    _write_albedo(name, rgb, a)
    _write_normal(name, hgt / 6.0 + grain * 0.6 * a, 3.0, a)


def ooze(name, seed, glow, n=512):
    """Лужа с брызгами. glow=False — чёрная жижа (albedo тёмный, в _emissive — слабые прожилки
    ooze_violet); glow=True — светящаяся кровь (albedo светлый под tint, _emissive — вся лужа)."""
    rng = np.random.default_rng(seed)
    v, u = img.grid(n)
    warp = img.fbm(n, beta=2.4, kmin=2, kmax=14, seed=seed) - 0.5     # гладкий край, без «зерна»
    field = np.zeros((n, n), np.float32)
    for _ in range(6):
        cx, cy = 0.5 + rng.uniform(-0.15, 0.15), 0.5 + rng.uniform(-0.15, 0.15)
        r = rng.uniform(0.07, 0.15)
        field += r * r / ((u - cx) ** 2 + (v - cy) ** 2 + 1e-4)
    for _ in range(26):           # брызги вдоль лучей
        ang = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(0.22, 0.44)
        cx, cy = 0.5 + math.cos(ang) * d, 0.5 + math.sin(ang) * d
        r = rng.uniform(0.008, 0.022)
        field += r * r / ((u - cx) ** 2 + (v - cy) ** 2 + 1e-5)
    edge = 1 - img.smoothstep(0.0, 0.06, 0.5 - np.maximum(np.abs(u - 0.5), np.abs(v - 0.5)))
    f = field * (1 + warp * 0.6) - edge * 2
    a = img.smoothstep(0.9, 1.1, f)
    inner = img.smoothstep(1.1, 3.0, f)
    nz = img.fbm(n, beta=1.8, kmin=6, seed=seed + 1)
    if glow:
        base, = _colors("blood_base")
        rgb = base * (0.9 + 0.1 * nz[..., None]) * np.ones((n, n, 1))
        em = np.clip(inner * 0.6 + nz * 0.25 * a, 0, 1)
    else:
        blk, sheen = _colors("ooze_black", "ooze_sheen")
        k = np.clip(inner * 0.6 + (nz - 0.5) * 0.6, 0, 1)[..., None]
        rgb = blk * (1 - k) + sheen * k
        f1, f2 = img.worley(n, 6, seed=seed + 2)
        wu = img.fbm(n, beta=2.2, kmin=3, seed=seed + 3) - 0.5
        wv = img.fbm(n, beta=2.2, kmin=3, seed=seed + 4) - 0.5
        iu = np.clip(((u + wu * 0.15) * n).astype(int), 0, n - 1)
        iv = np.clip(((v + wv * 0.15) * n).astype(int), 0, n - 1)
        em = img.smoothstep(0.05, 0.0, (f2 - f1)[iv, iu]) * inner * img.smoothstep(0.4, 0.6, nz) * 0.7
    _write_albedo(name, rgb, a)
    img.write_png(os.path.join(OUT, name + "_emissive.png"), np.stack([em, em, em, a], -1), srgb=False)


def tar_stain(name, seed, kind, n=512):
    """Смола (мотив Blackwick): _albedo — ooze_black … ooze_sheen по толщине слоя, A — покрытие.
    kind: "pool" — пятно на земле с мазками, "drips" — потёки по стене (верх декали = верх картинки,
    в массиве — большие v), "spatter" — дорожка капель (течь трубы, след бочки)."""
    rng = np.random.default_rng(seed)
    v, u = img.grid(n)
    warp = img.fbm(n, beta=2.4, kmin=2, kmax=16, seed=seed) - 0.5
    field = np.zeros((n, n), np.float32)
    if kind == "pool":
        for _ in range(14):                      # основное пятно из капель-«метаболов»
            cx, cy = 0.5 + rng.uniform(-0.22, 0.22), 0.5 + rng.uniform(-0.16, 0.16)
            r = rng.uniform(0.035, 0.09)
            field += r * r / ((u - cx) ** 2 + ((v - cy) * 1.25) ** 2 + 1e-4)
        for _ in range(4):                       # мазки: вытянутые следы, как от волочения бочки
            cx, cy, ang = rng.uniform(0.25, 0.75), rng.uniform(0.25, 0.75), rng.uniform(0, math.pi)
            ca, sa = math.cos(ang), math.sin(ang)
            x, y = u - cx, v - cy
            xr, yr = (x * ca + y * sa) / rng.uniform(0.12, 0.22), (-x * sa + y * ca) / rng.uniform(0.012, 0.025)
            field += 1.4 * np.exp(-(xr * xr + yr * yr))
    elif kind == "drips":
        top = 0.86 + 0.05 * (img.fbm(n, beta=2.2, kmin=2, seed=seed + 5) - 0.5)
        field += 2.5 * img.smoothstep(top - 0.04, top + 0.02, v) * img.smoothstep(0.03, 0.12, u) \
            * img.smoothstep(0.97, 0.88, u)
        for _ in range(9):
            cx = rng.uniform(0.1, 0.9)
            length = rng.uniform(0.25, 0.75)
            w = rng.uniform(0.008, 0.02)
            t = np.clip((0.88 - v) / length, 0, 1)                 # 0 у верха, 1 — у конца потёка
            x = u - cx - 0.01 * np.sin(v * 23 + cx * 9)
            ww = w * (1 - 0.55 * t)
            body = np.exp(-(x / ww) ** 2) * (v < 0.9) * (t < 1)
            ty = 0.88 - length
            bulb = (w * 1.8) ** 2 / (x ** 2 + ((v - ty) * 1.3) ** 2 + 1e-5)
            field += 1.6 * body + 0.6 * bulb
    else:  # spatter
        for i in range(30):
            t = i / 29
            cx = 0.12 + 0.76 * t + rng.normal(0, 0.03)
            cy = 0.3 + 0.38 * t + 0.08 * math.sin(t * 5) + rng.normal(0, 0.03)
            r = (0.028 - 0.018 * t) * rng.uniform(0.6, 1.3)
            field += r * r / ((u - cx) ** 2 + (v - cy) ** 2 + 1e-5)
        for _ in range(3):
            cx, cy = rng.uniform(0.15, 0.4), rng.uniform(0.2, 0.45)
            r = rng.uniform(0.025, 0.045)
            field += r * r / ((u - cx) ** 2 + (v - cy) ** 2 + 1e-4)
    edge = 1 - img.smoothstep(0.0, 0.05, 0.5 - np.maximum(np.abs(u - 0.5), np.abs(v - 0.5)))
    f = field * (1 + warp * 0.5) - edge * 3
    a = img.smoothstep(0.96, 1.02, f)
    thick = img.smoothstep(1.05, 3.5, f)
    nz = img.fbm(n, beta=1.8, kmin=6, seed=seed + 1)
    blk, sheen = _colors("ooze_black", "ooze_sheen")
    k = np.clip(0.25 + thick * 0.45 + (nz - 0.5) * 0.5, 0, 1)[..., None]
    rgb = blk * (1 - k) + sheen * k
    _write_albedo(name, rgb, a)


def main():
    os.makedirs(OUT, exist_ok=True)
    scorch("decal_scorch_01", 301)
    cracks("decal_cracks_01", 311)
    cracks("decal_cracks_02", 312, tiles=True)
    roots("decal_roots_01", 321, from_edge=True)
    roots("decal_roots_02", 322, from_edge=False)
    ooze("decal_blood_ooze_01", 331, glow=False)
    ooze("decal_blood_ooze_02", 332, glow=True)
    tar_stain("decal_tar_stain_01", 341, "pool")
    tar_stain("decal_tar_stain_02", 342, "drips")
    tar_stain("decal_tar_stain_03", 343, "spatter")
    puddle("decal_puddle_01", [(0.5, 0.5, 0.34, 0.3, 0.3, 1.0)], 101)
    puddle("decal_puddle_02", [(0.5, 0.4, 0.09, 0.27, 0.12, 0.9), (0.47, 0.7, 0.08, 0.16, -0.1, 0.8)], 102)
    puddle("decal_puddle_03", [(0.3, 0.32, 0.13, 0.11, 0.0, 0.8), (0.64, 0.42, 0.16, 0.12, 0.7, 1.0),
                               (0.42, 0.7, 0.11, 0.09, 0.2, 0.7), (0.76, 0.74, 0.07, 0.06, 0.0, 0.6)], 103)
    leaves("decal_leaves_scatter_01", 40, 201)
    leaves("decal_leaves_scatter_02", 150, 202)
    leaves("decal_leaves_scatter_03", 95, 203, band=0.13)
    meta = {
        "_doc": "Декали проецируются сверху на землю. Лужа — данные, листья — albedo под tint.",
        "decal_puddle": {"size_m": [2.0, 2.0], "channels": "R мокрота, G вода, B глубина, A покрытие",
                         "wet": "albedo × (1 − 0.45·R), roughness → 0.2·R",
                         "water": "где G > 0.5 — шейдер воды без толщи: отражение неба (docs/WATER.md), "
                                  "в дождь — water_ripple_flipbook"},
        "decal_leaves_scatter": {"size_m": [2.0, 2.0], "alpha": "cutout 0.5", "preset": "foliage",
                                 "tint": "vegetation_tints: green (01), rust / rust_dark (осень), dead",
                                 "variants": {"01": "редкие", "02": "густые", "03": "полоса вдоль тропы"}},
        "decal_scorch": {"size_m": [3.0, 3.0], "alpha": "blend по A",
                         "emissive": "_emissive × fire_orange × HDR; гаснет за 3–5 с (в эффекте fx_fireball — "
                                     "emissive_fade), сама декаль держится 8–12 с и растворяется по fx_dissolve_noise"},
        "decal_cracks": {"size_m": [1.5, 1.5], "variants": {"01": "камень: лучи от удара", "02": "плиты пола"},
                         "channels": "_albedo (A — маска трещины и пыли), _normal (OpenGL, щель вдавлена)"},
        "decal_roots": {"size_m": [3.0, 3.0], "alpha": "cutout 0.5", "variants": {"01": "от ствола за верхним краем",
                        "02": "вокруг пня в центре"}, "channels": "_albedo (кора), _normal"},
        "decal_blood_ooze": {"size_m": [2.0, 2.0], "roughness": 0.12,
                             "variants": {"01": "чёрная жижа: _emissive × ooze_violet × 1.5 (слабые прожилки)",
                                          "02": "светящаяся кровь: albedo × tint, _emissive × цвет палитры × 2–4"}},
        "decal_tar_stain": {"size_m": [2.0, 2.0], "roughness": "0.08 по A (мокрый блеск смолы)",
                            "variants": {"01": "пятно на земле с мазками (у бочек, вышек, устьев)",
                                         "02": "потёки по стене: проекция сбоку, верх декали — верх картинки",
                                         "03": "дорожка капель: течь трубы, след бочки"},
                            "channels": "_albedo (A — покрытие); без свечения — отлив даёт мокрый блеск"},
        "source": "сгенерировано кодом tools/blender/decals.py",
    }
    with open(os.path.join(OUT, "decals.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(os.path.join(OUT, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write("Декали сгенерированы кодом (tools/blender/decals.py), без сторонних исходников.\n")


main()
