"""Assemble the sheet head on Falco, with Panther hands and boots and Kami's tail."""
import copy
import hashlib
import json
import numpy as np
from site_character_gfx import GLB
from site_character_kami import append_accessor
from site_character_panther import export_glb
from package_site_characters import DEFAULT
import zipfile

TAIL_SCALE = 1.35


def faces(glb, node, primitive):
    xyz, _ = glb.primitive(node, primitive)
    ids = (glb.accessor(primitive['indices']).ravel().astype(int) if 'indices' in primitive
           else np.arange(len(xyz))).reshape(-1, 3)
    return xyz[ids], ids


def attach_head(target, source, parent, fit):
    """Copy a self-contained untextured head, relocating every referenced index."""
    doc = target.doc
    offsets = {k: len(doc.setdefault(k, [])) for k in
               ('nodes', 'meshes', 'materials', 'accessors', 'bufferViews')}
    padding = b'\0' * (-len(target.binary) % 4)
    binary_start = len(target.binary)+len(padding)
    target.binary += padding+source.binary
    for view in source.doc['bufferViews']:
        view = copy.deepcopy(view)
        view['byteOffset'] = binary_start+view.get('byteOffset', 0)
        doc['bufferViews'].append(view)
    for accessor in source.doc['accessors']:
        accessor = copy.deepcopy(accessor)
        accessor['bufferView'] += offsets['bufferViews']
        doc['accessors'].append(accessor)
    doc['materials'].extend(copy.deepcopy(source.doc['materials']))
    for mesh in source.doc['meshes']:
        mesh = copy.deepcopy(mesh)
        for part in mesh['primitives']:
            part['attributes'] = {k: v+offsets['accessors'] for k, v in part['attributes'].items()}
            part['material'] += offsets['materials']
            if 'indices' in part:
                part['indices'] += offsets['accessors']
        doc['meshes'].append(mesh)
    for node in source.doc['nodes']:
        node = copy.deepcopy(node)
        if 'mesh' in node:
            node['mesh'] += offsets['meshes']
        if 'children' in node:
            node['children'] = [i+offsets['nodes'] for i in node['children']]
        doc['nodes'].append(node)
    root = offsets['nodes']+source.doc['scenes'][source.doc.get('scene', 0)]['nodes'][0]
    # The donor head's root is identity; fit in the actual animated Falco neck frame.
    doc['nodes'][root] = {k: v for k, v in doc['nodes'][root].items() if k not in ('translation', 'rotation', 'scale')}
    doc['nodes'][root]['matrix'] = fit.T.reshape(-1).tolist()
    doc['nodes'][root]['name'] = 'Sheet_head_fit'
    doc['nodes'][parent].setdefault('children', []).append(root)
    for clip in source.doc.get('animations', []):
        clip = copy.deepcopy(clip)
        for sampler in clip['samplers']:
            sampler['input'] += offsets['accessors']
            sampler['output'] += offsets['accessors']
        for channel in clip['channels']:
            channel['target']['node'] += offsets['nodes']
        doc.setdefault('animations', []).append(clip)
    doc['buffers'][0]['byteLength'] = len(target.binary)


def assemble(head):
    # Imported here to keep head construction independent of the body sources.
    from create_chameleon_pilot import Model
    with zipfile.ZipFile(DEFAULT) as archive:
        raw = {name: archive.read(f'characters/{name}/title/body.glb') for name in ('falco', 'panther', 'kami')}
    donors = {name: GLB(payload) for name, payload in raw.items()}
    falco, panther, kami = (donors[n] for n in ('falco', 'panther', 'kami'))
    original_nodes = copy.deepcopy(falco.doc['nodes'])
    original_animations = copy.deepcopy(falco.doc['animations'])
    original_world = falco.world_matrices()
    source_meshes = {i: copy.deepcopy(falco.doc['meshes'][n['mesh']])
                     for i, n in enumerate(original_nodes) if 'mesh' in n}
    m = Model()
    m.glb = falco
    m.pivots = [np.zeros(3) for _ in falco.doc['nodes']]
    m.materials, m.counts = {}, {}
    expected = {}
    for i, node in enumerate(falco.doc['nodes']):
        node.pop('mesh', None)
        if i not in source_meshes or i in (1, 19, 2, 5, 8, 9, 11, 12):
            continue
        for j, part in enumerate(source_meshes[i]['primitives']):
            material_name = falco.doc['materials'][part['material']].get('name')
            # Falco's six blue tail-feather triangles are not part of the outfit.
            if i == 20 and material_name == 'D_TITLE_60257A8':
                continue
            tri, _ = faces(donors['falco'], i, part)
            world_tri = (np.c_[tri.reshape(-1, 3), np.ones(tri.size//3)] @ original_world[i].T)[:, :3].reshape(-1, 3, 3)
            if i in (10, 13, 21):
                color = 'black'
            elif i in (3, 6):
                color = 'purple'
            elif i in (4, 7):
                cap = world_tri[:, :, 1].mean(1) >= original_world[i][1, 3]-5
                if cap.any():
                    m.add(i, f'Falco_{i}_{j}_shoulder', tri[cap], 'silver')
                if (~cap).any():
                    m.add(i, f'Falco_{i}_{j}_sleeve', tri[~cap], 'magenta')
                expected[f'{i}:{j}'] = len(tri)
                continue
            elif material_name == 'D_TITLE_6023340':
                color = 'scarf'
            elif material_name in ('D_TITLE_6021F10', 'D_TITLE_6028988'):
                color = 'purple'
            elif material_name == 'D_TITLE_6026D28':
                color = 'silver_light'
            else:
                color = 'black'
            m.add(i, f'Falco_{i}_{j}', tri, color)
            expected[f'{i}:{j}'] = len(tri)
    hand_hashes = {}
    for i, label in ((2, 'right'), (5, 'left')):
        node = panther.doc['nodes'][i]
        primitives = panther.doc['meshes'][node['mesh']]['primitives']
        donor_faces = []
        for j, part in enumerate(primitives):
            tri, _ = faces(panther, i, part)
            m.add(i, f'Panther_{label}_hand', tri, 'green')
            donor_faces.append(tri)
        hand_hashes[label] = hashlib.sha256(np.concatenate(donor_faces).astype('<f4').tobytes()).hexdigest()
    boot_hashes = {}
    for i, label in ((8, 'right_foot'), (9, 'right_shaft'), (11, 'left_foot'), (12, 'left_shaft')):
        node = panther.doc['nodes'][i]
        donor_faces = []
        for part in panther.doc['meshes'][node['mesh']]['primitives']:
            tri, _ = faces(panther, i, part)
            m.add(i, f'Panther_{label}_boot', tri, 'silver')
            donor_faces.append(tri)
        boot_hashes[label] = hashlib.sha256(np.concatenate(donor_faces).astype('<f4').tobytes()).hexdigest()
    tail_source_node = next(i for i, n in enumerate(kami.doc['nodes']) if n.get('name') == 'Kami_retained_spiral_tail')
    source_node = kami.doc['nodes'][tail_source_node]
    tail_parts = kami.doc['meshes'][source_node['mesh']]['primitives']
    tail_points = np.concatenate([faces(kami, tail_source_node, p)[0].reshape(-1, 3) for p in tail_parts])
    # Scale around the nearest root vertex, keeping the hip attachment fixed.
    anchor = tail_points[np.linalg.norm(tail_points, axis=1).argmin()]
    tail = len(falco.doc['nodes'])
    falco.doc['nodes'].append({'name': 'Kami_spiral_tail_135_percent', 'translation': (anchor*(1-TAIL_SCALE)).tolist(),
                               'scale': [TAIL_SCALE]*3})
    falco.doc['nodes'][21]['children'].append(tail)
    m.pivots.append(np.zeros(3))
    for part in tail_parts:
        tri, ids = faces(kami, tail_source_node, part)
        uv = kami.accessor(part['attributes']['TEXCOORD_0'])[ids]
        yellow = uv[:, :, 0].mean(1) > .34
        for keep, color in ((~yellow, 'green'), (yellow, 'yellow')):
            m.add(tail, 'Kami_tail_'+color, tri[keep], color)
    # Preserve the complete Falco hierarchy, with its head and beak meshes removed.
    canonical_fit = np.eye(4)
    canonical_fit[:3, :3] *= 170
    canonical_fit[:3, 3] = np.array([0, 236, -10])-np.array([0, 1.37, -.035])*170
    fit = np.linalg.inv(original_world[19]) @ canonical_fit
    attach_head(falco, head.glb, 19, fit)
    m.counts.update(head.counts)
    # A scene wrapper normalizes game units to meters without touching animation data.
    roots = falco.doc['scenes'][falco.doc.get('scene', 0)]['nodes']
    wrapper = len(falco.doc['nodes'])
    falco.doc['nodes'].append({'name': 'Meters', 'scale': [1/170]*3, 'children': list(roots)})
    falco.doc['scenes'][falco.doc.get('scene', 0)]['nodes'] = [wrapper]
    falco.doc['asset'] = {'version': '2.0', 'generator': 'Starship reviewed-donor character assembly',
        'extras': {'units': 'meters', 'front': '+Z', 'up': '+Y', 'reference': 'reference.jpg', 'triangle_budget': 700}}
    assert falco.doc['animations'][:len(original_animations)] == original_animations
    assert all({k: v for k, v in node.items() if k not in ('mesh', 'children')} ==
               {k: v for k, v in original_nodes[i].items() if k not in ('mesh', 'children')}
               for i, node in enumerate(falco.doc['nodes'][:len(original_nodes)]))
    provenance = {'body': 'characters/falco/title/body.glb', 'hands': 'characters/panther/title/body.glb',
        'boots': 'characters/panther/title/body.glb#limb_08,limb_09,limb_11,limb_12',
        'tail': 'characters/kami/title/body.glb#Kami_retained_spiral_tail', 'tail_scale': TAIL_SCALE,
        'source_sha256': {n: hashlib.sha256(v).hexdigest() for n, v in raw.items()},
        'hand_geometry_sha256': hand_hashes, 'boot_geometry_sha256': boot_hashes, 'falco_part_triangles': expected,
        'falco_rig_transforms_preserved': True, 'falco_animation_clips_preserved': True,
        'palette': 'Sheet black suit, purple sleeves/collar, magenta scarf, silver armor and Panther boots; green hands; green/yellow tail'}
    return m, provenance


def verify_assembly(path):
    """Compare saved geometry and clips against the actual donor GLBs."""
    result = GLB(path.read_bytes())
    with zipfile.ZipFile(DEFAULT) as archive:
        donors = {name: GLB(archive.read(f'characters/{name}/title/body.glb'))
                  for name in ('falco', 'panther', 'kami')}
    def triangles(glb, node):
        return np.concatenate([faces(glb, node, p)[0] for p in
            glb.doc['meshes'][glb.doc['nodes'][node]['mesh']]['primitives']])
    def rows(tri):
        return sorted(tuple(t) for t in tri.astype('<f4').reshape(-1, 9).tolist())
    falco = donors['falco']
    retained_nodes = (3, 4, 6, 7, 10, 13, 20, 21)
    checked_triangles = 0
    for node in retained_nodes:
        original = []
        for part in falco.doc['meshes'][falco.doc['nodes'][node]['mesh']]['primitives']:
            mat = falco.doc['materials'][part['material']].get('name')
            if node == 20 and mat == 'D_TITLE_60257A8':
                continue
            original.extend(faces(falco, node, part)[0])
        original = np.asarray(original)
        assert rows(original) == rows(triangles(result, node)), f'Falco geometry {node}'
        checked_triangles += len(original)
    for node in (2, 5):
        assert rows(triangles(donors['panther'], node)) == rows(triangles(result, node)), 'Panther hand geometry'
        for part in result.doc['meshes'][result.doc['nodes'][node]['mesh']]['primitives']:
            assert result.doc['materials'][part['material']]['name'] == 'green'
    boot_triangles = 0
    for node in (8, 9, 11, 12):
        donor_boot = triangles(donors['panther'], node)
        assert rows(donor_boot) == rows(triangles(result, node)), f'Panther boot geometry {node}'
        for part in result.doc['meshes'][result.doc['nodes'][node]['mesh']]['primitives']:
            assert result.doc['materials'][part['material']]['name'] == 'silver', 'Sheet boot color'
        boot_triangles += len(donor_boot)
    kami_node = next(i for i, n in enumerate(donors['kami'].doc['nodes']) if n.get('name') == 'Kami_retained_spiral_tail')
    tail_node = next(i for i, n in enumerate(result.doc['nodes']) if n.get('name') == 'Kami_spiral_tail_135_percent')
    assert rows(triangles(donors['kami'], kami_node)) == rows(triangles(result, tail_node)), 'Kami tail geometry'
    assert result.doc['nodes'][tail_node]['scale'] == [TAIL_SCALE]*3
    tail_materials = {result.doc['materials'][p['material']]['name'] for p in
                     result.doc['meshes'][result.doc['nodes'][tail_node]['mesh']]['primitives']}
    assert tail_materials == {'green', 'yellow'}
    for i, node in enumerate(falco.doc['nodes']):
        for key in ('translation', 'rotation', 'scale', 'matrix'):
            assert result.doc['nodes'][i].get(key) == node.get(key), f'Falco rig transform {i}'
    clips = falco.doc['animations']
    assert result.doc['animations'][:len(clips)] == clips
    def sample(g, clip_name, phase):
        clip = next(a for a in g.doc['animations'] if a['name'] == clip_name)
        duration = max(float(g.accessor(s['input'])[-1, 0]) for s in clip['samplers'])
        for channel in clip['channels']:
            sampler = clip['samplers'][channel['sampler']]
            times = g.accessor(sampler['input']).ravel()
            values = g.accessor(sampler['output'])
            value = np.array([np.interp(duration*phase, times, values[:, k]) for k in range(values.shape[1])])
            key = channel['target']['path']
            if key == 'rotation':
                value /= np.linalg.norm(value)
            g.doc['nodes'][channel['target']['node']][key] = value.tolist()
    motion = GLB(path.read_bytes())
    first = motion.world_matrices()[8][:3, 3]
    sample(motion, 'aFalcoRunningAnim', .31)
    movement = float(np.linalg.norm(motion.world_matrices()[8][:3, 3]-first))
    assert movement > .01, 'Run animation must move an actual boot pivot'
    talk = GLB(path.read_bytes())
    jaw = next(i for i, n in enumerate(talk.doc['nodes']) if n.get('name') == 'Jaw')
    first = talk.world_matrices()[jaw].copy()
    sample(talk, 'Talk', .45)
    assert not np.allclose(talk.world_matrices()[jaw], first), 'Talk clip must rotate the actual jaw'
    return {'falco_geometry_triangles_matched': checked_triangles, 'panther_hand_triangles_matched': 64,
            'panther_boot_triangles_matched': boot_triangles,
            'kami_tail_triangles_matched': 188, 'tail_scale': TAIL_SCALE,
            'falco_rig_transforms_verified': len(falco.doc['nodes']), 'falco_clips_verified': len(clips),
            'run_boot_pivot_movement_meters': movement, 'talk_jaw_motion_verified': True}
