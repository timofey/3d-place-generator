"""Fix grey or swapped tree meshes, cut-out foliage/fence materials, and tree placement in Unreal Engine 5.

Works for both whitewashed (3-section) and non-whitewashed (2-section) tree models, and uses
place_trees.py's self-calibrating glTF -> Unreal World transform solver so every tree lands on the terrain regardless
of UE5 version, Interchange axis convention, baked pivots, moved/rotated city actors, or multiple imported districts.

Run inside Unreal Editor with the level open:
  Tools > Execute Python Script... > engine/unreal/fix_trees.py
Then File > Save All.
"""
import importlib, os, re, sys
try:
    import unreal
except ImportError:
    unreal = None

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import place_trees
importlib.reload(place_trees)

GLB = ''                 # leave empty to auto-match the district GLB open in the current level
SHARED = '/Game/Districts/Shared'
TREE_MATS = '/Game/Districts/Shared/Trees'
SOLID_TRUNKS = True
CULL_M = 0
TRUNK = dict(poplar=.20, birch=.13, maple=.15, linden=.16, spruce=.16)
LABEL = 'Trees'

# Matches engine/trees.py KIND definitions: (leaf_tex, tints, bark_tex)
SPECIES = {
    'poplar': ('leaf_poplar',  ('#ffffff', '#e6efd8', '#f4f0cf'), 'bark'),
    'birch':  ('leaf_birch',   ('#ffffff', '#f3f3d2'),            'bark_birch'),
    'maple':  ('leaf_broad',   ('#ffffff', '#f2f5d6', '#dfe8cf'), 'bark'),
    'linden': ('leaf_broad',   ('#e2ecc9', '#f5f1d0'),            'bark'),
    'spruce': ('leaf_conifer', ('#ffffff', '#dfeaf2'),            'bark'),
    'thuja':  ('leaf_conifer', ('#e9f0c8',),                      None),
    'shrub':  ('leaf_broad',   ('#e8efd0', '#f3ecc0'),            None),
}

# Triangle counts for both whitewashed (3-section) and non-whitewashed (2-section) tree meshes
TRI_SPECIES = {
    712: 'poplar', 696: 'poplar', 704: 'poplar',
    612: 'linden', 596: 'linden', 604: 'linden',
    572: 'maple',  556: 'maple',  564: 'maple',
    516: 'birch',
    504: 'spruce',
    160: 'thuja',
    120: 'shrub',
}


def srgb_to_lin(h):
    h = h.lstrip('#')
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return unreal.LinearColor(out[0], out[1], out[2], 1.0)


def master_cutout(name, foliage):
    LIB = unreal.MaterialEditingLibrary
    MP = unreal.MaterialProperty
    path = f'{SHARED}/{name}'
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        return unreal.load_asset(path)
    m = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, SHARED, unreal.Material, unreal.MaterialFactoryNew())
    node = lambda c, x, y: LIB.create_material_expression(m, c, x, y)
    m.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property('two_sided', True)
    m.set_editor_property('opacity_mask_clip_value', 0.35)
    if foliage:
        m.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    for flag in ('used_with_instanced_static_meshes', 'used_with_nanite'):
        m.set_editor_property(flag, True)
    t = node(unreal.MaterialExpressionTextureSampleParameter2D, -800, 0); t.set_editor_property('parameter_name', 'BaseColorTexture')
    c = node(unreal.MaterialExpressionVectorParameter, -800, 300); c.set_editor_property('parameter_name', 'BaseColorFactor'); c.set_editor_property('default_value', unreal.LinearColor(1, 1, 1, 1))
    mul = node(unreal.MaterialExpressionMultiply, -450, 100)
    LIB.connect_material_expressions(t, 'RGB', mul, 'A'); LIB.connect_material_expressions(c, '', mul, 'B')
    LIB.connect_material_property(mul, '', MP.MP_BASE_COLOR); LIB.connect_material_property(t, 'A', MP.MP_OPACITY_MASK)
    r = node(unreal.MaterialExpressionScalarParameter, -450, 400); r.set_editor_property('parameter_name', 'RoughnessFactor'); r.set_editor_property('default_value', 0.85); LIB.connect_material_property(r, '', MP.MP_ROUGHNESS)
    sp = node(unreal.MaterialExpressionScalarParameter, -450, 700); sp.set_editor_property('parameter_name', 'Shine'); sp.set_editor_property('default_value', 0.12 if foliage else 0.4); LIB.connect_material_property(sp, '', MP.MP_SPECULAR)
    if foliage:
        s = node(unreal.MaterialExpressionScalarParameter, -650, 550); s.set_editor_property('parameter_name', 'LightThrough'); s.set_editor_property('default_value', 0.55)
        k = node(unreal.MaterialExpressionMultiply, -300, 500)
        LIB.connect_material_expressions(mul, '', k, 'A'); LIB.connect_material_expressions(s, '', k, 'B')
        LIB.connect_material_property(k, '', MP.MP_SUBSURFACE_COLOR)
    LIB.recompile_material(m)
    return m


def master_bark(name='M_TreeBark'):
    LIB = unreal.MaterialEditingLibrary
    MP = unreal.MaterialProperty
    path = f'{SHARED}/{name}'
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        return unreal.load_asset(path)
    m = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, SHARED, unreal.Material, unreal.MaterialFactoryNew())
    node = lambda c, x, y: LIB.create_material_expression(m, c, x, y)
    m.set_editor_property('blend_mode', unreal.BlendMode.BLEND_OPAQUE)
    for flag in ('used_with_instanced_static_meshes', 'used_with_nanite'):
        m.set_editor_property(flag, True)
    t = node(unreal.MaterialExpressionTextureSampleParameter2D, -700, 0); t.set_editor_property('parameter_name', 'BaseColorTexture')
    c = node(unreal.MaterialExpressionVectorParameter, -700, 280); c.set_editor_property('parameter_name', 'BaseColorFactor'); c.set_editor_property('default_value', unreal.LinearColor(1, 1, 1, 1))
    mul = node(unreal.MaterialExpressionMultiply, -380, 100)
    LIB.connect_material_expressions(t, 'RGB', mul, 'A'); LIB.connect_material_expressions(c, '', mul, 'B')
    LIB.connect_material_property(mul, '', MP.MP_BASE_COLOR)
    r = node(unreal.MaterialExpressionScalarParameter, -380, 360); r.set_editor_property('parameter_name', 'RoughnessFactor'); r.set_editor_property('default_value', 0.9); LIB.connect_material_property(r, '', MP.MP_ROUGHNESS)
    sp = node(unreal.MaterialExpressionScalarParameter, -380, 520); sp.set_editor_property('parameter_name', 'Shine'); sp.set_editor_property('default_value', 0.15); LIB.connect_material_property(sp, '', MP.MP_SPECULAR)
    LIB.recompile_material(m)
    return m


def make_or_update_mi(name, parent, tex, hex_col):
    LIB = unreal.MaterialEditingLibrary
    path = f'{TREE_MATS}/{name}'
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mi = unreal.load_asset(path)
    else:
        mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, TREE_MATS, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mi.modify()
    o = mi.get_editor_property('base_property_overrides'); txt = o.export_text()
    for k in ('BlendMode', 'TwoSided', 'ShadingModel', 'OpacityMaskClipValue'):
        txt = txt.replace(f'bOverride_{k}=True', f'bOverride_{k}=False')
    o.import_text(txt); mi.set_editor_property('base_property_overrides', o)
    LIB.set_material_instance_parent(mi, parent)
    if tex is not None:
        LIB.set_material_instance_texture_parameter_value(mi, 'BaseColorTexture', tex)
    LIB.set_material_instance_vector_parameter_value(mi, 'BaseColorFactor', srgb_to_lin(hex_col))
    LIB.update_material_instance(mi)
    return mi


def detect_species(sm):
    """Identify the actual tree geometry inside a StaticMesh regardless of swapped asset names."""
    n_sec = sm.get_num_sections(0)
    try:
        tri_kind = TRI_SPECIES.get(int(sm.get_num_triangles(0)))
        if tri_kind:
            return tri_kind
    except Exception:
        pass
    ulo, uhi = place_trees.sm_bbox_cm(sm)
    span_cm = max(uhi[0] - ulo[0], uhi[1] - ulo[1], uhi[2] - ulo[2])
    if n_sec >= 3:
        return 'poplar' if span_cm > 1500 else 'linden' if span_cm > 1085 else 'maple'
    if n_sec == 2:
        if span_cm > 1500:
            return 'poplar'
        if span_cm < 980:
            return 'maple'
        return 'birch' if span_cm > 1180 else 'spruce'
    return 'thuja' if span_cm > 317 else 'shrub'


def assign_mesh_materials(sm, mats):
    sm.modify()
    try:
        smsub = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
        for idx in range(sm.get_num_sections(0)):
            smsub.set_lod_material_slot(sm, min(idx, len(mats) - 1), 0, idx)
    except Exception:
        pass
    old_slots = list(sm.get_editor_property('static_materials'))
    n_needed = max(len(mats), sm.get_num_sections(0), len(old_slots))
    new_slots = []
    for idx in range(n_needed):
        mat = mats[idx] if idx < len(mats) else mats[-1]
        if idx < len(old_slots):
            sl = old_slots[idx]
            sl.set_editor_property('material_interface', mat)
        else:
            sl = unreal.StaticMaterial()
            sl.set_editor_property('material_interface', mat)
            sl.set_editor_property('material_slot_name', f'Slot_{idx}')
        new_slots.append(sl)
    sm.set_editor_property('static_materials', new_slots)
    try:
        sm.post_edit_change()
    except Exception:
        pass


def main():
    if unreal is None:
        raise RuntimeError('Run fix_trees.py inside Unreal Editor: Tools > Execute Python Script...')

    LIB = unreal.MaterialEditingLibrary
    acts = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    _, old_holders, level_mesh_names, import_paths, comp_entries = place_trees.scan_open_level(acts)

    place_trees.GLB = GLB
    place_trees.SOLID_TRUNKS = SOLID_TRUNKS
    place_trees.CULL_M = CULL_M
    place_trees.LABEL = LABEL

    path = place_trees.find_glb(level_mesh_names, import_paths)
    inst, nontree_bb, tree_bb, total_bb = place_trees.read_glb_data(path)
    if not inst:
        raise RuntimeError(f'No instanced trees in {path}')

    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    textures = {}
    for d in reg.get_assets_by_class(unreal.TopLevelAssetPath('/Script/Engine', 'Texture2D')):
        if not str(d.package_path).startswith('/Game'):
            continue
        nm = str(d.asset_name)
        if nm in ('leaf_poplar', 'leaf_broad', 'leaf_birch', 'leaf_conifer', 'bark', 'bark_birch', 'paint', 'bars', 'mesh'):
            textures.setdefault(nm, d.get_asset())

    missing_tex = [k for k in ('leaf_poplar', 'leaf_broad', 'leaf_birch', 'leaf_conifer', 'bark', 'bark_birch', 'paint') if k not in textures]
    if missing_tex:
        for d in reg.get_assets_by_class(unreal.TopLevelAssetPath('/Script/Engine', 'Texture2D')):
            if not str(d.package_path).startswith('/Game'):
                continue
            nm = str(d.asset_name).lower()
            for want in list(missing_tex):
                if nm.startswith(want):
                    textures[want] = d.get_asset()
                    missing_tex.remove(want)

    m_leaf = master_cutout('M_Foliage', True)
    m_cut = master_cutout('M_Cutout', False)
    m_bark = master_bark('M_TreeBark')

    # 1. Repair all imported *_mask MaterialInstances across /Game
    repaired_masks = 0
    for d in reg.get_assets_by_class(unreal.TopLevelAssetPath('/Script/Engine', 'MaterialInstanceConstant')):
        pkg = str(d.package_path)
        name = str(d.asset_name)
        if not pkg.startswith('/Game') or pkg.startswith(TREE_MATS) or not name.endswith('_mask'):
            continue
        mi = d.get_asset()
        tex = LIB.get_material_instance_texture_parameter_value(mi, 'BaseColorTexture')
        if tex is None:
            for tname in ('leaf_poplar', 'leaf_broad', 'leaf_birch', 'leaf_conifer', 'bars', 'mesh'):
                if name.lower().startswith(tname) and tname in textures:
                    tex = textures[tname]
                    break
        if tex is None:
            continue
        vec = {str(n): LIB.get_material_instance_vector_parameter_value(mi, n) for n in LIB.get_vector_parameter_names(mi)}
        tint = vec.get('BaseColorFactor')
        if tint is None:
            m_hex = re.search(r'_([0-9a-fA-F]{6})_', name)
            tint = srgb_to_lin(m_hex.group(1)) if m_hex else unreal.LinearColor(1, 1, 1, 1)
        o = mi.get_editor_property('base_property_overrides'); txt = o.export_text()
        for k in ('BlendMode', 'TwoSided', 'ShadingModel', 'OpacityMaskClipValue'):
            txt = txt.replace(f'bOverride_{k}=True', f'bOverride_{k}=False')
        o.import_text(txt); mi.set_editor_property('base_property_overrides', o)
        LIB.set_material_instance_parent(mi, m_leaf if name.lower().startswith('leaf') else m_cut)
        LIB.set_material_instance_texture_parameter_value(mi, 'BaseColorTexture', tex)
        LIB.set_material_instance_vector_parameter_value(mi, 'BaseColorFactor', tint)
        LIB.update_material_instance(mi)
        repaired_masks += 1

    # 2. Build reimport-proof tree MaterialInstances under /Game/Districts/Shared/Trees
    mi_wash = make_or_update_mi('MI_trunk_wash', m_bark, textures.get('paint'), '#e4e2da')
    mi_bark = make_or_update_mi('MI_bark', m_bark, textures.get('bark'), '#ffffff')
    mi_birch = make_or_update_mi('MI_bark_birch', m_bark, textures.get('bark_birch'), '#ffffff')
    leaf_mis = {}
    for kind, (ltex, tints, _) in SPECIES.items():
        for hcol in tints:
            key = (ltex, hcol)
            if key not in leaf_mis:
                leaf_mis[key] = make_or_update_mi(f'MI_{ltex}_{hcol.lstrip("#")}', m_leaf, textures.get(ltex), hcol)

    def mats_for(kind, v, n_sections):
        ltex, tints, btex = SPECIES[kind]
        ml = leaf_mis[(ltex, tints[v % len(tints)])]
        if n_sections >= 3 and btex == 'bark':
            return [mi_wash, mi_bark, ml]
        if btex == 'bark_birch':
            return [mi_birch, ml]
        if btex == 'bark' and n_sections >= 2:
            return [mi_bark, ml]
        return [ml]

    # 3. Locate the open level's tree StaticMeshes (scoped to the level's /Game package folder!)
    inst_keys = set(inst.keys())
    raw_meshes = {}
    city_packages = {}
    for a, comp, sm, nm in comp_entries:
        tname = nm if nm in inst_keys else place_trees.canonical_tree_name(nm)
        if tname and tname in inst_keys:
            raw_meshes.setdefault(tname, sm)
        else:
            pkg_folder = '/'.join(sm.get_path_name().split('.')[0].split('/')[:-1])
            if pkg_folder.startswith('/Game'):
                city_packages[pkg_folder] = city_packages.get(pkg_folder, 0) + 1

    preferred_pkg = max(city_packages, key=city_packages.get) if city_packages else ''
    missing = [k for k in inst if k not in raw_meshes]
    if missing:
        cands = {}
        for d in reg.get_assets_by_class(unreal.TopLevelAssetPath('/Script/Engine', 'StaticMesh')):
            pkg = str(d.package_path)
            if not pkg.startswith('/Game'):
                continue
            anm = str(d.asset_name)
            tname = anm if anm in inst_keys else place_trees.canonical_tree_name(anm)
            if tname and tname in missing:
                rank = 2 if (preferred_pkg and pkg == preferred_pkg) else (1 if (preferred_pkg and pkg.startswith(preferred_pkg.rsplit('/', 1)[0])) else 0)
                prev = cands.get(tname)
                if prev is None or rank > prev[0]:
                    cands[tname] = (rank, d)
        for tname, (_, d) in cands.items():
            raw_meshes[tname] = d.get_asset()

    missing = [k for k in inst if k not in raw_meshes]
    if missing:
        raise RuntimeError(f'Tree meshes not found in project: {missing}')

    by_true_kind = {}
    swapped = 0
    for nm in sorted(raw_meshes):
        sm = raw_meshes[nm]
        named_kind = nm.split('_')[1]
        true_kind = detect_species(sm)
        if true_kind != named_kind:
            swapped += 1
        by_true_kind.setdefault(true_kind, []).append((nm, sm))

    resolved_mats = {}
    with unreal.ScopedEditorTransaction('Repair tree materials'):
        for kind in SPECIES:
            pool = by_true_kind.get(kind, [])
            exact = {nm: sm for nm, sm in pool if nm.split('_')[1] == kind}
            unused = [sm for nm, sm in pool if nm.split('_')[1] != kind]
            want = sorted([nm for nm in inst if nm.split('_')[1] == kind], key=lambda s: int(s.split('_')[2]))
            for nm in want:
                v = int(nm.split('_')[2])
                sm = exact[nm] if nm in exact else (unused.pop(0) if unused else (pool[v % len(pool)][1] if pool else raw_meshes[nm]))
                nsec = sm.get_num_sections(0)
                mlist = mats_for(kind, v, nsec)
                assign_mesh_materials(sm, mlist)
                resolved_mats[nm] = (sm, mlist)

    # 4. Run calibrated placement via place_trees.main() and bind repaired materials onto each HISM component
    holder = place_trees.main()
    for comp in holder.get_components_by_class(unreal.HierarchicalInstancedStaticMeshComponent):
        nm = comp.get_name()
        if nm in resolved_mats:
            sm, mlist = resolved_mats[nm]
            comp.set_editor_property('static_mesh', sm)
            for idx, mat in enumerate(mlist):
                comp.set_material(idx, mat)

    unreal.log(
        f'fix_trees: repaired {len(raw_meshes)} tree meshes ({swapped} had swapped geometry), '
        f'{repaired_masks} *_mask materials, and calibrated tree placement from {os.path.basename(path)}. '
        f'Use File > Save All to keep them.'
    )
    return holder


if __name__ == '__main__':
    main()
