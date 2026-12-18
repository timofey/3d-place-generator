"""Give an imported district walkable collision in Unreal Engine 5.

The glTF import (Interchange, Collision = None) leaves every district mesh without simple collision, so the player falls
through the ground. This switches the district meshes used by the OPEN level to "Use Complex Collision As Simple"
(per-triangle collision, right for static terrain and buildings) and makes their level components BlockAll.

Only touches StaticMeshes under /Game/Districts/ that a component of the open level uses: other levels, the template
content and other districts' meshes stay as they are. Trees are left to place_trees.py (invisible trunk cylinders;
crowns never block), road markings get no collision (they lie 1-2 cm above the road).

Nanite meshes take their complex collision from the Nanite fallback mesh, which is decimated by default. The ground
meshes therefore get a full-resolution fallback (100 % triangles) so you stand on the surface you see.

Run inside Unreal Editor with the level open:
  Tools > Execute Python Script... > engine/unreal/add_collision.py
Then File > Save All. Safe to re-run, also after a re-import. No undo: re-import the GLB to go back.
"""
import os, sys
try:
    import unreal
except ImportError:
    unreal = None

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from place_trees import canonical_tree_name

ROOT = '/Game/Districts/'
NO_COLLISION = ('markings',)          # mesh names (prefix) that never block
FULL_FALLBACK = ('ground_',)          # mesh names (prefix) whose Nanite fallback keeps every triangle


def level_meshes(acts):
    """{StaticMesh: [components]} for district meshes used in the open level, trees and tree holders excluded."""
    used = {}
    for a in acts.get_all_level_actors():
        if a.actor_has_tag('district_trees'):
            continue
        for comp in a.get_components_by_class(unreal.StaticMeshComponent):
            sm = comp.get_editor_property('static_mesh')
            if not sm or not sm.get_path_name().startswith(ROOT) or canonical_tree_name(sm.get_name()):
                continue
            used.setdefault(sm.get_path_name(), (sm, []))[1].append(comp)
    return used


def full_fallback(ses, sm):
    """Keep all triangles in the Nanite fallback mesh, which complex collision is built from. True if it changed."""
    ns = sm.get_editor_property('nanite_settings')
    if not ns.get_editor_property('enabled'):
        return False
    try:
        if (ns.get_editor_property('fallback_target') == unreal.NaniteFallbackTarget.PERCENT_TRIANGLES
                and ns.get_editor_property('fallback_percent_triangles') >= 1.0):
            return False
        ns.set_editor_property('fallback_target', unreal.NaniteFallbackTarget.PERCENT_TRIANGLES)
        ns.set_editor_property('fallback_percent_triangles', 1.0)
    except Exception:                          # older UE5 without fallback_target
        try:
            if ns.get_editor_property('keep_percent_triangles') >= 1.0:
                return False
            ns.set_editor_property('keep_percent_triangles', 1.0)
        except Exception as e:
            unreal.log_warning(f'add_collision: could not raise the Nanite fallback of {sm.get_name()}: {e}')
            return False
    ses.set_nanite_settings(sm, ns, apply_changes=True)
    return True


def ground_below(world, loc):
    """Height of the first blocking surface below loc (cm), or None."""
    try:
        hit = unreal.SystemLibrary.line_trace_single(
            world, loc + unreal.Vector(0, 0, 500), loc - unreal.Vector(0, 0, 100000),
            unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
        if hit is None:
            return None
        t = hit.to_tuple()
        return t[4].z if t[0] else None        # (blocking_hit, initial_overlap, time, distance, location, ...)
    except Exception:
        return None


def main():
    if unreal is None:
        raise RuntimeError('Run add_collision.py inside Unreal Editor: Tools > Execute Python Script...')
    acts = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    ses = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    used = level_meshes(acts)
    if not used:
        raise RuntimeError(f'No meshes under {ROOT} in level {world.get_name()}: import the district GLB first.')

    complex_flag = unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE
    blocking, skipped, refallback, no_body = 0, 0, [], []
    with unreal.ScopedSlowTask(len(used), 'Adding collision') as task:     # no undo: rebuilt meshes are too big to record
        task.make_dialog(True)
        for path, (sm, comps) in sorted(used.items()):
            if task.should_cancel():
                break
            name = sm.get_name()
            task.enter_progress_frame(1, name)
            solid = not name.startswith(NO_COLLISION)
            for comp in comps:
                comp.modify()
                try:
                    comp.set_editor_property('use_default_collision', False)
                except Exception:
                    pass
                if solid:
                    comp.set_collision_profile_name('BlockAll')
                    comp.set_collision_enabled(unreal.CollisionEnabled.QUERY_AND_PHYSICS)
                else:
                    comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            if not solid:
                skipped += 1
                continue
            if name.startswith(FULL_FALLBACK) and full_fallback(ses, sm):
                refallback.append(name)
            bs = sm.get_editor_property('body_setup')
            if bs is None:
                no_body.append(name)
                continue
            bs.set_editor_property('collision_trace_flag', complex_flag)
            # Removing the (absent) simple shapes rebuilds the physics meshes and refreshes components using the mesh.
            ses.remove_collisions_with_notification(sm, True)
            blocking += 1

    unreal.log(f'add_collision: {blocking} meshes now collide per triangle, {skipped} without collision {list(NO_COLLISION)}, '
               f'full Nanite fallback rebuilt for {len(refallback)} {refallback}.')
    if no_body:
        unreal.log_warning(f'add_collision: no BodySetup, left without collision: {no_body[:10]}')

    for ps in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.PlayerStart):
        loc = ps.get_actor_location()
        z = ground_below(world, loc)
        if z is None:
            unreal.log_warning(f'add_collision: no surface found below {ps.get_actor_label()} at {loc} in the editor world. '
                               'If you still fall in Play, move the PlayerStart over the district.')
        else:
            unreal.log(f'add_collision: {ps.get_actor_label()} stands {(loc.z - z) / 100:.2f} m above the surface below it.')
    unreal.log('add_collision: done. Use File > Save All to keep it.')


if __name__ == '__main__':
    main()
