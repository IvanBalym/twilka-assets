"""Процедурные 2D-текстуры на numpy (внутри Blender): тайлящийся шум, ячейки, SDF-рисование, PNG.

Соглашение: массивы (H, W[, C]) float32, строка 0 — НИЗ картинки (как bpy Image.pixels и UV),
поэтому ось v растёт вверх — normal-карты получаются в OpenGL-конвенции (Y+) без переворотов.
Всё детерминировано: генераторы принимают seed.
"""
import os

import bpy
import numpy as np


# --- запись ------------------------------------------------------------------

def write_png(path, arr, srgb=True, alpha=True):
    """arr: (H, W) серый или (H, W, 3|4). srgb=False — данные (normal, маски) без гамма-кодирования."""
    a = np.asarray(arr, dtype=np.float32)
    if a.ndim == 2:
        a = np.stack([a, a, a], -1)
    h, w = a.shape[:2]
    if a.shape[2] == 3:
        a = np.concatenate([a, np.ones((h, w, 1), np.float32)], -1)
    a = np.clip(a, 0, 1)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    name = "_img_" + os.path.basename(path)
    img = bpy.data.images.new(name, w, h, alpha=alpha, float_buffer=False)
    img.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
    img.pixels.foreach_set(a.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    print("png", os.path.relpath(path), f"{w}x{h}")


def read_png(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)


# --- координаты и шум ----------------------------------------------------------

def grid(h, w=None):
    """Координаты центров пикселей в [0, 1): (v, u)."""
    w = w or h
    v, u = np.meshgrid((np.arange(h) + 0.5) / h, (np.arange(w) + 0.5) / w, indexing="ij")
    return v.astype(np.float32), u.astype(np.float32)


def freqs(h, w):
    ky = np.fft.fftfreq(h) * h
    kx = np.fft.fftfreq(w) * w
    KY, KX = np.meshgrid(ky, kx, indexing="ij")
    return KY, KX


def fbm(h, w=None, beta=2.0, kmin=1.0, kmax=None, seed=0, aniso=(1.0, 1.0)):
    """Тайлящийся фрактальный шум: белый шум в частотной области со спадом 1/k^(beta/2).
    aniso=(sy, sx) — множители частот по осям: (7, 1) — узор вытянут по вертикали (струи водопада),
    (0.1, 1) — по горизонтали.
    Возвращает (H, W) в [0, 1]."""
    w = w or h
    rng = np.random.default_rng(seed)
    KY, KX = freqs(h, w)
    k = np.sqrt((KY * aniso[0]) ** 2 + (KX * aniso[1]) ** 2)
    amp = np.where(k >= kmin, (np.maximum(k, 1e-6)) ** (-beta / 2), 0.0)
    if kmax:
        amp *= np.exp(-(k / kmax) ** 2)
    spec = amp * np.exp(2j * np.pi * rng.random((h, w)))
    n = np.real(np.fft.ifft2(spec))
    n = (n - n.min()) / max(n.max() - n.min(), 1e-9)
    return n.astype(np.float32)


def fbm_loop(h, frames, beta=2.0, kmin=1.0, kmax=None, seed=0, speed=(1, 2), w=None):
    """Тайлящийся шум, плавно меняющийся по кадрам и зацикленный: каждая частота вращает фазу
    на целое число оборотов за весь цикл. Возвращает список (H, W) в общей нормировке."""
    w = w or h
    rng = np.random.default_rng(seed)
    KY, KX = freqs(h, w)
    k = np.sqrt(KY ** 2 + KX ** 2)
    amp = np.where(k >= kmin, (np.maximum(k, 1e-6)) ** (-beta / 2), 0.0)
    if kmax:
        amp *= np.exp(-(k / kmax) ** 2)
    ph = 2 * np.pi * rng.random((h, w))
    m = rng.integers(speed[0], speed[1] + 1, (h, w)) * np.where(rng.random((h, w)) < 0.5, -1, 1)
    out = [np.real(np.fft.ifft2(amp * np.exp(1j * (ph + 2 * np.pi * m * f / frames)))) for f in range(frames)]
    lo = min(o.min() for o in out)
    hi = max(o.max() for o in out)
    return [((o - lo) / (hi - lo)).astype(np.float32) for o in out]


def worley(h, cells, seed=0, w=None, jitter=1.0):
    """Тайлящиеся ячейки Вороного: (F1, F2) расстояния в долях клетки, (H, W)."""
    w = w or h
    rng = np.random.default_rng(seed)
    pts = (0.5 + (rng.random((cells, cells, 2)) - 0.5) * jitter).astype(np.float32)
    v, u = grid(h, w)
    cv, cu = v * cells, u * cells
    iv, iu = np.floor(cv).astype(int), np.floor(cu).astype(int)
    f1 = np.full((h, w), 9.0, np.float32)
    f2 = np.full((h, w), 9.0, np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            jy, jx = iv + dy, iu + dx
            p = pts[jy % cells, jx % cells]
            d = np.sqrt((jy + p[..., 0] - cv) ** 2 + (jx + p[..., 1] - cu) ** 2)
            f2 = np.where(d < f1, f1, np.minimum(f2, d))
            f1 = np.minimum(f1, d)
    return f1, f2


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def blur_wrap(a, r=1):
    """Простое тайлящееся размытие (box, r проходов 3×3)."""
    for _ in range(r):
        a = sum(np.roll(np.roll(a, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1)) / 9.0
    return a


def height_to_normal(hgt, strength, wrap=True):
    """Карта высот (H, W) → normal OpenGL (H, W, 3) в [0, 1]; strength — масштаб уклона."""
    if wrap:
        dx = (np.roll(hgt, -1, 1) - np.roll(hgt, 1, 1)) * 0.5
        dy = (np.roll(hgt, -1, 0) - np.roll(hgt, 1, 0)) * 0.5
    else:
        dy, dx = np.gradient(hgt)
    n = np.stack([-dx * strength, -dy * strength, np.ones_like(hgt)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


# --- SDF-рисование (для VFX, рун, капель) --------------------------------------

def sd_segment(v, u, a, b):
    """Расстояние от точек (v, u) до отрезка a→b (координаты (u, v) в тех же единицах)."""
    pu, pv = u - a[0], v - a[1]
    bu, bv = b[0] - a[0], b[1] - a[1]
    t = np.clip((pu * bu + pv * bv) / max(bu * bu + bv * bv, 1e-12), 0, 1)
    return np.sqrt((pu - bu * t) ** 2 + (pv - bv * t) ** 2)


def stroke(d, width, soft):
    """Линия по SDF: 1 внутри ширины, мягкий край soft."""
    return 1.0 - smoothstep(width * 0.5, width * 0.5 + soft, d)


def atlas(frames, cols):
    """Склеить кадры (список (h, w[, c])) в сетку cols × rows; кадр 0 — верхний левый."""
    rows = (len(frames) + cols - 1) // cols
    h, w = frames[0].shape[:2]
    c = frames[0].shape[2:] if frames[0].ndim == 3 else ()
    out = np.zeros((rows * h, cols * w) + c, np.float32)
    for i, f in enumerate(frames):
        r, cc = divmod(i, cols)
        y0 = (rows - 1 - r) * h      # строка 0 массива — низ картинки
        out[y0:y0 + h, cc * w:(cc + 1) * w] = f
    return out
