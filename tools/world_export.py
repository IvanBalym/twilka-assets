"""Описания наших ассетов для мира игры (twilka/world/*.jsonc) → export/world/.

  "$BLENDER" -b --python-exit-code 1 -P tools/world_export.py -- materials

materials  export/world/materials.jsonc — материалы земли игры на наших текстурах raw/ground/.
           Формат — как twilka/world/materials.jsonc (packages/world/src/library.ts):
             texture     — набор текстур, путь от корня ассетов без суффикса:
                           "<путь>_albedo.png", "_normal.png" (OpenGL), "_orm.png" (R AO, G rough, B height)
             tint        — множитель albedo в шейдере (sRGB hex; #ffffff — без изменений)
             procedural  — запасной вид (дальний LOD, превью карты): цвета сняты с нашего albedo × tint,
                           scale = 1 / tile_m (повторов на метр, как uScale в groundMaterials.ts)
             blend       — "height": на стыке материалов выше тот, у кого больше height (ORM.B)
             walk        — звук шагов; speedMult не задаём (это решение геймплея, не ассетов)
           13 материалов игры + 4 новых (snow, frost, ice, cobble).
catalog    export/world/catalog.jsonc — наши модели декора и построек, формат CatalogEntry игры:
             id = model = имя glb (raw/<кат>/<id>.glb), radius — коллизия при масштабе 1 (у деревьев —
             ствол с комлем: вершины не-листвы ниже 0.35 м, медиана;
             у живых елей не меньше 0.3 габарита кроны — лапы до земли; у камней и пропов — 0.75 габарита; у построек — круг
             равной площади), solid, scale, tags, color, align — по семействам (таблица FAMILIES);
             tris — LOD0, всё остальное снято с glb. Сверх формата игры: file, height, lod1 (треугольники
             LOD1, если есть). Утёсы — только v2 (cliff_wall/corner/…, docs/CLIFFS.md), старые
             cliff_module и rock_terrace_block не попадают.
ground     export/world/ground/<id>.png — albedo материалов земли для игры: 256², × tint, sRGB, тайлится
           (уменьшение 4×4 в linear). Игра кладёт их слоями в DataArrayTexture (groundMaterials.ts) вместо
           процедурных; 256² на тайл ≈ 64 px/м при tile_m 4 — плотность пикселей игровой камеры.
           Plus <id>_h.png: height (ORM.B) 256² grey for the terrain height-blend (preview_world_ground.py recipe).
decals     export/world/decal/<id>.png (albedo RGBA 256², alpha-weighted downscale, sRGB) + decals.jsonc;
           scorch/ooze also <id>_emissive.png (grey mask 256²) with colour and strength (DECAL_EMISSIVE)
           (id, size_m, mode cutout|blend, tint "vegetation" for leaves, file). Ground decals for the game:
           tar stains, cracks, roots, leaves, scorch, ooze. Puddles are data textures (water shader) — not here.
modeltex   export/world/modeltex/<id>.png + modeltex.jsonc — textures that model materials name in extras
           (`tiling`: raw/tex or raw/ground set on the model's UVs, UV in tiles; `triplanar`: raw/ground set
           projected in world space, 1 / tile_m repeats per metre). 256², sRGB, a *detail* map: linear albedo
           divided by its per-channel mean, × 0.5 (the game multiplies by 2). The material's baseColorFactor stays
           the average colour, as in the approved previews (Blender shows the flat base colour only).
sets       export/world/sets.jsonc — наборы декора на наших моделях: те же id, что в игре
             (spruce_wall … village_clutter, биомы игры на них ссылаются), и новые (таблица SETS).
             Проверяет, что все модели наборов есть в каталоге; печатает средние треугольники на посадку.

Детерминированно: одинаковые входы дают одинаковый файл. materials — после пересборки raw/ground,
catalog и sets — после любых изменений моделей.
"""
import glob
import json
import os
import struct
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "export", "world")

# id материала игры: (имя, приоритет, набор raw/ground, tint, узор запасного вида, шаги)
# Приоритеты 13 старых — как в игре; новые: лёд под всем (поверхность озера), иней тонкий (над травой,
# под землёй), брусчатка над дорогой, снег поверх природной земли, но под камнем и плитами.
MATERIALS = [
    ("grass_lush",  "Сочная трава",  10, "ground_grass_short",  "#ffffff", "grass",  "grass"),
    ("grass_dark",  "Тёмная трава",  12, "ground_grass_short",  "#d4e2d2", "grass",  "grass"),
    ("grass_dead",  "Мёртвая трава", 13, "ground_grass_dry",    "#ffffff", "grass",  "grass"),
    ("moss",        "Мох",           15, "ground_moss",         "#ffffff", "moss",   "moss"),
    ("leaves",      "Опавшая хвоя",  16, "ground_forest_floor", "#ffffff", "litter", "leaves"),
    ("dirt",        "Земля",         20, "ground_dirt_path",    "#ffffff", "dirt",   "dirt"),
    ("dirt_road",   "Дорога",        30, "ground_dirt_road",    "#ffffff", "road",   "dirt"),
    ("mud",         "Грязь",         25, "ground_mud_wet",      "#ffffff", "mud",    "mud"),
    ("sand",        "Песок",         22, "ground_sand_shore",   "#ffffff", "sand",   "sand"),
    ("gravel",      "Гравий",        35, "ground_gravel",       "#ffffff", "gravel", "gravel"),
    ("rock",        "Камень",        40, "rock_cliff_01",       "#ffffff", "rock",   "stone"),
    ("rock_dark",   "Тёмный камень", 42, "rock_cliff_01",       "#bdb8c4", "rock",   "stone"),
    ("crypt_tiles", "Плиты склепа",  50, "ground_crypt_tiles",  "#ffffff", "tiles",  "stone"),
    ("ice",         "Лёд",            5, "ground_ice_cracked",  "#ffffff", "rock",   "ice"),
    ("frost",       "Иней",          14, "ground_frost",        "#ffffff", "moss",   "snow"),
    ("snow",        "Снег",          38, "ground_snow",         "#ffffff", "sand",   "snow"),
    ("cobble",      "Брусчатка",     32, "ground_cobble",       "#ffffff", "tiles",  "stone"),
    ("ash",         "Пепел",         18, "ground_ash",          "#ffffff", "dirt",   "dirt"),
]

HEADER = """// Материалы земли на текстурах twilka-assets. СГЕНЕРИРОВАНО: tools/world_export.py -- materials
// (twilka-assets), руками не править — правки в таблицу MATERIALS скрипта.
// texture — путь от корня ассетов без суффикса: <texture>_albedo.png, _normal.png (OpenGL), _orm.png
//   (R = AO, G = roughness, B = height). tint — множитель albedo (sRGB hex). blend: "height" — на стыке
//   выше тот, у кого больше height. procedural — запасной вид (дальний LOD, превью), снят с albedo × tint;
//   scale = 1 / tile_m. priority: при смешивании материал с большим приоритетом ложится поверх.
"""


def read_albedo(path):
    """sRGB-значения albedo 0..1, (N, 3). В Blender — через bpy (numpy есть в его Python)."""
    import bpy
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = "Non-Color"   # сырые sRGB-коды, без перевода в linear
    px = np.empty(len(img.pixels), np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(-1, 4)[:, :3]


def _lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def _hex(c):
    return "#%02x%02x%02x" % tuple(int(round(float(v) * 255)) for v in np.clip(c, 0, 1))


def _unhex(h):
    return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float64)


def procedural_colors(rgb, tint):
    """base / accent / dark: средний цвет средних, светлых и тёмных по яркости пикселей (в linear), × tint."""
    lin = _lin(rgb.astype(np.float64)) * _lin(_unhex(tint))
    y = lin @ np.array([0.2126, 0.7152, 0.0722])
    q = np.percentile(y, [10, 30, 40, 60, 70, 90])
    pick = lambda a, b: _hex(_srgb(lin[(y >= a) & (y <= b)].mean(0)))  # noqa: E731
    return pick(q[2], q[3]), pick(q[4], q[5]), pick(q[0], q[1])


def cmd_materials():
    out = []
    for mid, name, prio, sid, tint, pattern, step in MATERIALS:
        d = os.path.join(ROOT, "raw", "ground", sid)
        meta = json.load(open(os.path.join(d, f"{sid}.json"), encoding="utf-8"))
        base, accent, dark = procedural_colors(read_albedo(os.path.join(d, f"{sid}_albedo.png")), tint)
        out.append({
            "id": mid, "name": name, "priority": prio,
            "procedural": {"base": base, "accent": accent, "dark": dark, "pattern": pattern,
                           "scale": round(1 / meta["tile_m"], 4)},
            "texture": f"ground/{sid}/{sid}", "tint": tint, "blend": "height",
            "walk": {"footstep": step},
        })
        print(f"{mid:12s} ← {sid:22s} tint {tint} base {base}")
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "materials.jsonc")
    with open(path, "w", encoding="utf-8") as f:
        f.write(HEADER + "[\n")
        f.write(",\n".join("  " + json.dumps(m, ensure_ascii=False) for m in out))
        f.write("\n]\n")
    print("→", os.path.relpath(path, ROOT), len(out), "материалов")
    return 0


GROUND_PX = 256


def cmd_ground():
    import bpy
    out_dir = os.path.join(OUT, "ground")
    os.makedirs(out_dir, exist_ok=True)
    for mid, _, _, sid, tint, _, _ in MATERIALS:
        src = os.path.join(ROOT, "raw", "ground", sid, f"{sid}_albedo.png")
        img = bpy.data.images.load(src, check_existing=False)
        img.colorspace_settings.name = "Non-Color"
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        lin = _lin(px.reshape(h, w, 4)[..., :3].astype(np.float64)) * _lin(_unhex(tint))
        k = w // GROUND_PX
        small = lin.reshape(GROUND_PX, k, GROUND_PX, k, 3).mean((1, 3))
        rgba = np.concatenate([_srgb(small), np.ones((GROUND_PX, GROUND_PX, 1))], -1).astype(np.float32)
        o = bpy.data.images.new("g_" + mid, GROUND_PX, GROUND_PX, alpha=False, float_buffer=False)
        o.colorspace_settings.name = "Non-Color"         # значения уже sRGB-коды
        o.pixels.foreach_set(rgba.ravel())
        o.filepath_raw = os.path.join(out_dir, mid + ".png")
        o.file_format = "PNG"
        o.save()
        bpy.data.images.remove(o)
        # height (ORM.B) for the terrain height-blend (preview_world_ground.py recipe), grey 256², linear
        hi = bpy.data.images.load(os.path.join(ROOT, "raw", "ground", sid, f"{sid}_orm.png"), check_existing=False)
        hi.colorspace_settings.name = "Non-Color"
        hw, hh = hi.size
        hpx = np.empty(hw * hh * 4, np.float32)
        hi.pixels.foreach_get(hpx)
        bpy.data.images.remove(hi)
        hk = hw // GROUND_PX
        hgt = hpx.reshape(hh, hw, 4)[..., 2:3].reshape(GROUND_PX, hk, GROUND_PX, hk, 1).mean((1, 3))
        o = bpy.data.images.new("h_" + mid, GROUND_PX, GROUND_PX, alpha=False, float_buffer=False)
        o.colorspace_settings.name = "Non-Color"
        o.pixels.foreach_set(np.concatenate([hgt, hgt, hgt, np.ones_like(hgt)], -1).astype(np.float32).ravel())
        o.filepath_raw = os.path.join(out_dir, mid + "_h.png")
        o.file_format = "PNG"
        o.save()
        bpy.data.images.remove(o)
        print(f"{mid:12s} ← {sid} {w}² → {GROUND_PX}²  height mean {float(hgt.mean()):.2f}")
    print("→", os.path.relpath(out_dir, ROOT), len(MATERIALS), "текстур")
    return 0


# --- каталог моделей -------------------------------------------------------

# префикс семейства (самый длинный совпавший): (теги, solid, scale, правило радиуса, цвет на превью, align)
# правило радиуса: trunk — ствол у земли; foot — 0.75 габарита; area — круг равной площади (постройки);
# reach — дальняя точка от pivot: стеновые модули на сетке, круги соседей перекрываются (без щелей в коллизии)
FAMILIES = {
    "veg_spruce":       (["tree", "conifer"], True, [0.9, 1.2], "trunk", "#1f4a22", "up"),
    "veg_spruce_dead":  (["tree", "conifer", "dead"], True, [0.9, 1.2], "trunk", "#5a4a3a", "up"),
    "veg_oak":          (["tree", "leafy"], True, [0.9, 1.15], "trunk", "#3f7d2a", "up"),
    "veg_tree_dead":    (["tree", "dead"], True, [0.9, 1.2], "trunk", "#6a5848", "up"),
    "veg_tree_charred": (["tree", "dead", "charred"], True, [0.9, 1.2], "trunk", "#2a2622", "up"),
    "veg_bush":         (["bush"], False, [0.85, 1.2], "foot", "#4d7a33", "up"),
    "veg_bush_flower":  (["bush", "flower"], False, [0.85, 1.15], "foot", "#8a7ab0", "up"),
    "veg_fern":         (["fern", "undergrowth"], False, [0.85, 1.2], "foot", "#3f6a30", "up"),
    "veg_grass_clump":  (["grass"], False, [0.8, 1.3], "foot", "#6a9a40", "up"),
    "veg_groundcover":  (["groundcover"], False, [0.8, 1.2], "foot", "#5a8a3a", "slope"),
    "veg_flower":       (["flower"], False, [0.85, 1.15], "foot", "#c0a0d0", "up"),
    "veg_mushroom":     (["mushroom", "undergrowth"], False, [0.8, 1.2], "foot", "#b07050", "up"),
    "veg_lilypad":      (["water", "lilypad"], False, [0.8, 1.2], "foot", "#3a7050", "up"),
    "veg_reeds":        (["shore", "reeds"], False, [0.85, 1.2], "foot", "#7a8a50", "up"),
    "veg_roots":        (["roots", "undergrowth"], False, [0.9, 1.15], "foot", "#5e4e40", "slope"),
    "veg_log":          (["log", "deadwood"], True, [0.9, 1.1], "foot", "#6a5040", "slope"),
    "veg_stump":        (["stump", "deadwood"], True, [0.9, 1.15], "foot", "#6a5040", "up"),
    "veg_branches":     (["branches", "deadwood"], False, [0.85, 1.2], "foot", "#5a4a3a", "slope"),
    "rock_boulder":     (["rock"], True, [0.8, 1.25], "foot", "#8a8780", "up"),
    "rock_pebbles":     (["rock", "pebbles"], False, [0.8, 1.2], "foot", "#9a968e", "slope"),
    "rock_shore":       (["rock", "shore"], True, [0.85, 1.2], "foot", "#7a7a74", "up"),
    "ice_chunk":        (["ice", "frost"], True, [0.85, 1.2], "foot", "#c8dce4", "up"),
    "snow_drift":       (["snow", "frost"], False, [0.85, 1.2], "foot", "#eef2f4", "slope"),
    "ruin_column":      (["ruin", "column"], True, [0.9, 1.1], "foot", "#9a96a0", "up"),
    "ruin_wall":        (["ruin", "wall"], True, [0.9, 1.1], "foot", "#8a8690", "up"),
    "ruin_rubble":      (["ruin", "rubble"], True, [0.85, 1.15], "foot", "#6a6670", "up"),
    "ruin_runestone":   (["ruin", "rune"], True, [0.9, 1.1], "foot", "#7aa0a8", "up"),
    "ruin_shrine":      (["ruin", "landmark"], True, [1, 1], "foot", "#6a7a5a", "up"),
    "ruin_altar":       (["ruin", "landmark", "interactive"], True, [1, 1], "foot", "#5ab0c0", "up"),
    "grave_stone":      (["grave", "crypt"], True, [0.9, 1.1], "foot", "#7a7880", "up"),
    "crypt_entrance":   (["crypt", "landmark", "interactive"], True, [1, 1], "area", "#4a4458", "up"),
    "prop":             (["village", "prop"], True, [0.95, 1.05], "foot", "#9a6a3b", "up"),
    "prop_banner":      (["village", "banner"], False, [1, 1], "foot", "#b03030", "up"),
    "prop_candles":     (["crypt", "light"], False, [0.9, 1.1], "foot", "#ffd060", "up"),
    "prop_torch":       (["village", "light"], False, [1, 1], "foot", "#ff9a40", "up"),
    "prop_lantern":     (["village", "light"], True, [1, 1], "foot", "#ffb060", "up"),
    "prop_campfire":    (["village", "light", "interactive"], True, [1, 1], "foot", "#ff7a30", "up"),
    "prop_chest":       (["interactive"], True, [1, 1], "foot", "#c9a45c", "up"),
    "prop_oil_rig":     (["ooze", "landmark"], True, [1, 1], "area", "#3a3542", "up"),
    # мотив смолы (props_tar.py, итерация 3б): трубы и рельсы — модули шага 3.5 м, ставить рецептом, не scatter
    "prop_pipe":        (["ooze", "pipe", "modular"], True, [1, 1], "area", "#3a3836", "up"),
    "prop_rail":        (["quarry", "rail", "modular"], False, [1, 1], "area", "#5a4a3a", "up"),
    "prop_derrick":     (["ooze", "landmark"], True, [1, 1], "area", "#3a3542", "up"),
    "prop_seep_pocket": (["ooze", "seep"], False, [0.85, 1.2], "foot", "#221f26", "up"),
    "prop_grave_lantern": (["crypt", "light"], True, [0.95, 1.05], "foot", "#ffb060", "up"),
    "prop_barrel_stack": (["village", "prop", "ooze"], True, [1, 1], "foot", "#9a6a3b", "up"),
    "prop_crane":       (["quarry", "landmark"], True, [1, 1], "area", "#7a5a40", "up"),
    "prop_minecart":    (["quarry", "prop"], True, [1, 1], "foot", "#6a5040", "up"),
    "prop_boat":        (["shore", "water"], True, [1, 1], "area", "#7a5a40", "up"),
    # ярус II (tier2.py, итерация 3б, шаг Б3)
    "prop_trophy_rack": (["camp", "prop"], True, [1, 1], "foot", "#d8ccb2", "up"),
    "prop_chalice":     (["ruin", "landmark", "interactive"], True, [1, 1], "foot", "#6a7a5a", "up"),
    "prop_husk_shell":  (["husk", "landmark"], True, [0.9, 1.15], "area", "#857a66", "up"),
    "prop_bell_spire":  (["ice", "landmark"], True, [1, 1], "area", "#8a8690", "up"),
    "bld":              (["building"], True, [1, 1], "area", "#b09070", "up"),
    "bld_fence":        (["building", "fence", "modular"], True, [1, 1], "reach", "#8a6a4a", "up"),
    "bld_palisade":     (["building", "palisade", "modular"], True, [1, 1], "reach", "#6a5040", "up"),
    "bld_castle_wall":  (["building", "castle", "modular"], True, [1, 1], "area", "#8a8690", "up"),
    "bld_dock":         (["building", "dock", "modular", "shore"], True, [1, 1], "area", "#7a5a40", "up"),
    "bld_bridge":       (["building", "bridge"], True, [1, 1], "area", "#8a8680", "up"),
    "bld_satyr_hollow": (["building", "satyr"], True, [1, 1], "area", "#5a7a3a", "up"),
    "bld_tent":         (["building", "camp"], True, [1, 1], "area", "#cbbf9f", "up"),
    "bld_chapel":       (["building", "chapel"], True, [1, 1], "area", "#8a8690", "up"),
    "bld_still_ruin":   (["ruin", "scorch", "landmark"], True, [1, 1], "area", "#5a3a2a", "up"),
    "water_waterfall":  (["water", "waterfall"], False, [1, 1], "area", "#5a8ab0", "up"),
    "cliff":            (["cliff", "modular"], True, [1, 1], "area", "#6a6670", "up"),
    "cave_entrance":    (["dungeon", "landmark", "interactive"], True, [1, 1], "area", "#2a2830", "up"),
    "cliff_scree":      (["cliff", "scree"], False, [1, 1], "foot", "#7a7770", "up"),
}
CATALOG_SKIP = ("cliff_module", "rock_terrace_block")       # устаревшие утёсы v1; v2 — docs/CLIFFS.md
CATALOG_CATS = ("veg", "rock", "ice", "snow", "ruin", "grave", "crypt", "prop", "bld", "water", "cliff", "cave")


def family(name):
    keys = sorted((k for k in FAMILIES if name == k or name.startswith(k + "_")), key=len, reverse=True)
    return FAMILIES[keys[0]] if keys else None


def read_glb(path):
    b = open(path, "rb").read()
    jlen = struct.unpack("<I", b[12:16])[0]
    j = json.loads(b[20:20 + jlen])
    off = 20 + jlen
    blen = struct.unpack("<I", b[off:off + 4])[0]
    return j, b[off + 8:off + 8 + blen]


def mesh_data(j, binc, mi, solid_only=False):
    """(вершины (N, 3) в Y-up, треугольников) меша mi. solid_only — без карточек листвы (alphaMode MASK
    или doubleSided: крона, лапы, трава), остаются ствол, сучья, корни."""
    pts, tris = [], 0
    for pr in j["meshes"][mi]["primitives"]:
        if solid_only and "material" in pr:
            m = j["materials"][pr["material"]]
            if m.get("alphaMode") == "MASK" or m.get("doubleSided"):
                continue
        a = j["accessors"][pr["attributes"]["POSITION"]]
        bv = j["bufferViews"][a["bufferView"]]
        o = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride", 12)
        raw = np.frombuffer(binc, dtype=np.uint8, count=stride * (a["count"] - 1) + 12, offset=o)
        v = np.lib.stride_tricks.as_strided(raw, shape=(a["count"], 12), strides=(stride, 1)).copy()
        pts.append(v.view(np.float32).reshape(-1, 3))
        cnt = j["accessors"][pr["indices"]]["count"] if "indices" in pr else a["count"]
        tris += cnt // 3
    return np.concatenate(pts).astype(np.float64), tris


def catalog_entry(path):
    name = os.path.splitext(os.path.basename(path))[0]
    fam = family(name)
    if fam is None:
        raise SystemExit(f"нет семейства для {name}: добавь в FAMILIES")
    tags, solid, scale, rule, color, align = fam
    j, binc = read_glb(path)
    nodes = {n.get("name"): n for n in j["nodes"] if "mesh" in n}
    lod0 = nodes.get(f"{name}_LOD0") or nodes.get(name) or next(iter(nodes.values()))
    lod1 = nodes.get(f"{name}_LOD1")
    v, tris = mesh_data(j, binc, lod0["mesh"])
    for n in nodes.values():                      # части без LOD (лопасти, вода) — в треугольники и габарит
        if n is not lod0 and n is not lod1 and not n.get("name", "").endswith("_LOD1"):
            pv, pt = mesh_data(j, binc, n["mesh"])
            v, tris = np.concatenate([v, pv]), tris + pt
    r_xz = np.hypot(v[:, 0], v[:, 2])
    if rule == "trunk":
        sv = mesh_data(j, binc, lod0["mesh"], solid_only=True)[0]
        low = np.hypot(sv[:, 0], sv[:, 2])[sv[:, 1] < 0.35]
        radius = max(0.15, float(np.percentile(low, 50)) if len(low) else 0.3)
        if "conifer" in tags and "dead" not in tags:        # лапы ели до земли: под них не пройти
            radius = max(radius, 0.3 * float(r_xz.max()))
    elif rule == "area":
        w, d = np.ptp(v[:, 0]), np.ptp(v[:, 2])
        radius = float(np.sqrt(w * d / np.pi))
    elif rule == "reach":
        radius = float(r_xz.max())
    else:
        radius = 0.75 * float(r_xz.max())
    e = {"id": name, "model": name, "radius": round(radius, 2), "solid": solid, "scale": scale,
         "tris": int(tris), "tags": tags, "color": color}
    if align != "up":
        e["align"] = align
    e["file"] = os.path.relpath(path, os.path.join(ROOT, "raw")).replace(os.sep, "/")
    e["height"] = round(float(v[:, 1].max()), 2)
    if lod1:
        e["lod1"] = mesh_data(j, binc, lod1["mesh"])[1]
    return e


CATALOG_HEADER = """// Каталог наших моделей (twilka-assets). СГЕНЕРИРОВАНО: tools/world_export.py -- catalog, руками не править:
// теги, solid, scale, align, цвет — таблица FAMILIES скрипта, остальное снято с glb.
// id = model = имя glb; file — путь от raw/; radius — коллизия при масштабе 1, м (у деревьев — ствол
// с комлем без кроны); tris — LOD0 при масштабе 1;
// height — высота, м; lod1 — треугольники LOD1 (у деревьев и построек). Модели в натуральную величину,
// поэтому scale около 1 (у KayKit было 0.5–3).
// <id>_far — та же модель сразу в LOD1 (model "<id>__lod1", узел prop_<id>__lod1 в env/*.glb): для глубины
// леса и задних рядов стены (наборы spruce_deep, spruce_wall_far); tris = LOD1.
"""


def jsonc_list(header, rows):
    return header + "[\n" + ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n"


FAR = ("veg_spruce_S_01", "veg_spruce_M_01", "veg_spruce_L_01", "veg_spruce_XL_01")     # модели с вариантом <id>_far (сразу LOD1)


def load_catalog():
    cat = []
    for c in CATALOG_CATS:
        for p in sorted(glob.glob(os.path.join(ROOT, "raw", c, "*.glb"))):
            if not os.path.basename(p).startswith(CATALOG_SKIP):
                cat.append(catalog_entry(p))
    for e in list(cat):
        if e["id"] in FAR:
            f = dict(e, id=e["id"] + "_far", model=e["id"] + "__lod1", tris=e["lod1"])
            f.pop("lod1")
            cat.append(f)
    return cat


def cmd_catalog():
    cat = load_catalog()
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "catalog.jsonc")
    open(out, "w", encoding="utf-8").write(jsonc_list(CATALOG_HEADER, cat))
    for e in cat:
        print(f"  {e['id']:<30} r={e['radius']:<5} h={e['height']:<5} tris={e['tris']:<5} {','.join(e['tags'])}")
    print(f"{out}: {len(cat)} моделей")
    return 0


# --- наборы декора ---------------------------------------------------------

# id: (spacing м, [(модель, вес[, scale])], описание). Первые 11 id — как в twilka/world/sets.jsonc
# (биомы игры ссылаются на них); spacing подогнан под натуральный размер наших моделей.
SETS = {
    "spruce_wall":   (2.2, [("veg_spruce_M_01", 3), ("veg_spruce_L_01", 2), ("veg_spruce_S_01", 1)],
                      "плотная стена ельника вдоль троп"),
    "spruce_wall_far": (2.2, [("veg_spruce_M_01_far", 3), ("veg_spruce_L_01_far", 2), ("veg_spruce_S_01_far", 1)],
                        "задние ряды стены ельника (дальше 5 м от тропы) сразу в LOD1"),
    "spruce_deep":   (2.9, [("veg_spruce_L_01_far", 2), ("veg_spruce_XL_01_far", 1)],
                      "глубина леса: крупные ели сразу в LOD1 (дальше 12 м от тропы игрок не ходит)"),
    "leafy_trees":   (4.2, [("veg_oak_M_01", 2), ("veg_oak_L_01", 1), ("veg_oak_L_02", 1), ("veg_oak_S_01", 2)],
                      "дубы луга и опушки"),
    "dead_trees":    (4.0, [("veg_tree_dead_M_01", 2), ("veg_tree_dead_L_01", 1), ("veg_spruce_dead_M_01", 1),
                            ("veg_spruce_dead_L_01", 1)], "сухостой проклятого леса"),
    "path_bushes":   (3.0, [("veg_bush_S_01", 2), ("veg_bush_M_01", 2), ("veg_bush_M_02", 1), ("veg_bush_L_01", 1)],
                      "кусты у троп"),
    "flower_bushes": (4.0, [("veg_bush_flower_01", 1), ("veg_bush_flower_02", 1)], "цветущие кусты луга"),
    "grass_tufts":   (1.6, [("veg_grass_clump_01", 3), ("veg_grass_clump_02", 2), ("veg_grass_clump_03", 1)],
                      "пучки травы"),
    "rocks":         (5.0, [("rock_boulder_S_01", 2), ("rock_boulder_S_02", 2),
                            ("rock_boulder_M_01", 2), ("rock_boulder_M_02", 1), ("rock_boulder_L_01", 1),
                            ("rock_pebbles_01", 1)], "валуны"),
    "cliff_edge_rocks": (2.5, [("rock_boulder_M_01", 2), ("rock_boulder_M_02", 2), ("rock_boulder_L_02", 1),
                               ("rock_pebbles_02", 1)], "камни у подножия утёсов"),
    "crypt_ruins":   (6.0, [("ruin_rubble_01", 2), ("ruin_rubble_02", 2), ("ruin_column_03", 1),
                            ("ruin_column_04", 1), ("ruin_wall_03", 1), ("rock_boulder_M_02", 2)],
                      "обломки у склепа"),
    "village_clutter": (5.0, [("prop_barrel_01", 2), ("prop_barrel_02", 2), ("prop_crate_01", 1),
                              ("prop_crate_02", 1), ("prop_sack_01", 1)], "бочки, ящики, мешки"),
    # новые наборы (итерация 3)
    "forest_floor":  (2.4, [("veg_fern_S_01", 3), ("veg_fern_M_01", 2), ("veg_fern_L_01", 1), ("veg_branches_01", 1),
                            ("veg_branches_02", 1), ("veg_mushroom_01", 1), ("veg_stump_S_01", 1)],
                      "подлесок ельника: папоротник, сучья, грибы"),
    "deadwood":      (6.0, [("veg_log_M_01", 2), ("veg_log_L_01", 1), ("veg_stump_M_01", 2), ("veg_roots_01", 1),
                            ("veg_roots_02", 1)], "валежник: брёвна, пни, корни"),
    "cursed_undergrowth": (2.6, [("veg_grass_clump_03", 3), ("veg_branches_03", 2), ("veg_roots_03", 1),
                                 ("veg_mushroom_02", 1)], "сухая трава и корни проклятого леса"),
    "meadow_flowers": (1.4, [("veg_flower_01", 2), ("veg_flower_02", 2), ("veg_flower_03", 1), ("veg_flower_04", 2),
                             ("veg_flower_05", 2), ("veg_groundcover_01", 3)], "цветы луга"),
    "glade_glow":    (2.0, [("veg_flower_06", 3), ("veg_groundcover_02", 2), ("veg_fern_S_01", 1)],
                      "светящиеся цветы поляны (enchanted_glade)"),
    "shore_reeds":   (1.8, [("veg_reeds_M_01", 2), ("veg_reeds_L_01", 1)], "камыш у воды"),
    "shore_rocks":   (3.5, [("rock_shore_S_01", 2), ("rock_shore_M_01", 2), ("rock_shore_L_01", 1),
                            ("rock_pebbles_03", 1)], "камни у кромки воды"),
    "lilypads":      (2.2, [("veg_lilypad_01", 1), ("veg_lilypad_02", 1)], "кувшинки на воде"),
    "graveyard":     (3.0, [("grave_stone_01", 2), ("grave_stone_02", 2), ("grave_stone_03", 1),
                            ("grave_stone_04", 1), ("prop_candles_01", 1)], "надгробия"),
    "ancient_ruins": (7.0, [("ruin_column_01", 1), ("ruin_column_02", 1), ("ruin_wall_01", 1), ("ruin_wall_02", 1),
                            ("ruin_runestone_01", 1), ("ruin_runestone_02", 1), ("ruin_runestone_03", 1),
                            ("ruin_rubble_01", 1)], "древние руины в лесу"),
    # мотив смолы (итерация 3б, шаг Б2)
    "oil_field":     (9.0, [("prop_derrick_01", 1), ("prop_oil_rig_02", 1), ("prop_oil_rig_03", 1),
                            ("prop_barrel_stack_01", 2), ("prop_seep_pocket_S_01", 2), ("prop_pipe_support_01", 1)],
                      "промысел: вышки, качалка, хранилище, штабели бочек, смоляные лужи (Tarwell, Shelves)"),
    "tar_seeps":     (7.0, [("prop_seep_pocket_S_01", 3), ("prop_seep_pocket_L_01", 1), ("veg_roots_03", 1),
                            ("veg_branches_03", 1)], "смоляные карманы в лесу и на болоте (Pitchwood, Sumpmire)"),
    "derrick_ruins": (10.0, [("prop_derrick_broken_01", 2), ("prop_oil_rig_02", 1), ("prop_seep_pocket_S_01", 2),
                             ("ruin_rubble_01", 1)], "брошенные скважины: сломанные вышки, качалки, лужи (Pitchwood, Scorch)"),
    "quarry_works":  (6.0, [("prop_minecart_01", 1), ("prop_barrel_stack_01", 1), ("prop_barrel_02", 2),
                            ("prop_crate_02", 2), ("prop_crane_01", 1), ("rock_boulder_M_01", 1)],
                      "работы в карьере: вагонетки, бочки, ящики, кран (The Shelves, Mothercut)"),
    "lantern_graves": (2.2, [("grave_stone_01", 2), ("grave_stone_02", 2), ("grave_stone_03", 1),
                             ("prop_grave_lantern_01", 2)], "ряды надгробий с фонарями (Lantern Hill)"),
    # ярус II (итерация 3б, шаг Б3)
    "charred_forest": (4.5, [("veg_tree_charred_M_01", 3), ("veg_tree_charred_L_01", 2), ("veg_spruce_dead_M_01", 1),
                             ("veg_log_M_01", 1), ("veg_stump_M_01", 1)],
                       "гарь: обугленные стволы, сухостой, валежник (The Scorch)"),
    "shellyard":     (9.0, [("prop_husk_shell_01", 1), ("prop_husk_shell_02", 2), ("rock_boulder_M_01", 1),
                            ("snow_drift_M_01", 1)], "кладбище пустых панцирей Husks (Rimewater, Pitch Lake)"),
    "hunter_camp":   (5.0, [("bld_tent_01", 1), ("bld_tent_02", 1), ("prop_trophy_rack_01", 1), ("prop_crate_01", 1),
                            ("prop_sack_01", 1), ("prop_campfire_01", 1)],
                      "лагерь охотников Tallymen: палатки, стойка трофеев, костёр (Hornwood, Mothercut)"),
    "frost_scatter": (4.0, [("ice_chunk_S_01", 2), ("ice_chunk_M_01", 1), ("snow_drift_M_01", 2),
                            ("snow_drift_L_01", 1), ("veg_grass_clump_04", 3)], "иней, сугробы, лёд (forest_autumn)"),
}

SETS_HEADER = """// Наборы декора на наших моделях (twilka-assets). СГЕНЕРИРОВАНО: tools/world_export.py -- sets, руками не править.
// spacing — шаг сетки кандидатов, м; items — модели каталога с весами (scale — переопределение диапазона).
// Первые id — те же, что в twilka/world/sets.jsonc: биомы игры ссылаются на них без правок.
// note и tris (средние треугольники LOD0 на одну посадку) — справочно, игра их не читает.
"""


def cmd_sets():
    cat = {e["id"]: e for e in load_catalog()}
    rows, bad = [], []
    for sid, (spacing, items, note) in SETS.items():
        out = []
        for it in items:
            m, w = it[0], it[1]
            if w <= 0:
                continue
            if m not in cat:
                bad.append(f"{sid}: нет модели {m}")
                continue
            d = {"model": m, "weight": w}
            if len(it) > 2:
                d["scale"] = it[2]
            out.append(d)
        wsum = sum(d["weight"] for d in out) or 1
        tris = round(sum(cat[d["model"]]["tris"] * d["weight"] for d in out if d["model"] in cat) / wsum)
        rows.append({"id": sid, "spacing": spacing, "items": out, "note": note, "tris": tris})
        print(f"  {sid:<20} spacing={spacing:<4} моделей={len(out):<2} ~{tris} tris/посадка  {note}")
    if bad:
        print("\n".join(bad))
        return 1
    out = os.path.join(OUT, "sets.jsonc")
    open(out, "w", encoding="utf-8").write(jsonc_list(SETS_HEADER, rows))
    print(f"{out}: {len(rows)} наборов")
    return 0


# --- декали на земле -------------------------------------------------------

DECAL_PX = 256
# семейство: (mode, tint); размер берётся из raw/decal/decals.json
DECALS = {
    "decal_tar_stain": ("blend", None),
    "decal_cracks": ("blend", None),
    "decal_roots": ("cutout", None),
    "decal_leaves_scatter": ("cutout", "vegetation"),
    "decal_scorch": ("blend", None),
    "decal_blood_ooze": ("blend", None),
}

# emissive (raw/decal/<id>_emissive.png, a grey mask): palette key from style.json → emissive.palette (core colour)
# and strength (decals.json). Scorch in the world is a static smouldering spot, so weaker than in fx_fireball.
DECAL_EMISSIVE = {
    "decal_scorch_01": ("fire_orange", 0.6),
    "decal_blood_ooze_01": ("ooze_violet", 1.5),
    "decal_blood_ooze_02": ("ooze_violet", 3.0),
}

DECALS_HEADER = """// Декали на земле (twilka-assets). СГЕНЕРИРОВАНО: tools/world_export.py -- decals, руками не править.
// size_m — размер при scale 1, м; mode — cutout (порог альфы 0.5) или blend; tint "vegetation" — × оттенок
// растительности биома; file — от assets/ (build_assets.py --env копирует export/world/decal → assets/decal).
// emissive {file, color (sRGB hex, palette core), strength}: grey mask × color × strength, added to the decal.
"""


def style_json():
    return json.load(open(os.path.join(ROOT, "style", "style.json"), encoding="utf-8"))


def cmd_decals():
    import bpy
    spec = json.load(open(os.path.join(ROOT, "raw", "decal", "decals.json"), encoding="utf-8"))
    out_dir = os.path.join(OUT, "decal")
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for fam, (mode, tint) in DECALS.items():
        size = spec[fam]["size_m"]
        for src in sorted(glob.glob(os.path.join(ROOT, "raw", "decal", f"{fam}_[0-9][0-9]_albedo.png"))):
            did = os.path.basename(src)[: -len("_albedo.png")]
            img = bpy.data.images.load(src, check_existing=False)
            img.colorspace_settings.name = "Non-Color"
            w, h = img.size
            px = np.empty(w * h * 4, np.float32)
            img.pixels.foreach_get(px)
            bpy.data.images.remove(img)
            a = px.reshape(h, w, 4).astype(np.float64)
            lin = _lin(a[..., :3])
            k = w // DECAL_PX
            al = a[..., 3:4]
            sum_a = al.reshape(DECAL_PX, k, DECAL_PX, k, 1).sum((1, 3))
            # цвет — среднее с весом альфы (края не темнеют), альфа — среднее
            col = (lin * al).reshape(DECAL_PX, k, DECAL_PX, k, 3).sum((1, 3)) / np.maximum(sum_a, 1e-6)
            alpha = sum_a / (k * k)
            rgba = np.concatenate([_srgb(col), alpha], -1).astype(np.float32)
            o = bpy.data.images.new("d_" + did, DECAL_PX, DECAL_PX, alpha=True, float_buffer=False)
            o.colorspace_settings.name = "Non-Color"
            o.alpha_mode = "STRAIGHT"
            o.pixels.foreach_set(rgba.ravel())
            o.filepath_raw = os.path.join(out_dir, did + ".png")
            o.file_format = "PNG"
            o.save()
            bpy.data.images.remove(o)
            row = {"id": did, "size_m": size, "mode": mode, **({"tint": tint} if tint else {}), "file": f"decal/{did}.png"}
            if did in DECAL_EMISSIVE:
                key, strength = DECAL_EMISSIVE[did]
                em = bpy.data.images.load(src.replace("_albedo.png", "_emissive.png"), check_existing=False)
                em.colorspace_settings.name = "Non-Color"
                ew, eh = em.size
                epx = np.empty(ew * eh * 4, np.float32)
                em.pixels.foreach_get(epx)
                bpy.data.images.remove(em)
                ek = ew // DECAL_PX
                g = epx.reshape(eh, ew, 4)[..., :1].reshape(DECAL_PX, ek, DECAL_PX, ek, 1).mean((1, 3))
                rgba = np.concatenate([g, g, g, np.ones_like(g)], -1).astype(np.float32)
                o = bpy.data.images.new("e_" + did, DECAL_PX, DECAL_PX, alpha=False, float_buffer=False)
                o.colorspace_settings.name = "Non-Color"
                o.pixels.foreach_set(rgba.ravel())
                o.filepath_raw = os.path.join(out_dir, did + "_emissive.png")
                o.file_format = "PNG"
                o.save()
                bpy.data.images.remove(o)
                color = style_json()["emissive"]["palette"][key]["core"]
                row["emissive"] = {"file": f"decal/{did}_emissive.png", "color": color, "strength": strength}
            rows.append(row)
            print(f"{did:26s} {w}² → {DECAL_PX}²  {mode}")
    out = os.path.join(OUT, "decals.jsonc")
    open(out, "w", encoding="utf-8").write(jsonc_list(DECALS_HEADER, rows))
    print(f"{out}: {len(rows)} декалей")
    return 0


def cmd_modeltex():
    import bpy
    used = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "raw", "**", "*.glb"), recursive=True)):
        j, _ = read_glb(f)
        for m in j.get("materials", []):
            e = m.get("extras", {})
            if "tiling" in e:
                used.setdefault(e["tiling"], set()).add("uv")
            if "triplanar" in e:
                used.setdefault("ground/" + e["triplanar"], set()).add("triplanar")
    out_dir = os.path.join(OUT, "modeltex")
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for rel, modes in sorted(used.items()):
        tid = os.path.basename(rel)
        meta = json.load(open(os.path.join(ROOT, "raw", rel, tid + ".json"), encoding="utf-8"))
        img = bpy.data.images.load(os.path.join(ROOT, "raw", rel, tid + "_albedo.png"), check_existing=False)
        img.colorspace_settings.name = "Non-Color"
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        lin = _lin(px.reshape(h, w, 4)[..., :3].astype(np.float64))
        k = w // MODELTEX_PX
        small = lin.reshape(MODELTEX_PX, k, MODELTEX_PX, k, 3).mean((1, 3))
        detail = np.clip(small / np.maximum(small.mean((0, 1)), 1e-4) * 0.5, 0, 1)
        rgba = np.concatenate([_srgb(detail), np.ones((MODELTEX_PX, MODELTEX_PX, 1))], -1).astype(np.float32)
        o = bpy.data.images.new("m_" + tid, MODELTEX_PX, MODELTEX_PX, alpha=False, float_buffer=False)
        o.colorspace_settings.name = "Non-Color"
        o.pixels.foreach_set(rgba.ravel())
        o.filepath_raw = os.path.join(out_dir, tid + ".png")
        o.file_format = "PNG"
        o.save()
        bpy.data.images.remove(o)
        rows.append({"id": tid, "tile_m": meta["tile_m"], "modes": sorted(modes), "file": f"modeltex/{tid}.png"})
        print(f"{tid:20s} {w}² → {MODELTEX_PX}²  {'/'.join(sorted(modes))}  tile {meta['tile_m']} m")
    out = os.path.join(OUT, "modeltex.jsonc")
    open(out, "w", encoding="utf-8").write(jsonc_list(MODELTEX_HEADER, rows))
    print(f"{out}: {len(rows)} textures")
    return 0


MODELTEX_PX = 256
MODELTEX_HEADER = """// Model textures (twilka-assets tools/world_export.py -- modeltex). Detail maps: mean 0.5 per channel, the shader
// multiplies albedo by 2 × texel over baseColorFactor. Material extras: tiling "<dir>/<id>" → UV (in tiles),
// triplanar "<id>" → world-space projection with 1 / tile_m repeats per metre.
"""


def main(argv):
    argv = argv[argv.index("--") + 1:] if "--" in argv else argv[1:]
    cmds = {"materials": cmd_materials, "catalog": cmd_catalog, "sets": cmd_sets, "ground": cmd_ground, "decals": cmd_decals, "modeltex": cmd_modeltex}
    if not argv or argv[0] not in cmds:
        print(__doc__)
        return 2
    return cmds[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
