#!/usr/bin/env python3
"""Extract Andross's original animated face, omitting the boss hands."""
import hashlib,inspect,json,struct
from pathlib import Path
from export_team_bodies import Export,ROOT,ROM_NAME,ROM_SHA1,TITLE_ANIMS

def main():
 out=ROOT/'assets/characters/andross-head';out.mkdir(parents=True,exist_ok=True)
 rom=(ROOT/ROM_NAME).read_bytes();assert hashlib.sha1(rom).hexdigest()==ROM_SHA1
 e=Export(rom,'ast_andross','Andross',out)
 e.entries['aAndrossSkel']=e.entries['D_ANDROSS_C01CC3C'];e.rig_character='Andross';e.stem='ast_title'
 TITLE_ANIMS['Andross']=('D_ANDROSS_C017050','D_ANDROSS_C00208C')
 pointers=[];start=e.offset('aAndrossSkel')
 while (p:=struct.unpack_from('>I',e.data,start+4*len(pointers))[0]):
  pointers.append(p)
  if len(pointers)>128:raise ValueError('Invalid skeleton')
 data=bytearray(e.data)
 # The boss draw callback identifies 1-based limbs 13 through 50 as the hands.
 for i in range(12,51):struct.pack_into('>I',data,pointers[i]&0xffffff,0)
 e.data=bytes(data)
 code=inspect.getsource(Export.build).replace("if len(self.pointers) > 60:","if len(self.pointers) > 128:")
 scope={};exec(code.lstrip() if False else __import__('textwrap').dedent(code),__import__('export_team_bodies').__dict__,scope)
 summary=scope['build'](e);print(json.dumps(summary))
if __name__=='__main__':main()
