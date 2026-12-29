import bpy,math,os,sys
from mathutils import Vector
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
bpy.ops.import_scene.gltf(filepath=os.path.abspath('../Sigma_FP2.glb'))
for o in sc.objects:
 print(o.name,list(o.dimensions))
sc.render.engine='CYCLES'
sc.cycles.samples=int(os.environ.get('SAMPLES',5))
sc.cycles.max_bounces=4
sc.cycles.use_denoising=True
sc.render.resolution_x=int(os.environ.get('WIDTH',1100));sc.render.resolution_y=int(sc.render.resolution_x*.72)
sc.render.resolution_percentage=100
sc.render.film_transparent=True
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium High Contrast'
sc.world=bpy.data.worlds.new('Studio');sc.world.use_nodes=True
nt=sc.world.node_tree
env=nt.nodes.new('ShaderNodeTexEnvironment')
env.image=bpy.data.images.load('/Applications/Blender.app/Contents/Resources/4.5/datafiles/studiolights/world/studio.exr')
nt.links.new(env.outputs[0],nt.nodes.get('Background').inputs[0]);nt.nodes.get('Background').inputs[1].default_value=.36
def point(o,tar=(0,0,0)):
 o.rotation_euler=(Vector(tar)-o.location).to_track_quat('-Z','Y').to_euler()
def light(pos,pow,w,h,color=(1,1,1)):
 bpy.ops.object.light_add(type='AREA',location=pos)
 o=bpy.context.object;point(o);o.data.energy=pow*.77;o.data.shape='RECTANGLE';o.data.size=w;o.data.size_y=h;o.data.color=color
light((-.16,-.13,.22),1.3,.2,.14)
light((.17,-.07,.09),.68,.08,.22,(.87,.93,1))
light((-.1,.16,.18),1.25,.2,.09)
light((.2,.18,.05),.7,.09,.17)
light((.02,-.12,-.12),.23,.18,.13)
bpy.ops.object.camera_add()
cam=bpy.context.object;sc.camera=cam;cam.data.lens=88;cam.data.clip_start=.005
for view,vec in [('front',(.47,-1,.305)),('back',(-.45,1,.28)),('straight',(0,-1,0)),('back2',(0,1,0)),('top',(0,.01,1)),('side',(1,-.25,.22))]:
 if view not in sys.argv:continue
 cam.location=Vector(vec).normalized()*.39;point(cam)
 sc.render.filepath=os.path.abspath(view+'.png')
 bpy.ops.render.render(write_still=True)
