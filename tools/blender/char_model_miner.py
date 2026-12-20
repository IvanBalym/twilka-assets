"""Hero: the miner, model only, T-pose. Sculpted with signed distance fields, baked to a game mesh.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/char_model_miner.py -- [--quick] [--no-export]
        [--preview previews/char_model_miner_01.png] [--parts head,hair,...]

How it is made
  1. Each part (head, hair, cap, shirt, vest, arms+hands, trousers, boots, belt, pad, ...) is a signed
     distance field (lib/sdf.py): smooth unions of ellipsoids / round cones / rounded boxes, subtractions for
     eye sockets and the open vest, offsets for clothing layers, value noise for folds and beard strands.
  2. Every field is meshed at 3–5 mm (OpenVDB → Volume to Mesh): the high-poly sculpt.
  3. A copy is decimated to the game budget and UV-unwrapped: the low-poly game mesh.
  4. Cycles bakes high → low: a hand-painted albedo (base colour × material noise × AO × top light ×
     cavity/edge wear × dirt) and a tangent normal map (OpenGL). 1024².
  --quick renders the high-poly parts in flat colours (fast shape iterations, no bake, no export).

Look: Warcraft III hero proportions — barrel chest, wide shoulders, thick forearms, big hands, short sturdy
legs, heavy boots, small head with a big nose, bushy brows and a full beard; leather miner's cap; dirty linen
shirt with rolled sleeves, open leather vest, leather shoulder pad on the left, wool trousers bunched over the
boots, leather wrist wraps, belt with pouches; the hero accent (#3f6f8a) only on the neckerchief.
Facing -Y in Blender (+Z in glTF), feet on z = 0.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import export  # noqa: E402
import rock  # noqa: E402
import sdf  # noqa: E402
import style  # noqa: E402
from sdf import band, capsule, ellipsoid, fbm, noise, rbox, smax, smin, sphere, torus, union  # noqa: E402

NAME = "char_model_miner_01"
TEX = 1024
ROOT = style._ROOT

# ---------------------------------------------------------------- landmarks (T-pose)
SH = (0.33, 0.0, 1.45)        # shoulder joint
EL = (0.645, 0.012, 1.45)     # elbow
WR = (0.905, 0.0, 1.443)      # wrist
LEG_X = 0.13


def sym(P):
    """Mirror: evaluate a left-side (+X) shape for both sides."""
    Q = P.copy()
    Q[:, 0] = np.abs(Q[:, 0])
    return Q


# ---------------------------------------------------------------- body core (under the clothes)

def torso_core(P):
    Q = sym(P)
    return union([
        ellipsoid(P, (0, 0.01, 0.99), (0.20, 0.15, 0.13)),
        ellipsoid(P, (0, 0.0, 1.12), (0.225, 0.17, 0.13)),
        ellipsoid(P, (0, -0.01, 1.315), (0.30, 0.205, 0.205)),             # barrel chest
        ellipsoid(Q, (0.115, -0.125, 1.375), (0.13, 0.08, 0.095)),         # pecs
        ellipsoid(P, (0, 0.05, 1.30), (0.29, 0.17, 0.195)),                # lats
        capsule(Q, (0.0, 0.035, 1.565), (0.27, 0.015, 1.50), 0.07, 0.09),  # traps
        ellipsoid(Q, (0.345, 0.0, 1.452), (0.15, 0.14, 0.14)),             # deltoids
        ellipsoid(P, (0, -0.085, 1.15), (0.185, 0.09, 0.115)),             # belly
    ], 0.06)


def upperarm_core(P):
    Q = sym(P)
    return union([
        capsule(Q, SH, EL, 0.115, 0.088),
        ellipsoid(Q, (0.49, -0.014, 1.466), (0.14, 0.10, 0.10)),            # biceps
        ellipsoid(Q, (0.48, 0.03, 1.445), (0.13, 0.085, 0.092)),            # triceps
    ], 0.04)


def forearm_core(P):
    Q = sym(P)
    return union([
        capsule(Q, EL, WR, 0.095, 0.06),
        ellipsoid(Q, (EL[0] + 0.08, 0.0, 1.453), (0.12, 0.098, 0.09)),      # big forearm
    ], 0.035)


# ---------------------------------------------------------------- parts

def part_head(P):
    Q = sym(P)
    d = union([
        capsule(P, (0, 0.008, 1.47), (0, -0.004, 1.63), 0.074, 0.066),       # neck
        ellipsoid(P, (0, 0.015, 1.742), (0.097, 0.112, 0.112)),              # cranium
        rbox(P, (0, -0.032, 1.638), (0.079, 0.062, 0.052), 0.042),          # square jaw
        ellipsoid(P, (0, -0.086, 1.612), (0.042, 0.03, 0.036)),              # chin
        ellipsoid(Q, (0.058, -0.074, 1.688), (0.036, 0.026, 0.026)),         # cheekbones
    ], 0.03)
    brow = capsule(Q, (0.0, -0.093, 1.727), (0.072, -0.082, 1.733), 0.022, 0.017)
    d = smin(d, brow, 0.018)
    nose = union([
        capsule(P, (0, -0.098, 1.718), (0, -0.133, 1.674), 0.013, 0.019),
        sphere(P, (0, -0.131, 1.668), 0.023),
        ellipsoid(Q, (0.019, -0.117, 1.664), (0.015, 0.013, 0.012)),
    ], 0.012)
    d = smin(d, nose, 0.012)
    d = smax(d, -sphere(Q, (0.037, -0.099, 1.702), 0.0145), 0.012)           # eye sockets
    ear = ellipsoid(Q, (0.097, 0.012, 1.70), (0.017, 0.031, 0.043))
    ear = smax(ear, -ellipsoid(Q, (0.104, 0.008, 1.70), (0.008, 0.018, 0.028)), 0.004)
    d = smin(d, ear, 0.01)
    return d


def part_eyes(P):
    Q = sym(P)
    return ellipsoid(Q, (0.037, -0.089, 1.701), (0.0125, 0.011, 0.0095))


def part_hair(P):
    Q = sym(P)
    beard = union([
        ellipsoid(P, (0, -0.072, 1.603), (0.088, 0.068, 0.078)),
        capsule(P, (0, -0.095, 1.585), (0, -0.118, 1.495), 0.062, 0.026),
        capsule(Q, (0.086, -0.015, 1.705), (0.078, -0.058, 1.632), 0.022, 0.032),   # sideburns
    ], 0.035)
    # strands: vertical grooves wobbling with noise
    beard = beard + 0.0032 * np.sin(P[:, 0] * 150 + 7 * noise(P, 18, 3)) * sdf.smoothstep(1.67, 1.60, P[:, 2])
    beard = smax(beard, -ellipsoid(P, (0, -0.03, 1.69), (0.09, 0.07, 0.04)), 0.02)   # keep the cheeks clear
    mous = union([
        capsule(Q, (0.0, -0.132, 1.651), (0.042, -0.122, 1.638), 0.016, 0.014),
        capsule(Q, (0.042, -0.122, 1.638), (0.062, -0.106, 1.598), 0.014, 0.008),
    ], 0.01)
    brows = capsule(Q, (0.019, -0.111, 1.722), (0.072, -0.096, 1.734), 0.0135, 0.0100)
    brows = brows - 0.0025 * noise(P, 160, 5)
    back = ellipsoid(P, (0, 0.05, 1.71), (0.10, 0.085, 0.06))                # hair under the cap
    back = back + 0.0025 * np.sin(np.arctan2(P[:, 1], P[:, 0]) * 40 + 4 * noise(P, 25, 4))
    return union([beard, mous, brows, back], 0.006)


def part_cap(P):
    dome = ellipsoid(P, (0, 0.012, 1.762), (0.109, 0.123, 0.098))
    dome = smax(dome, -(P[:, 2] - (1.742 + 0.02 * (P[:, 1] > 0) * P[:, 1] / 0.12)), 0.004)
    seams = 0.0015 * (np.abs(np.sin(np.arctan2(P[:, 1], P[:, 0]) * 3)) > 0.97)
    dome = dome + seams
    rim = torus(P, (0, 0.012, 1.748), 0.104, 0.011, "z", (1.0, 1.13))
    brim = ellipsoid(P, (0, -0.112, 1.748), (0.104, 0.078, 0.011))
    brim = smax(brim, -(P[:, 1] + 0.06), 0.01)       # only the front half
    return union([dome, rim, brim], 0.008)


def part_shirt(P):
    Q = sym(P)
    body = smin(torso_core(P), upperarm_core(P), 0.05)
    fore = forearm_core(P)
    body = smin(body, fore, 0.02)
    # folds: rings around the sleeves near the elbow and armpit, loose wrinkles on the torso
    arm = sdf.smoothstep(0.30, 0.40, np.abs(P[:, 0]))
    fold_arm = noise(P * np.array([3.0, 0.6, 0.6]), 9, 11) * arm
    fold_torso = noise(P * np.array([1.0, 1.0, 0.4]), 8, 12) * (1 - arm)
    d = body - 0.012 - 0.007 * fold_arm - 0.005 * fold_torso
    # extent: sleeves end at the roll, torso tucked under the belt, collar opening
    d = smax(d, np.abs(P[:, 0]) - (EL[0] + 0.065), 0.01)
    d = smax(d, 1.0 - P[:, 2], 0.01)
    d = smax(d, -capsule(P, (0, -0.01, 1.47), (0, -0.01, 1.70), 0.074), 0.01)
    # V of the laced neckline
    v = np.maximum(np.abs(P[:, 0]) - (0.006 + 0.05 * sdf.smoothstep(1.36, 1.52, P[:, 2])), -(P[:, 2] - 1.36))
    v = np.maximum(v, -(P[:, 1] + 0.10))
    d = smax(d, -v, 0.006)
    roll = torus(Q, (EL[0] + 0.058, 0.006, 1.452), 0.10, 0.028, "x", (0.95, 0.92))
    roll = roll - 0.004 * noise(P, 60, 13)
    collar = torus(P, (0, -0.005, 1.52), 0.083, 0.014, "z", (1.12, 1.0))
    return union([d, roll, collar], 0.008)


def part_vest(P):
    Q = sym(P)
    base = smin(torso_core(P), upperarm_core(P), 0.05)
    d = base - 0.03 + 0.004 * fbm(P * np.array([2, 2, 0.6]), 8, 2, 21)
    d = smax(d, 1.025 - P[:, 2], 0.006)                                    # hem
    d = smax(d, -ellipsoid(Q, (0.36, 0.0, 1.40), (0.125, 0.30, 0.19)), 0.03)  # armholes: shoulders stay out
    d = smax(d, -capsule(P, (0, -0.005, 1.45), (0, -0.005, 1.75), 0.105), 0.012)
    # open front: a V widening upwards
    w = 0.04 + 0.06 * sdf.smoothstep(1.05, 1.50, P[:, 2])
    opening = np.maximum(np.abs(P[:, 0]) - w, P[:, 1] + 0.02)
    d = smax(d, -opening, 0.008)
    # stitched edge bead
    return d


def part_kerchief(P):
    knot = ellipsoid(P, (0.0, -0.098, 1.488), (0.046, 0.026, 0.034))
    tails = union([capsule(P, (0.0, -0.10, 1.48), (0.018, -0.118, 1.405), 0.028, 0.012),
                   capsule(P, (0.0, -0.10, 1.48), (-0.022, -0.11, 1.42), 0.024, 0.01)], 0.01)
    ring = torus(P, (0, -0.012, 1.528), 0.08, 0.024, "z", (1.12, 1.0))
    d = union([ring, knot, tails], 0.015)
    return d - 0.003 * noise(P, 45, 31)


def part_arms(P):
    """Bare forearms and big hands (skin). Palm down, thumb forward (-Y)."""
    Q = sym(P)
    fore = forearm_core(Q * np.array([1, 1, 1]))
    fore = smax(fore, EL[0] + 0.015 - Q[:, 0], 0.005)                     # starts inside the roll
    W = WR[0]
    palm = rbox(Q, (W + 0.065, 0.0, 1.44), (0.06, 0.063, 0.028), 0.021)
    hand = smin(fore, palm, 0.025)
    fingers = []
    for y, rad, l1, l2 in ((-0.045, 0.017, 0.044, 0.036), (-0.015, 0.018, 0.048, 0.039),
                           (0.015, 0.0175, 0.046, 0.037), (0.045, 0.015, 0.038, 0.03)):
        a = np.array((W + 0.115, y, 1.443))
        b = a + np.array((l1, 0, -0.008))
        c = b + np.array((l2 * 0.8, 0, -l2 * 0.6))
        fingers.append(smin(capsule(Q, a, b, rad), capsule(Q, b, c, rad * 0.95, rad * 0.85), 0.006))
    fing = union(fingers, 0.0)
    knuckles = union([sphere(Q, (W + 0.118, y, 1.45), 0.019) for y in (-0.045, -0.015, 0.015, 0.045)], 0.004)
    thumb = smin(capsule(Q, (W + 0.03, -0.045, 1.432), (W + 0.08, -0.085, 1.425), 0.022, 0.018),
                 capsule(Q, (W + 0.08, -0.085, 1.425), (W + 0.115, -0.09, 1.414), 0.018, 0.015), 0.006)
    hand = smin(hand, knuckles, 0.012)
    hand = smin(hand, fing, 0.006)
    hand = smin(hand, thumb, 0.015)
    veins = 0.0012 * np.sin(Q[:, 0] * 90 + 5 * noise(P, 25, 41)) * sdf.smoothstep(W - 0.1, W - 0.2, Q[:, 0])
    return hand + veins


def part_wraps(P):
    Q = sym(P)
    d = band(Q, (WR[0] - 0.05, 0.0, 1.446), 0.07, 0.09, 0.022, "x", (1.0, 0.93), rr=0.006)
    d = d + 0.003 * np.sin(Q[:, 0] * 160 + Q[:, 2] * 60)                    # wraps spiral
    return d


def part_trousers(P):
    Q = sym(P)
    hip, knee, ank = (LEG_X - 0.015, 0.0, 0.92), (LEG_X, -0.022, 0.52), (LEG_X, 0.01, 0.20)
    leg = union([capsule(Q, hip, knee, 0.14, 0.105), capsule(Q, knee, ank, 0.105, 0.092)], 0.03)
    pelvis = ellipsoid(P, (0, 0.012, 0.98), (0.205, 0.158, 0.14))
    d = smin(pelvis, leg, 0.06)
    bunch = sdf.smoothstep(0.50, 0.38, P[:, 2]) * noise(P * np.array([0.5, 0.5, 2.5]), 14, 51)
    knee_f = sdf.smoothstep(0.08, 0.0, np.abs(P[:, 2] - 0.55)) * noise(P * np.array([0.6, 0.6, 2.0]), 14, 52)
    d = d - 0.010 * bunch - 0.006 * knee_f - 0.003 * noise(P * np.array([1, 1, 0.3]), 9, 53)
    d = smax(d, P[:, 2] - 1.045, 0.005)
    return smax(d, 0.30 - P[:, 2], 0.005)


def part_boots(P):
    Q = sym(P)
    x = LEG_X
    shaft = capsule(Q, (x, 0.012, 0.11), (x, 0.0, 0.355), 0.092, 0.102)
    foot = rbox(Q, (x, -0.05, 0.07), (0.076, 0.14, 0.064), 0.05)
    toe = ellipsoid(Q, (x, -0.158, 0.064), (0.08, 0.078, 0.06))
    d = union([shaft, foot, toe], 0.035)
    d = d + 0.0025 * fbm(P, 30, 2, 61) * sdf.smoothstep(0.12, 0.3, P[:, 2])   # creases
    cuff = torus(Q, (x, 0.004, 0.368), 0.106, 0.028, "z", (1.0, 1.05))
    sole = rbox(Q, (x, -0.048, 0.024), (0.085, 0.168, 0.024), 0.012)
    heel = rbox(Q, (x, 0.07, 0.03), (0.076, 0.05, 0.03), 0.008)
    d = union([d, cuff], 0.01)
    d = np.minimum(d, smin(sole, heel, 0.005))
    return np.maximum(d, -P[:, 2])


def part_belt(P):
    strap = band(P, (0, 0.002, 1.035), 0.222, 0.064, 0.026, "z", (1.0, 0.78), rr=0.006)
    buckle = rbox(P, (0, -0.184, 1.035), (0.044, 0.012, 0.04), 0.007)
    buckle = smax(buckle, -rbox(P, (0, -0.184, 1.035), (0.027, 0.03, 0.023), 0.003), 0.002)
    pouch1 = rbox(P, (0.19, -0.10, 0.955), (0.048, 0.032, 0.058), 0.014, rot=_rz(-40))
    flap1 = rbox(P, (0.193, -0.105, 0.99), (0.052, 0.036, 0.02), 0.008, rot=_rz(-40))
    pouch2 = rbox(P, (-0.21, -0.01, 0.955), (0.035, 0.05, 0.062), 0.014, rot=_rz(10))
    flap2 = rbox(P, (-0.215, -0.01, 0.993), (0.039, 0.054, 0.02), 0.008, rot=_rz(10))
    rag = rbox(P, (0.06, 0.168, 0.93), (0.055, 0.012, 0.085), 0.01, rot=_rz(12))
    rag = rag + 0.006 * noise(P, 25, 71)
    return union([strap, smin(pouch1, flap1, 0.004), smin(pouch2, flap2, 0.004), rag], 0.004), buckle


def _rz(a):
    a = math.radians(a)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def part_pad(P):
    """Layered leather pad on the left shoulder, with rivets."""
    def plate(c, r, cut_z):
        o = ellipsoid(P, c, r)
        i = ellipsoid(P, c, (r[0] - 0.012, r[1] - 0.012, r[2] - 0.012))
        d = np.maximum(o, -i)
        n = np.array([0.45, 0, 1.0])
        n /= np.linalg.norm(n)
        return smax(d, -((P - np.array([0.30, 0, cut_z])) @ n), 0.004)
    top = plate((0.35, 0.0, 1.475), (0.185, 0.18, 0.15), 1.44)
    low = plate((0.41, 0.0, 1.445), (0.16, 0.172, 0.13), 1.37)
    d = np.minimum(top, low)
    riv = []
    for k in range(5):
        a = math.radians(-60 + k * 30)
        riv.append(sphere(P, (0.35 + 0.16 * math.cos(a) * 0.9, 0.16 * math.sin(a), 1.53 - 0.07 * math.cos(a)), 0.01))
    return d, union(riv, 0.0)


# ---------------------------------------------------------------- part table

# name: (fn, bounds lo, hi, voxel, colour key, low-poly tris, symmetric)
def parts():
    def belt_strap(P):
        return part_belt(P)[0]

    def belt_buckle(P):
        return part_belt(P)[1]

    def pad(P):
        return part_pad(P)[0]

    def rivets(P):
        return part_pad(P)[1]

    return {
        "head": (part_head, (-0.13, -0.17, 1.44), (0.13, 0.14, 1.87), 0.003, "skin", 850, True),
        "eyes": (part_eyes, (-0.06, -0.105, 1.68), (0.06, -0.065, 1.72), 0.002, "eye", 60, True),
        "hair": (part_hair, (-0.13, -0.17, 1.46), (0.13, 0.15, 1.78), 0.003, "hair", 620, True),
        "cap": (part_cap, (-0.13, -0.18, 1.72), (0.13, 0.15, 1.87), 0.003, "cap", 320, True),
        "shirt": (part_shirt, (-0.76, -0.27, 0.97), (0.76, 0.26, 1.64), 0.005, "shirt", 1150, True),
        "vest": (part_vest, (-0.36, -0.27, 0.99), (0.36, 0.27, 1.62), 0.005, "vest", 560, True),
        "kerchief": (part_kerchief, (-0.12, -0.15, 1.38), (0.12, 0.10, 1.57), 0.003, "accent", 130, False),
        "arms": (part_arms, (-1.12, -0.13, 1.35), (1.12, 0.12, 1.55), 0.003, "skin", 1050, True),
        "wraps": (part_wraps, (-0.92, -0.10, 1.36), (0.92, 0.10, 1.53), 0.003, "leather_dark", 170, True),
        "trousers": (part_trousers, (-0.30, -0.21, 0.27), (0.30, 0.21, 1.07), 0.005, "trousers", 700, True),
        "boots": (part_boots, (-0.25, -0.26, 0.0), (0.25, 0.17, 0.42), 0.004, "boots", 580, True),
        "belt": (belt_strap, (-0.29, -0.23, 0.86), (0.29, 0.23, 1.08), 0.004, "leather_dark", 380, False),
        "buckle": (belt_buckle, (-0.06, -0.21, 0.99), (0.06, -0.16, 1.08), 0.002, "iron", 60, True),
        "pad": (pad, (0.15, -0.21, 1.30), (0.60, 0.21, 1.65), 0.004, "leather_dark", 260, False),
        "rivets": (rivets, (0.28, -0.19, 1.42), (0.52, 0.19, 1.58), 0.002, "iron", 80, False),
    }


# ---------------------------------------------------------------- paint (bake shader per colour key)

PAINT = {
    # key: (base colour, noise scale, variation, edge wear, dirt)
    "skin": ("#a8785e", 40, 0.10, 0.10, 0.25),
    "eye": ("#1a1310", 10, 0.0, 0.0, 0.0),
    "hair": ("#3e2a1c", 120, 0.18, 0.12, 0.05),
    "cap": ("#4b3423", 30, 0.14, 0.30, 0.20),
    "shirt": ("#76684e", 60, 0.12, 0.05, 0.55),
    "vest": ("#5a3c27", 25, 0.14, 0.35, 0.25),
    "leather_dark": ("#3a2a1e", 30, 0.12, 0.30, 0.25),
    "trousers": ("#4c443b", 50, 0.10, 0.06, 0.55),
    "boots": ("#33261c", 30, 0.12, 0.35, 0.70),
    "iron": ("#6a625a", 40, 0.15, 0.50, 0.15),
    "accent": (style.load()["characters"]["factions"]["hero"]["accent"], 50, 0.10, 0.05, 0.25),
}
DIRT = "#3b3128"


def paint_material(key):
    """Cycles emission shader that paints the albedo (baked high → low)."""
    base, scale, var, wear, dirt = PAINT[key]
    m = bpy.data.materials.new(f"paint_{key}")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    L = nt.links.new
    out = N("ShaderNodeOutputMaterial")
    em = N("ShaderNodeEmission")
    L(em.outputs[0], out.inputs["Surface"])

    def math_node(op, a, b=None, clamp=False):
        n = N("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L(v, n.inputs[i])
        return n.outputs[0]

    def mrange(v, a, b, c=0.0, d=1.0):
        n = N("ShaderNodeMapRange")
        L(v, n.inputs["Value"])
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = a, b
        n.inputs["To Min"].default_value, n.inputs["To Max"].default_value = c, d
        n.clamp = True
        return n.outputs[0]

    def mix(fac, a, b, blend="MIX"):
        n = N("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend
        for sock, v in (("Factor", fac), ("A", a), ("B", b)):
            s = n.inputs[sock] if sock == "Factor" else next(i for i in n.inputs if i.name == sock and i.type == "RGBA")
            if isinstance(v, (int, float)):
                s.default_value = v
            elif isinstance(v, tuple):
                s.default_value = v
            else:
                L(v, s)
        return next(o for o in n.outputs if o.type == "RGBA")

    tc = N("ShaderNodeTexCoord")
    geo = N("ShaderNodeNewGeometry")
    ao = N("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.06
    nz = N("ShaderNodeSeparateXYZ")
    L(geo.outputs["Normal"], nz.inputs[0])
    pos = N("ShaderNodeSeparateXYZ")
    L(geo.outputs["Position"], pos.inputs[0])

    col = style.hex_to_linear(base)
    # material noise (colour variation)
    tx = N("ShaderNodeTexNoise")
    tx.inputs["Scale"].default_value = scale
    tx.inputs["Detail"].default_value = 6
    L(tc.outputs["Object"], tx.inputs["Vector"])
    v = mrange(tx.outputs["Fac"], 0.3, 0.7, 1 - var, 1 + var)
    rgb = N("ShaderNodeRGB")
    rgb.outputs[0].default_value = col
    c = mix(1.0, rgb.outputs[0], N_val(N, L, v), "MULTIPLY")
    if key == "hair":   # strands
        wv = N("ShaderNodeTexWave")
        wv.wave_type, wv.bands_direction = "BANDS", "X"
        wv.inputs["Scale"].default_value = 60
        wv.inputs["Distortion"].default_value = 8
        L(tc.outputs["Object"], wv.inputs["Vector"])
        c = mix(mrange(wv.outputs["Fac"], 0.0, 1.0, 0.0, 0.35), c, (0.01, 0.006, 0.004, 1), "MIX")
    if key in ("shirt", "trousers", "accent"):   # weave
        wv = N("ShaderNodeTexWave")
        wv.inputs["Scale"].default_value = 140
        L(tc.outputs["Object"], wv.inputs["Vector"])
        c = mix(0.08, c, wv.outputs["Color"], "MULTIPLY")
    if key == "skin":   # warm nose / cheeks, soot
        d_nose = N("ShaderNodeVectorMath")
        d_nose.operation = "DISTANCE"
        L(geo.outputs["Position"], d_nose.inputs[0])
        d_nose.inputs[1].default_value = (0, -0.12, 1.675)
        warm = mrange(d_nose.outputs["Value"], 0.07, 0.02)
        c = mix(math_node("MULTIPLY", warm, 0.45), c, style.hex_to_linear("#a2503c"), "MIX")
    # dirt: low on the body, blotches everywhere
    tn = N("ShaderNodeTexNoise")
    tn.inputs["Scale"].default_value = 7
    tn.inputs["Detail"].default_value = 4
    L(tc.outputs["Object"], tn.inputs["Vector"])
    blot = mrange(tn.outputs["Fac"], 0.48, 0.68)
    low = mrange(pos.outputs["Z"], 0.6, 0.0)
    dmask = math_node("MULTIPLY", math_node("MAXIMUM", math_node("MULTIPLY", blot, 0.7), low), dirt)
    c = mix(dmask, c, style.hex_to_linear(DIRT), "MIX")
    # top light (hand-painted feel) and AO
    light = mrange(nz.outputs["Z"], -1.0, 1.0, 0.62, 1.16)
    c = mix(1.0, c, N_val(N, L, light), "MULTIPLY")
    aof = mrange(ao.outputs["AO"], 0.0, 1.0, 0.22, 1.0)
    c = mix(1.0, c, N_val(N, L, aof), "MULTIPLY")
    # cavity darken / edge wear from pointiness of the high-poly
    edge = mrange(geo.outputs["Pointiness"], 0.52, 0.62)
    cav = mrange(geo.outputs["Pointiness"], 0.48, 0.40)
    c = mix(math_node("MULTIPLY", cav, 0.45), c, (0.0, 0.0, 0.0, 1.0), "MIX")
    c = mix(math_node("MULTIPLY", edge, wear), c, (1.0, 0.9, 0.75, 1.0), "SCREEN")
    L(c, em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    return m


def N_val(N, L, v):
    """A float socket as a grey colour."""
    n = N("ShaderNodeCombineColor")
    for i in range(3):
        L(v, n.inputs[i])
    return n.outputs[0]


QUICK = {k: v[0] for k, v in PAINT.items()}


def quick_material(key):
    m = bpy.data.materials.get(f"quick_{key}")
    if m:
        return m
    return style.material(f"quick_{key}", "cloth", base_color=QUICK[key])


# ---------------------------------------------------------------- build

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def build_high(only=None):
    highs = {}
    for name, (fn, lo, hi, vox, key, tris, symm) in parts().items():
        if only and name not in only:
            continue
        o = sdf.to_mesh(fn, lo, hi, vox, f"hi_{name}")
        o["key"], o["tris"], o["sym"] = key, tris, symm
        highs[name] = o
        print(f"high {name}: {len(o.data.polygons)} faces")
    return highs


def make_low(high):
    o = high.copy()
    o.data = high.data.copy()
    o.name = high.name.replace("hi_", "lo_")
    bpy.context.scene.collection.objects.link(o)
    d = o.modifiers.new("dec", "DECIMATE")
    faces = sum(len(p.vertices) - 2 for p in o.data.polygons)
    d.ratio = min(1.0, high["tris"] / max(faces, 1))
    d.use_symmetry = bool(high["sym"])
    d.symmetry_axis = "X"
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    old = o.data
    o.data = me
    bpy.data.meshes.remove(old)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = name
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    rock.canonical_order(bm)
    bm.to_mesh(o.data)
    bm.free()
    return o


def unwrap(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    if not o.data.uv_layers:
        o.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.006, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(margin=0.006, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")


def bake(highs, low, tmp):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 16
    sc.render.bake.use_selected_to_active = True
    sc.render.bake.cage_extrusion = 0.02
    sc.render.bake.max_ray_distance = 0.05
    sc.render.bake.margin = 8
    for h in highs.values():
        h.data.materials.clear()
        h.data.materials.append(paint_material(h["key"]) if f"paint_{h['key']}" not in bpy.data.materials
                                else bpy.data.materials[f"paint_{h['key']}"])
    imgs = {}
    for kind in ("albedo", "normal"):
        im = bpy.data.images.new(f"{NAME}_{kind}", TEX, TEX, alpha=False)
        im.colorspace_settings.name = "sRGB" if kind == "albedo" else "Non-Color"
        imgs[kind] = im
    tm = bpy.data.materials.new("bake_target")
    tm.use_nodes = True
    node = tm.node_tree.nodes.new("ShaderNodeTexImage")
    tm.node_tree.nodes.active = node
    low.data.materials.clear()
    low.data.materials.append(tm)
    bpy.ops.object.select_all(action="DESELECT")
    for h in highs.values():
        h.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    paths = {}
    for kind, btype in (("albedo", "EMIT"), ("normal", "NORMAL")):
        node.image = imgs[kind]
        kw = {"normal_space": "TANGENT", "normal_g": "POS_Y"} if kind == "normal" else {}
        bpy.ops.object.bake(type=btype, **kw)
        p = os.path.join(tmp, f"{NAME}_{kind}.png")
        imgs[kind].filepath_raw = p
        imgs[kind].file_format = "PNG"
        imgs[kind].save()
        paths[kind] = p
        print("baked", kind)
    return paths


def preview(objs, out, size=512):
    """Front, 3/4, side, back and a face close-up in the neutral preview light."""
    import img
    cam = style.preview_scene("neutral", resolution=(size, size))
    bpy.ops.mesh.primitive_circle_add(vertices=48, radius=0.9, fill_type="NGON")
    g = bpy.context.object
    g.data.materials.append(style.material("pv_ground", "dirt", base_color="#3a3630"))
    sc = bpy.context.scene
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            sc.render.engine = eng
            break
        except TypeError:
            continue
    views = [(5, 0, (0, 0, 0.95), 1.25), (12, 35, (0, 0, 0.95), 1.25), (5, 90, (0, 0, 0.95), 1.25),
             (8, 180, (0, 0, 0.95), 1.25), (4, 22, (0, -0.02, 1.68), 0.17), (20, 30, (0.78, 0, 1.44), 0.3)]
    tmp = os.path.join(bpy.app.tempdir or "/tmp", "pv_model")
    os.makedirs(tmp, exist_ok=True)
    tiles = []
    from mathutils import Vector
    for i, (pitch, yaw, c, half) in enumerate(views):
        p, y = math.radians(pitch), math.radians(yaw)
        d = Vector((math.cos(p) * math.sin(y), -math.cos(p) * math.cos(y), math.sin(p)))
        cam.data.angle = math.radians(30)
        dist = half / math.tan(math.radians(15))
        cam.location = Vector(c) + d * dist
        cam.rotation_euler = (math.pi / 2 - p, 0, y)
        cam.data.clip_start = 0.01
        sc.render.filepath = os.path.join(tmp, f"v{i}.png")
        bpy.ops.render.render(write_still=True)
        tiles.append(img.read_png(sc.render.filepath))
    cols = 3
    rows = 2
    sheet = np.zeros((rows * size, cols * size, 4), np.float32)
    for i, t in enumerate(tiles):
        r, cc = divmod(i, cols)
        y0 = (rows - 1 - r) * size
        sheet[y0:y0 + size, cc * size:(cc + 1) * size] = t
    img.write_png(os.path.join(ROOT, out), sheet)


def main(argv):
    quick = "--quick" in argv
    only = argv[argv.index("--parts") + 1].split(",") if "--parts" in argv else None
    out = argv[argv.index("--preview") + 1] if "--preview" in argv else None
    reset()
    highs = build_high(only)
    if quick:
        for h in highs.values():
            h.data.materials.append(quick_material(h["key"]))
        preview(list(highs.values()), out or f"previews/{NAME}_quick.png")
        return
    lows = [make_low(h) for h in highs.values()]
    low = join(lows, NAME)
    print("low tris", len(low.data.polygons))
    unwrap(low)
    tmp = os.path.join(bpy.app.tempdir or "/tmp", "bake")
    os.makedirs(tmp, exist_ok=True)
    paths = bake(highs, low, tmp)
    for h in highs.values():
        h.hide_render = True
    low.data.materials.clear()
    low.data.materials.append(style.material(f"{NAME}_mat", "cloth", albedo=paths["albedo"], normal=paths["normal"]))
    if "--no-export" not in argv:
        export.export_asset([low], NAME, "char")
    preview([low], out or f"previews/{NAME}.png")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
