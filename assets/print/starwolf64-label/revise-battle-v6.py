"""Lower and mirror the fire clouds; keep only the nearer Arwing firing."""
from pathlib import Path
import json
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

OUT = Path.cwd() / 'assets/print/starwolf64-label'
RENDERS = OUT / 'cover-renders-v6'
RENDERS.mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(OUT / 'starwolf64-cover-scene-v5.blend'))
scene = bpy.context.scene
W, H = scene.render.resolution_x, scene.render.resolution_y

for obj in list(bpy.data.objects):
    if obj.name.startswith('Arwing distant/') and 'laser — gun aligned' in obj.name:
        bpy.data.objects.remove(obj, do_unlink=True)

primary = bpy.data.objects['Explosion/merged turbulent fire cloud']
original_matrix = primary.matrix_world.copy()
source_center = Vector((-.95, 1.2, 1.45))
primary.matrix_world = Matrix.Translation((0, 0, -.55)) @ original_matrix
primary['nominal_center'] = (-.95, 1.2, .90)

secondary = primary.copy()
secondary.data = primary.data.copy()
scene.collection.objects.link(secondary)
secondary.name = 'Explosion secondary/mirrored smaller fire cloud'
secondary.matrix_world = (
    Matrix.Translation((1.50, 1.2, .25))
    @ Matrix.Diagonal((-.62, .62, .62, 1))
    @ Matrix.Translation(-source_center)
    @ original_matrix
)
secondary['nominal_center'] = (1.50, 1.2, .25)
secondary['mirrored_horizontally'] = True
secondary['relative_scale'] = .62
bpy.context.view_layer.update()

def project(point):
    p = world_to_camera_view(scene, scene.camera, point)
    return (p.x * W, (1 - p.y) * H)

records = []
paths = []
for record in json.loads((OUT / 'laser-alignment.json').read_text()):
    if record['ship'] != 'Arwing':
        continue
    beam = bpy.data.objects[record['beam']]
    a, b = [project(beam.matrix_world @ Vector(p.co[:3])) for p in beam.data.splines[0].points]
    record.update(start_px=a, end_px=b)
    identifier = f'laser{len(records)}'
    paths.append(f'<linearGradient id="{identifier}" gradientUnits="userSpaceOnUse" x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}"><stop stop-color="#40dfff" stop-opacity=".35"/><stop offset="1" stop-color="#e1ffff"/></linearGradient>')
    line = f'M {a[0]:.4f},{a[1]:.4f} L {b[0]:.4f},{b[1]:.4f}'
    paths.append(f'<path d="{line}" stroke="#1bcfff" stroke-width="6.16" opacity=".65" filter="url(#glow)"/><path d="{line}" stroke="url(#{identifier})" stroke-width="2.2"/>')
    records.append(record)

svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><defs><filter id="glow" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="2"/></filter></defs><g fill="none" stroke-linecap="round">' + ''.join(paths) + '</g></svg>'
(OUT / 'arwing-aligned-lasers-v6.svg').write_text(svg)
(OUT / 'laser-alignment-v6.json').write_text(json.dumps(records, indent=2) + '\n')

renderables = [o for o in scene.objects if o.type in {'MESH', 'CURVE', 'SURFACE', 'META', 'FONT', 'VOLUME'}]
visibility = {o.name: o.hide_render for o in renderables}
for name, target in [('explosion', primary), ('explosion secondary', secondary)]:
    for obj in renderables:
        obj.hide_render = obj != target
    scene.render.filepath = str(RENDERS / (name + '.png'))
    bpy.ops.render.render(write_still=True)
for obj in renderables:
    obj.hide_render = visibility[obj.name]
scene.render.filepath = str(RENDERS / 'all-models.png')
dest = OUT / 'starwolf64-cover-scene-v6.blend'
primary_name, secondary_name = primary.name, secondary.name
bpy.ops.wm.save_as_mainfile(filepath=str(dest))
bpy.ops.wm.open_mainfile(filepath=str(dest))
beams = [o for o in bpy.data.objects if 'laser — gun aligned' in o.name]
assert len(beams) == 2
assert all(o.parent.name == 'Arwing • pose & placement' and not o.hide_render for o in beams)
assert all(not bpy.data.objects[n].hide_render for n in [primary_name, secondary_name])
assert bpy.data.objects[secondary_name].matrix_world.determinant() < 0
(OUT / 'battle-v6-verification.json').write_text(json.dumps({
    'reopened_blend': True,
    'firing_ship': 'Arwing',
    'laser_beams': [o.name for o in beams],
    'primary_center': [-.95, 1.2, .90],
    'primary_downward_shift': .55,
    'secondary_center': [1.50, 1.2, .25],
    'secondary_relative_scale': .62,
    'secondary_mirrored_horizontally': True,
}, indent=2) + '\n')
print('Verified one firing Arwing and two lowered, separately editable explosions in v6')
