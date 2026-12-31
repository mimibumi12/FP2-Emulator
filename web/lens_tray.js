import * as T from './vendor/three.module.min.js'
import {shadowFor} from './tray.js'

const {clamp,lerp,smoothstep}=T.MathUtils
const V=(...args)=>new T.Vector3(...args)

// Reparent the actual GLB once. The carrier pivots about its centre in
// millimetres. The original flange remains the lens control coordinate origin.
export function createLensTray(scene,lens,outline,mounted,post,poll,toast,sound){
 const flange=lens.getWorldPosition(V()),seat=lens.getWorldQuaternion(new T.Quaternion())
 const end=flange.clone().add(V(0,0,-30))
 const object=new T.Group(),size=88
 object.name='S-R1840 carrier'
 scene.add(object)
 object.position.copy(end)
 object.quaternion.copy(seat)
 object.attach(lens)
 const face=new T.Quaternion().setFromEuler(new T.Euler(.13,-.42,.04))
 const tilt=new T.Quaternion().setFromEuler(new T.Euler(.24,-.57,-.14))
 const shadow=shadowFor(object,size,outline.map(v=>object.worldToLocal(v.clone())))
 const item={key:'LENS',object,size,face,tilt,shadow}
 const target=V(),dir=V(),turn=new T.Quaternion(),zAxis=V(0,0,1)
 // At zero the pin is locked. Moving outwards, unlock first, turn
 // against the flange, lift clear at the index mark, then move to tray.
 // Mounting traverses these same stops in reverse.
 const aligned=.69,inserted=.46,unlocked=.12
 const entryAngle=T.MathUtils.degToRad(51.65)
 let path=mounted?0:1,hold=null,busy=false,goal=mounted
 const parked=()=>path===1&&!mounted&&!goal&&!hold&&object.visible
 const margin=()=>smoothstep(path,aligned,1)
 const reduced=matchMedia('(prefers-reduced-motion: reduce)')
 function sync(attached){
  if(mounted===attached)return
  mounted=goal=attached
  hold=null
 }
 function mount(value){
  if(!busy&&mounted===goal)goal=value
 }
 async function publish(){
  busy=true
  try{
   await post('lens/mount',goal?'1':'0')
   sync(goal)
   poll()
  }catch{
   goal=mounted
   toast('镜头装卸未同步，请重试')
  }finally{busy=false}
 }
 function hit(ray){
  return parked()&&ray.intersectObject(object,true).length>0
 }
 function move(x,y,ray){
  if(!hold)hold={snap:0,returning:false,amount:1}
  hold.x=x;hold.y=y
  hold.near=ray.distanceSqToSegment(flange,end)<30**2
  return hold.near
 }
 function finish(commit){
  if(!hold)return
  if(commit&&hold.near)return mount(true)
  hold.returning=true
  hold.near=false
 }
 function update(dt){
  if(hold){
   const gap=Number(hold.near)-hold.snap
   hold.snap+=clamp(gap,-dt/.13,dt/.13)
   if(hold.returning&&(hold.amount-=dt/.2)<=0)hold=null
   if(goal&&hold?.snap===1){
    // Even a fast drop first reaches the marked insertion orientation.
    path=aligned
    hold=null
   }
   return true
  }
  const stop=goal?0:1
  if(path!==stop){
   path=reduced.matches?stop:path+clamp(stop-path,-dt/1.05,dt/1.05)
   // Only the final spring return of a local insertion makes this
   // sound. Loading, dropping away from the mount and syncing are silent.
   if(path===0&&goal!==mounted)sound('lensLock')
   return true
  }
  // Wait until the last pose has actually rendered before connecting
  // the mount contacts. Reversing a cancelled drag never reaches here.
  if(mounted!==goal&&!busy)publish()
  return false
 }
 function layout(camera,w,h,split,other){
  if(!object.visible)return
  const f=hold?lerp(1,aligned,hold.snap):path
  const lift=smoothstep(f,inserted,aligned),travel=smoothstep(f,aligned,1)
  object.position.copy(end)
  object.position.z-=16*lift
  object.quaternion.copy(seat)
  object.rotateOnAxis(zAxis,entryAngle*smoothstep(f,unlocked,inserted))
  object.scale.setScalar(1)
  shadow.plane.visible=false
  if(travel){
   const unit=(camera.right-camera.left)/(w*camera.zoom)
   const pixels=Math.min(w*.142,h*.203,200)
   const scale=unit*pixels/size
   const x=w*.097,y=h*(split?.258:lerp(.49,.239,other))
   const px=hold?lerp(x,hold.x,hold.amount):x,py=hold?lerp(y,hold.y,hold.amount):y
   camera.getWorldDirection(dir)
   target.set(px*2/w-1,1-py*2/h,-1).unproject(camera).addScaledVector(dir,57-camera.near)
   object.position.lerp(target,travel)
   object.quaternion.slerp(turn.copy(camera.quaternion).multiply(tilt),travel)
   object.scale.setScalar(lerp(1,scale,travel))
   if(travel>.95){
    shadow.project(tilt)
    shadow.plane.visible=true
    shadow.plane.material.opacity=(hold?.13:.24)*smoothstep(travel,.95,1)
    shadow.plane.position.set(0,-unit*(hold?14:7),-pixels*unit*.65).applyQuaternion(camera.quaternion).add(target)
    shadow.plane.quaternion.copy(camera.quaternion)
    shadow.plane.scale.setScalar(pixels*unit*256/165)
   }
  }
  object.updateMatrixWorld()
 }
 function visible(on){
  object.visible=on
  if(!on)shadow.plane.visible=false
 }
 return {sync,mount,hit,move,finish,layout,update,margin,visible,parked,
  get release(){
   return smoothstep(path,0,unlocked)*clamp(1-16*smoothstep(path,inserted,aligned)/1.1,0,1)
  },
  get seated(){return path===0&&goal&&mounted&&object.visible},
  get detached(){return parked()?item:null}}
}
