"""blender -b -P engine/render.py -- [-d DISTRICT] [--save] [--samples N] [--res WxH] [--exposure E] [--out DIR] view [view ...]
Views: names in config.VIEWS, the automatic ones (aerial_s/e/n/w, top), or sv:lat,lon,heading,pitch,fov[,name] (same numbers as a Street View URL -> directly comparable)."""
import bpy, sys, math, os, json
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import district; from district import DIR, GLB, BLEND; from projection import to_xy, overview; a = sys.argv[sys.argv.index('--')+1:]
def opt(n, d):
    if n in a: i = a.index(n); v = a[i+1]; del a[i:i+2]; return v
    return d
save = '--save' in a; a = [x for x in a if x != '--save']; samples = int(opt('--samples', 48)); W, Hh = map(int, opt('--res', '1525x784').split('x')); expo = float(opt('--exposure', .15)); out = opt('--out', f'{DIR}/out/renders')
# x,y = local metres; z = above ground; aerial views use (x,y,z,heading,pitch,fov)
VIEWS = {**overview(), **district.opt('VIEWS', {})}
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=GLB); sc = bpy.context.scene
for m in bpy.data.materials:                        # glTF COLOR_0 is a multiplier; the importer leaves it unused
    if m.use_nodes and m.name.startswith(('grass', 'soil')):
        nt = m.node_tree; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'); l = b.inputs['Base Color'].links
        if l: src = l[0].from_socket; v = nt.nodes.new('ShaderNodeVertexColor'); x = nt.nodes.new('ShaderNodeMix'); x.data_type = 'RGBA'; x.blend_type = 'MULTIPLY'; x.inputs[0].default_value = 1; nt.links.new(src, x.inputs[6]); nt.links.new(v.outputs[0], x.inputs[7]); nt.links.new(x.outputs[2], b.inputs['Base Color'])
def hgt(x, y):
    z = 800                                         # first ground/bridge surface below, ignoring trees, lamps and roofs
    for _ in range(40):
        hit, p, _n, _i, ob, _m = sc.ray_cast(dg, Vector((x, y, z)), Vector((0, 0, -1)))
        if not hit: return 0
        if ob.name.startswith(('ground', 'bridge')): return p.z
        z = p.z-.01
    return p.z
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; nt = w.node_tree; sky = nt.nodes.new('ShaderNodeTexSky')
for t in ('MULTIPLE_SCATTERING', 'NISHITA', 'HOSEK_WILKIE'):
    try: sky.sky_type = t; break
    except TypeError: pass
for k, v in dict(sun_disc=False, sun_elevation=math.radians(38), sun_rotation=math.radians(200), altitude=170, air_density=1.1, dust_density=1.5, aerosol_density=1.2).items():
    if hasattr(sky, k): setattr(sky, k, v)
bg = next(n for n in nt.nodes if n.type == 'BACKGROUND') if any(n.type == 'BACKGROUND' for n in nt.nodes) else nt.nodes.new('ShaderNodeBackground'); o_ = next((n for n in nt.nodes if n.type == 'OUTPUT_WORLD'), None) or nt.nodes.new('ShaderNodeOutputWorld')
hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = .72; nt.links.new(sky.outputs[0], hs.inputs['Color']); nt.links.new(hs.outputs[0], bg.inputs[0]); nt.links.new(bg.outputs[0], o_.inputs[0]); bg.inputs[1].default_value = .13
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sun.data.energy = 3.3; sun.data.angle = math.radians(.6); sun.data.color = (1, .95, .87); sun.rotation_euler = (math.radians(52), 0, math.radians(-20)); sc.collection.objects.link(sun)
bpy.ops.mesh.primitive_plane_add(size=30000, location=(0, 0, min((o.matrix_world @ Vector(c)).z for o in sc.objects if o.type == 'MESH' for c in o.bound_box)+.5)); gp = bpy.context.object; gp.name = 'surround'
gm = bpy.data.materials.new('surround'); gm.use_nodes = True; next(n for n in gm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'].default_value = (.33, .34, .30, 1); gp.data.materials.append(gm)
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.sensor_fit = 'VERTICAL'; cam.data.clip_end = 5000; cam.data.clip_start = .1
sc.render.engine = 'CYCLES'; p = bpy.context.preferences.addons['cycles'].preferences
gpu = False
for t in ('OPTIX', 'CUDA', 'HIP', 'METAL', 'ONEAPI'):                 # first backend that really has a card; otherwise the CPU
    try: p.compute_device_type = t; p.get_devices(); gpu = any(d.type == t for d in p.devices)
    except Exception: continue
    if gpu: break
for d in p.devices: d.use = not gpu or d.type != 'CPU'
sc.cycles.device = 'GPU' if gpu else 'CPU'; sc.cycles.samples = samples; sc.cycles.use_denoising = True; sc.render.resolution_x, sc.render.resolution_y = W, Hh; sc.view_settings.view_transform = 'AgX'; sc.view_settings.exposure = expo; sc.render.use_persistent_data = True
try: sc.view_settings.look = 'AgX - Medium High Contrast'
except TypeError: pass
sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = 92; os.makedirs(out, exist_ok=True); dg = bpy.context.evaluated_depsgraph_get()
if save:
    cam.location = (-60, -900, 420); bpy.ops.file.pack_all(); bpy.ops.wm.save_as_mainfile(filepath=BLEND, compress=True)
for i, v in enumerate(a):
    if v.startswith('sv:'):
        q = v[3:].split(','); la, lo, h, pi, fov = map(float, q[:5]); name = q[5] if len(q) > 5 else f'sv{i}'; x, y = to_xy(la, lo); z = hgt(x, y)+2.6
    elif v.startswith('xyz:'): q = v[4:].split(','); x, y, z, h, pi, fov = map(float, q[:6]); name = q[6]      # local metres, z absolute
    elif v.startswith('xyr:'): q = v[4:].split(','); x, y, z, h, pi, fov = map(float, q[:6]); z += hgt(x, y); name = q[6]      # z above ground
    else: x, y, z, h, pi, fov = VIEWS[v]; name = v
    cam.location = (x, y, z); cam.rotation_euler = (math.radians(90+pi), 0, math.radians(-h)); cam.data.angle = math.radians(fov); sc.render.filepath = f'{out}/{name}.jpg'; bpy.ops.render.render(write_still=True); print('RENDERED', name)
