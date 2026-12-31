import * as T from './vendor/three.module.min.js'

// The GLB scale stops contain focal length, angle, extension and the V020
// sensor index. Motion between marks is mechanical, not a camera readback.
const {clamp,lerp,degToRad}=T.MathUtils

export function createLensControls(post,poll,redraw,toast,sound){
 let lens,ring,sleeve,middle,marks,radius,focus,stow
 let selector,af=null,switching=false
 let mounted=false,powered=false,retracted=false,fold=0,folding=false
 let steps=0,turns=0,turning=false,focusSample=0
 let sent=0,desired=0,confirmed=0,busy=false,queued=null,focal=null
 let preview=null,dragging=false,scheduled=0
 const bounds=new T.Box3(),focusBounds=new T.Box3()
 const body=new T.Box3(new T.Vector3(-56,-34,-16),new T.Vector3(56,34,22))
 const point=new T.Vector3(),centre=new T.Vector3(),axis=new T.Vector3()
 function bind(scene){
  lens=scene
  ring=lens.getObjectByName('ZoomRing')
  sleeve=lens.getObjectByName('Extension')
  middle=lens.getObjectByName('MiddleSleeve')
  selector=lens.getObjectByName('FocusSelector')
  focus=lens.getObjectByName('FocusRing')
  stow=ring.userData.retractedPose??[ring.userData.parkedAngle,ring.userData.parkedTravel,middle.userData.parkedTravel]
  marks=ring.userData.scaleStops
  if(!marks||!sleeve)return
  bounds.setFromObject(ring)
  bounds.getCenter(axis)
  focusBounds.setFromObject(focus)
  radius=(bounds.max.x-bounds.min.x)/2
  pose()
 }
 function interpolate(value,key,output){
  let i=1
  while(i<marks.length-1&&value>marks[i][key])i++
  const a=marks[i-1][key],b=marks[i][key]
  return lerp(output(i-1),output(i),clamp((value-a)/(b-a),0,1))
 }
 function pose(){
  if(selector)selector.position.z=af?selector.userData.afTravelMm/1000:0
  if(!marks||focal===null)return
  const [angle,front,inner]=stow
  const blend=T.MathUtils.smootherstep(fold,0,1)
  const degrees=preview??interpolate(focal,0,i=>marks[i][1])
  const z=interpolate(degrees,1,i=>marks[i][2])
  ring.rotation.z=degToRad(lerp(degrees,angle,blend))
  sleeve.position.z=lerp(z,front,blend)/1000
  middle.position.z=lerp(z*middle.userData.travelRatio,inner,blend)/1000
  focus.rotation.z=degToRad(steps*1.5)
  redraw()
 }
 function update(dt){
  const end=Number(retracted)
  if(end===fold||!lens)return false
  fold+=clamp(end-fold,-dt/.26,dt/.26)
  pose()
  return true
 }
 function sync(info,revision){
  mounted=info.lens==='S-R1840'&&info.lensMounted!==false
  powered=info.state==='running'
  const closed=!!info.lensRetracted,rotation=info.focusRing??0
  if(focal===null)fold=Number(closed)
  retracted=closed
  if(!mounted||!powered||closed)turns=0
  if(!mounted||closed){
   if(scheduled)cancelAnimationFrame(scheduled)
   scheduled=0;preview=queued=null;dragging=false
  }
  if(info.lens!=='S-R1840'||!Number.isInteger(info.zoomIndex)||!Number.isInteger(info.focal10)){
   focal=af=queued=null
   return
  }
  // A display request may predate the last POST. Even a fresh reply can
  // report a stale ADC sample while the camera is busy or in a menu.
  const fresh=revision===sent
  const previous=preview
  confirmed=info.zoomIndex
  if(!busy&&queued===null&&!dragging&&fresh){
   const target=info.zoomTarget??confirmed
   if(confirmed===target)preview=null
   else if(marks&&(target!==desired||preview===null))preview=interpolate(target,3,i=>marks[i][1])
   desired=target
  }
  focusSample=rotation
  const nextSteps=!turning&&fresh?rotation:steps
  const mode=typeof info.lensAF==='boolean'?info.lensAF:null
  if(focal===info.focal10&&af===mode&&steps===nextSteps&&previous===preview)return
  steps=nextSteps
  af=mode
  focal=info.focal10
  pose()
 }
 function move(index,degrees){
  if(!mounted||retracted||folding||focal===null)return
  preview=degrees
  pose()
  if(index===desired)return
  desired=queued=index
  if(!busy&&!scheduled)scheduled=requestAnimationFrame(flush)
 }
 async function flush(){
  scheduled=0
  if(busy||queued===null)return
  busy=true
  try{
   const sample=queued;queued=null
   await post('lens/zoom',String(sample))
   sent++
  }catch{
   if(queued===null){
    desired=confirmed
    preview=null
    pose()
    toast('镜头变焦未同步，请重试')
   }
  }finally{
   busy=false
   if(queued!==null){
    if(dragging)scheduled=requestAnimationFrame(flush)
    else flush()
   }else poll()
  }
 }
 function finish(){
  dragging=false
  if(scheduled){cancelAnimationFrame(scheduled);scheduled=0}
  if(queued!==null)flush()
  else if(!busy&&desired===confirmed){preview=null;pose()}
 }
 async function toggle(){
  if(switching||af===null)return
  switching=true
  try{
   const next=!af
   await post('lens/af',next?'1':'0')
   sound(next?'cine':'still')
   poll()
  }catch{
   toast('AF/MF 开关未同步，请重试')
  }finally{
   switching=false
  }
 }
 async function retract(closed){
  if(!mounted||folding||busy||closed===retracted||(closed&&desired!==0&&focal!==180))return
  folding=true
  try{
   await post('lens/retract',closed?'1':'0')
   poll()
  }catch{
   toast('镜头收纳状态未同步，请重试')
  }finally{
   folding=false
  }
 }
 // The focus encoder reports relative travel. Accumulate signed deltas
 // while a previous sample is in flight, unlike the absolute zoom encoder.
 async function rotate(delta){
  if(!mounted||!powered||retracted||!delta)return
  steps+=delta
  pose()
  turns+=delta
  if(turning)return
  turning=true
  try{
   while(turns){
    const step=clamp(turns,-127,127)
    turns-=step
    await post('lens/focus',String(step))
    sent++
    poll()
   }
  }catch{
   turns=0
   steps=focusSample
   pose()
   toast('对焦环未同步，请重试')
  }finally{
   turning=false
  }
 }
 function hit(ray){
  if(!mounted||!marks||focal===null||!lens.visible)return false
  if(ray.ray.direction.z<0&&ray.ray.intersectsBox(body))return false
  // Intersect the outer cylinder, rather than the tiny gaps between
  // individual ribs. Only its nearer face can be grasped.
  const {origin,direction}=ray.ray
  const x=origin.x-axis.x,y=origin.y-axis.y
  const d=direction.x**2+direction.y**2
  const b=x*direction.x+y*direction.y
  const discriminant=b*b-d*(x*x+y*y-radius*radius)
  if(d<1e-6||discriminant<0)return false
  ray.ray.at((-b-Math.sqrt(discriminant))/d,point)
  const zoom=point.z>=bounds.min.z&&point.z<=bounds.max.z
  const narrow=point.z>=focusBounds.min.z&&point.z<=focusBounds.max.z
  lens.worldToLocal(point)
  if(zoom)return 'ZOOM_RING'
  if(narrow&&!retracted)return 'FOCUS_RING'
  // The side switch spans the fixed collar behind the zoom ring.
  // Include its two adjacent printed legends in the contact area.
  const angle=T.MathUtils.radToDeg(Math.atan2(-point.x,point.y))
  if(selector&&af!==null&&angle>=-88&&angle<=-60&&Math.abs(point.z*1000-(selector.userData.centreMm??6.84))<4.6)return 'LENS_AF'
  return false
 }
 function start(view,width,height,key){
  // Project a tangent at the picked ridge. A drag remains continuous
  // beyond the edge of the visible cylinder and in the split top view.
  const project=p=>lens.localToWorld(p).project(view)
  project(centre.set(0,0,point.z))
  const t=project(new T.Vector3(-point.y,point.x,point.z)).sub(centre)
  const tangent=new T.Vector2(t.x*width/2,-t.y*height/2)
  const distance=Math.max(48,tangent.length())
  tangent.normalize()
  let degrees=T.MathUtils.radToDeg(ring.rotation.z)
  let previous=0,changed=false,canFold=degrees===0
  return (dx,dy)=>{
   const delta=T.MathUtils.radToDeg((dx*tangent.x+dy*tangent.y)/distance)
   if(key==='FOCUS_RING'){
    const total=Math.round(delta/1.5)
    rotate(total-previous)
    previous=total
    return
   }
   if(changed)return
   // Consume motion incrementally so a reversal at a stop responds
   // immediately, without first dragging back across the overshoot.
   degrees=clamp(degrees+delta-previous,0,marks.at(-1)[1])
   previous=delta
   if(degrees>0)canFold=false
   // A sweep to the wide stop ends there. Turn again past 18 to stow.
   if(retracted||canFold&&delta<stow[0]/2){
    if(retracted&&delta<8)return
    changed=true
    return retract(!retracted)
   }
   dragging=true
   move(Math.round(interpolate(degrees,1,i=>marks[i][3])),degrees)
  }
 }
 function wheel(delta,key){
  const step=Math.sign(delta)*clamp(Math.round(Math.abs(delta)/6),1,18)
  if(key==='FOCUS_RING')return rotate(-step)
  if(retracted)return step<0&&retract(false)
  const index=clamp(desired-step,0,236)
  if(index!==desired)move(index,interpolate(index,3,i=>marks[i][1]))
 }
 return {bind,sync,update,hit,start,finish,wheel,toggle,retract,get retracted(){return retracted},
  get pending(){return preview!==null},
  get af(){return af},get focal(){return focal},get revision(){return sent}}
}
