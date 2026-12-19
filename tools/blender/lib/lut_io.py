"""LUT .cube (raw/lut, tools/blender/lut.py) на готовом кадре и листы «кадр | реф» для превью.

Картинки — массивы img.read_png, перевёрнутые в обычный порядок строк (сверху вниз): flip() на входе
и на выходе, потому что Blender хранит пиксели снизу вверх.
"""
import numpy as np

import img


def read_cube(path):
    rows, n = [], 0
    for line in open(path, encoding="ascii"):
        p = line.split()
        if not p or p[0].startswith("#") or p[0] in ("TITLE", "DOMAIN_MIN", "DOMAIN_MAX"):
            continue
        if p[0] == "LUT_3D_SIZE":
            n = int(p[1])
            continue
        rows.append([float(v) for v in p])
    return np.array(rows).reshape(n, n, n, 3)          # [b, g, r]


def apply_cube(rgb, lut):
    """Трилинейная выборка: sRGB 0..1 → sRGB 0..1 (так LUT применяется в игре, после тонмаппинга)."""
    n = lut.shape[0]
    x = np.clip(rgb, 0, 1) * (n - 1)
    i0 = np.minimum(np.floor(x).astype(int), n - 2)
    f = x - i0
    out = np.zeros_like(rgb)
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                w = (f[..., 0] if dr else 1 - f[..., 0]) * (f[..., 1] if dg else 1 - f[..., 1]) \
                    * (f[..., 2] if db else 1 - f[..., 2])
                out += w[..., None] * lut[i0[..., 2] + db, i0[..., 1] + dg, i0[..., 0] + dr]
    return out


def read_rgb(path):
    return img.read_png(path)[::-1, :, :3].astype(np.float64)


def write_rgb(path, a):
    img.write_png(path, np.asarray(a)[::-1].astype(np.float32), alpha=False)


def fit(a, h, w=None):
    """Масштаб к высоте h (ближайший сосед); w — обрезать по центру до ширины."""
    ys = (np.arange(h) * a.shape[0] / h).astype(int)
    ww = int(a.shape[1] * h / a.shape[0])
    xs = (np.arange(ww) * a.shape[1] / ww).astype(int)
    a = a[ys][:, xs]
    if w and a.shape[1] > w:
        x0 = (a.shape[1] - w) // 2
        a = a[:, x0:x0 + w]
    return a


def side_by_side(tiles, h, gap=6):
    tiles = [fit(t, h) for t in tiles]
    out = []
    for t in tiles:
        out += [t, np.ones((h, gap, 3))]
    return np.concatenate(out[:-1], 1)
