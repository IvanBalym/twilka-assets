"""Общий экспортёр ассетов Blackwick → raw/<категория>/<имя>.glb.

    import export
    export.export_asset([obj1, obj2], "veg_spruce_L_02", "veg", lod=True)

Что делает:
  * копирует объекты (исходная сцена не меняется), применяет модификаторы и трансформы;
  * сливает их в один меш на LOD (материалы сохраняются слотами);
  * ставит pivot в центр основания: x, y — центр bbox, z — низ (Blender Z-up);
  * LOD: узлы <имя>_LOD0 и <имя>_LOD1 в одном .glb. LOD1 — либо переданные
    объекты lod1_objs (для крон из карточек это правильнее), либо Decimate
    до lod_ratio треугольников;
  * glTF 2.0 .glb, Y-up, 1 юнит = 1 м, текстуры встроены, custom properties
    материалов (preset, tintable, emissive_key) уходят в extras.

Бюджеты и правило LOD проверяет tools/validate.py, не этот модуль.
"""
import os

import bpy
from mathutils import Matrix, Vector

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def _tri_count(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def _bake_copy(objs, name):
    """Копии объектов с применёнными модификаторами и трансформами, слитые в один меш."""
    dg = bpy.context.evaluated_depsgraph_get()
    scene = bpy.context.scene
    parts = []
    for o in objs:
        if o.type != "MESH":
            continue
        ev = o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
        me.transform(o.matrix_world)
        if o.matrix_world.determinant() < 0:
            me.flip_normals()
        part = bpy.data.objects.new(name + "_part", me)
        scene.collection.objects.link(part)
        parts.append(part)
    if not parts:
        raise ValueError(f"{name}: нет мешей для экспорта")
    # при слиянии части без слоя цвета получили бы нули (чёрный COLOR_0) — даём им белый слой
    names = {a.name for p in parts for a in p.data.color_attributes}
    for cname in names:
        for p in parts:
            ca = p.data.color_attributes
            if cname not in ca:
                at = ca.new(cname, "FLOAT_COLOR", "CORNER")
                at.data.foreach_set("color", [1.0] * (4 * len(at.data)))
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    if len(parts) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    # имя узла в glb = имя объекта: исходник с тем же именем переименовываем
    for coll in (bpy.data.objects, bpy.data.meshes):
        other = coll.get(name)
        if other is not None and other not in (obj, obj.data):
            other.name = name + "_src"
    obj.name = name
    obj.data.name = name
    return obj


def _base_pivot(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))


def _decimate(obj, ratio):
    mod = obj.modifiers.new("lod", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)


def export_asset(objs, name, category, lod=False, lod1_objs=None, lod_ratio=0.4, out_dir=None,
                 pivot="base"):
    """Экспорт в raw/<category>/<name>.glb. Возвращает путь и число треугольников по LOD.

    pivot="base"   — центр основания по bbox (по умолчанию);
    pivot="origin" — мировой (0,0,0) остаётся pivot-ом: модульные куски (обрывы, стены),
                     которые генератор уже построил от точки привязки сетки.
    """
    out_dir = out_dir or os.path.join(_ROOT, "raw", category)
    os.makedirs(out_dir, exist_ok=True)
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    pivot = _base_pivot([o for o in objs if o.type == "MESH"]) if pivot == "base" else Vector()
    lods = [_bake_copy(objs, f"{name}_LOD0" if lod else name)]
    if lod:
        if lod1_objs:
            lods.append(_bake_copy(lod1_objs, f"{name}_LOD1"))
        else:
            l1 = _bake_copy(objs, f"{name}_LOD1")
            _decimate(l1, lod_ratio)
            lods.append(l1)
    for o in lods:
        o.data.transform(Matrix.Translation(-pivot))
        o.location = (0, 0, 0)
        # COLOR_0: экспортёр в режиме ACTIVE берёт слой «по умолчанию» (render); если он не задан,
        # пишет белый COLOR_0, а настоящий цвет уходит в COLOR_1 — игра его не увидит
        ca = o.data.color_attributes
        if len(ca) and not ca.default_color_name:
            ca.default_color_name = ca.active_color_name or ca[0].name

    bpy.ops.object.select_all(action="DESELECT")
    for o in lods:
        o.select_set(True)
    bpy.context.view_layer.objects.active = lods[0]
    path = os.path.join(out_dir, name + ".glb")
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_extras=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_texcoords=True,
        export_normals=True,
        export_vertex_color="ACTIVE",
        export_attributes=True,  # пользовательские атрибуты с «_» в начале: _BEND (docs/DEFORM.md)
        export_cameras=False,
        export_lights=False,
        export_animations=False,
    )
    tris = {o.name: _tri_count(o) for o in lods}
    for o in lods:
        me = o.data
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(me)
    print(f"export {path}  " + "  ".join(f"{k}={v}" for k, v in tris.items()))
    return path, tris
