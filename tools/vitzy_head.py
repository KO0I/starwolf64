#!/usr/bin/env python3
"""Build Vitzy's cartridge cockpit sculpt, its hand-mapped atlas, and speaking jaw."""
import io
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageDraw

from site_character_kami import append_accessor
from site_character_panther import export_glb


ROOT = Path(__file__).resolve().parents[1]
HEAD = ROOT / 'assets/characters/vitzy/head.glb'
# The left half is the amphibian face. The upper right is one mirrored gill fan.
# The remaining texels supply a continuous band for the scalloped hair and small
# color chips for the lips, chin, gill backs and cowlick.
SCALE = 8
W, H = 64, 32
SKIN = (240, 181, 202)
HAIR = (190, 37, 137)
SHADOW = (106, 34, 96)
PEACH = (253, 179, 134)
CHIPS = [SKIN, HAIR, SHADOW, PEACH, (208, 123, 114), (79, 28, 56),
         (229, 139, 159), (246, 186, 196)]
ANGLES = (0, 30, 60, 102, 180, 258, 300, 330)


def face_xy(x, y):
    return (15.8 + .183*x, 1 + (232-y)*.239)


def fan_xy(x, y):
    return (32.4+(x-58)*.362, .7+(253-y)*.199)


def atlas():
    image = Image.new('RGB',(W*SCALE,H*SCALE),SKIN)
    art = ImageDraw.Draw(image)

    def polygon(points, paint, mapping):
        art.polygon([(round(x*SCALE),round(y*SCALE)) for x,y in (mapping(*p) for p in points)],fill=paint)

    def face(points, paint, side=1):
        polygon([(side*x,y) for x,y in points],paint,face_xy)

    def eye(points, paint, side=1):
        transformed = [(x, 185 + (y-185)*1.55) for x,y in points]
        face(transformed, paint, side)

    for s in (-1,1):
        # The visible brow, orbital shadow and iris sit on the eye ring of the mesh.
        eye([(9,198),(24,211),(49,209),(68,199),(64,194),(45,199),(18,193)],(186,111,147),s)
        eye([(12,190),(22,198),(44,201),(58,196),(61,191),(50,176),(29,174),(17,180)],(62,23,56),s)
        eye([(16,189),(24,193),(46,197),(55,194),(52,187),(44,180),(30,179),(21,182)],(221,239,223),s)
        eye([(27,194),(43,196),(46,192),(42,181),(33,179),(28,181),(24,187)],(218,24,102),s)
        eye([(30,194),(39,195),(41,191),(38,184),(34,182),(29,185)],(30,14,29),s)
        eye([(28,192),(34,194),(34,189),(29,188)],(250,251,228),s)
        eye([(11,196),(28,202),(49,205),(65,202),(61,198),(50,199),(29,197),(14,191)],(110,45,98),s)
        eye([(55,181),(64,185),(60,179),(49,174)],(220,149,175),s)
        face([(44,164),(49,165),(50,162),(45,161)],(176,106,135),s)
        face([(55,170),(59,171),(60,168),(55,167)],(186,113,143),s)
        face([(15,158),(11,161),(6,159),(8,156)],(148,91,120),s)
    polygon([(58,253),(144,253),(144,145),(58,145)],PEACH,fan_xy)
    for shape in (
        [(69,186),(75,215),(121,247),(104,222),(92,213),(81,198)],
        [(70,182),(92,201),(133,204),(118,192),(87,186)],
        [(68,174),(88,178),(118,163),(108,158),(87,166)],
    ):
        polygon(shape,(226,104,158),fan_xy)
    for shape in (
        [(70,183),(80,206),(111,234),(89,207)],
        [(71,179),(91,193),(122,199),(91,189)],
        [(72,176),(92,174),(110,164),(90,171)],
    ):
        polygon(shape,(164,58,125),fan_xy)
    # Longitudinal hair locks keep their pigment variation on every side of the bob.
    for x in range(32,64):
        shade = .87 + .13*math.cos((x-32)*math.pi*6/31)
        art.rectangle((x*SCALE,23*SCALE,(x+1)*SCALE-1,28*SCALE-1),
                      fill=tuple(round(v*shade) for v in HAIR))
    for i, color in enumerate(CHIPS):
        art.rectangle(((32+i*4)*SCALE,28*SCALE,(36+i*4)*SCALE-1,32*SCALE-1),fill=color)
    stream = io.BytesIO()
    image.resize((W,H),Image.Resampling.LANCZOS).save(stream,format='PNG')
    return stream.getvalue()


def chip(i):
    return np.array([(34+i*4)/W,30/H])


def mapped(project):
    return lambda p: np.asarray(project(p[0],p[1])) / (W,H)


class Surface:
    def __init__(self):
        self.faces=[]

    def triangle(self, a, b, c, outward, uv):
        points=np.asarray([a,b,c],dtype=float)
        if np.dot(np.cross(points[1]-points[0],points[2]-points[0]),outward)<0:
            points=points[[0,2,1]]
        coords=np.asarray([uv(p) for p in points])
        self.faces.append((points,coords))

    def belt(self, low, high, origin, uv):
        for i in range(len(low)):
            n=(i+1)%len(low)
            for tri in ((low[i],low[n],high[i]),(high[i],low[n],high[n])):
                normal=np.mean(tri,axis=0)-origin
                self.triangle(*tri,normal,uv)

    def cap(self, ring, tip, outward, uv):
        for i,p in enumerate(ring):
            self.triangle(p,ring[(i+1)%len(ring)],tip,outward,uv)

    def mesh(self, glb, name, smooth, pivot=(0,0,0)):
        # Blend each triangle's normal with the shared vertex normal, preserving
        # broad facial planes and the ridges of the frills at cockpit resolution.
        averages={}
        face_normals=[]
        for tri,_ in self.faces:
            normal=np.cross(tri[1]-tri[0],tri[2]-tri[0])
            normal/=np.linalg.norm(normal)
            face_normals.append(normal)
            for p in tri:
                key=tuple(p)
                averages[key]=averages.get(key,0)+normal
        positions=[]; normals=[]; coords=[]
        for (tri,tex),flat in zip(self.faces,face_normals):
            for p,uv in zip(tri,tex):
                n=averages[tuple(p)]
                n=flat*(1-smooth)+n/np.linalg.norm(n)*smooth
                normals.append(n/np.linalg.norm(n));positions.append(p-pivot);coords.append(uv)
        attrs={key:append_accessor(glb,data,kind) for key,data,kind in (
            ('POSITION',positions,'VEC3'),('NORMAL',normals,'VEC3'),('TEXCOORD_0',coords,'VEC2'))}
        pos=glb.doc['accessors'][attrs['POSITION']]
        pos['min']=np.min(positions,axis=0).tolist(); pos['max']=np.max(positions,axis=0).tolist()
        glb.doc['meshes'].append({'name':name,'primitives':[{'material':0,'attributes':attrs}]})
        return len(glb.doc['meshes'])-1


def skull():
    mesh=Surface()
    rings=[]
    for level,(radius,y,front,back) in enumerate(((56,148,60,-44),(67,161,66,-56),
                                                 (74,193,53,-56),(63,221,45,-50))):
        ring=[]
        for theta in map(math.radians,ANGLES):
            c,s=math.cos(theta),math.sin(theta)
            ring.append((s*radius,y+(7*(1-c) if level==0 else 0),-8+c*(front+8 if c>=0 else -back-8)))
        rings.append(ring)
    for bottom,top in zip(rings,rings[1:]):
        for i in range(len(bottom)):
            n=(i+1)%len(bottom)
            # Project Vitzy's facial markings only onto her front-facing skin.
            uv=mapped(face_xy) if bottom[i][2]+bottom[n][2]>-12 else lambda p:chip(0)
            for tri in ((bottom[i],bottom[n],top[i]),(top[i],bottom[n],top[n])):
                mesh.triangle(*tri,np.mean(tri,axis=0)-(0,185,-8),uv)
    mesh.cap(rings[-1],(0,242,-5),(0,1,0),lambda p:chip(0))
    mesh.cap(rings[0],(0,147,0),(0,-1,0),lambda p:chip(5))
    return mesh


def bob():
    mesh=Surface()
    # The height of the hem describes individual bangs at the brow, long side
    # locks at the cheeks, then a higher nape. Each lock follows the skull in Z.
    half=[(0,191,1.),(13,209,1.),(31,197,1.),(48,207,1.02),(64,129,1.04),
          (81,143,1.00),(104,144,1.),(138,139,1.),(180,134,.95)]
    profile=half+[(360-a,y,d) for a,y,d in half[-2:0:-1]]
    rim=[];shoulder=[]
    for a,y,scale in profile:
        t=math.radians(a)
        x,z=math.sin(t),math.cos(t)
        rim.append((scale*79*x,y, -6+scale*z*(75 if z>0 else 74)))
        shoulder.append((70*x,229-5*max(-z,0),-8+62*z))
    def hair_uv(p):
        t=abs(math.atan2(p[0],p[2]+6))/math.pi
        return ((33+29*t)/W,25/H)
    mesh.belt(rim,shoulder,np.array((0,187,-6)),hair_uv)
    mesh.cap(shoulder,(0,253,-15),(0,1,0),hair_uv)
    # Underside closes across the hidden center, leaving visible taper at the tips.
    mesh.cap(rim,(0,171,-8),(0,-1,0),lambda p:chip(2))
    return mesh


def gill(side):
    mesh=Surface()
    outline=[(66,199),(87,238),(117,253),(132,246),(124,226),
             (113,214),(135,215),(141,209),(132,195),(111,184),
             (122,161),(109,154),(77,165)]
    edge=[(side*x,y,-17-.33*(x-65)-.10*(y-180)) for x,y in outline]
    ridge=(side*82,193,1);back=(side*91,194,-48)
    uv=lambda p: np.asarray(fan_xy(abs(p[0]),p[1]))/(W,H)
    for i,a in enumerate(edge):
        b=edge[(i+1)%len(edge)]
        mesh.triangle(a,b,ridge,(0,0,1),uv)
        mesh.triangle(a,b,back,(0,0,-1),lambda p:chip(4))
    return mesh


def jaw():
    mesh=Surface()
    # A short articulated chin cups the muzzle. Its dark upper surface becomes
    # visible when the lower lip drops on the Talking clip.
    edge=[(0,147,61),(34,149,53),(53,155,30),(45,149,-6),
          (0,139,-30),(-45,149,-6),(-53,155,30),(-34,149,53)]
    lower=[(0,128,43),(30,131,18),(0,135,-14),(-30,131,18)]
    chin=(0,124,19)
    for i,a in enumerate(edge):
        mesh.triangle(a,edge[(i+1)%8],(0,142,8),(0,1,0),lambda p:chip(5))
    for i,l in enumerate(lower):
        a,b,c = (edge[(i*2+j)%8] for j in range(3))
        n = lower[(i+1)%4]
        for tri in ((a,b,l),(b,n,l),(b,c,n)):
            mesh.triangle(*tri,np.mean(tri,axis=0)-(0,154,5),lambda p:chip(7))
        mesh.triangle(l,n,chin,(0,-1,0),lambda p:chip(6))
    return mesh


def cowlick():
    mesh=Surface()
    outline=[(-11,244,-21),(-9,258,-22),(0,269,-25),(17,274,-34),
             (8,261,-30),(11,243,-11)]
    mesh.cap(outline,(0,254,-12),(0,0,1),lambda p:chip(1))
    mesh.cap(outline,(0,254,-31),(0,0,-1),lambda p:chip(2))
    return mesh


def main():
    png=atlas()
    glb=SimpleNamespace(binary=png,doc={'asset':{'version':'2.0','generator':'Starwolf64 cockpit sculpt'},
        'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'name':'Vitzy','children':[]}],'meshes':[],
        'materials':[{'name':'Vitzy cockpit atlas','pbrMetallicRoughness':{
            'baseColorTexture':{'index':0},'metallicFactor':0,'roughnessFactor':1},
            'extras':{'ambient':.32}}],
        'images':[{'mimeType':'image/png','bufferView':0}],'textures':[{'source':0,'sampler':0}],
        'samplers':[{'magFilter':9728,'minFilter':9728,'wrapS':33071,'wrapT':33071}],
        'buffers':[{'byteLength':len(png)}],'bufferViews':[{'buffer':0,'byteLength':len(png)}],'accessors':[]})
    pieces=[('Skull',skull(),.73),('Bob and bangs',bob(),.58),('Left gill',gill(-1),.20),
            ('Right gill',gill(1),.20),('Crown tuft',cowlick(),.30),('Jaw_talk',jaw(),.65)]
    for name,surface,smoothing in pieces:
        pivot=np.array((0,172,0) if name=='Jaw_talk' else (0,0,0))
        node={'name':name,'mesh':surface.mesh(glb,name,smoothing,pivot)}
        if pivot.any():node['translation']=pivot.tolist()
        index=len(glb.doc['nodes'])
        glb.doc['nodes'][0]['children'].append(index)
        glb.doc['nodes'].append(node)
    times=append_accessor(glb,[[0],[.12],[.27]],'SCALAR')
    glb.doc['accessors'][times].update(min=[0],max=[.27])
    jaw_motion=append_accessor(glb,[(1,1,1),(1,1.32,1),(1,1,1)],'VEC3')
    glb.doc['animations']=[{'name':'Talking','samplers':[{'input':times,'output':jaw_motion,'interpolation':'LINEAR'}],
                            'channels':[{'sampler':0,'target':{'node':len(pieces),'path':'scale'}}]}]
    triangles=sum(len(mesh.faces) for _,mesh,_ in pieces)
    if triangles>216:raise ValueError(f'{triangles} exceeds the cockpit budget')
    HEAD.parent.mkdir(parents=True,exist_ok=True)
    HEAD.write_bytes(export_glb(glb))
    print(f'{triangles} triangles, {len(png)} texture bytes, {HEAD}')


if __name__=='__main__':
    main()
