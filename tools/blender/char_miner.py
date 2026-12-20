"""Hero: the miner. Our own model, rig and clips (no third-party meshes, skeletons or animations).

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/char_miner.py [-- --no-export] [--blend out.blend]

Outputs (raw/char/):
  char_hero_miner_01.glb   skinned body + gear on our humanoid rig, all clips as glTF animations
  char_hero_miner_01.json  clip table: frames, loop, events (hit / release frames), held items per clip
  item_lantern_01.glb      held items: grip at the origin, Y-up; attach to handslot.l / handslot.r
  item_oil_jar_01.glb
  item_pickaxe_01.glb

Look: a mine worker in the Warcraft III hero manner — big chest, shoulders and forearms, big fists, short
legs in heavy boots, small head with a full beard and a leather cap. Dirty linen shirt with rolled sleeves,
open leather vest, wool trousers, the hero accent (#3f6f8a) only on the neckerchief. Grime is COLOR_0
(darker low on the legs, soot on the forearms and face patches). The lantern burns with the hero's
emissive (spirit_cyan).

The body is a union of ellipsoids (voxel remesh → smooth → decimate), so it reads as one sculpted shape.
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector, noise

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import rig  # noqa: E402
import rock  # noqa: E402
import style  # noqa: E402

NAME = "char_hero_miner_01"
SEED = 7
VC = style.load()["foliage_shading"]["vertex_color_layer"]

# ---------------------------------------------------------------- skeleton (A-pose, arms 45° down)
S_L = Vector((0.30, 0.0, 1.46))          # shoulder joint
U_DIR = Vector((0.7071, 0.0, -0.7071))   # upper arm
E_L = S_L + U_DIR * 0.32                 # elbow
F_DIR = Vector((0.68, -0.15, -0.72)).normalized()
W_L = E_L + F_DIR * 0.27                 # wrist
H_L = W_L + F_DIR * 0.075                # fist centre = handslot
HIP_L = Vector((0.115, 0.0, 0.92))
KNEE_L = Vector((0.13, -0.025, 0.50))
ANK_L = Vector((0.13, 0.015, 0.11))
BALL_L = Vector((0.13, -0.11, 0.03))
TOE_L = Vector((0.13, -0.20, 0.03))


def mx(v):
    return Vector((-v.x, v.y, v.z))


def bone_table():
    t = [
        ("root", None, (0, 0, 0), (0, 0.25, 0), False),
        ("pelvis", "root", (0, 0, 0.95), (0, 0, 1.08), True),
        ("spine_01", "pelvis", (0, 0, 1.08), (0, 0, 1.28), True),
        ("spine_02", "spine_01", (0, 0, 1.28), (0, 0, 1.50), True),
        ("neck", "spine_02", (0, 0, 1.50), (0, -0.01, 1.60), True),
        ("head", "neck", (0, -0.01, 1.60), (0, -0.01, 1.86), True),
    ]
    for side, f in (("l", lambda v: v), ("r", mx)):
        t += [
            (f"clavicle.{side}", "spine_02", f(Vector((0.05, 0.0, 1.45))), f(S_L), True),
            (f"upperarm.{side}", f"clavicle.{side}", f(S_L), f(E_L), True),
            (f"forearm.{side}", f"upperarm.{side}", f(E_L), f(W_L), True),
            (f"hand.{side}", f"forearm.{side}", f(W_L), f(W_L + F_DIR * 0.13), True),
            (f"handslot.{side}", f"hand.{side}", f(H_L), f(H_L) + Vector((0, 0, 0.1)), False),
            (f"thigh.{side}", "pelvis", f(HIP_L), f(KNEE_L), True),
            (f"shin.{side}", f"thigh.{side}", f(KNEE_L), f(ANK_L), True),
            (f"foot.{side}", f"shin.{side}", f(ANK_L), f(BALL_L), True),
            (f"toe.{side}", f"foot.{side}", f(BALL_L), f(TOE_L), True),
        ]
    return t


THICK = {"pelvis": 0.16, "spine_01": 0.17, "spine_02": 0.22, "neck": 0.075, "head": 0.11}
for _s in "lr":
    THICK.update({f"clavicle.{_s}": 0.09, f"upperarm.{_s}": 0.09, f"forearm.{_s}": 0.085,
                  f"hand.{_s}": 0.065, f"thigh.{_s}": 0.10, f"shin.{_s}": 0.08, f"foot.{_s}": 0.07,
                  f"toe.{_s}": 0.05})


def allow_body(p, bone):
    if bone.endswith(".l") and p.x < -0.03:
        return False
    if bone.endswith(".r") and p.x > 0.03:
        return False
    if bone in ("head", "neck") and p.z < 1.42:
        return False
    if bone == "head" and p.z < 1.55:
        return False
    if (bone.startswith(("thigh", "shin", "foot", "toe"))) and p.z > 1.02:
        return False
    if bone.startswith(("clavicle", "upperarm", "forearm", "hand")) and p.z < 0.85 and abs(p.x) < 0.3:
        return False
    return True


# ---------------------------------------------------------------- mesh helpers

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    random.seed(SEED)


def ell(bm, c, r, axis=None, seg=20, rings=12, twist=0.0):
    """Ellipsoid at c with radii r = (rx, ry, rz); rz lies along `axis` if given."""
    m = Matrix.Diagonal((r[0], r[1], r[2], 1.0))
    if axis is not None:
        q = Vector((0, 0, 1)).rotation_difference(Vector(axis).normalized())
        m = q.to_matrix().to_4x4() @ Matrix.Rotation(twist, 4, "Z") @ m
    ret = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(c) @ m, verts=ret["verts"])


def cyl(bm, a, b, r1, r2=None, seg=12, cap=True):
    a, b = Vector(a), Vector(b)
    r2 = r1 if r2 is None else r2
    ret = bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=seg, radius1=r1, radius2=r2,
                                depth=(b - a).length)
    q = Vector((0, 0, 1)).rotation_difference((b - a).normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation((a + b) / 2) @ q.to_matrix().to_4x4(), verts=ret["verts"])
    return ret["verts"]


def ring(bm, c, R, r, axis=(0, 0, 1), scale=(1, 1, 1), seg=16, minor=6):
    """Torus (belt, cuffs, rope)."""
    verts = []
    rows = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        row = []
        for j in range(minor):
            b = 2 * math.pi * j / minor
            p = Vector(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
            row.append(bm.verts.new(p))
        rows.append(row)
    for i in range(seg):
        for j in range(minor):
            bm.faces.new((rows[i][j], rows[(i + 1) % seg][j], rows[(i + 1) % seg][(j + 1) % minor],
                          rows[i][(j + 1) % minor]))
        verts += rows[i]
    q = Vector((0, 0, 1)).rotation_difference(Vector(axis).normalized())
    m = Matrix.Translation(c) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((*scale, 1))
    bmesh.ops.transform(bm, matrix=m, verts=verts)


def box(bm, c, size, rot=(0, 0, 0)):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    m = Matrix.Translation(c) @ Euler(rot).to_matrix().to_4x4() @ Matrix.Diagonal((*size, 1))
    bmesh.ops.transform(bm, matrix=m, verts=ret["verts"])


def obj_from_bm(bm, name):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def bake_modifiers(o):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    old = o.data
    o.modifiers.clear()
    o.data = me
    bpy.data.meshes.remove(old)


def sculpt(o, voxel, smooth_iters, target_tris, floor=None):
    """Voxel union → smooth → decimate to ~target_tris."""
    m = o.modifiers.new("remesh", "REMESH")
    m.mode, m.voxel_size, m.use_smooth_shade = "VOXEL", voxel, True
    s = o.modifiers.new("smooth", "SMOOTH")
    s.factor, s.iterations = 0.6, smooth_iters
    bake_modifiers(o)
    if floor is not None:
        for v in o.data.vertices:
            v.co.z = max(v.co.z, floor)
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    d = o.modifiers.new("dec", "DECIMATE")
    d.ratio = min(1.0, target_tris / max(tris, 1))
    bake_modifiers(o)
    for p in o.data.polygons:
        p.use_smooth = True


def shade(o, smooth=True):
    for p in o.data.polygons:
        p.use_smooth = smooth


# ---------------------------------------------------------------- materials

PAL = {
    "skin": ("skin", "#a27a62"),
    "shirt": ("cloth", "#7a6d58"),
    "vest": ("leather", "#4e3a2b"),
    "trousers": ("cloth", "#4a4239"),
    "boots": ("leather", "#382a20"),
    "cap": ("leather", "#4a3626"),
    "beard": ("cloth", "#3b2a1f"),
    "eye": ("leather", "#16110e"),
    "accent": ("cloth", style.load()["characters"]["factions"]["hero"]["accent"]),
    "belt": ("leather", "#30241b"),
    "iron": ("iron_rusty", "#5a524a"),
    "clay": ("bone", "#7a5c43"),
    "tar": ("ooze", "#141012"),
    "rope": ("cloth", "#7d6a4c"),
    "wood": ("wood_old", "#6a5038"),
    "glass": ("ice", "#a8d8dc"),
}
_MATS = {}


def mat(key):
    if key not in _MATS:
        preset, col = PAL[key]
        kw = {}
        if key == "glass":
            kw = {"emissive_key": "spirit_cyan", "emissive_strength": 3.0}
        _MATS[key] = style.material(f"miner_{key}", preset, base_color=col, vertex_gradient=key != "glass",
                                    seed=SEED, **kw)
    return _MATS[key]


def set_mats(o, keys):
    o.data.materials.clear()
    for k in keys:
        o.data.materials.append(mat(k))


def grime(o, strength=1.0, soot_zone=None, mud=True):
    """COLOR_0: noise patches of dirt, mud low on the legs, soot in a zone (callable p -> 0..1)."""
    me = o.data
    ca = me.color_attributes.get(VC) or me.color_attributes.new(VC, "BYTE_COLOR", "CORNER")
    off = Vector((SEED * 3.1, 1.7, 0.3))
    for loop in me.loops:
        p = o.matrix_world @ me.vertices[loop.vertex_index].co
        n = noise.noise(p * 7.0 + off) * 0.5 + 0.5
        n2 = noise.noise(p * 19.0 + off * 2) * 0.5 + 0.5
        f = 1.0 - strength * (0.22 * n * n + 0.08 * n2)
        c = Vector((f, f, f))
        if mud and p.z < 0.55:
            t = (0.55 - p.z) / 0.55
            c = Vector((c.x * (1 - 0.30 * t), c.y * (1 - 0.36 * t), c.z * (1 - 0.42 * t)))
        if soot_zone:
            s = soot_zone(p) * (0.5 + 0.5 * n2)
            c *= 1 - 0.45 * s
        ca.data[loop.index].color = (c.x, c.y, c.z, 1.0)
    me.color_attributes.active_color = ca
    me.color_attributes.render_color_index = list(me.color_attributes).index(ca)


# ---------------------------------------------------------------- body

def build_body():
    bm = bmesh.new()
    # torso: big barrel chest, lats, traps — the WC3 hero wedge
    ell(bm, Vector((0, 0.01, 0.97)), (0.185, 0.14, 0.13))
    ell(bm, Vector((0, -0.005, 1.11)), (0.20, 0.155, 0.14))
    ell(bm, Vector((0, -0.015, 1.33)), (0.265, 0.175, 0.185))
    ell(bm, Vector((0, 0.035, 1.30)), (0.25, 0.15, 0.19))
    for s in (1, -1):
        ell(bm, Vector((0.10 * s, -0.10, 1.36)), (0.12, 0.075, 0.095))    # pecs
        ell(bm, Vector((0.29 * s, 0.0, 1.44)), (0.125, 0.12, 0.12))       # deltoids
        ell(bm, Vector((0.12 * s, 0.03, 1.47)), (0.11, 0.09, 0.07))       # traps
    ell(bm, Vector((0, -0.07, 1.16)), (0.17, 0.07, 0.11))                 # belly
    ell(bm, Vector((0, 0.0, 1.55)), (0.075, 0.075, 0.08))                 # neck
    # head (small on the big frame)
    ell(bm, Vector((0, 0.012, 1.735)), (0.10, 0.115, 0.115))
    ell(bm, Vector((0, -0.03, 1.655)), (0.092, 0.088, 0.08))              # jaw
    ell(bm, Vector((0, -0.085, 1.722)), (0.082, 0.03, 0.024))             # brow ridge
    ell(bm, Vector((0, -0.112, 1.68)), (0.022, 0.035, 0.034), seg=12, rings=8)   # nose
    for s in (1, -1):
        ell(bm, Vector((0.102 * s, 0.01, 1.70)), (0.02, 0.03, 0.04), seg=10, rings=6)  # ears
    # arms: biceps, big forearms, fists
    for f in (lambda v: v, mx):
        u = (f(E_L) - f(S_L)).normalized()
        fd = (f(W_L) - f(E_L)).normalized()
        ell(bm, f(S_L).lerp(f(E_L), 0.45), (0.092, 0.095, 0.175), axis=u)
        ell(bm, f(E_L), (0.07, 0.07, 0.07))
        ell(bm, f(E_L) + fd * 0.11, (0.085, 0.08, 0.15), axis=fd)
        ell(bm, f(W_L), (0.05, 0.045, 0.05))
        ell(bm, f(H_L), (0.065, 0.06, 0.072), axis=fd)                      # fist
        side = Vector((0, -1, 0)).cross(fd).normalized()
        ell(bm, f(H_L) - Vector((0, 0.045, 0)) + fd * -0.01, (0.025, 0.022, 0.04), axis=fd, seg=10, rings=6)
        del side
    # legs: thighs, knees, boots
    for f in (lambda v: v, mx):
        ell(bm, f(HIP_L).lerp(f(KNEE_L), 0.45), (0.105, 0.11, 0.26), axis=f(KNEE_L) - f(HIP_L))
        ell(bm, f(KNEE_L), (0.075, 0.08, 0.08))
        ell(bm, f(KNEE_L).lerp(f(ANK_L), 0.4), (0.08, 0.085, 0.17), axis=f(ANK_L) - f(KNEE_L))
        ell(bm, f(ANK_L) + Vector((0, 0, 0.08)), (0.085, 0.09, 0.12))         # boot shaft
        ell(bm, f(Vector((0.13, -0.06, 0.05))), (0.075, 0.15, 0.065))         # boot foot
        ell(bm, f(Vector((0.13, -0.15, 0.045))), (0.07, 0.07, 0.055))         # toe cap
    o = obj_from_bm(bm, "body")
    sculpt(o, voxel=0.011, smooth_iters=6, target_tris=3200, floor=0.0)
    return o


def classify_body(o, bones):
    """Material per face by dominant bone and position."""
    segs = {n: (Vector(h), Vector(t)) for n, _, h, t, d in bones if d}
    keys = ["skin", "shirt", "vest", "trousers", "boots"]
    set_mats(o, keys)
    idx = {k: i for i, k in enumerate(keys)}
    for p in o.data.polygons:
        c = o.matrix_world @ p.center
        best, bt = None, 0.0
        bd = 1e9
        for n, (a, b) in segs.items():
            if not allow_body(c, n):
                continue
            d, t = rig._seg_dist(c, a, b)
            d /= THICK[n]
            if d < bd:
                bd, best, bt = d, n, t
        torso = 1.02 <= c.z <= 1.47 and abs(c.x) < 0.27 and not best.startswith(("forearm", "hand"))
        if torso:
            v = c.y < -0.04 and abs(c.x) < 0.035 + 0.075 * max(0.0, (c.z - 1.06) / 0.4)
            k = "shirt" if v else "vest"   # open vest: the shirt shows in a V down the front
        elif best in ("head", "neck"):
            k = "skin"
        elif best.startswith("hand"):
            k = "skin"
        elif best.startswith("forearm"):
            k = "skin" if bt > 0.42 else "shirt"
        elif best.startswith(("upperarm", "clavicle")):
            k = "shirt"
        elif best.startswith(("spine", "pelvis")):
            k = "trousers" if c.z < 1.02 else "shirt"
        elif best.startswith("thigh"):
            k = "trousers"
        elif best.startswith("shin"):
            k = "trousers" if bt < 0.32 else "boots"
        else:
            k = "boots"
        p.material_index = idx[k]


def soot_body(p):
    s = 0.0
    if abs(p.x) > 0.42:                       # forearms and fists
        s = min(1.0, (abs(p.x) - 0.42) / 0.2)
    if p.z > 1.6 and p.y < -0.06:             # face smudges
        s = max(s, 0.5 * (noise.noise(p * 11) * 0.5 + 0.5))
    return s


def build_gear():
    """Separate rigid pieces: (object, skinning) where skinning is a bone name or a list of bones."""
    out = []
    # cap: leather dome + brim
    bm = bmesh.new()
    ell(bm, Vector((0, 0.01, 1.775)), (0.112, 0.125, 0.085), seg=16, rings=8)
    ell(bm, Vector((0, -0.095, 1.765)), (0.10, 0.06, 0.012), seg=14, rings=4)
    ring(bm, Vector((0, 0.008, 1.755)), 0.112, 0.012, scale=(1.0, 1.1, 1.0), seg=18)
    o = obj_from_bm(bm, "cap")
    bmesh_clip_below(o, 1.735)
    set_mats(o, ["cap"])
    shade(o)
    out.append((o, "head"))
    # beard + moustache + eyes
    bm = bmesh.new()
    ell(bm, Vector((0, -0.075, 1.615)), (0.088, 0.06, 0.07), seg=14, rings=8)
    ell(bm, Vector((0, -0.095, 1.585)), (0.06, 0.045, 0.06), seg=12, rings=6)
    for s in (1, -1):
        ell(bm, Vector((0.035 * s, -0.118, 1.655)), (0.045, 0.02, 0.016), axis=(s, -0.2, -0.45), seg=10, rings=5)
        ell(bm, Vector((0.075 * s, -0.04, 1.65)), (0.03, 0.05, 0.06), seg=10, rings=5)   # sideburns
    o = obj_from_bm(bm, "beard")
    set_mats(o, ["beard"])
    shade(o)
    out.append((o, "head"))
    bm = bmesh.new()
    for s in (1, -1):
        ell(bm, Vector((0.038 * s, -0.098, 1.705)), (0.016, 0.01, 0.011), seg=8, rings=5)
    o = obj_from_bm(bm, "eyes")
    set_mats(o, ["eye"])
    shade(o)
    out.append((o, "head"))
    # neckerchief (hero accent)
    bm = bmesh.new()
    ring(bm, Vector((0, -0.005, 1.53)), 0.085, 0.025, axis=(0, -0.25, 1), scale=(1.15, 1.0, 1.0), seg=16)
    ell(bm, Vector((0, -0.10, 1.47)), (0.05, 0.02, 0.06), axis=(0, -0.3, 1), seg=10, rings=6)
    o = obj_from_bm(bm, "kerchief")
    set_mats(o, ["accent"])
    shade(o)
    out.append((o, ["spine_02", "neck"]))
    # belt, buckle, pouches, hanging rag
    bm = bmesh.new()
    ring(bm, Vector((0, 0.0, 1.03)), 0.19, 0.03, scale=(1.0, 0.8, 1.0), seg=20, minor=4)
    o = obj_from_bm(bm, "belt")
    set_mats(o, ["belt"])
    shade(o)
    out.append((o, ["pelvis", "spine_01"]))
    bm = bmesh.new()
    box(bm, Vector((0, -0.165, 1.03)), (0.07, 0.025, 0.06))
    o = obj_from_bm(bm, "buckle")
    set_mats(o, ["iron"])
    shade(o, False)
    out.append((o, "pelvis"))
    bm = bmesh.new()
    box(bm, Vector((0.17, -0.07, 0.96)), (0.07, 0.06, 0.09), rot=(0, 0, 0.5))
    box(bm, Vector((-0.18, 0.02, 0.96)), (0.06, 0.08, 0.10), rot=(0, 0, -0.2))
    box(bm, Vector((0.05, 0.15, 0.94)), (0.10, 0.03, 0.14), rot=(0.1, 0, 0.15))   # rag at the back
    o = obj_from_bm(bm, "pouches")
    set_mats(o, ["vest"])
    shade(o, False)
    out.append((o, "pelvis"))
    # leather shoulder pad on the left (lantern) shoulder, iron rim
    bm = bmesh.new()
    ell(bm, Vector((0.30, 0.0, 1.50)), (0.15, 0.15, 0.08), axis=(0.45, 0, 1), seg=16, rings=8)
    ell(bm, Vector((0.34, 0.0, 1.44)), (0.13, 0.135, 0.06), axis=(0.8, 0, 0.6), seg=14, rings=6)
    o = obj_from_bm(bm, "pad")
    set_mats(o, ["vest"])
    shade(o)
    out.append((o, ["clavicle.l", "upperarm.l", "spine_02"]))
    # rolled sleeve cuffs, boot cuffs, knee pads
    for f, side in ((lambda v: v, "l"), (mx, "r")):
        fd = (f(W_L) - f(E_L)).normalized()
        bm = bmesh.new()
        ring(bm, f(E_L) + fd * 0.10, 0.085, 0.025, axis=fd, seg=14, minor=5)
        o = obj_from_bm(bm, f"cuff.{side}")
        set_mats(o, ["shirt"])
        shade(o)
        out.append((o, f"forearm.{side}"))
        bm = bmesh.new()
        ring(bm, f(ANK_L) + Vector((0, 0.0, 0.2)), 0.088, 0.024, axis=(0, 0.1, 1), seg=14, minor=5)
        o = obj_from_bm(bm, f"bootcuff.{side}")
        set_mats(o, ["boots"])
        shade(o)
        out.append((o, f"shin.{side}"))
        bm = bmesh.new()
        ell(bm, f(KNEE_L) + Vector((0, -0.06, 0.0)), (0.07, 0.035, 0.08), seg=10, rings=6)
        o = obj_from_bm(bm, f"knee.{side}")
        set_mats(o, ["belt"])
        shade(o)
        out.append((o, f"shin.{side}"))
    return out


def bmesh_clip_below(o, z):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < z - 0.03 and v.co.y > -0.03], context="VERTS")
    bm.to_mesh(o.data)
    bm.free()


# ---------------------------------------------------------------- held items (grip at origin, rest frame = world)

def build_lantern():
    parts = []
    bm = bmesh.new()
    ring(bm, Vector((0, 0, -0.045)), 0.045, 0.007, axis=(0, 1, 0), seg=12, minor=4)    # bail
    cyl(bm, (0, 0, -0.085), (0, 0, -0.115), 0.07, 0.03, seg=8)                          # hood
    cyl(bm, (0, 0, -0.115), (0, 0, -0.125), 0.072, seg=8)
    for i in range(4):
        a = math.pi / 4 + i * math.pi / 2
        x, y = 0.058 * math.cos(a), 0.058 * math.sin(a)
        cyl(bm, (x, y, -0.125), (x, y, -0.30), 0.008, seg=4)
    cyl(bm, (0, 0, -0.30), (0, 0, -0.335), 0.075, 0.065, seg=8)                         # base
    o = obj_from_bm(bm, "lantern_frame")
    set_mats(o, ["iron"])
    shade(o, False)
    grime(o, 0.8, mud=False)
    parts.append(o)
    bm = bmesh.new()
    cyl(bm, (0, 0, -0.125), (0, 0, -0.30), 0.052, seg=8)
    o = obj_from_bm(bm, "lantern_glass")
    set_mats(o, ["glass"])
    shade(o, False)
    parts.append(o)
    return parts


def build_jar():
    bm = bmesh.new()
    # lathe profile (r, z): neck held in the fist, belly below
    prof = [(0.0, -0.31), (0.06, -0.305), (0.085, -0.27), (0.10, -0.20), (0.095, -0.13), (0.07, -0.08),
            (0.038, -0.05), (0.032, 0.0), (0.04, 0.04), (0.034, 0.05)]
    seg = 12
    rows = []
    for r, z in prof:
        rows.append([bm.verts.new((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z))
                     for i in range(seg)])
    for a, b in zip(rows, rows[1:]):
        for i in range(seg):
            bm.faces.new((a[i], a[(i + 1) % seg], b[(i + 1) % seg], b[i]))
    bm.faces.new(rows[-1])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    o = obj_from_bm(bm, "jar_body")
    set_mats(o, ["clay", "tar"])
    # tar drips from the mouth: faces whose angle falls in a few streaks
    for p in o.data.polygons:
        c = p.center
        a = math.atan2(c.y, c.x)
        streak = math.sin(a * 3 + 0.7) > 0.55 and c.z > -0.05 - 0.12 * (math.sin(a * 7) * 0.5 + 0.5)
        p.material_index = 1 if (streak or c.z > 0.035) else 0
    shade(o)
    grime(o, 0.9, mud=False)
    bm = bmesh.new()
    cyl(bm, (0, 0, 0.05), (0, 0, 0.085), 0.03, 0.026, seg=8)                          # cork
    ring(bm, Vector((0, 0, -0.02)), 0.038, 0.009, seg=12, minor=4)                    # rope
    ring(bm, Vector((0, 0, -0.065)), 0.058, 0.009, seg=12, minor=4)
    o2 = obj_from_bm(bm, "jar_rope")
    set_mats(o2, ["rope"])
    shade(o2)
    grime(o2, 0.9, mud=False)
    return [o, o2]


def build_pickaxe():
    bm = bmesh.new()
    cyl(bm, (0, 0.08, 0), (0, -0.62, 0), 0.02, 0.025, seg=6)                          # haft along -Y
    o = obj_from_bm(bm, "pick_haft")
    set_mats(o, ["wood"])
    shade(o)
    grime(o, 1.0, mud=False)
    bm = bmesh.new()
    box(bm, Vector((0, -0.58, 0)), (0.05, 0.07, 0.07))                                 # collar
    for s in (1, -1):                                                                   # curved pick arms
        pts = [Vector((0, -0.58, 0.03 * s)), Vector((0, -0.565, 0.14 * s)), Vector((0, -0.535, 0.25 * s))]
        for a, b, r1, r2 in ((pts[0], pts[1], 0.03, 0.022), (pts[1], pts[2], 0.022, 0.004)):
            cyl(bm, a, b, r1, r2, seg=5)
    o2 = obj_from_bm(bm, "pick_head")
    set_mats(o2, ["iron"])
    shade(o2, False)
    grime(o2, 0.7, mud=False)
    return [o, o2]


def export_items():
    out = {}
    for name, fn in (("item_lantern_01", build_lantern), ("item_oil_jar_01", build_jar),
                     ("item_pickaxe_01", build_pickaxe)):
        objs = fn()
        export.export_asset(objs, name, "char", pivot="origin")
        out[name] = objs
    return out


# ---------------------------------------------------------------- clips

IDLE_U = Vector((0.30, 0.04, -0.95))      # left upper arm, chest frame
IDLE_F = Vector((0.24, -0.36, -0.90))     # left forearm


def arm_pose(side, u, f, hand=None):
    sx = 1 if side == "l" else -1
    u = Vector((u[0] * sx, u[1], u[2]))
    f = Vector((f[0] * sx, f[1], f[2]))
    d = {f"upperarm.{side}": {"aim": tuple(u), "ref": "spine_02"},
         f"forearm.{side}": {"aim": tuple(f), "ref": "spine_02"}}
    if hand is not None:
        d[f"hand.{side}"] = hand
    return d


def rotx(v, deg):
    return Euler((math.radians(deg), 0, 0)).to_matrix() @ Vector(v)


def legs(tl=0, sl=0, fl=None, tr=0, sr=0, fr=None, spread=0):
    fl = -(tl + sl) * 0.6 if fl is None else fl
    fr = -(tr + sr) * 0.6 if fr is None else fr
    return {"thigh.l": {"e": (tl, 0, -spread)}, "shin.l": {"e": (sl, 0, 0)}, "foot.l": {"e": (fl, 0, 0)},
            "thigh.r": {"e": (tr, 0, spread)}, "shin.r": {"e": (sr, 0, 0)}, "foot.r": {"e": (fr, 0, 0)}}


HANG = {"w": (0, 0, 0)}      # hand keeps its rest orientation in the world: lantern/jar hang straight


def idle_pose(breath=0.0):
    p = {"pelvis": {"loc": (0, 0, -0.012)},
         "spine_01": {"e": (2, 0, 0)}, "spine_02": {"e": (1.5 * breath, 0, 0)},
         "neck": {"e": (-1, 0, 0)}, "head": {"e": (-2 - breath, 0, 0)},
         "clavicle.l": {"e": (0, 1.5 * breath, 0)}, "clavicle.r": {"e": (0, -1.5 * breath, 0)}}
    p.update(arm_pose("l", IDLE_U, IDLE_F, HANG))
    p.update(arm_pose("r", IDLE_U, IDLE_F, HANG))
    p.update(legs(-5, 9, None, -3, 7, None, spread=2))
    return p


def merge(*ps):
    out = {}
    for p in ps:
        for k, v in p.items():
            out[k] = dict(v)
    return out


def clip_idle():
    n = 60
    return [(f, idle_pose(math.sin(2 * math.pi * f / n))) for f in range(0, n + 1, 4)], True, {}


def cycle(n, amp_t, knee, stance_knee, bob, lean, arm_swing, fore, twist, bias=0.0):
    frames = []
    for f in range(0, n + 1, 2):
        ph = 2 * math.pi * f / n
        p = {}
        for side, off in (("l", 0.0), ("r", math.pi)):
            a = ph + off
            th = -amp_t * math.cos(a) + bias
            sh = 4 + knee * max(0.0, -math.sin(a)) ** 1.1 + stance_knee * max(0.0, math.sin(a)) ** 2
            ft = -(th + sh) * 0.55 + (8 if math.sin(a) > 0.6 else 0) * 0
            p[f"thigh.{side}"] = {"e": (th, 0, 0)}
            p[f"shin.{side}"] = {"e": (sh, 0, 0)}
            p[f"foot.{side}"] = {"e": (ft, 0, 0)}
            sw = arm_swing * math.cos(a) * (1 if side == "l" else 1)
            sx = 1 if side == "l" else -1
            u = rotx(IDLE_U, sw)
            fr = rotx(fore, sw * 0.7)
            p.update(arm_pose(side, (u.x, u.y, u.z), (fr.x * 1, fr.y, fr.z),
                              {"w": (-sw * 0.35, 0, 0)}))
            del sx
        p["pelvis"] = {"loc": (0, 0, -0.02 - bob * math.cos(2 * ph)), "e": (lean, 0, -twist * math.cos(ph))}
        p["spine_01"] = {"e": (lean * 0.4, 0, twist * 0.5 * math.cos(ph))}
        p["spine_02"] = {"e": (0, 0, twist * 0.6 * math.cos(ph))}
        p["head"] = {"e": (-lean * 1.2, 0, -twist * 0.1 * math.cos(ph))}
        frames.append((f, p))
    return frames


def clip_walk():
    return cycle(32, 24, 50, 10, 0.016, 3, 14, Vector((0.22, -0.45, -0.86)), 6), True, {}


def clip_run():
    return cycle(20, 40, 85, 14, 0.035, 12, 30, Vector((0.15, -0.80, -0.58)), 9, bias=-12), True, {}


def clip_attack_lantern():
    idle = idle_pose()
    wind = merge(idle, {
        "pelvis": {"loc": (0, 0, -0.03), "e": (0, 0, -8)},
        "spine_01": {"e": (4, 0, -12)}, "spine_02": {"e": (2, 0, -16)}, "head": {"e": (-4, 0, 18)},
    }, arm_pose("l", (-0.30, -0.75, 0.10), (-0.85, -0.20, 0.35),
                 {"pt": ((0, 0, -1), (0.1, 0.55, -0.83)), "ref": "spine_02"}),
        arm_pose("r", (0.55, 0.30, -0.78), (0.4, -0.2, -0.9), HANG),
        legs(-12, 14, None, 8, 6))
    hit = merge(idle, {
        "pelvis": {"loc": (0, -0.04, -0.06), "e": (0, 0, 8)},
        "spine_01": {"e": (8, 0, 10)}, "spine_02": {"e": (6, 0, 16)}, "head": {"e": (-10, 0, -14)},
    }, arm_pose("l", (0.45, -0.88, 0.02), (0.55, -0.82, -0.05),
                 {"pt": ((0, 0, -1), (0.35, -0.90, -0.25)), "ref": "spine_02"}),
        arm_pose("r", (0.40, 0.45, -0.80), (0.3, 0.1, -0.95), HANG),
        legs(-24, 22, None, 14, 8))
    follow = merge(hit, {
        "spine_01": {"e": (6, 0, 18)}, "spine_02": {"e": (4, 0, 22)}, "head": {"e": (-8, 0, -20)},
    }, arm_pose("l", (0.88, -0.42, -0.22), (0.85, 0.05, -0.50),
                 {"pt": ((0, 0, -1), (0.75, 0.55, -0.35)), "ref": "spine_02"}))
    return [(0, idle), (7, wind), (11, hit), (15, follow), (24, idle)], False, {"hit": 11}


def clip_attack_pickaxe():
    idle = idle_pose()
    up = merge(idle, {
        "pelvis": {"loc": (0, 0.02, -0.02), "e": (-4, 0, -6)},
        "spine_01": {"e": (-6, 0, -4)}, "spine_02": {"e": (-10, 0, -8)}, "head": {"e": (8, 0, 6)},
    }, arm_pose("r", (0.30, 0.20, 0.93), (0.10, 0.85, 0.50), {"w": (-125, 0, 0), "ref": "spine_02"}),
        arm_pose("l", (0.55, -0.45, -0.70), (0.3, -0.7, -0.6), HANG),
        legs(-18, 16, None, 10, 6))
    hit = merge(idle, {
        "pelvis": {"loc": (0, -0.06, -0.12), "e": (6, 0, 4)},
        "spine_01": {"e": (14, 0, 2)}, "spine_02": {"e": (18, 0, 6)}, "head": {"e": (-24, 0, -4)},
    }, arm_pose("r", (0.12, -0.97, 0.15), (0.08, -0.99, 0.05), {"w": (8, 0, 0), "ref": "spine_02"}),
        arm_pose("l", (0.50, 0.30, -0.80), (0.4, 0.0, -0.9), HANG),
        legs(-30, 34, None, 16, 14))
    return [(0, idle), (10, up), (13, up), (16, hit), (22, hit), (30, idle)], False, {"hit": 16}


def clip_throw():
    idle = idle_pose()
    wind = merge(idle, {
        "pelvis": {"loc": (0, 0.02, -0.03), "e": (-2, 0, -12)},
        "spine_01": {"e": (-4, 0, -10)}, "spine_02": {"e": (-8, 0, -20)}, "head": {"e": (6, 0, 26)},
    }, arm_pose("r", (0.80, 0.45, 0.40), (0.15, 0.35, 0.92)),
        arm_pose("l", (0.40, -0.85, -0.30), (0.3, -0.9, -0.2), HANG),
        legs(-20, 14, None, 12, 8))
    rel = merge(idle, {
        "pelvis": {"loc": (0, -0.04, -0.05), "e": (2, 0, 10)},
        "spine_01": {"e": (8, 0, 8)}, "spine_02": {"e": (12, 0, 16)}, "head": {"e": (-14, 0, -18)},
    }, arm_pose("r", (0.20, -0.80, 0.55), (0.0, -0.92, 0.38)),
        arm_pose("l", (0.55, 0.25, -0.80), (0.5, 0.0, -0.85), HANG),
        legs(-26, 24, None, 16, 10))
    follow = merge(rel, {
        "spine_01": {"e": (14, 0, 12)}, "spine_02": {"e": (18, 0, 20)}, "head": {"e": (-20, 0, -20)},
    }, arm_pose("r", (-0.10, -0.75, -0.62), (-0.25, -0.80, -0.5)))
    return [(0, idle), (9, wind), (13, rel), (17, follow), (26, idle)], False, {"release": 13}


def clip_hit():
    idle = idle_pose()
    rec = merge(idle, {
        "pelvis": {"loc": (0, 0.03, -0.03), "e": (-4, 0, 4)},
        "spine_01": {"e": (-8, 0, 4)}, "spine_02": {"e": (-14, 0, 6)}, "head": {"e": (-14, 0, -8)},
    }, arm_pose("l", (0.65, -0.1, -0.75), (0.6, -0.4, -0.65), HANG),
        arm_pose("r", (0.65, -0.1, -0.75), (0.6, -0.4, -0.65), HANG),
        legs(-2, 14, None, 6, 12))
    return [(0, idle), (3, rec), (14, idle)], False, {}


def clip_death():
    idle = idle_pose()
    rec = merge(idle, {
        "spine_01": {"e": (-8, 0, 0)}, "spine_02": {"e": (-16, 0, 6)}, "head": {"e": (-18, 0, 0)},
    }, arm_pose("l", (0.7, -0.1, -0.7), (0.7, -0.3, -0.65), HANG),
        arm_pose("r", (0.7, -0.1, -0.7), (0.7, -0.3, -0.65), HANG))
    buckle = merge(idle, {
        "pelvis": {"loc": (0, 0.03, -0.22), "e": (-4, 0, 0)},
        "spine_01": {"e": (14, 0, 0)}, "spine_02": {"e": (10, 0, 0)}, "head": {"e": (10, 0, 0)},
    }, arm_pose("l", (0.6, -0.2, -0.77), (0.5, -0.2, -0.85), HANG),
        arm_pose("r", (0.6, -0.2, -0.77), (0.5, -0.2, -0.85), HANG),
        legs(-40, 70, None, -30, 60))
    fall = merge(buckle, {
        "pelvis": {"loc": (0, 0.30, -0.52), "e": (-50, 0, 0)},
        "spine_01": {"e": (-6, 0, 0)}, "spine_02": {"e": (-8, 0, 0)}, "head": {"e": (-10, 0, 0)},
    }, arm_pose("l", (0.9, 0.2, 0.2), (0.9, 0.3, 0.1)), arm_pose("r", (0.9, 0.2, 0.2), (0.9, 0.3, 0.1)),
        legs(-20, 40, None, -10, 30))
    down = merge(fall, {
        "pelvis": {"loc": (0, 0.62, -0.80), "e": (-88, 0, 0)},
        "spine_01": {"e": (0, 0, 0)}, "spine_02": {"e": (0, 0, 0)}, "head": {"e": (4, 0, 12)},
    }, arm_pose("l", (0.95, -0.1, 0.25), (0.9, -0.2, 0.3)), arm_pose("r", (0.9, 0.3, 0.1), (0.95, 0.0, 0.2)),
        legs(-4, 22, 20, 4, 10, 20, spread=6))
    bounce = merge(down, {"pelvis": {"loc": (0, 0.62, -0.77), "e": (-84, 0, 0)}})
    return [(0, idle), (6, rec), (14, buckle), (24, fall), (32, down), (36, bounce), (40, down)], False, {}


CLIPS = {
    "idle": clip_idle, "walk": clip_walk, "run": clip_run,
    "attack_lantern": clip_attack_lantern, "attack_pickaxe": clip_attack_pickaxe, "throw": clip_throw,
    "hit": clip_hit, "death": clip_death,
}
HELD = {
    "default": {"handslot.l": "item_lantern_01", "handslot.r": "item_oil_jar_01"},
    "attack_pickaxe": {"handslot.l": "item_lantern_01", "handslot.r": "item_pickaxe_01"},
}


# ---------------------------------------------------------------- main

def build():
    reset()
    bones = bone_table()
    body = build_body()
    classify_body(body, bones)
    grime(body, 1.0, soot_zone=soot_body)
    gear = build_gear()
    for o, _ in gear:
        grime(o, 0.9, soot_zone=soot_body)
    arm = rig.build_armature(NAME, bones)
    rig.skin_distance(body, arm, THICK, allow=allow_body)
    for o, sk in gear:
        if isinstance(sk, str):
            rig.skin_rigid(o, arm, sk)
        else:
            rig.skin_distance(o, arm, {k: THICK[k] for k in sk}, power=4.0)
    meta = {"fps": rig.FPS, "rig": "blackwick_humanoid_v1", "height_m": 1.88, "facing": "+Z",
            "held": HELD, "clips": {}}
    for cname, fn in CLIPS.items():
        frames, loop, events = fn()
        rig.key_clip(arm, cname, frames, loop)
        meta["clips"][cname] = {"frames": frames[-1][0], "loop": loop, "events": events}
    meta["clips"]["throw"]["hide_on_release"] = "handslot.r"
    # one skinned mesh: join body + gear (materials kept as slots)
    meshes = [body] + [o for o, _ in gear]
    return arm, meshes, meta


def join(meshes):
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = NAME
    o.data.name = NAME
    # voxel remesh / decimate may emit the same faces in another order: sort for byte-stable output
    bm = bmesh.new()
    bm.from_mesh(o.data)
    rock.canonical_order(bm)
    bm.to_mesh(o.data)
    bm.free()
    return o


def main(argv):
    arm, meshes, meta = build()
    body = join(meshes)
    if "--no-export" not in argv:
        rig.export_character(arm, [body], NAME, "char", meta)
        export_items()
    if "--blend" in argv:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(argv[argv.index("--blend") + 1]))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
