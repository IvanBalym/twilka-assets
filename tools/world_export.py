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

Детерминированно: одинаковые текстуры дают одинаковый файл. Запускать после пересборки raw/ground.
"""
import json
import os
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


def main(argv):
    argv = argv[argv.index("--") + 1:] if "--" in argv else argv[1:]
    cmds = {"materials": cmd_materials}
    if not argv or argv[0] not in cmds:
        print(__doc__)
        return 2
    return cmds[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
