import * as T from './vendor/three.module.min.js'

// In the GLB the left face is +X. Work in millimetres from the mouth
// of the STEP recess, with the long side of each receptacle along Y.
const ports=[['USB_10G',3.55,-1],['USB_AUX',19.55,1]]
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
 const grip=loft([
  [.46,0,0,0],[.46,5.26,2.63,2.2],[.5,5.54,2.92,2.41],
  [.66,5.76,3.13,2.5],[.91,5.84,3.21,2.57],[1.22,5.85,3.22,2.58],
  [13.02,5.78,3.18,2.54],[13.48,5.69,3.09,2.48],
  [13.89,5.37,2.93,2.42],[14.16,4.8,2.72,2.34],
  [14.26,4.22,2.51,2.32],[14.28,3.58,2.41,2.24],[14.28,0,0,0]
 ])
 const jacket=[[13.91,2.34],[14.38,2.34],[14.55,2.22],[14.6,2.11]]
 for(let i=0;i<4;i++){
  const x=14.9+i*1.68,r=2.1-.065*i
  jacket.push([x,r],[x+.34,r-.012],[x+.42,r-.13],[x+.64,r-.14],[x+.72,r-.034])
 }
 jacket.push([22.42,1.79],[22.81,1.73],[22.91,1.69],[22.91,1.43])
 // The circular part uses a near-zero flat span so its quadrant seams
 // share the same outward normals as the squarer moulding.
 const relief=loft(jacket.map(([x,r])=>[x,r,r,r-.0001]))
 // A shallow, low-contrast USB stamp follows the mould's slight draft.
 const ink=new T.Shape()
 ink.moveTo(3.38,0)
 for(const [x,y] of [[4.85,.77],[4.85,.16],[7.55,.16],[6.45,1.26],
                     [5.28,1.26],[5.28,1.58],[6.58,1.58],[8,.16],
                     [10.36,.16],[10.36,-.16],[9.12,-.16],[7.68,-1.6],
                     [6.9,-1.6],[6.9,-1.28],[7.55,-1.28],[8.67,-.16],
                     [4.85,-.16],[4.85,-.77]])ink.lineTo(x,y)
 ink.closePath()
 const dot=(x,y,r)=>new T.Shape().absarc(x,y,r,0,Math.PI*2)
 const box=new T.Shape()
 box.moveTo(4.78,.87);box.lineTo(5.88,.87);box.lineTo(5.88,1.97);box.lineTo(4.78,1.97);box.closePath()
 const mark=new T.ShapeGeometry([ink,box,dot(6.56,-1.425,.56),dot(10.42,0,.84)])
 mark.rotateY(.00339).translate(0,0,3.237)
 return {shell,insulator,grip,relief,mark}
}

// Dynamic tube. Parallel-transport a cross section down the centreline;
// update the existing positions and normals only while the lead is moving.
function flex(lead,side){
 const segments=64,sides=20,num=(segments+1)*sides
 const g=new T.BufferGeometry(),indices=[]
 const point=new T.BufferAttribute(new Float32Array(num*3),3).setUsage(T.DynamicDrawUsage)
 const normal=new T.BufferAttribute(new Float32Array(num*3),3).setUsage(T.DynamicDrawUsage)
 const ring=[]
 for(let j=0;j<sides;j++){
  const a=2*Math.PI*j/sides
  ring.push([Math.cos(a),Math.sin(a)])
  for(let i=0;i<segments;i++){
   const a=i*sides+j,b=i*sides+(j+1)%sides
   indices.push(a,b,a+sides,b,b+sides,a+sides)
  }
 }
 g.setIndex(indices);g.setAttribute('position',point);g.setAttribute('normal',normal)
 lead.geometry=g
 const curve=new T.CubicBezierCurve3(V(22.6,0,0),V(34+side*3,0,0),V(),V())
 const axis=V(),a=V(),b=V(),n=V()
 const path=Array.from({length:segments+1},()=>V())
 return (gravity,split,eye)=>{
  const offset=lead.parent.position
  // The upper lead takes the wider bend. The two tails fan apart, leaving
  // access to the other plug even when looking directly at this side.
  const inverted=smoothstep(-gravity.x,0,.85)
  const fan=side*(split?5:19)
  curve.v2.set(44+side*10,-30*inverted,fan).addScaledVector(gravity,38)
  curve.v3.set(51+side*10,-100*inverted,fan*2.3).addScaledVector(gravity,238)
  for(let i=0;i<=segments;i++){
   const p=path[i]
   const t=(i/segments)**1.38
   curve.getPoint(t,p)
   if(split)p.x+=480*t**6
   // The first bend cannot fold into the body, even if the socket faces
   // up. Let the tail turn back only after it has cleared the underside.
   if(p.x<12&&p.y>-68){
    const w=smoothstep(-p.y,44,68)
    p.x+=(12-p.x)*(1-w)
   }
   // During rapid rotations the tail may still be swinging towards the
   // eye. Keep it behind the pulled-out accessories in the foreground.
   if(!split){
    const depth=eye.dot(p)+eye.dot(offset)+eye.x*56.35-eye.z*6.145
    const over=Math.max(0,depth-105)
    p.addScaledVector(eye,-over*over/(over+5))
   }
  }
  a.set(0,1,0)
  for(let i=0;i<=segments;i++){
   const p=path[i]
   if(i===0)axis.set(1,0,0)
   else axis.subVectors(path[Math.min(segments,i+1)],path[i-1]).normalize()
   b.crossVectors(axis,a).normalize()
   a.crossVectors(b,axis).normalize()
   const radius=1.56
   for(let j=0;j<sides;j++){
    const [u,v]=ring[j]
    n.copy(a).multiplyScalar(u).addScaledVector(b,v)
    const index=i*sides+j
    point.setXYZ(index,p.x+n.x*radius,p.y+n.y*radius,p.z+n.z*radius)
    normal.setXYZ(index,n.x,n.y,n.z)
   }
  }
  point.needsUpdate=normal.needsUpdate=true
  g.computeBoundingSphere()
 }
}

function cable(shapes,key,y,side){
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
 parts.push(add('Overmould',shapes.grip,0x212225,.48,.09))
 for(const angle of [0,Math.PI])add('Stamp',shapes.mark,0x37383b,.40,.08).rotation.x=angle
 parts.push(add('Strain relief',shapes.relief,0x17181b,.57,.04))
 const lead=add('Cable',new T.BufferGeometry(),0x191a1c,.59,.015)
 const bend=flex(lead,side)
 const value={group,parts,key,y,connected:false,progress:0}
 value.advance=(dt,gravity,moved,split,eye)=>{
  const goal=Number(value.connected)
  const moving=Math.abs(value.progress-goal)>0
  if(!moving&&(!goal||!moved))return false
  const t=value.progress+=Math.sign(goal-value.progress)*Math.min(dt/.31,Math.abs(goal-value.progress))
  group.visible=t>0
  if(!group.visible)return true
  group.position.x=19*(1-smoothstep(t,.04,.96))
  const opacity=smoothstep(t,0,.24)
  for(const mesh of group.children){
   const mat=mesh.material
   mat.opacity=opacity
   const fading=opacity<1
   if(mat.transparent!==fading){
    mat.transparent=fading;mat.depthWrite=!fading;mat.needsUpdate=true
   }
  }
  bend(gravity,split,eye)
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
 function setConnected(key,connected){
  const s=sockets.find(s=>s.key===key)
  if(s)s.connected=!!connected
 }
 // The view orbits a stationary model. Transform screen gravity into the
 // same local frame and let the hanging lead settle with damped inertia.
 const eye=V(),previous=V(),target=V(),down=V(0,-1,0),speed=V(),force=V()
 let wasSplit=false
 function update(dt,yaw=0,pitch=0,split=false){
  const s=Math.sin(pitch),cy=Math.cos(pitch)
  eye.set(-Math.sin(yaw)*cy,s,-Math.cos(yaw)*cy)
  if(split)target.set(0,-1,0)
  else target.set(-Math.sin(yaw)*s,-Math.cos(pitch),-Math.cos(yaw)*s)
  let moved=split!==wasSplit||!split&&eye.distanceToSquared(previous)>1e-10
  previous.copy(eye)
  wasSplit=split
  if(split||sockets.every(c=>!c.progress&&!c.connected)){
   down.copy(target);speed.set(0,0,0)
  }else if(down.distanceToSquared(target)+speed.lengthSq()>.000001){
   const steps=Math.ceil(dt*120)
   for(let i=0;i<steps;i++){
    force.subVectors(target,down).multiplyScalar(145).addScaledVector(speed,-17)
    speed.addScaledVector(force,dt/steps)
    down.addScaledVector(speed,dt/steps)
   }
   moved=true
  }
  let dirty=false
  for(const c of sockets)dirty=c.advance(dt,down,moved,split,eye)||dirty
  return dirty
 }
 return {hit,setConnected,update}
}
