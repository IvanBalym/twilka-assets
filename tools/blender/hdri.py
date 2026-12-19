"""HDRI P0 для отражений (CC0, Poly Haven), 2K .hdr.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/hdri.py

Результат: raw/hdri/<id>.hdr, raw/hdri/<id>.json, raw/hdri/LICENSE.txt,
превью-лист previews/hdri.png (развёртки, тонмаппинг Reinhard, по одной на строку).
HDRI в игре — только для отражений/IBL; настроение биома задаёт style.json → biomes.
"""
import json
import os
import sys
import urllib.request

import bpy
import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import style  # noqa: E402

ROOT = style._ROOT
OUT = os.path.join(ROOT, "raw", "hdri")
RES = "2k"
UA = {"User-Agent": "asset-tools/1.0"}

# id: (ассет Poly Haven, для каких биомов)
HDRIS = {
    "hdri_night_overcast": ("kloppenheim_07", ["cursed_forest", "crypt_approach", "enchanted_glade",
                                              "undercity", "catacomb", "seep_marsh", "salt_coast"]),
    "hdri_dusk":           ("kloppenheim_01", ["forest_autumn", "forest", "lakeside", "ash_heath", "tar_lake"]),
    "hdri_forest_day":     ("forest_slope", ["village", "forest", "meadow", "quarry", "city", "glacier"]),
}


def _get(url, path):
    if not os.path.exists(path):
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=300) as r, open(path + ".part", "wb") as f:
            f.write(r.read())
        os.replace(path + ".part", path)
    return path


def fetch(hid, asset):
    files = json.loads(urllib.request.urlopen(
        urllib.request.Request(f"https://api.polyhaven.com/files/{asset}", headers=UA), timeout=60).read())
    url = files["hdri"][RES]["hdr"]["url"]
    path = _get(url, os.path.join(OUT, f"{hid}.hdr"))
    return path, f"https://polyhaven.com/a/{asset}"


def thumb(path, w=1024):
    img = bpy.data.images.load(path, check_existing=False)
    img.scale(w, w // 2)
    px = np.empty(w * (w // 2) * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(w // 2, w, 4)
    rgb = px[..., :3]
    # экспозиция по медиане, Reinhard, sRGB
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    rgb = rgb * (0.18 / max(float(np.median(lum)), 1e-4))
    rgb = rgb / (1 + rgb)
    rgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.power(rgb, 1 / 2.4) - 0.055)
    px[..., :3] = np.clip(rgb, 0, 1)
    px[..., 3] = 1
    return px


def main():
    os.makedirs(OUT, exist_ok=True)
    lic = ["HDRI: Poly Haven, лицензия CC0 1.0 (https://creativecommons.org/publicdomain/zero/1.0/)", ""]
    rows = []
    for hid, (asset, biomes) in HDRIS.items():
        path, url = fetch(hid, asset)
        with open(os.path.join(OUT, f"{hid}.json"), "w", encoding="utf-8") as f:
            json.dump({"id": hid, "source": url, "license": "CC0", "resolution": RES,
                       "biomes": biomes, "use": "reflections / IBL"}, f, ensure_ascii=False, indent=2)
            f.write("\n")
        lic.append(f"{hid}.hdr ← «{asset}»: {url}")
        rows.append(thumb(path))
        print("hdri", hid, "<-", url)
    with open(os.path.join(OUT, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lic) + "\n")

    sheet = np.concatenate(rows[::-1], axis=0)  # pixels Blender — снизу вверх
    h, w = sheet.shape[:2]
    img = bpy.data.images.new("hdri_sheet", w, h)
    img.pixels.foreach_set(sheet.ravel())
    img.filepath_raw = os.path.join(ROOT, "previews", "hdri.png")
    img.file_format = "PNG"
    img.save()


main()
