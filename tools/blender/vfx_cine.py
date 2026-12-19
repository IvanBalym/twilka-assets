"""Слои кинематографичных эффектов (огонь, удары): процедурные текстуры к флипбукам fx_sim.py.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/vfx_cine.py

raw/fx/ (белые/серые — цвет и HDR-яркость задаёт шейдер; *_normal — данные):
  fx_ember.png            64×256   уголёк-искра: горячая голова вверху (v = 1), хвост вниз —
                                   растягивается по скорости (stretch в эффекте)
  fx_flare.png            512²     вспышка: ядро, ореол, анаморфный горизонтальный луч, 6 тонких лучей
  fx_shockwave.png        512²     кольцо ударной волны: резкий фронт, мягкий спад внутрь, рваное
  fx_shockwave_normal.png 256²     нормали кольца для экранного искажения (OpenGL, RG = смещение)
  fx_heat_normal.png      256²     тайлящиеся нормали дрожания воздуха над огнём (скролл вверх)
  fx_trail_fire.png       512×128  тайлящаяся по U лента шлейфа: волокна вдоль хода, яркая середина
Всё детерминировано (seed).
"""
import math
import os
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import img  # noqa: E402
import style  # noqa: E402

OUT = os.path.join(style._ROOT, "raw", "fx")


def save(name, a, alpha=None):
    a = np.clip(a, 0, 1)
    al = a if alpha is None else np.clip(alpha, 0, 1)
    img.write_png(os.path.join(OUT, name + ".png"), np.stack([a, a, a, al], -1), srgb=False)


def polar(n):
    v, u = img.grid(n)
    x, y = u - 0.5, v - 0.5
    return x, y, np.sqrt(x * x + y * y), np.arctan2(y, x)


def ember():
    h, w = 256, 64
    v, u = img.grid(h, w)
    x = (u - 0.5) * (w / h) * 4          # поперёк, в долях ширины головы
    head = 0.86
    t = np.clip((head - v) / head, 0, 1)                 # 0 у головы, 1 в конце хвоста
    width = 0.11 * (1 - t) ** 1.4 + 0.012
    body = np.exp(-(x / width) ** 2) * (1 - t) ** 0.9 * (v < head + 0.02)
    core = np.exp(-((v - head) / 0.035) ** 2 - (x / 0.08) ** 2)
    halo = np.exp(-((v - head) / 0.09) ** 2 - (x / 0.22) ** 2) * 0.35
    a = np.clip(body * 0.9 + core + halo, 0, 1)
    save("fx_ember", a)


def flare():
    n = 512
    x, y, r, th = polar(n)
    core = np.exp(-(r / 0.025) ** 2)
    halo = np.exp(-(r / 0.12) ** 1.6) * 0.45
    streak = np.exp(-(y / 0.006) ** 2) * np.exp(-(np.abs(x) / 0.33) ** 1.3) * 0.9      # анаморфный луч
    streak2 = np.exp(-(y / 0.02) ** 2) * np.exp(-(np.abs(x) / 0.18) ** 1.2) * 0.3
    rng = np.random.default_rng(811)
    rays = np.zeros_like(r)
    for k in range(6):
        a0 = k * math.pi / 3 + rng.uniform(-0.1, 0.1) + 0.26
        d = np.abs(np.sin(th - a0)) * r
        rays += np.exp(-(d / 0.0035) ** 2) * np.exp(-(r / rng.uniform(0.14, 0.24)) ** 1.4) * (np.cos(th - a0) > 0) * 0.55
    ring = np.exp(-((r - 0.19) / 0.01) ** 2) * 0.12
    a = np.clip(core + halo + streak + streak2 + rays + ring, 0, 1) * (r < 0.5)
    save("fx_flare", a)


def shockwave():
    n = 512
    x, y, r, th = polar(n)
    rr = r / 0.5
    brk = img.fbm(n, beta=2.0, kmin=3, seed=821)
    # рваный фронт: радиус фронта чуть гуляет по углу
    ang = np.mod(th / (2 * math.pi) + 0.5, 1.0)
    wob = np.interp(ang, np.linspace(0, 1, 65), np.random.default_rng(822).uniform(-1, 1, 65)) * 0.02
    front = 0.9 + wob
    lead = np.exp(-np.maximum(rr - front, 0) / 0.012)
    trail = np.exp(-np.maximum(front - rr, 0) / 0.07) * 0.85 + np.exp(-np.maximum(front - rr, 0) / 0.25) * 0.15
    a = lead * trail * (rr < front + 0.08)
    a *= 0.65 + 0.35 * brk
    a = np.clip(a * (rr <= 1.0), 0, 1)
    save("fx_shockwave", a)
    m = 256
    x, y, r, _ = polar(m)
    rr = r / 0.5
    bump = np.exp(-((rr - 0.82) / 0.09) ** 2)                 # выпуклость кольца
    nm = img.height_to_normal(bump, 14.0, wrap=False)
    img.write_png(os.path.join(OUT, "fx_shockwave_normal.png"), np.concatenate([nm, np.clip(bump * 1.4, 0, 1)[..., None]], -1),
                  srgb=False)


def heat_normal():
    m = 256
    h = img.fbm(m, beta=2.4, kmin=3, seed=831, aniso=(0.5, 1.0))
    nm = img.height_to_normal(h, 6.0)
    img.write_png(os.path.join(OUT, "fx_heat_normal.png"), nm, srgb=False, alpha=False)


def trail_fire():
    h, w = 128, 512
    v, u = img.grid(h, w)
    fib = img.fbm(h, w, beta=2.2, kmin=2, seed=841, aniso=(1.0, 0.12))    # волокна вдоль U
    fib2 = img.fbm(h, w, beta=1.8, kmin=6, seed=842, aniso=(1.0, 0.25))
    across = np.exp(-((v - 0.5) / 0.22) ** 2)
    edge = img.smoothstep(0.0, 0.18, 0.5 - np.abs(v - 0.5))
    a = np.clip((fib * 0.7 + fib2 * 0.5) * across * 1.4 - 0.15, 0, 1) * edge
    save("fx_trail_fire", np.clip(a * 1.2, 0, 1), a)


def main():
    os.makedirs(OUT, exist_ok=True)
    ember()
    flare()
    shockwave()
    heat_normal()
    trail_fire()


main()
