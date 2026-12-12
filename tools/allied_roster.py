"""Selectable ally character models derived from the game's radio art and Vitzy's cockpit rig."""
import copy
import io
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageOps

from crew_portraits import decode_rgba16, encode_rgba16
from pose_portraits import bounds
from site_character_edits import apply_budget
from site_character_gfx import GLB
from site_character_kami import append_accessor
from site_character_kami_markings import _image, _write_image
from site_character_panther import export_glb
from site_character_wolf import TITLE_TO_PILOT, to_pilot


ROOT = Path(__file__).resolve().parents[1]
VITZY = ROOT / 'assets/characters/vitzy'
VITZY_HEAD_SCALE = 1.2
ALLIES = ('bill', 'katt', 'vitzy')
RADIO = {'bill': ('D_D001FB0', 'D_D002ED0'), 'katt': ('D_D003DF0', 'D_D004D10')}
# Traced silhouettes in the original 44-pixel radio artwork. The raised muzzle,
# cheek ring and solid rear shell keep the head visible from either cockpit camera.
OUTLINES = {
    'bill': [(5,11),(8,5),(16,2),(26,2),(35,5),(40,12),(40,24),(38,33),
             (31,39),(25,42),(18,41),(9,36),(5,30),(3,22)],
    'katt': [(3,12),(6,3),(15,8),(21,7),(26,8),(36,3),(40,13),(39,23),
             (42,29),(37,32),(34,37),(26,39),(21,41),(15,38),(8,36),(4,31),(2,25)],
}


def vitzy_head():
    return (VITZY / 'head.glb').read_bytes()


def vitzy_frames(header):
    frames = []
    for name in ('radio-closed.png', 'radio-open.png'):
        with Image.open(VITZY / name) as image:
            if image.size != (44, 44):
                raise ValueError(f'Vitzy {name} must be a 44x44 radio portrait')
            frames.append(header + encode_rgba16(image))
    if frames[0] == frames[1]:
        raise ValueError('Vitzy talking frame is identical to her closed frame after RGBA16 conversion')
    return frames


def radio_head(name, portrait):
    outline = np.array(OUTLINES[name], dtype=float)
    center = np.array([22, 23])
    muzzle = np.array([22, 28 if name == 'bill' else 30])
    # Start at the back of the helmet/skull and work toward the nose. Front
    # coordinates double as UVs to retain the eyes, muzzle and helmet exactly.
    shell = [(center[None,:], -14), (center + .64*(outline-center), -11), (outline, -3),
             (center + .82*(outline-center), 4), (muzzle + .38*(outline-muzzle), 10), (muzzle[None,:], 15)]
    front_triangles, back_triangles = [], []
    for band, ((left, z0), (right, z1)) in enumerate(zip(shell, shell[1:])):
        a, b = np.c_[left,np.full(len(left),z0)], np.c_[right,np.full(len(right),z1)]
        target = front_triangles if band >= 2 else back_triangles
        for i in range(len(outline)):
            j = (i+1) % len(outline)
            if len(a) > 1:
                target.append([a[i], a[j], b[j % len(b)]])
            if len(b) > 1:
                target.append([a[i % len(a)], b[j], b[i]])
    png = io.BytesIO()
    decode_rgba16(portrait[80:], 44, 44).resize((32,32), Image.Resampling.LANCZOS).save(png, format='PNG')
    payload = png.getvalue()
    glb = SimpleNamespace(binary=payload,doc={
        'asset':{'version':'2.0'},'scenes':[{'nodes':[0]}], 'nodes':[{'name':name,'mesh':0}],
        'meshes':[{'primitives':[]}], 'buffers':[{'byteLength':len(payload)}],
        'bufferViews':[{'buffer':0,'byteLength':len(payload)}], 'accessors':[],
        'images':[{'bufferView':0,'mimeType':'image/png'}], 'textures':[{'source':0}],
        'materials':[{'name':'Radio face','pbrMetallicRoughness':{'baseColorTexture':{'index':0}}},
                     {'name':'Helmet' if name=='bill' else 'Fur','pbrMetallicRoughness':{
                         'baseColorFactor': [0.22,0.35,0.11,1] if name=='bill' else [0.32,0.085,0.18,1]}}]})
    for material, triangles in enumerate((front_triangles, back_triangles)):
        # Pixel-space Y points down, so reverse winding for a front-facing +Z mesh.
        tri = np.array(triangles)[:, [0, 2, 1]]
        uv = tri[:,:,:2].reshape(-1,2)/44
        positions = tri.copy()
        positions[:,:,0] -= 22
        positions[:,:,1] = 22 - positions[:,:,1]
        normal = np.cross(positions[:,1] - positions[:,0], positions[:,2] - positions[:,0])
        normal /= np.maximum(np.linalg.norm(normal, axis=1)[:,None], 1e-8)
        glb.doc['meshes'][0]['primitives'].append({'material':material,'attributes':{
            'POSITION':append_accessor(glb,positions.reshape(-1,3),'VEC3'),
            'NORMAL':append_accessor(glb,np.repeat(normal,3,axis=0),'VEC3'),
            'TEXCOORD_0':append_accessor(glb,uv,'VEC2')}})
    return export_glb(glb)


def vitzy_pink(image):
    # Use the original luminance so the teal skin and darker stripes stay distinct.
    rgb = image.convert('RGB')
    rose = ImageOps.colorize(rgb.convert('L'), '#240e1b', '#fff1f6', mid='#d65d8e')
    chroma = np.ptp(np.asarray(rgb), axis=2)
    recolored = Image.composite(rose, rgb, Image.fromarray(np.minimum(chroma.astype(int) * 4, 255).astype('uint8')))
    recolored.putalpha(image.getchannel('A'))
    return recolored


def vitzy_body(head):
    suit = GLB((ROOT / 'assets/extended_portraits/renders/kami_body.glb').read_bytes())
    doc = suit.doc
    neck = next(i for i, n in enumerate(doc['nodes']) if n['name'] == 'Kami_head_without_headset')
    donor = doc['meshes'][doc['nodes'][neck]['mesh']]
    points = np.vstack([to_pilot(suit.primitive(neck, part)[0], 'title') for part in donor['primitives']])
    doc['nodes'][neck].pop('mesh')

    parts = [part for node in doc['nodes'] if 'mesh' in node
             for part in doc['meshes'][node['mesh']]['primitives']]
    image_rows = {}
    for index in sorted({part['material'] for part in parts}):
        material = doc['materials'][index]
        if material['name'] == 'Kami_black_boots':
            # The opaque boot texture uses five colors.
            material.setdefault('extras', {})['runtime_texture_format'] = 'CI4'
            continue
        pbr = material['pbrMetallicRoughness']
        if 'baseColorTexture' in pbr:
            image = doc['textures'][pbr['baseColorTexture']['index']]['source']
            rows = image_rows.setdefault(image, set())
            for part in parts:
                if part['material'] == index:
                    rows.update(suit.accessor(part['attributes']['TEXCOORD_0'])[:, 1])
        else:
            rgba = tuple(round(c * 255) for c in pbr['baseColorFactor'])
            pink = vitzy_pink(Image.new('RGBA', (1, 1), rgba)).getpixel((0, 0))
            pbr['baseColorFactor'] = [c / 255 for c in pink]
    for index, rows in image_rows.items():
        image = _image(suit, index)
        # Store only the sampled palette row for the suit and tail. The striped
        # skin repeats the same column across its entire width.
        if len(rows) == 1:
            y = int(rows.pop() * image.height) % image.height
            image = image.crop((0, y, image.width, y + 1))
        elif np.all(np.asarray(image) == np.asarray(image)[:, :1]):
            image = image.crop((0, 0, min(4, image.width), image.height))
        _write_image(suit, index, vitzy_pink(image))

    # Fit the frills to the donor's head width. Its hanging hair extends below
    # the collar, so anchor Vitzy's chin at the pilot-space neck origin.
    low, high = bounds(head)
    scale = np.ptp(points[:, 0]) / (high[0] - low[0])
    center = (low + high) / 2
    center[1] = low[1]
    fit = np.diag([scale, scale, scale, 1.])
    fit[:3, 3] = -scale * center
    mount_head(suit, neck, head, fit)
    # Keep the body at its fitted height when enlarging just the head around the chin.
    body_low, body_high = bounds(suit)
    doc['asset'].setdefault('extras', {})['roster_fit_height'] = body_high[1] - body_low[1]
    chin = np.linalg.solve(TITLE_TO_PILOT[:3].T, -TITLE_TO_PILOT[3])
    node = doc['nodes'][neck]
    node['scale'] = [VITZY_HEAD_SCALE] * 3
    node['translation'] = (chin * (1 - VITZY_HEAD_SCALE)).tolist()
    doc['asset'].setdefault('extras', {})['vitzy_body_mesh_reduction'] = apply_budget(suit, 'vitzy', 'body')
    return export_glb(suit)


def flight_suit(pilot, head):
    """Mount the ally on the animated uniform, replacing the donor head, jaw and tail."""
    suit = GLB((ROOT/'assets/characters/fox/title/body.glb').read_bytes())
    doc = suit.doc
    neck = next(i for i,n in enumerate(doc['nodes']) if n['name']=='limb_19')
    points = []
    for part in doc['meshes'][doc['nodes'][neck]['mesh']]['primitives']:
        xyz,_ = suit.primitive(neck,part)
        points.extend(to_pilot(xyz, 'title'))
    low, high = np.min(points,axis=0), np.max(points,axis=0)
    doc['nodes'][1].pop('mesh')  # original articulated jaw
    pelvis = doc['meshes'][doc['nodes'][21]['mesh']]
    pelvis['primitives'] = [p for p in pelvis['primitives']
                            if doc['materials'][p['material']]['name'] not in ('D_TITLE_602DB30', 'D_TITLE_60214F8')]
    forearms = next(m for m in doc['materials'] if m['name'] == 'D_TITLE_60214F8')
    fur = {'bill': (0.24,0.23,0.19), 'katt': (0.48,0.15,0.28)}
    forearms['pbrMetallicRoughness'] = {'baseColorFactor': [*fur[pilot], 1]}
    head_low, head_high = bounds(head)
    # The chin sits at the uniform collar.
    factor = min((high[1] - low[1]) / (head_high[1] - head_low[1]),
                 1.4 * (high[0] - low[0]) / (head_high[0] - head_low[0]))
    fit = np.diag([factor,factor,factor,1.])
    fit[:3,3] = (low+high)/2 - (head_low+head_high)/2*factor
    fit[1,3] = low[1] - 3 - head_low[1]*factor
    mount_head(suit, neck, head, fit)
    return export_glb(suit)


def mount_head(suit, neck, head, fit):
    doc = suit.doc
    title_to_pilot = np.eye(4)
    title_to_pilot[:3] = TITLE_TO_PILOT.T
    fit = np.linalg.inv(title_to_pilot) @ fit
    texture_base, image_base, material_base = (len(doc[k]) for k in ('textures','images','materials'))
    for img in head.doc['images']:
        view = head.doc['bufferViews'][img['bufferView']]
        start = view.get('byteOffset',0)
        suit.binary += bytes(-len(suit.binary)%4)
        offset = len(suit.binary)
        suit.binary += head.binary[start:start+view['byteLength']]
        doc['images'].append({'bufferView':len(doc['bufferViews']),'mimeType':img['mimeType']})
        doc['bufferViews'].append({'buffer':0,'byteOffset':offset,'byteLength':view['byteLength']})
    samplers = doc.setdefault('samplers', [])
    sampler_base = len(samplers)
    samplers.extend(copy.deepcopy(head.doc.get('samplers', [])))
    for texture in copy.deepcopy(head.doc['textures']):
        texture['source'] += image_base
        if 'sampler' in texture:
            texture['sampler'] += sampler_base
        doc['textures'].append(texture)
    for mat in copy.deepcopy(head.doc['materials']):
        tex = mat.get('pbrMetallicRoughness',{}).get('baseColorTexture')
        if tex is not None:
            tex['index'] += texture_base
        doc['materials'].append(mat)
    output = []
    for node, world in head.world_matrices().items():
        if 'mesh' not in head.doc['nodes'][node]:
            continue
        matrix = fit @ world
        for part in head.doc['meshes'][head.doc['nodes'][node]['mesh']]['primitives']:
            xyz,norm = head.primitive(node,part)
            uv = head.accessor(part['attributes']['TEXCOORD_0'])
            indices = head.accessor(part['indices']).ravel().astype(int) if 'indices' in part else np.arange(len(xyz))
            xyz = (np.c_[xyz,np.ones(len(xyz))] @ matrix.T)[:,:3]
            norm = norm @ np.linalg.inv(matrix[:3,:3])
            norm /= np.maximum(np.linalg.norm(norm,axis=1)[:,None],1e-8)
            output.append({'material':material_base+part['material'], 'attributes':{
                'POSITION':append_accessor(suit,xyz[indices],'VEC3'),
                'NORMAL':append_accessor(suit,norm[indices],'VEC3'),
                'TEXCOORD_0':append_accessor(suit,uv[indices],'VEC2')}})
    doc['nodes'][neck]['mesh'] = len(doc['meshes'])
    doc['meshes'].append({'primitives':output})


def models(pilot, portrait):
    if pilot == 'vitzy':
        head = vitzy_head()
        return vitzy_body(GLB(head)), head
    head = radio_head(pilot,portrait)
    return flight_suit(pilot, GLB(head)), head
