"""Minimal mesh accumulator + GLB writer. Model space: x east, y north, z up (metres); written as glTF Y-up."""
import json, os, struct, numpy as np
import district
from district import texture
def lin(h):
    c = np.array([int(h[i:i+2], 16)/255 for i in (1, 3, 5)]); return [round(float(v), 5) for v in np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)]
class Scene:
    def __init__(s): s.nodes = {}; s.extras = {}; s.inst = {}       # inst[node] = (xyz (n,3), yaw rad (n,), scale (n,3)) -> EXT_mesh_gpu_instancing
    def add(s, node, mat, P, UV, tri=None, col=None, nrm=None):
        """P (n,3), UV (n,2); tri None -> quads of 4 consecutive verts"""
        g = s.nodes.setdefault(node, {}).setdefault(mat, dict(P=[], UV=[], T=[], C=[], N=[], n=0))
        P = np.asarray(P, float).reshape(-1, 3); UV = np.asarray(UV, float).reshape(-1, 2)
        if tri is None: q = np.arange(0, len(P), 4)[:, None]; tri = (q+np.array([[0, 1, 2, 0, 2, 3]])).reshape(-1, 3)
        g['P'].append(P); g['UV'].append(UV); g['T'].append(np.asarray(tri).reshape(-1, 3)+g['n']); g['n'] += len(P)
        if nrm is not None: g['N'].append(np.asarray(nrm, float).reshape(-1, 3))
        if col is not None: g['C'].append(np.asarray(col, float).reshape(-1, 3))
    def write(s, path):
        """material key = (texture|None, '#hex'[, roughness[, flag]]); flag: ds = double sided, mask / blend = alpha (uses .png), metal"""
        J = dict(asset=dict(version='2.0', generator=district.opt('GENERATOR', '3d-places'), copyright='Geometry derived from OpenStreetMap data (ODbL)'), scene=0, scenes=[dict(nodes=[])],
                 nodes=[], meshes=[], materials=[], textures=[], images=[], samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)],
                 accessors=[], bufferViews=[], buffers=[])
        B = bytearray(); mats = {}; tex = {}; stats = [0, 0]
        def view(b, target=None):
            while len(B) % 4: B.append(0)
            v = dict(buffer=0, byteOffset=len(B), byteLength=len(b)); B.extend(b)
            if target: v['target'] = target
            J['bufferViews'].append(v); return len(J['bufferViews'])-1
        def acc(a, typ, ct, target, mm=False):
            d = dict(bufferView=view(a.tobytes(), target), componentType=ct, count=len(a) if typ != 'SCALAR' else a.size, type=typ)
            if mm: d['min'] = a.min(0).tolist(); d['max'] = a.max(0).tolist()
            J['accessors'].append(d); return len(J['accessors'])-1
        def T(fn):
            if fn not in tex:
                e = 'png' if texture(fn, 'png') else 'jpg'; J['images'].append(dict(name=fn, mimeType='image/png' if e == 'png' else 'image/jpeg', bufferView=view(open(texture(fn, e), 'rb').read())))
                J['textures'].append(dict(source=len(J['images'])-1, sampler=0, name=fn)); tex[fn] = len(J['textures'])-1
            return tex[fn]
        def M(k):
            if k not in mats:
                t, c = k[0], k[1]; pbr = dict(baseColorFactor=lin(c)+[1], metallicFactor=0, roughnessFactor=k[2] if len(k) > 2 and k[2] else .9)
                m = dict(name='_'.join(str(x) for x in k if x), pbrMetallicRoughness=pbr)
                if t:
                    pbr['baseColorTexture'] = dict(index=T(t))
                    if texture(t+'_n', 'jpg'): m['normalTexture'] = dict(index=T(t+'_n'))
                    if texture(t+'_mr', 'jpg'): pbr['metallicRoughnessTexture'] = dict(index=T(t+'_mr')); pbr['roughnessFactor'] = 1
                if len(k) > 3:
                    if k[3] == 'metal': pbr['metallicFactor'] = .85
                    else: m['doubleSided'] = True
                    if k[3] == 'mask': m['alphaMode'] = 'MASK'; m['alphaCutoff'] = .4
                    if k[3] == 'blend': m['alphaMode'] = 'BLEND'
                J['materials'].append(m); mats[k] = len(J['materials'])-1
            return mats[k]
        for name, groups in s.nodes.items():
            prims = []
            for mk, g in groups.items():
                P = np.vstack(g['P']); UV = np.vstack(g['UV']); Tr = np.vstack(g['T'])
                P = P[:, [0, 2, 1]]*[1, 1, -1]
                fn = np.cross(P[Tr[:, 1]]-P[Tr[:, 0]], P[Tr[:, 2]]-P[Tr[:, 0]]); l = np.linalg.norm(fn, axis=1); ok = l > 1e-7; Tr = Tr[ok]; fn = fn[ok]
                N = np.zeros_like(P)
                for i in range(3): np.add.at(N, Tr[:, i], fn)
                N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9); N[np.abs(N).sum(1) < .5] = [0, 1, 0]
                if g['N']: N = np.vstack(g['N'])[:, [0, 2, 1]]*[1, 1, -1]        # explicit normals (foliage)
                at = dict(POSITION=acc(P.astype('f4'), 'VEC3', 5126, 34962, True), NORMAL=acc(N.astype('f4'), 'VEC3', 5126, 34962), TEXCOORD_0=acc(UV.astype('f4'), 'VEC2', 5126, 34962))
                if g['C']: at['COLOR_0'] = acc(np.hstack([np.vstack(g['C']), np.ones((len(P), 1))]).astype('f4'), 'VEC4', 5126, 34962)
                prims.append(dict(attributes=at, indices=acc(Tr.astype('u4').reshape(-1), 'SCALAR', 5125, 34963), material=M(mk))); stats[0] += len(Tr); stats[1] += 1
            J['meshes'].append(dict(name=name, primitives=prims)); n = dict(name=name, mesh=len(J['meshes'])-1)
            if name in s.extras: n['extras'] = s.extras[name]
            if name in s.inst:
                X, yaw, sc = [np.asarray(v, float) for v in s.inst[name]]; q = np.column_stack([0*yaw, np.sin(yaw/2), 0*yaw, np.cos(yaw/2)]); J['extensionsUsed'] = ['EXT_mesh_gpu_instancing']; stats[0] += (len(X)-1)*sum(len(v) for g in groups.values() for v in g['T'])
                n['extensions'] = dict(EXT_mesh_gpu_instancing=dict(attributes=dict(TRANSLATION=acc((X[:, [0, 2, 1]]*[1, 1, -1]).astype('f4'), 'VEC3', 5126, None, True), ROTATION=acc(q.astype('f4'), 'VEC4', 5126, None), SCALE=acc(sc[:, [0, 2, 1]].astype('f4'), 'VEC3', 5126, None))))
            J['nodes'].append(n); J['scenes'][0]['nodes'].append(len(J['nodes'])-1)
        J['buffers'] = [dict(byteLength=len(B))]; j = json.dumps(J, ensure_ascii=False).encode(); j += b' '*(-len(j) % 4); B.extend(b'\0'*(-len(B) % 4))
        with open(path, 'wb') as f: f.write(struct.pack('<III', 0x46546C67, 2, 28+len(j)+len(B))+struct.pack('<II', len(j), 0x4E4F534A)+j+struct.pack('<II', len(B), 0x004E4942)+B)
        print(f'{path}: {os.path.getsize(path)/1e6:.1f} MB, {stats[0]:,} tris, {stats[1]} primitives, {len(mats)} materials, {len(s.nodes)} nodes')
