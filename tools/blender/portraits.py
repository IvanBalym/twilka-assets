"""HUD portraits of the hero forms: head and shoulders of the game's character models, rendered to PNG.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/portraits.py [-- <model> ...]

Models are the KayKit characters the game uses for the forms (twilka packages/shared/src/data/forms.json):
Ranger (Roughneck), Rogue (female Roughneck/Breaker), Knight (Breaker), Mage (Distiller), Skeleton_Rogue (Sloughed).
Pose: frame POSE_FRAME of Idle_A from Rig_Medium_General (same rig as the game). Camera: 3/4 from the front-left,
framed on the head bone. Light: warm key upper-left, cold rim behind-right, dim fill — the dark WC3-style HUD.
Transparent background: the HUD frame draws the per-form gradient under the picture.

Output: raw/ui/portraits/portrait_<Model>.png (128² RGBA, 2× the 56 px HUD slot) + LICENSE.txt,
contact sheet previews/ui_portraits.png. Characters come from packs/ (CC0), not modified.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACKS = os.path.join(ROOT, "packs")
OUT = os.path.join(ROOT, "raw", "ui", "portraits")
SIZE = 128
POSE_FRAME = 12

MODELS = {
    "Ranger": "KayKit_Adventurers_2.0_FREE/Characters/gltf/Ranger.glb",
    "Rogue": "KayKit_Adventurers_2.0_FREE/Characters/gltf/Rogue.glb",
    "Knight": "KayKit_Adventurers_2.0_FREE/Characters/gltf/Knight.glb",
    "Mage": "KayKit_Adventurers_2.0_FREE/Characters/gltf/Mage.glb",
    "Skeleton_Rogue": "KayKit_Skeletons_1.1_FREE/characters/gltf/Skeleton_Rogue.glb",
}
ANIMS = "KayKit_Character_Animations_1.1/Animations/gltf/Rig_Medium/Rig_Medium_General.glb"

# camera relative to the head: azimuth from the front (−Y in Blender), elevation, distance; lens
CAM = {"azimuth": 24.0, "elevation": 8.0, "distance": 3.9, "lens": 85.0, "drop": -0.2}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 96
    sc.cycles.use_denoising = True
    sc.cycles.seed = 7
    sc.render.resolution_x = sc.render.resolution_y = SIZE * 2
    sc.render.resolution_percentage = 50
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.0
    sc.view_settings.gamma = 1.0
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.02, 0.022, 0.03, 1)
    bg.inputs[1].default_value = 1.0
    sc.world = w
    return sc


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def pose(arm):
    """Idle_A from the shared Rig_Medium animations onto the character's armature."""
    objs = import_glb(os.path.join(PACKS, ANIMS))
    act = bpy.data.actions.get("Idle_A") or next((a for a in bpy.data.actions if a.name.startswith("Idle_A")), None)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    if act is None:
        raise SystemExit("Idle_A not found in " + ANIMS)
    arm.animation_data_create()
    arm.animation_data.action = act
    if hasattr(arm.animation_data, "action_slot") and act.slots:
        arm.animation_data.action_slot = act.slots[0]
    bpy.context.scene.frame_set(POSE_FRAME)


def head_point(arm):
    b = next((b for b in arm.pose.bones if b.name.lower().startswith("head")), None)
    if b is None:
        raise SystemExit("no head bone in " + arm.name)
    m = arm.matrix_world
    return (m @ b.head + m @ b.tail) / 2


def light(name, kind, energy, color, loc, target, size=1.0):
    d = bpy.data.lights.new(name, kind)
    d.energy = energy
    d.color = color
    if kind == "AREA":
        d.size = size
    o = bpy.data.objects.new(name, d)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def render(model):
    sc = reset()
    objs = import_glb(os.path.join(PACKS, MODELS[model]))
    arm = next(o for o in objs if o.type == "ARMATURE")
    for o in objs:                               # drop weapons/props hanging off the rig (handslot empties stay empty)
        o.rotation_mode = "XYZ"
    pose(arm)
    bpy.context.view_layer.update()
    head = head_point(arm)
    aim = head - Vector((0, 0, CAM["drop"]))     # a little below the eyes: head and shoulders in frame

    az, el = math.radians(CAM["azimuth"]), math.radians(CAM["elevation"])
    # the models face −Y in Blender (glTF +Z = the game's "front")
    off = Vector((-math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * CAM["distance"]
    cd = bpy.data.cameras.new("cam")
    cd.lens = CAM["lens"]
    cam = bpy.data.objects.new("cam", cd)
    sc.collection.objects.link(cam)
    cam.location = aim + off
    cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam

    light("key", "AREA", 140, (1.0, 0.82, 0.62), aim + Vector((-1.6, -1.8, 1.4)), aim, 1.2)
    light("rim", "AREA", 220, (0.55, 0.7, 1.0), aim + Vector((1.4, 1.6, 0.8)), aim, 0.8)
    light("fill", "AREA", 18, (0.7, 0.75, 0.9), aim + Vector((1.8, -1.2, -0.2)), aim, 2.0)

    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"portrait_{model}.png")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print(f"{model:16s} → {os.path.relpath(path, ROOT)}  head z {head.z:.2f}")
    return path


def contact_sheet(paths):
    """Portraits side by side on the HUD's dark background → previews/ui_portraits.png"""
    import numpy as np
    n = len(paths)
    pad = 8
    W = n * (SIZE + pad) + pad
    sheet = np.zeros((SIZE + 2 * pad, W, 4), np.float32)
    sheet[..., :3] = (0.08, 0.06, 0.05)
    sheet[..., 3] = 1
    for i, p in enumerate(paths):
        im = bpy.data.images.load(p)
        px = np.array(im.pixels[:], np.float32).reshape(SIZE, SIZE, 4)
        a = px[..., 3:4]
        x0 = pad + i * (SIZE + pad)
        dst = sheet[pad:pad + SIZE, x0:x0 + SIZE, :3]
        sheet[pad:pad + SIZE, x0:x0 + SIZE, :3] = px[..., :3] * a + dst * (1 - a)
        bpy.data.images.remove(im)
    o = bpy.data.images.new("sheet", W, SIZE + 2 * pad, alpha=True)
    o.pixels.foreach_set(sheet.ravel())
    o.filepath_raw = os.path.join(ROOT, "previews", "ui_portraits.png")
    o.file_format = "PNG"
    o.save()
    print("→ previews/ui_portraits.png")


def main(argv):
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    models = argv or list(MODELS)
    paths = [render(m) for m in models]
    with open(os.path.join(OUT, "LICENSE.txt"), "w", encoding="utf-8") as f:
        f.write("Rendered from KayKit Adventurers 2.0 and KayKit Skeletons 1.1 (Kay Lousberg, CC0):\n"
                "https://kaylousberg.itch.io/kaykit-adventurers\nhttps://kaylousberg.itch.io/kaykit-skeletons\n"
                "Pose: KayKit Character Animations 1.1 (CC0). Generator: tools/blender/portraits.py\n")
    if not argv:
        contact_sheet(paths)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
