"""Shared character tooling: armature from a bone table, distance skinning, pose maths, clip keying, export.

Our own humanoid rig (no third-party skeleton). Conventions:
  * Blender Z-up, the character faces -Y (glTF +Z), its left side is +X; bones `*.l` are on +X.
  * Limb and spine bones get their Z axis rolled to world -Y, so the rest frames are predictable.
  * `handslot.l/.r` are non-deform bones whose rest frame is the identity in glTF space: a held item
    exported Y-up with its grip at the origin attaches to them with no extra rotation (the game's
    CharacterModel finds them by name).

Poses are written in armature rest space, not in bone-local axes:
  "e":   Euler degrees (X, Y, Z about armature axes) relative to the parent's posed frame.
         +X bends the spine forward and swings a hanging limb back; +Z turns to the character's left.
  "aim": a direction in the frame of a reference bone (default: the parent); the bone is rotated by the
         shortest arc from where the parent carries it to that direction.
  "w":   absolute orientation in the frame of a reference bone (Euler degrees); used for hands that carry
         a lantern that must keep hanging straight.
  "pt":  (rest_vector, direction): absolute; the rest vector (e.g. a lantern's hanging axis) is turned to
         the direction, given in the frame of "ref" (default: armature).
  "loc": translation in armature axes (pelvis bob, death fall).
"""
import json
import math
import os

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
FPS = 30


def build_armature(name, bones):
    """bones: list of (name, parent, head, tail, deform). Returns the armature object."""
    arm_data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name + "_rig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones
    for bname, parent, head, tail, deform in bones:
        b = eb.new(bname)
        b.head, b.tail = Vector(head), Vector(tail)
        b.use_deform = deform
        if bname.startswith("handslot"):
            # glTF keeps Blender bone axes: a bone pointing up (+Z) with its Z axis on -Y is the
            # identity frame in glTF (Y-up) space
            b.tail = b.head + Vector((0, 0, 0.1))
            b.align_roll(Vector((0, -1, 0)))
        else:
            d = (b.tail - b.head).normalized()
            if abs(d.y) < 0.95:
                b.align_roll(Vector((0, -1, 0)))
            else:
                b.align_roll(Vector((0, 0, 1)))
        if parent:
            b.parent = eb[parent]
            b.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return arm


def _seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-9)))
    return (p - (a + ab * t)).length, t


def skin_distance(obj, arm, thickness, allow=None, power=6.0, top=3):
    """Weights from distance to bone segments, scaled by each bone's thickness (m).

    allow(vertex_co, bone_name) -> bool limits which bones a vertex may take (sides, head)."""
    bones = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm.data.bones
             if b.use_deform and b.name in thickness}
    groups = {n: obj.vertex_groups.get(n) or obj.vertex_groups.new(name=n) for n in bones}
    for v in obj.data.vertices:
        p = obj.matrix_world @ v.co
        cand = []
        for n, (a, b) in bones.items():
            if allow and not allow(p, n):
                continue
            d, _ = _seg_dist(p, a, b)
            cand.append((max(d / thickness[n], 0.05) ** -power, n))
        cand.sort(reverse=True)
        cand = cand[:top]
        s = sum(w for w, _ in cand)
        for w, n in cand:
            if w / s > 0.02:
                groups[n].add([v.index], w / s, "REPLACE")
    _bind(obj, arm)


def skin_rigid(obj, arm, bone):
    g = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
    g.add([v.index for v in obj.data.vertices], 1.0, "REPLACE")
    _bind(obj, arm)


def _bind(obj, arm):
    obj.parent = arm
    if not any(m.type == "ARMATURE" for m in obj.modifiers):
        m = obj.modifiers.new("Armature", "ARMATURE")
        m.object = arm


# ---------------------------------------------------------------- poses

def _q_euler(deg):
    return Euler([math.radians(a) for a in deg], "XYZ").to_quaternion()


def apply_pose(arm, pose):
    """pose: {bone: {"e"|"aim"|"w"|"loc": ..., "ref": bone}} → sets rotation_quaternion/location."""
    bones = arm.data.bones
    Q = {}  # armature-space rotation of each bone relative to its rest

    def rest_dir(b):
        return (b.tail_local - b.head_local).normalized()

    order = []

    def visit(b):
        order.append(b)
        for c in b.children:
            visit(c)

    for b in bones:
        if b.parent is None:
            visit(b)
    for b in order:
        qp = Q[b.parent.name] if b.parent else Quaternion()
        spec = pose.get(b.name, {})
        if "pt" in spec:
            # absolute: rotate so the rest vector pt[0] points along pt[1] (in the ref bone's frame)
            qr = Q[spec["ref"]] if spec.get("ref") else Quaternion()
            v0, v1 = Vector(spec["pt"][0]).normalized(), (qr @ Vector(spec["pt"][1])).normalized()
            qb = v0.rotation_difference(v1)
        elif "w" in spec:
            qr = Q[spec["ref"]] if spec.get("ref") else Quaternion()
            qb = qr @ _q_euler(spec["w"])
        elif "aim" in spec:
            qr = Q[spec.get("ref") or b.parent.name]
            target = (qr @ Vector(spec["aim"])).normalized()
            cur = (qp @ rest_dir(b)).normalized()
            qb = cur.rotation_difference(target) @ qp
            if "twist" in spec:
                qb = Quaternion(target, math.radians(spec["twist"])) @ qb
        else:
            qb = qp @ _q_euler(spec.get("e", (0, 0, 0)))
        Q[b.name] = qb
        L = qp.inverted() @ qb
        M = b.matrix_local.to_3x3()
        pb = arm.pose.bones[b.name]
        pb.rotation_quaternion = (M.inverted() @ L.to_matrix() @ M).to_quaternion()
        loc = Vector(spec.get("loc", (0, 0, 0)))
        # location is in the bone's local rest axes; the parent's pose rotation does not apply
        # to pelvis-level bones (parent is the static root)
        pb.location = M.inverted() @ loc


def key_clip(arm, name, frames, loop):
    """frames: list of (frame, pose). Creates action `name` with quaternion+location keys."""
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    for f, pose in frames:
        apply_pose(arm, pose)
        for pb in arm.pose.bones:
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    act.frame_range = (frames[0][0], frames[-1][0])
    act.use_frame_range = True
    act["loop"] = loop
    return act


def lerp_pose(a, b, t):
    """Blend two poses of the same keys (e/loc only) — for parametric cycles."""
    out = {}
    for k in set(a) | set(b):
        sa, sb = a.get(k, {}), b.get(k, {})
        d = {}
        for f in ("e", "loc"):
            if f in sa or f in sb:
                va, vb = Vector(sa.get(f, (0, 0, 0))), Vector(sb.get(f, (0, 0, 0)))
                d[f] = tuple(va.lerp(vb, t))
        out[k] = d
    return out


# ---------------------------------------------------------------- export

def export_character(arm, meshes, name, category, meta):
    """raw/<category>/<name>.glb (skinned mesh + every action as a glTF animation) and <name>.json (meta)."""
    out_dir = os.path.join(_ROOT, "raw", category)
    os.makedirs(out_dir, exist_ok=True)
    for o in meshes:
        ca = o.data.color_attributes
        if len(ca) and not ca.default_color_name:
            ca.default_color_name = ca.active_color_name or ca[0].name
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    bpy.ops.object.select_all(action="DESELECT")
    for o in [arm] + meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    path = os.path.join(out_dir, name + ".glb")
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_extras=True, export_materials="EXPORT", export_texcoords=True, export_normals=True,
        export_vertex_color="ACTIVE", export_cameras=False, export_lights=False,
        export_skins=True, export_def_bones=False, export_animations=True,
        export_animation_mode="ACTIONS", export_force_sampling=True, export_frame_step=1,
        export_optimize_animation_size=True, export_anim_single_armature=True,
        export_reset_pose_bones=True,
    )
    with open(os.path.join(out_dir, name + ".json"), "w") as f:
        json.dump(meta, f, indent=1, ensure_ascii=False)
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes)
    print(f"export {path}  tris={tris}  clips={len(meta.get('clips', {}))}")
    return path, tris
