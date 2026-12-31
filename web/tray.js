import * as T from './vendor/three.module.min.js'
import {sdKey,seated} from './sdcard.js'

const {lerp,smoothstep}=T.MathUtils
const V=(...args)=>new T.Vector3(...args)

// Rebuild the soft silhouette only when the object turns relative to the eye.
// Take support points from the projected moulding, including the curved ends.
export function shadowFor(object,span,samples){
 const canvas=document.createElement('canvas')
 canvas.width=canvas.height=256
 const ctx=canvas.getContext('2d')
 const map=new T.CanvasTexture(canvas)
 const plane=new T.Mesh(new T.PlaneGeometry(1,1),new T.MeshBasicMaterial({
  map,transparent:true,depthWrite:false,toneMapped:false
 }))
 plane.raycast=()=>{}
 plane.name=object.name+' shadow'
 plane.visible=false
 object.parent.add(plane)
 const last=new T.Quaternion(0,0,0,0),p=V()
 function project(q){
  if(Math.abs(last.dot(q))>.999999)return
  last.copy(q)
  const outline=[]
  if(samples)for(const point of samples){
   p.copy(point).applyQuaternion(q)
   outline.push([p.x,-p.y])
  }
  else for(const child of object.children){
   const a=child.geometry.attributes.position
   child.updateMatrix()
   for(let i=0;i<a.count;i++){
    p.fromBufferAttribute(a,i).applyMatrix4(child.matrix).applyQuaternion(q)
    outline.push([p.x,-p.y])
   }
  }
  outline.sort((a,b)=>a[0]-b[0]||a[1]-b[1])
  const half=points=>{
   const stack=[]
   for(const c of points){
    while(stack.length>1){
     const b=stack[stack.length-1],a=stack[stack.length-2]
     if((b[0]-a[0])*(c[1]-a[1])>(b[1]-a[1])*(c[0]-a[0]))break
     stack.pop()
    }
    stack.push(c)
   }
   return stack
  }
  const hull=half(outline).concat(half(outline.reverse()))
  ctx.clearRect(0,0,256,256)
  ctx.beginPath()
  for(const [x,y] of hull)ctx.lineTo(128+165*x/span-300,128+165*y/span)
  ctx.shadowColor='rgba(22,19,16,.82)'
  ctx.shadowBlur=14;ctx.shadowOffsetX=300
  ctx.fill()
  map.needsUpdate=true
 }
 return {plane,project}
}

export function createTray(base,pack,card,state){
 const items=[
  {object:pack,sd:false,size:51.5,key:'BATTERY_PACK',path:'path',x:48.46,y:-2.12,
   face:new T.Quaternion().setFromEuler(new T.Euler(-Math.PI/2,0,Math.PI/2,'ZYX'))},
  {object:card,sd:true,size:32,key:sdKey,path:'sdPath',x:50.1,y:9.94,face:new T.Quaternion()}
 ]
 for(const item of items){
  item.shadow=shadowFor(item.object,item.size)
  item.tilt=new T.Quaternion().setFromEuler(new T.Euler(.11,-.17,-.045)).multiply(item.face)
 }
 const target=V(),forward=V(),offset=V(),orientation=new T.Quaternion()
 const local=new T.Ray(),inverse=new T.Matrix4(),point=V()
 const body=new T.Box3(V(-41,-14,-34),V(71,18,34.6))
 let hold=null,reach=0
 const parked=key=>items.find(i=>i.key===key&&state[i.path]===1)
 function move(item,x,y,ray,split){
  base.updateWorldMatrix(true,false)
  local.copy(ray).applyMatrix4(inverse.copy(base.matrixWorld).invert())
  let near=false
  if(!split&&local.direction.z<-.38){
   local.at((31-local.origin.z)/local.direction.z,point)
   // Keep the two adjacent snap regions disjoint, even when zoomed out.
   near=Math.abs(point.x-item.x)<(item.sd?16:20)&&
    (item.sd?point.y>7.35&&point.y<14.1:point.y>=-13.5&&point.y<=7.35)
  }else near=!!local.intersectBox(body,point)
  hold={item,x,y,near,blend:hold?.blend??0}
  return near
 }
 function finish(commit){
  if(!hold)return
  const {item,near}=hold
  if(commit&&near){
   hold.inserting=true
   return item
  }
  hold.rebound=1
  hold.near=false
 }
 function update(dt){
  const goal=hold&&!hold.rebound?1:0
  const framing=reach!==goal
  reach+=Math.sign(goal-reach)*Math.min(dt/.24,Math.abs(goal-reach))
  if(!hold)return framing
  const snap=hold.near?1:0
  const moving=snap!==hold.blend
  hold.blend+=Math.sign(snap-hold.blend)*Math.min(dt/.125,Math.abs(snap-hold.blend))
  if(!hold.rebound)return moving||framing
  hold.rebound=Math.max(0,hold.rebound-dt/.19)
  if(!hold.rebound)hold=null
  return true
 }
 function layout(camera,width,height,split,lensSpace=0){
  const unit=(camera.right-camera.left)/(width*camera.zoom)
  camera.getWorldDirection(forward)
  base.getWorldQuaternion(orientation).invert().multiply(camera.quaternion)
  for(const item of items){
   const {object,sd,x,y,shadow}=item,path=state[item.path]
   shadow.plane.visible=false
   if(!path){if(hold?.item===item)hold=null;continue}
   const held=hold?.item===item
   const lift=smoothstep(path,0,held&&hold.inserting?1:.43),place=smoothstep(path,.43,1)
   const snap=held?smoothstep(hold.blend,0,1):0
   const size=Math.min(width*.119,height*(split?.174:.201),180)*(sd?.75:1)
   const left=width*.093
   const top=height*(split?(sd?.786:.603):(sd?.646:.382)+.11*lensSpace)
   const blend=held?smoothstep(hold.rebound??1,0,1):0
   const px=held?lerp(left,hold.x,blend):left,py=held?lerp(top,hold.y,blend):top
   const scale=unit*size/item.size
   target.set(2*px/width-1,1-2*py/height,-1).unproject(camera).addScaledVector(forward,57-camera.near)
   base.worldToLocal(target)
   const start=sd?14.47+state.sdLift:3.82+state.lift*8.4
   const raised=sd?51.6:61.5
   object.position.set(x,y,lerp(start,raised,lift))
   object.quaternion.copy(sd?seated:identity)
   object.scale.setScalar(1)
   const free=place*(1-snap)
   if(free){
    object.position.lerp(target,free)
    object.quaternion.slerp(rotation.copy(orientation).multiply(item.tilt),free)
    object.scale.setScalar(lerp(1,scale,free))
    if(free>.95){
     shadow.project(item.tilt)
     shadow.plane.visible=true
     shadow.plane.material.opacity=(held?.13:.23)*smoothstep(free,.95,1)
     shadow.plane.position.copy(target).add(offset.set(0,-unit*(held?14:6),-size*unit*.66).applyQuaternion(orientation))
     shadow.plane.quaternion.copy(orientation)
     shadow.plane.scale.setScalar(size*unit*256/165)
    }
   }
   object.updateWorldMatrix(false,true)

  }
 }
 const identity=new T.Quaternion(),rotation=new T.Quaternion()
 function setTopView(top,camera,width,height){
  const following=hold&&!hold.near
  if(following)layout(camera,width,height,true)
  for(const item of items){
   if(!state[item.path])continue
   const show=!top||!!(following&&hold.item===item)
   item.object.visible=show
   item.shadow.plane.visible=show&&state[item.path]===1&&!(hold?.item===item&&hold.near)
  }
 }
 return {parked,move,finish,layout,update,setTopView,
  aligned:()=>!!hold?.near,
  busy:()=>!!hold,reach:()=>smoothstep(reach,0,1),
  margin:()=>smoothstep(Math.max(state.path,state.sdPath),.4,1)}
}
