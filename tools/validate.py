#!/usr/bin/env python3
"""Валидатор raw/ — обычный python, без Blender и сторонних пакетов.

  python3 tools/validate.py raw/<категория> [...]     (без аргументов — весь raw/)

Модели (*.glb):
  * glTF 2.0, имя категория_тип_[размер_]вариант (veg_spruce_L_02, rock_boulder_M_01);
  * трансформы применены (у узлов нет translation/rotation/scale/matrix);
  * pivot в центре основания: низ по Y = 0, центр по X/Z = 0 (Y-up);
  * треугольники LOD0 в бюджете семейства (style.json → budgets);
  * где нужен LOD: узлы <имя>_LOD0 и <имя>_LOD1, LOD1 ≈ lod1_ratio от LOD0;
  * материалы: extras.preset из style.json, foliage → doubleSided и (с текстурой) alphaMode MASK,
    emissive_key из палитры, rune_gold / danger_red — только у fx/маркеров;
  * встроенные текстуры не больше texture_max_px; extras.triplanar / extras.tiling ссылаются на наборы raw/;
  * модульные семейства (budgets.*.modular): pivot — точка привязки сетки, а не центр;
  * семейства у воды (budgets.*.waterline): pivot — центр на уровне воды, низ под водой до waterline м.
Наборы текстур (папка <id>/ с <id>_albedo.png): normal и orm рядом, все 1024², есть <id>.json и LICENSE.txt.
Скачанные наборы (*.hdr): рядом LICENSE.txt.
Эффекты (raw/fx/effects/*.json): текстуры, цвета палитры свечения, градиенты, бюджет частиц.
Деформация (style.json → deformation): у трав/папоротников/кустов атрибут _BEND 0..1, поверхности
следов ссылаются на существующие наборы, атлас штампов raw/trail/ на месте.

Код выхода 1, если есть ошибки (warn не считаются).
"""
import json
import os
import re
import struct
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STYLE = json.load(open(os.path.join(ROOT, "style", "style.json"), encoding="utf-8"))
NAME_RE = re.compile(r"^[a-z]+(_[a-z0-9]+)+(_(XS|S|M|L|XL))?_\d{2}$")
EPS = 0.01  # 1 см


class Report:
    def __init__(self):
        self.errors = 0

    def item(self, path, errs, warns):
        status = "FAIL" if errs else ("warn" if warns else "ok  ")
        print(f"{status} {os.path.relpath(path, ROOT)}")
        for m in errs + warns:
            print(f"     - {m}")
        self.errors += bool(errs)


# --- GLB ----------------------------------------------------------------

def read_glb(path):
    b = open(path, "rb").read()
    magic, version, _ = struct.unpack("<III", b[:12])
    if magic != 0x46546C67:
        raise ValueError("не GLB")
    jlen = struct.unpack("<I", b[12:16])[0]
    j = json.loads(b[20:20 + jlen])
    off = 20 + jlen
    binc = b""
    if off < len(b):
        blen = struct.unpack("<I", b[off:off + 4])[0]
        binc = b[off + 8:off + 8 + blen]
    return version, j, binc


def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", data[16:24])


def budget_for(name):
    b = {k: v for k, v in STYLE["budgets"].items() if isinstance(v, dict)}
    keys = sorted((k for k in b if name == k or name.startswith(k + "_")), key=len, reverse=True)
    return b[keys[0]] if keys else None


def mesh_tris(j, mi):
    t = 0
    for pr in j["meshes"][mi]["primitives"]:
        mode = pr.get("mode", 4)
        if mode != 4:
            continue
        if "indices" in pr:
            t += j["accessors"][pr["indices"]]["count"] // 3
        else:
            t += j["accessors"][pr["attributes"]["POSITION"]]["count"] // 3
    return t


def mesh_bounds(j, mi):
    lo, hi = [1e9] * 3, [-1e9] * 3
    for pr in j["meshes"][mi]["primitives"]:
        a = j["accessors"][pr["attributes"]["POSITION"]]
        lo = [min(x, y) for x, y in zip(lo, a["min"])]
        hi = [max(x, y) for x, y in zip(hi, a["max"])]
    return lo, hi


def check_glb(path):
    errs, warns = [], []
    name = os.path.splitext(os.path.basename(path))[0]
    try:
        version, j, binc = read_glb(path)
    except Exception as e:  # noqa: BLE001
        return [f"не читается: {e}"], []
    if version != 2 or j.get("asset", {}).get("version") != "2.0":
        errs.append("не glTF 2.0")
    if not NAME_RE.match(name):
        errs.append("имя не по схеме категория_тип_[размер_]вариант, напр. rock_boulder_M_01")

    nodes = j.get("nodes", [])
    mesh_nodes = {n.get("name", ""): n for n in nodes if "mesh" in n}
    joints = {i for sk in j.get("skins", []) for i in sk["joints"]}
    for i, n in enumerate(nodes):
        if i in joints:
            continue
        if any(k in n for k in ("translation", "rotation", "scale", "matrix")):
            errs.append(f"узел {n.get('name')}: трансформы не применены")
    if not mesh_nodes:
        return errs + ["нет мешей"], warns

    budget = budget_for(name)
    if budget is None:
        warns.append("нет бюджета для этого семейства в style.json → budgets")
    need_lod = bool(budget and budget["lod"])
    lod0 = mesh_nodes.get(f"{name}_LOD0")
    lod1 = mesh_nodes.get(f"{name}_LOD1")
    if need_lod:
        if not lod0 or not lod1:
            errs.append(f"нужны узлы {name}_LOD0 и {name}_LOD1")
    elif lod0 is None:
        lod0 = mesh_nodes.get(name)
        if lod0 is None:
            errs.append(f"нет узла {name} (или {name}_LOD0)")
    if lod0 is None:
        lod0 = next(iter(mesh_nodes.values()))

    t0 = mesh_tris(j, lod0["mesh"])
    if budget:
        lo_t, hi_t = budget["tris"]
        if not lo_t <= t0 <= hi_t:
            (errs if t0 > hi_t else warns).append(f"треугольников LOD0 {t0}, бюджет {lo_t}–{hi_t}")
    if lod1 is not None:
        t1 = mesh_tris(j, lod1["mesh"])
        r_lo, r_hi = STYLE["budgets"]["lod1_ratio"]
        r = t1 / max(t0, 1)
        if not r_lo <= r <= r_hi:
            errs.append(f"LOD1/LOD0 = {r:.2f} ({t1}/{t0}), нужно {r_lo}–{r_hi}")

    lo, hi = mesh_bounds(j, lod0["mesh"])
    size = [h - l for l, h in zip(lo, hi)]
    grid = budget.get("modular") if budget else None
    if budget and budget.get("skinned"):
        errs += check_character(path, name, j, lod0)
    if budget and budget.get("pivot") == "grip":
        pass  # held item: the origin is the grip, not the base
    elif budget and budget.get("skinned"):
        # bind pose: feet on y = 0, centred on the root (gear may stick out a little)
        if abs(lo[1]) > EPS:
            errs.append(f"pivot: низ модели на y={lo[1]:.3f}, нужен 0")
        for ax, i in (("x", 0), ("z", 2)):
            if abs((lo[i] + hi[i]) / 2) > 0.1:
                errs.append(f"pivot: центр по {ax} дальше 0.1 м от корня")
    elif grid:
        # модуль: pivot — точка привязки сетки; низ может быть под землёй до 0.5 м
        if not -0.5 - EPS <= lo[1] <= EPS:
            errs.append(f"модуль: низ на y={lo[1]:.3f}, нужен от -0.5 до 0")
        for ax, i in (("x", 0), ("z", 2)):
            if lo[i] < -grid - EPS or hi[i] > grid + EPS:
                errs.append(f"модуль: по {ax} выходит за ±{grid} м от точки привязки")
    elif budget and budget.get("waterline"):
        # pivot на уровне воды: низ под водой не глубже waterline м, над водой что-то есть
        wl = budget["waterline"]
        if not -wl - EPS <= lo[1] <= -EPS or hi[1] <= EPS:
            errs.append(f"ватерлиния: низ y={lo[1]:.3f}, верх y={hi[1]:.3f}; нужен низ от -{wl} до 0, верх > 0")
        for ax, i in (("x", 0), ("z", 2)):
            c = (lo[i] + hi[i]) / 2
            if abs(c) > max(EPS, size[i] * 0.02):
                errs.append(f"pivot: центр по {ax} = {c:.3f}, нужен 0")
    else:
        if abs(lo[1]) > EPS:
            errs.append(f"pivot: низ модели на y={lo[1]:.3f}, нужен 0")
        for ax, i in (("x", 0), ("z", 2)):
            c = (lo[i] + hi[i]) / 2
            if abs(c) > max(EPS, size[i] * 0.02):
                errs.append(f"pivot: центр по {ax} = {c:.3f}, нужен 0")
    if max(size) > 60 or max(size) < 0.02:
        errs.append(f"размер {max(size):.2f} м — не метры или не Y-up?")

    palette = STYLE["emissive"]["palette"]
    reserved = STYLE["emissive"]["reserved"]
    for m in j.get("materials", []):
        ex = m.get("extras", {})
        mn = m.get("name", "?")
        preset = ex.get("preset")
        if preset not in STYLE["materials"]:
            errs.append(f"материал {mn}: preset={preset!r} не из style.json (создавай через style.material)")
            continue
        p = STYLE["materials"][preset]
        tri = ex.get("triplanar")
        if tri is not None and not os.path.isdir(os.path.join(ROOT, "raw", "ground", tri)):
            errs.append(f"материал {mn}: triplanar={tri} — нет набора raw/ground/{tri}")
        til = ex.get("tiling")
        if til is not None and not os.path.isdir(os.path.join(ROOT, "raw", til)):
            errs.append(f"материал {mn}: tiling={til} — нет набора raw/{til}")
        textured = "baseColorTexture" in m.get("pbrMetallicRoughness", {})
        if p.get("alpha") == "cutout" and textured and m.get("alphaMode") != "MASK":
            errs.append(f"материал {mn}: {preset} с текстурой должен быть alphaMode MASK")
        if p.get("double_sided") and not m.get("doubleSided"):
            errs.append(f"материал {mn}: {preset} должен быть doubleSided")
        if not p.get("double_sided") and m.get("doubleSided"):
            warns.append(f"материал {mn}: {preset} двусторонний без нужды (лишний fill rate)")
        key = ex.get("emissive_key")
        if key is not None:
            if key not in palette:
                errs.append(f"материал {mn}: emissive_key={key} не из палитры")
            elif key in reserved and not name.startswith("fx_"):
                errs.append(f"материал {mn}: {key} зарезервирован ({reserved[key]})")
        elif any(c > 0.01 for c in m.get("emissiveFactor", [0, 0, 0])):
            errs.append(f"материал {mn}: светится без emissive_key")

    errs += check_bend(name, j, binc)

    tmax = STYLE["budgets"]["texture_max_px"]
    views = j.get("bufferViews", [])
    for im in j.get("images", []):
        if "bufferView" not in im:
            errs.append(f"текстура {im.get('uri')} не встроена в glb")
            continue
        v = views[im["bufferView"]]
        data = binc[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]
        sz = png_size(data)
        if sz and max(sz) > tmax:
            errs.append(f"текстура {im.get('name')} {sz[0]}×{sz[1]} > {tmax}")
    return errs, warns


def check_character(path, name, j, node):
    """Skinned character: a skin with handslot bones, clips in the glb match <name>.json."""
    errs = []
    if "skin" not in node:
        return ["персонаж: меш без skin"]
    names = {j["nodes"][i].get("name", "") for i in j["skins"][node["skin"]]["joints"]}
    for slot in ("handslot.l", "handslot.r"):
        if slot not in names and slot.replace(".", "") not in names:
            errs.append(f"персонаж: нет кости {slot}")
    anims = {a.get("name") for a in j.get("animations", [])}
    meta_p = os.path.splitext(path)[0] + ".json"
    if not os.path.exists(meta_p):
        return errs + ["персонаж: нет таблицы клипов <name>.json"]
    meta = json.load(open(meta_p))
    clips = set(meta.get("clips", {}))
    if clips != anims:
        errs.append(f"персонаж: клипы glb {sorted(anims)} ≠ json {sorted(clips)}")
    for c, d in meta.get("clips", {}).items():
        for ev, f in d.get("events", {}).items():
            if not 0 <= f <= d["frames"]:
                errs.append(f"персонаж: {c}.{ev}={f} вне 0–{d['frames']}")
    return errs


def check_bend(name, j, binc):
    """Растительность из deformation.bend.models: у каждого примитива SCALAR-атрибут _BEND,
    0 у корня и 1 на кончике (иначе трава не приминается и не качается)."""
    cfg = STYLE["deformation"]["bend"]
    if not any(name.startswith(m) for m in cfg["models"]):
        return []
    errs = []
    attr = cfg["attribute"]
    views = j.get("bufferViews", [])
    for m in j.get("meshes", []):
        vals = []      # диапазон — по всему мешу: примитивы (материалы) делят модель по высоте
        for pr in m["primitives"]:
            ai = pr["attributes"].get(attr)
            if ai is None:
                errs.append(f"меш {m.get('name')}: нет атрибута {attr} (veg.bend_weights)")
                continue
            acc = j["accessors"][ai]
            if acc["type"] != "SCALAR" or acc["componentType"] != 5126:
                errs.append(f"меш {m.get('name')}: {attr} должен быть float SCALAR")
                continue
            v = views[acc["bufferView"]]
            o = v.get("byteOffset", 0) + acc.get("byteOffset", 0)
            vals += struct.unpack(f"<{acc['count']}f", binc[o:o + 4 * acc["count"]])
        if vals and (min(vals) > 0.02 or max(vals) < 0.98):
            errs.append(f"меш {m.get('name')}: {attr} в [{min(vals):.2f}, {max(vals):.2f}], нужно 0..1")
    return errs


def check_deformation():
    """style.json → deformation: поверхности и trampled ссылаются на наборы raw/ground, штампы есть."""
    errs = []
    st = STYLE["deformation"]
    for sid, cfg in st["surfaces"].items():
        if sid.startswith("_"):
            continue
        for ref in (sid, cfg.get("trampled")):
            if ref and not os.path.isdir(os.path.join(ROOT, "raw", "ground", ref)):
                errs.append(f"deformation.surfaces.{sid}: нет набора raw/ground/{ref}")
    atlas = os.path.join(ROOT, "raw", st["stamps"]["atlas"])
    if not os.path.exists(atlas):
        errs.append(f"нет атласа штампов {st['stamps']['atlas']} (tools/blender/trail.py)")
    else:
        n = st["stamps"]["cell_px"] * st["stamps"]["grid"][0]
        if png_size(open(atlas, "rb").read(32)) != (n, n):
            errs.append(f"{st['stamps']['atlas']}: нужно {n}×{n}")
    return errs


# --- наборы текстур -------------------------------------------------------

def check_texture_set(d):
    errs, warns = [], []
    sid = os.path.basename(d)
    for suf in ("albedo", "normal", "orm"):
        p = os.path.join(d, f"{sid}_{suf}.png")
        if not os.path.exists(p):
            errs.append(f"нет {sid}_{suf}.png")
            continue
        sz = png_size(open(p, "rb").read(32))
        if sz != (1024, 1024):
            errs.append(f"{sid}_{suf}.png: {sz}, нужно 1024×1024")
    if not os.path.exists(os.path.join(d, f"{sid}.json")):
        errs.append(f"нет {sid}.json")
    if not os.path.exists(os.path.join(d, "LICENSE.txt")):
        errs.append("нет LICENSE.txt")
    return errs, warns


# --- эффекты ---------------------------------------------------------------

def check_effect(path):
    """raw/fx/effects/<id>.json: текстуры есть, цвета из палитры свечения, градиенты и дым из style.json,
    зарезервированные цвета (rune_gold, danger_red) — только с role, пик частиц в бюджете."""
    errs, warns = [], []
    try:
        e = json.load(open(path, encoding="utf-8"))
    except ValueError as ex:
        return [f"JSON: {ex}"], []
    em = STYLE["emissive"]
    fxdir = os.path.join(ROOT, "raw", "fx")
    books = json.load(open(os.path.join(fxdir, "fx_flipbooks.json"), encoding="utf-8")) \
        if os.path.exists(os.path.join(fxdir, "fx_flipbooks.json")) else {}
    if e.get("id") != os.path.splitext(os.path.basename(path))[0]:
        errs.append("id не совпадает с именем файла")

    def color_ok(where, c):
        if c.startswith("#"):
            return
        if c.startswith("biome:"):
            lights = [b.get("lighting", {}) for k, b in STYLE["biomes"].items() if not k.startswith("_")]
            if not all(c[6:] in L for L in lights):
                errs.append(f"{where}: {c!r} — не у всех биомов есть lighting.{c[6:]}")
            return
        for pre, table in (("tint:", "vegetation_tints"), ("albedo:", "albedo_colors")):
            if c.startswith(pre):
                if c[len(pre):] not in STYLE[table]:
                    errs.append(f"{where}: {c!r} — нет в style.json → {table}")
                return
        key = c.split(".")[0]
        if key not in em["palette"]:
            errs.append(f"{where}: цвет {c!r} не из emissive.palette")
        elif key in em.get("reserved", {}) and not e.get("role"):
            errs.append(f"{where}: {key} зарезервирован ({em['reserved'][key]}) — укажи role эффекта")

    events = set(e.get("events", {})) | ({"launch", "impact", "projectile"} if e.get("path") else set()) | {"world"}
    for em_ in e.get("emitters", []):
        n = em_.get("name", "?")
        tex = em_.get("texture", "")
        if not (os.path.exists(os.path.join(fxdir, tex + ".png"))):
            errs.append(f"{n}: нет текстуры raw/fx/{tex}.png")
        if em_.get("shader") in ("fire", "smoke") and tex not in books:
            errs.append(f"{n}: {tex} нет в fx_flipbooks.json (fx_sim.py)")
        if em_.get("attach", "world") not in events:
            errs.append(f"{n}: attach {em_.get('attach')!r} — нет такого события")
        if "color" in em_:
            color_ok(n, em_["color"])
        for c in em_.get("colors", []):
            color_ok(n, c)
        sw = em_.get("swarm")
        if sw is not None:
            if "box" not in em_.get("shape", {}):
                errs.append(f"{n}: рою нужна площадь shape.box")
            for k in ("density", "count", "radius", "height", "motion", "time"):
                if k not in sw:
                    errs.append(f"{n}: swarm.{k} не задан")
            if sw.get("motion") not in (None, "drift", "flutter", "dart"):
                errs.append(f"{n}: swarm.motion {sw['motion']!r} — нужен drift | flutter | dart")
            if sw.get("time") not in (None, "day", "night", "dusk", "any"):
                errs.append(f"{n}: swarm.time {sw['time']!r} — нужен day | night | dusk | any")
        if em_.get("flipbook") == "flap" and not em_.get("grid"):
            errs.append(f"{n}: flipbook flap требует grid [взмахи, виды]")
        if em_.get("ramp") and em_["ramp"] not in em.get("ramps", {}):
            errs.append(f"{n}: нет градиента emissive.ramps.{em_['ramp']}")
        if em_.get("smoke") and em_["smoke"] not in em.get("smoke", {}):
            errs.append(f"{n}: нет дыма emissive.smoke.{em_['smoke']}")
    for L in e.get("lights", []):
        color_ok("light", L["color"])
    for d in e.get("decals", []):
        for suf in ("_albedo", "_emissive"):
            if not os.path.exists(os.path.join(ROOT, "raw", "decal", d["texture"] + suf + ".png")):
                errs.append(f"decal: нет raw/decal/{d['texture']}{suf}.png")
        color_ok("decal", d.get("emissive_color", "fire_orange"))
    amb = e.get("ambient")
    if amb is not None:
        for k in ("type", "time", "follow", "biomes"):
            if k not in amb:
                errs.append(f"ambient.{k} не задан")
        unknown = [b for b in amb.get("biomes", []) if b not in STYLE["biomes"]]
        if unknown:
            errs.append(f"ambient.biomes: нет в style.json → biomes: {unknown}")
    lim = em.get("fx_peak_particles", 256)
    peak = e.get("budget", {}).get("peak_particles", 0)
    if not peak:
        warns.append("budget.peak_particles не заполнен (preview_fx.py)")
    elif peak > lim:
        errs.append(f"пик частиц {peak} > {lim} (emissive.fx_peak_particles)")
    return errs, warns


def walk(target, rep):
    for d, _, files in sorted(os.walk(target)):
        files = sorted(files)
        if f"{os.path.basename(d)}_albedo.png" in files:
            rep.item(d, *check_texture_set(d))
        if any(f.endswith(".hdr") for f in files) and "LICENSE.txt" not in files:
            rep.item(d, ["скачанные .hdr без LICENSE.txt"], [])
        for f in files:
            if f.endswith(".json") and os.path.basename(d) == "effects":
                rep.item(os.path.join(d, f), *check_effect(os.path.join(d, f)))
            if f.endswith(".glb"):
                rep.item(os.path.join(d, f), *check_glb(os.path.join(d, f)))


def main(argv):
    targets = argv[1:] or [os.path.join(ROOT, "raw")]
    rep = Report()
    rep.item(os.path.join(ROOT, "style", "style.json"), check_deformation(), [])
    for t in targets:
        if os.path.isfile(t):
            rep.item(t, *check_glb(t))
        else:
            walk(t, rep)
    print(f"\nошибок: {rep.errors}")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
