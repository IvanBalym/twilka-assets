"""Симулятор эффектов из raw/fx/effects/<id>.json — эталон поведения для игры и для превью.

Без bpy: чистый Python, детерминированно (seed от id эффекта и имени слоя). Игра повторяет ту же
логику в своей системе частиц (docs/VFX.md); превью (preview_fx.py) рисует ровно то, что здесь
насчитано. Координаты эффекта — как в игре: Y вверх, метры, секунды.

Эффект:
  duration, path (снаряд: from/to/t0/t1/arc_m), events {имя: t}, ramps {имя: [[g, "#hex", hdr], ...]},
  emitters [...], lights [...], shake [...], decals [...].
Слой (emitter):
  type        billboard (по умолчанию) | ground (плоско на земле) | ribbon (лента за точкой) |
              beam (полоса от частицы к path.to при beam: "path", иначе на length [мин, макс] вдоль dir;
              ширина — size; uv_along: u — текстура идёт по U и тайлится (fx_beam), v — по V целиком (молния);
              scroll — скорость сдвига U, end_jitter — дрожание конца)
  attach      world | projectile | <событие> (точка снаряда в момент события)
  texture     имя PNG в raw/fx (или raw/decal); flipbook: "life" — кадры за жизнь частицы,
              frame_range [a, b]; "random" — случайный кадр
  shader      fire (pack: дым + свечение по градиенту) | smoke (pack без свечения) | add (аддитивный
              серый спрайт × цвет) | decal
  blend       alpha (премультиплицированный: свечение добавляется поверх) | add
  spawn       {"rate": в секунду, "t": [от, до]} и/или {"burst": [[t, n], ...]} (t — от момента attach)
  life, size, speed, rotation, spin — [мин, макс]; *_curve — [[доля жизни, множитель], ...]
  shape       {"sphere": r} | {"disc": r} (на земле) | {"box": [x, y, z]} ; dir: random | up | down | hemi |
              radial | [x, y, z]; sway [м/с, рад/с] — покачивание; flutter — «переворот» листа (ширина × |cos|);
              seed_from — имя слоя, с чьим потоком случайных чисел совпасть (те же точки рождения)
  spread      конус вокруг dir, градусы; inherit — доля скорости снаряда; gravity (м/с², вниз +),
  drag (1/с), buoyancy (м/с² вверх), stretch (растяжение по скорости, с), bounce (отскок от земли)
  color — ключ палитры свечения "fire_orange" / "fire_orange.edge" или "#hex" (белый жар ядра);
  ramp — имя градиента из style.json → emissive.ramps (g = G-канал × temp_curve);
  smoke — имя из emissive.smoke (тень, свет) для дыма pack-флипбуков; intensity (HDR), intensity_curve, alpha_curve,
  erosion_curve (порог по B-каналу), temp_curve (множитель G перед градиентом)
"""
import json
import math
import os
import random
import zlib

FPS_SIM = 60


def hex_rgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]   # линейный


def curve(pts, t, default=1.0):
    if not pts:
        return default
    if t <= pts[0][0]:
        return pts[0][1]
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t <= t1:
            k = (t - t0) / max(t1 - t0, 1e-9)
            k = k * k * (3 - 2 * k) if len(pts) > 2 else k
            return v0 + (v1 - v0) * k
    return pts[-1][1]


def ramp(stops, g):
    """[[g, '#hex', hdr], ...] → линейный цвет × hdr."""
    g = min(max(g, 0.0), 1.0)
    prev = stops[0]
    for s in stops:
        if g <= s[0]:
            k = (g - prev[0]) / max(s[0] - prev[0], 1e-9)
            a, b = hex_rgb(prev[1]), hex_rgb(s[1])
            i = prev[2] + (s[2] - prev[2]) * k
            return [(a[j] + (b[j] - a[j]) * k) * i for j in range(3)]
        prev = s
    c = hex_rgb(stops[-1][1])
    return [x * stops[-1][2] for x in c]


def v_add(a, b):
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]


def v_mul(a, k):
    return [a[0] * k, a[1] * k, a[2] * k]


def v_len(a):
    return math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)


def v_norm(a):
    n = v_len(a)
    return [a[0] / n, a[1] / n, a[2] / n] if n > 1e-9 else [0.0, 1.0, 0.0]


class Effect:
    def __init__(self, path_or_dict, fx_root=None, style=None):
        self.data = json.load(open(path_or_dict, encoding="utf-8")) if isinstance(path_or_dict, str) else path_or_dict
        self.style = style or {}
        self.id = self.data["id"]
        self.fx_root = fx_root
        meta = os.path.join(fx_root, "fx_flipbooks.json") if fx_root else None
        self.books = json.load(open(meta, encoding="utf-8")) if meta and os.path.exists(meta) else {}
        self.events = dict(self.data.get("events", {}))
        p = self.data.get("path")
        if p:
            self.events.setdefault("launch", p["t0"])
            self.events.setdefault("impact", p["t1"])
        self.parts = {}          # имя слоя → список частиц
        self.ribbons = {}
        self.t = 0.0
        # seed_from: тот же поток случайных чисел, что у другого слоя (капля и её шлепок в одной точке)
        self.rngs = {e["name"]: random.Random(zlib.crc32((self.id + e.get("seed_from", e["name"])).encode()))
                     for e in self.data["emitters"]}
        self.acc = {e["name"]: 0.0 for e in self.data["emitters"]}
        self.bursts_done = {e["name"]: set() for e in self.data["emitters"]}
        self.peak = 0

    def color(self, spec):
        """'#hex' | 'палитра' | 'палитра.edge' | 'tint:<vegetation_tints>' | 'albedo:<albedo_colors>' → линейный rgb."""
        if spec.startswith("#"):
            return hex_rgb(spec)
        if spec.startswith("tint:"):
            return hex_rgb(self.style["vegetation_tints"][spec[5:]])
        if spec.startswith("albedo:"):
            return hex_rgb(self.style["albedo_colors"][spec[7:]])
        key, _, part = spec.partition(".")
        return hex_rgb(self.style["emissive"]["palette"][key][part or "core"])

    def ramp_stops(self, name):
        return self.style["emissive"]["ramps"][name]

    def _beam_end(self, e, p):
        """Луч (type beam): от позиции частицы к path.to (beam: "path") или на length вдоль dir."""
        if e.get("type") != "beam":
            return None
        if e.get("beam") == "path":
            to = list(self.data["path"]["to"])
            j = e.get("end_jitter", 0.0)
            if j:
                k = p["seed"] * 40 + self.t * 37
                to = [to[0] + j * math.sin(k), to[1] + j * math.sin(k * 1.3), to[2] + j * math.cos(k)]
            return to
        return v_add(p["p"], v_mul(p["d"], p["length"]))

    # --- траектория снаряда ---
    def projectile(self, t):
        p = self.data.get("path")
        if not p:
            return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
        s = min(max((t - p["t0"]) / (p["t1"] - p["t0"]), 0.0), 1.0)
        a, b = p["from"], p["to"]
        pos = [a[i] + (b[i] - a[i]) * s for i in range(3)]
        pos[1] += p.get("arc_m", 0.0) * 4 * s * (1 - s)
        w = p.get("wobble_m", 0.0)
        if w:
            pos[1] += w * math.sin(t * 23.0)
            pos[2] += w * math.cos(t * 17.0)
        dt = 1e-3
        s2 = min(max((t + dt - p["t0"]) / (p["t1"] - p["t0"]), 0.0), 1.0)
        pos2 = [a[i] + (b[i] - a[i]) * s2 for i in range(3)]
        pos2[1] += p.get("arc_m", 0.0) * 4 * s2 * (1 - s2)
        vel = [(pos2[i] - (a[i] + (b[i] - a[i]) * s) - (p.get("arc_m", 0.0) * 4 * s * (1 - s) if i == 1 else 0)) / dt
               for i in range(3)]
        return pos, vel

    def anchor(self, attach, t):
        if attach == "world":
            return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], 0.0
        if attach == "projectile":
            p = self.data["path"]
            pos, vel = self.projectile(t)
            return pos, vel, p["t0"]
        te = self.events[attach]
        pos, _ = self.projectile(te)
        pos = list(pos)
        if self.data.get("path", {}).get("ground_impact", True) and attach == "impact":
            pos[1] = 0.0
        return pos, [0.0, 0.0, 0.0], te

    # --- рождение ---
    def _dir(self, e, rng):
        d = e.get("dir", "random")
        if d == "random":
            z = rng.uniform(-1, 1)
            a = rng.uniform(0, 2 * math.pi)
            r = math.sqrt(1 - z * z)
            return [r * math.cos(a), z, r * math.sin(a)]
        if d == "hemi":
            y = rng.uniform(0.15, 1)
            a = rng.uniform(0, 2 * math.pi)
            r = math.sqrt(1 - y * y)
            return [r * math.cos(a), y, r * math.sin(a)]
        if d == "radial":
            a = rng.uniform(0, 2 * math.pi)
            return [math.cos(a), rng.uniform(0.0, 0.25), math.sin(a)]
        base = v_norm([0, 1, 0] if d == "up" else [0, -1, 0] if d == "down" else d)
        sp = math.radians(e.get("spread", 0))
        if sp:
            a = rng.uniform(0, 2 * math.pi)
            c = math.cos(rng.uniform(0, sp))
            s = math.sqrt(1 - c * c)
            helper = [1, 0, 0] if abs(base[0]) < 0.9 else [0, 0, 1]
            u = v_norm([base[1] * helper[2] - base[2] * helper[1], base[2] * helper[0] - base[0] * helper[2],
                        base[0] * helper[1] - base[1] * helper[0]])
            w = [base[1] * u[2] - base[2] * u[1], base[2] * u[0] - base[0] * u[2], base[0] * u[1] - base[1] * u[0]]
            return v_norm([base[i] * c + (u[i] * math.cos(a) + w[i] * math.sin(a)) * s for i in range(3)])
        return base

    def _spawn(self, e, t, n):
        rng = self.rngs[e["name"]]
        pos, vel, _ = self.anchor(e.get("attach", "world"), t)
        lst = self.parts.setdefault(e["name"], [])
        sh = e.get("shape", {})
        for _ in range(n):
            off = [0.0, 0.0, 0.0]
            if "sphere" in sh:
                d = self._dir({"dir": "random"}, rng)
                off = v_mul(d, sh["sphere"] * rng.random() ** (1 / 3))
            elif "disc" in sh:
                a, r = rng.uniform(0, 2 * math.pi), sh["disc"] * math.sqrt(rng.random())
                off = [math.cos(a) * r, 0.0, math.sin(a) * r]
            elif "box" in sh:
                off = [rng.uniform(-0.5, 0.5) * sh["box"][i] for i in range(3)]
            d = self._dir(e, rng)
            sp = rng.uniform(*e.get("speed", [0, 0]))
            v = v_add(v_mul(d, sp), v_mul(vel, e.get("inherit", 0.0)))
            off[1] += e.get("offset_y", 0.0)
            lst.append(dict(p=v_add(pos, off), v=v, age=0.0, life=rng.uniform(*e.get("life", [1, 1])),
                            size=rng.uniform(*e.get("size", [1, 1])), rot=rng.uniform(*e.get("rotation", [0, 0])),
                            spin=rng.uniform(*e.get("spin", [0, 0])), seed=rng.random(),
                            frame0=rng.random(), d=d,
                            length=rng.uniform(*e["length"]) if "length" in e else 0.0))

    # --- шаг ---
    def step(self, dt):
        t = self.t
        for e in self.data["emitters"]:
            if e.get("type") == "ribbon":
                continue
            _, _, t_att = self.anchor(e.get("attach", "world"), t)
            local = t - t_att
            sp = e.get("spawn", {})
            if "rate" in sp:
                a, b = sp.get("t", [0, 1e9])
                if a <= local < b and t >= t_att:
                    self.acc[e["name"]] += sp["rate"] * dt
                    n = int(self.acc[e["name"]])
                    self.acc[e["name"]] -= n
                    if n:
                        self._spawn(e, t, n)
            for i, (bt, n) in enumerate(sp.get("burst", [])):
                if i not in self.bursts_done[e["name"]] and local >= bt and t >= t_att:
                    self.bursts_done[e["name"]].add(i)
                    self._spawn(e, t, n)
            g = e.get("gravity", 0.0)
            buoy = e.get("buoyancy", 0.0)
            drag = e.get("drag", 0.0)
            bounce = e.get("bounce")
            keep = []
            for p in self.parts.get(e["name"], []):
                p["age"] += dt
                if p["age"] >= p["life"]:
                    continue
                p["v"][1] += (buoy - g) * dt
                sw = e.get("sway")
                if sw:              # покачивание (листья, снег): боковой снос по синусу
                    ph = p["seed"] * 6.283
                    p["p"][0] += sw[0] * math.sin(sw[1] * p["age"] + ph) * dt
                    p["p"][2] += sw[0] * math.cos(sw[1] * 0.8 * p["age"] + ph * 1.7) * dt
                if drag:
                    k = math.exp(-drag * dt)
                    p["v"] = v_mul(p["v"], k)
                p["p"] = v_add(p["p"], v_mul(p["v"], dt))
                if bounce is not None and p["p"][1] < 0.02:
                    p["p"][1] = 0.02
                    p["v"][1] = -p["v"][1] * bounce
                    p["v"][0] *= 0.6
                    p["v"][2] *= 0.6
                p["rot"] += p["spin"] * dt
                keep.append(p)
            self.parts[e["name"]] = keep
        # ленты: история позиций точки крепления
        for e in self.data["emitters"]:
            if e.get("type") != "ribbon":
                continue
            p = self.data["path"]
            hist = self.ribbons.setdefault(e["name"], [])
            if p["t0"] <= t <= p["t1"]:
                pos, _ = self.projectile(t)
                hist.append((t, pos))
            L = e.get("length_s", 0.25)
            fade = e.get("fade_s", 0.3)
            self.ribbons[e["name"]] = [h for h in hist if t - h[0] <= L + (fade if t > p["t1"] else 0)]
        self.t += dt
        self.peak = max(self.peak, sum(len(v) for v in self.parts.values()))

    def advance_to(self, t):
        dt = 1.0 / FPS_SIM
        while self.t < t - 1e-9:
            self.step(dt)

    # --- что рисовать в момент self.t ---
    def snapshot(self):
        out = []
        for e in self.data["emitters"]:
            if e.get("type") == "ribbon":
                continue
            book = self.books.get(e["texture"], {})
            nframes = book.get("frames", e.get("frames", 1))
            for p in self.parts.get(e["name"], []):
                lt = p["age"] / p["life"]
                size = p["size"] * curve(e.get("size_curve"), lt)
                if e.get("flipbook") == "life":
                    a, b = e.get("frame_range", [0, nframes - 1])
                    f = a + (b - a) * lt
                elif e.get("flipbook") == "random":
                    f = int(p["frame0"] * nframes)
                elif e.get("flipbook") == "fps":
                    f = (p["frame0"] * nframes + p["age"] * book.get("fps", 30)) % nframes
                else:
                    f = 0
                temp = curve(e.get("temp_curve"), lt)
                inten = e.get("intensity", 1.0) * curve(e.get("intensity_curve"), lt)
                fl = e.get("flicker", 0.0)
                if fl:
                    inten *= 1 + fl * math.sin(self.t * 31.0 + p["seed"] * 40) * math.sin(self.t * 17.0 + p["seed"] * 9)
                if e.get("ramp"):
                    rgb = v_mul(ramp(self.ramp_stops(e["ramp"]), temp), inten)
                else:
                    rgb = v_mul(self.color(e.get("color", "#ffffff")), inten)
                out.append(dict(layer=e["name"], texture=e["texture"], shader=e.get("shader", "add"),
                                blend=e.get("blend", "alpha"), type=e.get("type", "billboard"),
                                pos=list(p["p"]), size=size, rot=p["rot"], frame=f, frames=nframes,
                                grid=book.get("grid", e.get("grid", [1, 1])), rgb=rgb,
                                alpha=curve(e.get("alpha_curve"), lt), erosion=curve(e.get("erosion_curve"), lt, 0.0),
                                temp=temp, ramp=e.get("ramp"), vel=list(p["v"]), stretch=e.get("stretch", 0.0),
                                pivot=book.get("pivot", [0.5, 0.5]), smoke=e.get("smoke"), intensity=inten,
                                lit=e.get("lit", 1.0), strength=e.get("strength", 0.0), seed=p["seed"],
                                age=p["age"], flutter=e.get("flutter", 0.0), p1=self._beam_end(e, p),
                                width=e.get("width"), uv_along=e.get("uv_along", "u"),
                                scroll=e.get("scroll", 0.0), t=self.t))
        ribbons = []
        for e in self.data["emitters"]:
            if e.get("type") != "ribbon":
                continue
            hist = self.ribbons.get(e["name"], [])
            if len(hist) < 2:
                continue
            p = self.data["path"]
            fade = 1.0
            if self.t > p["t1"]:
                fade = max(0.0, 1 - (self.t - p["t1"]) / e.get("fade_s", 0.3))
            ribbons.append(dict(layer=e["name"], texture=e["texture"], points=[h[1] for h in hist],
                                ages=[self.t - h[0] for h in hist], width=e.get("width", 0.3),
                                length_s=e.get("length_s", 0.25), scroll=e.get("scroll", [0, 0]),
                                rgb=v_mul(self.color(e.get("color", "#ffffff")), e.get("intensity", 1.0) * fade),
                                t=self.t))
        lights = []
        for L in self.data.get("lights", []):
            pos, _, t_att = self.anchor(L.get("attach", "world"), self.t)
            local = self.t - t_att
            a, b = L.get("t", [0, 1e9])
            if not (a <= local <= b) or self.t < t_att:
                continue
            inten = curve(L.get("intensity_curve"), local, 0.0)
            fl = L.get("flicker", 0.0)
            if fl:
                inten *= 1 + fl * math.sin(self.t * 29.0) * math.sin(self.t * 13.0 + 1.3)
            off = L.get("offset", [0, 0, 0])
            lights.append(dict(pos=v_add(pos, off), rgb=self.color(L["color"]), intensity=inten,
                               radius=L.get("radius", 5.0)))
        shake = [0.0, 0.0, 0.0]
        for s in self.data.get("shake", []):
            ts = self.events.get(s["t"], s["t"]) if isinstance(s["t"], str) else s["t"]
            dt = self.t - ts
            if 0 <= dt <= s.get("duration", 1.0):
                k = s["amp"] * math.exp(-dt / s.get("decay", 0.3))
                f = s.get("freq", 20.0)
                shake = v_add(shake, [k * math.sin(dt * f * 6.283), k * 0.6 * math.sin(dt * f * 5.1 + 1.7),
                                      k * math.sin(dt * f * 4.3 + 0.4)])
        decals = []
        for d in self.data.get("decals", []):
            td = self.events.get(d["t"], d["t"]) if isinstance(d["t"], str) else d["t"]
            age = self.t - td
            if 0 <= age <= d.get("life", 10.0):
                pos, _ = self.projectile(td)
                emis = max(0.0, 1 - age / d.get("emissive_fade", 4.0))
                fade = min(1.0, age / 0.08) * min(1.0, (d.get("life", 10.0) - age) / 1.5)
                decals.append(dict(texture=d["texture"], pos=[pos[0], 0.0, pos[2]], size=d.get("size", 3.0),
                                   rot=d.get("rot", 0.0), alpha=fade, emissive=emis * d.get("emissive", 6.0),
                                   emissive_color=self.color(d.get("emissive_color", "fire_orange"))))
        return dict(t=self.t, sprites=out, ribbons=ribbons, lights=lights, shake=shake, decals=decals)
