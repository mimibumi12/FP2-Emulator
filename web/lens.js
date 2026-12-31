import * as T from './vendor/three.module.min.js'

// Earlier GLBs contain five zoom keys. New models carry all six with the first
// and last legal input at the two stops. Index is not a focal length.
const indices=[0,87,130,194,236]
const {clamp,lerp,degToRad}=T.MathUtils

export function createLensControls(post,poll,redraw,toast){
 let lens,ring,sleeve,middle,marks,radius
 let selector,af=null,switching=false
 let sent=0,desired=0,confirmed=0,busy=false,queued=null,focal=null
 const bounds=new T.Box3()
 const body=new T.Box3(new T.Vector3(-56,-34,-16),new T.Vector3(56,34,22))
 const point=new T.Vector3(),centre=new T.Vector3(),axis=new T.Vector3()
 function bind(scene){
  lens=scene
  ring=lens.getObjectByName('ZoomRing')
  sleeve=lens.getObjectByName('Extension')
  middle=lens.getObjectByName('MiddleSleeve')
  selector=lens.getObjectByName('FocusSelector')
  marks=ring?.userData.scaleStops??ring?.userData.zoomMarks
  if(!marks||!sleeve)return
  bounds.setFromObject(ring)
  bounds.getCenter(axis)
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
  ring.rotation.z=degToRad(interpolate(focal,0,i=>marks[i][1]))
  sleeve.position.z=interpolate(focal,0,i=>marks[i][2])/1000
  if(middle)middle.position.z=sleeve.position.z*middle.userData.travelRatio
  redraw()
 }
 function sync(info,revision){
  if(info.lens!=='S-R1840'||!Number.isInteger(info.zoomIndex)||!Number.isInteger(info.focal10)){
   focal=af=queued=null
   return
  }
  // A display request may already have been in progress when a wheel
  // tick was sent. Don't let its old index undo the next relative tick.
  confirmed=info.zoomIndex
  if(!busy&&revision===sent)desired=confirmed
  const mode=typeof info.lensAF==='boolean'?info.lensAF:null
  if(focal===info.focal10&&af===mode)return
  af=mode
  focal=info.focal10
  pose()
 }
 async function move(index){
  if(focal===null||index===desired)return
  desired=queued=index
  if(busy)return
  busy=true
  try{
   // A fast drag replaces intermediate inputs, but the final position
   // always reaches the lens. Only confirmed focal readbacks move the GLB.
   while(queued!==null){
    const sample=queued;queued=null
    await post('lens/zoom',String(sample))
    sent++
    poll()
   }
  }catch{
   queued=null
   desired=confirmed
   toast('镜头变焦未同步，请重试')
  }finally{
   busy=false
  }
 }
 async function toggle(){
  if(switching||af===null)return
  switching=true
  try{
   await post('lens/af',af?'0':'1')
   poll()
  }catch{
   toast('AF/MF 开关未同步，请重试')
  }finally{
   switching=false
  }
 }
 function hit(ray){
  if(!marks||focal===null||!lens.visible)return false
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
  lens.worldToLocal(point)
  if(zoom)return 'ZOOM_RING'
  // The side switch spans the fixed collar behind the zoom ring.
  // Include its two adjacent printed legends in the contact area.
  const angle=T.MathUtils.radToDeg(Math.atan2(-point.x,point.y))
  if(selector&&af!==null&&angle>=-88&&angle<=-60&&Math.abs(point.z*1000-(selector.userData.centreMm??6.84))<4.6)return 'LENS_AF'
  return false
 }
 function start(view,width,height){
  // Project a tangent at the picked ridge. A drag remains continuous
  // beyond the edge of the visible cylinder and in the split top view.
  const project=p=>lens.localToWorld(p).project(view)
  project(centre.set(0,0,point.z))
  const t=project(new T.Vector3(-point.y,point.x,point.z)).sub(centre)
  const tangent=new T.Vector2(t.x*width/2,-t.y*height/2)
  const distance=Math.max(48,tangent.length())
  tangent.normalize()
  const angle=ring.rotation.z
  return (dx,dy)=>{
   const degrees=T.MathUtils.radToDeg(angle+(dx*tangent.x+dy*tangent.y)/distance)
   move(Math.round(interpolate(degrees,1,i=>marks[i][3]??indices[i])))
  }
 }
 function wheel(delta){
  const step=Math.sign(delta)*clamp(Math.round(Math.abs(delta)/6),1,18)
  move(clamp(desired-step,0,236))
 }
 return {bind,sync,hit,start,wheel,toggle,get af(){return af},get focal(){return focal},get revision(){return sent}}
}
