"""Превью-лист категории: все LOD0 из raw/<категория> в ряд, игровая камера, биомы.

  "$BLENDER" -b --python-exit-code 1 -P tools/blender/preview_category.py -- veg [--ground ground_forest_floor]
      [--only veg_log,veg_stump --out veg_deadwood]   только модели с этими префиксами, свой лист

Импортирует .glb как есть (проверяет и экспорт: что ушло в файл, то и видно),
ставит модели слева направо по возрастанию высоты на землю из raw/ground,
рендерит previews/<категория>_<биом>.png в neutral, enchanted_glade, forest_autumn.
"""
import glob
import json
import os
import sys

import bpy
from mathutils import Vector

sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
import style  # noqa: E402

ROOT = style._ROOT
BIOMES = ("neutral", "enchanted_glade", "forest_autumn")
EXTRA_BIOMES = {"bld": ("village",), "prop": ("village",), "crypt": ("crypt_approach",),
                "grave": ("crypt_approach",)}  # категории со своим биомом-рефом


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    cat = argv[0]
    ground = argv[argv.index("--ground") + 1] if "--ground" in argv else "ground_forest_floor"
    only = argv[argv.index("--only") + 1].split(",") if "--only" in argv else None
    out = argv[argv.index("--out") + 1] if "--out" in argv else cat
    return cat, ground, only, out


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    keep = []
    for o in new:
        if o.name.endswith("_LOD1") or (o.type == "MESH" and "_LOD1" in o.name):
            bpy.data.objects.remove(o)
        elif o.type == "MESH":
            keep.append(o)
    return keep


def bounds(objs):
    xs, ys, zs = [], [], []
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            xs.append(w.x), ys.append(w.y), zs.append(w.z)
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


def vertex_color_multiply():
    """Импортёр glTF не всегда умножает base color на COLOR_0 — делаем как в игре."""
    layer = style.load()["foliage_shading"]["vertex_color_layer"]
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.get("tintable"):
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None or any(n.type in ("VERTEX_COLOR", "ATTRIBUTE") for n in nt.nodes) or nt.nodes.get("VCMul"):
            continue
        link = next((l for l in nt.links if l.to_socket == bsdf.inputs["Base Color"]), None)
        vc = nt.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = ""
        mix = nt.nodes.new("ShaderNodeMix")
        mix.name = "VCMul"
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        style._sock(mix.inputs, "Factor", "VALUE").default_value = 1.0
        if link:
            nt.links.new(link.from_socket, style._sock(mix.inputs, "A"))
        else:
            style._sock(mix.inputs, "A").default_value = bsdf.inputs["Base Color"].default_value
        nt.links.new(vc.outputs["Color"], style._sock(mix.inputs, "B"))
        nt.links.new(style._sock(mix.outputs, "Result"), bsdf.inputs["Base Color"])


def triplanar_preview():
    """Материалы с extras.triplanar: albedo/normal набора raw/ground box-проекцией по миру,
    base color материала — множитель (как в шейдере игры)."""
    tile = 1024 / style.load()["texel_density_px_per_m"]["terrain"]
    for mat in bpy.data.materials:
        tri = mat.get("triplanar") if mat.use_nodes else None
        if not tri or mat.node_tree.nodes.get("TriAlb"):
            continue
        nt = mat.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        d = os.path.join(ROOT, "raw", "ground", tri)
        coord = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1 / tile,) * 3
        nt.links.new(coord.outputs["Object"], mp.inputs["Vector"])
        alb = nt.nodes.new("ShaderNodeTexImage")
        alb.name = "TriAlb"
        alb.image = bpy.data.images.load(os.path.join(d, f"{tri}_albedo.png"), check_existing=True)
        alb.projection, alb.projection_blend = "BOX", 0.25
        nt.links.new(mp.outputs["Vector"], alb.inputs["Vector"])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        style._sock(mix.inputs, "Factor", "VALUE").default_value = 1.0
        link = next((l for l in nt.links if l.to_socket == bsdf.inputs["Base Color"]), None)
        if link:    # COLOR_0 × base color от импортёра — сохраняем
            nt.links.new(link.from_socket, style._sock(mix.inputs, "A"))
        else:
            style._sock(mix.inputs, "A").default_value = bsdf.inputs["Base Color"].default_value
        nt.links.new(alb.outputs["Color"], style._sock(mix.inputs, "B"))
        nt.links.new(style._sock(mix.outputs, "Result"), bsdf.inputs["Base Color"])


def tiling_preview():
    """Материалы с extras.tiling: albedo/normal набора raw/<tiling> по UV модели
    (UV уже в тайлах), base color материала — множитель (как в шейдере игры)."""
    for mat in bpy.data.materials:
        til = mat.get("tiling") if mat.use_nodes else None
        if not til or mat.node_tree.nodes.get("TilAlb"):
            continue
        nt = mat.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        d = os.path.join(ROOT, "raw", til)
        sid = os.path.basename(til)
        alb = nt.nodes.new("ShaderNodeTexImage")
        alb.name = "TilAlb"
        alb.image = bpy.data.images.load(os.path.join(d, f"{sid}_albedo.png"), check_existing=True)
        nrm = nt.nodes.new("ShaderNodeTexImage")
        nrm.image = bpy.data.images.load(os.path.join(d, f"{sid}_normal.png"), check_existing=True)
        nrm.image.colorspace_settings.name = "Non-Color"
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        style._sock(mix.inputs, "Factor", "VALUE").default_value = 1.0
        link = next((l for l in nt.links if l.to_socket == bsdf.inputs["Base Color"]), None)
        if link:
            nt.links.new(link.from_socket, style._sock(mix.inputs, "A"))
        else:
            style._sock(mix.inputs, "A").default_value = bsdf.inputs["Base Color"].default_value
        nt.links.new(alb.outputs["Color"], style._sock(mix.inputs, "B"))
        nt.links.new(style._sock(mix.outputs, "Result"), bsdf.inputs["Base Color"])


def main():
    cat, ground_id, only, out = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    files = sorted(glob.glob(os.path.join(ROOT, "raw", cat, "*.glb")))
    if only:
        files = [f for f in files if any(os.path.basename(f).startswith(p) for p in only)]
    if not files:
        raise SystemExit(f"нет .glb в raw/{cat}")
    items = []
    for f in files:
        objs = import_glb(f)
        x0, x1, y0, y1, z0, z1 = bounds(objs)
        items.append((z1 - z0, max(x1 - x0, y1 - y0), objs))
    items.sort(key=lambda t: t[0])
    vertex_color_multiply()
    style.bend_foliage_material([o for _, _, objs in items for o in objs])
    triplanar_preview()
    tiling_preview()

    # ряды: ширина ряда ~ как у самой высокой модели × 3, чтобы кадр был близок к квадрату
    gap = 0.4
    row_w = max(sum(w for _, w, _ in items) / 2.0, max(w for _, w, _ in items))
    x = y = 0.0
    row_d = 0.0
    all_objs = []
    for h, w, objs in items:
        if x > 0 and x + w > row_w:
            x, y = 0.0, y + row_d + gap
            row_d = 0.0
        for o in objs:
            o.location.x += x + w / 2
            o.location.y += y + w / 2
        x += w + gap
        row_d = max(row_d, w)
        all_objs += objs

    bpy.context.view_layer.update()
    bx0, bx1, by0, by1, _, _ = bounds(all_objs)
    gd = os.path.join(ROOT, "raw", "ground", ground_id)
    tile = 1024 / style.load()["texel_density_px_per_m"]["terrain"]
    size = max(bx1 - bx0, by1 - by0) + 6
    bpy.ops.mesh.primitive_plane_add(size=size, location=((bx0 + bx1) / 2, (by0 + by1) / 2, 0))
    g = bpy.context.object
    for uv in g.data.uv_layers.active.data:
        uv.uv = (uv.uv[0] * size / tile, uv.uv[1] * size / tile)
    preset = json.load(open(os.path.join(gd, f"{ground_id}.json")))["preset"]
    g.data.materials.append(style.material("preview_ground", preset,
                                           albedo=os.path.join(gd, f"{ground_id}_albedo.png"),
                                           normal=os.path.join(gd, f"{ground_id}_normal.png"),
                                           orm=os.path.join(gd, f"{ground_id}_orm.png")))

    os.makedirs(os.path.join(ROOT, "previews"), exist_ok=True)
    for biome in BIOMES + EXTRA_BIOMES.get(cat, ()):
        cam = style.preview_scene(biome, resolution=(1280, 960))
        style.frame_objects(all_objs, cam, margin=1.0)
        style.apply_biome_tint(biome)
        bpy.context.scene.render.filepath = os.path.join(ROOT, "previews", f"{out}_{biome}.png")
        bpy.ops.render.render(write_still=True)
        print("preview", out, biome)


if __name__ == "__main__":
    main()
