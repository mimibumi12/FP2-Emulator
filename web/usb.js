import * as T from './vendor/three.module.min.js'

// In the GLB the left face is +X. Work in millimetres from the mouth
// of the STEP recess, with the long side of each receptacle along Y.
const ports=[['USB_10G',3.55],['USB_AUX',19.55]]
const V=(...v)=>new T.Vector3(...v)
const {smoothstep}=T.MathUtils

// Loft rounded sections along X. Following a profile back through its
// inside creates a hollow plug which clears the receptacle's contact tongue.
function loft(rows){
 const pos=[],norm=[],idx=[],steps=10,count=4*(steps+1)
 for(const [i,[x,a,b,r]] of rows.entries()){
  const prev=rows[Math.max(0,i-1)],next=rows[Math.min(i+1,rows.length-1)]
  const dx=next[0]-prev[0],da=next[1]-prev[1],db=next[2]-prev[2]
  for(let k=0;k<count;k++){
   const q=Math.floor(k/(steps+1)),f=(q+k%(steps+1)/steps)*Math.PI/2
   const u=Math.cos(f),v=Math.sin(f)
   pos.push(x,(q===0||q===3?a-r:r-a)+r*u,(q<2?b-r:r-b)+r*v)
   const n=V(-da*u*u-db*v*v,dx*u,dx*v).normalize()
   norm.push(n.x,n.y,n.z)
   if(i){
    const h=i*count+k,j=i*count+(k+1)%count
    if(prev[1])idx.push(h-count,j-count,h)
    if(a)idx.push(j-count,j,h)
   }
  }
 }
 const g=new T.BufferGeometry()
 g.setAttribute('position',new T.Float32BufferAttribute(pos,3))
 g.setAttribute('normal',new T.Float32BufferAttribute(norm,3))
 g.setIndex(idx)
 return g
}

function plug(){
 // STEP face 4019 at x=-41.10, shield stop at -34.90. Keep the
 // insertion depth under 6.2 mm, and leave a short steel shoulder outside.
 const shell=loft([
  [1,3.77,.94,.78],[-5.87,3.77,.94,.78],[-5.98,3.8,.97,.8],
  [-6,3.84,1,.82],[-6,4.01,1.14,.91],[-5.91,4.07,1.19,.96],
  [-5.79,4.08,1.20,.97],[.65,4.08,1.20,.97]
 ])
 const insulator=loft([
  [.43,3.53,.51,.32],[-5.72,3.53,.51,.32],[-5.81,3.6,.58,.39],
  [-5.81,3.8,.96,.79],[-5.72,3.81,.98,.8],[.57,3.81,.98,.8]
 ])
 // Restore the 3.03 mm longitudinal roll, retaining the 0.12 mm
 // edge break on both end faces and the circular braid seat.
 const grip=loft([
  [.4,0,0,0],[.4,5.54,2.99,2.91],[.416,5.6,3.05,2.97],
  [.46,5.644,3.094,3.014],[.52,5.66,3.11,3.03],
  [.65,5.66,3.11,3.03],[18.29,5.66,3.11,3.03],
  [18.42,5.66,3.11,3.03],[18.48,5.644,3.094,3.014],
  [18.524,5.6,3.05,2.97],[18.54,5.54,2.99,2.91],
  [18.54,2.56,2.56,2.55],
  [18.51,2.49,2.49,2.48],[18.44,2.46,2.46,2.45],[18.1,2.46,2.46,2.45]
 ])
 // Triangulate across the end cap instead of converging at a single
 // vertex. A ray exactly down the axis must still hit the plug.
 const rim=new T.Shape()
 for(let i=0;i<41;i++){
  const a=2*Math.PI*i/41
  const u=2.47*Math.cos(a),v=2.47*Math.sin(a)
  if(i)rim.lineTo(u,v)
  else rim.moveTo(u,v)
 }
 rim.closePath()
 const socket=new T.ShapeGeometry(rim).rotateY(Math.PI/2).translate(18.24,0,0)
 const bolt=new T.Shape()
 bolt.moveTo(-1.26,3.26)
 for(const [x,y] of [[-2.98,-.51],[-1.51,-.18],[-2.05,-1.91],[-2.5,-1.56],
  [-2.47,-3.25],[-1.02,-2.25],[-1.61,-2.13],[.04,.93],[-1.56,.57],[.12,3.26]])bolt.lineTo(x,y)
 bolt.closePath()
 const mark=new T.ShapeGeometry(bolt)
 mark.center().rotateZ(Math.PI/2).translate(9.47,0,3.118)
 // Both leads share a rigid cylinder along the plug's local X axis.
 const lead=new T.CylinderGeometry(radius,radius,length,40,1,true)
 lead.rotateZ(-Math.PI/2).translate(exit+length/2,0,0)
 return {shell,insulator,grip,socket,mark,lead,braid:weave()}
}

// The longitudinal fade is part of the weave, independent of the pose.
const radius=2.28,focus=10,length=focus+6,exit=18.28,repeats=10
function weave(){
 const size=128,pitch=2*Math.PI*radius/repeats
 const height=Math.ceil(size*length/pitch)
 const data=new Uint8Array(size*height*4)
 for(let y=0;y<height;y++){
  const distance=length*y/(height-1)
  const detail=1-smoothstep(distance,focus-3,length-1)
  const opacity=1-smoothstep(distance,focus-3,length)
  for(let x=0;x<size;x++){
   // Interlace diagonal yarns in pairs, with finer filaments per strand.
   const a=2*(x/size+distance/pitch),b=2*(x/size-distance/pitch)
   const over=((Math.floor(a)+Math.floor(b))&3)<2
   const t=over?a:b,s=over?b:a
   const crown=Math.pow(Math.abs(Math.sin(Math.PI*t)),.48)
   const filament=.92+.08*Math.cos(Math.PI*8*t)
   const v=51+195*crown*filament*(.94+.06*Math.abs(Math.sin(Math.PI*s)))
   const i=4*(y*size+x)
   data[i]=data[i+1]=data[i+2]=168+(v-168)*detail
   data[i+3]=Math.round(255*opacity)
  }
 }
 const map=new T.DataTexture(data,size,height)
 map.wrapS=T.RepeatWrapping
 map.repeat.x=repeats
 map.generateMipmaps=true
 map.minFilter=T.LinearMipmapLinearFilter;map.magFilter=T.LinearFilter
 map.anisotropy=4;map.needsUpdate=true
 return map
}

function cable(shapes,key,y){
 const group=new T.Group()
 group.name=key
 group.visible=false
 group.position.y=y
 const parts=[]
 function add(kind,geometry,color,roughness,metalness){
  const m=new T.MeshStandardMaterial({name:kind,color,roughness,metalness})
  const mesh=new T.Mesh(geometry,m)
  mesh.name=key+' '+kind
  group.add(mesh)
  return mesh
 }
 add('Steel shell',shapes.shell,0xbcb9b0,.27,.82)
 add('Insulator',shapes.insulator,0x101011,.72,0)
 parts.push(add('Overmould',shapes.grip,0x242425,.37,.035))
 parts.push(add('Cable recess',shapes.socket,0x101011,.65,0))
 for(const angle of [0,Math.PI])add('Thunderbolt mark',shapes.mark,0xbdbdbd,.49,.05).rotation.x=angle
 const lead=add('Cable',shapes.lead,0x2b2b2d,.72,0)
 lead.material.map=lead.material.bumpMap=shapes.braid
 lead.material.bumpScale=.085
 lead.material.transparent=true
 lead.material.depthWrite=false
 const value={group,parts,key,y,connected:false,progress:0,travel:0,contact:null}
 value.advance=dt=>{
  const goal=Number(value.connected)
  if(value.progress===goal)return false
  const duration=value.connected ? .48 : .40
  const t=value.progress+=Math.sign(goal-value.progress)*Math.min(dt/duration,Math.abs(goal-value.progress))
  // The steel tip meets the socket near the end of insertion, and
  // separates near the start of withdrawal. Consume each cue once.
  if(value.contact&&(value.connected?t>=.86:t<=.84)){
   value.contact(value.connected)
   value.contact=null
  }
  if(t===0||t===1)value.travel=0
  group.visible=t>0
  if(t===1)group.position.x=0
  return true
 }
 return value
}

export function createUSB(root){
 const mount=new T.Group()
 mount.name='USB connectors'
 mount.position.set(.05635,0,-.006145)
 mount.scale.setScalar(.001)
 root.add(mount)
 const shapes=plug()
 const sockets=ports.map(params=>cable(shapes,...params))
 for(const s of sockets)mount.add(s.group)
 const blockers=[]
 root.traverse(o=>{
  if(o.name==='ConnectorBoots'||o.name.startsWith('Strap_lug_L'))blockers.push(o)
 })
 const local=new T.Ray(),inverse=new T.Matrix4(),at=V()
 const face=new T.Plane(V(1,0,0),0)
 const hull=new T.Box3(V(-112.6,-34.95,-10.16),V(-.02,35.45,21.05))
 function hit(raycaster){
  mount.updateWorldMatrix(true,true)
  local.copy(raycaster.ray).applyMatrix4(inverse.copy(mount.matrixWorld).invert())
  let best='',distance=Infinity
  // Empty openings are a pair of rounded slots in the side panel, not
  // the entire surrounding strip with its indicator and connector covers.
  if(local.direction.x<-.18&&local.intersectPlane(face,at)){
   for(const s of sockets){
    if(s.connected)continue
    const edge=Math.hypot(Math.max(0,Math.abs(at.y-s.y)-3.275),Math.max(0,Math.abs(at.z)-.28))
    if(edge>1.40)continue
    best=s.key
    distance=mount.localToWorld(at).distanceTo(raycaster.ray.origin)
   }
  }
  for(const s of sockets){
   if(!s.connected||!s.group.visible)continue
   const nearest=raycaster.intersectObjects(s.parts,false)[0]
   if(!nearest||nearest.distance>=distance)continue
   best=s.key;distance=nearest.distance
  }
  if(!best)return ''
  if(local.direction.x>0&&local.intersectBox(hull,at)&&
     mount.localToWorld(at).distanceTo(raycaster.ray.origin)<distance)return ''
  if(raycaster.intersectObjects(blockers,true)[0]?.distance<distance-.001)return ''
  return best
 }
 function setConnected(key,connected,contact=null){
  const s=sockets.find(s=>s.key===key)
  if(!s||s.connected===connected)return
  s.connected=connected
  s.contact=contact
 }
 // Measure the distance to leave the view along the socket axis. End-on,
 // the first plane crossed is the near plane. In split view clear both.
 const frustum=new T.Frustum(),projection=new T.Matrix4(),origin=V(),axis=V()
 function clearance(view){
  frustum.setFromProjectionMatrix(projection.multiplyMatrices(view.projectionMatrix,view.matrixWorldInverse))
  let distance=Infinity
  for(const plane of frustum.planes){
   const rate=-plane.normal.dot(axis)
   // Allow for the 6 mm steel tip and its lateral extent.
   if(rate>0)distance=Math.min(distance,(plane.distanceToPoint(origin)+9)/rate)
  }
  return distance
 }
 function layout(view,secondView){
  for(const socket of sockets){
   const {group,y,progress}=socket
   if(progress===0||progress===1)continue
   if(!socket.travel){
    mount.localToWorld(origin.set(0,y,0))
    axis.set(1,0,0).transformDirection(mount.matrixWorld)
    socket.travel=Math.max(14,clearance(view),secondView?clearance(secondView):0)
   }
   // Keep the final seating stroke and its sound timing independent of zoom.
   const out=1-progress
   group.position.x=14*smoothstep(out,0,.5)+(socket.travel-14)*smoothstep(out,.24,1)
  }
 }
 function update(dt){
  let dirty=false
  for(const c of sockets)dirty=c.advance(dt)||dirty
  return dirty
 }
 return {hit,setConnected,update,layout}
}
