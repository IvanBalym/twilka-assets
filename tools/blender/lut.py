"""LUT цветокоррекции биомов (.cube, 33³) — кодом, по кадру сцены и рефу биома.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/lut.py

Вход: кадр сцены в свете биома без LUT (previews/water_<биом>.png — preview_water.py) и
  style.json → biomes.<биом>: frame_target (медиана и p95 яркости L), ref (картинка), lut (id).
Грейд (в CIELab, на sRGB-кадре после тонмаппинга — так LUT и применяется в игре):
  1. тоновая кривая L: p5 / p50 / p95 кадра → p5 рефа / frame_target.lab_L_median / lab_L_p95,
     наклон участков ограничен SLOPE (контраст — задача света биома, LUT только доводит);
  2. сплит-тон: средний оттенок (a, b) теней и светов кадра сдвигается к рефу;
  3. насыщенность: медиана хромы кадра → рефа (в пределах 0.85–1.25).
  Всё с силой STRENGTH: свет биома уже задаёт настроение, LUT доводит.
  Биомы без рефа (crypt_approach) — параметрический грейд из PARAMETRIC.
  Общий LUT (одинаковый id у нескольких биомов) строится по первому биому в style.json.
Выход: raw/lut/<id>.cube, raw/lut/lut.json, previews/lut_<id>.png (кадр | с LUT | реф).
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
OUT = os.path.join(ROOT, "raw", "lut")
N = 33
STRENGTH = 0.75
SLOPE = (0.6, 1.6)
# без рефа: сдвиг (a, b) теней и светов, множитель хромы, подъём чёрного (L)
PARAMETRIC = {
    "crypt_approach": {"shadow_ab": (4.0, -8.0), "high_ab": (-2.0, 2.0), "chroma": 0.75, "lift": 1.5},
}
# только цвет с рефа, тоновая кривая — тождество: реф сплошь в снегу, тестовая сцена — трава,
# кривая по такой паре темнила бы снег в игре
COLOR_ONLY = {"glacier"}

# --- sRGB ↔ Lab -------------------------------------------------------------------
M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float64)
WHITE = M.sum(1)


def srgb_to_lab(c):
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = lin @ M.T / WHITE
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def _lab_to_lin(lab):
    fy = (lab[..., 0] + 16) / 116
    fx, fz = fy + lab[..., 1] / 500, fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f ** 3 > 216 / 24389, f ** 3, (116 * f - 16) / (24389 / 27)) * WHITE
    return xyz @ np.linalg.inv(M).T


def lab_to_srgb(lab):
    """Вне охвата sRGB — уменьшаем хрому при той же L (обрезка каналов поднимала бы яркость тёмных)."""
    lab = lab.copy()
    for _ in range(12):
        lin = _lab_to_lin(lab)
        bad = ((lin < -1e-4) | (lin > 1 + 1e-4)).any(-1)
        if not bad.any():
            break
        lab[bad, 1:] *= 0.85
    lin = np.clip(_lab_to_lin(lab), 0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# --- статистика кадра -----------------------------------------------------------------

def load_rgb(path, crop=0.18):
    a = img.read_png(path)[..., :3].astype(np.float64)
    h, w = a.shape[:2]
    a = a[int(h * crop):int(h * (1 - crop)), int(w * crop):int(w * (1 - crop))]   # без фона за краем сцены
    return a


def stats(lab):
    L = lab[..., 0].ravel()
    ab = lab[..., 1:].reshape(-1, 2)
    p5, p25, p50, p75, p95 = np.percentile(L, [5, 25, 50, 75, 95])
    return {"p5": p5, "p50": p50, "p95": p95,
            "shadow_ab": ab[L < p25].mean(0), "high_ab": ab[L > p75].mean(0),
            "chroma": float(np.median(np.hypot(ab[:, 0], ab[:, 1])))}


# --- грейд ---------------------------------------------------------------------------------

def make_grade(src, tgt_L, ref=None, param=None):
    """Функция lab → lab."""
    # тоновая кривая по опорным точкам (монотонная, сглаженная смешиванием с соседями)
    xs = [0.0, src["p5"], src["p50"], src["p95"], 100.0]
    want = [0.0, tgt_L["p5"], tgt_L["p50"], tgt_L["p95"], 100.0]
    # наклон каждого участка в SLOPE: LUT не тянет контраст за свет биома (иначе постеризация);
    # недобор до цели — сигнал поправить lighting биома, а не LUT
    ys = [0.0]
    for i in range(1, 5):
        dx = xs[i] - xs[i - 1]
        k = np.clip((want[i] - ys[-1]) / max(dx, 1e-6), *SLOPE)
        ys.append(min(ys[-1] + k * dx, 100.0))
    if param:
        sh, hi = np.array(param["shadow_ab"]), np.array(param["high_ab"])
        ck, lift = param["chroma"], param["lift"]
    else:
        sh = ref["shadow_ab"] - src["shadow_ab"]
        hi = ref["high_ab"] - src["high_ab"]
        ck = float(np.clip(ref["chroma"] / max(src["chroma"], 1e-3), 0.85, 1.25))
        lift = 0.0

    def grade(lab):
        L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
        Lc = np.interp(L, xs, ys)
        Lc = 0.5 * Lc + 0.25 * (np.interp(L - 3, xs, ys) + np.interp(L + 3, xs, ys))   # без изломов
        Lc = Lc + lift * (1 - smooth(0, 40, Lc))
        ws, wh = 1 - smooth(15, 50, L), smooth(45, 85, L)
        a2 = a * ck + sh[0] * ws + hi[0] * wh
        b2 = b * ck + sh[1] * ws + hi[1] * wh
        out = np.stack([Lc, a2, b2], -1)
        return lab + (out - lab) * STRENGTH
    return grade


def build_cube(grade):
    g = np.linspace(0, 1, N)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")          # .cube: R меняется быстрее всех
    rgb = np.stack([r, gg, b], -1).reshape(-1, 3)
    return np.clip(lab_to_srgb(grade(srgb_to_lab(rgb))), 0, 1)


def write_cube(path, title, table):
    with open(path, "w", encoding="ascii") as f:
        f.write(f'TITLE "{title}"\n# Blackwick, tools/blender/lut.py; input/output: sRGB 0..1\n')
        f.write(f"LUT_3D_SIZE {N}\nDOMAIN_MIN 0.0 0.0 0.0\nDOMAIN_MAX 1.0 1.0 1.0\n")
        for c in table:
            f.write(f"{c[0]:.6f} {c[1]:.6f} {c[2]:.6f}\n")


def apply_cube(rgb, table):
    """Трилинейная выборка из таблицы — проверяем сам .cube, а не функцию грейда."""
    lut = table.reshape(N, N, N, 3)               # [b, g, r]
    x = np.clip(rgb, 0, 1) * (N - 1)
    i0 = np.minimum(np.floor(x).astype(int), N - 2)
    f = x - i0
    out = np.zeros_like(rgb)
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                w = (f[..., 0] if dr else 1 - f[..., 0]) * (f[..., 1] if dg else 1 - f[..., 1]) \
                    * (f[..., 2] if db else 1 - f[..., 2])
                out += w[..., None] * lut[i0[..., 2] + db, i0[..., 1] + dg, i0[..., 0] + dr]
    return out


def fit_h(a, h):
    """Масштаб картинки к высоте h (ближайший сосед, для листа превью)."""
    ys = (np.arange(h) * a.shape[0] / h).astype(int)
    w = int(a.shape[1] * h / a.shape[0])
    xs = (np.arange(w) * a.shape[1] / w).astype(int)
    return a[ys][:, xs]


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    st = style.load()
    os.makedirs(OUT, exist_ok=True)
    meta = {"_doc": "LUT по биомам: применять к sRGB-кадру после тонмаппинга, до UI. 33³, .cube.",
            "size": N, "strength": STRENGTH, "luts": {}}
    done = set()
    for biome, B in st["biomes"].items():
        if not isinstance(B, dict) or not B.get("lut"):
            continue
        if B["lut"] in done:          # общий LUT (undercity, catacomb → crypt) строит первый биом с этим id
            continue
        done.add(B["lut"])
        src_path = os.path.join(ROOT, "previews", f"water_{biome}.png")
        if not os.path.exists(src_path):
            print("нет кадра", src_path, "— запусти preview_water.py -- --biomes", biome)
            continue
        src_rgb = load_rgb(src_path)
        src = stats(srgb_to_lab(src_rgb))
        t = B["frame_target"]
        ref_rgb = None
        if B.get("ref") and biome not in PARAMETRIC:
            ref_rgb = load_rgb(os.path.join(ROOT, B["ref"]), crop=0.05)
            ref = stats(srgb_to_lab(ref_rgb))
            tgt_L = {"p5": ref["p5"], "p50": t["lab_L_median"], "p95": t["lab_L_p95"]}
            how = f"по рефу {B['ref']}"
            if biome in COLOR_ONLY:
                tgt_L = {k: src[k] for k in ("p5", "p50", "p95")}
                how += ", только цвет (яркость задаёт свет биома)"
            grade = make_grade(src, tgt_L, ref=ref)
        else:
            p = PARAMETRIC.get(biome, {"shadow_ab": (0, 0), "high_ab": (0, 0), "chroma": 1.0, "lift": 0.0})
            tgt_L = {"p5": max(src["p5"] * 0.7, 2.0), "p50": t["lab_L_median"], "p95": t["lab_L_p95"]}
            grade = make_grade(src, tgt_L, param=p)
            how = "параметрический (рефа нет)"
        table = build_cube(grade)
        lid = B["lut"]
        write_cube(os.path.join(OUT, f"{lid}.cube"), lid, table)
        graded = apply_cube(src_rgb, table)
        g_lab = srgb_to_lab(graded)
        gL = np.percentile(g_lab[..., 0], [50, 95])
        meta["luts"][lid] = {"biome": biome, "method": how,
                             "frame_L_before": [round(float(src["p50"]), 1), round(float(src["p95"]), 1)],
                             "frame_L_after": [round(float(gL[0]), 1), round(float(gL[1]), 1)],
                             "target_L": [t["lab_L_median"], t["lab_L_p95"]]}
        # p95 зависит от содержимого кадра (лёд, свечение, снег на рефах) — проверяем только медиану
        miss = abs(gL[0] - t["lab_L_median"]) > 4 and biome not in COLOR_ONLY
        meta["luts"][lid]["note"] = ("медиана далеко от frame_target: поправить lighting биома"
                                     if miss else "медиана ок; p95 зависит от содержимого кадра")
        print(lid, how, "L до", meta["luts"][lid]["frame_L_before"], "после", meta["luts"][lid]["frame_L_after"],
              "цель", meta["luts"][lid]["target_L"], meta["luts"][lid]["note"])
        h = 480
        tiles = [fit_h(src_rgb, h), fit_h(graded, h)]
        if ref_rgb is not None:
            tiles.append(fit_h(ref_rgb, h))
        sheet = np.concatenate(tiles, 1)
        img.write_png(os.path.join(ROOT, "previews", f"lut_{lid}.png"), sheet.astype(np.float32))
    with open(os.path.join(OUT, "lut.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(os.path.join(OUT, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write("LUT сгенерированы кодом (tools/blender/lut.py) по кадрам сцены и рефам docs/refs.\n")


main()
