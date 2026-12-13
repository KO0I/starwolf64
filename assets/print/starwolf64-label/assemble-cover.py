"""Assemble the posed 3D cover plates in the verified GIMP cartridge template."""
from pathlib import Path
import random
import json
from gi.repository import Gimp, Gio, Gegl

ROOT = Path.cwd()
OUT = ROOT/'assets/print/starwolf64-label'
S = 600/25.4
W,H = 1429,1618
image = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(str(OUT/'starwolf64-label-template.xcf')))
image.remove_layer(image.get_layers()[1])
art = Gimp.GroupLayer.new(image, 'POSED 3D COVER — disable group mask for bleed')
image.insert_layer(art,None,1)

def svg(name, body):
    path = OUT/name
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 60.5 68.5">{body}</svg>')
    return path

rng=random.Random(64)
stars=''.join(f'<circle cx="{rng.uniform(0,60.5):.3f}" cy="{rng.uniform(0,68.5):.3f}" r="{rng.choice([.035,.045,.06,.09]):.3f}" fill="{rng.choice(["#fff8dc","#bcc9d9","#78839b"])}" opacity="{rng.uniform(.35,.9):.2f}"/>' for _ in range(630))
background=svg('cover-starfield.svg', '<defs><radialGradient id="nebula"><stop stop-color="#b51c08"/><stop offset=".38" stop-color="#651009" stop-opacity=".85"/><stop offset="1" stop-color="#100510" stop-opacity="0"/></radialGradient></defs><rect width="60.5" height="68.5" fill="#020308"/>'+stars+'<ellipse cx="34" cy="22" rx="22" ry="24" fill="url(#nebula)"/>')
flare=svg('cover-battle-light.svg','<defs><radialGradient id="fire"><stop stop-color="#fff9ac"/><stop offset=".16" stop-color="#ffb61f" stop-opacity=".95"/><stop offset=".5" stop-color="#ff3b08" stop-opacity=".5"/><stop offset="1" stop-color="#e81c08" stop-opacity="0"/></radialGradient></defs><ellipse cx="32" cy="27" rx="12" ry="13" fill="url(#fire)"/>')

def layer(path,name,width=None,x=0,y=0):
    l=Gimp.file_load_layer(Gimp.RunMode.NONINTERACTIVE,image,Gio.File.new_for_path(str(path)))
    image.insert_layer(l,art,0)
    l.set_name(name)
    if width:
        w=round(width*S)
        l.scale(w,round(l.get_height()*w/l.get_width()),False)
    l.set_offsets(round(x*S),round(y*S))
    return l

layer(background,'Space — starfield and red nebula')
pigma=layer(OUT/'cover-renders/pigma.png','Pigma — looming red apparition / actual 3D head')
pigma.colorize_hsl(8,85,-14)
pigma.set_opacity(83)
layer(flare,'Battle flare')
for name in ('Explosion secondary','Explosion'):
    plate=OUT/f'cover-renders-v6/{name.lower()}.png'
    glow=layer(plate,name+' — soft orange glow')
    blur=Gimp.DrawableFilter.new(glow,'gegl:gaussian-blur','Fire glow')
    blur.get_config().set_property('std-dev-x',24.0)
    blur.get_config().set_property('std-dev-y',24.0)
    glow.merge_filter(blur)
    layer(plate,name+' — editable rendered fire cloud')
for name in ('Arwing distant','Arwing','Wolfen','Kami','Krystal','Panther','Wolf'):
    if name=='Wolfen':
        layer(OUT/'arwing-aligned-lasers-v6.svg','Near Arwing lasers — projected from gun tips and flight axis')
    layer(OUT/f'cover-renders/{name.lower()}.png',name+' — posed production 3D model')
layer(ROOT/'assets/wolfen/starwolf-title.png','STAR WOLF — project logo',38.5,5.5,51.1)
badge=svg('nintendo64-badge-background.svg','<rect x="46" y="56.4" width="9.5" height="8.6" rx=".1" fill="#fffdf3"/>')
layer(badge,'N64 badge — ivory backing')
layer(OUT/'nintendo64-logo.svg','Authentic Nintendo 64 logo',8.3,46.6,57.1)

def text(content,name,size,x,y,color):
    t=Gimp.TextLayer.new(image,content,Gimp.Font.get_by_name('Noto Sans Bold'),size*S,Gimp.Unit.pixel())
    image.insert_layer(t,art,0)
    t.set_name(name)
    t.set_color(Gegl.Color.new(color))
    t.set_offsets(round(x*S),round(y*S))
    return t

layer(OUT/'title-menu-64.png','64 — original title-menu silver/red artwork',8.2,43,47.9)
text('NINTENDO 64','Editable platform heading',1.8,39,6,'#f4f1e2')
text('STAR WOLF 64  /  FAN EDITION','Editable footer',1.3,7,63,'#e7e5d9')
path=image.get_paths()[0]
image.select_item(Gimp.ChannelOps.REPLACE,path)
assert art.add_mask(art.create_mask(Gimp.AddMaskType.SELECTION))
Gimp.Selection.none(image)
image.set_selected_layers([art])
dest=OUT/'starwolf64-posed-cover-v6.xcf'
assert Gimp.file_save(Gimp.RunMode.NONINTERACTIVE,image,Gio.File.new_for_path(str(dest)))

def png(name):
    proc=Gimp.get_pdb().lookup_procedure('file-png-export')
    config=proc.create_config()
    for key,val in [('run-mode',Gimp.RunMode.NONINTERACTIVE),('image',image),('file',Gio.File.new_for_path(str(OUT/name))),('phys',True)]:
        config.set_property(key,val)
    assert proc.run(config).index(0)==Gimp.PDBStatusType.SUCCESS

png('starwolf64-posed-cover-v6.png')
art.set_apply_mask(False)
png('starwolf64-posed-cover-v6-bleed.png')
art.set_apply_mask(True)
check=Gimp.file_load(Gimp.RunMode.NONINTERACTIVE,Gio.File.new_for_path(str(dest)))
assert check.get_width()==W and check.get_height()==H
assert check.get_resolution()[1:]==(600.,600.)
assert len(check.get_paths())==1
layers=check.get_layers()[1].get_children()
assert len(layers)==21, len(layers)
assert sum(isinstance(l,Gimp.TextLayer) for l in layers)==2
assert check.get_layers()[1].get_mask() is not None
(OUT/'posed-cover-v6-verification.json').write_text(json.dumps({'reopened_xcf':True,'pixels':[W,H], 'dpi':600,'trim_mm':[54.5,62.5],'bleed_mm':3,'layers':[l.get_name() for l in layers]},indent=2)+'\n')
print('Saved and reopened',dest)
