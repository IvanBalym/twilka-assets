"""Флипбуки огня и дыма из объёмной симуляции (lib/fluid.py) — основа кинематографичных эффектов.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/fx_sim.py [-- имя ...]

raw/fx/<имя>_pack.png — 1024², 8×8 кадров по 128 px, кадр 0 — левый верхний, по строкам.
Каналы — данные (не цвет), цвет и яркость задаёт шейдер игры (docs/VFX.md):
  R  освещённость дыма (свет сверху-слева с самозатенением)
  G  свечение: температура × плотность (через градиент-карту: белый → жёлтый → оранжевый → красный)
  B  толщина (оптическая глубина) — порог эрозии: клуб тает с краёв, а не гаснет целиком
  A  покрытие
raw/fx/fx_flipbooks.json — сетка, длительность, размер кадра в метрах, точка опоры (центр источника
в кадре), нормировка свечения.

  fx_fire_explosion_pack  взрыв: очаги топлива вспыхивают, шар раздувается, переходит в клубящийся дым
  fx_fire_puff_pack       огненный клуб: короткая вспышка, языки, остывает в дым (тело снаряда, шлейф)
  fx_smoke_puff_pack      дымовой клуб без огня: клубится, поднимается и тает
  fx_shadow_wisp_pack     клочья тени со светящейся сердцевиной (wraith, проклятия)

Симуляция детерминирована (seed), повторный запуск даёт тот же PNG. ~2–3 мин на флипбук.
"""
import json
import math
import os
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import fluid  # noqa: E402
import img  # noqa: E402
import style  # noqa: E402

OUT = os.path.join(style._ROOT, "raw", "fx")
CELL_M = 0.05                       # размер клетки в метрах (взрыв: 80 клеток = 4 м)


def explosion():
    sim = fluid.Smoke((128, 96, 96), seed=1)
    c = (34, 48, 48)
    sim.perturb(1.8, 0.1)
    rng = np.random.default_rng(5)
    pockets = []                       # очаги топлива вокруг точки удара: шар неровный с первого кадра
    for _ in range(9):
        d = rng.normal(size=3)
        d /= np.linalg.norm(d)
        rr = rng.uniform(2, 6)
        pockets.append((c[0] + d[0] * rr * 0.7, c[1] + d[1] * rr, c[2] + d[2] * rr, rng.uniform(2.5, 4.5), d))
    r = fluid.Renderer(sim, 192, (4, 124, -12, 108), sigma=0.8, ambient=0.14, seed=3, detail=0.45)
    frames = []
    for f in range(64):
        if f < 4:
            for (pz, py, px, pr, d) in pockets:
                sim.add((pz, py, px), pr, rho=0.3, T=1.0, fuel=1.2, vel=tuple(d * 0.9) if f == 0 else (0, 0, 0),
                        noise=0.8)
        for _ in range(1 if f < 16 else 2):
            sim.step(dt=0.8, buoy=(0.07, 0.0), vort=1.2, turb=1.2, turb_scale=0.14, cool=0.04, fade=0.006,
                     burn=0.18, burn_heat=1.0, burn_smoke=0.8, burn_expand=1.4, drag=0.02, iters=24)
        frames.append(r.frame(1.0))
    return frames, r, c, dict(fps=30, use="взрыв фаербола, бочки, магический удар; 1 частица, размер по рамке")


def fire_puff():
    sim = fluid.Smoke((96, 64, 64), seed=11)
    c = (18, 32, 32)
    sim.perturb(1.2, 0.12)
    r = fluid.Renderer(sim, 192, (4, 92, -12, 76), sigma=0.75, ambient=0.16, seed=13, detail=0.5)
    frames = []
    for f in range(64):
        if f < 6:
            sim.add(c, 5, rho=0.15, T=1.0, fuel=0.9, vel=(0.6, 0, 0), noise=0.8, noise_scale=0.35)
        sim.step(dt=0.8, buoy=(0.12, 0.0), vort=1.3, turb=1.6, turb_scale=0.16, cool=0.06, fade=0.012, burn=0.25,
                 burn_heat=1.0, burn_smoke=0.5, burn_expand=1.0, drag=0.015, iters=20)
        frames.append(r.frame(1.0))
    return frames, r, c, dict(fps=30, use="тело снаряда (много коротких клубов), шлейф, факелы, горение")


def smoke_puff():
    sim = fluid.Smoke((96, 64, 64), seed=21)
    c = (18, 32, 32)
    sim.perturb(2.0, 0.12)
    r = fluid.Renderer(sim, 192, (2, 94, -14, 78), sigma=0.9, ambient=0.2, seed=23, detail=0.55)
    frames = []
    for f in range(64):
        if f < 6:
            sim.add(c, 7, rho=0.7, T=0.4, vel=(0.6, 0, 0), noise=0.9)
        for _ in range(1 if f < 20 else 2):
            sim.step(dt=0.8, buoy=(0.08, 0.0), vort=1.5, turb=2.2, turb_scale=0.16, cool=0.04, fade=0.008,
                     burn=0.0, drag=0.02, iters=20)
        frames.append(r.frame(0.0))
    return frames, r, c, dict(fps=24, use="дым после взрыва, пыль от удара, пар; освещается сверху-слева")


def shadow_wisp():
    """Тонкие рваные клочья тени: слабый тёплый (T) сердечник даёт свечение G — цвет задаёт градиент
    emissive.ramps.shadow (ooze_violet), тело — emissive.smoke.shadow."""
    sim = fluid.Smoke((112, 64, 64), seed=31)
    c = (14, 32, 32)
    sim.perturb(2.6, 0.14)
    r = fluid.Renderer(sim, 192, (2, 110, -22, 86), sigma=1.0, ambient=0.25, seed=33, detail=0.9,
                       detail_freq=0.26, emit_curve=(0.15, 0.7))
    frames = []
    for f in range(64):
        if f < 26:          # источник кружит: струя закручивается в рваные ленты
            # thin source and less turbulence than v1 (that billowed like smoke): long torn ribbons
            sim.add((c[0], c[1] + 6 * math.sin(f * 0.5), c[2] + 6 * math.cos(f * 0.5)), 1.7, rho=0.45,
                    T=0.8 * (1 - f / 30), vel=(1.6, 0.8 * math.cos(f * 0.5), -0.8 * math.sin(f * 0.5)),
                    noise=0.9, noise_scale=0.4)
        sim.step(dt=0.8, buoy=(0.15, 0.0), vort=3.2, turb=1.6, turb_scale=0.3, cool=0.06, fade=0.016, burn=0.0,
                 drag=0.01, iters=20)
        frames.append(r.frame(1.0))
    return frames, r, c, dict(fps=24, use="тени, wraith, проклятия: клочья, тающие вверх; свечение сердцевины")


SIMS = {"fx_fire_explosion_pack": explosion, "fx_fire_puff_pack": fire_puff, "fx_smoke_puff_pack": smoke_puff,
        "fx_shadow_wisp_pack": shadow_wisp}


def main():
    only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    meta_path = os.path.join(OUT, "fx_flipbooks.json")
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
    meta["_doc"] = ("Флипбуки из симуляции (fx_sim.py). grid — колонки×строки, кадр 0 — левый верхний. "
                    "frame_m — сторона кадра в метрах при естественном масштабе; pivot — точка источника в кадре "
                    "(u, v; v от низа). Каналы pack: R дым (свет), G свечение, B толщина (эрозия), A покрытие. "
                    "emit_norm — во сколько раз сжато свечение (для HDR-яркости в шейдере).")
    for name, fn in SIMS.items():
        if only and name not in only:
            continue
        frames, r, c, info = fn()
        frames, (fr, fc, side) = fluid.crop_frames(frames, 128)
        sheet, en, dn = fluid.pack_sheet(frames, 8)
        img.write_png(os.path.join(OUT, name + ".png"), sheet, srgb=False)
        z0, z1, x0, x1 = r.box
        span = (z1 - z0)
        # центр источника в кадре: строки кадра идут сверху вниз (z1 → z0)
        src_row = (z1 - c[0]) / span
        src_col = (c[2] - x0) / (x1 - x0)
        pu = (src_col - fc) / side
        pv = 1 - (src_row - fr) / side
        meta[name] = dict(grid=[8, 8], frames=64, frame_px=128, fps=info["fps"],
                          frame_m=round(span * side * CELL_M, 3), pivot=[round(pu, 3), round(pv, 3)],
                          emit_norm=round(en, 4), use=info["use"],
                          channels={"R": "smoke_light", "G": "emission", "B": "thickness", "A": "coverage"})
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("meta", meta_path)


main()
