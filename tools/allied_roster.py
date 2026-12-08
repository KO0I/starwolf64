"""Selectable ally character models derived from the game's radio art and Vitzy's cockpit rig."""
import copy
import io
from pathlib import Path
from types import SimpleNamespace
import zipfile

import numpy as np
from PIL import Image

from crew_portraits import decode_rgba16, encode_rgba16
from pose_portraits import bounds, render
from site_character_gfx import GLB
from site_character_kami import append_accessor
from site_character_panther import export_glb
from site_character_wolf import TITLE_TO_PILOT, to_pilot


ROOT = Path(__file__).resolve().parents[1]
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
    with zipfile.ZipFile(ROOT/'assets/characters/starwolf64-character-assets.zip') as pack:
        return pack.read('heads/vitzy/head.glb')


def vitzy_frames(header):
    head = GLB(vitzy_head())
    talk = next(a for a in head.doc['animations'] if a['name'] == 'Talking')
    jaw = next(c for c in talk['channels'] if head.doc['nodes'][c['target']['node']]['name'] == 'Jaw_talk')
    sampler = talk['samplers'][jaw['sampler']]
    poses = head.accessor(sampler['output'])
    bbox = bounds(head)
    frames = []
    for scale in (poses[0], poses[np.argmax(np.linalg.norm(poses - poses[0], axis=1))]):
        head.doc['nodes'][jaw['target']['node']]['scale'] = scale.tolist()
        portrait = render(head, yaw=-8, size=(220,220), reference=bbox)
        # The model atlas already uses display-space colors. Undo the preview
        # renderer's display transfer so the HUD retains Vitzy's magenta fur.
        rgba = np.array(portrait)
        rgba[:, :, :3] = np.rint(255 * (rgba[:, :, :3] / 255) ** 2).astype(np.uint8)
        face = Image.fromarray(rgba).crop((52, 62, 169, 179))
        background = Image.new('RGBA', (44,44), (147, 61, 131, 255))
        for y in range(1, 43):
            background.paste((30 + y // 3, 20 + y // 5, 39 + y // 3, 255), (1, y, 43, y + 1))
        background.alpha_composite(face.resize((42,42), Image.Resampling.LANCZOS), (1,1))
        frames.append(header + encode_rgba16(background))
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
    fur = {'bill': (0.24,0.23,0.19), 'katt': (0.48,0.15,0.28), 'vitzy': (0.95,0.76,0.78)}
    forearms['pbrMetallicRoughness'] = {'baseColorFactor': [*fur[pilot], 1]}
    head_low, head_high = bounds(head)
    # The chin sits at the uniform collar. Vitzy's wide frills can overhang
    # the shoulder silhouette without lifting her chin out of the collar.
    factor = min((high[1] - low[1]) / (head_high[1] - head_low[1]),
                 1.4 * (high[0] - low[0]) / (head_high[0] - head_low[0]))
    fit = np.diag([factor,factor,factor,1.])
    fit[:3,3] = (low+high)/2 - (head_low+head_high)/2*factor
    fit[1,3] = low[1] - 3 - head_low[1]*factor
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
    for texture in head.doc['textures']:
        doc['textures'].append({'source':image_base + texture['source']})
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
    return export_glb(suit)


def models(pilot, portrait):
    head = vitzy_head() if pilot=='vitzy' else radio_head(pilot,portrait)
    return flight_suit(pilot, GLB(head)), head
