"""Export the original Arwing rigid parts in their flight pose."""
from pathlib import Path
from types import SimpleNamespace
import sys
import numpy as np
ROOT=Path.cwd()
sys.path.insert(0,str(ROOT/'tools'))
from export_team_bodies import Export
from build_wolfen import ROM_NAME, skeleton_matrices
from site_character_panther import export_glb
OUT=ROOT/'assets/print/starwolf64-label/cover-models'
e=Export((ROOT/ROM_NAME).read_bytes(),'ast_arwing','Arwing',OUT/'arwing-textures')
matrices,_=skeleton_matrices(e.data)
for offset,matrix in matrices.items():
    primitives,_=e.geometry(offset)
    if not primitives: continue
    e.doc['nodes'].append({'name':f'Arwing part {offset:05x}','mesh':len(e.doc['meshes']),
                           'matrix':np.asarray(matrix).T.reshape(-1).tolist()})
    e.doc['meshes'].append({'primitives':primitives})
e.doc['scenes']=[{'nodes':list(range(len(e.doc['nodes'])))}]
e.doc['buffers']=[{'byteLength':len(e.binary)}]
(OUT/'arwing.glb').write_bytes(export_glb(SimpleNamespace(doc=e.doc,binary=bytes(e.binary))))
print('Exported Arwing parts:',len(e.doc['meshes']))
