"""Keep tail attachments fixed while turning the tail length behind the body."""
import copy
from functools import lru_cache
import heapq
import math
import zipfile

import numpy as np
from scipy.spatial import cKDTree

from package_site_characters import DEFAULT
from site_character_gfx import GLB
from site_character_edits import indices
from site_character_kami import append_accessor

TAIL_NODES = {'panther': 'Panther_feline_tail', 'krystal': 'Krystal_tail_adapted',
              'kami': 'Kami_retained_spiral_tail'}


def strip_placement(glb):
    for node in glb.doc['nodes']:
        if node.get('name', '').endswith('_placement'):
            for field in ('matrix', 'translation', 'rotation', 'scale'):
                node.pop(field, None)


def tail_parts(glb, character, variant):
    if character == 'wolf':
        name = 'limb_21' if variant == 'title' else 'limb_18'
        ni = next(i for i, node in enumerate(glb.doc['nodes']) if node.get('name') == name)
        parts = glb.doc['meshes'][glb.doc['nodes'][ni]['mesh']]['primitives']
        return [(ni, part) for part in parts if glb.doc['materials'][part['material']].get('name', '').endswith(('_fur', '_eye_fur'))]
    ni = next(i for i, node in enumerate(glb.doc['nodes']) if node.get('name') == TAIL_NODES[character])
    return [(ni, part) for part in glb.doc['meshes'][glb.doc['nodes'][ni]['mesh']]['primitives']]


@lru_cache(maxsize=8)
def reference(character, variant):
    with zipfile.ZipFile(DEFAULT) as archive:
        source = GLB(archive.read(f'characters/{character}/{variant}/body.glb'))
    strip_placement(source)
    world = source.world_matrices()
    pelvis_name = 'limb_21' if variant == 'title' else 'limb_18'
    pelvis = next(i for i, node in enumerate(source.doc['nodes']) if node.get('name') == pelvis_name)
    points, faces = [], []
    for ni, part in tail_parts(source, character, variant):
        xyz, _ = source.primitive(ni, part)
        positions = (np.c_[xyz, np.ones(len(xyz))] @ world[ni].T)[:, :3]
        selected = indices(source, part).reshape(-1, 3)
        used, compact = np.unique(selected, return_inverse=True)
        faces.extend(compact.reshape(-1, 3) + len(points))
        points.extend(positions[used])
    points, compact = np.unique(np.round(points, 6), axis=0, return_inverse=True)
    faces = compact[np.asarray(faces)]
    distance = np.linalg.norm(points - world[pelvis][:3, 3], axis=1)
    root = distance <= distance.min() + .05 * np.ptp(distance)
    pivot = points[root].mean(0)
    neighbors = [dict() for _ in points]
    for face in faces:
        for a, b in zip(face, np.roll(face, -1)):
            length = float(np.linalg.norm(points[a] - points[b]))
            neighbors[a][b] = length; neighbors[b][a] = length
    along = np.full(len(points), np.inf)
    queue = []
    for i in np.flatnonzero(root):
        along[i] = 0.; heapq.heappush(queue, (0., int(i)))
    while queue:
        value, a = heapq.heappop(queue)
        if value > along[a]:
            continue
        for b, edge in neighbors[a].items():
            candidate = value + edge
            if candidate < along[b]:
                along[b] = candidate; heapq.heappush(queue, (candidate, b))
    if not np.isfinite(along).all():
        raise ValueError(f'{character}/{variant}: tail source is disconnected')
    tip = points[along >= along.max() * .9].mean(0)
    direction = tip - pivot
    angle = math.atan2(direction[0], -direction[2])
    if abs(angle) < math.radians(15):
        angle = 0.
    weights = np.clip(along / (along.max() * .35), 0, 1)
    weights = weights * weights * (3 - 2 * weights)
    return {'points': points, 'tree': cKDTree(points), 'pivot': pivot, 'root': root,
            'weights': weights, 'angle': angle, 'tip': tip, 'along': along}


def trail_tail(glb, character, variant):
    strip_placement(glb)
    ref = reference(character, variant)
    world = glb.world_matrices()
    root_error = 0.
    retained_roots = set()
    tail_positions, tail_distances = [], []
    for ni, part in tail_parts(glb, character, variant):
        xyz, normal = glb.primitive(ni, part)
        positions = (np.c_[xyz, np.ones(len(xyz))] @ world[ni].T)[:, :3]
        used = np.unique(indices(glb, part))
        distance, match = ref['tree'].query(positions)
        if distance[used].max() > 1e-3:
            raise ValueError(f'{character}/{variant}: tail vertices no longer match the source')
        angle = ref['angle'] * ref['weights'][match]
        c, s = np.cos(angle), np.sin(angle)
        delta = positions - ref['pivot']
        bent = delta.copy()
        bent[:, 0] = c * delta[:, 0] + s * delta[:, 2]
        bent[:, 2] = -s * delta[:, 0] + c * delta[:, 2]
        bent += ref['pivot']
        tail_positions.extend(bent[used])
        tail_distances.extend(ref['along'][match[used]])
        root_used = used[ref['root'][match[used]]]
        retained_roots.update(int(i) for i in match[root_used])
        if len(root_used):
            root_error = max(root_error, float(np.linalg.norm(bent[root_used] - positions[root_used], axis=1).max()))
        normal_world = normal @ np.linalg.inv(world[ni][:3, :3])
        rotated = normal_world.copy()
        rotated[:, 0] = c * normal_world[:, 0] + s * normal_world[:, 2]
        rotated[:, 2] = -s * normal_world[:, 0] + c * normal_world[:, 2]
        local = (np.c_[bent, np.ones(len(bent))] @ np.linalg.inv(world[ni]).T)[:, :3]
        local_normal = rotated @ world[ni][:3, :3]
        local_normal /= np.linalg.norm(local_normal, axis=1, keepdims=True)
        part['attributes']['POSITION'] = append_accessor(glb, local, 'VEC3')
        part['attributes']['NORMAL'] = append_accessor(glb, local_normal, 'VEC3')
        precision = {'krystal': 2, 'panther': 4}.get(character) if variant == 'on_foot' else None
        if precision is not None:
            material = copy.deepcopy(glb.doc['materials'][part['material']])
            material['name'] = character.capitalize() + '_trailing_tail'
            extras = material.setdefault('extras', {})
            extras['runtime_vertex_precision'] = max(precision, extras.get('runtime_vertex_precision', 1))
            part['material'] = len(glb.doc['materials'])
            glb.doc['materials'].append(material)
    if retained_roots != set(np.flatnonzero(ref['root'])):
        raise ValueError(f'{character}/{variant}: tail attachment ring was reduced')
    if root_error > 1e-6:
        raise ValueError('Tail attachment moved during rearward bend')
    tail_positions = np.asarray(tail_positions)
    tail_distances = np.asarray(tail_distances)
    ends = np.unique(tail_positions[tail_distances >= tail_distances.max() * .9].round(6), axis=0)
    return {'far_end_model_vertices': ends.tolist(), 'root_model_vertices': ref['points'][ref['root']].tolist(),
            'yaw_degrees': math.degrees(ref['angle']), 'attachment_max_displacement': root_error,
            'source_root_vertices': int(ref['root'].sum()), 'retained_root_vertices': len(retained_roots), 'pivot': ref['pivot'].tolist()}
