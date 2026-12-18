"""Стиль Blackwick для генераторов Blender.

Единая точка, через которую генераторы создают материалы, раскрашивают листву
и ставят превью-сцену. Значения берутся из style/style.json (см. docs/STYLE.md).
Если что-то нужно поменять в стиле — меняем style.json, а не генераторы.

Использование в генераторе:
    import sys, os
    sys.path.append(os.path.join(os.path.dirname(__file__), "lib"))
    import style
    mat = style.material("rock_boulder", "stone", base_color="#8a8a84")
    style.foliage_gradient(obj)
    style.preview_scene("enchanted_glade")
"""
import json
import math
import os

import bpy
from mathutils import Vector

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
_STYLE = None


def load():
    """Содержимое style/style.json (кэшируется)."""
    global _STYLE
    if _STYLE is None:
        with open(os.path.join(_ROOT, "style", "style.json"), encoding="utf-8") as f:
            _STYLE = json.load(f)
    return _STYLE


# --- цвет ---------------------------------------------------------------

def _srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(hex_color, alpha=1.0):
    """'#rrggbb' (sRGB) -> RGBA в линейном пространстве, как ждут сокеты Blender."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return (_srgb_to_linear(r), _srgb_to_linear(g), _srgb_to_linear(b), alpha)


def emissive_color(key, part="core"):
    """Цвет свечения по смысловому ключу палитры (arcane_pink, spirit_cyan, ...)."""
    return load()["emissive"]["palette"][key][part]


def vegetation_tint(name):
    return load()["vegetation_tints"][name]


# --- материалы ----------------------------------------------------------


def _sock(sockets, name, kind="RGBA"):
    """Сокет по имени и типу: у ShaderNodeMix несколько сокетов «A»/«B»/«Result» разных типов."""
    return next(s for s in sockets if s.name == name and s.type == kind)

def material(name, preset, base_color="#9a9a94", albedo=None, normal=None, orm=None,
             emissive_key=None, emissive_strength=2.0, tintable=False, vertex_gradient=False,
             seed=0, triplanar=None, tiling=None):
    """PBR-материал по пресету из style.json.

    preset            ключ из style.materials (stone, wood, foliage, ...)
    albedo/normal/orm пути к PNG; если albedo нет — используется base_color
    emissive_key      ключ палитры свечения или None
    tintable          листва и прочее, что игра красит tint-ом биома
    vertex_gradient   умножать base color на vertex color (градиент листвы)
    triplanar         id набора из raw/ground (rock_cliff_01): игра кладёт его triplanar-ом,
                      base_color — множитель поверх; в extras.triplanar
    tiling            "tex/<id>": тайлящийся набор raw/tex по UV модели (UV в тайлах),
                      base_color — множитель; в extras.tiling

    Метаданные (preset, tintable, emissive_key) пишутся в custom properties
    материала: экспортёр glTF кладёт их в extras, игра их читает.
    """
    st = load()
    p = st["materials"][preset]
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    out.location, bsdf.location = (400, 0), (0, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    lo, hi = p["roughness"]
    # середина диапазона с детерминированным сдвигом от seed
    t = 0.5 + 0.3 * math.sin(seed * 12.9898) if seed else 0.5
    bsdf.inputs["Roughness"].default_value = lo + (hi - lo) * t
    bsdf.inputs["Metallic"].default_value = p["metallic"]

    color_out = None
    if albedo:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(albedo, check_existing=True)
        tex.location = (-700, 200)
        color_out = tex.outputs["Color"]
        if p.get("alpha") == "cutout":
            _alpha_clip(nt, tex.outputs["Alpha"], bsdf, p.get("alpha_cutoff", 0.5))
    else:
        bsdf.inputs["Base Color"].default_value = hex_to_linear(base_color)

    if vertex_gradient:
        vc = nt.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = st["foliage_shading"]["vertex_color_layer"]
        vc.location = (-700, -100)
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        _sock(mix.inputs, "Factor", "VALUE").default_value = 1.0
        mix.location = (-300, 100)
        if color_out is not None:
            nt.links.new(color_out, _sock(mix.inputs, "A"))
        else:
            _sock(mix.inputs, "A").default_value = hex_to_linear(base_color)
        nt.links.new(vc.outputs["Color"], _sock(mix.inputs, "B"))
        color_out = _sock(mix.outputs, "Result")

    if color_out is not None:
        nt.links.new(color_out, bsdf.inputs["Base Color"])

    if normal:
        ntex = nt.nodes.new("ShaderNodeTexImage")
        ntex.image = bpy.data.images.load(normal, check_existing=True)
        ntex.image.colorspace_settings.name = "Non-Color"
        ntex.location = (-700, -400)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-300, -400)
        nt.links.new(ntex.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if orm:
        otex = nt.nodes.new("ShaderNodeTexImage")
        otex.image = bpy.data.images.load(orm, check_existing=True)
        otex.image.colorspace_settings.name = "Non-Color"
        otex.location = (-700, -700)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-400, -700)
        nt.links.new(otex.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        if p["metallic"] > 0:
            nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
        # R (AO) glTF-экспортёр берёт из узла glTF Material Output; см. lib/export.py

    if emissive_key:
        bsdf.inputs["Emission Color"].default_value = hex_to_linear(emissive_color(emissive_key))
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    # glTF doubleSided = not use_backface_culling; односторонние по умолчанию
    mat.use_backface_culling = not p.get("double_sided", False)

    mat["preset"] = preset
    mat["tintable"] = bool(tintable)
    if emissive_key:
        mat["emissive_key"] = emissive_key
    if triplanar:
        if not os.path.isdir(os.path.join(_ROOT, "raw", "ground", triplanar)):
            raise ValueError(f"triplanar: нет набора raw/ground/{triplanar}")
        mat["triplanar"] = triplanar
    if tiling:
        if not os.path.isdir(os.path.join(_ROOT, "raw", tiling)):
            raise ValueError(f"tiling: нет набора raw/{tiling}")
        mat["tiling"] = tiling
    return mat


def _alpha_clip(nt, alpha_socket, bsdf, cutoff):
    """alpha -> 1 - (alpha < cutoff). glTF-экспортёр Blender 4.2+ распознаёт это как alphaMode MASK."""
    lt = nt.nodes.new("ShaderNodeMath")
    lt.operation = "LESS_THAN"
    lt.inputs[1].default_value = cutoff
    lt.location = (-400, 350)
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    inv.location = (-200, 350)
    nt.links.new(alpha_socket, lt.inputs[0])
    nt.links.new(lt.outputs[0], inv.inputs[1])
    nt.links.new(inv.outputs[0], bsdf.inputs["Alpha"])


# --- листва -------------------------------------------------------------

def foliage_gradient(obj, bands=None):
    """Градиент света сверху вниз в vertex color (низ темнее). Blender Z-up.

    bands — список (z_низ, z_верх) ярусов: внутри яруса низ ещё темнее на
    foliage_shading.band_darkening (светлые полосы по верху юбок ели).
    """
    fs = load()["foliage_shading"]
    me = obj.data
    layer = fs["vertex_color_layer"]
    attr = me.color_attributes.get(layer) or me.color_attributes.new(layer, "BYTE_COLOR", "CORNER")
    zs = [v.co.z for v in me.vertices]
    zmin, zmax = min(zs), max(zs)
    span = max(zmax - zmin, 1e-6)
    b, t = fs["vertex_gradient_bottom"], fs["vertex_gradient_top"]
    for loop in me.loops:
        z = me.vertices[loop.vertex_index].co.z
        v = b + (t - b) * (z - zmin) / span
        if bands:
            band = next(((lo, hi) for lo, hi in bands if lo - 1e-4 <= z <= hi + 1e-4), None)
            if band:
                kb = (z - band[0]) / max(band[1] - band[0], 1e-6)
                v *= 1 - fs["band_darkening"] * (1 - min(max(kb, 0.0), 1.0))
        attr.data[loop.index].color = (v, v, v, 1.0)
    me.color_attributes.active_color = attr


def spherical_normals(obj, center=None, tiered=False):
    """Нормали кроны направлены от центра клуба — мягкая «облачная» светотень листвы.

    tiered=True (ярусные кроны): смесь сферической и геометрической нормали
    в доле foliage_shading.tiered_normal_blend — ярусы остаются читаемыми.
    """
    fs = load()["foliage_shading"]
    if not fs["spherical_normals"]:
        return
    me = obj.data
    if center is None:
        center = sum((v.co for v in me.vertices), Vector()) / max(len(me.vertices), 1)
    if not tiered:
        me.normals_split_custom_set_from_vertices([(v.co - center).normalized() for v in me.vertices])
        return
    w = fs["tiered_normal_blend"]
    loops = []
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            sph = (me.vertices[vi].co - center).normalized()
            geo = poly.normal if poly.normal.dot(sph) >= 0 else -poly.normal  # карточки двусторонние
            loops.append((geo * (1 - w) + sph * w).normalized())
    me.normals_split_custom_set(loops)


# --- превью-сцена ------------------------------------------------------

def preview_scene(biome="neutral", resolution=(1024, 1024)):
    """Свет и мир биома + игровая камера. Превью всех ассетов делаются только так."""
    st = load()
    L = st["biomes"][biome]["lighting"]
    scene = bpy.context.scene
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = eng
            break
        except TypeError:
            continue
    scene.render.resolution_x, scene.render.resolution_y = resolution
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"

    _world(scene, L)

    sun = _sun("StyleSun", scene)
    sun.data.color = hex_to_linear(L["sun"])[:3]
    sun.data.energy = 3.0 * L["sun_intensity"]
    sun.rotation_euler = (math.radians(50), 0, math.radians(-30))

    # rim: в игре это френель в шейдере персонажей/пропов; в превью — контровой
    # солнечный свет из-за объектов (против игровой камеры), цвет = lighting.rim
    rim = _sun("StyleRim", scene)
    rim.data.color = hex_to_linear(L["rim"])[:3]
    rim.data.energy = 1.2 * L["sun_intensity"]
    yaw = math.radians(st["camera"]["yaw_deg"])
    rim.rotation_euler = (math.radians(-75), 0, yaw)
    rim.data.use_shadow = False

    cam = scene.camera
    if cam is None:
        cam = bpy.data.objects.new("StyleCam", bpy.data.cameras.new("StyleCam"))
        scene.collection.objects.link(cam)
        scene.camera = cam
    c = st["camera"]
    cam.data.lens_unit = "FOV"
    cam.data.angle = math.radians(c["fov_deg"])
    return cam


def _sun(name, scene):
    obj = bpy.data.objects.get(name)
    if obj is None:
        obj = bpy.data.objects.new(name, bpy.data.lights.new(name, "SUN"))
        scene.collection.objects.link(obj)
    return obj


def _world(scene, L):
    """Полусферический свет (небо сверху, земля снизу) + экспоненциальный туман.

    Туман делает композитор (_fit_fog): пиксель на глубине d = цвет*T + fog*(1-T),
    T = exp(-density*d). Как в игре: туман по глубине, свет он не гасит.
    """
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (600, 0)

    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(coord.outputs["Generated"], sep.inputs["Vector"])
    # z направления взгляда -1..1 -> 0..1, плавно у горизонта
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = -0.3
    ramp.inputs["From Max"].default_value = 0.3
    nt.links.new(sep.outputs["Z"], ramp.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(ramp.outputs["Result"], _sock(mix.inputs, "Factor", "VALUE"))
    _sock(mix.inputs, "A").default_value = hex_to_linear(L["ground"])
    _sock(mix.inputs, "B").default_value = hex_to_linear(L["sky"])
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (300, 100)
    nt.links.new(_sock(mix.outputs, "Result"), bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    world["fog_density"] = L.get("fog_density", 0.0)
    world["fog_color"] = hex_to_linear(L["fog"])[:3]


def frame_objects(objs, cam=None, margin=1.15):
    """Ставит игровую камеру (pitch/yaw из style.json) так, чтобы объекты влезли в кадр."""
    st = load()
    cam = cam or bpy.context.scene.camera
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    center = sum(pts, Vector()) / len(pts)
    radius = max((p - center).length for p in pts)
    c = st["camera"]
    pitch, yaw = math.radians(c["pitch_deg"]), math.radians(c["yaw_deg"])
    dist = radius / math.sin(math.radians(c["fov_deg"]) / 2) * margin
    d = Vector((math.cos(pitch) * math.sin(yaw), -math.cos(pitch) * math.cos(yaw), math.sin(pitch)))
    cam.location = center + d * dist
    cam.rotation_euler = (math.pi / 2 - pitch, 0, yaw)
    cam.data.clip_end = max(cam.data.clip_end, dist + radius * 4)
    _fit_fog(bpy.context.scene, dist, c["distance_m"], radius)


def _fit_fog(scene, dist, game_dist, radius):
    """Экспоненциальный туман по Z в композиторе.

    Камера превью стоит на dist, а в игре на game_dist: плотность масштабируем,
    чтобы до объекта туман «съедал» столько же, сколько в игре.
    """
    world = scene.world
    dens = world.get("fog_density", 0.0) if world else 0.0
    if not dens:
        scene.compositing_node_group = None
        return
    dens *= game_dist / max(dist, 1e-3)
    scene.view_layers[0].use_pass_z = True

    ng = bpy.data.node_groups.get("StyleFog")
    if ng is None:
        ng = bpy.data.node_groups.new("StyleFog", "CompositorNodeTree")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers")
        mul = ng.nodes.new("ShaderNodeMath")
        mul.name, mul.operation = "FogMul", "MULTIPLY"
        ex = ng.nodes.new("ShaderNodeMath")
        ex.operation = "EXPONENT"
        mix = ng.nodes.new("ShaderNodeMix")
        mix.name, mix.data_type = "FogMix", "RGBA"
        out = ng.nodes.new("NodeGroupOutput")
        ng.links.new(rl.outputs["Depth"], mul.inputs[0])
        ng.links.new(mul.outputs[0], ex.inputs[0])
        ng.links.new(ex.outputs[0], _sock(mix.inputs, "Factor", "VALUE"))
        ng.links.new(rl.outputs["Image"], _sock(mix.inputs, "B"))
        ng.links.new(_sock(mix.outputs, "Result"), out.inputs[0])
    ng.nodes["FogMul"].inputs[1].default_value = -dens
    _sock(ng.nodes["FogMix"].inputs, "A").default_value = (*world["fog_color"], 1.0)
    scene.compositing_node_group = ng


def apply_biome_tint(biome):
    """Для превью: красит tintable-листву цветом листвы биома (в игре это делает шейдер).
    Прочие tintable (ткань навесов, флаги) красятся в игре своим цветом — здесь не трогаем."""
    tint = hex_to_linear(vegetation_tint(load()["biomes"][biome]["vegetation_tint"]))
    for mat in bpy.data.materials:
        if not mat.get("tintable") or mat.get("preset") != "foliage" or not mat.use_nodes:
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        node = nt.nodes.get("BiomeTint")
        if node is None:
            node = nt.nodes.new("ShaderNodeMix")
            node.name = "BiomeTint"
            node.data_type = "RGBA"
            node.blend_type = "MULTIPLY"
            _sock(node.inputs, "Factor", "VALUE").default_value = 1.0
            node.location = (-150, 250)
            link = next((l for l in nt.links if l.to_socket == bsdf.inputs["Base Color"]), None)
            if link:
                nt.links.new(link.from_socket, _sock(node.inputs, "A"))
            else:
                _sock(node.inputs, "A").default_value = bsdf.inputs["Base Color"].default_value
            nt.links.new(_sock(node.outputs, "Result"), bsdf.inputs["Base Color"])
        _sock(node.inputs, "B").default_value = tint
