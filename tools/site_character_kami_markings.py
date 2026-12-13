"""Bake Kami's flat markings while retaining the projecting facial geometry."""
import copy
import io

import numpy as np
from PIL import Image, ImageDraw

from site_character_kami import LOWER_LID_UV, append_accessor


def _indices(glb, part):
    if 'indices' in part:
        return glb.accessor(part['indices']).reshape(-1).astype(np.uint32)
    return np.arange(len(glb.accessor(part['attributes']['POSITION'])), dtype=np.uint32)


def _index_accessor(glb, values):
    values = np.asarray(values, dtype='<u4').reshape(-1)
    padding = b'\0' * (-len(glb.binary) % 4)
    offset = len(glb.binary) + len(padding)
    glb.binary += padding + values.tobytes()
    view = len(glb.doc['bufferViews'])
    glb.doc['bufferViews'].append({'buffer': 0, 'byteOffset': offset, 'byteLength': values.nbytes})
    accessor = len(glb.doc['accessors'])
    glb.doc['accessors'].append({'bufferView': view, 'componentType': 5125,
                                 'count': len(values), 'type': 'SCALAR'})
    glb.doc['buffers'][0]['byteLength'] = len(glb.binary)
    return accessor


def _image(glb, index):
    view = glb.doc['bufferViews'][glb.doc['images'][index]['bufferView']]
    start = view.get('byteOffset', 0)
    return Image.open(io.BytesIO(glb.binary[start:start + view['byteLength']])).convert('RGBA')


def _write_image(glb, index, image):
    output = io.BytesIO()
    image.save(output, format='PNG')
    padding = b'\0' * (-len(glb.binary) % 4)
    offset = len(glb.binary) + len(padding)
    encoded = output.getvalue()
    glb.binary += padding + encoded
    glb.doc['images'][index]['bufferView'] = len(glb.doc['bufferViews'])
    glb.doc['bufferViews'].append({'buffer': 0, 'byteOffset': offset, 'byteLength': len(encoded)})
    glb.doc['buffers'][0]['byteLength'] = len(glb.binary)


def bake_markings(glb, details):
    node = next(node for node in glb.doc['nodes'] if node.get('name') == 'Kami_head_without_headset')
    mesh = glb.doc['meshes'][node['mesh']]
    base = next(part for part in mesh['primitives']
                if glb.doc['materials'][part['material']].get('name') == 'Kami_eight_view_head')
    host = glb.doc['materials'][base['material']]
    image_index = glb.doc['textures'][host['pbrMetallicRoughness']['baseColorTexture']['index']]['source']
    atlas = _image(glb, image_index)
    face_material = next(glb.doc['materials'][p['material']] for p in mesh['primitives']
                         if glb.doc['materials'][p['material']].get('name') == 'Kami_face_detail')
    region = face_material['extras']['runtime_texture_region']
    bounds = [round(value * axis) for value, axis in zip(region, (*atlas.size, *atlas.size))]
    face = atlas.crop(bounds).resize((64, 64), Image.Resampling.LANCZOS)
    palette = face.convert('RGB').quantize(colors=16, method=Image.Quantize.MAXCOVERAGE,
                                          dither=Image.Dither.NONE).getpalette()[:48]
    face_material['extras']['runtime_texture_palette'] = np.array(palette).reshape(16, 3).tolist()
    draw = ImageDraw.Draw(atlas)
    for side in (0, .47):
        points = [(72 + (u + side) * 118, 317 + v * 101) for u, v in LOWER_LID_UV]
        draw.line(points, fill=(1, 1, 2, 255), width=2, joint='curve')
    _write_image(glb, image_index, atlas)

    xyz = glb.accessor(base['attributes']['POSITION'])
    uv = glb.accessor(base['attributes']['TEXCOORD_0'])
    faces = _indices(glb, base).reshape(-1, 3)
    triangles = xyz[faces]
    horns = ((triangles[:, :, 0].min(axis=1) >= details['eye_span'] * 2) &
             (triangles[:, :, 2].max(axis=1) <= -details['eye_span'] * .25))
    sides = triangles[:, :, 1].mean(axis=1) > 0
    split = []
    pink_counts = []
    if not horns.any():
        raise ValueError('Kami horn geometry was not found for the texture bake')
    for side in (False, True):
        selected = faces[horns & (sides == side)]
        if not len(selected):
            raise ValueError('Kami horn side is missing')
        used = np.unique(selected)
        low = np.floor(uv[used].min(axis=0) * atlas.size) - 2
        high = np.ceil(uv[used].max(axis=0) * atlas.size) + 2
        low = np.maximum(low, 0)
        high = np.minimum(high, atlas.size)
        tile = atlas.crop((*low.astype(int), *high.astype(int))).resize((32, 128), Image.Resampling.LANCZOS)
        low_uv, high_uv = low / atlas.size, high / atlas.size
        y, x = np.mgrid[:128, :32]
        du, dv = (high_uv - low_uv) / [32, 128]
        coverage = np.zeros((128, 32), dtype=float)
        for oy in (.125, .375, .625, .875):
            for ox in (.125, .375, .625, .875):
                uu = low_uv[0] + (x + ox) * du
                vv = low_uv[1] + (y + oy) * dv
                mask = np.zeros((128, 32), dtype=bool)
                for left, right, slope, center in ((.027, .053, 1., .570), (.074, .100, -1., .445)):
                    mask |= (uu >= left) & (uu <= right) & (np.abs(slope * uu + vv - center) <= .0035)
                coverage += mask / 16
        pixels = np.array(tile)
        color = np.array([255, 66, 158, 255])
        pixels = np.rint(pixels * (1 - coverage[:, :, None]) +
                         color * coverage[:, :, None]).astype(np.uint8)
        tile = Image.fromarray(pixels)
        pink_counts.append(int((coverage >= .5).sum()))
        new_image = len(glb.doc['images'])
        glb.doc['images'].append({'mimeType': 'image/png'})
        _write_image(glb, new_image, tile)
        sampler = len(glb.doc.setdefault('samplers', []))
        glb.doc['samplers'].append({'wrapS': 33071, 'wrapT': 33071})
        texture = len(glb.doc['textures'])
        glb.doc['textures'].append({'source': new_image, 'sampler': sampler})
        material = copy.deepcopy(host)
        material['name'] = 'Kami_baked_horn_' + ('right' if side else 'left')
        material['pbrMetallicRoughness']['baseColorTexture'] = {'index': texture}
        extras = material.setdefault('extras', {})
        extras.pop('runtime_texture_region', None)
        extras.update(runtime_texture_format='CI4', runtime_texture_size=128,
                      runtime_texture_filter='linear')
        new_material = len(glb.doc['materials'])
        glb.doc['materials'].append(material)
        attributes = dict(base['attributes'])
        attributes['TEXCOORD_0'] = append_accessor(glb, (uv - low_uv) / (high_uv - low_uv), 'VEC2')
        split.append({'attributes': attributes, 'indices': _index_accessor(glb, selected),
                      'material': new_material})
    base['indices'] = _index_accessor(glb, faces[~horns])
    removed_bands = 0
    kept = []
    for part in mesh['primitives']:
        material = glb.doc['materials'][part['material']]
        if material.get('name') == 'Kami_clear_pink_horn_bands':
            removed_bands += len(_indices(glb, part)) // 3
            continue
        if material.get('name') == 'Kami_black_lashes_and_lower_liner':
            original = _indices(glb, part).reshape(-1, 3)
            if len(original) != 28:
                raise ValueError('Kami lash/liner topology changed')
            part['indices'] = _index_accessor(glb, original[[*range(8, 14), *range(22, 28)]])
            material['name'] = 'Kami_black_lashes'
        kept.append(part)
    mesh['primitives'] = kept + split
    if not removed_bands or not all(pink_counts):
        raise ValueError('Kami horn band texture bake is empty')
    removed = removed_bands + 16
    details['added_triangles'] -= removed
    details['parts'].pop('clear_pink_horn_bands')
    details['parts'].pop('black_lashes_and_lower_liner')
    details['parts']['black_lashes'] = 12
    details['baked_markings'] = {'horn_bands': removed_bands, 'lower_eyeliner': 16,
                                 'removed_triangles': removed, 'horn_texture_size': [32, 128],
                                 'pink_texels_before_quantization': pink_counts}
    return details['baked_markings']
