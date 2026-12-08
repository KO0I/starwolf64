#!/usr/bin/env python3
"""Compile selectable crew rigs, cockpit heads, portraits and duplicate hue variants."""
import argparse
import copy
import hashlib
import io
import json
import math
from pathlib import Path
import struct
from types import SimpleNamespace
import zipfile

import numpy as np
from PIL import Image
from build_wolfen import ROOT, crc64
from crew_portraits import decode_rgba16, encode_rgba16
from site_character_gfx import GLB, Compiler
from site_character_kami import append_accessor
from site_character_bodies import orthogonal, euler
from pose_portraits import bounds, render

PILOTS = ('wolf', 'panther', 'krystal', 'kami', 'leon', 'andrew', 'pigma')
BODY = {n: f'assets/extended_portraits/renders/{n}_body.glb' for n in PILOTS[:4]}
BODY.update(leon='assets/characters/chameleon-pilot/body.glb', andrew='assets/characters/andrew/andrew.glb',
            pigma='assets/characters/pigma-eyes/title-body.glb')
# Stock Falco stands 483.3 title units tall; Leon should stand just below him.
BODY_HEIGHT = {name: 460 if name == 'leon' else 400 for name in PILOTS}
HEAD = {n: f'assets/extended_portraits/renders/{n}_head.glb' for n in PILOTS[:4]}
HEAD.update(leon='assets/characters/chameleon-pilot/head.glb', andrew='assets/characters/andrew/head.glb',
            pigma='assets/characters/pigma-eyes/head.glb')
# Normal encounter radio frames selected by Radio_Draw in fox_radio.c.
STAR_WOLF_PORTRAITS = {
    'pigma': ('D_STAR_WOLF_F003C80', 'D_STAR_WOLF_F004BA0'),
    'leon': ('D_STAR_WOLF_F007900', 'D_STAR_WOLF_F008820'),
    'andrew': ('D_STAR_WOLF_F000000', 'D_STAR_WOLF_F000F20'),
}
FACE_LAYERS = {
    'andrew': {'Eye socket': 1, 'Eye ivory': 2, 'Pupil': 3},
    'pigma': {**{f'Pigma_goggle_frame_{side}': 1 for side in (-1, 1)},
              **{f'Pigma_yellow_eye_{side}': 2 for side in (-1, 1)},
              **{f'Pigma_eyelid_{side}': 3 for side in (-1, 1)}, 'Pigma_goggle_bridge': 3},
}


def hue_pixels(pixels, amount):
    image = Image.fromarray(np.asarray(pixels, dtype=np.uint8), 'RGBA')
    hsv = np.array(image.convert('RGB').convert('HSV'))
    hsv[:, :, 0] = (hsv[:, :, 0].astype(int)+round(amount*256)) % 256
    shifted = np.array(Image.fromarray(hsv, 'HSV').convert('RGB'))
    return np.dstack([shifted, np.asarray(image)[:, :, 3]])


def prepare(g):
    for mesh in g.doc['meshes']:
        for part in mesh['primitives']:
            if 'TEXCOORD_0' not in part['attributes']:
                material = g.doc['materials'][part['material']]
                if 'baseColorTexture' in material.get('pbrMetallicRoughness', {}):
                    raise ValueError('Textured roster mesh is missing UV coordinates')
                count = g.doc['accessors'][part['attributes']['POSITION']]['count']
                part['attributes']['TEXCOORD_0'] = append_accessor(g, np.zeros((count, 2)), 'VEC2')
    return g


def prepare_face_layers(g, pilot):
    layers = FACE_LAYERS.get(pilot)
    if layers is None:
        return
    for material in g.doc['materials']:
        extras = material.setdefault('extras', {})
        extras['runtime_vertex_precision'] = 8
        layer = layers.get(material.get('name'))
        if layer is not None:
            extras.update(runtime_depth_decal=True, roster_face_layer=layer)
            if pilot == 'andrew':
                extras['ambient'] = 1.0
    for mesh in g.doc['meshes']:
        mesh['primitives'].sort(key=lambda part: g.doc['materials'][part['material']].get(
            'extras', {}).get('roster_face_layer', 0))


def ordered_meshes(g, meshes):
    # Draw the skull before its decals, then sockets, eyes and pupils in that order.
    def layer(entry):
        node = g.doc['nodes'][entry[0]]
        return min(g.doc['materials'][part['material']].get('extras', {}).get('roster_face_layer', 0)
                   for part in g.doc['meshes'][node['mesh']]['primitives'])
    return sorted(meshes, key=layer)


def recolor(source, variant):
    g = copy.deepcopy(source)
    if not variant:
        return g
    for image in g.doc.get('images', []):
        view = g.doc['bufferViews'][image['bufferView']]
        start = view.get('byteOffset', 0)
        pixels = Image.open(io.BytesIO(g.binary[start:start+view['byteLength']])).convert('RGBA')
        buffer = io.BytesIO()
        Image.fromarray(hue_pixels(np.asarray(pixels), variant/4)).save(buffer, format='PNG')
        g.binary += b'\0'*(-len(g.binary)%4)
        image['bufferView'] = len(g.doc['bufferViews'])
        g.doc['bufferViews'].append({'buffer': 0, 'byteOffset': len(g.binary), 'byteLength': len(buffer.getvalue())})
        g.binary += buffer.getvalue()
    import colorsys
    for material in g.doc.get('materials', []):
        pbr = material.get('pbrMetallicRoughness', {})
        if 'baseColorTexture' not in pbr:
            rgba = pbr.get('baseColorFactor', [1, 1, 1, 1])
            h, s, v = colorsys.rgb_to_hsv(*rgba[:3])
            pbr['baseColorFactor'] = [*colorsys.hsv_to_rgb((h+variant/4)%1, s, v), rgba[3]]
    g.doc['buffers'][0]['byteLength'] = len(g.binary)
    return g


def clip(g, kind):
    animations = g.doc.get('animations', [])
    if kind == 'run':
        return next((a for a in animations if a['name'] in ('Run', 'aFoxRunningAnim', 'aFalcoRunningAnim', 'aSlippyRunningAnim')), None)
    if kind == 'talk':
        return next((a for a in animations if a['name'] == 'Talk'), None)
    return next((a for a in animations if a['name'] in ('Idle', 'aFoxAnim', 'aFalcoAnim', 'aSlippyAnim')), None)


def sample(g, animation, time):
    if animation is None:
        return
    for channel in animation['channels']:
        sampler = animation['samplers'][channel['sampler']]
        times = g.accessor(sampler['input']).ravel()
        values = g.accessor(sampler['output'])
        if sampler.get('interpolation') == 'STEP':
            value = values[max(0, np.searchsorted(times, time, side='right')-1)].astype(float)
        else:
            value = np.array([np.interp(time, times, values[:, k]) for k in range(values.shape[1])])
        node = g.doc['nodes'][channel['target']['node']]
        key = channel['target']['path']
        if key == 'rotation':
            value /= np.linalg.norm(value)
        if 'matrix' in node:
            matrix = np.asarray(node.pop('matrix')).reshape(4, 4).T
            node['translation'] = matrix[:3, 3].tolist()
            node['scale'] = np.linalg.norm(matrix[:3, :3], axis=0).tolist()
        node[key] = value.tolist()


def rig_data(g, height):
    parents = {c: i for i, n in enumerate(g.doc['nodes']) for c in n.get('children', [])}
    bones = {i for i, n in enumerate(g.doc['nodes']) if n.get('name', '').startswith('limb_')}
    bones.update(c['target']['node'] for a in g.doc.get('animations', []) for c in a['channels'])
    root = next(i for i, n in enumerate(g.doc['nodes']) if n.get('name') == 'limb_00')
    def under_root(i):
        while i != root and i in parents:
            i = parents[i]
        return i == root
    bones = sorted(i for i in bones if under_root(i))
    bones.remove(root)
    bones.insert(0, root)
    assert len(bones) < 49
    def owner(i, include=True):
        if not include:
            i = parents.get(i)
        while i is not None and i not in bones:
            i = parents.get(i)
        return i
    # Fit the whole character in title game units, keeping the feet at zero.
    low, high = bounds(g)
    scale = height/(high[1]-low[1])
    fit = np.diag([scale, scale, scale, 1.])
    # A long asymmetric tail must not move the body away from its selected slot.
    raw_world = g.world_matrices()
    feet = []
    for i, node in enumerate(g.doc['nodes']):
        if 'mesh' not in node:
            continue
        for part in g.doc['meshes'][node['mesh']]['primitives']:
            xyz, _ = g.primitive(i, part)
            xyz = (np.c_[xyz, np.ones(len(xyz))]@raw_world[i].T)[:, :3]
            feet.extend(xyz[xyz[:, 1] < low[1]+(high[1]-low[1])*.15])
    feet = np.asarray(feet)
    center_x = (feet[:, 0].min()+feet[:, 0].max())/2
    fit[:3, 3] = [-center_x*scale, -low[1]*scale, 0]
    world = {i: fit@m for i, m in g.world_matrices().items()}
    rest = {}
    for i in bones:
        m = np.eye(4)
        m[:3, :3] = orthogonal(world[i][:3, :3])
        m[:3, 3] = world[i][:3, 3]
        rest[i] = m
    return bones, owner, rest, world, fit


def native_animation(g, bones, owner, fit, kind, header):
    animation = clip(g, kind) or clip(g, 'idle')
    duration = (max(float(g.accessor(s['input'])[-1, 0]) for s in animation['samplers']) if animation else 0)
    count = max(1, min(180, round(duration*30)))
    original = copy.deepcopy(g.doc['nodes'])
    frames = []
    for t in np.linspace(0, duration, count, endpoint=False):
        g.doc['nodes'] = copy.deepcopy(original)
        sample(g, animation, t)
        world = {i: fit@m for i, m in g.world_matrices().items()}
        frame = [world[bones[0]][:3, 3]]
        for i in bones:
            parent = owner(i, False)
            rot = orthogonal(world[i][:3, :3])
            if parent is not None:
                rot = orthogonal(world[parent][:3, :3]).T@rot
            frame.append(np.asarray(euler(rot))*65536/math.tau)
        frames.append(frame)
    g.doc['nodes'] = original
    samples, keys = [], []
    values = np.rint(frames).astype(np.int64) & 65535
    for joint in range(len(bones)+1):
        key = []
        for axis in range(3):
            v = values[:, joint, axis].tolist()
            if len(set(v)) == 1:
                v = v[:1]
            key += [len(v), len(samples)]
            samples.extend(v)
        keys.append(key)
    assert len(samples) <= 65535
    return (header+struct.pack('<hhI', count, len(bones), len(keys))+
            b''.join(struct.pack('<6H', *k) for k in keys)+struct.pack('<I', len(samples))+
            struct.pack('<'+'H'*len(samples), *samples))


def compile_body(builder, g, prefix, variant, height):
    bones, owner, rest, world, fit = rig_data(g, height)
    compiler = Compiler(builder, 'ast_title', prefix)
    groups = {i: [] for i in bones}
    for i, node in enumerate(g.doc['nodes']):
        if 'mesh' in node and owner(i) is not None:
            parent = owner(i)
            groups[parent].append((i, np.linalg.inv(rest[parent])@world[i]))
    children = {i: [] for i in bones}
    for i in bones:
        parent = owner(i, False)
        if parent is not None:
            children[parent].append(i)
    sibling = {a: b for cs in children.values() for a, b in zip(cs, cs[1:])}
    draw_order = []
    def visit(i):
        if groups[i]:
            draw_order.append(i)
        for child in children[i]:
            visit(child)
    visit(bones[0])
    graphics, triangles = {}, 0
    for i in draw_order:
        path = f'{prefix}/geometry/{i}'
        _, _, n = compiler.emit(g, ordered_meshes(g, groups[i]), path,
                                setup=i == draw_order[0], finish=i == draw_order[-1])
        graphics[i] = path
        triangles += n
    paths = {i: f'{prefix}/limbs/{i}' for i in bones}
    limb_header = builder.base.read('ast_title/ast_title_seg6_limb_00000')[:64] if 'ast_title/ast_title_seg6_limb_00000' in builder.base.namelist() else None
    source_skel = builder.base.read('ast_title/aFoxSkel')
    if limb_header is None:
        by_hash = {crc64(n): n for n in builder.base.namelist()}
        limb_header = builder.base.read(by_hash[struct.unpack_from('<Q', source_skel, 68)[0]])[:64]
    for i in bones:
        parent = owner(i, False)
        local = rest[i] if parent is None else np.linalg.inv(rest[parent])@rest[i]
        angles = [round(v*65536/math.tau) for v in euler(local[:3, :3])]
        angles = [((v+32768)%65536)-32768 for v in angles]
        builder.resources[paths[i]] = limb_header+struct.pack('<Q3f3hQQ', crc64(graphics[i]) if i in graphics else 0,
            *local[:3, 3], *angles, crc64(paths[sibling[i]]) if i in sibling else 0,
            crc64(paths[children[i][0]]) if children[i] else 0)
    builder.resources[prefix+'/skeleton'] = source_skel[:64]+struct.pack('<I', len(bones))+b''.join(struct.pack('<Q', crc64(paths[i])) for i in bones)
    anim_header = builder.base.read('ast_title/aFoxAnim')[:64]
    if variant == 0:
        for kind in ('idle', 'run'):
            builder.resources[prefix.rsplit('/', 1)[0]+'/'+kind] = native_animation(g, bones, owner, fit, kind, anim_header)
    return {'limbs': len(bones), 'triangles': triangles, 'height': height}


def star_wolf_portrait(base, pilot, variant, opening):
    resource = base.read('ast_star_wolf/' + STAR_WOLF_PORTRAITS[pilot][opening])
    if variant == 0:
        return resource
    face = decode_rgba16(resource[80:], 44, 44)
    tinted = Image.fromarray(hue_pixels(face, variant / 4), 'RGBA')
    return resource[:80] + encode_rgba16(tinted)


def portrait(builder, g, opening):
    posed = copy.deepcopy(g)
    sample(posed, clip(posed, 'talk'), .32 if opening else 0)
    low, high = bounds(posed)
    center, half = (low+high)/2, (high-low)/2
    half[:2] *= 1.12
    rgba = np.asarray(render(posed, size=(44, 44), reference=(center-half, center+half)))
    rgb = rgba[:, :, :3].astype(np.uint16)
    data = (((rgb[:, :, 0] >> 3) << 11) | ((rgb[:, :, 1] >> 3) << 6) | ((rgb[:, :, 2] >> 3) << 1) | (rgba[:, :, 3] > 0)).astype('>u2').tobytes()
    header = builder.base.read('ast_common/D_101AF98')[:64]
    return header+struct.pack('<4I', 2, 44, 44, len(data))+data


def build(base):
    resources = {}
    def gfx(path, stream):
        marker = [(0x33000000, 0xBEEFBEEF), (crc64(path) >> 32, crc64(path) & 0xffffffff)]
        resources[path] = base.read('ast_arwing/aAwBodyDL')[:64]+b'\x02'+b'\xff'*7+b''.join(struct.pack('<II', *c) for c in marker+stream)
    builder = SimpleNamespace(base=base, resources=resources, segments={'ast_title': bytearray()}, gfx=gfx)
    report = {}
    for name in PILOTS:
        body = prepare(GLB((ROOT/BODY[name]).read_bytes()))
        head = prepare(GLB((ROOT/HEAD[name]).read_bytes()))
        prepare_face_layers(body, name)
        prepare_face_layers(head, name)
        if name == 'leon':
            for g in (body, head):
                for material in g.doc['materials']:
                    material.setdefault('extras', {})['runtime_vertex_precision'] = 8
                for mesh in g.doc['meshes']:
                    for part in mesh['primitives']:
                        tag = part.get('extras', {}).get('part', '')
                        if any(label in tag for label in ('eye_socket', 'yellow_eye', 'slit_pupil', 'nostril', 'heavy_lid')):
                            material = copy.deepcopy(g.doc['materials'][part['material']])
                            material['name'] += '_face_decal'
                            material.setdefault('extras', {})['runtime_depth_decal'] = True
                            material['extras']['ambient'] = 1.0
                            part['material'] = len(g.doc['materials'])
                            g.doc['materials'].append(material)
        for variant in range(4):
            prefix = f'roster/{name}/v{variant}'
            rig = compile_body(builder, recolor(body, variant), prefix, variant, BODY_HEIGHT[name])
            compiler = Compiler(builder, 'ast_title', prefix+'/pilot')
            h = recolor(head, variant)
            low, high = bounds(h)
            scale = min(580/(high[0]-low[0]), 620/(high[1]-low[1]), 580/(high[2]-low[2]))
            fit = np.diag([scale]*3+[1.])
            fit[:3, 3] = -((low+high)/2)*scale+np.array([0, -70, 0])
            meshes = [(i, fit@matrix) for i, matrix in h.world_matrices().items() if 'mesh' in h.doc['nodes'][i]]
            _, _, count = compiler.emit(h, ordered_meshes(h, meshes), prefix+'/head')
            for opened in (False, True):
                path = prefix + ('/portrait-open' if opened else '/portrait')
                if name in STAR_WOLF_PORTRAITS:
                    resources[path] = star_wolf_portrait(base, name, variant, opened)
                else:
                    resources[path] = portrait(builder, h, opened)
            report[f'{name}/v{variant}'] = {**rig, 'head_triangles': count, 'hue_degrees': variant*90,
                'source_sha256': hashlib.sha256((ROOT/BODY[name]).read_bytes()).hexdigest(),
                'head_source_sha256': hashlib.sha256((ROOT/HEAD[name]).read_bytes()).hexdigest()}
        print('Compiled roster pilot:', name, flush=True)
    resources['roster/manifest.json'] = json.dumps(report, sort_keys=True, indent=2).encode()
    return resources, report


def verify(resources):
    by_hash = {crc64(name): name for name in resources}
    report = json.loads(resources['roster/manifest.json'])
    for pilot in PILOTS:
        portraits = []
        for variant in range(4):
            prefix = f'roster/{pilot}/v{variant}'
            record = report[f'{pilot}/v{variant}']
            assert record.get('source_sha256') == hashlib.sha256((ROOT/BODY[pilot]).read_bytes()).hexdigest(), f'{pilot}: stale body assets; rebuild the roster archive'
            assert record.get('head_source_sha256') == hashlib.sha256((ROOT/HEAD[pilot]).read_bytes()).hexdigest(), f'{pilot}: stale head assets; rebuild the roster archive'
            skeleton = resources[prefix+'/skeleton']
            limbs = struct.unpack_from('<I', skeleton, 64)[0]
            assert limbs == report[f'{pilot}/v{variant}']['limbs'] and limbs < 49
            for j in range(limbs):
                name = by_hash[struct.unpack_from('<Q', skeleton, 68+j*8)[0]]
                limb = resources[name]
                for offset in (64, 90, 98):
                    pointer = struct.unpack_from('<Q', limb, offset)[0]
                    if pointer:
                        assert pointer in by_hash, (name, offset, pointer)
            for kind in ('idle', 'run'):
                data = resources[f'roster/{pilot}/{kind}']
                frames, count, joints = struct.unpack_from('<hhI', data, 64)
                assert count == limbs and joints == count+1 and frames > 0
                sample_count = struct.unpack_from('<I', data, 72+joints*12)[0]
                for j in range(joints):
                    key = struct.unpack_from('<6H', data, 72+j*12)
                    assert all(0 < key[a] <= frames and key[a+1]+key[a] <= sample_count for a in (0,2,4))
            portraits.append(hashlib.sha256(resources[prefix+'/portrait']).hexdigest())
            assert prefix+'/head' in resources
        assert len(set(portraits)) == 4, f'{pilot}: duplicate hue portraits'
    # Every native display-list texture/vertex hash resolves inside this archive.
    for name, data in resources.items():
        if not name.startswith('roster/') or len(data) < 88 or data[4:8] != b'TLDO':
            continue
        cursor = 88
        while cursor+8 <= len(data):
            command, argument = struct.unpack_from('<II', data, cursor)
            cursor += 8
            if command >> 24 in (0x20, 0x31, 0x32):
                hi, lo = struct.unpack_from('<II', data, cursor)
                cursor += 8
                assert hi << 32 | lo in by_hash, name
    return {'pilots': len(PILOTS), 'hue_variants': len(report), 'resources': len(resources)}


def install(builder):
    resources, report = build(builder.base)
    verify(resources)
    builder.resources.update(resources)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--base', type=Path, default=ROOT/'sf64.o2r')
    parser.add_argument('--output', type=Path, default=ROOT/'build/roster/roster.o2r')
    args = parser.parse_args()
    if args.check:
        with zipfile.ZipFile(args.output) as archive:
            resources = {name: archive.read(name) for name in archive.namelist()}
        print('PASS:', verify(resources))
        return
    with zipfile.ZipFile(args.base) as base:
        resources, report = build(base)
    verify(resources)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, raw in sorted(resources.items()):
            archive.writestr(name, raw)
    print(f'Built {len(report)} crew variants and {len(resources)} resources: {args.output}')


if __name__ == '__main__':
    main()
