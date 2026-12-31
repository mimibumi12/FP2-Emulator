import {t as translate} from './language.js'
// Use the original meshes and materials under a separate transform. Inspecting
// an accessory never moves it through the latch or changes a contact.
import * as T from './vendor/three.module.min.js'

const $=id=>document.getElementById(id)
const {clamp}=T.MathUtils
export function createInspector(scene,renderer,dirty,topCamera){
 const dialog=$('inspect'),fit=$('inspectFit')
 const view=new T.OrthographicCamera(-1,1,1,-1,1,300)
 const display=new T.Scene(),rig=new T.Group(),ray=new T.Raycaster()
 display.environment=scene.environment
 display.environmentIntensity=scene.environmentIntensity
 for(const light of scene.children)if(light.isLight)display.add(light.clone())
 display.add(rig)
 // The live body recedes behind the foreground part. Keep its own
 // projection and LCD, with progressively softer focus as the gap grows.
 const farView=new T.OrthographicCamera()
 const buffer=new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType})
 const blur={value:new T.Vector2()}
 const backdrop=new T.Mesh(new T.PlaneGeometry(1,1),new T.ShaderMaterial({
  uniforms:{image:{value:buffer.texture},blur},transparent:true,depthWrite:false,
  vertexShader:`varying vec2 coord;
   void main(){coord=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
  fragmentShader:`varying vec2 coord;uniform vec2 blur;uniform sampler2D image;
   void main(){
    vec4 c=vec4(0.);
    for(int x=-2;x<=2;x++)for(int y=-2;y<=2;y++){
     vec2 d=vec2(float(x),float(y));
     c+=texture2D(image,coord+d*blur)*exp(-.5*dot(d,d));
    }
    gl_FragColor=vec4(c.rgb/max(.0001,c.a),clamp(c.a/6.169,0.,1.));
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
   }`
 }))
 backdrop.renderOrder=-1
 display.add(backdrop)
 let camera,selected,started,split,closing=false,progress=0,from=0
 const companions=new T.Group(),upperView=new T.OrthographicCamera()
 display.add(companions)
 const resting=new T.Quaternion(),eye=new T.Quaternion()
 const reduced=matchMedia('(prefers-reduced-motion: reduce)')
 const origin=new T.Vector3(),forward=new T.Vector3()
 function distantBody(w,h,t){
  // Allocate one fixed buffer throughout the move.
  const targetW=Math.round(w*.59),targetH=Math.round(h*.59)
  buffer.setSize(targetW,targetH)
  const baseScale=w*camera.zoom/(camera.right-camera.left)
  const endScale=Math.min(w*.32/125,h*.33/78)
  const current=T.MathUtils.lerp(baseScale,endScale,t)
  const cx=T.MathUtils.lerp(origin.x*w,w*.79,t),cy=T.MathUtils.lerp(origin.y*h,h*.41,t)
  farView.left=-cx/current;farView.right=(w-cx)/current
  farView.top=cy/current;farView.bottom=(cy-h)/current
  const a=Math.atan2(forward.x,forward.z)+.19*t
  const pitch=Math.asin(clamp(forward.y,-1,1))
  const b=T.MathUtils.lerp(pitch,clamp(pitch,-.78,.78),t)
  farView.position.set(Math.sin(a)*Math.cos(b),Math.sin(b),Math.cos(a)*Math.cos(b)).multiplyScalar(210)
  farView.lookAt(0,0,0);farView.updateProjectionMatrix()
  blur.value.set(1.75*t/w,1.75*t/h)
  backdrop.scale.set(w,h,1)
  backdrop.position.z=-span*rig.scale.x*.88
  const hidden=[]
  for(const [key] of buttons){
   const item=parts.detached(key)
   if(item)for(const obj of [item.object,item.shadow.plane]){
    if(obj.visible){hidden.push(obj);obj.visible=false}
   }
  }
  renderer.setRenderTarget(buffer)
  renderer.render(scene,farView)
  // In split view the top projection comes back above the rear view.
  if(split&&t<.6){
   upperView.copy(topCamera)
   const fade=T.MathUtils.smoothstep(t,0,.6)
   upperView.position.z+=fade*(upperView.top-upperView.bottom)
   renderer.autoClear=false
   renderer.render(scene,upperView)
   renderer.autoClear=true
  }
  renderer.setRenderTarget(null)
  for(const obj of hidden)obj.visible=true
 }
 const buttons=[['BATTERY_PACK',$('inspectPack')],['BATTERY_SD',$('inspectSD')],['LENS',$('inspectLens')]]
 const pointer=new T.Vector2(),pt=new T.Vector3()
 let parts,drag,scale=1,span=0,offsetX=0,offsetY=0
 const frame=new T.Quaternion(),rotation=new T.Quaternion(),turn=new T.Euler()
 function layout(battery,currentView,width,height,dual){
  split=dual
  camera=currentView
  parts=battery
  for(const [key,button] of buttons){
   const item=parts.detached(key)
   if(!item){if(!button.hidden)button.hidden=true;continue}
   if(button.hidden)button.hidden=false
   item.object.getWorldPosition(pt).project(camera)
   const size=item.size*item.object.scale.x*width*camera.zoom/(camera.right-camera.left)
   const x=(1+pt.x)*width/2+size*(item.sd?.39:.46)
   const y=(1-pt.y)*height/2-size*(item.sd?.49:.36)
   button.style.left=clamp(x,19,width-19)+'px'
   button.style.top=clamp(y,19,height-19)+'px'
  }
 }
 function open(key){
  const item=parts?.detached(key)
  if(!item||dialog.open)return false
  rig.clear()
  for(const child of item.object.children)if(key==='LENS'||child.userData.battery===key)rig.add(child.clone())
  selected=item
  closing=false;progress=0
  companions.clear()
  for(const [name] of buttons){
   const other=parts.detached(name)
   if(!other||name===key)continue
   const companion=new T.Group()
   for(const child of other.object.children)companion.add(child.clone())
   companion.userData.item=other
   companions.add(companion)
  }
  started=performance.now()
  camera.getWorldDirection(forward).negate()
  origin.set(0,0,0).project(camera)
  origin.set((1+origin.x)/2,(1-origin.y)/2,0)
  span=item.size
  frame.copy(item.face)
  // Start slightly off-axis to reveal the curved case and the contact edge.
  rotation.setFromEuler(turn.set(.10,-.16,-.025,'XYZ'))
  offsetX=offsetY=0;scale=1
  fit.textContent='100%'
  dialog.setAttribute('aria-label',key==='LENS'?'LUMIX S 18–40 mm':translate(item.sd?'SD 卡':'BP-91 电池'))
  document.body.style.setProperty('--near','0')
  document.body.classList.add('inspecting')
  dialog.showModal()
  dialog.focus({preventScroll:true})
  dirty()
  return true
 }
 function render(w,h){
  const space=Math.max(h-136,120)
  const elapsed=performance.now()-started
  const fraction=reduced.matches?1:T.MathUtils.smootherstep(elapsed,0,closing?380:340)
  const t=progress=closing?from*(1-fraction):fraction
  document.body.style.setProperty('--near',String(T.MathUtils.smoothstep(t,0,.6)))
  if(closing&&fraction===1){
   dialog.close()
   return true
  }
  for(const companion of companions.children){
   const other=companion.userData.item
   other.object.getWorldPosition(pt).project(camera)
   companion.position.set(pt.x*w/2,pt.y*h/2,0)
   companion.quaternion.copy(other.tilt)
   companion.scale.setScalar(other.object.scale.x*w*camera.zoom/(camera.right-camera.left)*
    (1-T.MathUtils.smoothstep(t,.04,.54)))
   companion.visible=t<.54
  }
  selected.object.getWorldPosition(pt).project(camera)
  const startScale=selected.object.scale.x*w*camera.zoom/(camera.right-camera.left)
  const full=Math.min(w*.54,space*.88)/span*scale
  const ratio=T.MathUtils.lerp(startScale,full,t)
  view.left=-w/2;view.right=w/2;view.top=h/2;view.bottom=-h/2
  const limitX=Math.max(0,(span*full-w*.72)/2)
  const limitY=Math.max(0,(span*full-space*.85)/2)
  offsetX=clamp(offsetX,-limitX,limitX);offsetY=clamp(offsetY,-limitY,limitY)
  const center=w*T.MathUtils.lerp(-.155,0,clamp((scale-1)*1.6,0,1))
  rig.position.set(T.MathUtils.lerp(pt.x*w/2,offsetX+center,t),
    T.MathUtils.lerp(pt.y*h/2,12-offsetY,t),0)
  // Return along the shortest arc, even after multiple turns or panning.
  resting.copy(selected.tilt)
  rig.quaternion.copy(resting).slerp(eye.copy(rotation).multiply(frame),t)
  rig.scale.setScalar(ratio)
  // The projection is in CSS pixels, with depth independent of magnification.
  view.position.z=span*ratio+1
  view.far=view.position.z*2
  view.updateProjectionMatrix()
  distantBody(w,h,t)
  renderer.render(display,view)
  return closing||t<1
 }
 function zoom(factor,x=0,y=0){
  if(closing)return
  const next=clamp(scale*factor,.55,3.4)
  offsetX=x+(offsetX-x)*next/scale
  offsetY=y+(offsetY-y)*next/scale
  scale=next
  fit.textContent=Math.round(scale*100)+'%'
  dirty()
 }
 function reset(){if(!closing){rotation.identity();offsetX=offsetY=0;scale=1;zoom(1)}}
 function under(e){
  pointer.set(2*e.clientX/innerWidth-1,1-2*e.clientY/innerHeight)
  ray.setFromCamera(pointer,view)
  return ray.intersectObject(rig,true).length>0
 }
 function stop(){
  drag=null
  dialog.classList.remove('turning')
 }
 function returnToTray(){
  if(closing||!dialog.open)return
  stop()
  closing=true;from=progress;started=performance.now()
  dialog.classList.add('returning')
  dirty()
 }
 dialog.oncancel=e=>{e.preventDefault();returnToTray()}
 dialog.onclose=()=>{
  dialog.classList.remove('returning')
  companions.clear()
  document.body.style.removeProperty('--near')
  stop();rig.clear();selected=null
  document.body.classList.remove('inspecting')
  dirty()
 }
 for(const [key,button] of buttons)button.onclick=()=>open(key)
 $('inspectClose').onclick=returnToTray
 $('inspectPlus').onclick=()=>zoom(1.25)
 $('inspectMinus').onclick=()=>zoom(.8)
 fit.onclick=reset
 dialog.onpointerdown=e=>{
  if(closing||e.target!==dialog||!e.isPrimary||(e.button!==0&&e.button!==2))return
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,start:rotation.clone(),offsetX,offsetY,pan:e.button===2||e.shiftKey,hit:under(e)}
  dialog.setPointerCapture(e.pointerId)
  dialog.classList.add('turning')
 }
 dialog.onpointermove=e=>{
  if(!drag||drag.id!==e.pointerId)return
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y
  if(!drag.moved&&Math.hypot(dx,dy)<3)return
  drag.moved=true
  if(drag.pan){
   offsetX=drag.offsetX+dx;offsetY=drag.offsetY+dy
  }else{
   const speed=Math.PI/Math.max(165,Math.min(innerWidth,innerHeight)*.44)
   rotation.setFromEuler(turn.set(dy*speed,dx*speed,0,'XYZ')).multiply(drag.start)
  }
  dirty()
 }
 dialog.onpointerup=e=>{
  if(!drag||drag.id!==e.pointerId)return
  if(!drag.pan&&!drag.hit&&!drag.moved)returnToTray()
  stop()
 }
 dialog.onlostpointercapture=dialog.onpointercancel=stop
 dialog.ondblclick=e=>{if(e.target===dialog)reset()}
 dialog.addEventListener('wheel',e=>{
  e.preventDefault()
  zoom(Math.exp(-e.deltaY*(e.ctrlKey?.018:.0028)),e.clientX-innerWidth/2,e.clientY-innerHeight/2+12)
 },{passive:false})
 let pinch=1
 dialog.addEventListener('gesturestart',e=>{e.preventDefault();pinch=scale})
 dialog.addEventListener('gesturechange',e=>{e.preventDefault();if(e.scale>0)zoom(pinch*e.scale/scale)})
 return {layout,open,render,get active(){return dialog.open}}
}
