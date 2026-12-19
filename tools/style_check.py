"""Проверка текстур и кадров на соответствие style/style.json.

Режимы:
  textures <путь>          все *_albedo.png (яркость, насыщенность, запечённый свет)
                           и все fx_*.png (VFX должны быть серыми: цвет задаёт шейдер)
  frame <png> --biome X    скриншот игры против frame_target биома
                           (медиана и p95 яркости, доля свечения) — для подбора света и LUT
  ref <картинка>           снять с рефа frame_target и frame_palette для style.json → biomes

Запуск (numpy есть в Python внутри Blender, отдельно ставить ничего не нужно):
  "$BLENDER" -b --python-exit-code 1 -P tools/style_check.py -- textures raw/ground
  "$BLENDER" -b --python-exit-code 1 -P tools/style_check.py -- frame shot.png --biome forest
Или обычным python, если установлены numpy и Pillow:
  python3 tools/style_check.py textures raw/ground

Код выхода 1, если есть ошибки (warning не считаются).
"""
import json
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STYLE = json.load(open(os.path.join(ROOT, "style", "style.json"), encoding="utf-8"))


def load_rgba(path):
    """RGBA float32 0..1 в sRGB-кодировке, форма (N, 4)."""
    try:
        import bpy  # внутри Blender
        img = bpy.data.images.load(os.path.abspath(path), check_existing=False)
        px = np.empty(len(img.pixels), dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        return px.reshape(-1, 4)
    except ImportError:
        from PIL import Image
        im = Image.open(path).convert("RGBA")
        return (np.asarray(im, dtype=np.float32) / 255.0).reshape(-1, 4)


def lab_L(rgb):
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    y = lin @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    f = np.where(y > 216 / 24389, np.cbrt(y), (24389 / 27 * y + 16) / 116)
    return 116 * f - 16


def hsv_s(rgb):
    mx, mn = rgb.max(1), rgb.min(1)
    return np.where(mx > 1e-4, (mx - mn) / np.maximum(mx, 1e-4), 0.0)


def albedo_rules(name):
    """Правила albedo для файла: база style.json → albedo + исключения по имени (match / skip_prefix)."""
    base = dict(STYLE["albedo"])
    exc = base.pop("exceptions")
    n = os.path.basename(name).lower()
    for key, rule in exc.items():
        if key.startswith("_") or not any(w in n for w in rule["match"]):
            continue
        if any(n.startswith(p) for p in rule.get("skip_prefix", ())):
            continue
        base.update({k: v for k, v in rule.items() if k not in ("match", "skip_prefix")})
    return base


def check_albedo(path):
    errs, warns = [], []
    px = load_rgba(path)
    px = px[px[:, 3] >= 0.5]  # прозрачное (карточки листвы) не считаем
    if len(px) == 0:
        return ["полностью прозрачная"], []
    rgb = px[:, :3]
    L, S = lab_L(rgb), hsv_s(rgb)
    r = albedo_rules(os.path.basename(path))
    p2, p50, p98 = np.percentile(L, [2, 50, 98])
    s95 = float(np.percentile(S, 95))
    lo, hi = r["lab_L_median_range"]
    if p2 < r["lab_L_min"]:
        errs.append(f"слишком тёмные участки: L p2={p2:.0f} < {r['lab_L_min']} (свет/тени запечены в albedo?)")
    if p98 > r["lab_L_max"]:
        errs.append(f"слишком светлые участки: L p98={p98:.0f} > {r['lab_L_max']} (блики запечены?)")
    if not lo <= p50 <= hi:
        warns.append(f"медиана яркости L={p50:.0f} вне [{lo}, {hi}]")
    if s95 > r["hsv_s_max"]:
        errs.append(f"перенасыщено: S p95={s95:.2f} > {r['hsv_s_max']}")
    return errs, warns


def check_vfx(path):
    px = load_rgba(path)
    px = px[px[:, 3] > 0.05]
    if len(px) == 0:
        return [], []
    s95 = float(np.percentile(hsv_s(px[:, :3]), 95))
    return ([f"VFX-текстура цветная (S p95={s95:.2f}); нужна белая/серая, цвет задаёт шейдер"]
            if s95 > 0.08 else []), []


def check_fx_data(path):
    """Упакованные данные эффектов (*_pack: R дым, G свечение, B толщина, A покрытие; *_normal):
    цветом они не являются — проверяем только, что каналы не пустые."""
    px = load_rgba(path)
    if px[:, 3].max() < 0.05 and not path.endswith("_normal.png"):
        return ["пустая альфа"], []
    flat = [c for c in range(3) if px[:, c].max() - px[:, c].min() < 1e-3]
    return ([f"каналы без данных: {flat}"] if len(flat) == 3 else []), []


def cmd_textures(root):
    bad = 0
    files = []
    for d, _, fs in os.walk(root):
        files += [os.path.join(d, f) for f in sorted(fs) if f.lower().endswith(".png")]
    for f in files:
        name = os.path.basename(f).lower()
        if "_albedo" in name or name.endswith("_basecolor.png"):
            errs, warns = check_albedo(f)
        elif name.startswith("fx_") and (name.endswith("_pack.png") or name.endswith("_normal.png")):
            errs, warns = check_fx_data(f)
        elif name.startswith("fx_"):
            errs, warns = check_vfx(f)
        else:
            continue
        status = "FAIL" if errs else ("warn" if warns else "ok  ")
        print(f"{status} {os.path.relpath(f, ROOT)}")
        for m in errs + warns:
            print(f"     - {m}")
        bad += bool(errs)
    print(f"\nпроверено: {len(files)} png, ошибок: {bad}")
    return bad


def cmd_frame(path, biome):
    b = STYLE["biomes"][biome]
    t = b.get("frame_target")
    if not t:
        print(f"у биома {biome} нет frame_target")
        return 1
    px = load_rgba(path)[:, :3]
    L = lab_L(px)
    hsv_v = px.max(1)
    em = float(((hsv_v > 200 / 255) & (hsv_s(px) > 90 / 255)).mean())
    p50, p95 = np.percentile(L, [50, 95])
    rows = [("медиана L", p50, t["lab_L_median"], 4), ("p95 L", p95, t["lab_L_p95"], 6),
            ("доля свечения", em, t["emissive_share"], max(t["emissive_share"], 0.002))]
    bad = 0
    for name, got, want, tol in rows:
        ok = abs(got - want) <= tol
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {got:.4g} (цель {want}, допуск ±{tol:.3g})")
    if em > STYLE["emissive"]["max_frame_share"]:
        print(f"FAIL свечения больше {STYLE['emissive']['max_frame_share']:.0%} кадра")
        bad += 1
    return bad


def ref_stats(px):
    """frame_target и палитра кадра: те же метрики, что проверяет cmd_frame."""
    L = lab_L(px)
    em = float(((px.max(1) > 200 / 255) & (hsv_s(px) > 90 / 255)).mean())
    p50, p95 = np.percentile(L, [50, 95])
    # палитра: k-means (8 цветов) по прореженным пикселям, фиксированный старт — результат повторяем
    rng = np.random.default_rng(0)
    s = px[rng.choice(len(px), min(len(px), 40000), replace=False)]
    c = s[np.argsort(lab_L(s))][np.linspace(0, len(s) - 1, 8).astype(int)]
    for _ in range(20):
        k = ((s[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        c = np.array([s[k == i].mean(0) if (k == i).any() else c[i] for i in range(len(c))])
    share = np.bincount(k, minlength=len(c)) / len(k)
    order = np.argsort(-share)
    pal = ["#%02x%02x%02x" % tuple(int(round(v * 255)) for v in c[i]) for i in order]
    return {"lab_L_median": round(float(p50)), "lab_L_p95": round(float(p95)),
            "emissive_share": round(em, 4)}, pal, [round(float(share[i]), 3) for i in order]


def cmd_ref(path):
    t, pal, share = ref_stats(load_rgba(path)[:, :3])
    print(json.dumps({"frame_target": t, "frame_palette": pal}, ensure_ascii=False))
    print("доли палитры:", share)
    return 0


def main(argv):
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "textures":
        return 1 if cmd_textures(argv[1] if len(argv) > 1 else os.path.join(ROOT, "raw")) else 0
    if argv[0] == "ref":
        return cmd_ref(argv[1])
    if argv[0] == "frame":
        biome = argv[argv.index("--biome") + 1]
        return 1 if cmd_frame(argv[1], biome) else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
