"""Сцены-превью наборов декора: биомы игры на наших моделях (export/world/catalog.jsonc, sets.jsonc).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_world_decor.py [-- биом ...]

Тот же кусок 24×24 м, что у preview_world_ground.py (земля берётся из его кэша cache/world_ground/ —
сначала запусти его), та же дорога-синусоида. Декор — слои doodads биома из twilka/world/biomes.jsonc
(наследование раскрыто, таблица LAYERS ниже): узлы сетки с шагом spacing набора, сдвиг внутри ячейки,
посадка с вероятностью density, условия where — по расстоянию до края дороги (nearPath / awayFromPath)
и до воды (nearWater). Слои с пометкой «+» — предложение наших новых наборов для шага 7 (в игре их пока нет).
Модели — LOD0, поворот и масштаб случайные из диапазона набора/каталога, seed фиксирован.

Выход: previews/world_decor_<биом>.png, общий лист previews/world_decor.png; печатает треугольники
на кусок и в пересчёте на чанк игры 32×32 м (лимит 250 тыс.).
"""
import json
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(__file__)
sys.path.append(os.path.join(HERE, "lib"))
sys.path.append(HERE)
import img  # noqa: E402
import style  # noqa: E402
import preview_category as pc  # noqa: E402

ROOT = style._ROOT
CACHE = os.path.join(ROOT, "cache", "world_ground")
SIZE_M = 24
CHUNK = 32

# Слои декора биомов игры (twilka/world/biomes.jsonc, 2026-12-19, наследование раскрыто; nearCliff в куске
# без утёсов не встречается — не перечислен). where: ("near", a, b) — край дороги в [a, b] м,
# ("away", a[, b]) — дальше a (и ближе b), ("water", d) — ближе d м к воде. Четвёртый элемент True — «+».
LAYERS = {
    "meadow": [("rocks", 0.05, None), ("leafy_trees", 0.12, None),
               ("flower_bushes", 0.3, ("near", 0.5, 6)), ("grass_tufts", 0.45, ("near", -1.5, 40)),
               ("meadow_flowers", 0.35, ("near", 1.0, 40), True)],
    "village": [("grass_tufts", 0.25, ("near", 0, 30)), ("flower_bushes", 0.15, ("near", 2, 30)),
                ("village_clutter", 0.25, ("near", 0.5, 2.5), True), ("meadow_flowers", 0.15, ("near", 1.5, 30), True)],
    "forest": [("rocks", 0.05, None), ("spruce_wall", 0.92, ("away", 1.2, 12)), ("spruce_deep", 0.9, ("away", 12)),
               ("path_bushes", 0.35, ("near", 0.4, 2.8)), ("rocks", 0.18, ("near", 0.6, 3)),
               ("grass_tufts", 0.5, ("near", -1.5, 3)), ("forest_floor", 0.5, ("near", 0.3, 4), True)],
    "cursed_forest": [("rocks", 0.05, None), ("spruce_wall", 0.92, ("away", 1.2, 12)),
                      ("spruce_deep", 0.9, ("away", 12)), ("path_bushes", 0.35, ("near", 0.4, 2.8)),
                      ("rocks", 0.18, ("near", 0.6, 3)), ("grass_tufts", 0.5, ("near", -1.5, 3)),
                      ("dead_trees", 0.22, ("away", 1.5)), ("cursed_undergrowth", 0.4, ("near", 0.3, 4), True),
                      ("deadwood", 0.3, ("near", 0.8, 5), True)],
    "crypt_approach": [("dead_trees", 0.45, ("away", 1.5)), ("spruce_wall", 0.35, ("away", 4)),
                       ("crypt_ruins", 0.18, ("near", 0.8, 7)), ("grass_tufts", 0.25, ("near", -1, 4)),
                       ("graveyard", 0.3, ("near", 0.8, 4), True), ("cursed_undergrowth", 0.3, ("near", 0.3, 5), True)],
    "lakeside": [("leafy_trees", 0.25, ("away", 1.5)), ("spruce_wall", 0.5, ("away", 6)),
                 ("path_bushes", 0.4, ("water", 4)), ("rocks", 0.2, ("water", 3)), ("grass_tufts", 0.4, None),
                 ("shore_reeds", 0.5, ("water", 1.5), True), ("shore_rocks", 0.3, ("water", 2.0), True)],
}


def jsonc(path):
    text = "\n".join(l for l in open(path, encoding="utf-8") if not l.lstrip().startswith("//"))
    return {e["id"]: e for e in json.loads(text)}


def road_dist(x, y, half):
    """Расстояние от края дороги, м (отрицательное — на дороге). Как в preview_world_ground.weights."""
    k = 2 * math.pi * 0.8 / SIZE_M
    cz = SIZE_M * 0.5 + 3.0 * math.sin(x * k)
    return abs(y - cz) / math.sqrt(1 + (3.0 * k * math.cos(x * k)) ** 2) - half


def water_dist(x, y):
    """Вода у нижнего края куска (под песком берега preview_world_ground)."""
    return y - (1.0 + 1.5 * math.sin(x * 0.4))


def where_ok(w, x, y, half, biome):
    if w is None:
        return True
    d = road_dist(x, y, half)
    if w[0] == "near":
        return w[1] <= d <= w[2]
    if w[0] == "away":
        return d >= w[1] and (len(w) < 3 or d <= w[2])
    if w[0] == "water":
        return biome == "lakeside" and 0.3 <= water_dist(x, y) <= w[1]
    return True


def protos(models):
    """Модель → список (mesh data) LOD0; исходники убраны из сцены."""
    out = {}
    for m, e in models.items():
        objs = pc.import_glb(os.path.join(ROOT, "raw", e["file"]))
        out[m] = [(o.data, o.matrix_world.copy()) for o in objs]
        for o in objs:
            bpy.data.objects.remove(o)
    return out


def scatter(biome, sets, cat):
    """[(модель, x, y, rot, scale)] в координатах куска 0..SIZE_M."""
    half = 2.0 if biome == "lakeside" else 2.6
    rng = random.Random(f"decor-{biome}")
    taken = []                      # (x, y, r) посаженных solid — чтобы стволы не втыкались друг в друга
    placed = []
    for layer in LAYERS[biome]:
        sid, dens, where = layer[:3]
        s = sets[sid]
        sp = s["spacing"]
        n = int(SIZE_M / sp) + 1
        ws = [it["weight"] for it in s["items"]]
        for i in range(n):
            for j in range(n):
                x, y = (i + rng.random()) * sp, (j + rng.random()) * sp
                pick = rng.choices(s["items"], ws)[0]
                rot, u = rng.uniform(0, 2 * math.pi), rng.random()
                if rng.random() > dens or not (0.3 < x < SIZE_M - 0.3 and 0.3 < y < SIZE_M - 0.3):
                    continue
                if not where_ok(where, x, y, half, biome):
                    continue
                e = cat[pick["model"]]
                lo, hi = pick.get("scale", e["scale"])
                sc = lo + (hi - lo) * u
                r = e["radius"] * sc
                if e["solid"] and any((x - a) ** 2 + (y - b) ** 2 < (r + c) ** 2 for a, b, c in taken):
                    continue
                if e["solid"]:
                    taken.append((x, y, r))
                placed.append((pick["model"], x, y, rot, sc))
    return placed


def ground_plane(biome):
    paths = {k: os.path.join(CACHE, f"{biome}_{k}.png") for k in ("albedo", "normal", "orm")}
    if not all(os.path.exists(p) for p in paths.values()):
        raise SystemExit(f"нет кэша земли {biome}: сначала preview_world_ground.py -- {biome}")
    bpy.ops.mesh.primitive_plane_add(size=SIZE_M)
    plane = bpy.context.object
    plane.data.materials.append(style.material("world_ground_" + biome, "dirt", albedo=paths["albedo"],
                                               normal=paths["normal"], orm=paths["orm"]))
    return plane


def render(biome, sets, cat):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    placed = scatter(biome, sets, cat)
    used = {m: cat[m] for m in sorted({p[0] for p in placed})}
    pr = protos(used)
    pc.vertex_color_multiply()
    pc.triplanar_preview()
    pc.tiling_preview()
    plane = ground_plane(biome)
    objs = []
    tris = 0
    for k, (m, x, y, rot, sc) in enumerate(placed):
        M = Matrix.Translation((x - SIZE_M / 2, y - SIZE_M / 2, 0)) @ Matrix.Rotation(rot, 4, "Z") @ \
            Matrix.Diagonal((sc, sc, sc, 1))
        for data, mw in pr[m]:
            o = bpy.data.objects.new(f"{m}_{k}", data)
            o.matrix_world = M @ mw
            bpy.context.scene.collection.objects.link(o)
            objs.append(o)
        tris += cat[m]["tris"]
    style.bend_foliage_material(objs)
    cam = style.preview_scene(biome, resolution=(1024, 1024))
    style.frame_objects([plane], cam, margin=1.0)
    style.apply_biome_tint(biome)
    out = os.path.join(ROOT, "previews", f"world_decor_{biome}.png")
    bpy.context.scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    per_chunk = round(tris * (CHUNK / SIZE_M) ** 2)
    print(f"world_decor {biome}: посадок {len(placed)}, треугольников {tris} на 24×24 м, "
          f"≈{per_chunk} на чанк 32×32 м, моделей {len(used)}")
    return out, per_chunk


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    sets = jsonc(os.path.join(ROOT, "export", "world", "sets.jsonc"))
    cat = jsonc(os.path.join(ROOT, "export", "world", "catalog.jsonc"))
    biomes = argv or list(LAYERS)
    res = [render(b, sets, cat) for b in biomes]
    if not argv:
        frames = [img.read_png(p)[::2, ::2] for p, _ in res]
        img.write_png(os.path.join(ROOT, "previews", "world_decor.png"), img.atlas(frames, 3), srgb=False)
    for b, (_, t) in zip(biomes, res):
        print(f"  {b:<16} ≈{t} треугольников на чанк")


main()
