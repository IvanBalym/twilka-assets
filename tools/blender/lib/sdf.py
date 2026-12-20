"""Signed distance sculpting in numpy → OpenVDB → Blender mesh.

Shapes are functions P (N, 3) → distance (N,), negative inside. Combine with smin / smax (smooth union /
subtraction), offset for clothing shells, noise for folds. `to_mesh(fn, bounds, voxel)` samples the field on a
grid, writes a VDB and meshes it with Volume to Mesh (marching cubes in Blender).

Coordinates: Blender, Z up, character faces -Y.
"""
import math
import os

import bpy
import numpy as np


def _v(x):
    return np.asarray(x, np.float64)


def length(a):
    return np.sqrt(np.sum(a * a, axis=-1))


# ---------------------------------------------------------------- primitives

def sphere(P, c, r):
    return length(P - _v(c)) - r


def ellipsoid(P, c, r, rot=None):
    q = P - _v(c)
    if rot is not None:
        q = q @ np.asarray(rot, np.float64)  # rot: 3x3, columns = local axes in world
    r = _v(r)
    k0 = length(q / r)
    k1 = length(q / (r * r))
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)


def capsule(P, a, b, ra, rb=None):
    """Round cone from a (radius ra) to b (radius rb) — iq's exact sdRoundCone."""
    rb = ra if rb is None else rb
    a, b = _v(a), _v(b)
    ba = b - a
    l2 = ba @ ba
    rr = ra - rb
    a2 = l2 - rr * rr
    il2 = 1.0 / l2
    pa = P - a
    y = pa @ ba
    z = y - l2
    xv = pa * l2 - np.outer(y, ba)
    x2 = np.sum(xv * xv, axis=-1)
    y2 = y * y * l2
    z2 = z * z * l2
    k = np.sign(rr) * rr * rr * x2
    out = np.empty(len(P))
    m1 = np.sign(z) * a2 * z2 > k
    m2 = (np.sign(y) * a2 * y2 < k) & ~m1
    m3 = ~(m1 | m2)
    out[m1] = np.sqrt(x2[m1] + z2[m1]) * il2 - rb
    out[m2] = np.sqrt(x2[m2] + y2[m2]) * il2 - ra
    out[m3] = (np.sqrt(x2[m3] * a2 * il2) + y[m3] * rr) * il2 - ra
    return out


def rbox(P, c, half, r=0.0, rot=None):
    q = P - _v(c)
    if rot is not None:
        q = q @ np.asarray(rot, np.float64)
    d = np.abs(q) - (_v(half) - r)
    return length(np.maximum(d, 0.0)) + np.minimum(np.max(d, axis=-1), 0.0) - r


def torus(P, c, R, r, axis="z", squash=(1.0, 1.0)):
    q = P - _v(c)
    i = "xyz".index(axis)
    j, k = [n for n in range(3) if n != i]
    ring = np.sqrt((q[:, j] / squash[0]) ** 2 + (q[:, k] / squash[1]) ** 2) - R
    return np.sqrt(ring ** 2 + q[:, i] ** 2) - r


def band(P, c, R, h, t, axis="z", squash=(1.0, 1.0), rr=0.004):
    """Flat ring (belt, cuff): radius R, height h along axis, thickness t."""
    q = P - _v(c)
    i = "xyz".index(axis)
    j, k = [n for n in range(3) if n != i]
    ring = np.sqrt((q[:, j] / squash[0]) ** 2 + (q[:, k] / squash[1]) ** 2) - R
    d = np.stack([np.abs(ring) - (t / 2 - rr), np.abs(q[:, i]) - (h / 2 - rr)], -1)
    return length(np.maximum(d, 0.0)) + np.minimum(np.max(d, axis=-1), 0.0) - rr


def plane(P, n, d0):
    """Half-space: negative where dot(p, n) < d0."""
    return P @ _v(n) / np.linalg.norm(n) - d0


def rot_to(axis_z):
    """3x3 with columns (x, y, z) where z = axis_z normalised."""
    z = _v(axis_z) / np.linalg.norm(axis_z)
    up = np.array([0, 0, 1.0]) if abs(z[2]) < 0.9 else np.array([1.0, 0, 0])
    x = np.cross(up, z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    return np.stack([x, y, z], 1)


# ---------------------------------------------------------------- operators

def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def smax(a, b, k):
    return -smin(-a, -b, k)


def union(ds, k):
    out = ds[0]
    for d in ds[1:]:
        out = smin(out, d, k)
    return out


def shell(d, inner, outer):
    """Layer between offsets inner..outer of a surface (clothes over a body)."""
    return np.maximum(d - outer, inner - d)


# ---------------------------------------------------------------- noise

def _hash(ix, iy, iz, seed):
    h = (ix * 73856093) ^ (iy * 19349663) ^ (iz * 83492791) ^ (seed * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFF).astype(np.float64) / 65535.0 * 2.0 - 1.0


def noise(P, scale, seed=0):
    """Value noise in [-1, 1], smooth (trilinear with smoothstep)."""
    q = P * scale
    i = np.floor(q).astype(np.int64)
    f = q - i
    u = f * f * (3 - 2 * f)
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (np.where(dx, u[:, 0], 1 - u[:, 0]) * np.where(dy, u[:, 1], 1 - u[:, 1])
                     * np.where(dz, u[:, 2], 1 - u[:, 2]))
                out = out + w * _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out


def fbm(P, scale, octaves=3, seed=0):
    s, a, tot = scale, 1.0, 0.0
    out = 0.0
    for o in range(octaves):
        out = out + a * noise(P, s, seed + o)
        tot += a
        s *= 2.0
        a *= 0.5
    return out / tot


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- meshing

def to_mesh(fn, lo, hi, voxel, name, tmpdir=None, chunk=400_000):
    """Sample fn on a grid over [lo, hi] and mesh the zero level set. Returns a Blender mesh object."""
    import openvdb as vdb

    lo, hi = _v(lo) - voxel * 3, _v(hi) + voxel * 3
    n = np.ceil((hi - lo) / voxel).astype(int) + 1
    xs, ys, zs = (lo[i] + np.arange(n[i]) * voxel for i in range(3))
    G = np.stack(np.meshgrid(xs, ys, zs, indexing="ij"), -1).reshape(-1, 3)
    d = np.empty(len(G))
    for s in range(0, len(G), chunk):
        d[s:s + chunk] = fn(G[s:s + chunk])
    band_w = voxel * 3
    dens = np.clip(-d, -band_w, band_w).reshape(n).astype(np.float32)
    grid = vdb.FloatGrid(-band_w)
    grid.copyFromArray(dens)
    grid.name = "density"
    m = [[voxel, 0, 0, 0], [0, voxel, 0, 0], [0, 0, voxel, 0], [lo[0], lo[1], lo[2], 1]]
    grid.transform = vdb.createLinearTransform(m)
    tmpdir = tmpdir or bpy.app.tempdir or "/tmp"
    path = os.path.join(tmpdir, f"sdf_{name}.vdb")
    vdb.write(path, grids=[grid])

    vol_data = bpy.data.volumes.new(f"vol_{name}")
    vol_data.filepath = path
    vol = bpy.data.objects.new(f"vol_{name}", vol_data)
    bpy.context.scene.collection.objects.link(vol)
    me = bpy.data.meshes.new(name)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    mod = o.modifiers.new("v2m", "VOLUME_TO_MESH")
    mod.object = vol
    mod.grid_name = "density"
    mod.threshold = 0.0
    mod.resolution_mode = "GRID"
    mod.adaptivity = 0.0
    mod.use_smooth_shade = True
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    o.data = new
    bpy.data.meshes.remove(me)
    bpy.data.objects.remove(vol)
    bpy.data.volumes.remove(vol_data)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def bounds_of(*boxes):
    lo = np.min([b[0] for b in boxes], axis=0)
    hi = np.max([b[1] for b in boxes], axis=0)
    return lo, hi


def deg(a):
    return math.radians(a)
