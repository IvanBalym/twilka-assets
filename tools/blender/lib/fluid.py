"""Детерминированный 3D-решатель дыма и огня (numpy) и объёмный рендер в флипбук.

Без Blender и Mantaflow: одинаковый результат при каждом запуске (правило репо), полный контроль.

Решатель (Stam, stable fluids, сетка с совмещёнными узлами, ось 0 = z вверх, 1 = y, 2 = x):
  адвекция полу-Лагранжем (трилинейно), плавучесть α·T − β·ρ, удержание завихрённости,
  проекция давления Якоби (границы открытые), источник расширения для взрывов,
  остывание температуры и рассеяние плотности. Адвектируются ещё три поля координат (uvw) —
  по ним рендер берёт шум детали: мелкие клубы «едут» вместе с дымом, а не скользят.

Рендер — ортографически вдоль +y (вид сбоку, как спрайт-билборд):
  свет сверху-слева с самозатенением (накопленная плотность по лучу), окружающий свет,
  накопление спереди назад. Каналы флипбука (PNG «_pack», данные, а не цвет):
    R — освещённость дыма (серый), G — свечение (температура × плотность), B — толщина (оптическая
    глубина, для эрозии-растворения), A — покрытие.
"""
import math

import numpy as np


def _sample(f, z, y, x):
    """Трилинейная выборка поля f (nz, ny, nx) в дробных индексах (любой формы), края — клэмп."""
    nz, ny, nx = f.shape
    z = np.clip(z, 0, nz - 1.001)
    y = np.clip(y, 0, ny - 1.001)
    x = np.clip(x, 0, nx - 1.001)
    z0 = z.astype(np.int32)
    y0 = y.astype(np.int32)
    x0 = x.astype(np.int32)
    fz, fy, fx = z - z0, y - y0, x - x0
    flat = f.ravel()
    sy, sz = nx, nx * ny
    i = z0 * sz + y0 * sy + x0

    def g(o):
        return flat[i + o]
    c00 = g(0) * (1 - fx) + g(1) * fx
    c01 = g(sy) * (1 - fx) + g(sy + 1) * fx
    c10 = g(sz) * (1 - fx) + g(sz + 1) * fx
    c11 = g(sz + sy) * (1 - fx) + g(sz + sy + 1) * fx
    c0 = c00 * (1 - fy) + c01 * fy
    c1 = c10 * (1 - fy) + c11 * fy
    return c0 * (1 - fz) + c1 * fz


def _sample_wrap(f, z, y, x):
    """То же с заворотом (тайлящийся шум)."""
    n = f.shape[0]
    z0 = np.floor(z).astype(np.int32)
    y0 = np.floor(y).astype(np.int32)
    x0 = np.floor(x).astype(np.int32)
    fz, fy, fx = z - z0, y - y0, x - x0
    z0, y0, x0 = z0 % n, y0 % n, x0 % n
    z1, y1, x1 = (z0 + 1) % n, (y0 + 1) % n, (x0 + 1) % n

    def g(a, b, c):
        return f[a, b, c]
    c0 = (g(z0, y0, x0) * (1 - fx) + g(z0, y0, x1) * fx) * (1 - fy) + (g(z0, y1, x0) * (1 - fx) + g(z0, y1, x1) * fx) * fy
    c1 = (g(z1, y0, x0) * (1 - fx) + g(z1, y0, x1) * fx) * (1 - fy) + (g(z1, y1, x0) * (1 - fx) + g(z1, y1, x1) * fx) * fy
    return c0 * (1 - fz) + c1 * fz


def value_noise(n, seed):
    """Тайлящийся шум n³: два октава гладкого шума из случайной решётки."""
    rng = np.random.default_rng(seed)
    out = np.zeros((n, n, n), np.float32)
    amp, tot = 1.0, 0.0
    for cells in (n // 8, n // 4):
        g = rng.random((cells, cells, cells)).astype(np.float32)
        k = np.arange(n, dtype=np.float32) * cells / n
        zz, yy, xx = np.meshgrid(k, k, k, indexing="ij")
        # smoothstep внутри ячейки — без «ромбов» трилинейки
        def sm(t):
            f = t - np.floor(t)
            return np.floor(t) + f * f * (3 - 2 * f)
        out += amp * _sample_wrap(g, sm(zz), sm(yy), sm(xx))
        tot += amp
        amp *= 0.5
    out /= tot
    return (out - out.min()) / (out.max() - out.min() + 1e-6)


class Smoke:
    def __init__(self, n=(96, 80, 80), dx=1.0, seed=0):
        self.shape = n
        self.u = np.zeros(n, np.float32)     # x
        self.v = np.zeros(n, np.float32)     # y
        self.w = np.zeros(n, np.float32)     # z (вверх)
        self.rho = np.zeros(n, np.float32)
        self.T = np.zeros(n, np.float32)
        self.fuel = np.zeros(n, np.float32)
        self.expand = np.zeros(n, np.float32)
        nz, ny, nx = n
        self.Z, self.Y, self.X = np.meshgrid(np.arange(nz, dtype=np.float32), np.arange(ny, dtype=np.float32),
                                             np.arange(nx, dtype=np.float32), indexing="ij")
        self.uvw = [self.Z.copy(), self.Y.copy(), self.X.copy()]
        self.rng = np.random.default_rng(seed)
        self.p = np.zeros(n, np.float32)
        self.time = 0.0

    # --- источники ---
    def sphere(self, c, r):
        cz, cy, cx = c
        d = np.sqrt((self.Z - cz) ** 2 + (self.Y - cy) ** 2 + (self.X - cx) ** 2)
        return np.clip(1 - d / r, 0, 1) ** 0.7, d

    def smooth_noise(self, scale=0.12, seed=0):
        """Гладкий шум на сетке (0..1): клочья топлива и возмущения, без покадровой «соли»."""
        if not hasattr(self, "_vn"):
            self._vn = value_noise(32, int(self.rng.integers(1 << 30)))
        n = self._vn.shape[0]
        o = seed * 7.31
        return _sample_wrap(self._vn, (self.Z * scale + o) % n, (self.Y * scale + o * 1.7) % n,
                            (self.X * scale + o * 2.3) % n)

    def perturb(self, amp, scale=0.08):
        """Вихревое возмущение скорости (ротор шумового потенциала) — ломает симметрию."""
        a = self.smooth_noise(scale, 1)
        b = self.smooth_noise(scale, 2)
        c = self.smooth_noise(scale, 3)
        g = np.gradient
        self.u += amp * (g(c, axis=1) - g(b, axis=0)) / scale
        self.v += amp * (g(a, axis=0) - g(c, axis=2)) / scale
        self.w += amp * (g(b, axis=2) - g(a, axis=1)) / scale

    def add(self, c, r, rho=0.0, T=0.0, fuel=0.0, expand=0.0, vel=(0, 0, 0), radial=0.0, noise=0.0,
            noise_scale=0.25):
        m, d = self.sphere(c, r)
        if noise:
            m = m * np.clip(1 - noise + noise * 2 * self.smooth_noise(noise_scale, 5), 0, 2)
        self.rho += rho * m
        self.T = np.maximum(self.T, T * m)
        self.fuel += fuel * m
        self.expand += expand * m
        if any(vel):
            self.w += vel[0] * m
            self.v += vel[1] * m
            self.u += vel[2] * m
        if radial:
            cz, cy, cx = c
            inv = 1.0 / np.maximum(d, 1e-3)
            self.w += radial * m * (self.Z - cz) * inv
            self.v += radial * m * (self.Y - cy) * inv
            self.u += radial * m * (self.X - cx) * inv

    # --- шаг ---
    def _advect(self, fields, dt):
        z = self.Z - dt * self.w
        y = self.Y - dt * self.v
        x = self.X - dt * self.u
        return [_sample(f, z, y, x) for f in fields]

    def _curl(self):
        g = np.gradient
        dw_dy, dw_dx = g(self.w, axis=1), g(self.w, axis=2)
        dv_dz, dv_dx = g(self.v, axis=0), g(self.v, axis=2)
        du_dz, du_dy = g(self.u, axis=0), g(self.u, axis=1)
        return dw_dy - dv_dz, du_dz - dw_dx, dv_dx - du_dy   # ωx, ωy, ωz

    def _confine(self, eps, dt):
        ox, oy, oz = self._curl()
        mag = np.sqrt(ox * ox + oy * oy + oz * oz)
        gz, gy, gx = np.gradient(mag)
        ln = np.sqrt(gx * gx + gy * gy + gz * gz) + 1e-6
        nx_, ny_, nz_ = gx / ln, gy / ln, gz / ln
        # f = ε (N × ω)
        fx = ny_ * oz - nz_ * oy
        fy = nz_ * ox - nx_ * oz
        fz = nx_ * oy - ny_ * ox
        # только там, где есть дым/огонь: в пустоте удержание раскачивает шум
        m = np.clip((self.rho + self.T) * 4, 0, 1)
        fx, fy, fz = fx * m, fy * m, fz * m
        self.u += dt * eps * fx
        self.v += dt * eps * fy
        self.w += dt * eps * fz

    def _project(self, iters):
        u, v, w = self.u, self.v, self.w
        div = np.zeros_like(u)
        div[1:-1, 1:-1, 1:-1] = 0.5 * (u[1:-1, 1:-1, 2:] - u[1:-1, 1:-1, :-2] + v[1:-1, 2:, 1:-1] - v[1:-1, :-2, 1:-1]
                                       + w[2:, 1:-1, 1:-1] - w[:-2, 1:-1, 1:-1])
        div -= self.expand                    # расширение: давление выталкивает наружу
        p = self.p
        for _ in range(iters):
            p[1:-1, 1:-1, 1:-1] = (p[1:-1, 1:-1, 2:] + p[1:-1, 1:-1, :-2] + p[1:-1, 2:, 1:-1] + p[1:-1, :-2, 1:-1]
                                   + p[2:, 1:-1, 1:-1] + p[:-2, 1:-1, 1:-1] - div[1:-1, 1:-1, 1:-1]) / 6.0
        self.u[1:-1, 1:-1, 1:-1] -= 0.5 * (p[1:-1, 1:-1, 2:] - p[1:-1, 1:-1, :-2])
        self.v[1:-1, 1:-1, 1:-1] -= 0.5 * (p[1:-1, 2:, 1:-1] - p[1:-1, :-2, 1:-1])
        self.w[1:-1, 1:-1, 1:-1] -= 0.5 * (p[2:, 1:-1, 1:-1] - p[:-2, 1:-1, 1:-1])

    def _smooth_vel(self, k):
        """Лёгкая вязкость: гасит шахматную моду давления совмещённой сетки (полосы в огне)."""
        for f in (self.u, self.v, self.w):
            lap = np.zeros_like(f)
            lap[1:-1, 1:-1, 1:-1] = (f[2:, 1:-1, 1:-1] + f[:-2, 1:-1, 1:-1] + f[1:-1, 2:, 1:-1] + f[1:-1, :-2, 1:-1]
                                     + f[1:-1, 1:-1, 2:] + f[1:-1, 1:-1, :-2]) / 6.0 - f[1:-1, 1:-1, 1:-1]
            f += k * lap

    def _turbulence(self, amp, scale, dt):
        """Дрейфующий curl-шум, только внутри дыма/огня: клубы и завихрения мельче сетки вихрей."""
        n = self._vn.shape[0] if hasattr(self, "_vn") else None
        if n is None:
            self.smooth_noise()
            n = self._vn.shape[0]
        t = self.time * 0.6
        fields = []
        for k, (oz, oy, ox) in enumerate(((0.0, 11.3, 23.7), (31.1, 5.2, 17.9), (13.4, 29.8, 3.3))):
            fields.append(_sample_wrap(self._vn, (self.Z * scale + oz - t) % n, (self.Y * scale + oy) % n,
                                       (self.X * scale + ox + t * 0.5) % n))
        a, b, c = fields
        g = np.gradient
        m = np.clip((self.rho + self.T) * 3, 0, 1) * amp * dt / scale
        self.u += m * (g(c, axis=1) - g(b, axis=0))
        self.v += m * (g(a, axis=0) - g(c, axis=2))
        self.w += m * (g(b, axis=2) - g(a, axis=1))

    def step(self, dt=1.0, buoy=(0.12, 0.02), vort=0.35, cool=0.06, fade=0.004, burn=0.12, burn_heat=1.6,
             burn_smoke=0.6, burn_expand=3.0, drag=0.0, iters=30, visc=0.25, turb=0.0, turb_scale=0.12,
             uvw_relax=0.02):
        self.time += dt
        # горение топлива: тепло, дым и расширение газа (раздувает огненный шар)
        if burn:
            b = np.minimum(self.fuel, burn * dt * (self.fuel > 0.02))
            self.fuel -= b
            self.T = np.minimum(self.T + b * burn_heat, 1.5)
            self.rho += b * burn_smoke
            self.expand += b * burn_expand
        a, bb = buoy
        self.w += dt * (a * self.T - bb * self.rho)
        if vort:
            self._confine(vort, dt)
        if turb:
            self._turbulence(turb, turb_scale, dt)
        if drag:
            k = 1 - drag * dt
            self.u *= k
            self.v *= k
            self.w *= k
        if visc:
            self._smooth_vel(visc)
        self._project(iters)
        self.expand *= 0.0
        f = self._advect([self.u, self.v, self.w, self.rho, self.T, self.fuel] + self.uvw, dt)
        self.u, self.v, self.w, self.rho, self.T, self.fuel = f[:6]
        self.uvw = f[6:]
        if uvw_relax:
            # координаты деталей не растягиваются до «трещин»: медленно возвращаем к исходным
            k = uvw_relax * dt
            self.uvw = [q * (1 - k) + base * k for q, base in zip(self.uvw, (self.Z, self.Y, self.X))]
        self.T *= math.exp(-cool * dt)
        self.rho *= 1 - fade * dt
        # гасим у границ — дым не упирается в стенки
        for ax in range(3):
            n = self.shape[ax]
            ramp = np.minimum(np.arange(n), np.arange(n)[::-1]).astype(np.float32)
            ramp = np.clip(ramp / 4.0, 0, 1)
            shp = [1, 1, 1]
            shp[ax] = n
            r = ramp.reshape(shp)
            self.rho *= r
            self.T *= r


class Renderer:
    """Объёмный рендер кадров в одну и ту же рамку (кадр флипбука)."""

    def __init__(self, sim, px, box, sigma=0.9, light=(0.5, 0.85), ambient=0.32, detail=0.55,
                 detail_freq=0.18, seed=0, emit_curve=(0.25, 1.0), depth_step=1.0):
        """box — (z0, z1, x0, x1) в клетках: какую часть сетки кадрирует флипбук (квадрат)."""
        self.sim = sim
        self.px = px
        self.box = box
        self.sigma = sigma
        self.light = light
        self.ambient = ambient
        self.detail = detail
        self.freq = detail_freq
        self.noise = value_noise(32, seed)
        self.emit_curve = emit_curve
        nz, ny, nx = sim.shape
        z0, z1, x0, x1 = box
        zs = np.linspace(z1, z0, px, dtype=np.float32)          # строки сверху вниз
        xs = np.linspace(x0, x1, px, dtype=np.float32)
        ys = np.arange(0, ny, depth_step, dtype=np.float32)
        self.ds = depth_step
        self.ZZ, self.XX = np.meshgrid(zs, xs, indexing="ij")
        self.ys = ys

    def _lightmap(self, rho):
        """Пропускание света сверху-слева: по слоям z сверху вниз со сдвигом по x."""
        nz = rho.shape[0]
        T = np.ones_like(rho)
        acc = np.zeros(rho.shape[1:], np.float32)
        sx = self.light[0] / max(self.light[1], 1e-3)       # сдвиг по x на слой z (дробный — без ступенек)
        for z in range(nz - 2, -1, -1):
            acc = acc + rho[z + 1] * self.sigma
            sh = np.empty_like(acc)
            sh[:, 1:] = acc[:, :-1]
            sh[:, 0] = 0
            acc = acc * (1 - sx) + sh * sx
            T[z] = np.exp(-acc)
        return T

    def frame(self, emit_scale):
        s = self.sim
        rho = s.rho
        lit = self.ambient + (1 - self.ambient) * self._lightmap(rho)
        lo, hi = self.emit_curve
        heat = np.clip((s.T - lo) / (hi - lo), 0, 1)
        emis = heat ** 1.6 * np.clip(rho * 2 + 0.25 * (s.T > lo), 0, 1.5)
        C = np.zeros(self.ZZ.shape, np.float32)
        E = np.zeros_like(C)
        D = np.zeros_like(C)
        Tv = np.ones_like(C)
        n = self.noise.shape[0]
        for y in self.ys:
            Y = np.full_like(self.ZZ, y)
            d = _sample(rho, self.ZZ, Y, self.XX)
            if d.max() < 1e-4:
                continue
            uz, uy, ux = (_sample(f, self.ZZ, Y, self.XX) for f in s.uvw)
            nn = _sample_wrap(self.noise, uz * self.freq % n, uy * self.freq % n, ux * self.freq % n)
            nn2 = _sample_wrap(self.noise, uz * self.freq * 2.7 % n, uy * self.freq * 2.7 % n, ux * self.freq * 2.7 % n)
            det = (nn * 0.65 + nn2 * 0.35)
            d = d * np.clip(1 - self.detail + self.detail * 2.0 * det, 0, 2)
            l = _sample(lit, self.ZZ, Y, self.XX)
            e = _sample(emis, self.ZZ, Y, self.XX) * np.clip(0.88 + 0.24 * det, 0, 1.2)
            a = 1 - np.exp(-self.sigma * d * self.ds)
            C += Tv * a * l
            E += Tv * e * self.ds
            D += d * self.ds
            Tv *= 1 - a
        A = 1 - Tv
        R = C / np.maximum(A, 1e-4)
        return R, E * emit_scale, D, A


def crop_frames(frames, px, margin=0.06, thresh=0.02):
    """Общая квадратная рамка по покрытию всех кадров (центр по x, низ/верх — по факту),
    затем уменьшение до px. Возвращает кадры и рамку в долях исходного кадра."""
    A = np.max([f[3] for f in frames], axis=0)
    rows = np.where(A.max(1) > thresh)[0]
    cols = np.where(A.max(0) > thresh)[0]
    n = A.shape[0]
    r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    side = int(max(r1 - r0, c1 - c0) * (1 + 2 * margin))
    side = min(side, n)
    cr, cc = (r0 + r1) // 2, (c0 + c1) // 2
    r0 = int(np.clip(cr - side // 2, 0, n - side))
    c0 = int(np.clip(cc - side // 2, 0, n - side))
    idx = (np.arange(px) + 0.5) * side / px - 0.5
    out = []
    for f in frames:
        res = []
        for ch in f:
            sub = ch[r0:r0 + side, c0:c0 + side]
            # билинейно с предварительным размытием-усреднением (без алиасинга)
            k = max(1, int(side / px))
            if k > 1:
                hh = (sub.shape[0] // k) * k
                sub2 = sub[:hh, :hh].reshape(hh // k, k, hh // k, k).mean((1, 3))
                ii = (np.arange(px) + 0.5) * (hh // k) / px - 0.5
            else:
                sub2, ii = sub, idx
            ii = np.clip(ii, 0, sub2.shape[0] - 1.001)
            i0 = ii.astype(int)
            t = ii - i0
            a = sub2[i0][:, i0] * (1 - t)[None, :] + sub2[i0][:, i0 + 1] * t[None, :]
            b = sub2[i0 + 1][:, i0] * (1 - t)[None, :] + sub2[i0 + 1][:, i0 + 1] * t[None, :]
            res.append(a * (1 - t)[:, None] + b * t[:, None])
        out.append(tuple(res))
    return out, (r0 / n, c0 / n, side / n)


def pack_sheet(frames, cols, e_norm=None, d_norm=None):
    """frames — [(R, E, D, A)] → RGBA (H, W, 4) сеткой cols×rows; E и D нормируются по всему листу."""
    if e_norm is None:
        e_norm = max(np.percentile(f[1], 99.7) for f in frames) + 1e-6
    if d_norm is None:
        d_norm = max(np.percentile(f[2], 99.5) for f in frames) + 1e-6
    px = frames[0][0].shape[0]
    rows = math.ceil(len(frames) / cols)
    out = np.zeros((rows * px, cols * px, 4), np.float32)
    for i, (R, E, D, A) in enumerate(frames):
        r, c = divmod(i, cols)
        tile = np.stack([np.clip(R, 0, 1), np.clip(E / e_norm, 0, 1) ** 0.8, np.clip(D / d_norm, 0, 1) ** 0.6,
                         np.clip(A, 0, 1)], -1)
        out[r * px:(r + 1) * px, c * px:(c + 1) * px] = tile
    # кадры и строки шли сверху вниз; PNG-запись (img.write_png) считает строку 0 низом
    return np.flipud(out), float(e_norm), float(d_norm)
