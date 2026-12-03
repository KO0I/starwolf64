#!/usr/bin/env python3
"""Build a faceted chameleon pilot from the supplied multiview character sheet."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import shutil
import zipfile
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from site_character_gfx import GLB
from site_character_kami import append_accessor
from site_character_panther import export_glb
from site_character_wolf import fitted_faces, front_at
from pose_portraits import render, bounds

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'assets/characters/chameleon-pilot'
REFERENCE = Path('/tmp/codex-remote-attachments/01a1e83b-bd10-7641-b087-738eca08d3a2/3E3B903C-C423-42AE-AC90-0357728B0FA7/1-Pasted-Image-1.jpg')
COLORS = {
    'green': (28, 174, 17), 'green_light': (48, 206, 20),
    'green_dark': (12, 82, 58), 'green_back': (13, 104, 51),
    'jaw': (189, 186, 142), 'jaw_dark': (127, 131, 112),
    'black': (27, 28, 34), 'vest': (36, 37, 43), 'glove': (18, 19, 25),
    'purple': (91, 21, 141), 'purple_dark': (58, 17, 91),
    'magenta': (154, 13, 104), 'scarf': (193, 12, 104),
    'silver': (175, 181, 192), 'silver_light': (207, 211, 219),
    'silver_dark': (106, 113, 125), 'belt': (82, 81, 76),
    'yellow': (255, 225, 24), 'eye_shadow': (25, 51, 13),
    'ivory_eye': (237, 236, 221), 'eye_pupil': (13, 15, 20),
    'pupil': (12, 14, 10), 'mouth': (39, 9, 26), 'tongue': (204, 38, 103),
}


class Model:
    def __init__(self):
        self.glb = SimpleNamespace(binary=b'', doc={
            'asset': {'version': '2.0', 'generator': 'Starship character-sheet reconstruction',
                      'extras': {'units': 'meters', 'front': '+Z', 'up': '+Y',
                                 'reference': 'reference.jpg', 'triangle_budget': 700}},
            'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [], 'meshes': [],
            'materials': [], 'accessors': [], 'bufferViews': [], 'buffers': [{'byteLength': 0}]})
        self.pivots = []
        self.materials = {}
        self.counts = {}
        self.node('Character', [0, 0, 0])

    def node(self, name, pivot, parent=0):
        index = len(self.glb.doc['nodes'])
        pivot = np.asarray(pivot, dtype=float)
        self.glb.doc['nodes'].append({'name': name, 'translation': (pivot-self.pivots[parent] if index else pivot).tolist()})
        self.pivots.append(pivot)
        if index:
            self.glb.doc['nodes'][parent].setdefault('children', []).append(index)
        return index

    def add(self, node, name, faces, color):
        faces = np.asarray(faces, dtype=float).reshape(-1, 3, 3)
        normals = np.cross(faces[:, 1]-faces[:, 0], faces[:, 2]-faces[:, 0])
        lengths = np.linalg.norm(normals, axis=1)
        if np.any(lengths < 1e-9):
            raise ValueError('Degenerate geometry in '+name)
        normals /= lengths[:, None]
        key = color
        if key not in self.materials:
            self.materials[key] = len(self.glb.doc['materials'])
            rgb = COLORS[key]
            self.glb.doc['materials'].append({'name': key, 'pbrMetallicRoughness': {
                'baseColorFactor': [*((v/255/12.92) if v/255 <= .04045 else ((v/255+.055)/1.055)**2.4 for v in rgb), 1], 'metallicFactor': .12 if key.startswith('silver') else 0,
                'roughnessFactor': .82}, 'doubleSided': False})
        position = append_accessor(self.glb, (faces-self.pivots[node]).reshape(-1, 3), 'VEC3')
        xyz = (faces-self.pivots[node]).reshape(-1, 3)
        self.glb.doc['accessors'][position].update(min=xyz.min(0).tolist(), max=xyz.max(0).tolist())
        primitive = {'attributes': {'POSITION': position,
            'NORMAL': append_accessor(self.glb, np.repeat(normals, 3, axis=0), 'VEC3'),
            'TEXCOORD_0': append_accessor(self.glb, np.zeros((len(faces)*3, 2)), 'VEC2')},
            'material': self.materials[key], 'mode': 4, 'extras': {'part': name}}
        target = self.glb.doc['nodes'][node]
        if 'mesh' not in target:
            target['mesh'] = len(self.glb.doc['meshes'])
            self.glb.doc['meshes'].append({'name': target['name'], 'primitives': []})
        self.glb.doc['meshes'][target['mesh']]['primitives'].append(primitive)
        self.counts[name] = self.counts.get(name, 0)+len(faces)

    def solid(self, node, name, vertices, polygons, color):
        vertices = np.asarray(vertices, dtype=float)
        center = vertices.mean(0)
        faces = []
        for polygon in polygons:
            for j in range(1, len(polygon)-1):
                face = vertices[[polygon[0], polygon[j], polygon[j+1]]].copy()
                if np.dot(np.cross(face[1]-face[0], face[2]-face[0]), face.mean(0)-center) < 0:
                    face = face[[0, 2, 1]]
                faces.append(face)
        self.add(node, name, faces, color)

    def rings(self, node, name, rings, color, caps=True):
        rings = np.asarray(rings)
        sides = len(rings[0])
        vertices = rings.reshape(-1, 3)
        polygons = []
        for i in range(len(rings)-1):
            for j in range(sides):
                k = (j+1) % sides
                polygons.append([i*sides+j, i*sides+k, (i+1)*sides+k, (i+1)*sides+j])
        if caps:
            polygons.extend([list(range(sides)), list(range((len(rings)-1)*sides, len(vertices)))])
        self.solid(node, name, vertices, polygons, color)

    def tube(self, node, name, path, radii, color, sides=4, flatten=1):
        path = np.asarray(path, dtype=float)
        rings = []
        for i, (point, radius) in enumerate(zip(path, radii)):
            direction = path[min(i+1, len(path)-1)]-path[max(i-1, 0)]
            direction /= np.linalg.norm(direction)
            u = np.cross(direction, [0, 0, 1.])
            if np.linalg.norm(u) < .01:
                u = np.cross(direction, [1., 0, 0])
            u /= np.linalg.norm(u)
            v = np.cross(direction, u)
            angles = np.arange(sides)*2*np.pi/sides+np.pi/4
            rings.append([point+radius*(np.cos(a)*u+np.sin(a)*v*flatten) for a in angles])
        # Orient curved segments locally; their normals need not point away from one global center.
        faces = []
        for a, b in zip(rings, rings[1:]):
            center = (np.mean(a, 0)+np.mean(b, 0))/2
            for j in range(sides):
                k = (j+1) % sides
                for face in (np.array([a[j], b[j], b[k]]), np.array([a[j], b[k], a[k]])):
                    if np.dot(np.cross(face[1]-face[0], face[2]-face[0]), face.mean(0)-center) < 0:
                        face = face[[0, 2, 1]]
                    faces.append(face)
        for ring, reverse in ((rings[0], True), (rings[-1], False)):
            for j in range(1, sides-1):
                face = np.array([ring[0], ring[j], ring[j+1]])
                end = path[0]-path[1] if reverse else path[-1]-path[-2]
                if np.dot(np.cross(face[1]-face[0], face[2]-face[0]), end) < 0:
                    face = face[[0, 2, 1]]
                faces.append(face)
        self.add(node, name, faces, color)

    def patch(self, node, name, points, color):
        points = np.asarray(points, dtype=float)
        faces = [points[[0, j, j+1]] for j in range(1, len(points)-1)]
        faces = np.asarray(faces)
        for face in faces:
            if np.cross(face[1]-face[0], face[2]-face[0])[2] < 0:
                face[[1, 2]] = face[[2, 1]]
        self.add(node, name, faces, color)


def ellipse(y, rx, rz, cx=0, cz=0, sides=6):
    angles = np.arange(sides)*2*np.pi/sides+np.pi/6
    return [[cx+rx*np.cos(a), y, cz+rz*np.sin(a)] for a in angles]


def build_head(opening=0):
    m = Model()
    neck_parent = 0
    head = m.node('Head', [0, 1.40, -.035], neck_parent)
    tip = [0, 2.08, -.035]
    # Freeze the lower junction before tightening the crown angle. The muzzle
    # keeps its existing slope, width and projection from the red outline.
    old_nose = np.array([0, 1.49, .37])
    old_right = np.array([.35, 1.585, .035])
    bridge_y = 1.66
    def at_bridge(point):
        t = (bridge_y-tip[1])/(point[1]-tip[1])
        return np.asarray(tip)+(point-np.asarray(tip))*t
    bridge, shoulder = at_bridge(old_nose), at_bridge(old_right)
    def lower_face(points):
        # Resize the projecting lower face along its local width and forward axes.
        return np.asarray(points, dtype=float)*[.90, 1., .70]
    nose = lower_face([0, 1.49, .56])
    right, left = lower_face([[.44, 1.55, .095], [-.44, 1.55, .095]])
    back = [0, 1.565, -.255*1.15]
    half_width = (right[0]-left[0])/2
    base_y = right[1]
    half_angle = math.atan2(half_width, tip[1]-base_y)
    tip[1] = base_y+half_width/math.tan(half_angle*.90)
    vertices = np.array([tip, bridge, shoulder, back, shoulder*[-1,1,1], nose, right, left])
    for name, polygon, color in (
        ('forehead_bright', [0, 1, 2], 'green_light'), ('forehead_shadow', [0, 4, 1], 'green_dark'),
        ('muzzle_bright', [1, 5, 6, 2], 'green_light'), ('muzzle_shadow', [1, 4, 7, 5], 'green_dark'),
        ('crown_right', [0, 2, 6, 3], 'green_back'), ('crown_left', [0, 3, 7, 4], 'green'),
        ('skull_base_right', [5, 3, 6], 'green_dark'), ('skull_base_left', [5, 7, 3], 'green_dark')):
        m.solid(head, name, vertices, [polygon], color)
    m.solid(head, 'rear_throat', [right, back, left, [0, 1.37, -.09]],
            [[0, 1, 3], [1, 2, 3], [0, 3, 2], [0, 2, 1]], 'green_dark')
    host = np.array([vertices[[0, 1, 2]], vertices[[0, 4, 1]]])
    muzzle_host = np.array([vertices[ids] for ids in ([1,5,6],[1,6,2],[1,4,7],[1,7,5])])
    for face in host:
        if np.cross(face[1]-face[0], face[2]-face[0])[2] < 0:
            face[[1, 2]] = face[[2, 1]]
    for face in muzzle_host:
        if np.cross(face[1]-face[0], face[2]-face[0])[2] < 0:
            face[[1, 2]] = face[[2, 1]]

    def front_faces(faces):
        faces = np.asarray(faces, dtype=float)
        for face in faces:
            if np.cross(face[1]-face[0], face[2]-face[0])[2] < 0:
                face[[1, 2]] = face[[2, 1]]
        return faces

    # The eye turrets are real convex surfaces embedded in the skull, with a
    # curved ivory lower band and a solid green upper half-lid.
    radius, eye_y, eye_x = .072, 1.735, .145
    angles = np.linspace(-np.pi/2, np.pi/2, 7)
    for side, label in ((-1, 'right'), (1, 'left')):
        green = 'green' if side > 0 else 'green_dark'
        def eye_point(u, v, lift=0):
            x, y = side*eye_x+u, eye_y+v
            z = front_at(host, x, y)
            if z is None:
                raise ValueError('Eye mount leaves the skull facet')
            depth = math.sqrt(max(0, radius*radius-u*u-v*v))*.92
            return np.array([x+side*.25*depth, y, z+.003+depth+lift])
        def row(value):
            result=[]
            for a in angles:
                v = value(a) if callable(value) else value
                u = math.sqrt(radius*radius-v*v)*math.sin(a)
                result.append(eye_point(u, v))
            return np.asarray(result)
        lower = row(lambda a: .004-.038*math.cos(a))
        upper = row(.008)
        crown = row(.048)
        bottom, top = eye_point(0, -radius), eye_point(0, radius)
        def bridge(a, b):
            faces=[]
            for j in range(len(angles)-1):
                faces.extend([[a[j],a[j+1],b[j+1]],[a[j],b[j+1],b[j]]])
            return front_faces(faces)
        m.add(head, label+'_eye_lower_turret', front_faces([[bottom,lower[j],lower[j+1]] for j in range(len(angles)-1)]), green)
        m.add(head, label+'_ivory_sclera', bridge(lower, upper), 'ivory_eye')
        m.add(head, label+'_eye_upper_lid', np.concatenate([bridge(upper,crown),
            front_faces([[crown[j],crown[j+1],top] for j in range(len(angles)-1)])]), green)
        outline=[(-.015,.008),(.015,.008),(.018,-.004),(.012,-.020),(0,-.026),(-.012,-.020),(-.018,-.004)]
        pupil = np.array([eye_point(u-side*.004,v,.002) for u,v in outline])
        m.add(head,label+'_round_pupil',front_faces([pupil[[0,j,j+1]] for j in range(1,len(pupil)-1)]),'eye_pupil')
        nostril = np.array([(side*x*.90,y) for x,y in [(.017,1.558),(.032,1.549),(.030,1.537),(.016,1.542)]])
        m.add(head, label+'_nostril', fitted_faces(muzzle_host,nostril,.004), 'pupil')
    for name, ambient in (('ivory_eye',.88),('eye_pupil',1.)):
        m.glb.doc['materials'][m.materials[name]]['extras']={'ambient':ambient,'runtime_vertex_precision':8}

    m.patch(head, 'mouth_cavity', lower_face([[-.33,1.535,.16],[0,1.488,.562],[.33,1.535,.16],[0,1.399,.31]]), 'mouth')
    jaw = m.node('Jaw', lower_face([0, 1.53, -.10]), head)
    jv = lower_face([[-.355,1.552,.16],[0,1.489,.561],[.355,1.552,.16],
          [-.26,1.425,.13],[0,1.394,.35],[.26,1.425,.13],[0,1.53,-.10]])
    m.solid(jaw, 'cream_jaw', jv, [[0,1,4,3],[1,2,5,4],[0,3,6],[2,6,5],[3,4,5,6],[0,6,2,1]], 'jaw')
    m.patch(jaw, 'tongue', lower_face([[-.07,1.523,.39],[0,1.503,.49],[.07,1.523,.39],[0,1.538,.30]]), 'tongue')
    if opening:
        m.glb.doc['nodes'][jaw]['rotation'] = [math.sin(opening/2), 0, 0, math.cos(opening/2)]
    if not opening:
        times = append_accessor(m.glb, [[0], [.12], [.24], [.38], [.52], [.66], [.80]], 'SCALAR')
        m.glb.doc['accessors'][times].update(min=[0], max=[.8])
        angles = [0, .19, .04, .32, .03, .21, 0]
        output = append_accessor(m.glb, [[math.sin(a/2), 0, 0, math.cos(a/2)] for a in angles], 'VEC4')
        m.glb.doc['animations'] = [{'name': 'Talk', 'samplers': [{'input': times, 'output': output, 'interpolation': 'LINEAR'}],
                                   'channels': [{'sampler': 0, 'target': {'node': jaw, 'path': 'rotation'}}]}]
        times = append_accessor(m.glb, [[0], [1.2], [2.4]], 'SCALAR')
        m.glb.doc['accessors'][times].update(min=[0], max=[2.4])
        output = append_accessor(m.glb, [[0, math.sin(a/2), 0, math.cos(a/2)] for a in [0, .035, 0]], 'VEC4')
        m.glb.doc['animations'].append({'name': 'Idle', 'samplers': [{'input': times, 'output': output, 'interpolation': 'LINEAR'}],
                                       'channels': [{'sampler': 0, 'target': {'node': head, 'path': 'rotation'}}]})
    return m


def verify(path):
    g = GLB(path.read_bytes())
    triangles = 0
    world = g.world_matrices()
    for i, node in enumerate(g.doc['nodes']):
        if 'mesh' not in node:
            continue
        assert i in world
        for p in g.doc['meshes'][node['mesh']]['primitives']:
            xyz, normals = g.primitive(i, p)
            assert len(xyz) % 3 == 0
            assert np.isfinite(xyz).all()
            assert np.allclose(np.linalg.norm(normals, axis=1), 1, atol=1e-5)
            faces = xyz.reshape(-1, 3, 3)
            cross = np.cross(faces[:, 1]-faces[:, 0], faces[:, 2]-faces[:, 0])
            assert np.all(np.linalg.norm(cross, axis=1) > 1e-9)
            assert np.all(np.sum(cross*normals[::3], axis=1) > 0)
            triangles += len(xyz)//3
    assert triangles <= 700, triangles
    for animation in g.doc.get('animations', []):
        for sampler in animation['samplers']:
            times = g.accessor(sampler['input']).ravel()
            output = g.accessor(sampler['output'])
            assert len(times) == len(output) and np.all(np.diff(times) > 0)
            if output.shape[1] == 4:
                assert np.allclose(np.linalg.norm(output, axis=1), 1, atol=1e-5)
    lo, hi = bounds(g)
    return {'triangles': triangles, 'nodes': len(g.doc['nodes']),
            'bounds_meters': [lo.tolist(), hi.tolist()],
            'animations': [a['name'] for a in g.doc.get('animations', [])],
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def picture(g, yaw, size=(440, 640), head=False):
    lo, hi = bounds(g)
    center = (lo+hi)/2
    extent = (hi-lo)/2
    extent[0] = max(extent[0]*1.18, .48 if not head else .40)
    extent[1] *= 1.10
    foreground = render(g, yaw=yaw, size=(size[0]*2, size[1]*2), reference=(center-extent, center+extent))
    foreground = foreground.resize(size, Image.Resampling.LANCZOS)
    background = Image.new('RGBA', size, (18, 22, 32, 255))
    background.alpha_composite(foreground)
    return background.convert('RGB')


def previews(comparison_before=None):
    body = GLB((OUT/'body.glb').read_bytes())
    picture(body, -25, (900, 1200)).save(OUT/'preview.png')
    sheet = Image.new('RGB', (1440, 1320), (18, 22, 32))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=22)
    draw.text((30, 20), 'CHAMELEON PILOT  /  MODEL VIEWS', font=font, fill=(218, 219, 229))
    for i, (label, yaw) in enumerate([('FRONT', 0), ('THREE-QUARTER', -35), ('LEFT', -90), ('BACK', 180), ('RIGHT', 90), ('REAR THREE-QUARTER', 145)]):
        x, y = (i % 3)*480, 65+(i//3)*620
        sheet.paste(picture(body, yaw, (480, 570)), (x, y))
        draw.text((x+28, y+572), label, font=font, fill=(170, 153, 200))
    sheet.save(OUT/'views.png')
    head = GLB((OUT/'head.glb').read_bytes())
    head_views = Image.new('RGB', (1600, 960), (18,22,32))
    head_draw = ImageDraw.Draw(head_views)
    for i,(label,yaw) in enumerate([('FRONT',0),('FRONT LEFT',-45),('LEFT',-90),('REAR LEFT',-135),
                                   ('BACK',180),('REAR RIGHT',135),('RIGHT',90),('FRONT RIGHT',45)]):
        x,y=(i%4)*400,(i//4)*480
        head_views.paste(picture(head,yaw,(400,440),True),(x,y))
        head_draw.text((x+20,y+446),label,font=font,fill=(206,196,222))
    head_views.save(OUT/'head-views.png')
    before_path=comparison_before or ROOT/'build/chameleon-head-style/before-head.glb'
    if before_path.exists():
        before=GLB(before_path.read_bytes())
        common_low=np.minimum(bounds(before)[0],bounds(head)[0])
        common_high=np.maximum(bounds(before)[1],bounds(head)[1])
        center=(common_low+common_high)/2
        extent=(common_high-common_low)/2*1.12
        extent[0]=max(extent[0],.42)
        comparison=Image.new('RGB',(1600,960),(18,22,32))
        d=ImageDraw.Draw(comparison)
        for row,(name,model) in enumerate([('PREVIOUS',before),('UPDATED',head)]):
            d.text((20,row*480+12),name,font=font,fill=(225,225,235))
            for col,yaw in enumerate((0,-35,-90,180)):
                sprite=render(model,yaw=yaw,size=(800,800),reference=(center-extent,center+extent))
                sprite=sprite.resize((400,400),Image.Resampling.LANCZOS)
                tile=Image.new('RGBA',(400,400),(18,22,32,255));tile.alpha_composite(sprite)
                comparison.paste(tile.convert('RGB'),(col*400,row*480+50))
        comparison.save(OUT/'head-style-comparison.png')
    expressions = Image.new('RGB', (1440, 520), (18, 22, 32))
    draw = ImageDraw.Draw(expressions)
    for i, (label, name) in enumerate([('CLOSED', 'head.glb'), ('TALK / AJAR', 'head-ajar.glb'), ('OPEN', 'head-open.glb')]):
        expressions.paste(picture(GLB((OUT/name).read_bytes()), 0, (480, 470), True), (i*480, 0))
        draw.text((i*480+28, 480), label, font=font, fill=(206, 196, 222))
    expressions.save(OUT/'expressions.png')
    frames = [picture(body, a, (320, 460)) for a in range(0, 360, 15)]
    frames[0].save(OUT/'turntable.gif', save_all=True, append_images=frames[1:], duration=90, loop=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--comparison-before', type=Path, help='Previous head GLB for the comparison preview')
    args = parser.parse_args()
    if args.check:
        from assemble_chameleon_pilot import verify_assembly
        report = json.loads((OUT/'verification.json').read_text())
        assert verify_assembly(OUT/'body.glb') == report['donor_verification']
        for name, expected in report['models'].items():
            assert verify(OUT/name) == expected, name
        assert hashlib.sha256((OUT/'reference.jpg').read_bytes()).hexdigest() == report['reference_sha256']
        for name,digest in report.get('head_reference_sha256',{}).items():
            assert hashlib.sha256((OUT/name).read_bytes()).hexdigest() == digest
        print(json.dumps(report, indent=2))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    if REFERENCE.exists() and not (OUT/'reference.jpg').exists():
        shutil.copyfile(REFERENCE, OUT/'reference.jpg')
    from assemble_chameleon_pilot import assemble, verify_assembly
    body, provenance = assemble(build_head())
    for filename, model in [('body.glb', body), ('head.glb', build_head()),
                            ('head-ajar.glb', build_head(.17)), ('head-open.glb', build_head(.34))]:
        (OUT/filename).write_bytes(export_glb(model.glb))
    report = {'reference_sha256': hashlib.sha256((OUT/'reference.jpg').read_bytes()).hexdigest(),
              'models': {name: verify(OUT/name) for name in ['body.glb', 'head.glb', 'head-ajar.glb', 'head-open.glb']},
              'head_reference_sha256': {name:hashlib.sha256((OUT/name).read_bytes()).hexdigest() for name in ('head-style-sheet.jpg','head-profile-reference.jpg')},
              'head_style': 'Broad projecting lower muzzle with a separate slope below the rounded half-lidded eye turrets',
              'lower_face_adjustment': {'width_scale': .90, 'forward_scale': .70},
              'upper_triangle_adjustment': {'apex_angle_scale': .90, 'base': 'fixed lower cheek corners'},
              'rear_head_adjustment': {'backward_scale': 1.15},
              'body_parts': body.counts, 'rig': 'Original Falco rigid hierarchy and animations, with articulated sheet head and jaw',
              'donor_assembly': provenance, 'donor_verification': verify_assembly(OUT/'body.glb'),
              'runtime_installed': False}
    (OUT/'verification.json').write_text(json.dumps(report, indent=2)+'\n')
    previews(args.comparison_before)
    (OUT/'README.md').write_text(
        '# Chameleon pilot from the supplied sheet\n\n'
        'A new standalone model assembled from Falco body geometry, Panther hands recolored green, silver Panther boots, and a 35% larger Kami spiral tail in green and yellow. '
        'The supplied sheet supplies the tall faceted green head with a broad projecting lower muzzle, bulging half-lidded eyes with ivory whites and round pupils, and a shallow cream hinged jaw. The two head-style references are head-style-sheet.jpg and head-profile-reference.jpg. The outfit retains the '
        'purple collar and sleeves, magenta scarf, dark flight suit, and silver shoulder armor and boots. '
        'The source sheet is reference.jpg. Hidden surfaces are reconstructed from its side and rear views.\n\n'
        f'body.glb has {report["models"]["body.glb"]["triangles"]} triangles, below the sheet target of 700. '
        'Falco torso and limb geometry, hierarchy, pivots, and original animation clips are retained; Panther supplies the hands and boots. '
        'Idle and Talk are glTF animation clips. The limbs are separate rigid meshes, without a weighted skin. '
        'head.glb is the closed cockpit head; head-ajar.glb and head-open.glb contain the other mouth poses. '
        'All models use flat normals and embedded solid-color materials. +Y is up, +Z is forward, dimensions are in meters.\n\n'
        'preview.png, views.png, expressions.png, and turntable.gif are rendered from the exported GLBs. '
        'verification.json records geometry counts, animation checks, and file hashes. '
        'Rebuild with `python3 -B tools/create_chameleon_pilot.py`; verify with '
        '`python3 -B tools/create_chameleon_pilot.py --check`. '
        'These editable source assets also feed Leon in tools/roster_assets.py. Rebuild that archive to refresh the in-game roster. '
        'No existing character or game resource is replaced. Retain the included CREDITS.md and README_TheRegressor.txt when distributing donor-derived assets.\n')
    from package_site_characters import DEFAULT
    with zipfile.ZipFile(DEFAULT) as source:
        for name in ('CREDITS.md', 'README_TheRegressor.txt'):
            (OUT/name).write_bytes(source.read(name))
    with zipfile.ZipFile(OUT/'chameleon-pilot.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(OUT.iterdir()):
            if path.is_file() and path.suffix != '.zip':
                archive.write(path, 'chameleon-pilot/'+path.name)
        archive.write(Path(__file__), 'chameleon-pilot/create_chameleon_pilot.py')
        archive.write(ROOT/'tools/assemble_chameleon_pilot.py', 'chameleon-pilot/assemble_chameleon_pilot.py')
    print(json.dumps(report, indent=2))
    print(OUT/'preview.png')


if __name__ == '__main__':
    main()
