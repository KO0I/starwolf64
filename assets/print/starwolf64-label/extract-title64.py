"""Decode and assemble the title menu's original CI8 64 artwork."""
from pathlib import Path
import struct
import sys
import json
from PIL import Image

ROOT=Path.cwd()
sys.path.insert(0,str(ROOT/'tools'))
from export_team_bodies import Export
from build_wolfen import ROM_NAME
OUT=ROOT/'assets/print/starwolf64-label'
e=Export((ROOT/ROM_NAME).read_bytes(),'ast_title','64',OUT)
canvas=Image.new('RGBA',(128,128))
tiles=[]
for number,(column,row) in enumerate([(0,0),(0,1),(1,0),(1,1),(2,0),(2,1),(3,1)],1):
    name=f'a64Logo{number}Tex'
    fields=e.entries[name]
    width,height=int(fields['width']),int(fields['height'])
    offset=int(fields['offset'],16)&0xffffff
    palette=int(fields['tlut'],16)&0xffffff
    pixels=[]
    for index in e.data[offset:offset+width*height]:
        color=struct.unpack_from('>H',e.data,palette+index*2)[0]
        pixels.append(((color>>11)*255//31,((color>>6)&31)*255//31,((color>>1)&31)*255//31,255*(color&1)))
    tile=Image.new('RGBA',(width,height))
    tile.putdata(pixels)
    if height != 64:
        tile=tile.resize((32,64),Image.Resampling.NEAREST)
    canvas.paste(tile,(column*32,row*64))
    tiles.append({'texture':name,'pixel_size':[width,height],'placement':[column*32,row*64]})
canvas.save(OUT/'title-menu-64.png')
(OUT/'title-menu-64-source.json').write_text(json.dumps({'source':'ast_title/a64LogoDL','display_list_offset':'0x060148D0','technique':'Original CI8 artwork and RGBA16 palettes assembled in display-list quad positions','tiles':tiles},indent=2)+'\n')
print('Extracted title-menu-64.png',canvas.getbbox())
