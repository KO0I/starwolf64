"""Preserve Krystal's painted eyes when packing the rigid character meshes."""
import copy
import io

from PIL import Image

import numpy as np

from site_character_kami import append_accessor


def focus_eyes(glb):
    selected = []
    for node in glb.doc['nodes']:
        if 'mesh' not in node:
            continue
        for part in glb.doc['meshes'][node['mesh']]['primitives']:
            material = glb.doc['materials'][part['material']]
            if material.get('name') != 'Krystal_hair_and_markings':
                continue
            uv = glb.accessor(part['attributes']['TEXCOORD_0'])
            if np.any(uv < np.array([0, .5]) - 1e-6) or np.any(uv > np.array([.5, .875]) + 1e-6):
                raise ValueError('Krystal painted-eye atlas coordinates changed')
            selected.append(part)
    if len(selected) != 1:
        raise ValueError('Expected one painted eye layer for Krystal')
    part = selected[0]
    material = copy.deepcopy(glb.doc['materials'][part['material']])
    material['name'] = 'Krystal_painted_eyes'
    material.setdefault('extras', {}).update(
        runtime_texture_region=[0, .5, .5, .875],
        runtime_vertex_precision=8, ambient=1.)
    part['material'] = len(glb.doc['materials'])
    glb.doc['materials'].append(material)
    xyz = glb.accessor(part['attributes']['POSITION']).copy()
    # The source decal offset is only .052 units and rounds onto the base face.
    # Both head variants face +Z in mesh space. Keep the painted layer distinct.
    xyz[:, 2] += .5
    part['attributes']['POSITION'] = append_accessor(glb, xyz, 'VEC3')


def correct_on_foot_muzzle(glb):
    """Match the pale cockpit muzzle while retaining the on-foot nose and mouth ink."""
    node = next(node for node in glb.doc['nodes'] if node.get('name') == 'Krystal_complete_head_scale')
    targets = {'D_versus_3026AB8': 'Krystal_muzzle_front',
               'D_versus_3026EB8': 'Krystal_muzzle_lower'}
    corrected = []
    for part in glb.doc['meshes'][node['mesh']]['primitives']:
        source = glb.doc['materials'][part['material']]
        if source.get('name') not in targets:
            continue
        material = copy.deepcopy(source)
        material['name'] = targets[source['name']]
        texture = copy.deepcopy(glb.doc['textures'][material['pbrMetallicRoughness']['baseColorTexture']['index']])
        image = copy.deepcopy(glb.doc['images'][texture['source']])
        view = glb.doc['bufferViews'][image['bufferView']]
        offset = view.get('byteOffset', 0)
        pixels = np.array(Image.open(io.BytesIO(glb.binary[offset:offset + view['byteLength']])).convert('RGBA'))
        blue = ((pixels[:, :, 2].astype(int) > pixels[:, :, 0].astype(int) + 40) &
                (pixels[:, :, 2].astype(int) > pixels[:, :, 1].astype(int) + 30))
        if not blue.any():
            raise ValueError('Krystal on-foot muzzle palette changed')
        pixels[blue, :3] = np.clip(np.rint(pixels[blue, :3].astype(float) *
                                          np.array([229, 230, 217]) / [55, 114, 210]), 0, 255).astype(np.uint8)
        output = io.BytesIO()
        Image.fromarray(pixels).save(output, format='PNG')
        encoded = output.getvalue()
        offset = len(glb.binary) + (-len(glb.binary) % 4)
        glb.binary += b'\0' * (-len(glb.binary) % 4) + encoded
        image['bufferView'] = len(glb.doc['bufferViews'])
        glb.doc['bufferViews'].append({'buffer': 0, 'byteOffset': offset, 'byteLength': len(encoded)})
        texture['source'] = len(glb.doc['images'])
        glb.doc['images'].append(image)
        material['pbrMetallicRoughness']['baseColorTexture']['index'] = len(glb.doc['textures'])
        glb.doc['textures'].append(texture)
        part['material'] = len(glb.doc['materials'])
        glb.doc['materials'].append(material)
        corrected.append({'material': material['name'], 'changed_texels': int(blue.sum())})
    if len(corrected) != 2:
        raise ValueError('Expected two independent Krystal on-foot muzzle textures')
    glb.doc['buffers'][0]['byteLength'] = len(glb.binary)
    return {'rgb': [229, 230, 217], 'textures': corrected}
