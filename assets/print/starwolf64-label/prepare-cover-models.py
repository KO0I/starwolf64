"""Capture production rigs and the complete current Wolfen without rebuilding the game."""
from pathlib import Path
import sys
import shutil
from types import SimpleNamespace

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT/'tools'))
import pose_portraits as capture
from build_wolfen import Builder, ROM_NAME
from export_team_bodies import Export
from site_character_panther import export_glb

OUT = ROOT/'assets/print/starwolf64-label/cover-models'
OUT.mkdir(exist_ok=True)
capture.OUT = OUT
original_emit = Builder.emit
ship = {}

def emit(self, *args, **kwargs):
    result = original_emit(self, *args, **kwargs)
    if args[1] == 'full':
        ship.update(builder=self, address=result[0])
    return result

Builder.emit = emit
try:
    capture.extract()
finally:
    Builder.emit = original_emit
b = ship['builder']
e = Export((ROOT/ROM_NAME).read_bytes(), 'ast_arwing', 'Wolfen', OUT/'wolfen-textures')
e.data = bytes(b.output)
for (stem, pointer), (address, path) in b.textures.items():
    name, fields = b.assets[stem, pointer & 0xffffff]
    e.by_offset[address & 0xffffff] = (name, fields)
primitives, groups = e.geometry(ship['address'] & 0xffffff)
e.doc['nodes'] = [{'name': 'Current production Wolfen', 'mesh': 0}]
e.doc['meshes'] = [{'name': 'Full hull, wings and recessed cockpit', 'primitives': primitives}]
e.doc['buffers'] = [{'byteLength': len(e.binary)}]
(OUT/'wolfen.glb').write_bytes(export_glb(SimpleNamespace(doc=e.doc, binary=bytes(e.binary))))
shutil.copy2(ROOT/'assets/characters/pigma-eyes/head.glb', OUT/'pigma_head.glb')
print('Exported current Wolfen:', sum(len(v)//3 for v in groups.values()), 'triangles')
