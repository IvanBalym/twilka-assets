"""Тайлящиеся PBR-наборы: CC0-сканы (Poly Haven, ambientCG), приведённые к style.json.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/tiling_textures.py [-- id ...] [--preview]
  --preview — только превью категорий этих наборов, без пересборки

Категории:
  ground  текстуры земли и скал (terrain, triplanar камней)
  tex     поверхности построек и пропов: модели ссылаются на них через
          style.material(tiling="tex/<id>") — текстуры не встраиваются в каждый glb,
          UV моделей в тайлах (1 = tile_m метров)

Для каждого набора:
  raw/<кат>/<id>/<id>_albedo.png   sRGB, яркость и насыщенность по style.json → albedo
  raw/<кат>/<id>/<id>_normal.png   OpenGL (Y+)
  raw/<кат>/<id>/<id>_orm.png      R = AO, G = roughness (в диапазоне пресета), B = height
  raw/<кат>/<id>/<id>_<маска>.png  доп. маски некоторых наборов (MASKS: трещины льда)
  raw/<кат>/<id>/<id>.json         источник, пресет, размер тайла в метрах
  raw/<кат>/<id>/LICENSE.txt       CC0 + ссылка на источник
Исходники кэшируются в cache/ground/ (в git не идут).
Превью: previews/<кат>_<биом>.png (neutral, enchanted_glade, forest_autumn).

Детерминированно: одни и те же исходники дают те же PNG.
"""
import json
import os
import sys
import urllib.request
import zipfile

import bpy
import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
sys.path.append(os.path.join(os.path.dirname(__file__), ".."))
import style  # noqa: E402
from style_check import albedo_rules  # noqa: E402  — те же правила, что у проверки

ROOT = style._ROOT
CACHE = os.path.join(ROOT, "cache", "ground")
SIZE = 1024
UA = {"User-Agent": "asset-tools/1.0"}

# id: (категория, источник, id ассета, пресет материала из style.json)
SETS = {
    "ground_mud_wet":       ("ground", "polyhaven", "brown_mud_02", "mud_wet"),
    "ground_pebbles":       ("ground", "polyhaven", "river_small_rocks", "stone"),
    "ground_forest_floor":  ("ground", "polyhaven", "forest_leaves_04", "dirt"),
    "ground_moss":          ("ground", "ambientcg", "Moss002", "moss"),
    "ground_grass_short":   ("ground", "ambientcg", "Grass004", "grass"),
    "ground_dirt_path":     ("ground", "polyhaven", "dirt_floor", "dirt"),
    "ground_cobble":        ("ground", "polyhaven", "cobblestone_floor_001", "stone"),
    "ground_crypt_tiles":   ("ground", "polyhaven", "monastery_stone_floor", "stone"),
    "rock_cliff_01":        ("ground", "ambientcg", "Rock014", "stone"),
    # P1: осенний ельник у замёрзшего озера (docs/refs/autumn_frost.jpg), лес
    "rock_cliff_mossy":     ("ground", "polyhaven", "mossy_rock", "stone"),
    "ground_leaves_autumn": ("ground", "polyhaven", "dry_decay_leaves", "dirt"),
    "ground_grass_dry":     ("ground", "polyhaven", "withered_grass", "grass"),
    "ground_snow":          ("ground", "ambientcg", "Snow014", "snow"),
    "ground_snow_trampled": ("ground", "ambientcg", "Snow006", "snow"),  # дно следов (docs/DEFORM.md)
    "ground_ice_cracked":   ("ground", "ambientcg", "Ice004", "ice"),
    "ground_frost":         ("ground", "ambientcg", "Snow013", "snow"),
    "ground_sand_shore":    ("ground", "polyhaven", "damp_beach_sand", "sand_wet"),
    # итерация 3: материалы мира (twilka/world/materials.jsonc) — дорога и щебень карьера
    "ground_dirt_road":     ("ground", "polyhaven", "dry_mud_field_001", "dirt"),
    "ground_gravel":        ("ground", "polyhaven", "rocky_trail", "stone"),
    # ярус II: пепелище The Scorch (docs/BIOMES.md) — пепел с углями, маска углей для emissive в игре
    "ground_ash":           ("ground", "polyhaven", "burned_ground_01", "dirt"),
    # постройки деревни (docs/refs/village_overview.jpg)
    "tex_wood_planks":      ("tex", "polyhaven", "old_planks_02", "wood_old"),
    "tex_plaster":          ("tex", "polyhaven", "painted_plaster_wall", "plaster"),
    "tex_roof_slate":       ("tex", "polyhaven", "grey_roof_tiles_02", "roof_tile"),
    "tex_thatch":           ("tex", "polyhaven", "riet_01", "thatch_roof"),
    "tex_stone_wall":       ("tex", "polyhaven", "castle_wall_slates", "stone"),
    "tex_log_bark":         ("tex", "polyhaven", "bark_brown_02", "bark"),
}
# Доводка albedo отдельных наборов после приведения к style.json: L — целевая медиана Lab L
# (в пределах коридора), sat — множитель насыщенности. Нужна, когда скан читается не так, как
# материал в мире: дорога должна быть светлее травы вокруг, тропа — не рыжей.
TUNE = {
    "ground_dirt_road": {"L": 50},
    "ground_dirt_path": {"L": 45, "sat": 0.6},
    "ground_ash": {"L": 36, "sat": 0.55},      # серо-чёрный пепел, ржавчина земли проступает слабо
}
DENSITY = {"ground": "terrain", "tex": "buildings"}  # style.json → texel_density_px_per_m


def out_dir(set_id):
    return os.path.join(ROOT, "raw", SETS[set_id][0], set_id)
PREVIEW_BIOMES = ("neutral", "enchanted_glade", "forest_autumn")


# --- скачивание ---------------------------------------------------------

def _get(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=120) as r, open(path + ".part", "wb") as f:
            f.write(r.read())
        os.replace(path + ".part", path)
    return path


def fetch_polyhaven(asset):
    """-> {albedo, normal, ao, rough, height}: пути к PNG 1k; source_url."""
    d = os.path.join(CACHE, "polyhaven", asset)
    meta_path = _get(f"https://api.polyhaven.com/files/{asset}", os.path.join(d, "files.json"))
    files = json.load(open(meta_path, encoding="utf-8"))
    want = {"albedo": ["Diffuse"], "normal": ["nor_gl"], "ao": ["AO"], "rough": ["Rough"],
            "height": ["Displacement"], "arm": ["arm"]}
    maps = {}
    for key, names in want.items():
        for n in names:
            entry = files.get(n, {}).get("1k", {}).get("png")
            if entry:
                maps[key] = _get(entry["url"], os.path.join(d, f"{key}.png"))
                break
    return maps, f"https://polyhaven.com/a/{asset}"


def fetch_ambientcg(asset):
    d = os.path.join(CACHE, "ambientcg", asset)
    z = _get(f"https://ambientcg.com/get?file={asset}_1K-PNG.zip", os.path.join(d, f"{asset}_1K-PNG.zip"))
    suffix = {"albedo": "_Color.png", "normal": "_NormalGL.png", "ao": "_AmbientOcclusion.png",
              "rough": "_Roughness.png", "height": "_Displacement.png"}
    maps = {}
    with zipfile.ZipFile(z) as zf:
        names = zf.namelist()
        for key, suf in suffix.items():
            # только ожидаемые файлы, по базовому имени, без путей из архива
            m = next((n for n in names if os.path.basename(n) == f"{asset}_1K-PNG{suf}"), None)
            if m:
                p = os.path.join(d, f"{key}.png")
                if not os.path.exists(p):
                    with zf.open(m) as src, open(p, "wb") as dst:
                        dst.write(src.read())
                maps[key] = p
    return maps, f"https://ambientcg.com/view?id={asset}"


# --- пиксели ------------------------------------------------------------

def read(path):
    """Сырые значения из файла (без перевода цветовых пространств), (SIZE, SIZE, 4) float32."""
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    if tuple(img.size) != (SIZE, SIZE):
        img.scale(SIZE, SIZE)
    px = np.empty(SIZE * SIZE * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(SIZE, SIZE, 4)


def write(path, rgb):
    img = bpy.data.images.new(os.path.basename(path), SIZE, SIZE, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    px = np.ones((SIZE, SIZE, 4), np.float32)
    px[..., :3] = np.clip(rgb, 0.0, 1.0)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def _lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _srgb(c):
    c = np.clip(c, 0.0, None)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def _Y_to_L(y):
    f = np.where(y > 216 / 24389, np.cbrt(y), (24389 / 27 * y + 16) / 116)
    return 116 * f - 16


def _L_to_Y(L):
    f = (L + 16) / 116
    return np.where(f ** 3 > 216 / 24389, f ** 3, (116 * f - 16) * 27 / 24389)


_LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)


def normalize_albedo(rgb, rules, target_L=None):
    """Приводит albedo (sRGB) к правилам style.json → albedo с запасом от границ.

    1. Яркость (Lab L): медиана в коридор, хвосты p2/p98 — в [L_min, L_max]
       линейным сжатием контраста вокруг медианы. Цветность сохраняется:
       линейный RGB умножается на Y'/Y.
    2. Насыщенность (HSV S, p95) — смешиванием с серым той же яркости.
    """
    lo_m, hi_m = rules["lab_L_median_range"]
    L_min, L_max, s_max = rules["lab_L_min"] + 3, rules["lab_L_max"] - 3, rules["hsv_s_max"] - 0.03
    lin = _lin(rgb)
    Y = np.maximum(lin @ _LUM, 1e-5)
    L = _Y_to_L(Y)
    p2, med, p98 = np.percentile(L, [2, 50, 98])
    tgt = float(np.clip(med if target_L is None else target_L, lo_m + 4, hi_m - 4))
    k = 1.0
    if med - p2 > 1e-3:
        k = min(k, (tgt - L_min) / (med - p2))
    if p98 - med > 1e-3:
        k = min(k, (L_max - tgt) / (p98 - med))
    L2 = np.clip(tgt + (L - med) * k, 0, 100)
    lin = lin * (_L_to_Y(L2) / Y)[..., None]
    out = np.clip(_srgb(lin), 0, 1)

    # смешивание с серым уменьшает HSV S не строго пропорционально — несколько проходов
    gray = _srgb(_lin(out) @ _LUM)[..., None]
    for _ in range(6):
        mx, mn = out.max(-1), out.min(-1)
        S = np.where(mx > 1e-4, (mx - mn) / np.maximum(mx, 1e-4), 0)
        s95 = float(np.percentile(S, 95))
        if s95 <= s_max:
            break
        out = np.clip(gray + (out - gray) * (s_max / s95), 0, 1)
    return np.clip(out, 0, 1)


def remap_range(x, lo, hi):
    """p5..p95 карты → lo..hi пресета (форма сохраняется, абсолют — из style.json)."""
    a, b = np.percentile(x, [5, 95])
    t = (x - a) / max(b - a, 1e-4)
    return np.clip(lo + t * (hi - lo), 0, 1)


def build(set_id):
    cat, src, asset, preset = SETS[set_id]
    maps, url = (fetch_polyhaven if src == "polyhaven" else fetch_ambientcg)(asset)
    st = style.load()
    d = out_dir(set_id)
    os.makedirs(d, exist_ok=True)

    alb = read(maps["albedo"])[..., :3]
    rules = albedo_rules(f"{set_id}_albedo.png")
    tune = TUNE.get(set_id, {})
    alb = normalize_albedo(alb, rules, tune.get("L"))
    if "sat" in tune:
        gray = _srgb(_lin(alb) @ _LUM)[..., None]
        alb = np.clip(gray + (alb - gray) * tune["sat"], 0, 1)
    write(os.path.join(d, f"{set_id}_albedo.png"), alb)
    masks = {}
    if set_id in MASKS:
        suf, fn, desc = MASKS[set_id]
        m = fn(alb)
        write(os.path.join(d, f"{set_id}_{suf}.png"), np.repeat(m[..., None], 3, -1))
        masks[suf] = {"file": f"{set_id}_{suf}.png", "desc": desc}

    write(os.path.join(d, f"{set_id}_normal.png"), read(maps["normal"])[..., :3])

    arm = read(maps["arm"]) if "arm" in maps else None
    ao = read(maps["ao"])[..., 0] if "ao" in maps else (arm[..., 0] if arm is not None else
                                                          np.ones((SIZE, SIZE), np.float32))
    rough = read(maps["rough"])[..., 0] if "rough" in maps else arm[..., 1]
    height = read(maps["height"])[..., 0] if "height" in maps else np.full((SIZE, SIZE), 0.5, np.float32)
    lo, hi = st["materials"][preset]["roughness"]
    hmin, hmax = float(height.min()), float(height.max())
    height = (height - hmin) / max(hmax - hmin, 1e-4)
    orm = np.stack([ao, remap_range(rough, lo, hi), height], -1)
    write(os.path.join(d, f"{set_id}_orm.png"), orm)

    tile_m = SIZE / st["texel_density_px_per_m"][DENSITY[cat]]
    meta = {"id": set_id, "preset": preset, "tile_m": tile_m, "orm_b": "height",
            "normal": "opengl", "source": url, "license": "CC0"}
    if tune:
        meta["tune"] = tune
    if masks:
        meta["masks"] = masks
    deform = st["deformation"]["surfaces"].get(set_id)
    if deform:
        meta["deform"] = deform  # следы и приминание: docs/DEFORM.md
    with open(os.path.join(d, f"{set_id}.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    site = "Poly Haven" if src == "polyhaven" else "ambientCG"
    with open(os.path.join(d, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write(f"{set_id}: на основе «{asset}» ({site}), лицензия CC0 1.0.\n"
                f"Источник: {url}\nhttps://creativecommons.org/publicdomain/zero/1.0/\n"
                "Изменения: яркость и насыщенность albedo приведены к style/style.json, "
                "ORM собран из AO / Roughness / Displacement."
                + (" Маски (" + ", ".join(masks) + ") посчитаны из albedo." if masks else "") + "\n")
    print("built", set_id, "<-", url)


# --- маски сверх PBR ----------------------------------------------------

def _gblur_wrap(x, sigma):
    """Гауссово размытие с заворотом краёв (через FFT): тайлинг сохраняется."""
    h, w = x.shape
    ky = np.fft.fftfreq(h)[:, None]
    kx = np.fft.fftfreq(w)[None, :]
    return np.real(np.fft.ifft2(np.fft.fft2(x) * np.exp(-2 * (np.pi * sigma) ** 2 * (ky ** 2 + kx ** 2))))


def cracks_mask(albedo):
    """Трещины льда — светлые прожилки: высокие частоты яркости albedo → маска 0..1.
    В игре: блики/иней по трещинам, растрескивание под шагами (docs/ASSETS.md, ice_cracks_mask)."""
    L = albedo @ _LUM
    hp = L - _gblur_wrap(L, 4.0)
    hp = hp / max(float(np.percentile(np.abs(hp), 99)), 1e-4)
    t = np.clip((hp - 0.15) / 0.45, 0, 1)
    return t * t * (3 - 2 * t)


def embers_mask(albedo):
    """Угли под пеплом: самые тёмные места относительно окрестности (провалы, трещины, обугленное),
    только верхние ~4 % — редкие пятна, а не сплошное свечение. Края мягкие.
    В игре: emissive fire_orange × маска × пульсация (docs/BIOMES.md, The Scorch)."""
    L = albedo @ _LUM
    local = _gblur_wrap(L, 40.0) - _gblur_wrap(L, 7.0)        # > 0 — темнее окрестности (пятна 5–15 см)
    thr = float(np.percentile(local, 95.5))
    top = float(np.percentile(local, 99.5))
    t = np.clip((local - thr) / max(top - thr, 1e-4), 0, 1)
    t = _gblur_wrap(t, 2.5)
    t = np.clip(t / max(float(t.max()), 1e-4), 0, 1)
    return t * t * (3 - 2 * t)


# id набора: (суффикс файла, функция от нормализованного albedo, описание для json)
MASKS = {
    "ground_ice_cracked": ("cracks", cracks_mask, "маска трещин (R=G=B), 1 = трещина"),
    "ground_ash": ("embers", embers_mask, "маска углей (R=G=B), 1 = тлеющий уголь: emissive fire_orange в игре"),
}


# --- превью -------------------------------------------------------------

def preview(cat):
    ids = [k for k, v in SETS.items() if v[0] == cat]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    tile = SIZE / style.load()["texel_density_px_per_m"][DENSITY[cat]]
    cols = 4
    objs = []
    for i, set_id in enumerate(ids):
        r, c = divmod(i, cols)
        # плитка 2×2 тайла, чтобы был виден шов
        bpy.ops.mesh.primitive_plane_add(size=tile * 2, location=(c * (tile * 2 + 0.5), -r * (tile * 2 + 0.5), 0))
        o = bpy.context.object
        for uv in o.data.uv_layers.active.data:
            uv.uv = (uv.uv[0] * 2, uv.uv[1] * 2)
        d = out_dir(set_id)
        o.data.materials.append(style.material(
            set_id, SETS[set_id][3],
            albedo=os.path.join(d, f"{set_id}_albedo.png"),
            normal=os.path.join(d, f"{set_id}_normal.png"),
            orm=os.path.join(d, f"{set_id}_orm.png")))
        objs.append(o)
    os.makedirs(os.path.join(ROOT, "previews"), exist_ok=True)
    for biome in PREVIEW_BIOMES:
        cam = style.preview_scene(biome, resolution=(1024, 1024))
        style.frame_objects(objs, cam, margin=0.9)
        bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", f"{cat}_{biome}.png")
        bpy.ops.render.render(write_still=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    only_preview = "--preview" in argv
    ids = [a for a in argv if a != "--preview"] or list(SETS)
    for set_id in ids:
        if not only_preview:
            build(set_id)
    for cat in sorted({SETS[i][0] for i in ids}):
        preview(cat)


main()
