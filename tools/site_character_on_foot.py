"""Verified complete on-foot models for Kami and Krystal."""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from site_character_edits import signature, triangle_count
from site_character_krystal import correct_on_foot_muzzle

BUDGETS = {'kami': 148, 'krystal': 128}
PLAN = Path(__file__).resolve().parents[1] / 'assets/characters/on-foot-lod.json'


@lru_cache(maxsize=1)
def plans():
    return json.loads(PLAN.read_text())['models']


def apply_on_foot_lod(glb, character, variant):
    if variant != 'on_foot' or character not in ('kami', 'krystal'):
        return None
    budget = BUDGETS[character]
    plan = plans().get(character)
    if plan is None or plan['budget'] != budget:
        raise ValueError(f'{character}: required {budget}-triangle on-foot plan is missing')
    source = triangle_count(glb)
    if source != plan['source_triangles']:
        raise ValueError(f'{character}: on-foot LOD source triangle count changed')
    nodes = {node.get('name'): node for node in glb.doc['nodes']}
    edits, seen = [], set()
    for edit in plan['parts']:
        key = (edit['node'], edit['part'])
        if key in seen:
            raise ValueError(f'{character}: duplicate on-foot LOD part')
        seen.add(key)
        node = nodes[edit['node']]
        part = glb.doc['meshes'][node['mesh']]['primitives'][edit['part']]
        if (glb.doc['materials'][part['material']].get('name') != edit['material'] or
                signature(glb, part) != edit['source_signature']):
            raise ValueError(f'{character}/{edit["node"]}: on-foot LOD source changed')
        selected = np.asarray(edit['indices'], dtype=np.int64)
        vertices = len(glb.accessor(part['attributes']['POSITION']))
        if (len(selected) % 3 or (len(selected) and
                (selected.min() < 0 or selected.max() >= vertices))):
            raise ValueError(f'{character}: invalid on-foot LOD indices')
        edits.append((part, selected.astype('<u4')))
    count = sum(len(glb.doc['meshes'][node['mesh']]['primitives'])
                for node in glb.doc['nodes'] if 'mesh' in node)
    if len(edits) != count:
        raise ValueError(f'{character}: on-foot LOD does not cover the complete model')
    dropped = set()
    for part, selected in edits:
        if not len(selected):
            dropped.add(id(part))
            continue
        offset = len(glb.binary) + (-len(glb.binary) % 4)
        glb.binary += b'\0' * (-len(glb.binary) % 4) + selected.tobytes()
        view = len(glb.doc['bufferViews'])
        glb.doc['bufferViews'].append({'buffer': 0, 'byteOffset': offset, 'byteLength': selected.nbytes})
        part['indices'] = len(glb.doc['accessors'])
        glb.doc['accessors'].append({'bufferView': view, 'componentType': 5125,
                                     'count': len(selected), 'type': 'SCALAR'})
    # Remove parts only after every source primitive index has been resolved.
    for mesh in glb.doc['meshes']:
        mesh['primitives'] = [part for part in mesh['primitives'] if id(part) not in dropped]
    for name, color in plan.get('material_colors', {}).items():
        matches = [mat for mat in glb.doc['materials'] if mat.get('name') == name]
        if len(matches) != 1:
            raise ValueError(f'{character}: on-foot hair material changed')
        pbr = matches[0]['pbrMetallicRoughness']
        pbr.pop('baseColorTexture', None)
        pbr['baseColorFactor'] = color
    glb.doc['buffers'][0]['byteLength'] = len(glb.binary)
    muzzle = correct_on_foot_muzzle(glb) if character == 'krystal' else None
    result = triangle_count(glb)
    if result != plan['triangles'] or result > budget:
        raise ValueError(f'{character}: complete on-foot model exceeds {budget} triangles')
    return {'source_triangles': source, 'triangles': result, 'budget': budget,
            'removed_triangles': source - result, 'muzzle_color_correction': muzzle}
