#!/usr/bin/env python3
"""Build Andrew's on-foot model and add only Andrew to the character Site."""
import argparse,base64,copy,hashlib,io,json,re,shutil,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from andrew_character import GLB,OUT,ROOT,ids,points,HEAD_BASE_Y,HEAD_HEIGHT_FACTOR


def append_head(g,head):
    g.binary+=b'\0'*(-len(g.binary)%4);offset=len(g.binary);g.binary+=head.binary
    vo=len(g.doc['bufferViews']);ao=len(g.doc['accessors']);mo=len(g.doc['materials']);me=len(g.doc['meshes']);no=len(g.doc['nodes'])
    for v in head.doc['bufferViews']:g.doc['bufferViews'].append({**v,'byteOffset':v.get('byteOffset',0)+offset})
    for a in head.doc['accessors']:g.doc['accessors'].append({**a,'bufferView':a['bufferView']+vo})
    g.doc['materials']+=copy.deepcopy(head.doc['materials'])
    for m in head.doc['meshes']:
        m=copy.deepcopy(m)
        for p in m['primitives']:
            p['attributes']={k:v+ao for k,v in p['attributes'].items()}
            if 'indices' in p:p['indices']+=ao
            p['material']+=mo
        g.doc['meshes'].append(m)
    for n in head.doc['nodes']:
        n=copy.deepcopy(n)
        if 'mesh' in n:n['mesh']+=me
        if 'children' in n:n['children']=[i+no for i in n['children']]
        g.doc['nodes'].append(n)
    return [i+no for i in head.doc['scenes'][0]['nodes']],no


def talk(g,roots,jaw):
    y=HEAD_BASE_Y+(1.156-HEAD_BASE_Y)*HEAD_HEIGHT_FACTOR
    pivot=len(g.doc['nodes']);g.doc['nodes'].append({'name':'Andrew jaw pivot','translation':[0,y,.03],'children':[jaw]})
    g.doc['nodes'][jaw]['translation']=[0,-y,-.03];roots.remove(jaw);roots.append(pivot)
    times=np.linspace(0,4/3,33);angles=.13*(1-np.cos(times*np.pi*2*3/(4/3)))
    rotation=np.c_[np.sin(angles/2),np.zeros((33,2)),np.cos(angles/2)]
    g.doc.setdefault('animations',[]).append({'name':'Talk','samplers':[{'input':g.values(times[:,None],'SCALAR'),'output':g.values(rotation,'VEC4'),'interpolation':'LINEAR'}],
        'channels':[{'sampler':0,'target':{'node':pivot,'path':'rotation'}}]})


def on_foot(raw):
    g=GLB(raw);original=GLB(raw);world=g.world();head=GLB((OUT/'head.glb').read_bytes());short=GLB((OUT/'head-160-before-height.glb').read_bytes())
    old=points(g,{16});lo,hi=old.min(0),old.max(0);cache={}
    colors={'black':[34,33,43],'purple':[104,50,114],'gray':[141,135,149],'red':[130,37,49],'silver':[182,181,184]}
    def recolor(mi,role):
        key=mi,role
        if key in cache:return cache[key]
        m=copy.deepcopy(g.doc['materials'][mi]);m['name']='Andrew_'+role+'_'+m['name']
        tex=g.doc['textures'][m['pbrMetallicRoughness']['baseColorTexture']['index']];im=g.doc['images'][tex['source']];v=g.doc['bufferViews'][im['bufferView']];s=v.get('byteOffset',0)
        a=np.asarray(Image.open(io.BytesIO(g.binary[s:s+v['byteLength']])).convert('RGBA')).copy()
        lum=a[:,:,:3].astype(float)@np.array([.2126,.7152,.0722])/255
        factor=np.clip(.28+.72*lum/max(float(np.percentile(lum,95)),.01),.2,1.18)
        original_rgb=a[:,:,:3].astype(float);a[:,:,:3]=np.clip(factor[:,:,None]*colors[role],0,255).astype('u1')
        if mi==14:
            red=(original_rgb[:,:,0]>original_rgb[:,:,1]*1.35)&(original_rgb[:,:,0]>original_rgb[:,:,2]*1.35)
            red_color=np.clip(factor[:,:,None]*colors['red'],0,255).astype('u1');a[red,:3]=red_color[red]
        b=io.BytesIO();Image.fromarray(a).save(b,format='PNG')
        image=len(g.doc['images']);g.doc['images'].append({'bufferView':g.append(b.getvalue()),'mimeType':'image/png','name':m['name']})
        ti=len(g.doc['textures']);g.doc['textures'].append({**tex,'source':image});m['pbrMetallicRoughness']['baseColorTexture']['index']=ti
        g.doc['materials'].append(m);cache[key]=len(g.doc['materials'])-1;return cache[key]
    for i,n in enumerate(g.doc['nodes']):
        if 'mesh' not in n:continue
        if i==16:n.pop('mesh');continue
        parts=[]
        for p in g.doc['meshes'][n['mesh']]['primitives']:
            mi=p['material'];role='gray' if mi==2 else 'silver' if mi==15 else 'purple' if i==17 and mi==1 else 'black'
            if i in (6,9) and mi==3:
                faces=ids(g,p);a=g.accessor(p['attributes']['POSITION']);a=(np.c_[a,np.ones(len(a))]@world[i].T)[:,:3]
                outer=np.abs(a[faces].mean(1)[:,0])>28
                for mask,color in ((outer,'purple'),(~outer,'black')):
                    if mask.any():parts.append({**p,'material':recolor(mi,color),'indices':g.indices(faces[mask])})
            else:parts.append({**p,'material':recolor(mi,role)})
        g.doc['meshes'][n['mesh']]['primitives']=parts
    roots,no=append_head(g,head);jaw=next(i+no for i,n in enumerate(head.doc['nodes']) if n.get('name')=='Split lower jaw');talk(g,roots,jaw)
    scale=(hi[1]-lo[1])/np.ptp(points(short)[:,1]);desired=np.eye(4)*scale;desired[3,3]=1
    desired[0,3]=(lo[0]+hi[0])/2;desired[1,3]=lo[1]-scale*points(head)[:,1].min()
    desired[2,3]=(lo[2]+hi[2])/2-scale*(points(head)[:,2].min()+points(head)[:,2].max())/2
    adapter=len(g.doc['nodes']);g.doc['nodes'].append({'name':'Andrew on-foot head attachment','matrix':(np.linalg.inv(world[16])@desired).T.ravel().tolist(),'children':roots});g.doc['nodes'][16].setdefault('children',[]).append(adapter)
    meter=len(g.doc['nodes']);factor=1.72/np.ptp(points(original)[:,1]);g.doc['nodes'].append({'name':'Andrew on-foot meters','scale':[factor]*3,'children':g.doc['scenes'][0]['nodes']});g.doc['scenes'][0]['nodes']=[meter]
    g.doc['extras']={'character':'Andrew','variant':'on_foot','head_triangles':160,'body_source':'Published Fox on-foot model','body_source_sha256':hashlib.sha256(raw).hexdigest()}
    body=0
    for i,n in enumerate(original.doc['nodes']):
        if i==16:continue
        assert g.doc['nodes'][i]==n
        if 'mesh' not in n:continue
        a=[];b=[]
        for m,pieces,target in ((original,original.doc['meshes'][n['mesh']]['primitives'],a),(g,g.doc['meshes'][n['mesh']]['primitives'],b)):
            for p in pieces:
                for name,ai in p['attributes'].items():assert np.array_equal(m.accessor(ai),original.accessor(ai))
                target.extend(m.accessor(p['attributes']['POSITION'])[ids(m,p)])
        key=lambda x:sorted(tuple(t.ravel()) for t in x)
        assert key(a)==key(b);body+=len(a)
    for source,after in zip(original.doc['animations'],g.doc['animations']):assert source==after
    total=sum(len(ids(g,p)) for n in g.doc['nodes'] if 'mesh' in n for p in g.doc['meshes'][n['mesh']]['primitives']);assert total==body+160
    (OUT/'andrew-on-foot.glb').write_bytes(g.raw())
    report={'head_triangles':160,'body_triangles':body,'triangles':total,'fox_body_geometry_and_rig_preserved':True,'source_clips_preserved':True,'animations':[a['name'] for a in g.doc['animations']]}
    (OUT/'on-foot-verification.json').write_text(json.dumps(report,indent=2)+'\n');return g,report


def prepare(g,head=False):
    g=copy.deepcopy(g)
    if head:
        roots=g.doc['scenes'][0]['nodes'];jaw=next(i for i,n in enumerate(g.doc['nodes']) if n.get('name')=='Split lower jaw');talk(g,roots,jaw)
    g.doc.setdefault('textures',[]);g.doc.setdefault('images',[]);g.doc.setdefault('samplers',[])
    si=len(g.doc['samplers']);g.doc['samplers'].append({'magFilter':9728,'minFilter':9728,'wrapS':33071,'wrapT':33071})
    for m in g.doc['materials']:
        p=m.setdefault('pbrMetallicRoughness',{})
        if 'baseColorTexture' in p:continue
        rgba=np.array(p.get('baseColorFactor',[1,1,1,1]));rgb=rgba[:3];rgb=np.where(rgb<=.0031308,rgb*12.92,1.055*rgb**(1/2.4)-.055)
        image=Image.new('RGBA',(1,1),tuple(np.r_[np.clip(rgb*255,0,255),rgba[3]*255].astype(int)));b=io.BytesIO();image.save(b,format='PNG')
        im=len(g.doc['images']);g.doc['images'].append({'bufferView':g.append(b.getvalue()),'mimeType':'image/png'});ti=len(g.doc['textures']);g.doc['textures'].append({'source':im,'sampler':si})
        p['baseColorTexture']={'index':ti};p['baseColorFactor']=[1,1,1,1]
    for mesh in g.doc['meshes']:
        for p in mesh['primitives']:
            if 'TEXCOORD_0' not in p['attributes']:
                count=g.doc['accessors'][p['attributes']['POSITION']]['count'];p['attributes']['TEXCOORD_0']=g.values(np.full((count,2),.5),'VEC2')
    xyz=points(g);lo,hi=xyz.min(0),xyz.max(0);s=180.;translation=[0,0,0]
    if head:translation=(-(lo+hi)/2*s+np.array([0,75,0])).tolist()
    root=len(g.doc['nodes']);g.doc['nodes'].append({'name':'Site display units','scale':[s]*3,'translation':translation,'children':g.doc['scenes'][0]['nodes']});g.doc['scenes'][0]['nodes']=[root]
    xyz=points(g);lo,hi=xyz.min(0),xyz.max(0)
    return g,{'viewCenter':((lo+hi)/2).tolist(),'frameHeight':float(max(hi[1]-lo[1],hi[0]-lo[0])*1.25),'viewWidth':float(hi[0]-lo[0]),'viewDepth':float(hi[2]-lo[2])}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--site',type=Path,required=True);args=parser.parse_args();site=args.site
    path=site/'dist/index.html';html=path.read_text();pattern=lambda name:re.compile(r'(<script id="'+name+r'"[^>]*>)(.*?)(</script>)',re.S)
    payload=pattern('assets');pilot_payload=pattern('pilot-assets');data=json.loads(payload.search(html)[2]);pilots=json.loads(pilot_payload.search(html)[2]);before=copy.deepcopy(data);before_p=copy.deepcopy(pilots)
    source=base64.b64decode(data['fox']['variants']['on_foot']['glb']);(OUT/'fox-on-foot-source.glb').write_bytes(source);foot,report=on_foot(source)
    targets=site/'dist/assets/characters';targets.mkdir(exist_ok=True);pilotdir=site/'dist/assets/pilots';entry={'label':'Andrew','revision':'andrew-160-exposed-face-v2','preview':'turntables/andrew_title_preview.png','variants':{}}
    for name,g in (('title',GLB((OUT/'andrew.glb').read_bytes())),('on_foot',foot)):
        display,framing=prepare(g);raw=display.raw();(targets/f'andrew_{name}.glb').write_bytes(raw)
        count=sum(len(ids(display,p)) for n in display.doc['nodes'] if 'mesh' in n for p in display.doc['meshes'][n['mesh']]['primitives'])
        entry['variants'][name]={'label':'Title detail' if name=='title' else 'On-foot detail','glb':base64.b64encode(raw).decode(),'triangles':count,'jointCount':sum(n.get('name','').startswith('limb_') for n in display.doc['nodes']),
            'textureLabel':'Purple/black suit · exposed face · 160-triangle head','assetUrl':f'assets/characters/andrew_{name}.glb',**framing}
    data['andrew']=entry;display,framing=prepare(GLB((OUT/'head.glb').read_bytes()),head=True);raw=display.raw();(pilotdir/'andrew_head.glb').write_bytes(raw)
    pilots['andrew']={'label':'Andrew','headOnly':True,'laserDefault':{'name':'Red','hex':'#ff4d64'},'preview':'turntables/andrew_head_preview.png','variants':{'head':{'label':'Pilot head only','glb':base64.b64encode(raw).decode(),'triangles':160,'jointCount':2,'textureLabel':'Exposed forehead and cheeks · red simian muzzle','assetUrl':'assets/pilots/andrew_head.glb',**framing}}}
    for name in before:
        if name!='andrew':assert data[name]==before[name]
    for name in before_p:
        if name!='andrew':assert pilots[name]==before_p[name]
    for pat,content in ((payload,data),(pilot_payload,pilots)):
        match=pat.search(html);html=html[:match.start(2)]+json.dumps(content,separators=(',',':'))+html[match.end(2):]
    camera="if(character==='andrew'){model.viewWidth=item.viewWidth;model.viewDepth=item.viewDepth;}"
    html=re.sub(r"(?:"+re.escape(camera)+r")+",lambda match:camera,html)
    if camera not in html:html=html.replace('if(item.viewCenter)model.viewCenter=item.viewCenter;','if(item.viewCenter)model.viewCenter=item.viewCenter;'+camera)
    html=html.replace('Slippy · Vitzy</p>','Slippy · Vitzy · Andrew</p>');path.write_text(html)
    manifest=pilotdir/'manifest.json';m=json.loads(manifest.read_text());m['pilots']['andrew']={'label':'Andrew','laserDefault':pilots['andrew']['laserDefault'],'fullCharacterAvailable':True,'variants':{'head':{'file':'andrew_head.glb','assetUrl':'assets/pilots/andrew_head.glb','triangles':160}}};manifest.write_text(json.dumps(m,indent=2)+'\n')
    with zipfile.ZipFile(pilotdir/'pilot-heads.zip') as old:files={n:old.read(n) for n in old.namelist()}
    files['andrew_head.glb']=raw
    with zipfile.ZipFile(pilotdir/'pilot-heads.zip','w',zipfile.ZIP_DEFLATED) as z:
        for name,b in files.items():z.writestr(name,b)
    (targets/'andrew-verification.json').write_text(json.dumps({'title_triangles':406,'pilot_head_triangles':160,'on_foot':report,'other_characters_unchanged':True},indent=2)+'\n')
    source_dir=site/'sources/andrew';source_dir.mkdir(exist_ok=True)
    for name in ('andrew.glb','head.glb','andrew-on-foot.glb','fox-on-foot-source.glb','verification.json','on-foot-verification.json','preview.png','face-reveal.json'):
        if (OUT/name).resolve()!=(source_dir/name).resolve():shutil.copy2(OUT/name,source_dir/name)
    if (OUT/'head-160-before-height.glb').resolve()!=(source_dir/'head-160-before-height.glb').resolve():shutil.copy2(OUT/'head-160-before-height.glb',source_dir/'head-160-before-height.glb')
    shutil.copy2(OUT/'preview.png',site/'dist/turntables/andrew_title_preview.png')
    if Path(__file__).resolve()!=(source_dir/'andrew_site.py').resolve():shutil.copy2(__file__,source_dir/'andrew_site.py')
    if Path(__file__).with_name('andrew_character.py').resolve()!=(source_dir/'andrew_character.py').resolve():shutil.copy2(Path(__file__).with_name('andrew_character.py'),source_dir/'andrew_character.py')
    credits=site/'dist/CREDITS.md';text=credits.read_text()
    if 'Andrew character addition' not in text:credits.write_text(text+'\n\n## Andrew character addition\n\nAndrew head constructed from the supplied references, with Andross-family facial traits. Title and on-foot bodies reuse Fox geometry with purple, black, red and gray textures. Star Fox characters and original assets are Nintendo\'s.\n')
    print(json.dumps({'registered':'Andrew','title':406,'on_foot':report,'pilot_head':160},indent=2))


if __name__=='__main__':main()
