"""Optional local product views. Run from this folder with Blender in background mode."""
import bpy, mathutils, math, json, struct
from pathlib import Path
if not bpy.app.background:
    raise RuntimeError("Use a separate Blender --background --factory-startup process")
here = Path(__file__).parent
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(here/'S-R1840.glb'))
s=bpy.context.scene
s.render.engine='CYCLES'
s.cycles.samples=18
s.cycles.max_bounces=5
s.cycles.use_denoising=True
s.render.resolution_x=1152
s.render.resolution_y=1152
s.render.resolution_percentage=100
s.render.image_settings.file_format='PNG'
s.render.film_transparent=False
s.view_settings.view_transform='AgX'
s.view_settings.look='AgX - Medium High Contrast'
s.view_settings.exposure=.38
s.world=bpy.data.worlds.new("Studio")
s.world.use_nodes=True
bg=s.world.node_tree.nodes['Background']
bg.inputs[0].default_value=(.24,.26,.285,1)
bg.inputs[1].default_value=.55
camera=bpy.data.cameras.new("Camera")
camera.type='ORTHO'
camera.ortho_scale=.113
c=bpy.data.objects.new('Camera',camera)
s.collection.objects.link(c)
s.camera=c
center=mathutils.Vector((0,-.032,0))
def aim(o,loc):
    o.location=mathutils.Vector(loc)
    o.rotation_euler=(center-o.location).to_track_quat('-Z','Y').to_euler()
for i,(xyz,w,h,pow,col) in enumerate([
    ((-.07,-.11,.11),.085,.135,.43,(.92,.96,1)),
    ((.085,.015,.095),.032,.17,.31,(1,.98,.95)),
    ((-.08,.075,.01),.03,.12,.3,(1,.94,.88)),
    ((.04,-.09,-.09),.095,.056,.125,(.8,.9,1)),
    ((-.01,.1,-.025),.07,.08,.096,(.83,.95,1)),
    ]):
    d=bpy.data.lights.new(str(i),'AREA')
    d.shape='RECTANGLE'; d.size=w; d.size_y=h; d.energy=pow; d.color=col
    o=bpy.data.objects.new(str(i),d)
    s.collection.objects.link(o); aim(o,xyz)
# Orient a neutral cyclorama perpendicular to the lens axis for the cover shot.
bpy.ops.mesh.primitive_plane_add(size=3,location=(0,.004605,0),rotation=(math.pi/2,0,0))
ground=bpy.context.object
ground_mat=bpy.data.materials.new('Paper')
ground_mat.use_nodes=True
bsdf=ground_mat.node_tree.nodes.get('Principled BSDF')
bsdf.inputs['Base Color'].default_value=(.77,.79,.81,1)
bsdf.inputs['Roughness'].default_value=.88
ground.data.materials.append(ground_mat)
# Slim softboxes reflected by the front group, without extra diffuse fill.
cards=[]
for x,y,z,w,h,roll,power,rgb in [
        (-.038,-.242,.038,.074,.017,-.48,.031,(.85,.79,1)),
        (.058,-.242,-.050,.066,.014,-.27,.014,(.68,1,.94))]:
    light=bpy.data.lights.new('Strip','AREA')
    light.shape='RECTANGLE'
    light.size,light.size_y,light.energy,light.color=w,h,power,rgb
    card=bpy.data.objects.new('Strip',light)
    card.visible_diffuse=False
    s.collection.objects.link(card)
    aim(card,(x,y,z))
    card.rotation_euler.rotate_axis('Z',roll)
    cards.append(card)
for label,loc in [('hero',(-.069,-.112,.149)),('front',(0,-.17,0)),('top',(0,-.03201,.155)),('rear',(.01,.145,.04))]:
    for card in cards:card.hide_render=label not in ('front','hero')
    s.cycles.samples=18
    s.cycles.use_adaptive_sampling=True
    s.cycles.adaptive_threshold=.012
    # The lower fill lights the barrel without clipping the coated front.
    bpy.data.objects["3"].visible_glossy=label!="hero"
    ground.hide_render=label!='hero'
    camera.ortho_scale=.113 if label=='hero' else .091
    aim(c,loc)
    if label=='hero':
        back=(c.location-center).normalized()
        right=mathutils.Vector((0,-1,0)).cross(back).normalized()
        c.rotation_euler=mathutils.Matrix([right,back.cross(right),back]).transposed().to_euler()
    if label=='top': c.rotation_euler=(0,0,math.pi)
    s.render.filepath=str(here/(label+'.png'))
    bpy.ops.render.render(write_still=True)


for card in cards:card.hide_render=True
# Orthographic sequence at the actual printed stations. Blender imports glTF
# +Z as -Y, so the angles and translations must both be negated.
raw=(here/'S-R1840.glb').read_bytes()
doc=json.loads(raw[20:20+struct.unpack_from('<I',raw,12)[0]])
stops=next(n['extras']['scaleStops'] for n in doc['nodes'] if n['name']=='ZoomRing')
root=bpy.data.objects['S-R1840']
# The dot is the mechanical transport position. This view does not move
# the simulated zoom sensor outside its optical range.
poses={n['name']:n.get('extras',{}) for n in doc['nodes']}
angle,front,middle=poses['ZoomRing']['retractedPose']
for n,delta in [('Extension',front),('MiddleSleeve',middle)]:
    bpy.data.objects[n].location.y=-delta*.001
bpy.data.objects['ZoomRing'].rotation_mode='XYZ'
bpy.data.objects['ZoomRing'].rotation_euler.y=-math.radians(angle)
ground.hide_render=True
c.location=(0,-.018,.29)
c.rotation_euler=(0,0,math.pi)
s.render.resolution_y=800
s.render.filepath=str(here/'parked.png')
bpy.ops.render.render(write_still=True)
bpy.data.objects['FocusSelector'].location.y=-poses['FocusSelector']['afTravelMm']*.001
center=mathutils.Vector((0,-.017,0))
aim(c,(.13,-.029,.045))
back=(c.location-center).normalized()
right=mathutils.Vector((0,-1,0)).cross(back).normalized()
c.rotation_euler=mathutils.Matrix([right,back.cross(right),back]).transposed().to_euler()
s.render.filepath=str(here/'slider.png')
bpy.ops.render.render(write_still=True)
# Look straight across the collar so the two detents and their witness marks
# are measured in the same projection as the switch close-up.
def detail(label,azimuth,span,w,h,sideways=False,shift=0,axis=.00835):
    theta=math.radians(azimuth)
    n=mathutils.Vector((-math.sin(theta),0,math.cos(theta)))
    right=mathutils.Vector((0,1,0)) if sideways else mathutils.Vector((-math.cos(theta),0,-math.sin(theta)))
    c.location=n*.20+right*shift+mathutils.Vector((0,-axis,0))
    c.rotation_euler=mathutils.Matrix([right,n.cross(right),n]).transposed().to_euler()
    camera.ortho_scale=span/1000
    s.render.resolution_x=w
    s.render.resolution_y=h
    s.render.filepath=str(here/(label+'.png'))
    bpy.ops.render.render(write_still=True)

for mode,mm in [('af',poses['FocusSelector']['afTravelMm']), ('mf',0)]:
    bpy.data.objects['FocusSelector'].location.y=-mm*.001
    detail(mode,-76.8,18,1000,670,True)
detail('inscriptions',3,61,2200,668)
# Dim the right softbox on the face-on print so the exposed
# collar texture can be compared directly with the surrounding finish.
s.view_settings.exposure=.45
light=bpy.data.objects["1"].data
power=light.energy
light.energy=power*.19
detail('badge',-29.8,13.5,1100,685,axis=.00815)
light.energy=power
# Reproduce the off-axis typography close-up at the reference resolution.
s.view_settings.exposure=-.26
s.cycles.samples=8
detail('type',10,26.1,1432,608,shift=.01420,axis=.00857)
s.view_settings.exposure=.38
for n in ['Extension','MiddleSleeve','FocusSelector']: bpy.data.objects[n].location.y=0
bpy.data.objects['ZoomRing'].rotation_euler.y=0

def duplicate(obj,parent):
    cp=obj.copy()
    cp.parent=parent
    s.collection.objects.link(cp)
    for child in obj.children:
        duplicate(child,cp)
    return cp
copies=[duplicate(root,None) for _ in range(len(stops)-1)]
for station,(focal,degrees,distance,_) in enumerate(stops):
    lens=([root]+copies)[station]
    lens.location.x=((len(stops)-1)/2-station)*.074
    children={obj.name.split('.')[0]:obj for obj in lens.children}
    ring=children['ZoomRing']
    ring.rotation_mode='XYZ'
    ring.rotation_euler.y=-math.radians(degrees)
    children['Extension'].location.y=-distance*.001
    print(focal/10,ring.rotation_euler.y,children['Extension'].location.y)
camera.ortho_scale=.456
s.render.resolution_x=3000
s.render.resolution_y=590
s.cycles.samples=18
c.location=(0,-.032,.23)
c.rotation_euler=(0,0,math.pi)
for light in [o for o in s.objects if o.type=='LIGHT']:
    light.location.x*=1.65
    light.data.size*=2.3
    light.data.size_y*=1.35
    light.data.energy*=1.8
s.render.filepath=str(here/'zoom.png')
bpy.ops.render.render(write_still=True)
