"""Attach lasers to actual gun tips and project those same rays into the label."""
from pathlib import Path
import json
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

OUT=Path.cwd()/'assets/print/starwolf64-label'
bpy.ops.wm.open_mainfile(filepath=str(OUT/'starwolf64-cover-scene-v4.blend'))
scene=bpy.context.scene
W,H=scene.render.resolution_x,scene.render.resolution_y
material=bpy.data.materials.new('Arwing laser — cyan emission')
material.use_nodes=True
nodes=material.node_tree.nodes
nodes.clear()
emission=nodes.new('ShaderNodeEmission')
emission.inputs['Color'].default_value=(.12,.8,1,1)
emission.inputs['Strength'].default_value=4
output=nodes.new('ShaderNodeOutputMaterial')
material.node_tree.links.new(emission.outputs[0],output.inputs[0])
paths=[]
records=[]

def project(point):
    p=world_to_camera_view(scene,scene.camera,point)
    return (p.x*W,(1-p.y)*H)

for ship,length,width in [('Arwing',155,2.2),('Arwing distant',170,1.4)]:
    parent=bpy.data.objects[ship+' • pose & placement']
    for part,side in [('11720','left'),('11450','right')]:
        objects=[o for o in bpy.data.objects if o.type=='MESH' and o.name.startswith(ship+'/') and 'part '+part in o.name]
        assert len(objects)==1, (ship,part,[o.name for o in objects])
        obj=objects[0]
        transform=parent.matrix_world.inverted()@obj.matrix_world
        vertices=[transform@v.co for v in obj.data.vertices]
        front=min(v.y for v in vertices)
        tips=[v for v in vertices if abs(v.y-front)<.001]
        start=sum(tips,Vector())/len(tips)
        end=start+Vector((0,-length,0))
        curve=bpy.data.curves.new(ship+' '+side+' laser','CURVE')
        curve.dimensions='3D'
        curve.bevel_depth=.55
        curve.bevel_resolution=3
        spline=curve.splines.new('POLY')
        spline.points.add(1)
        spline.points[0].co=(*start,1)
        spline.points[1].co=(*end,1)
        beam=bpy.data.objects.new(ship+'/'+side+' laser — gun aligned',curve)
        scene.collection.objects.link(beam)
        beam.parent=parent
        beam.data.materials.append(material)
        beam.visible_shadow=False
        a,b=project(parent.matrix_world@start),project(parent.matrix_world@end)
        identifier=f'laser{len(records)}'
        paths.append(f'<linearGradient id="{identifier}" gradientUnits="userSpaceOnUse" x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}"><stop stop-color="#40dfff" stop-opacity=".35"/><stop offset="1" stop-color="#e1ffff"/></linearGradient>')
        line=f'M {a[0]:.4f},{a[1]:.4f} L {b[0]:.4f},{b[1]:.4f}'
        paths.append(f'<path d="{line}" stroke="#1bcfff" stroke-width="{width*2.8}" opacity=".65" filter="url(#glow)"/><path d="{line}" stroke="url(#{identifier})" stroke-width="{width}"/>')
        records.append({'ship':ship,'gun':obj.name,'start_local':list(start),'end_local':list(end),'start_px':a,'end_px':b,'beam':beam.name})
        assert (end-start).normalized().dot(Vector((0,-1,0)))>.999999

svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><defs><filter id="glow" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="2"/></filter></defs><g fill="none" stroke-linecap="round">'+''.join(paths)+'</g></svg>'
(OUT/'arwing-aligned-lasers.svg').write_text(svg)
(OUT/'laser-alignment.json').write_text(json.dumps(records,indent=2)+'\n')
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'starwolf64-cover-scene-v5.blend'))
bpy.ops.wm.open_mainfile(filepath=str(OUT/'starwolf64-cover-scene-v5.blend'))
for r in records:
    beam=bpy.data.objects[r['beam']]
    assert beam.parent.name==r['ship']+' • pose & placement'
    assert (Vector(beam.data.splines[0].points[0].co[:3])-Vector(r['start_local'])).length<.0001
print('Verified four gun-aligned beams and exported matching camera projections')
