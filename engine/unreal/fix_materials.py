"""Repair cut-out materials after importing a district GLB into Unreal.

The importer turns glTF alphaMode=MASK (leaves, fences) into see-through glass-like materials: leaves show through each other and cast no
shadow. This gives them a real cut-out material; leaves also let some light through. Colours and textures are kept.

Run inside the editor:  Tools > Execute Python Script...  Then File > Save All. Safe to run again after a re-import.
"""
import unreal

ROOT = '/Game'                    # every material below /Game whose name ends in _mask (any district import folder)
SHARED = '/Game/Districts/Shared'
LIB = unreal.MaterialEditingLibrary
P = unreal.MaterialProperty


def master(name, foliage):
    """simple two-sided cut-out material: texture x tint, alpha as mask"""
    path = f'{SHARED}/{name}'
    if unreal.EditorAssetLibrary.does_asset_exist(path): return unreal.load_asset(path)
    m = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, SHARED, unreal.Material, unreal.MaterialFactoryNew()); node = lambda c, x, y: LIB.create_material_expression(m, c, x, y)
    m.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED); m.set_editor_property('two_sided', True); m.set_editor_property('opacity_mask_clip_value', .35)
    if foliage: m.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    for flag in ('used_with_instanced_static_meshes', 'used_with_nanite'): m.set_editor_property(flag, True)
    t = node(unreal.MaterialExpressionTextureSampleParameter2D, -800, 0); t.set_editor_property('parameter_name', 'BaseColorTexture'); c = node(unreal.MaterialExpressionVectorParameter, -800, 300); c.set_editor_property('parameter_name', 'BaseColorFactor'); c.set_editor_property('default_value', unreal.LinearColor(1, 1, 1, 1))
    mul = node(unreal.MaterialExpressionMultiply, -450, 100); LIB.connect_material_expressions(t, 'RGB', mul, 'A'); LIB.connect_material_expressions(c, '', mul, 'B'); LIB.connect_material_property(mul, '', P.MP_BASE_COLOR); LIB.connect_material_property(t, 'A', P.MP_OPACITY_MASK)
    r = node(unreal.MaterialExpressionScalarParameter, -450, 400); r.set_editor_property('parameter_name', 'RoughnessFactor'); r.set_editor_property('default_value', .85); LIB.connect_material_property(r, '', P.MP_ROUGHNESS)
    sp = node(unreal.MaterialExpressionScalarParameter, -450, 700); sp.set_editor_property('parameter_name', 'Shine'); sp.set_editor_property('default_value', .12 if foliage else .4); LIB.connect_material_property(sp, '', P.MP_SPECULAR)
    if foliage:
        s = node(unreal.MaterialExpressionScalarParameter, -650, 550); s.set_editor_property('parameter_name', 'LightThrough'); s.set_editor_property('default_value', .55); k = node(unreal.MaterialExpressionMultiply, -300, 500); LIB.connect_material_expressions(mul, '', k, 'A'); LIB.connect_material_expressions(s, '', k, 'B'); LIB.connect_material_property(k, '', P.MP_SUBSURFACE_COLOR)
    LIB.recompile_material(m); return m


def main():
    leaf, cut = master('M_Foliage', True), master('M_Cutout', False); done = []
    for path in unreal.EditorAssetLibrary.list_assets(ROOT, recursive=True):
        if path.startswith(SHARED + '/'): continue
        name = path.split('.')[-1]
        if not name.endswith('_mask'): continue
        m = unreal.load_asset(path)
        if not isinstance(m, unreal.MaterialInstanceConstant): continue
        vec = {str(n): LIB.get_material_instance_vector_parameter_value(m, n) for n in LIB.get_vector_parameter_names(m)}; tex = LIB.get_material_instance_texture_parameter_value(m, 'BaseColorTexture')
        if tex is None: unreal.log_warning(f'fix_materials: {name} has no texture, skipped'); continue
        tint = vec.get('BaseColorFactor', unreal.LinearColor(1, 1, 1, 1)); o = m.get_editor_property('base_property_overrides'); txt = o.export_text()
        for k in ('BlendMode', 'TwoSided', 'ShadingModel', 'OpacityMaskClipValue'): txt = txt.replace(f'bOverride_{k}=True', f'bOverride_{k}=False')
        o.import_text(txt); m.set_editor_property('base_property_overrides', o); LIB.set_material_instance_parent(m, leaf if name.startswith('leaf') else cut)
        LIB.set_material_instance_texture_parameter_value(m, 'BaseColorTexture', tex); LIB.set_material_instance_vector_parameter_value(m, 'BaseColorFactor', tint); LIB.update_material_instance(m); done.append((name, str(m.get_blend_mode())))
    wrong = [d for d in done if 'MASKED' not in d[1]]; unreal.log(f'fix_materials: {len(done)} cut-out materials repaired, {len(wrong)} still wrong {wrong[:5]}. Use File > Save All to keep them.')


if __name__ == '__main__': main()
