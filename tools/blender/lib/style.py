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
             seed=0, triplanar=None, tiling=None, color_mul=None):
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
    color_mul         hex-цвет множителем поверх albedo (glTF baseColorFactor): одна белая
                      текстура лепестков — разные цветы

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
        if color_mul:
            mul = nt.nodes.new("ShaderNodeMix")
            mul.data_type = "RGBA"
            mul.blend_type = "MULTIPLY"
            _sock(mul.inputs, "Factor", "VALUE").default_value = 1.0
            mul.location = (-450, 250)
            nt.links.new(color_out, _sock(mul.inputs, "A"))
            _sock(mul.inputs, "B").default_value = hex_to_linear(color_mul)
            color_out = _sock(mul.outputs, "Result")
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


def bend_foliage_material(objs):
    """Материал приминаемой растительности (объекты с атрибутом _BEND: трава, папоротник, кусты):
    копия листвы, где задняя грань карточки берёт нормаль передней, а не перевёрнутую.

    Нормали такой листвы почти вертикальны (сферические от точки глубоко под землёй), поэтому
    стандартный разворот на задней грани (Блендер; three.js DoubleSide: normal *= faceDirection)
    направляет их в землю и карточка, видимая сзади, темнеет (тёмные «веера» травы). В игре у этой
    растительности и так свой материал (vertex shader по _BEND), в нём faceDirection = 1
    (docs/DEFORM.md). Ель и прочие кроны остаются со стандартным разворотом: их нижние ярусы
    видны сзади и с ним светлее."""
    attr = load()["deformation"]["bend"]["attribute"]
    for o in objs:
        if o.type != "MESH" or attr not in o.data.attributes:
            continue
        for slot in o.material_slots:
            mat = slot.material
            if mat is None or mat.get("preset") != "foliage" or mat.get("bend_front_normals"):
                continue
            name = mat.name + "_bend"
            bm = bpy.data.materials.get(name)
            if bm is None:
                bm = mat.copy()
                bm.name = name
                bm["bend_front_normals"] = True
                nt = bm.node_tree
                bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf is not None and not bsdf.inputs["Normal"].is_linked:
                    geo = nt.nodes.new("ShaderNodeNewGeometry")
                    sign = _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", geo.outputs["Backfacing"], 2.0))
                    n = nt.nodes.new("ShaderNodeVectorMath")
                    n.operation = "SCALE"
                    nt.links.new(geo.outputs["Normal"], n.inputs[0])
                    nt.links.new(sign, n.inputs["Scale"])
                    nt.links.new(n.outputs["Vector"], bsdf.inputs["Normal"])
            slot.material = bm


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


# --- вода и сплат земли (превью; рецепт шейдера игры — docs/WATER.md) ----------

def _img(nt, path, non_color=True, loc=(0, 0)):
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(path, check_existing=True)
    if non_color:
        t.image.colorspace_settings.name = "Non-Color"
    t.location = loc
    return t


def _math(nt, op, a=None, b=None, loc=(0, 0), clamp=False):
    m = nt.nodes.new("ShaderNodeMath")
    m.operation = op
    m.use_clamp = clamp
    m.location = loc
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            m.inputs[i].default_value = v
        else:
            nt.links.new(v, m.inputs[i])
    return m.outputs[0]


def _vmath(nt, op, a=None, b=None, scale=None):
    m = nt.nodes.new("ShaderNodeVectorMath")
    m.operation = op
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (tuple, list)):
            m.inputs[i].default_value = v
        else:
            nt.links.new(v, m.inputs[i])
    if scale is not None:
        m.inputs["Scale"].default_value = scale
    return m.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else m.outputs["Vector"]


def _attr(nt, name, kind="Fac"):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = name
    return a.outputs[kind]


def _uv_scaled(nt, scale, offset_driver=None, uv_map="UVMap", speed=(0.0, 0.0)):
    """UV / scale + speed × время (время — значение узла 'Time' материала, ведётся драйвером кадра)."""
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = uv_map
    v = _vmath(nt, "SCALE", uv.outputs["UV"], scale=1.0 / scale)
    if any(speed):
        t = _time(nt)
        sh = _vmath(nt, "MULTIPLY", (speed[0], speed[1], 0.0))
        nt.links.new(_comb(nt, t, t, 0.0), sh.node.inputs[1])
        v = _vmath(nt, "ADD", v, sh)
    return v


def _comb(nt, x, y, z):
    c = nt.nodes.new("ShaderNodeCombineXYZ")
    for i, v in enumerate((x, y, z)):
        if isinstance(v, (int, float)):
            c.inputs[i].default_value = v
        else:
            nt.links.new(v, c.inputs[i])
    return c.outputs[0]


def _time(nt):
    """Секунды анимации: узел Value 'Time' с драйвером frame / fps."""
    n = nt.nodes.get("Time")
    if n is None:
        n = nt.nodes.new("ShaderNodeValue")
        n.name = n.label = "Time"
        d = n.outputs[0].driver_add("default_value").driver
        d.expression = "frame / 24.0"
    return n.outputs[0]


def _mix_rgb(nt, fac, a, b, blend="MIX"):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type, m.blend_type = "RGBA", blend
    for sock, v in ((_sock(m.inputs, "Factor", "VALUE"), fac), (_sock(m.inputs, "A"), a), (_sock(m.inputs, "B"), b)):
        if isinstance(v, (int, float)):
            sock.default_value = v
        elif isinstance(v, tuple):
            sock.default_value = v
        else:
            nt.links.new(v, sock)
    return _sock(m.outputs, "Result")


def splat_material(name, set_ids, weights_attr="Splat", tile_m=4.0):
    """Земля из 2–3 наборов raw/ground, смешанных по каналам R, G атрибута weights_attr
    (как сплат-карта террейна в игре). UV — по миру (Object XY / tile_m)."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    co = nt.nodes.new("ShaderNodeTexCoord")
    uv = _vmath(nt, "SCALE", co.outputs["Object"], scale=1.0 / tile_m)
    w = nt.nodes.new("ShaderNodeSeparateColor")
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = weights_attr
    nt.links.new(vc.outputs["Color"], w.inputs["Color"])
    alb = nrm = rgh = None
    for i, sid in enumerate(set_ids):
        d = os.path.join(_ROOT, "raw", "ground", sid)
        ta = _img(nt, os.path.join(d, f"{sid}_albedo.png"), non_color=False)
        tn = _img(nt, os.path.join(d, f"{sid}_normal.png"))
        to = _img(nt, os.path.join(d, f"{sid}_orm.png"))
        for t in (ta, tn, to):
            nt.links.new(uv, t.inputs["Vector"])
        so = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(to.outputs["Color"], so.inputs["Color"])
        if i == 0:
            alb, nrm, rgh = ta.outputs["Color"], tn.outputs["Color"], so.outputs["Green"]
        else:
            f = w.outputs[("Red", "Green", "Blue")[i - 1]]
            alb = _mix_rgb(nt, f, alb, ta.outputs["Color"])
            nrm = _mix_rgb(nt, f, nrm, tn.outputs["Color"])
            rgh = _mix_rgb(nt, f, rgh, so.outputs["Green"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.space = "OBJECT" if False else "TANGENT"
    nt.links.new(nrm, nm.inputs["Color"])
    # UV для касательных: у сетки террейна UV = XY / tile_m (делает генератор сцены)
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(alb, bsdf.inputs["Base Color"])
    nt.links.new(rgh if rgh.type != "RGBA" else _math(nt, "ADD", rgh, 0.0), bsdf.inputs["Roughness"])
    mat["preset"] = "terrain_splat"
    return mat, bsdf


def trail_ground_material(name, set_id, rt_png, rt_rect, tile_m=4.0):
    """Земля, читающая карту следов (превью рецепта docs/DEFORM.md; в игре — шейдер террейна).

    rt_png — карта следов RGBA (R вдавливание, G бортик, B примятость), rt_rect = (x0, y0, size_m)
    в мировых XY. Параметры поверхности — style.json → deformation.surfaces[set_id]:
      displace / imprint — рельеф дна и бортика (bump по пикселю; вершины опускает генератор сцены),
                           смешивание к trampled, затемнение darken, roughness × rough_mul;
      press              — только затемнение по B (примятая трава)."""
    cfg = load()["deformation"]["surfaces"].get(set_id, {"mode": "none"})
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    co = nt.nodes.new("ShaderNodeTexCoord")
    uv = _vmath(nt, "SCALE", co.outputs["Object"], scale=1.0 / tile_m)

    def ground(sid):
        d = os.path.join(_ROOT, "raw", "ground", sid)
        ta = _img(nt, os.path.join(d, f"{sid}_albedo.png"), non_color=False)
        tn = _img(nt, os.path.join(d, f"{sid}_normal.png"))
        to = _img(nt, os.path.join(d, f"{sid}_orm.png"))
        for t in (ta, tn, to):
            nt.links.new(uv, t.inputs["Vector"])
        so = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(to.outputs["Color"], so.inputs["Color"])
        return ta.outputs["Color"], tn.outputs["Color"], so.outputs["Green"]

    alb, nrm, rgh = ground(set_id)
    x0, y0, size = rt_rect
    rt_uv = _vmath(nt, "SCALE", _vmath(nt, "SUBTRACT", co.outputs["Object"], (x0, y0, 0.0)), scale=1.0 / size)
    rt = _img(nt, rt_png)
    rt.extension = "CLIP"
    rt.interpolation = "Cubic"   # билинейная карта 3 см/px даёт в bump ступеньки по текселям
    nt.links.new(rt_uv, rt.inputs["Vector"])
    ch = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(rt.outputs["Color"], ch.inputs["Color"])
    R, G, B = ch.outputs["Red"], ch.outputs["Green"], ch.outputs["Blue"]

    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(nrm, nm.inputs["Color"])
    normal = nm.outputs["Normal"]
    if cfg["mode"] in ("displace", "imprint"):
        trampled = cfg.get("trampled")
        if trampled:
            t_alb, _, t_rgh = ground(trampled)
            w = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", R, 0.05), 3.0, clamp=True)
            alb = _mix_rgb(nt, w, alb, t_alb)
            rgh = _math(nt, "ADD", _math(nt, "MULTIPLY", rgh, _math(nt, "SUBTRACT", 1.0, w)),
                        _math(nt, "MULTIPLY", t_rgh, w))
        # высота следа в метрах: бортик вверх, дно вниз → bump по пикселю (в игре — производные карты)
        hgt = _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", G, cfg.get("rim_m", 0.0)),
                    _math(nt, "MULTIPLY", R, cfg["depth_m"]))
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = 1.0
        bump.inputs["Strength"].default_value = 1.0
        nt.links.new(hgt, bump.inputs["Height"])
        nt.links.new(normal, bump.inputs["Normal"])
        normal = bump.outputs["Normal"]
        dark = _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", R, cfg.get("darken", 0.0)))
        rgh = _math(nt, "MULTIPLY", rgh, _math(nt, "ADD", 1.0, _math(nt, "MULTIPLY", R, cfg.get("rough_mul", 1.0) - 1.0)))
    elif cfg["mode"] == "press":
        dark = _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", B, cfg.get("darken", 0.0)))
    else:
        dark = None
    if dark is not None:
        alb = _mix_rgb(nt, 1.0, alb, _comb(nt, dark, dark, dark), blend="MULTIPLY")
    nt.links.new(alb, bsdf.inputs["Base Color"])
    nt.links.new(rgh, bsdf.inputs["Roughness"])
    nt.links.new(normal, bsdf.inputs["Normal"])
    mat["preset"] = "terrain_trail"
    return mat


def hdri_for_biome(biome):
    """Путь к HDRI отражений биома (raw/hdri/*.json → biomes), иначе первый по алфавиту."""
    d = os.path.join(_ROOT, "raw", "hdri")
    files = sorted(f for f in os.listdir(d) if f.endswith(".json"))
    for f in files:
        j = json.load(open(os.path.join(d, f), encoding="utf-8"))
        if biome in j.get("biomes", []):
            return os.path.join(d, j["id"] + ".hdr")
    return os.path.join(d, json.load(open(os.path.join(d, files[0]), encoding="utf-8"))["id"] + ".hdr")


def _lum(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def water_material(name, biome, depth_attr="Depth", foam_attr="Foam"):
    """Вода как в шейдере игры (docs/WATER.md), для превью в Eevee.

    Сетка: UV = метры вдоль/поперёк течения (V — по течению), атрибуты точек
    depth_attr (глубина до дна, м; в игре — из буфера глубины) и foam_attr (0..1, пена
    у водопада и камней; в игре — маска/вершинный цвет).
      нормаль   = две normal-карты ряби со скроллом (whiteout-смешение)
      отражение = HDRI биома по reflect(взгляд, нормаль) × френель (Шлик, f0 из water.json:
                  0.035 — чуть выше физических 0.02, чтобы небо читалось с игровой камеры),
                  приглушено к цвету неба биома; блик солнца — спекуляр
      толща     = shallow→deep по exp(−глубина/depth_color_m); непрозрачность по глубине
      пена      = water_foam × (берег + foam_attr), порог по маске — рваный край
    """
    st = load()
    W = json.load(open(os.path.join(_ROOT, "raw", "water", "water.json"), encoding="utf-8"))
    S = W["surface"]
    wc = st["biomes"][biome].get("water") or st["biomes"]["neutral"]["water"]
    L = st["biomes"][biome]["lighting"]
    p = st["materials"]["water"]
    wd = os.path.join(_ROOT, "raw", "water")

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    # --- нормаль
    def nmap(tex, key):
        t = _img(nt, os.path.join(wd, tex + ".png"))
        nt.links.new(_uv_scaled(nt, S[key]["tile_m"], speed=S[key]["scroll"]), t.inputs["Vector"])
        v = _vmath(nt, "MULTIPLY_ADD", t.outputs["Color"], (2.0, 2.0, 2.0))
        v.node.inputs[2].default_value = (-1.0, -1.0, -1.0)
        return v
    n1, n2 = nmap("water_normal_01", "normal_01"), nmap("water_normal_02", "normal_02")
    s1 = nt.nodes.new("ShaderNodeSeparateXYZ")
    s2 = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(n1, s1.inputs[0])
    nt.links.new(n2, s2.inputs[0])
    k = S["normal_strength"]
    nx = _math(nt, "MULTIPLY", _math(nt, "ADD", s1.outputs[0], s2.outputs[0]), k)
    ny = _math(nt, "MULTIPLY", _math(nt, "ADD", s1.outputs[1], s2.outputs[1]), k)
    nz = _math(nt, "MULTIPLY", s1.outputs[2], s2.outputs[2])
    tn = _vmath(nt, "NORMALIZE", _comb(nt, nx, ny, nz))
    tn01 = _vmath(nt, "MULTIPLY_ADD", tn, (0.5, 0.5, 0.5))
    tn01.node.inputs[2].default_value = (0.5, 0.5, 0.5)
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.uv_map = "UVMap"
    nt.links.new(tn01, nm.inputs["Color"])
    N = nm.outputs["Normal"]

    # --- глубина, френель
    depth = _math(nt, "MAXIMUM", _attr(nt, depth_attr), 0.0)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    ndv = _math(nt, "MAXIMUM", _vmath(nt, "DOT_PRODUCT", N, geo.outputs["Incoming"]), 0.0)
    f0 = S["f0"]
    fres = _math(nt, "MULTIPLY_ADD", _math(nt, "POWER", _math(nt, "SUBTRACT", 1.0, ndv), S["fresnel_power"]),
                 1 - f0)
    fres.node.inputs[2].default_value = f0

    # --- отражение HDRI
    hdr = hdri_for_biome(biome)
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(hdr, check_existing=True)
    rv = _vmath(nt, "REFLECT", _vmath(nt, "SCALE", geo.outputs["Incoming"], scale=-1.0), N)
    nt.links.new(rv, env.inputs["Vector"])
    # яркость: медиана HDRI → яркость неба биома × 1.6, цвет — 60% к небу
    import numpy as _np
    im = env.image
    px = _np.empty(im.size[0] * im.size[1] * 4, _np.float32)
    im.pixels.foreach_get(px)
    px = px.reshape(-1, 4)[::16, :3]
    med = float(_np.median(px @ _np.array([0.2126, 0.7152, 0.0722], _np.float32)))
    sky = hex_to_linear(L["sky"])[:3]
    gain = S["reflection_gain"] * _lum(sky) / max(med, 1e-4)
    tint = [0.4 + 0.6 * c / max(sky) for c in sky]
    # потолок яркости: солнце в HDRI не должно давать искр (в игре — clamp в шейдере)
    cap = S["reflection_max"] * max(med, 1e-4)
    env_c = _vmath(nt, "MINIMUM", env.outputs["Color"], (cap, cap, cap))
    refl = _mix_rgb(nt, 1.0, env_c, (tint[0] * gain, tint[1] * gain, tint[2] * gain, 1.0), "MULTIPLY")
    emis = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(refl, emis.inputs["Color"])

    # --- толща
    t_col = _math(nt, "EXPONENT", _math(nt, "DIVIDE", _math(nt, "MULTIPLY", depth, -1.0), S["depth_color_m"]))
    body_c = _mix_rgb(nt, t_col, hex_to_linear(wc["deep"]), hex_to_linear(wc["shallow"]))
    body = nt.nodes.new("ShaderNodeBsdfDiffuse")
    nt.links.new(body_c, body.inputs["Color"])
    alpha = _math(nt, "SUBTRACT", 1.0, _math(nt, "EXPONENT",
                                             _math(nt, "DIVIDE", _math(nt, "MULTIPLY", depth, -1.0), S["clarity_m"])))
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    m_body = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(alpha, m_body.inputs[0])
    nt.links.new(transp.outputs[0], m_body.inputs[1])
    nt.links.new(body.outputs[0], m_body.inputs[2])
    m_refl = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fres, m_refl.inputs[0])
    nt.links.new(m_body.outputs[0], m_refl.inputs[1])
    nt.links.new(emis.outputs[0], m_refl.inputs[2])
    spec = nt.nodes.new("ShaderNodeBsdfPrincipled")
    spec.inputs["Base Color"].default_value = (0, 0, 0, 1)
    spec.inputs["Roughness"].default_value = sum(p["roughness"]) / 2
    spec.inputs["IOR"].default_value = 1.33
    nt.links.new(N, spec.inputs["Normal"])
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(m_refl.outputs[0], add.inputs[0])
    nt.links.new(spec.outputs[0], add.inputs[1])

    # --- пена
    ft = _img(nt, os.path.join(wd, "water_foam.png"))
    nt.links.new(_uv_scaled(nt, S["foam_tile_m"], speed=S["foam_scroll"]), ft.inputs["Vector"])
    shore = _math(nt, "SUBTRACT", 1.0, _math(nt, "DIVIDE", depth, S["foam_shore_m"]), clamp=True)
    shore = _math(nt, "MULTIPLY", _math(nt, "POWER", shore, 2.0), S["foam_shore_strength"])
    mask = _math(nt, "MAXIMUM", shore, _attr(nt, foam_attr), clamp=True)
    # рваный край: пена там, где текстура выше (1 − маска); мягкий порог, не «соль»
    thr = _math(nt, "SUBTRACT", 1.0, mask)
    foam = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", ft.outputs["Alpha"], thr), S["foam_sharpness"], clamp=True)
    foam = _math(nt, "MULTIPLY", foam, _math(nt, "MULTIPLY", mask, S["foam_opacity"]))
    fbsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
    fbsdf.inputs["Color"].default_value = hex_to_linear(st["albedo_colors"]["water_foam"])
    m_foam = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(foam, m_foam.inputs[0])
    nt.links.new(add.outputs[0], m_foam.inputs[1])
    nt.links.new(fbsdf.outputs[0], m_foam.inputs[2])
    nt.links.new(m_foam.outputs[0], out.inputs["Surface"])

    mat.use_backface_culling = False
    mat["preset"] = "water"
    mat["water"] = "surface"
    return mat


def waterfall_material(name, biome):
    """Лента водопада: waterfall_strip скроллится по V, цвет — светлая аэрированная вода
    (shallow → пена по яркости струи), альфа = струя × COLOR_0.a (края ленты)."""
    st = load()
    W = json.load(open(os.path.join(_ROOT, "raw", "water", "water.json"), encoding="utf-8"))
    wc = st["biomes"][biome].get("water") or st["biomes"]["neutral"]["water"]
    wd = os.path.join(_ROOT, "raw", "water")
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    t = _img(nt, os.path.join(wd, "waterfall_strip.png"))
    nt.links.new(_uv_scaled(nt, 1.0, speed=(0.0, W["waterfall"]["strip_scroll_v"])), t.inputs["Vector"])
    inten = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t.outputs["Color"], inten.inputs["Color"])
    col = _mix_rgb(nt, inten.outputs["Red"], hex_to_linear(wc["shallow"]),
                   hex_to_linear(st["albedo_colors"]["water_foam"]))
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    a = _math(nt, "MULTIPLY", t.outputs["Alpha"], vc.outputs["Alpha"])
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.25
    nt.links.new(a, bsdf.inputs["Alpha"])
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    mat.use_backface_culling = False
    mat["preset"] = "water"
    mat["water"] = "waterfall"
    return mat


def flipbook_material(name, png, grid=(4, 4), fps=12, color="#ffffff", lit=True):
    """Спрайт-флипбук (кадр 0 — верхний левый), кадр = floor(time × fps) mod N."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    cols, rows = grid
    n = cols * rows
    f = _math(nt, "FLOOR", _math(nt, "MULTIPLY", _time(nt), fps))
    f = _math(nt, "FLOORED_MODULO", f, n)
    cx = _math(nt, "FLOORED_MODULO", f, cols)
    cy = _math(nt, "SUBTRACT", rows - 1, _math(nt, "FLOOR", _math(nt, "DIVIDE", f, cols)))
    uv = nt.nodes.new("ShaderNodeUVMap")
    su = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv.outputs["UV"], su.inputs[0])
    u = _math(nt, "DIVIDE", _math(nt, "ADD", su.outputs[0], cx), cols)
    v = _math(nt, "DIVIDE", _math(nt, "ADD", su.outputs[1], cy), rows)
    t = _img(nt, png)
    nt.links.new(_comb(nt, u, v, 0.0), t.inputs["Vector"])
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled") if lit else nt.nodes.new("ShaderNodeEmission")
    c = _mix_rgb(nt, 1.0, t.outputs["Color"], hex_to_linear(color), "MULTIPLY")
    nt.links.new(c, bsdf.inputs["Base Color" if lit else "Color"])
    a = _math(nt, "MULTIPLY", t.outputs["Alpha"], vc.outputs["Alpha"])
    if lit:
        bsdf.inputs["Roughness"].default_value = 0.6
        nt.links.new(a, bsdf.inputs["Alpha"])
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    else:
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(a, mx.inputs[0])
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(bsdf.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs["Surface"])
    mat.use_backface_culling = False
    mat["preset"] = "fx"
    return mat
