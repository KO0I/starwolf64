"""Bake Krystal's forehead ornament onto the existing head surfaces."""
import copy
import io

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

from site_character_edits import indices
from site_character_kami import append_accessor
from site_character_kami_markings import _index_accessor, _write_image


def _sample(coordinates, length, mode):
    pixel = np.floor(coordinates * length).astype(int)
    if mode == 10497:
        return pixel % length
    if mode == 33648:
        pixel %= 2 * length
        return np.minimum(pixel, 2 * length - 1 - pixel)
    return np.clip(pixel, 0, length - 1)


def _texture(glb, material):
    pbr = material['pbrMetallicRoughness']
    if 'baseColorTexture' not in pbr:
        return np.full((8, 8, 4), 255, dtype=np.uint8), {}, np.array(pbr.get('baseColorFactor', [1, 1, 1, 1]))
    texture = glb.doc['textures'][pbr['baseColorTexture']['index']]
    image = glb.doc['images'][texture['source']]
    view = glb.doc['bufferViews'][image['bufferView']]
    start = view.get('byteOffset', 0)
    pixels = np.array(Image.open(io.BytesIO(glb.binary[start:start + view['byteLength']])).convert('RGBA'))
    sampler = glb.doc.get('samplers', [])[texture['sampler']] if 'sampler' in texture else {}
    return pixels, sampler, np.array(pbr.get('baseColorFactor', [1, 1, 1, 1]))


def _bake(glb, material, points, uv, faces, centre, width, height, occluders):
    pixels, sampler, factor = _texture(glb, material)
    used = np.unique(faces)
    low, high = points[used, :2].min(0), points[used, :2].max(0)
    padding = np.maximum((high - low) * .02, 1e-4)
    low -= padding; high += padding
    coordinates = (points[:, :2] - low) / (high - low)
    size = 512
    canvas = np.zeros((size, size, 4), dtype=np.uint8)
    surface = np.full((size, size), -np.inf)
    for face in faces:
        tri = coordinates[face] * size
        left = np.maximum(np.floor(tri.min(0)).astype(int), 0)
        right = np.minimum(np.ceil(tri.max(0)).astype(int), size - 1)
        yy, xx = np.mgrid[left[1]:right[1] + 1, left[0]:right[0] + 1]
        delta = np.stack([xx + .5, yy + .5], axis=-1) - tri[0]
        matrix = np.array([tri[1] - tri[0], tri[2] - tri[0]]).T
        if abs(np.linalg.det(matrix)) < 1e-8:
            continue
        weights = delta @ np.linalg.inv(matrix).T
        weights = np.dstack([1 - weights.sum(axis=-1), weights])
        mask = weights.min(axis=-1) >= -1e-5
        original = weights @ uv[face]
        x = _sample(original[:, :, 0], pixels.shape[1], sampler.get('wrapS', 10497))
        y = _sample(original[:, :, 1], pixels.shape[0], sampler.get('wrapT', 10497))
        patch = canvas[left[1]:right[1] + 1, left[0]:right[0] + 1]
        depth = weights @ points[face, 2]
        plane = surface[left[1]:right[1] + 1, left[0]:right[0] + 1]
        mask &= depth > plane
        patch[mask] = np.clip(pixels[y, x][mask] * factor, 0, 255).astype(np.uint8)
        plane[mask] = depth[mask]
    valid = canvas[:, :, 3] > 0
    if not valid.any():
        raise ValueError('Krystal forehead surface did not rasterize')
    nearest = distance_transform_edt(~valid, return_distances=False, return_indices=True)
    canvas[~valid] = canvas[nearest[0][~valid], nearest[1][~valid]]
    base_palette = Image.fromarray(canvas[:, :, :3]).quantize(colors=13, method=Image.Quantize.MAXCOVERAGE,
                                                             dither=Image.Dither.NONE).getpalette()[:39]
    image = Image.fromarray(canvas)
    draw = ImageDraw.Draw(image)
    def xy(x, y):
        return tuple(((np.array([x, y]) - low) / (high - low) * size).tolist())
    gold, ruby, highlight = (237, 186, 49), (208, 50, 36), (246, 94, 44)
    cy = centre
    stroke = max(2, round(width * .055 / (high[0] - low[0]) * size))
    draw.line([xy(-width, cy + height * 1.05), xy(0, cy), xy(width, cy + height * 1.05)],
              fill=(*gold, 255), width=stroke, joint='curve')
    half = width * .20
    diamond = [xy(0, cy + height), xy(half, cy), xy(0, cy - height), xy(-half, cy)]
    draw.polygon(diamond, fill=(*ruby, 255))
    draw.polygon([diamond[0], diamond[3], xy(0, cy)], fill=(*highlight, 255))
    draw.line(diamond + [diamond[0]], fill=(*gold, 255), width=max(1, stroke // 2))
    # Paint the frontmost surface only, so the ornament cannot repeat on rear hair.
    result = np.array(image)
    ink = np.any(result[:, :, :3] != canvas[:, :, :3], axis=-1) & valid
    row, column = np.nonzero(ink)
    query = low + (np.c_[column + .5, row + .5] / size) * (high - low)
    nearest_z = np.full(len(query), -np.inf)
    for tri in occluders:
        matrix = np.array([tri[1, :2] - tri[0, :2], tri[2, :2] - tri[0, :2]]).T
        if abs(np.linalg.det(matrix)) < 1e-9:
            continue
        pair = (query - tri[0, :2]) @ np.linalg.inv(matrix).T
        barycentric = np.c_[1 - pair.sum(1), pair]
        inside = barycentric.min(1) >= -1e-5
        nearest_z[inside] = np.maximum(nearest_z[inside], barycentric[inside] @ tri[:, 2])
    hidden = surface[row, column] < nearest_z - 1e-3
    result[row[hidden], column[hidden]] = canvas[row[hidden], column[hidden]]
    image = Image.fromarray(result)
    return image, coordinates, np.array(base_palette + [*gold, *ruby, *highlight]).reshape(16, 3).tolist()


def flatten_jewelry(glb, variant):
    body = variant != 'pilot'
    head_name = 'Krystal_complete_head_scale' if body else 'Krystal_pilot_head'
    head_index = next(i for i, node in enumerate(glb.doc['nodes']) if node.get('name') == head_name)
    world = glb.world_matrices()
    to_head = np.linalg.inv(world[head_index])
    axes = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]]) if body else np.eye(3)
    centre, width, height = {'on_foot': (11.8, 2.35, .48), 'title': (94., 28., 6.),
                              'pilot': (68., 22., 5.)}[variant]
    rect = np.array([-width * 1.1, centre - height * 1.15, width * 1.1, centre + height * 1.3])
    occluders = []
    for ni, node in enumerate(glb.doc['nodes']):
        if 'mesh' not in node or (body and node.get('name') not in (head_name, 'Krystal_hair_adapted')) or (not body and ni != head_index):
            continue
        for part in glb.doc['meshes'][node['mesh']]['primitives']:
            material = glb.doc['materials'][part['material']]
            uv = glb.accessor(part['attributes']['TEXCOORD_0'])
            if not body and material.get('name') == 'The_Regressor_Krystal64_adaptation' and uv[:, 0].max() < .70:
                continue
            xyz, _ = glb.primitive(ni, part)
            point = ((np.c_[xyz, np.ones(len(xyz))] @ (to_head @ world[ni]).T)[:, :3]) @ axes.T
            occluders.extend(point[indices(glb, part).reshape(-1, 3)])
    removed = 0
    painted = 0
    names = []
    for ni, node in enumerate(glb.doc['nodes']):
        if 'mesh' not in node:
            continue
        name = node.get('name', '')
        if body and name not in (head_name, 'Krystal_hair_adapted', 'Krystal_jewelry_adapted'):
            continue
        if not body and ni != head_index:
            continue
        mesh = glb.doc['meshes'][node['mesh']]
        output = []
        for part in mesh['primitives']:
            material = glb.doc['materials'][part['material']]
            uv = glb.accessor(part['attributes']['TEXCOORD_0'])
            faces = indices(glb, part).reshape(-1, 3)
            jewelry = name == 'Krystal_jewelry_adapted' or (
                not body and material.get('name') == 'The_Regressor_Krystal64_adaptation' and
                uv[:, 0].max() < .70 and uv[:, 0].min() > .53)
            if jewelry:
                removed += len(faces)
                continue
            if material.get('name') == 'Krystal_painted_eyes' and variant != 'on_foot':
                output.append(part)
                continue
            xyz, normal = glb.primitive(ni, part)
            transform = to_head @ world[ni]
            points = ((np.c_[xyz, np.ones(len(xyz))] @ transform.T)[:, :3]) @ axes.T
            directions = normal @ np.linalg.inv(transform[:3, :3]) @ axes.T
            triangles = points[faces]
            front = directions[faces].mean(axis=1)[:, 2] > .05
            intersects = ((triangles[:, :, 0].max(1) >= rect[0]) & (triangles[:, :, 0].min(1) <= rect[2]) &
                          (triangles[:, :, 1].max(1) >= rect[1]) & (triangles[:, :, 1].min(1) <= rect[3]))
            selected = front & intersects
            if not selected.any():
                output.append(part)
                continue
            image, coords, palette = _bake(glb, material, points, uv, faces[selected], centre, width, height, occluders)
            if (~selected).any():
                output.append({**part, 'indices': _index_accessor(glb, faces[~selected])})
            eye_surface = material.get('name') == 'Krystal_painted_eyes'
            if eye_surface:
                image = image.resize((64, 32), Image.Resampling.LANCZOS)
            index = len(glb.doc['images'])
            glb.doc['images'].append({'mimeType': 'image/png'})
            _write_image(glb, index, image)
            sampler = len(glb.doc.setdefault('samplers', []))
            glb.doc['samplers'].append({'wrapS': 33071, 'wrapT': 33071})
            texture = len(glb.doc['textures'])
            glb.doc['textures'].append({'source': index, 'sampler': sampler})
            baked = copy.deepcopy(material)
            baked['name'] = f'Krystal_forehead_{variant}_{len(names)}'
            baked['pbrMetallicRoughness']['baseColorTexture'] = {'index': texture}
            baked['pbrMetallicRoughness']['baseColorFactor'] = [1, 1, 1, 1]
            if not eye_surface:
                baked['alphaMode'] = 'OPAQUE'
            extras = baked.setdefault('extras', {})
            extras.pop('runtime_texture_region', None)
            extras.update(runtime_texture_format='CI4', runtime_texture_size=64,
                          runtime_texture_palette=palette, runtime_texture_filter='nearest')
            if eye_surface:
                extras.pop('runtime_texture_format', None)
                extras.pop('runtime_texture_palette', None)
            mat_index = len(glb.doc['materials'])
            glb.doc['materials'].append(baked)
            attributes = dict(part['attributes'])
            attributes['TEXCOORD_0'] = append_accessor(glb, coords, 'VEC2')
            output.append({'attributes': attributes, 'indices': _index_accessor(glb, faces[selected]), 'material': mat_index})
            painted += int(selected.sum()); names.append(baked['name'])
        mesh['primitives'] = output
    if not painted:
        raise ValueError(f'Krystal {variant} forehead was not found')
    return {'removed_triangles': removed, 'painted_triangles': painted, 'materials': names,
            'appearance': 'flat red gem and gold band in forehead textures'}
