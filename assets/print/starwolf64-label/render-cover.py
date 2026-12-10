"""Pose actual game models and render separate transparent cover plates in Blender."""
import bpy
from mathutils import Vector, Matrix, Euler
from pathlib import Path
import math
import json
import sys
import random

ROOT = Path.cwd()
OUT = ROOT/'assets/print/starwolf64-label'
MODELS = OUT/'cover-models'
RENDERS = OUT/'cover-renders'
RENDERS.mkdir(exist_ok=True)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 24
scene.cycles.use_denoising = True
scene.render.resolution_x = 1429
scene.render.resolution_y = 1618
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = True
scene.world.color = (.12,.12,.12)
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'Medium High Contrast'

def light(name, pos, color, power, size):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy, data.color, data.shape, data.size = power, color, 'DISK', size
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = pos
    obj.rotation_euler = (Vector((0,0,0))-obj.location).to_track_quat('-Z','Y').to_euler()

light('Warm key',(-4,-7,6),(1,.78,.48),1000,5)
light('Cool fill',(4,-5,1),(.35,.55,1),750,4)
light('Red rear rim',(1,3,4),(1,.075,.025),1500,3)
camdata = bpy.data.cameras.new('Label orthographic camera')
camera = bpy.data.objects.new('Label orthographic camera', camdata)
scene.collection.objects.link(camera)
camera.location = (0,-25,0)
camera.rotation_euler = (Vector((0,0,0))-camera.location).to_track_quat('-Z','Y').to_euler()
camdata.type = 'ORTHO'
camdata.ortho_scale = 6.85
scene.camera = camera

groups = {}
report = {}

def import_model(name, filename, center, height=None, width=None, rotation=(0,0,0), poses=(), local_scale=None):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(MODELS/filename))
    objects = list(set(bpy.data.objects)-before)
    for obj in objects:
        if obj.animation_data:
            obj.animation_data_clear()
    for limb, axis, degrees in poses:
        matches = [o for o in objects if o.name.split('.')[0] == limb]
        if len(matches) != 1:
            raise RuntimeError(f'Expected one {name}/{limb}: {matches}')
        obj = matches[0]
        obj.matrix_basis = obj.matrix_basis @ Matrix.Rotation(math.radians(degrees),4,axis)
    bpy.context.view_layer.update()
    roots = [obj for obj in objects if obj.parent not in objects]
    pivot = bpy.data.objects.new(name+' • pose & placement', None)
    scene.collection.objects.link(pivot)
    for obj in roots:
        world = obj.matrix_world.copy()
        obj.parent = pivot
        obj.matrix_world = world
    pivot.rotation_euler = Euler(tuple(math.radians(v) for v in rotation),'XYZ')
    bpy.context.view_layer.update()
    points = [obj.matrix_world @ vertex.co for obj in objects if obj.type=='MESH' for vertex in obj.data.vertices]
    low = Vector(tuple(min(p[i] for p in points) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in points) for i in range(3)))
    scale = local_scale if local_scale is not None else height/(high.z-low.z) if height else width/(high.x-low.x)
    pivot.scale = (scale,)*3
    pivot.location = Vector(center) if local_scale is not None else Vector(center)-(low+high)*.5*scale
    for obj in objects:
        obj.name = name+'/'+obj.name
    for obj in objects:
        if obj.type=='MESH':
            for mat in obj.data.materials:
                if not mat or not mat.use_nodes: continue
                for node in mat.node_tree.nodes:
                    if node.type == 'BSDF_PRINCIPLED':
                        node.inputs['Roughness'].default_value = .55
    groups[name] = objects
    report[name] = dict(source=filename, center=center, height=height, width=width,
                        rotation_degrees=rotation, limb_pose_changes=poses, local_scale=local_scale)
    return objects

import_model('Pigma','pigma_head.glb',(.45,2,1.85),height=2.7,rotation=(4,0,-8))
import_model('Wolfen','wolfen.glb',(-.25,-.4,.65),width=4.45,rotation=(14,12,-18))
# Production head fitting (including the seat drop), followed by fox_display.c's
# pilot transform. glTF's +Y up / +Z forward becomes Blender +Z up / -Y forward.
pilot = import_model('Cockpit Wolf','wolf_head.glb',(0,16.5,1.394686313),local_scale=5/70.925)
pilot_pivot = bpy.data.objects['Cockpit Wolf • pose & placement']
pilot_pivot.parent = bpy.data.objects['Wolfen • pose & placement']
groups['Wolfen'].extend(groups.pop('Cockpit Wolf'))
report['Cockpit Wolf']['parent'] = 'Wolfen • pose & placement'
import_model('Arwing','arwing.glb',(1.85,1,1.35),width=1.35,rotation=(12,-10,-18))
import_model('Arwing distant','arwing.glb',(1.95,3,2.3),width=.72,rotation=(10,12,-12))

# A separate fire plate keeps the explosion movable in the XCF.
fire = bpy.data.materials.new('Explosion — turbulent emissive fire')
fire.use_nodes = True
nodes=fire.node_tree.nodes
nodes.clear()
out=nodes.new('ShaderNodeOutputMaterial')
emission=nodes.new('ShaderNodeEmission')
emission.inputs['Strength'].default_value=2.2
noise=nodes.new('ShaderNodeTexNoise')
noise.inputs['Scale'].default_value=4.7
noise.inputs['Detail'].default_value=4.5
noise.inputs['Roughness'].default_value=.72
ramp=nodes.new('ShaderNodeValToRGB')
ramp.color_ramp.elements.remove(ramp.color_ramp.elements[1])
for index,(position,color) in enumerate([(0,(.008,.001,0,1)),(.33,(.10,.008,0,1)),(.48,(.9,.035,0,1)),(.62,(1,.3,.005,1)),(.76,(1,.9,.26,1)),(1,(1,1,.9,1))]):
    stop=ramp.color_ramp.elements[0] if index==0 else ramp.color_ramp.elements.new(position)
    stop.position,stop.color=position,color
fire.node_tree.links.new(noise.outputs['Fac'],ramp.inputs[0])
fire.node_tree.links.new(ramp.outputs['Color'],emission.inputs['Color'])
fire.node_tree.links.new(emission.outputs[0],out.inputs['Surface'])
rng=random.Random(6401)
fire_objects=[]
for i in range(28):
    angle=rng.uniform(0,math.tau)
    distance=rng.uniform(.12,.84)
    radius=rng.uniform(.16,.37)
    pos=(-.95+math.cos(angle)*distance,1.2+rng.uniform(-.3,.3),1.45+math.sin(angle)*distance)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3,radius=radius,location=pos)
    obj=bpy.context.object
    obj.name=f'Explosion/fire plume {i:02d}'
    obj.scale=(1,rng.uniform(.7,1.2),rng.uniform(.85,1.4))
    obj.data.materials.append(fire)
    for face in obj.data.polygons: face.use_smooth=True
    fire_objects.append(obj)
bpy.ops.object.select_all(action='DESELECT')
for obj in fire_objects: obj.select_set(True)
bpy.context.view_layer.objects.active=fire_objects[0]
bpy.ops.object.join()
cloud=bpy.context.object
cloud.name='Explosion/merged turbulent fire cloud'
remesh=cloud.modifiers.new('Join expanding fire plumes','REMESH')
remesh.mode='VOXEL'
remesh.voxel_size=.04
bpy.ops.object.modifier_apply(modifier=remesh.name)
texture=bpy.data.textures.new('Fire silhouette turbulence',type='CLOUDS')
texture.noise_scale=.11
texture.noise_depth=2
displace=cloud.modifiers.new('Ragged expanding fire edge','DISPLACE')
displace.texture=texture
displace.strength=.16
for face in cloud.data.polygons: face.use_smooth=True
groups['Explosion']=[cloud]
report['Explosion']={'technique':'Merged and displaced emissive procedural fire cloud','center':[-.95,1.2,1.45]}
import_model('Kami','kami_body.glb',(-1.88,-2,-1.65),height=2.1,rotation=(0,-6,-12),
             poses=[('limb_20','Y',-8),('limb_19','Y',8)])
import_model('Krystal','krystal_body.glb',(-.9,-2.6,-1.25),height=2.65,rotation=(0,5,-10),
             poses=[('limb_20','Y',-8),('limb_19','Y',12)])
import_model('Panther','panther_body.glb',(1.62,-2.1,-1.25),height=2.9,rotation=(0,-7,14),
             poses=[('limb_20','Y',10),('limb_19','Y',-12),('limb_04','Z',-15)])
import_model('Wolf','wolf_body.glb',(.35,-3.8,-1.05),height=3.2,rotation=(0,7,-8),
             poses=[('limb_20','Y',-12),('limb_19','Y',15),('limb_04','Z',18),('limb_07','Z',-12)])

for image in bpy.data.images:
    if image.source == 'FILE' and not image.packed_file and image.has_data:
        image.pack()
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'starwolf64-cover-scene-v3.blend'))
(OUT/'cover-scene-v3.json').write_text(json.dumps(report,indent=2)+'\n')
for name in groups:
    if '--only' in sys.argv and name not in sys.argv[sys.argv.index('--only')+1].split(','):
        continue
    for other, objects in groups.items():
        for obj in objects:
            obj.hide_render = other != name
    scene.render.filepath = str(RENDERS/(name.lower()+'.png'))
    bpy.ops.render.render(write_still=True)
for objects in groups.values():
    for obj in objects:
        obj.hide_render = False
scene.render.filepath = str(RENDERS/'all-models.png')
bpy.ops.render.render(write_still=True)
print('Rendered actual models:', list(groups))
