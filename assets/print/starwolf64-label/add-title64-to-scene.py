"""Add the original title-menu sprite as an editable, unlit camera-facing card."""
from pathlib import Path
import math
import bpy

OUT=Path.cwd()/'assets/print/starwolf64-label'
bpy.ops.wm.open_mainfile(filepath=str(OUT/'starwolf64-cover-scene-v3.blend'))
image=bpy.data.images.load(str(OUT/'title-menu-64.png'),check_existing=True)
image.pack()
material=bpy.data.materials.new('64 — original CI8 title artwork, unlit')
material.use_nodes=True
nodes=material.node_tree.nodes
nodes.clear()
tex=nodes.new('ShaderNodeTexImage')
tex.image=image
tex.interpolation='Linear'
transparent=nodes.new('ShaderNodeBsdfTransparent')
emission=nodes.new('ShaderNodeEmission')
mix=nodes.new('ShaderNodeMixShader')
output=nodes.new('ShaderNodeOutputMaterial')
links=material.node_tree.links
links.new(tex.outputs['Color'],emission.inputs['Color'])
links.new(tex.outputs['Alpha'],mix.inputs[0])
links.new(transparent.outputs[0],mix.inputs[1])
links.new(emission.outputs[0],mix.inputs[2])
links.new(mix.outputs[0],output.inputs[0])
# Match the label's 8.2 mm sprite at (43, 47.9) mm on the 60.5 × 68.5 mm canvas.
bpy.ops.mesh.primitive_plane_add(size=1,location=(1.685,-8,-1.775),rotation=(math.pi/2,0,0))
card=bpy.context.object
card.name='Title-menu 64 — original silver/red sprite'
card.scale=(.82,.82,.82)
card.data.materials.append(material)
card.visible_shadow=False
card['source']='ast_title/a64LogoDL — original seven CI8 textures and RGBA16 palettes'
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'starwolf64-cover-scene-v4.blend'))
card_name,image_name=card.name,image.name
bpy.ops.wm.open_mainfile(filepath=str(OUT/'starwolf64-cover-scene-v4.blend'))
assert bpy.data.objects.get(card_name)
assert bpy.data.images.get(image_name).packed_file
print('Verified packed title-menu artwork in v4 scene')
