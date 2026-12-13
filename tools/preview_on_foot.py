#!/usr/bin/env python3
"""Render prepared on-foot assets with their glTF texture wrap modes."""
import argparse
import copy
import io
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from package_site_characters import DEFAULT
from site_character_bodies import focus_kami_face
from site_character_edits import apply_budget, edit_kami_body, triangle_count
from site_character_gfx import GLB
from site_character_kami import add_details, style_face_texture
from site_character_kami_markings import bake_markings
from site_character_krystal import focus_eyes
from site_character_on_foot import apply_on_foot_lod, BUDGETS
from site_character_forehead import flatten_jewelry
from site_character_tails import trail_tail
from site_character_panther import export_glb

ROOT = Path(__file__).resolve().parents[1]


def texture_indices(uv, length, mode):
    pixel = np.floor(uv * length).astype(int)
    if mode == 10497:
        return pixel % length
    if mode == 33648:
        mirrored = pixel % (2 * length)
        return np.minimum(mirrored, 2 * length - 1 - mirrored)
    if mode == 33071:
        return np.clip(pixel, 0, length - 1)
    raise ValueError(f'Unknown glTF texture wrap mode: {mode}')


def prepare(char):
 with zipfile.ZipFile(DEFAULT) as z:g=GLB(z.read(f'characters/{char}/on_foot/body.glb'))
 if char=='kami':
  for m in g.doc['materials']:
   if m.get('name')=='Kami_eight_view_head':m.setdefault('extras',{})['runtime_texture_region']=[0,0,.125,1]
  style_face_texture(g);focus_kami_face(g);d=add_details(g)
 apply_budget(g,char,'on_foot')
 if char=='kami':bake_markings(g,d);edit_kami_body(g,'on_foot')
 else:focus_eyes(g)
 return g

def posed(g):
 g=copy.deepcopy(g)
 for n in g.doc['nodes']:
  if n.get('name','').endswith('_placement'):
   for field in ('matrix','translation','rotation','scale'):n.pop(field,None)
 if g.doc.get('animations'):
  clip=g.doc['animations'][0]
  for channel in clip['channels']:
   target=channel['target'];sampler=clip['samplers'][channel['sampler']]
   if target['path'] in ('rotation','translation','scale'):
    g.doc['nodes'][target['node']][target['path']]=g.accessor(sampler['output'])[0].astype(float).tolist()
 return g

def bounds(g):
    pts=[];world=g.world_matrices()
    for i,n in enumerate(g.doc["nodes"]):
        if "mesh" in n:
            for p in g.doc["meshes"][n["mesh"]]["primitives"]:
                x,_=g.primitive(i,p);ids=g.accessor(p["indices"]).ravel().astype(int) if "indices" in p else np.arange(len(x))
                pts.extend((np.c_[x[ids],np.ones(len(ids))]@world[i].T)[:,:3])
    p=np.asarray(pts);return p.min(0),p.max(0)

def render(g,angle,reference,size=(330,370)):
    w,h=size
    canvas=np.zeros((h,w,3),dtype=np.uint8)+np.array([24,29,39],dtype=np.uint8)
    depth=np.full((h,w),-np.inf)
    yaw=np.radians(angle); c,s=np.cos(yaw),np.sin(yaw)
    rot=np.array([[c,0,s],[0,1,0],[-s,0,c]])
    low,high=reference; center=(low+high)/2
    scale=min((w-40)/(high[0]-low[0]),(h-45)/(high[1]-low[1]))
    world=g.world_matrices()
    texture_cache={}
    light=np.array([-.35,.65,.68]);light/=np.linalg.norm(light)
    for ni,n in enumerate(g.doc["nodes"]):
        if "mesh" not in n: continue
        for p in g.doc["meshes"][n["mesh"]]["primitives"]:
            xyz,norm=g.primitive(ni,p)
            m=world[ni]
            xyz=((np.c_[xyz,np.ones(len(xyz))]@m.T)[:,:3]-center)@rot.T
            nm=np.linalg.inv(m[:3,:3]).T
            norm=(norm@nm.T)@rot.T
            norm/=np.maximum(np.linalg.norm(norm,axis=1,keepdims=True),1e-9)
            uv=g.accessor(p["attributes"]["TEXCOORD_0"])
            ids=(g.accessor(p["indices"]).ravel().astype(int) if "indices" in p else np.arange(len(xyz))).reshape(-1,3)
            mat=g.doc["materials"][p["material"]]
            pbr=mat.get("pbrMetallicRoughness",{})
            factor=np.array(pbr.get("baseColorFactor",[1,1,1,1]))
            tex=None; sampler={}
            if "baseColorTexture" in pbr:
                ti=pbr["baseColorTexture"]["index"]
                if ti not in texture_cache:
                    im=g.doc["images"][g.doc["textures"][ti]["source"]]
                    v=g.doc["bufferViews"][im["bufferView"]]
                    raw=g.binary[v.get("byteOffset",0):v.get("byteOffset",0)+v["byteLength"]]
                    texture_cache[ti]=(np.array(Image.open(io.BytesIO(raw)).convert("RGBA")),
                                      g.doc.get('samplers',[])[g.doc['textures'][ti]['sampler']] if 'sampler' in g.doc['textures'][ti] else {})
                tex,sampler=texture_cache[ti]
            screen=np.c_[xyz[:,0]*scale+w/2,-xyz[:,1]*scale+h/2,xyz[:,2]]
            for face in ids:
                a,b,c=screen[face]
                lo=np.maximum(np.floor(np.min(screen[face,:2],axis=0)).astype(int),0)
                hi=np.minimum(np.ceil(np.max(screen[face,:2],axis=0)).astype(int),[w-1,h-1])
                if np.any(lo>hi): continue
                den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
                if abs(den)<1e-8: continue
                yy,xx=np.mgrid[lo[1]:hi[1]+1,lo[0]:hi[0]+1]
                x,y=xx+.5,yy+.5
                u=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/den
                v=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/den
                weights=np.stack([u,v,1-u-v],axis=-1)
                z=weights@screen[face,2]
                ds=depth[lo[1]:hi[1]+1,lo[0]:hi[0]+1]
                mask=(weights.min(axis=-1)>=-1e-6)&(z>ds)
                if not mask.any(): continue
                color=np.ones((*mask.shape,4))*factor
                if tex is not None:
                    coords=weights@uv[face]
                    tx=texture_indices(coords[:,:,0],tex.shape[1],sampler.get('wrapS',10497))
                    ty=texture_indices(coords[:,:,1],tex.shape[0],sampler.get('wrapT',10497))
                    color*=tex[ty,tx]/255
                if mat.get("alphaMode")=="MASK": mask &= color[:,:,3]>=mat.get("alphaCutoff",.5)
                elif mat.get("alphaMode")=="BLEND": mask &= color[:,:,3]>=.2
                ambient=mat.get("extras",{}).get("ambient",.45)
                shade=ambient+(1-ambient)*np.maximum(0,(weights@norm[face])@light)
                rgb=np.clip(color[:,:,:3]*shade[:,:,None]*255,0,255).astype(np.uint8)
                patch=canvas[lo[1]:hi[1]+1,lo[0]:hi[0]+1]
                patch[mask]=rgb[mask];ds[mask]=z[mask]
    return Image.fromarray(canvas)

def head_only(glb):
    result = copy.deepcopy(glb)
    names = {'Krystal_head_details', 'Krystal_hair_adapted',
             'Krystal_jewelry_adapted', 'Krystal_complete_head_scale'}
    for node in result.doc['nodes']:
        if node.get('name') not in names:
            node.pop('mesh', None)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'browser/runtime/on-foot-revision')
    parser.add_argument('--before-dir', type=Path, help='Optional directory containing previous <character>-128.glb files')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for char in ('kami', 'krystal'):
        prepared = prepare(char)
        if args.before_dir:
            previous = args.before_dir / f'{char}.glb'
            if not previous.exists():
                previous = args.before_dir / f'{char}-128.glb'
            before = GLB(previous.read_bytes())
        else:
            before = copy.deepcopy(prepared)
        after = copy.deepcopy(prepared)
        apply_on_foot_lod(after, char, 'on_foot')
        if char == 'krystal':
            flatten_jewelry(after, 'on_foot')
        trail_tail(after, char, 'on_foot')
        assert triangle_count(after) == BUDGETS[char]
        (args.output / f'{char}.glb').write_bytes(export_glb(after))
        before, after = posed(before), posed(after)
        reference = bounds(before)
        sheet = Image.new('RGB', (1320, 410), (24, 29, 39))
        draw = ImageDraw.Draw(sheet)
        for column, (model, angle, label) in enumerate(((before, 0, 'Previous'), (after, 0, 'Updated'),
                                                      (before, 40, 'Previous / quarter'), (after, 40, 'Updated / quarter'))):
            sheet.paste(render(model, angle, reference), (column * 330, 40))
            draw.text((column * 330 + 10, 12), f'{char}: {label} / {triangle_count(model)} triangles', fill='white')
        sheet.save(args.output / f'{char}-comparison.png')
        if char == 'krystal':
            heads = [head_only(before), head_only(after)]
            reference = bounds(heads[0])
            sheet = Image.new('RGB', (1170, 720), (24, 29, 39))
            draw = ImageDraw.Draw(sheet)
            for row, (model, label) in enumerate(zip(heads, ('Previous muzzle', 'Corrected muzzle'))):
                for column, angle in enumerate((0, 40, 85)):
                    sheet.paste(render(model, angle, reference, size=(390, 320)), (column * 390, row * 360 + 30))
                    draw.text((column * 390 + 10, row * 360 + 8), f'{label} / {angle} degrees', fill='white')
            sheet.save(args.output / 'krystal-head-comparison.png')
        print(f'{char}: {triangle_count(before)} -> {triangle_count(after)} triangles')


if __name__ == '__main__':
    main()
