"""Превью входов в данжи: каждый вход в обстановке, лист по биому.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_caves.py [-- имя ...]

Вход в утёс (raw/cave/cave_entrances.json → cliff M/L) стоит между двумя cliff_wall того же размера
(центры x = ±6), за ними плато на высоте утёса — как соберёт мир по docs/CLIFFS.md. Отдельные постройки —
на земле. Кадр на вход, свет и LUT биома. Выход: previews/cave_<биом>.png (neutral, enchanted_glade,
forest_autumn — лист 3×3) и кадры cache/caves/<имя>_<биом>.png.
"""
import json
import os
import sys

import bpy

HERE = os.path.dirname(__file__)
sys.path.append(os.path.join(HERE, "lib"))
sys.path.append(HERE)
import img  # noqa: E402
import style  # noqa: E402
import preview_category as pc  # noqa: E402
import preview_cliffs as pcl  # noqa: E402

ROOT = style._ROOT
CACHE = os.path.join(ROOT, "cache", "caves")
BIOMES = ("neutral", "enchanted_glade", "forest_autumn")
H = {"M": 3.5, "L": 7.0}


def scene(name, info):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    objs = pc.import_glb(os.path.join(ROOT, "raw", "cave", name + ".glb"))
    frame = list(objs)
    gid = "ground_forest_floor"
    gd = os.path.join(ROOT, "raw", "ground", gid)
    tile = 1024 / style.load()["texel_density_px_per_m"]["terrain"]
    gmat = style.material("preview_ground", "dirt", albedo=os.path.join(gd, f"{gid}_albedo.png"),
                          normal=os.path.join(gd, f"{gid}_normal.png"), orm=os.path.join(gd, f"{gid}_orm.png"))
    sz = info["cliff"]
    if sz:
        for sx in (-1, 1):
            ws = pc.import_glb(os.path.join(ROOT, "raw", "cliff", f"cliff_wall_{sz}_0{2 if sx < 0 else 3}.glb"))
            for o in ws:
                o.location.x += sx * 6.0
            objs += ws
        h = H[sz]
        # плато: от полосы ступени (+0.6) назад; над тоннелем — тоже плато (тоннель под ним)
        pcl.fill_mesh("plateau", [[(-8, 0.6, h), (8, 0.6, h), (8, 9, h), (-8, 9, h)]], gmat, tile)
        pcl.fill_mesh("ground", [[(-14, -12, 0), (14, -12, 0), (14, 0.6, 0), (-14, 0.6, 0)]], gmat, tile)
    else:
        pcl.fill_mesh("ground", [[(-14, -12, 0), (14, -12, 0), (14, 12, 0), (-14, 12, 0)]], gmat, tile)
    pc.vertex_color_multiply()
    pc.triplanar_preview()
    pc.tiling_preview()
    return frame


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    meta = json.load(open(os.path.join(ROOT, "raw", "cave", "cave_entrances.json"), encoding="utf-8"))
    names = argv or [k for k in meta if not k.startswith("_")]
    os.makedirs(CACHE, exist_ok=True)
    shots = {b: [] for b in BIOMES}
    for name in names:
        frame = scene(name, meta[name])
        for biome in BIOMES:
            cam = style.preview_scene(biome, resolution=(960, 720))
            style.frame_objects(frame, cam, margin=1.15)
            style.apply_biome_tint(biome)
            out = os.path.join(CACHE, f"{name}_{biome}.png")
            bpy.context.scene.render.filepath = out
            bpy.ops.render.render(write_still=True)
            shots[biome].append(out)
    if not argv:
        for biome, outs in shots.items():
            frames = [img.read_png(p) for p in outs]
            img.write_png(os.path.join(ROOT, "previews", f"cave_{biome}.png"), img.atlas(frames, 3), srgb=False)


if __name__ == "__main__":
    main()
