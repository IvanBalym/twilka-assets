"""Вода: текстуры для шейдера игры и меши водопадов (docs/WATER.md — как это собрать в игре).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/water.py
  "$BLENDER" -b --python-exit-code 1 -P tools/blender/water.py -- --meta   # только цвета воды биомов в water.json

Всё считается кодом (numpy), без внешних исходников — повторный запуск даёт те же файлы.

  water_normal_01.png      1024², мелкая рябь: FFT-поверхность по спектру Филлипса (ветер 2.5 м/с,
                           тайл 3 м). RGB — normal OpenGL, A — высота (для гребешков пены)
  water_normal_02.png      1024², пологая зыбь (ветер 5 м/с, тайл 10 м, другое направление)
  water_foam.png           512², пена: пузыри (ячейки Вороного) × пятна покрытия. Серая, A = пена
  water_ripple_flipbook.png 1024², 4×4 кадра: кольцо от капли дождя. RGB — normal, A — маска кольца
  waterfall_strip.png      512×1024, струи водопада, тайл по V (скролл вниз). Серая, A = покрытие
  waterfall_foam.png       1024², 4×4 кадра, зациклено: бурлящая пена у подножия. Серая, A = пена
  water_splash_flipbook.png 1024², 4×4: всплеск капель. Серая, A = капли
  water_caustics.png       512², каустика: свет, преломлённый через FFT-поверхность (фотоны). Серая

  water_waterfall_S/M/L_01.glb  ленты водопадов под обрывы low / straight / high (1.5 / 3 / 5.5 м),
                           pivot — точка сетки модуля обрыва (cliffs.py): кромка на y≈−0.25,
                           река на плато (+Y), падение к −Y. COLOR_0.a — прозрачность краёв,
                           UV.v — длина в тайлах waterfall_strip (скролл по V)

Параметры для шейдера (скорости, масштабы, цвета биомов) — raw/water/water.json.
"""
import json
import math
import os
import sys

import bpy
import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import img  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
OUT = os.path.join(ROOT, "raw", "water")


# --- FFT-поверхность воды (Tessendorf, спектр Филлипса) ------------------------

def ocean(n, patch_m, wind, wind_dir_deg, seed, iso=0.12, slope_rms=0.2, kmin_cycles=3, min_wave_m=None):
    """Возвращает (высота [0..1], наклоны sx, sy с RMS = slope_rms). Периодична по построению."""
    g = 9.81
    rng = np.random.default_rng(seed)
    KY, KX = img.freqs(n, n)
    kx, ky = KX * 2 * np.pi / patch_m, KY * 2 * np.pi / patch_m
    k = np.sqrt(kx ** 2 + ky ** 2)
    k[0, 0] = 1e-6
    Lw = wind * wind / g
    wd = math.radians(wind_dir_deg)
    cosw = (kx * math.cos(wd) + ky * math.sin(wd)) / k
    # подавление мелких волн: с игровой камеры (~4 см на пиксель) рябь мельче min_wave_m — только шум
    small = (min_wave_m or patch_m / n * 2.0) / (2 * np.pi)
    P = np.exp(-1.0 / (k * Lw) ** 2) / k ** 4 * (cosw ** 2 + iso) * np.exp(-(k * small) ** 2)
    P[np.sqrt(KX ** 2 + KY ** 2) < kmin_cycles] = 0   # без пятен крупнее трети тайла: тайл не читается
    h0 = (rng.normal(size=(n, n)) + 1j * rng.normal(size=(n, n))) * np.sqrt(P / 2)
    h = np.real(np.fft.ifft2(h0))
    sx = np.real(np.fft.ifft2(1j * kx * h0))
    sy = np.real(np.fft.ifft2(1j * ky * h0))
    s = slope_rms / max(np.sqrt((sx ** 2 + sy ** 2).mean()), 1e-12)
    h = (h - h.min()) / (h.max() - h.min())
    return h.astype(np.float32), (sx * s).astype(np.float32), (sy * s).astype(np.float32)


def normal_from_slopes(sx, sy):
    nrm = np.stack([-sx, -sy, np.ones_like(sx)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    return nrm * 0.5 + 0.5


def water_normals():
    out = {}
    for name, patch, wind, wdir, seed, rms, mw in (("water_normal_01", 4.0, 2.5, 30, 11, 0.2, 0.14),
                                                   ("water_normal_02", 12.0, 5.0, 115, 12, 0.16, 0.5)):
        h, sx, sy = ocean(1024, patch, wind, wdir, seed, slope_rms=rms, min_wave_m=mw)
        rgba = np.concatenate([normal_from_slopes(sx, sy), h[..., None]], -1)
        img.write_png(os.path.join(OUT, name + ".png"), rgba, srgb=False)
        out[name] = {"tile_m": patch, "wind_ms": wind, "wind_dir_deg": wdir}
    return out


# --- пена ---------------------------------------------------------------------

def foam():
    n = 512
    f1, f2 = img.worley(n, 26, seed=21)
    walls = 1 - img.smoothstep(0.0, 0.16, f2 - f1)              # стенки пузырей
    g1, g2 = img.worley(n, 64, seed=22)
    walls2 = 1 - img.smoothstep(0.0, 0.2, g2 - g1)
    cover = img.fbm(n, beta=2.4, kmin=2, seed=23)
    cover = img.smoothstep(0.38, 0.72, cover)
    f = np.clip(walls * cover * 0.9 + walls2 * cover ** 0.7 * 0.55 + cover ** 3 * 0.35, 0, 1)
    f = img.blur_wrap(f, 1)
    g = 0.8 + 0.2 * f
    img.write_png(os.path.join(OUT, "water_foam.png"), np.stack([g, g, g, f], -1), srgb=False)


# --- кольца дождя -------------------------------------------------------------

def ripple_flipbook():
    n, frames = 256, 16
    v, u = img.grid(n)
    r = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2)
    out = []
    for f in range(frames):
        t = (f + 0.5) / frames
        h = np.zeros_like(r)
        mask = np.zeros_like(r)
        for lag, amp in ((0.0, 1.0), (0.09, 0.55), (0.18, 0.3)):   # основное кольцо и два следом
            R = 0.04 + 0.42 * max(t - lag, 0) ** 0.8
            if t <= lag:
                continue
            a = amp * (1 - t) ** 1.6
            env = np.exp(-((r - R) / 0.035) ** 2)
            h += a * np.sin(2 * np.pi * (r - R) / 0.06) * env
            mask = np.maximum(mask, a * env)
        nrm = img.height_to_normal(h, strength=6.0, wrap=False)
        edge = 1 - img.smoothstep(0.42, 0.5, r)
        out.append(np.concatenate([nrm, (np.clip(mask * 1.4, 0, 1) * edge)[..., None]], -1))
    img.write_png(os.path.join(OUT, "water_ripple_flipbook.png"), img.atlas(out, 4), srgb=False)


# --- водопад ------------------------------------------------------------------

def waterfall_strip():
    h, w = 1024, 512
    streak = img.fbm(h, w, beta=2.2, kmin=1, seed=31, aniso=(7.0, 1.0))
    brk = img.fbm(h, w, beta=2.0, kmin=1, seed=32, aniso=(2.5, 1.0))
    fine = img.fbm(h, w, beta=1.6, kmin=8, seed=33, aniso=(10.0, 1.0))
    inten = np.clip(0.78 + 0.45 * (streak - 0.5) + 0.3 * (fine - 0.5), 0, 1)
    alpha = img.smoothstep(0.42, 0.78, streak * 0.7 + brk * 0.45 + fine * 0.15) * 0.9
    img.write_png(os.path.join(OUT, "waterfall_strip.png"), np.stack([inten, inten, inten, alpha], -1), srgb=False)


def waterfall_foam():
    n, frames = 256, 16
    noise = img.fbm_loop(n, frames, beta=2.1, kmin=2, seed=41, speed=(1, 2))
    fine = img.fbm_loop(n, frames, beta=1.6, kmin=10, seed=42, speed=(1, 3))
    v, u = img.grid(n)
    r = np.sqrt(((u - 0.5) / 0.95) ** 2 + ((v - 0.42) / 0.7) ** 2)
    blob = 1 - img.smoothstep(0.2, 0.5, r)
    out = []
    for f in range(frames):
        x = noise[f] * 0.75 + fine[f] * 0.35
        a = img.smoothstep(0.42, 0.75, x * (0.55 + 0.75 * blob)) * blob ** 0.6
        g = 0.82 + 0.18 * fine[f]
        out.append(np.stack([g, g, g, a], -1))
    img.write_png(os.path.join(OUT, "waterfall_foam.png"), img.atlas(out, 4), srgb=False)


def splash_flipbook():
    n, frames = 256, 16
    rng = np.random.default_rng(51)
    v, u = img.grid(n)
    drops = []
    for _ in range(42):
        ang = rng.uniform(-1.1, 1.1)
        sp = rng.uniform(0.6, 1.25)
        drops.append((0.5 + rng.uniform(-0.04, 0.04), 0.12, math.sin(ang) * sp * 0.55, math.cos(ang) * sp,
                      rng.uniform(0.006, 0.016)))
    out = []
    g = -2.2
    for f in range(frames):
        t = (f + 0.5) / frames * 0.95
        a = np.zeros((n, n), np.float32)
        for (x0, y0, vx, vy, rad) in drops:
            def pos(tt):
                return x0 + vx * tt, y0 + vy * tt + 0.5 * g * tt * tt
            p1, p0 = pos(t), pos(max(t - 0.05, 0))
            if p1[1] < 0.02:
                continue
            d = img.sd_segment(v, u, p0, p1)
            a = np.maximum(a, img.stroke(d, rad * 2 * (1 - 0.5 * t), 0.006) * (1 - t) ** 0.7)
        # корона у основания в первых кадрах
        rr = np.sqrt(((u - 0.5) / 1.0) ** 2 + ((v - 0.12) / 0.35) ** 2)
        R = 0.05 + 0.3 * t
        crown = np.exp(-((rr - R) / 0.02) ** 2) * max(0, 1 - t * 2.2) * (v > 0.1)
        a = np.clip(np.maximum(a, crown), 0, 1)
        out.append(np.stack([np.ones_like(a) * 0.95, np.ones_like(a) * 0.95, np.ones_like(a) * 0.95, a], -1))
    img.write_png(os.path.join(OUT, "water_splash_flipbook.png"), img.atlas(out, 4), srgb=False)


def caustics():
    n = 512
    _, sx, sy = ocean(n, 1.6, 1.8, 60, seed=61, iso=0.6, slope_rms=0.25)
    depth_px = 22.0
    yy, xx = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    py = (yy - sy * depth_px) % n
    px = (xx - sx * depth_px) % n
    acc = np.zeros((n, n), np.float64)
    iy, ix = np.floor(py).astype(int), np.floor(px).astype(int)
    fy, fx = py - iy, px - ix
    for dy, wy in ((0, 1 - fy), (1, fy)):
        for dx, wx in ((0, 1 - fx), (1, fx)):
            np.add.at(acc, ((iy + dy) % n, (ix + dx) % n), wy * wx)
    acc = img.blur_wrap(acc.astype(np.float32), 2)
    c = np.clip((acc - 0.55) / 2.4, 0, 1) ** 0.85
    img.write_png(os.path.join(OUT, "water_caustics.png"), c, srgb=False)


# --- меши водопадов -----------------------------------------------------------

def waterfall_mesh(name, H, width, seed):
    """Две ленты: основной поток и передний тонкий слой (уже, с другим сдвигом UV) — объём струи."""
    rng = np.random.default_rng(seed)
    verts, uvs, cols_rgba, faces = [], [], [], []
    for layer, (wk, dy, du, dv, ak, vk) in enumerate(((1.0, 0.0, 0.0, 0.0, 1.0, 1.0),
                                                     (0.62, -0.14, 0.37, 0.53, 0.8, 1.12))):
        _ribbon(rng, H, width * wk, dy, du, dv, ak, vk, verts, uvs, cols_rgba, faces)
    return _make_obj(name, verts, uvs, cols_rgba, faces)


def _ribbon(rng, H, width, dy, du, dv, ak, vk, verts, uvs, cols_rgba, faces):
    """Лента по параболе падения. dy — сдвиг к зрителю, du/dv — сдвиг UV, ak — альфа,
    vk — скорость (растяжение по V)."""
    base = len(verts)
    g, v0 = 9.81, 1.3
    lip = -0.25
    pts = []          # (y, z) осевой линии
    sway = rng.uniform(-0.12, 0.12, 4)
    for i in range(5):                                    # река на плато → кромка
        t = i / 4
        pts.append((0.9 * (1 - t) + lip * t, H + 0.03))
    T = math.sqrt(2 * (H + 0.35) / g)
    rows = max(10, int(H * 3.2))
    for i in range(1, rows + 1):                          # свободное падение по параболе
        t = T * i / rows
        pts.append((lip - v0 * t * 0.75, H + 0.03 - 0.5 * g * t * t))
    cols = 6
    s_acc = [0.0]
    for i in range(1, len(pts)):
        s_acc.append(s_acc[-1] + math.dist(pts[i], pts[i - 1]))
    total = s_acc[-1]
    for i, (y, z) in enumerate(pts):
        fall = max(0.0, (H + 0.03 - z) / (H + 0.35))
        wdt = width * (1 + 0.35 * fall) * (1 + 0.06 * math.sin(i * 1.7))
        for j in range(cols + 1):
            sx = j / cols
            x = (sx - 0.5) * wdt + rng.uniform(-0.04, 0.04) * (0 < j < cols) \
                + sway[0] * math.sin(fall * 5 + sway[1] * 20) * fall
            bulge = (0.22 + sway[2]) * (1 - (2 * sx - 1) ** 2) * min(fall * 3, 1)
            yo = dy * min(fall * 4, 1)
            verts.append((x, y - bulge + yo, z))
            uvs.append((sx + du, (s_acc[i] / 2.0) * vk + dv))
            edge = img.smoothstep(0.0, 0.22, min(sx, 1 - sx)).item()
            top = img.smoothstep(0.0, 0.35, s_acc[i]).item()
            bot = 1 - 0.85 * img.smoothstep(total - 1.0, total, s_acc[i]).item()
            cols_rgba.append((1.0, 1.0, 1.0, float(edge * top * bot * ak)))
    for i in range(len(pts) - 1):
        for j in range(cols):
            a = base + i * (cols + 1) + j
            faces.append((a, a + 1, a + cols + 2, a + cols + 1))


def _make_obj(name, verts, uvs, cols_rgba, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="UVMap")
    ca = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            uv.data[li].uv = uvs[vi]
            ca.data[li].color = cols_rgba[vi]
    me.color_attributes.active_color = ca
    for p in me.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name + "_src", me)
    bpy.context.scene.collection.objects.link(obj)
    m = style.material("water_fall", "water", base_color="#ffffff")
    m["water"] = "waterfall"
    me.materials.append(m)
    # нормали — наружу (к −Y): проверяем по средней нормали
    me.update()
    ny = sum(p.normal.y for p in me.polygons) / len(me.polygons)
    if ny > 0:
        me.flip_normals()
    return obj


def biome_colors():
    return {k: v["water"] for k, v in style.load()["biomes"].items() if isinstance(v, dict) and "water" in v}


def update_meta():
    """-- --meta: только цвета воды биомов в water.json (после правок style.json), без пересборки текстур."""
    path = os.path.join(OUT, "water.json")
    meta = json.load(open(path, encoding="utf-8"))
    meta["biomes"] = biome_colors()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")


def main():
    if "--meta" in sys.argv:
        return update_meta()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(OUT, exist_ok=True)
    meta = {"normals": water_normals()}
    foam()
    ripple_flipbook()
    waterfall_strip()
    waterfall_foam()
    splash_flipbook()
    caustics()
    for name, H, w, seed in (("water_waterfall_S_01", 1.5, 1.4, 71), ("water_waterfall_M_01", 3.0, 2.0, 72),
                             ("water_waterfall_L_01", 5.5, 2.6, 73)):
        export.export_asset([waterfall_mesh(name, H, w, seed)], name, "water", pivot="origin")
    st = style.load()
    meta.update({
        "_doc": "Параметры воды для шейдера игры, см. docs/WATER.md. Скорости — тайлов в секунду.",
        "surface": {
            "normal_01": {"tile_m": meta["normals"]["water_normal_01"]["tile_m"], "scroll": [0.021, 0.013]},
            "normal_02": {"tile_m": meta["normals"]["water_normal_02"]["tile_m"], "scroll": [-0.008, 0.011]},
            "normal_strength": 0.4, "fresnel_power": 5.0, "f0": 0.035, "roughness": 0.04,
            "depth_color_m": 1.2, "clarity_m": 0.35,
            "reflection_gain": 1.2, "reflection_max": 3.0, "edge_fade_m": 0.25, "foam_shore_m": 0.35, "foam_shore_strength": 0.55, "foam_sharpness": 1.6,
            "foam_opacity": 0.85, "foam_tile_m": 2.0,
            "foam_scroll": [0.01, 0.006], "caustics_tile_m": 1.6, "caustics_depth_m": [0.1, 2.0],
            "river_flow_ms": 0.8,
        },
        "rain": {"ripple_flipbook": {"grid": [4, 4], "fps": 24, "cell_m": 0.5}},
        "waterfall": {"strip_scroll_v": -1.6, "strip_tile_m": 2.0, "foam_flipbook": {"grid": [4, 4], "fps": 12},
                      "splash_flipbook": {"grid": [4, 4], "fps": 20}},
        "biomes": biome_colors(),
        "source": "сгенерировано кодом tools/blender/water.py (numpy), сторонних исходников нет",
    })
    with open(os.path.join(OUT, "water.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(os.path.join(OUT, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write("Текстуры и меши воды сгенерированы кодом (tools/blender/water.py), без сторонних исходников.\n"
                "Лицензия — как у репозитория.\n")


main()
