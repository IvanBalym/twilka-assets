"""Contact sheet of a character's clips: the exported .glb with its held items attached to handslot bones.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_char.py -- <char_id> [--biome neutral]
        [--view game|three|front|side] [--tiles idle:0,walk:8,...] [--size 384] [--out previews/x.png]

Default tiles: rest pose and the key frames of every clip in <char_id>.json (events marked).
Items come from <char_id>.json → held (per clip, else "default").
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import img  # noqa: E402
import style  # noqa: E402

ROOT = style._ROOT
VIEWS = {"game": (58, 45), "three": (14, 35), "front": (5, 0), "side": (5, 90)}


def arg(argv, k, d=None):
    return argv[argv.index(k) + 1] if k in argv else d


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def default_tiles(meta):
    t = [("rest", 0)]
    for name, c in meta["clips"].items():
        n = c["frames"]
        ev = list(c.get("events", {}).values())
        if c["loop"]:
            t += [(name, 0), (name, n // 4)] if name != "idle" else [(name, n // 4)]
        else:
            fs = sorted(set([max(1, (ev[0] if ev else n // 2) - 4)] + ev + [min(n, (ev[0] if ev else n // 2) + 5)]))
            if name == "death":
                fs = [n // 3, n]
            t += [(name, f) for f in fs]
    return t


def main(argv):
    cid = argv[0]
    meta = json.load(open(os.path.join(ROOT, "raw", "char", cid + ".json")))
    biome = arg(argv, "--biome", "neutral")
    view = arg(argv, "--view", "three")
    size = int(arg(argv, "--size", "384"))
    tiles = [(s.split(":")[0], int(s.split(":")[1])) for s in arg(argv, "--tiles").split(",")] \
        if "--tiles" in argv else default_tiles(meta)
    out = arg(argv, "--out", os.path.join("previews", f"char_{cid}_{view}_{biome}.png"))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    cam = style.preview_scene(biome, resolution=(size, size))
    objs = import_glb(os.path.join(ROOT, "raw", "char", cid + ".glb"))
    arm = next(o for o in objs if o.type == "ARMATURE")
    items = {}
    for iid in sorted({i for h in meta["held"].values() for i in h.values()}):
        io = import_glb(os.path.join(ROOT, "raw", "char", iid + ".glb"))
        items[iid] = io
    # attach at rest: the item's frame = handslot rest frame (identity in glTF space)
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    slots = {}
    for iid, io in items.items():
        slot = next(s for h in meta["held"].values() for s, i in h.items() if i == iid)
        pb = arm.pose.bones[slot]
        head = arm.matrix_world @ pb.head
        for o in io:
            if o.parent is None:
                o.parent, o.parent_type, o.parent_bone = arm, "BONE", slot
                o.matrix_world = Matrix.Translation(head)
        slots[iid] = slot
    arm.data.pose_position = "POSE"

    # ground disc
    bpy.ops.mesh.primitive_circle_add(vertices=48, radius=1.6, fill_type="NGON")
    g = bpy.context.object
    g.data.materials.append(style.material("pv_ground", "dirt", base_color="#3a3630"))

    # camera framing a 2.3 m box around the character
    pitch, yaw = (math.radians(a) for a in VIEWS[view])
    cam.data.angle = math.radians(30)
    c = Vector((0, 0, 0.95))
    dist = 1.45 / math.sin(math.radians(15))
    d = Vector((math.cos(pitch) * math.sin(yaw), -math.cos(pitch) * math.cos(yaw), math.sin(pitch)))
    cam.location = c + d * dist
    cam.rotation_euler = (math.pi / 2 - pitch, 0, yaw)
    sc = bpy.context.scene
    sc.render.film_transparent = False

    tmp = os.path.join(bpy.app.tempdir or "/tmp", "pv_char")
    os.makedirs(tmp, exist_ok=True)
    paths = []
    for i, (clip, f) in enumerate(tiles):
        held = meta["held"].get(clip, meta["held"]["default"])
        for iid, io in items.items():
            show = held.get(slots[iid]) == iid
            ev = meta["clips"].get(clip, {})
            if show and ev.get("hide_on_release") == slots[iid] and f >= ev["events"].get("release", 1e9):
                show = False
            for o in io:
                o.hide_render = not show
        if clip == "rest":
            arm.animation_data.action = None if arm.animation_data else None
            arm.data.pose_position = "REST"
        else:
            arm.data.pose_position = "POSE"
            act = bpy.data.actions[clip]
            arm.animation_data.action = act
            if hasattr(arm.animation_data, "action_suitable_slots") and arm.animation_data.action_suitable_slots:
                arm.animation_data.action_slot = arm.animation_data.action_suitable_slots[0]
        sc.frame_set(f)
        p = os.path.join(tmp, f"t{i:02d}.png")
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)

    cols = min(6, len(paths))
    rows = math.ceil(len(paths) / cols)
    sheet = np.zeros((rows * size, cols * size, 4), np.float32)
    sheet[..., :3] = (0.08, 0.08, 0.08)
    sheet[..., 3] = 1
    for i, p in enumerate(paths):
        a = img.read_png(p)
        r, cidx = divmod(i, cols)
        y0 = (rows - 1 - r) * size
        sheet[y0:y0 + size, cidx * size:(cidx + 1) * size] = a
    img.write_png(os.path.join(ROOT, out), sheet)
    print("tiles:", " ".join(f"{c}:{f}" for c, f in tiles))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])
