"""Превью земли биомов игры на наших материалах (export/world/materials.jsonc).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_world_ground.py [-- биом ...]

Кусок 24×24 м на биом: доли материалов из twilka/world/biomes.jsonc (с наследованием) пятнами по шуму,
дорога через кусок, у тропы земля (nearPath), у деревни площадь из брусчатки, у берега песок.
Смешивание — как должно быть в шейдере террейна игры (рецепт ниже), здесь посчитано в numpy и
запечено в текстуры плоскости, свет и LUT-настроение — биома (style.preview_scene).

Рецепт смешивания (для шейдера игры):
  1. веса сплата w_i (сумма 1), высота h_i = ORM.B материала в точке;
  2. a_i = w_i + HB · h_i;  m = max(a_i);  w'_i = max(a_i − m + DEPTH, 0);  w' /= Σ w'
     (HB = 0.6, DEPTH = 0.25: камни и комья «торчат» из соседнего материала, а не просвечивают);
  3. albedo = Σ w'_i · albedo_i · tint_i (в linear), normal = normalize(Σ w'_i · n_i), ORM = Σ w'_i · ORM_i.
Выход: previews/world_ground_<биом>.png и общий лист previews/world_ground.png.
Запечённые текстуры — cache/world_ground/ (в git не идут).
"""
import json
import os
import sys

import bpy
import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import img  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
CACHE = os.path.join(ROOT, "cache", "world_ground")
SIZE_M, PPM = 24, 64                  # кусок 24 м, 64 px/м (в 4 раза реже тексел-плотности земли)
N = SIZE_M * PPM
HB, DEPTH = 0.6, 0.25

# Земля биомов игры — из twilka/world/biomes.jsonc (2026-12-19), наследование уже раскрыто.
# weights — доли пятнами; near_path — (материал, ширина полосы у дороги, м); path — материал дороги.
BIOMES = {
    "village":        {"weights": {"grass_lush": 100, "dirt": 24}, "path": "dirt_road", "square": "cobble"},
    "meadow":         {"weights": {"grass_lush": 100, "dirt": 6}, "path": "dirt_road"},
    "forest":         {"weights": {"grass_dark": 55, "moss": 25, "leaves": 20},
                       "path": "dirt_road", "near_path": ("dirt", 1.2)},
    "cursed_forest":  {"weights": {"grass_dark": 55, "moss": 25, "leaves": 20, "grass_dead": 25, "mud": 10},
                       "path": "dirt_road", "near_path": ("dirt", 1.2)},
    "lakeside":       {"weights": {"grass_dark": 55, "moss": 55, "leaves": 20},
                       "path": "dirt", "near_path": ("dirt", 1.2), "shore": ("sand", 3.0)},
    "crypt_approach": {"weights": {"grass_dark": 55, "moss": 25, "leaves": 20, "grass_dead": 55, "mud": 10,
                                   "gravel": 30, "rock_dark": 15},
                       "path": "dirt_road", "near_path": ("dirt", 1.2)},
}


def load_materials():
    path = os.path.join(ROOT, "export", "world", "materials.jsonc")
    text = "\n".join(l for l in open(path, encoding="utf-8") if not l.lstrip().startswith("//"))
    return {m["id"]: m for m in json.loads(text)}


def read_raw(path):
    """Сырые значения PNG (без перевода цветов), (H, W, 3)."""
    im = bpy.data.images.load(path, check_existing=False)
    im.colorspace_settings.name = "Non-Color"
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    bpy.data.images.remove(im)
    return px.reshape(h, w, 4)[..., :3]


def _lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def tiled(a, tile_m):
    """Текстура тайла → кусок N×N при PPM (усреднение блоками, затем повтор)."""
    t = int(round(tile_m * PPM))
    k = a.shape[0] // t
    a = a[:t * k, :t * k].reshape(t, k, t, k, a.shape[2]).mean((1, 3))
    reps = -(-N // t)
    return np.tile(a, (reps, reps, 1))[:N, :N]


_layer_cache = {}


def layer(m):
    """(albedo linear × tint, normal −1..1, orm) материала на весь кусок."""
    if m["id"] in _layer_cache:
        return _layer_cache[m["id"]]
    base = os.path.join(ROOT, "raw", m["texture"])
    tile_m = 1.0 / m["procedural"]["scale"]
    tint = _lin(np.array([int(m["tint"][i:i + 2], 16) / 255 for i in (1, 3, 5)]))
    alb = tiled(_lin(read_raw(base + "_albedo.png")), tile_m) * tint
    nrm = tiled(read_raw(base + "_normal.png") * 2 - 1, tile_m)
    orm = tiled(read_raw(base + "_orm.png"), tile_m)
    _layer_cache[m["id"]] = (alb, nrm, orm)
    return _layer_cache[m["id"]]


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def weights(biome, mats):
    """{материал: вес (N, N)} до смешивания по высоте."""
    B = BIOMES[biome]
    ys, xs = (np.mgrid[0:N, 0:N] + 0.5) / PPM          # метры, строка 0 — низ картинки
    jitter = (img.fbm(N, beta=2.5, kmin=4, seed=11) - 0.5) * 1.2
    # дорога: синусоида поперёк куска; d — расстояние до осевой, м
    cz = SIZE_M * 0.5 + 3.0 * np.sin(xs / SIZE_M * 2 * np.pi * 0.8)
    d = np.abs(ys - cz) / np.sqrt(1 + (3.0 * 2 * np.pi * 0.8 / SIZE_M * np.cos(xs / SIZE_M * 2 * np.pi * 0.8)) ** 2)
    d = d + jitter
    W = {}
    for i, (mid, share) in enumerate(B["weights"].items()):
        n = img.fbm(N, beta=3.2, kmin=1.5, seed=100 + i)
        W[mid] = share * np.exp(7.0 * (n - 0.5))
    tot = sum(W.values())
    W = {k: v / tot for k, v in W.items()}

    def overlay(mid, mask):
        for k in W:
            W[k] = W[k] * (1 - mask)
        W[mid] = W.get(mid, 0) + mask

    half = 2.0 if B["path"] == "dirt" else 2.6       # тропа 4 м, дорога ~5 м
    if "near_path" in B:
        mid, wd = B["near_path"]
        overlay(mid, 1 - smooth(half + wd - 0.5, half + wd + 0.5, d))
    if "shore" in B:
        mid, wd = B["shore"]
        shore = ys - (4.0 + 1.5 * np.sin(xs * 0.4))      # берег у нижнего края куска
        overlay(mid, 1 - smooth(wd - 0.6, wd + 0.6, shore + jitter))
    overlay(B["path"], 1 - smooth(half - 0.4, half + 0.4, d))
    if "square" in B:
        r = np.hypot(xs - SIZE_M * 0.7, ys - SIZE_M * 0.78) + jitter * 0.5
        overlay(B["square"], 1 - smooth(4.6, 5.0, r))
    return W


def compose(biome, mats):
    W = weights(biome, mats)
    ids = list(W)
    L = [layer(mats[i]) for i in ids]
    a = np.stack([W[i] + HB * L[k][2][..., 2] for k, i in enumerate(ids)])
    w = np.maximum(a - a.max(0, keepdims=True) + DEPTH, 0)
    w /= w.sum(0, keepdims=True)
    alb = sum(w[k][..., None] * L[k][0] for k in range(len(ids)))
    nrm = sum(w[k][..., None] * L[k][1] for k in range(len(ids)))
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True) + 1e-6
    orm = sum(w[k][..., None] * L[k][2] for k in range(len(ids)))
    share = {i: round(float(w[k].mean()), 3) for k, i in enumerate(ids)}
    return _srgb(alb), nrm * 0.5 + 0.5, orm, share


def render(biome, mats):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    alb, nrm, orm, share = compose(biome, mats)
    os.makedirs(CACHE, exist_ok=True)
    paths = {}
    for key, arr in (("albedo", alb), ("normal", nrm), ("orm", orm)):
        p = os.path.join(CACHE, f"{biome}_{key}.png")
        img.write_png(p, arr, srgb=False, alpha=False)    # значения уже в нужной кодировке
        paths[key] = p
    bpy.ops.mesh.primitive_plane_add(size=SIZE_M)
    plane = bpy.context.object
    plane.data.materials.append(style.material("world_ground_" + biome, "dirt", albedo=paths["albedo"],
                                               normal=paths["normal"], orm=paths["orm"]))
    cam = style.preview_scene(biome, resolution=(1024, 1024))
    style.frame_objects([plane], cam, margin=1.0)
    out = os.path.join(ROOT, "previews", f"world_ground_{biome}.png")
    bpy.context.scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("world_ground", biome, "доли:", share, f"материалов: {len(share)}")
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    mats = load_materials()
    biomes = argv or list(BIOMES)
    outs = [render(b, mats) for b in biomes]
    if not argv:
        frames = [img.read_png(p)[::2, ::2] for p in outs]
        img.write_png(os.path.join(ROOT, "previews", "world_ground.png"), img.atlas(frames, 3), srgb=False)


main()
