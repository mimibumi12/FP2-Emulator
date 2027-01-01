import {t} from './language.js'
import {createPowerDisplay} from './power.js'
import {createMedia} from './card.js'
import {createFirmware} from './firmware.js'
import {detailLCD} from './lcd_back.js'
import {createInspector} from './inspect.js'
import {createBattery} from './battery.js'
import {createLensControls} from './lens.js'
import {createLensTray} from './lens_tray.js'
import {createUSB} from './usb.js'
import {strapMotion} from './lugs.js'
import {unlock,sound,buttonSound,syncSpeaker} from './mechanics.js'
import * as T from './vendor/three.module.min.js'
import {GLTFLoader} from './vendor/loaders/GLTFLoader.js'
import {RoomEnvironment} from './vendor/RoomEnvironment.js'

const $=s=>document.querySelector(s)
const icons={
 magnify:'M16 16l5 5 M17.5 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0 M6.7 10h6.6 M10 6.7v6.6',
 picture:'M3 4h18v16H3z M3 16l5-5 4 4 3-3 6 6 M15 8a1 1 0 1 1-2 0 1 1 0 1 1 2 0',
 chip:'M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
 folder:'M3 6V4h7l2 3h9v13H3z',
 textfile:'M5 3h9l5 5v13H5z M14 3v5h5 M8 12h8 M8 16h6',
 upload:'M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5',
 camera:'M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
 scan:'M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6 M7 7h3v3H7z M14 7h3v3h-3z M7 14h3v3H7z M14 14h1v2h2v1',
 sd:'M5 21V8l5-5h9v18z M10 7v2m3-3v3m3-3v3 M8 15h8',
 prev:'M15 6l-6 6 6 6',next:'M9 6l6 6-6 6',start:'M7 5l11 7-11 7z',pause:'M8 5v14 M16 5v14',
 power:'M12 2v9 M6 5a9 9 0 1 0 12 0',
 restart:'M3 4v6h6 M3.4 10A9 9 0 1 1 5 18',
 help:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M9.6 9a2.45 2.45 0 1 1 3.8 2.1Q12 12 12 13.4M12 16.5v.1',
 expand:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
 rear:'M4 5h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2 M5 8h10v8H5z M18.3 9h.3m-.3 3h.3m-.3 3h.3',
 front:'M4 6h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V8q0-2 2-2 M5 4h4 M16 12.5a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M18.5 9h.5',
 top:'M3 7h18v10H3z M9 7V5h6v2 M5 10h4 M19 12a2.2 2.2 0 1 1-4.4 0 2.2 2.2 0 0 1 4.4 0',
 zoom:'M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2 M6 14v2h3m6-8h3v2 M18 8l-4 4 M6 16l4-4',
 minus:'M5 12h14',plus:'M5 12h14 M12 5v14',close:'M5 5l14 14M5 19L19 5'
}
function drawIcon(el){
 el.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+icons[el.dataset.ico]+'"/></svg>'
}
document.querySelectorAll('[data-ico]').forEach(drawIcon)
// Studio has no browser navigation actions.
document.addEventListener('contextmenu',event=>event.preventDefault(),true)
const desktop=window.webkit?.messageHandlers?.desktop
if(desktop) document.body.classList.add('desktop')
const labels={BATTERY_SD:'SD 卡 · 256 GB',BATTERY_LOCK:'电池盖锁扣 · 点击或滑动',BATTERY_DOOR:'电池盖',
 BATTERY_PACK:'电池',BATTERY_RELEASE:'电池卡扣',MENU:'菜单 / 返回',OK:'确认',AEL:'曝光锁定',QS:'快速设置',
 PLAY:'回放',DISPLAY:'显示信息',COLOR:'色彩模式',MODE:'拍摄模式',
 UP:'上',DOWN:'下',LEFT:'左',RIGHT:'右',POWER:'电源',MODE_SWITCH:'CINE / STILL',
 SHUTTER:'半按快门 · 按住拖动全按',REC:'录制键',LENS_RELEASE:'镜头释放',DIAL_TOP:'前拨轮 · 滚动翻页'}
const command={MENU:'m',OK:'o',AEL:'a',QS:'q',PLAY:'p',DISPLAY:'i',COLOR:'c',MODE:'v',
 UP:'u',DOWN:'d',LEFT:'l',RIGHT:'r'}
const canvas=$('#scene'), tip=$('#tip'), notice=$('#toast'), dialog=$('#instructions')
let noticeTimer
function toast(s,ms=2400){
 notice.textContent=t(s);notice.style.opacity=1;clearTimeout(noticeTimer)
 noticeTimer=setTimeout(()=>notice.style.opacity=0,ms)
}
const fail=s=>{$('#loading').hidden=true;$('#problem').hidden=false;$('#problem').textContent=t(s)}
const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true,powerPreference:'high-performance'})
renderer.setPixelRatio(Math.min(devicePixelRatio,2))
renderer.outputColorSpace=T.SRGBColorSpace
renderer.toneMapping=T.ACESFilmicToneMapping
renderer.toneMappingExposure=1.06
const scene=new T.Scene(),orbitCamera=new T.OrthographicCamera(-1,1,1,-1,1,400)
const backCamera=new T.OrthographicCamera(),topCamera=new T.OrthographicCamera()
let camera=orbitCamera,splitY=0
const pmrem=new T.PMREMGenerator(renderer)
const studio=new RoomEnvironment()
// Broad highlights keep the black body distinct from the metal mount.
studio.rotation.y=.9
const environment=pmrem.fromScene(studio,0.04)
scene.environment=environment.texture
scene.environmentIntensity=.47
studio.dispose();pmrem.dispose()
function sun(x,y,z,color,power){
 const l=new T.DirectionalLight(color,power);l.position.set(x,y,z);scene.add(l)
}
sun(-3,6,4,0xfffdfa,2.15);sun(3,1,4,0xe2ecff,.88);sun(-3,3,-3,0xffffff,1.95)
sun(-2,-5,-2,0xfffdfa,1.25)
const model=new T.Group()
let battery,swing,lockPin,usb
let recNotify=true
const recLights=[]
// The four STEP lenses share one GLB primitive. Split indices at the
// physical locations of part 28 (top REC) and 11 (front tally), keeping
// the charge and media-access lenses on the original unlit material.
function bindRecordLights(mesh){
 const g=mesh.geometry,position=g.attributes.position
 const groups=[[],[],[]]
 for(let i=0;i<g.index.count;i+=3){
  const a=g.index.getX(i),y=position.getY(a),z=position.getZ(a)
  const lamp=y>.034?1:y>.027&&z>.015?2:0
  groups[lamp].push(a,g.index.getX(i+1),g.index.getX(i+2))
 }
 if(groups.some(indices=>!indices.length))return
 const glass=mesh.material,materials=[glass]
 const tex=document.createElement('canvas')
 tex.width=tex.height=64
 const pen=tex.getContext('2d'),fade=pen.createRadialGradient(32,32,0,32,32,32)
 fade.addColorStop(0,'rgba(255,30,8,.95)')
 fade.addColorStop(.22,'rgba(255,8,0,.65)')
 fade.addColorStop(.48,'rgba(255,0,0,.21)')
 fade.addColorStop(1,'rgba(255,0,0,0)')
 pen.fillStyle=fade;pen.fillRect(0,0,64,64)
 const map=new T.CanvasTexture(tex)
 map.colorSpace=T.SRGBColorSpace
 for(const name of ['REC top','REC front']){
  const lamp=glass.clone()
  lamp.name=name
  lamp.emissive.setHex(0xff0802)
  lamp.emissiveIntensity=0
  // A small, depth-tested spill on the face around the actual lens.
  const face=new T.Box3()
  for(const i of groups[materials.length])face.expandByPoint(V().fromBufferAttribute(position,i))
  const glow=new T.Mesh(new T.PlaneGeometry(.0065,.0065),new T.MeshBasicMaterial({
   map,transparent:true,depthWrite:false,toneMapped:false,blending:T.AdditiveBlending
  }))
  glow.name=name+' glow'
  face.getCenter(glow.position)
  if(name==='REC top'){
   glow.rotation.x=-PI/2
   glow.position.y=face.max.y+.00015
  }else glow.position.z=face.max.z+.00015
  glow.visible=false
  mesh.add(glow)
  recLights.push({lamp,glow})
  materials.push(lamp)
 }
 g.clearGroups()
 g.setIndex(groups.flat())
 let first=0
 groups.forEach((indices,slot)=>{
  g.addGroup(first,indices.length,slot)
  first+=indices.length
 })
 mesh.material=materials
}
function updateRecordLights(){
 recLights.forEach(({lamp,glow})=>{
  glow.visible=media.recording()&&(recNotify||lamp.name==='REC top')
  lamp.emissiveIntensity=glow.visible?2.5:0
 })
 dirty=true
}
let batteryPresent=true,switchOn=true
const contactQueue=[]
model.scale.setScalar(1000)
model.rotation.y=Math.PI
scene.add(model)
const lcdData=new Uint8Array(1024*682*4)
const feed=new T.DataTexture(lcdData,1024,682,T.RGBAFormat)
feed.minFilter=T.LinearMipmapLinearFilter;feed.magFilter=T.LinearFilter;feed.generateMipmaps=true;feed.anisotropy=4
// Guest LCD bytes are already display-referred BGRA. No look or lighting pass on them.
const screenMat=new T.ShaderMaterial({
 uniforms:{guest:{value:feed}},toneMapped:false,
 polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-2,
 vertexShader:'varying vec2 t; void main(){ t=vec2(uv.x,1.-uv.y); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
 fragmentShader:'varying vec2 t;uniform sampler2D guest;void main(){gl_FragColor=vec4(texture2D(guest,t).bgr,1.);}'
})
const lcd=new T.Mesh(new T.PlaneGeometry(.0668,.04449),screenMat)
lcd.visible=false
const screenCenter=new T.Vector3()
const screenUp=new T.Vector3()
model.add(lcd)
const pieces=new Map()
const V=(...a)=>new T.Vector3(...a)
const PI=Math.PI, clamp=T.MathUtils.clamp
const presets={rear:[.32,.186],top:[0,PI/2-.001],front:[PI-.27,.14]}
let pose='rear',yaw=presets.rear[0],pitch=presets.rear[1],ty=yaw,tp=pitch,zoom=1,targetZoom=1
let dirty=true,loaded=false,state='',lastFrame=-1,transition=false,revision=0
let width,height,orbitScale,hold='',press=null,wheelAt=0
const frameTarget=V(),pointer=V(),ray=new T.Raycaster()
const pans=new Map([orbitCamera,topCamera,backCamera].map(view=>[view,new T.Vector2()]))
const panel=new T.Group(),support=new T.Group(),axisX=V(1,0,0)
const hinge=V(),link=V(),pinAtRest=V(),glass=V(),worldScale=V(-1000,1000,-1000)
let tilt=0,rest=PI/4,ratio=1/3,flexLCD
function pinAt(a){
 return link.clone().applyAxisAngle(axisX,-a*ratio).add(hinge)
}
function setTilt(a){
 tilt=clamp(a,0,PI/2)
 // Both pivots are in the local coordinate system of the baked GLB.
 support.rotation.x=(rest-tilt)*ratio
 support.position.copy(hinge).sub(hinge.clone().applyQuaternion(support.quaternion))
 panel.rotation.x=tilt-rest
 panel.position.copy(pinAt(tilt)).sub(pinAtRest.clone().applyQuaternion(panel.quaternion))
 lcd.position.copy(glass).applyQuaternion(panel.quaternion).add(panel.position)
 lcd.rotation.set(-tilt,PI,0,'YXZ')
 flexLCD?.()
 screenCenter.copy(lcd.position).multiply(worldScale)
 screenUp.set(0,Math.cos(tilt),-Math.sin(tilt))
 dirty=true
}
// Only a physical gesture moves the latch. View presets also call setTilt
// to arrange the model but should never produce a mechanical sound.
function moveScreen(angle){
 const closed=tilt===0
 setTilt(angle)
 if(closed!==(tilt===0)){
  unlock()
  sound(closed?'unlatch':'latch')
 }
}
function mountScreen(root){
 const {node,joint,point,normal}=pieces.get('LCD')
 const data=node.userData
 rest=T.MathUtils.degToRad(data.tilt);ratio=data.linkSweep/90
 hinge.fromArray(data.hinge);link.fromArray(data.link)
 pinAtRest.copy(pinAt(rest));glass.copy(point).addScaledVector(normal,.00004)
 // The original glass mesh sits under the display. A single cover above
 // both the active LCD and the bezel keeps reflected light continuous.
 const cover=new T.Mesh(node.geometry,new T.MeshStandardMaterial({
  color:0x030405,metalness:0,roughness:.36,envMapIntensity:.35,
  transparent:true,opacity:.31,depthWrite:false,premultipliedAlpha:true,
  blending:T.CustomBlending,blendSrc:T.OneMinusDstColorFactor,blendDst:T.OneFactor,
  blendSrcAlpha:T.ZeroFactor,blendDstAlpha:T.OneFactor,
  polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-4
 }))
 cover.position.copy(node.position).addScaledVector(normal,.00009)
 cover.renderOrder=1
 joint.add(cover)
 node.material=new T.MeshBasicMaterial({color:0x060709,toneMapped:false})
 root.add(panel,support)
 panel.add(joint,root.getObjectByName('LCD_frame'))
 flexLCD=detailLCD(panel,pinAt(PI/2),pinAtRest,rest,support,hinge,ratio)
 support.add(root.getObjectByName('LCD_support'))
 setTilt(0)
}
const boundsPoints=[],movingBounds=[],projection=new T.Matrix4(),projected=new T.Vector3()
let lens,lensTray,lensMounted=false,lensLoading=false,lensDepth=0
let bodyReady=false,kitAvailable=null
const parts={detached:key=>key==='LENS'?lensTray?.detached:battery.detached(key)}
model.visible=false
function reveal(){
 if(loaded||!bodyReady||kitAvailable===null||lensLoading)return
 resize()
 loaded=model.visible=dirty=true
 $('#loading').hidden=true
}
const lensSpace=()=>kitAvailable&&lensTray?lensTray.margin():0
const traySpace=()=>Math.max(lensSpace(),battery?.margin()||0)
const lensBounds=[]
const lensControls=createLensControls(post,poll,()=>{
 dirty=true
 if(tip.dataset.ring){
  const text=ringLabel()
  if(tip.textContent!==text)tip.textContent=text
 }
},toast,sound)
// Keep the same room for the lenses, with feathered photographic
// softboxes. They stay in world space as the camera or lens turns.
function lensEnvironment(renderer){
 const bake=new T.PMREMGenerator(renderer)
 const room=new RoomEnvironment()
 room.rotation.y=studio.rotation.y
 const lights=new T.Group()
 function softbox(x,y,z,w,h,roll,power){
  const panel=new T.PlaneGeometry(w,h,20,10)
  const uv=panel.attributes.uv,colors=[]
  for(let i=0;i<uv.count;i++){
   const u=uv.getX(i)*2-1,v=uv.getY(i)*2-1
   const level=power*(1-u*u)*(1-v*v)**2*(1-.65*u)
   colors.push(level,level,level)
  }
  panel.setAttribute('color',new T.Float32BufferAttribute(colors,3))
  const light=new T.Mesh(panel,new T.MeshBasicMaterial({vertexColors:true}))
  light.position.set(x,y,z)
  light.lookAt(0,0,0)
  light.rotateZ(roll)
  lights.add(light)
 }
 for(const side of [-1,1]){
  softbox(-side*1.66,1.48,8*side,4.05,1.30,-.48,42)
  softbox( side*2.51,-2.2,8*side,3.6,1.1,-.27,19)
  softbox(7*side,-2.4,-3.1,3.7,1.28,.48,19)
  softbox(6*side,1.1,4.2,3.6,.94,-.12,14)
 }
 room.attach(lights)
 const {texture}=bake.fromScene(room,.014)
 room.dispose()
 bake.dispose()
 return texture
}

// The board reports the attached peripheral, independently of whether
// the guest has finished identifying it. Never derive this from LCD pixels.
function updateLens(info){
 const available=info.lens==='S-R1840',mounted=available&&info.lensMounted!==false
 if(available===kitAvailable&&mounted===lensMounted)return
 kitAvailable=available;lensMounted=mounted
 if(!mounted)clearHover()
 dirty=true
 if(lens){
  lens.visible=available
  lensTray.visible(available)
  lensTray.sync(mounted)
  return
 }
 if(!available)return reveal()
 if(lensLoading)return
 lensLoading=true
 new GLTFLoader().load('/lens/S-R1840.glb',g=>{
  lensLoading=false
  lens=g.scene
  // STEP optical axis (0,0), steel flange at z=-20 mm, in model.glb's
  // centred, metre-scale axes. The lens origin is its mating surface.
  lens.position.set(.01525,-.00045,.021355)
  model.add(lens)
  lens.updateWorldMatrix(true,true)
  const anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy())
  let glassMap
  lens.traverse(o=>{
   if(!o.isMesh)return
   // The front stack and rear coating carry KHR_materials_iridescence.
   // The detached inspector clones these meshes with shared materials.
   if(o.material.iridescence>0){
    glassMap??=lensEnvironment(renderer)
    o.material.envMap=glassMap
    o.material.envMapIntensity=1.13
   }
   if(o.material.map)o.material.map.anisotropy=anisotropy
   const pos=o.geometry.attributes.position
   for(let i=0;i<pos.count;i+=Math.max(1,Math.floor(pos.count/96))){
    const point=V().fromBufferAttribute(pos,i).applyMatrix4(o.matrixWorld)
    lensBounds.push(point)
    lensDepth=Math.max(lensDepth,-point.z)
   }
  })
  lens.visible=kitAvailable
  // Retain the widest outline for framing while the barrel telescopes,
  // so the user's contact point stays still throughout the drag.
  lensControls.bind(lens)
  lensTray=createLensTray(scene,lens,lensBounds,lensMounted,post,poll,toast,sound)
  lensTray.visible(kitAvailable)
  reveal()
  dirty=true
 },undefined,e=>{
  lensLoading=false
  reveal()
  console.error(e)
  if(lensMounted)toast('无法载入镜头模型，请检查 S-R1840.glb')
 })
}
// Keep the rotation pivot fixed and frame the projected outline when
// the lens or extended LCD reaches beyond the camera body.
function frameBody(){
 camera.clearViewOffset()
 const fitted=lens?.visible?1-lensSpace():0
 if((!tilt&&!fitted)||!boundsPoints.length)return
 panel.updateWorldMatrix(true,false);support.updateWorldMatrix(true,false)
 for(const [v,local,part] of movingBounds)v.copy(local).applyMatrix4(part.matrixWorld)
 projection.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse)
 let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity
 function include(v){
  projected.copy(v).applyMatrix4(projection)
  x0=Math.min(x0,projected.x);x1=Math.max(x1,projected.x)
  y0=Math.min(y0,projected.y);y1=Math.max(y1,projected.y)
 }
 boundsPoints.forEach(include)
 if(fitted){
  const home=V(-15.25,-.45,-21.355),point=V()
  const front=-lensDepth
  for(const v of lensBounds){
   point.copy(home).lerp(v,fitted)
   point.z=Math.max(front,point.z)
   include(point)
  }
 }
 const centre=tilt?1:fitted
 camera.setViewOffset(width,height,centre*width*(x0+x1)/4,-centre*height*(y0+y1)/4,width,height)
}
// The same physical model is rendered twice. Both projections use canvas
// coordinates, including for ray casting and drags across the dividing line.
function layoutViews(){
 const bar=clamp(height*.11,78,112)
 const margin=traySpace()
 // Preserve a larger rear LCD for touch input in the two-view layout.
 const topRatio=kitAvailable?.72:1
 const topSpan=kitAvailable?(lensDepth+27)*topRatio:47.5
 const scale=Math.min((height-2*bar)/(topSpan+73.5),width*.77/125)
 splitY=Math.round((height+(topSpan-73.5)*scale)/2)
 function place(view,centerY,top,scale){
  view.left=-width/(2*scale);view.right=-view.left
  const pan=pans.get(view)
  const offset=width*.085*margin+pan.x
  view.left-=offset/scale;view.right-=offset/scale
  view.top=(centerY+pan.y)/scale;view.bottom=view.top-height/scale
  view.position.set(0,top?200:0,top?0:200)
  view.up.set(0,top?0:1,top?-1:0)
  view.lookAt(0,0,0);view.updateProjectionMatrix();view.updateMatrixWorld()
 }
 place(topCamera,splitY-25*scale*topRatio,true,scale*topRatio)
 // Leave room below the rear view for a part aligned with the base.
 const reach=battery?.reach()||0
 place(backCamera,splitY+38*scale-height*.09*reach,false,scale)
}
function viewAt(y){
 return pose==='lcd'&&y<splitY?topCamera:camera
}
function renderScene(){
 if(pose!=='lcd'){renderer.render(scene,camera);return}
 renderer.setScissorTest(true)
 renderer.setScissor(0,0,width,height-splitY)
 renderer.render(scene,backCamera)
 renderer.setScissor(0,height-splitY,width,splitY)
 battery?.setTopView(true,topCamera,width,height)
 if(lensSpace())lensTray.layout(topCamera,width,height,true,0)
 renderer.render(scene,topCamera)
 if(lensSpace())lensTray.layout(backCamera,width,height,true,0)
 battery?.setTopView(false,backCamera,width,height)
 renderer.setScissorTest(false)
}
const directions=['RIGHT','UP','LEFT','DOWN']
// A dial press can still turn into a drag. Confirmation, capture and switches
// remain release actions. The dedicated keys own the gesture from down to up.
const directKeys=new Set(['MENU','QS','MODE','COLOR','DISPLAY','PLAY'])
const keyName=name=>directions.includes(name)?'DIAL_REAR':name
const dirAxis={UP:[1,0,0],DOWN:[-1,0,0],LEFT:[0,-1,0],RIGHT:[0,1,0]}
function resize(){
 width=canvas.clientWidth;height=canvas.clientHeight
 layoutViews()
 renderer.setSize(width,height,false)
 const freeH=height-Math.max(154,height*.215)
 // CSS pixels per millimetre depend only on viewport size and user zoom.
 // Reserve the extended kit envelope once. Neither the rings, release
 // button, tray, flipped panel nor orbit angle changes the physical scale.
 orbitScale=kitAvailable?Math.min(width/170,freeH/118):Math.min(width/139,freeH/86)
 orbitCamera.left=-width/(2*orbitScale);orbitCamera.right=-orbitCamera.left
 orbitCamera.top=height/(2*orbitScale);orbitCamera.bottom=-orbitCamera.top
 dirty=true
}
let priorView='rear',priorTilt=0
function changeView(mode,reset=false){
 if(mode==='lcd'&&pose!=='lcd'){
  priorView=pose;priorTilt=tilt
  setTilt(0)
 }else if(mode!=='lcd'&&pose==='lcd')setTilt(priorTilt)
 pose=mode
 camera=mode==='lcd'?backCamera:orbitCamera
 document.body.dataset.view=mode
 if(presets[mode]){
  const [a,b]=mode==='front'&&lensMounted?[PI-.56,.285]:presets[mode]
  ty=a+Math.round((yaw-a)/(PI*2))*PI*2;tp=b
 }
 if(reset){
  targetZoom=1
  for(const pan of pans.values())pan.set(0,0)
 }
 document.querySelectorAll('button[data-view]').forEach(el=>el.classList.toggle('active',el.dataset.view===mode))
 dirty=true;clearHover()
}
function zoomBy(ratio){
 targetZoom=clamp(targetZoom*ratio,.64,2.55);dirty=true
}
function updateCamera(){
 const shadow=$('.shadow')
 shadow.hidden=pose==='lcd'
 if(shadow.hidden)return
 const cy=Math.cos(pitch)
 const margin=traySpace()
 const reach=(battery?.reach()||0)*(1-T.MathUtils.smoothstep(Math.abs(pitch),.4,1.15))
 const pan=pans.get(camera)
 camera.zoom=zoom
 camera.position.set(Math.sin(yaw)*cy,Math.sin(pitch),Math.cos(yaw)*cy).multiplyScalar(200)
 camera.lookAt(frameTarget);camera.updateMatrixWorld();frameBody()
 if(margin||reach||pan.x||pan.y){
  const {offsetX=0,offsetY=0}=camera.view?.enabled?camera.view:{}
  camera.setViewOffset(width,height,offsetX-width*.085*margin-pan.x,offsetY+height*.17*reach-pan.y,width,height)
 }
 shadow.style.left=(width*(.5+margin*.085)+pan.x)+'px'
 const sx=orbitScale*camera.zoom
 const ground=pan.y+height*(.5-.17*reach)+sx*(27+15*cy)
 shadow.style.top=ground+'px';shadow.style.width=(sx*126)+'px'
 shadow.style.height=(sx*11)+'px';shadow.style.opacity=String(Math.max(.3,cy)*.95)
 $('#fit').textContent=Math.round(zoom*100)+'%'
}
function assemble(root){
 model.add(root)
 const movable=[]
 root.traverse(o=>{
  if(o.userData.pivot)movable.push(o)
  if(o.isMesh){
   o.frustumCulled=true
   const mat=o.material
   if(mat.name.startsWith('Keys'))mat.roughness=.48
   if(mat.name==='SH-11 polished ring')mat.envMapIntensity=1.32
   if(mat.name==='Gloss black shutter')mat.envMapIntensity=.82
   if(mat.name.startsWith('Printed'))mat.envMapIntensity=.46
   if(mat.name==='Printed panels')mat.roughness=.69
  }
 })
 for(const node of movable){
  const {pivot,axis,travel,slideAxis}=node.userData
  if(slideAxis){
   node.traverse(piece=>{
    if(!piece.isMesh||piece.material.name.startsWith('Inlaid'))return
    const cap=piece.material=piece.material.clone()
    cap.roughness=node.name==='MODE_SWITCH'?.35:.48
    cap.envMapIntensity=.14
    cap.metalness=.48
    cap.color.setHex(0x111214)
   })
  }
  const joint=new T.Group()
  joint.position.fromArray(pivot)
  node.parent.add(joint);joint.add(node)
  node.position.sub(joint.position)
  const point=V(...pivot)
  pieces.set(node.name,{node,joint,point,normal:V(...axis),stroke:travel,slide:slideAxis?V(...slideAxis):null,
    amount:0,angle:0,rot:0,trigger:0,tilt:null})
 }
 mountScreen(root)
 lockPin=root.getObjectByName('MOUNT_PIN')
 swing=strapMotion(root)
 model.updateMatrixWorld()
 root.traverse(o=>{
  if(!o.isMesh)return
  const pos=o.geometry.attributes.position
  let part=o.parent
  while(part!==root&&part!==panel&&part!==support)part=part.parent
  for(let i=0;i<pos.count;i+=Math.max(1,Math.floor(pos.count/180))){
   const v=V().fromBufferAttribute(pos,i).applyMatrix4(o.matrixWorld)
   boundsPoints.push(v)
   if(part!==root)movingBounds.push([v,part.worldToLocal(v.clone()),part])
  }
  if(o.material.name==='Indicator lens')bindRecordLights(o)
  if(o.name==='CINE_indicator'){
   o.material=o.material.clone()
   o.material.color.setHex(0xb70f18)
   o.material.roughness=.74
   o.material.metalness=0
   o.material.envMapIntensity=.09
  }
 })
 usb=createUSB(root)
 syncCables()
 battery=createBattery(root,sound,batteryContact,sdContact)
 if(!sdPresent)battery.restoreSD(false)
 if(!batteryPresent)battery.restoreRemoved()
 bodyReady=true
 updateRecordLights()
 reveal()
}
new GLTFLoader().load('/model.glb',g=>assemble(g.scene),e=>{
 if(e.total)$('#loading').style.setProperty('--progress',(100*e.loaded/e.total)+'%')
},e=>{console.error(e);fail('无法载入机身模型，请检查 model.glb')})
const inspector=createInspector(scene,renderer,()=>{dirty=true;clearHover()},topCamera)
const powerDisplay=createPowerDisplay(lcd,screenMat,()=>dirty=true)
let last=performance.now()
function tick(now){
 const delta=Math.min(.1,(now-last)/1000);last=now
 function ease(a,b,k=15){
  if(a===b)return b
  dirty=true
  if(Math.abs(a-b)<.00007)return b
  return a+(b-a)*(1-Math.exp(-k*delta))
 }
 yaw=ease(yaw,ty);pitch=ease(pitch,tp);zoom=ease(zoom,targetZoom)
 if(loaded&&lensTray?.update(delta))dirty=true
 for(const [n,p] of pieces){
  const push=n==='SHUTTER'&&press?.armed?(press.over?1:.5):n==='POWER'?Number(!switchOn):n==='MODE_SWITCH'?Number(cine):(keyName(hold)===n||p.trigger>now?1:0)
  const dragging=press?.mode==='toggle'&&press.hit===n
  p.amount=dragging?press.fraction:ease(p.amount,push,p.slide?26:42)
  if(n==='LENS_RELEASE'&&lensTray?.release)p.amount=Math.max(p.amount,lensTray.release)
  p.angle=press?.mode==='dial'&&press.d===n?p.rot-press.residual:ease(p.angle,p.rot,32)
  const j=p.joint
  j.position.copy(p.point).addScaledVector(p.slide||p.normal,p.stroke*p.amount*(p.slide?1:-1))
  j.quaternion.setFromAxisAngle(p.normal,p.angle)
  if(p.tilt && p.amount)j.quaternion.premultiply(new T.Quaternion().setFromAxisAngle(p.tilt,.048*p.amount))
 }
 if(loaded){
  // 1.05 mm of the steel pin stands proud of the mount in the STEP file.
  if(lensControls.update(delta))dirty=true
  lockPin.position.z=-.00110*pieces.get('LENS_RELEASE').amount
  if(swing(delta,yaw,pitch,pose==='lcd'))dirty=true
  if(battery.update(delta))dirty=true
  if(usb.update(delta))dirty=true
  updateCardAccess()
 }
 powerDisplay.update(now,pose==='lcd')
 if(loaded&&(dirty||press)){
  document.body.classList.toggle('large',zoom>1.18)
  if(pose==='lcd')layoutViews()
  if(!press?.d&&press?.mode!=='hinge')updateCamera()
  if(inspector.active)dirty=inspector.render(width,height)
  else{
   if(loaded){
    usb.layout(camera,pose==='lcd'?topCamera:null)
    battery.layout(camera,width,height,pose==='lcd',lensSpace())
    lensTray?.layout(camera,width,height,pose==='lcd',battery.margin())
    inspector.layout(parts,camera,width,height,pose==='lcd')
   }
   renderScene()
   dirty=false
  }
 }
 requestAnimationFrame(tick)
}
let cine=false,deliveredCine=false
const media=createMedia({drawIcon,toast,lcd,screenMat,dirty:()=>dirty=true,updateRecordLights,
 writeCard:(file,native,config)=>config?post('sd/SET.TXT',file):native?post('sd',file):power(true,null,file),
 reload:async()=>{await power(true);if(state==='starting'||state==='running')transmit('p')},
 view:()=>{if(pose!=='lcd')changeView('rear')},ready:()=>state==='running'&&!transition})
function restartBlock(){
 if(!batteryPresent)return '请先装入电池'
 if(media.recording())return '请先结束录像'
 if(transition||press||media.busy())return '请等待当前操作完成'
}
const firmware=createFirmware({desktop,toast,blocked:restartBlock,switchTo:id=>power(true,id)})
const fullPress=$('#fullPress')
let halfContact=false,halfHeld=null,shutterQueue=Promise.resolve()
function beginHalfPress(){
 const contact=halfHeld={down:0}
 powerDisplay.reveal()
 shutterQueue=shutterQueue.then(async()=>{
  try{
   await post('shutter','1')
   contact.down=performance.now()
  }catch(e){toast(e.message)}
 })
}
function releaseHalfPress(commit){
 const contact=halfHeld
 if(!contact)return
 halfHeld=null
 shutterQueue=shutterQueue.then(async()=>{
  // Keep even a short tap long enough for a normal camera key scan.
  const remaining=contact.down+115-performance.now()
  if(remaining>0)await new Promise(resolve=>setTimeout(resolve,Math.ceil(remaining)))
  try{
   if(commit&&contact.down&&state==='running'&&!transition)await media.capture(false)
  }finally{
   // The down request might have reached the board despite a failed reply.
   await post('shutter','0')
  }
 }).catch(e=>toast(e.message))
}
function fullTarget(e){
 const r=fullPress.getBoundingClientRect()
 return e.clientX>=r.left&&e.clientX<=r.right&&e.clientY>=r.top&&e.clientY<=r.bottom
}
function startShutter(e){
 press.mode='shutter'
 press.canCapture=state==='running'&&!transition
 if(press.canCapture){
  media.exit()
  press.physical=halfContact&&!cine&&!media.recording()
  if(press.physical)beginHalfPress()
  else transmit('h')
 }
 hold='SHUTTER';press.armed=true
 fullPress.hidden=false
 const {width:w,height:h}=fullPress.getBoundingClientRect()
 let x=e.clientX-w/2,y=e.clientY+54
 if(y+h>height-96)y=e.clientY-h-54
 fullPress.style.left=clamp(x,12,width-w-12)+'px'
 fullPress.style.top=clamp(y,82,height-h-12)+'px'
 // A click must never commit, including at extreme zoom.
 if(fullTarget(e)){
  fullPress.style.left=(e.clientX<width/2?e.clientX+58:e.clientX-w-58)+'px'
 }
 dirty=true
}
function endShutter(commit=false){
 releaseHalfPress(commit)
 if(press?.mode==='shutter')press.armed=false
 fullPress.hidden=true
 fullPress.classList.remove('over')
}
function mechanical(name,axis){
 const p=pieces.get(keyName(name));if(!p)return
 p.trigger=performance.now()+96
 if(dirAxis[name])p.tilt=axis||V(...dirAxis[name])
 dirty=true
}
// The empty bay and the parked battery share a part key. Only the
// physical item at the left may initiate a return.
function parkedHit(key){
 if(key==='LENS')return lensTray?.detached
 const part=battery?.detached(key)
 return part&&ray.intersectObject(part.object,true).length?part:null
}
function pointing(x,y){
 if(!loaded)return ''
 const view=viewAt(y)
 pointer.set(x/width*2-1,1-y/height*2,0)
 if(lensTray?.parked()){
  // After drawing the upper scissor the tray returns to the rear
  // projection, even for items displayed in the upper half.
  ray.setFromCamera(pointer,camera)
  if(lensTray.hit(ray))return 'LENS'
 }
 ray.setFromCamera(pointer,view)
 const compartment=view!==topCamera&&battery.hit(ray)
 if(compartment)return compartment
 const connector=usb.hit(ray)
 if(connector)return connector
 const lensPart=!transition&&lensTray?.seated&&lensControls.hit(ray)
 if(lensPart)return lensPart
 // Hit volumes share the STEP pivots. Test camera-facing surfaces only.
 let best=null
 for(const [name,p] of pieces){
  const c=name==='LCD'?screenCenter:p.joint.getWorldPosition(V())
  const n=name==='LCD'?V(0,Math.sin(tilt),Math.cos(tilt)):p.normal.clone().transformDirection(model.matrixWorld)
  if(n.dot(ray.ray.direction)>(name==='LCD'?-.025:-.18))continue
  const intersection=ray.ray.intersectPlane(new T.Plane().setFromNormalAndCoplanarPoint(n,c),V())
  if(!intersection)continue
  const d=intersection.clone().sub(c),r=d.length()
  let result=name,hit=false
  switch(name){
   case 'MENU':case 'QS':case 'AEL':hit=r<4.75;break
   case 'OK':hit=r<4.12;break
   case 'DIAL_REAR':
    hit=r>=4.12&&r<11.7
    result=directions[(Math.round(Math.atan2(d.y,d.x)*2/PI)+4)%4];break
   case 'DIAL_TOP':hit=r>6.3&&r<13.6;break
   case 'SHUTTER':hit=r<=6.3;break
   case 'POWER':case 'MODE_SWITCH':{
    const rel=intersection.clone().sub(model.localToWorld(p.point.clone().addScaledVector(p.slide,p.stroke/2)))
    const side=name==='POWER'?rel.x:rel.z
    const along=name==='POWER'?rel.z:rel.x
    hit=Math.hypot(side,Math.max(0,Math.abs(along)-3.4))<4.8
    break
   }
   case 'REC':hit=r<5;break
   case 'LENS_RELEASE':hit=r<5.6;break
   case 'FOCUS':continue
   case 'LCD':hit=Math.abs(d.x)<39.6&&Math.abs(d.dot(screenUp)+2.1)<30;break
   default:hit=Math.abs(d.x)<5.6&&Math.abs(d.y)<3.35
  }
  if(!hit)continue
  const distance=intersection.distanceTo(ray.ray.origin)
  if(!best||distance<best.distance)best={distance,name:result}
 }
 return best?.name||''
}
// Use the rendered plane (including tilt and both projections), not
// the larger mechanical hit volume that includes the folding bezel.
function panelPoint(e){
 if(viewAt(e.clientY)===topCamera||state!=='running'||transition||!lcd.visible||lcd.material!==screenMat||media.reviewing())return
 pointer.set(e.clientX/width*2-1,1-e.clientY/height*2,0)
 ray.setFromCamera(pointer,camera)
 const uv=ray.intersectObject(lcd,false)[0]?.uv
 if(uv)return [clamp(Math.floor(uv.x*1024),0,1023),clamp(Math.floor((1-uv.y)*682),0,681)]
}
let panelQueue=Promise.resolve()
function contact(x=65535,y=65535){
 const data=new Uint8Array([x,x>>8,y,y>>8])
 panelQueue=panelQueue.then(()=>post('touch',data)).catch(e=>toast(e.message))
}
function lift(){
 if(press?.mode!=='touch')return
 cancelAnimationFrame(press.move)
 if(press.next)contact(...press.next)
 contact()
 press.mode='lifted'
}
function clearHover(){
 delete tip.dataset.ring
 tip.style.opacity=0;canvas.style.cursor=pose==='lcd'?'default':'grab'
}
function ringLabel(){
 if(tip.dataset.ring==='FOCUS_RING'&&state!=='running')return t('请开机后使用对焦环')
 if(tip.dataset.ring==='FOCUS_RING')return t('对焦环 · 拖动或滚动')
 if(lensControls.retracted)return t('已收纳 · 点击展开至 18 mm')
 if(lensControls.pending)return t('变焦环 · 拖动或滚动')
 return t(lensControls.focal===180?'变焦环 · 拖动变焦，点击收纳':'变焦环 · 拖动或滚动')+' · '+lensControls.focal/10+' mm'
}
function ringHint(e,key){
 if(tip.dataset.ring!==key)tip.dataset.ring=key
 const text=ringLabel()
 if(tip.textContent!==text)tip.textContent=text
 canvas.style.cursor=press?'grabbing':'grab'
 placeHint(e)
}
function hint(e){
 const n=pointing(e.clientX,e.clientY)
 if(n==='ZOOM_RING'||n==='FOCUS_RING')return ringHint(e,n)
 delete tip.dataset.ring
 if(n==='LENS_AF'){
  canvas.style.cursor='pointer'
  tip.textContent=t(lensControls.af?'点击切换至 MF':'点击切换至 AF')
  return placeHint(e)
 }
 if(!n || n==='LCD'){
  clearHover()
  if(n==='LCD')canvas.style.cursor=panelPoint(e)?'pointer':pose==='lcd'?'zoom-out':'ns-resize'
  return
 }
 canvas.style.cursor='pointer'
 tip.textContent=n==='LENS'?t('镜头 · 点击查看，拖回卡口安装'):
  n==='LENS_RELEASE'&&lensTray?.seated?t('镜头释放 · 点击拆下'):
  usbSockets[n]?
  usbSockets[n].name+' · '+t(usbPorts&usbSockets[n].bit?'点击拔出数据线':'点击插入数据线'):
  t(labels[n])+(parkedHit(n)?' · '+t('点击查看，拖回安装'):'')
 placeHint(e)
}
function placeHint(e){
 tip.style.left=clamp(e.clientX+18,10,width-tip.offsetWidth-12)+'px'
 tip.style.top=clamp(e.clientY-42,15,height-46)+'px'
 tip.style.opacity='1'
}
let queue=Promise.resolve(),sending=false,pending=''
async function post(path,body=''){
 const card=path==='sd'||path==='sd/SET.TXT'
 const response=await fetch('/api/'+path,{method:'POST',body,headers:{'Content-Type':card?'application/octet-stream':path==='usb'?'application/json':'text/plain'},
  signal:AbortSignal.timeout(card?60000:path==='key'||path==='touch'?1800:20000)})
 if(!response.ok&&path==='usb'){
  const data=await response.json().catch(()=>null)
  throw Error(data?.error||'USB 连接未同步，请重试')
 }
 if(response.status===429)throw new Error('按键过快，请稍后再试')
 if(!response.ok&&(path==='firmware'||card||path==='sd-contact')){
  const data=await response.json().catch(()=>null)
  throw new Error(data?.error||'无法切换固件，请检查固件状态')
 }
 if(!response.ok)throw new Error('操作未送达，请检查固件状态')
 return response
}
// The board uses the low bit for connector 2 (the 10G socket).
const usbSockets={USB_10G:{name:'USB-C 10G',port:2,bit:1},USB_AUX:{name:'USB-C',port:1,bit:2}}
let usbPorts=0,usbReader=false,usbRevision=0,usbQueue=Promise.resolve()
const usbPending=new Set()
// Use the power lever's ON/OFF recordings only for confirmed user actions.
function cableContact(connected){sound(connected?'still':'cine')}
function syncCables(actionKey){
 for(const [key,{bit}] of Object.entries(usbSockets)){
  usb?.setConnected(key,!!(usbPorts&bit),key===actionKey?cableContact:null)
 }
}
function updateUSB(info,actionKey){
 if(Number.isInteger(info.usbPorts)&&usbPorts!==info.usbPorts){
  usbPorts=info.usbPorts
  syncCables(actionKey)
  clearHover()
 }
 if(typeof info.usbReader==='boolean')usbReader=info.usbReader
}
function toggleUSB(key){
 if(usbPending.has(key)||transition)return
 const {port,bit}=usbSockets[key],connected=!(usbPorts&bit)
 usbPending.add(key)
 usbQueue=usbQueue.then(async()=>{
  try{
   const info=await (await post('usb',JSON.stringify({port,connected}))).json()
   updateUSB(info,key)
   if(!Number.isInteger(info.usbPorts)||!!(usbPorts&bit)!==connected)throw Error('USB 连接未同步，请重试')
   if(!connected||usbReader||transition)return
   if(key==='USB_AUX')return toast('读取 SD 卡请连接标有 10G 的接口')
   if(state==='running'){
    toast('在机背选择「储存装置 (SD卡)」即可查看目录',4200)
   }else toast('开机后在机背选择「储存装置 (SD卡)」',4200)
  }catch(e){toast(e.message,3600)}
  finally{
   usbPending.delete(key)
   ++usbRevision
  }
 })
}
let sdPresent=true,sdSync=0,sdPending=false,sdQueue=Promise.resolve()
function updateCardAccess(){
 const detached=!sdPresent&&!sdPending&&battery?.cardParked()&&state!=='setup'
 const reader=usbReader&&sdPresent&&!sdPending&&state==='running'
 media.cardAccess(!!detached||reader,reader)
}
function sdContact(present){
 sdPresent=present;sdPending=true
 updateCardAccess()
 const id=++sdSync
 sdQueue=sdQueue.then(async()=>{
  try{
   const info=await (await post('sd-contact',present?'1':'0')).json()
   if(typeof info.sdPresent==='boolean'&&info.sdPresent!==present)throw Error('SD 卡状态未同步')
  }catch(e){
   if(id===sdSync){
    sdPresent=!present
    battery.restoreSD(sdPresent)
    dirty=true
   }
   toast(e.message,3600)
  }finally{
   if(id===sdSync){sdPending=false;updateCardAccess()}
  }
 })
}
function transmit(code,{syncSwitch=false}={}){
 if(state==='setup')return toast('请先点击右上角「选择固件」')
 if(!['running','starting'].includes(state)||transition){toast('请先打开电源');return}
 if(pending.length>=24){toast('按键过快，请稍后再试');return}
 if(!syncSwitch)powerDisplay.reveal()
 pending+=code
 if(!syncSwitch&&state==='starting')toast('按键已排队，等待固件启动',1400)
 if(sending)return true
 // Drain in order, batching only detents already collected this turn or
 // while a request was in flight. Never replay input after a power change.
 const ticket=revision
 sending=true
 queue=Promise.resolve().then(async()=>{
  try{
   while(pending&&ticket===revision){
    const batch=pending
    pending=''
    await post('key',batch)
    for(const code of batch)if(code==='X'||code==='Y')deliveredCine=code==='X'
   }
  }catch(e){
   pending=''
   if(ticket===revision){
    cine=deliveredCine
    toast(['TimeoutError','AbortError'].includes(e.name)?'按键发送超时，请检查固件状态':e.message)
   }
  }finally{sending=false}
 })
 return true
}
function indicate(s){
 if(batteryPresent&&s!=='setup'&&s!=='error')switchOn=s!=='stopped'
 if(s==='error')powerDisplay.finish()
 if((!state||state==='setup')&&s==='starting')powerDisplay.start('on')
 if(s==='setup'||state==='setup'){
  for(const id of ['power','restart','sceneInput','readImage'])$('#'+id).disabled=s==='setup'
 }
 state=s;document.body.dataset.state=s
 renderStatus(s)
 document.body.dataset.switch=switchOn?'on':'off'
 dirty=true
}
function renderStatus(s){
 $('#state').textContent=t(({setup:'未加载固件',starting:'正在启动',running:'运行中',stopped:'已关机',error:'连接异常'})[s]||'等待连接')
 if(!batteryPresent)$('#state').textContent=t('未装电池')
 $('#restart').disabled=!batteryPresent||s==='setup'
 $('#power').title=t(!batteryPresent?(switchOn?'电源拨杆 ON · 点击关闭':'电源拨杆 OFF · 点击开启'):s==='stopped'||s==='error'?'开机':'关机')
}
window.addEventListener('studio-language',()=>{
 if(state)renderStatus(state)
 notice.style.opacity=0
 clearHover()
 dirty=true
})
function resetScreen(){
 lastFrame=-1;lcd.visible=false;dirty=true
}
// A detached pack and an OFF switch both blank the LCD. Only the former
// closes the worker. Serialize contact edges, including rapid reinsertion.
function batteryContact(present){
 batteryPresent=present
 revision++;pending=''
 pollRequest?.abort();clearTimeout(pollTimer)
 if(!present){
  lift();endShutter();media.reset();powerDisplay.finish();resetScreen()
  deliveredCine=false
  indicate(state==='setup'?'setup':'stopped')
 }
 contactQueue.push((present?'1':'0')+(switchOn?'1':'0'))
 syncContacts()
}
async function syncContacts(){
 if(transition)return
 transition=true
 try{
  await Promise.all([queue,panelQueue,sdQueue,usbQueue,shutterQueue])
  while(contactQueue.length){
   const bits=contactQueue.shift()
   const result=await (await post('battery',bits)).json()
   if(contactQueue.length)continue
   if(bits==='11'&&['starting','running'].includes(result.state))powerDisplay.start('on')
   indicate(result.state)
   if(result.error)toast(result.error,6000)
  }
 }catch(e){
  toast('电池状态同步失败，请重新装入电池')
 }finally{
  transition=false
  if(contactQueue.length)syncContacts()
  else{
   if(batteryPresent&&switchOn&&cine!==deliveredCine&&['starting','running'].includes(state))
    transmit(cine?'X':'Y',{syncSwitch:true})
   poll()
  }
 }
}
async function power(force,id,sd){
 if(!batteryPresent&&!force){
  revision++;pollRequest?.abort();clearTimeout(pollTimer)
  switchOn=!switchOn
  indicate(state)
  contactQueue.push(switchOn?'01':'00')
  syncContacts()
  if(switchOn)toast('装入电池后将自动开机')
  return
 }
 if(state==='setup')return toast('请先点击右上角「选择固件」')
 if(force){
  const reason=restartBlock()
  if(reason){
   if(id||sd)throw Error(reason)
   return toast(reason)
  }
 }
 if(transition)return
 const path=sd?'sd':id?'firmware':force||state==='error'?'restart':state==='stopped'?'start':'stop'
 const wasLive=lastFrame!==-1
 lift()
 endShutter()
 transition=true;revision++;pending=''
 clearTimeout(pollTimer);pollRequest?.abort()
 function reset(){
  media.reset();resetScreen();indicate(path==='stop'?'stopped':'starting')
  powerDisplay.start(path==='stop'?(wasLive?'off':'dark'):'on')
 }
 if(!sd)reset()
 try{
   await Promise.all([queue,panelQueue,sdQueue,usbQueue,shutterQueue])
   const r=await post(path,sd||id)
   if(contactQueue.length)return
   if(sd)reset()
   if(path==='restart'||id||sd)deliveredCine=false
   if(path!=='start'&&path!=='stop')cine=deliveredCine
   if(id)shownWarning=''
   const result=await r.json()
   indicate(result.state)
   if(sd&&result.error)throw Error(result.error)
   if(result.error)toast(result.error,6000)
 }catch(e){
   powerDisplay.finish()
   if(id||sd)throw e
   indicate('error');resetScreen();toast(e.message)
 }
 finally{
  transition=false
  if(contactQueue.length)syncContacts()
  else{
   // Only the latching mode switch survives power-off. Never replay clicks.
   if(path==='start'&&cine!==deliveredCine&&['starting','running'].includes(state))
    transmit(cine?'X':'Y',{syncSwitch:true})
   poll()
  }
 }
}
function action(n,axis){
 if(!n)return
 if(usbSockets[n])return toggleUSB(n)
 mechanical(n,axis)
 if(n==='POWER'){sound(switchOn?'cine':'still');return power(false)}
 if(n==='LENS_RELEASE'){
  if(lensTray?.seated&&!transition)lensTray.mount(false)
  return
 }
 if(state==='stopped'||state==='setup'||state==='error'){
  if(n==='MODE_SWITCH'){
   cine=!cine
   sound(cine?'cine':'still')
  }
  return
 }
 if(n==='PLAY'&&media.reviewing())media.exit()
 if(media.reviewing()&&media.navigate(n))return
 // The dedicated REC button does not engage the half contact (manual p.66).
 if(n==='REC')return media.capture(true)
 if(media.recording()){toast('请先结束录像');return}
 if(n==='MODE_SWITCH'){
  if(transmit(cine?'Y':'X')){
   sound(cine?'still':'cine');cine=!cine;toast(cine?'CINE':'STILL',1100)
  }
  return
 }
 if(n==='DIAL_TOP')return
 const cmd=command[n]
 if(cmd)return transmit(cmd)
 if(n!=='LCD')toast('仅演示机械动作，未接入拍摄链路')
}
let misses=0,pollTimer,pollRequest,shownWarning=''
async function poll(){
 if(transition||document.hidden||pollRequest)return
 clearTimeout(pollTimer)
 const ticket=revision,start=performance.now()
 const zoomRevision=lensControls.revision
 const cardRevision=sdSync,cableRevision=usbRevision
 const request=pollRequest=new AbortController()
 const options={cache:'no-store',signal:request.signal}
 const timeout=setTimeout(()=>request.abort(),4000)
 let changed=false
 try{
  const wait=state==='running'||state==='starting'
  const r=await fetch('/api/display'+(wait?'?after='+Math.max(0,lastFrame):''),options)
  if(!r.ok)throw Error()
  const snapshot=r.headers.get('X-FP2-State')
  const info=snapshot?JSON.parse(snapshot):await r.json()
  if(ticket!==revision)return
  halfContact=info.halfContact===true
  if(halfHeld&&(!halfContact||info.state!=='running'))endShutter()
  updateLens(info)
  lensControls.sync(info,zoomRevision)
  syncSpeaker(info)
  if(cableRevision===usbRevision&&!usbPending.size&&cardRevision===sdSync)updateUSB(info)
  if(cardRevision===sdSync&&!sdPending&&typeof info.sdPresent==='boolean'&&sdPresent!==info.sdPresent){
   sdPresent=info.sdPresent;battery?.restoreSD(sdPresent);dirty=true
  }
  if(info.batteryPresent===false){
   if(batteryPresent)battery?.restoreRemoved()
   batteryPresent=false;switchOn=info.switchOn
   indicate(info.state)
  }else if(!batteryPresent){
   // A stale display reply must not relight an unpowered camera.
   return
  }
  firmware.update(info.firmware,info.firmwareVersion)
  if(recNotify!==(info.recNotify!==false)){
   recNotify=info.recNotify!==false
   updateRecordLights()
  }
  media.update(info)
  media.scanner(info.scanner&&info.state==='running')
  if(info.warning&&info.warning!==shownWarning){shownWarning=info.warning;toast(info.warning,6000)}
  if(state!==info.state){
   indicate(info.state)
   if(state!=='running')resetScreen()
   if(state==='error')toast(info.error||'原厂程序停止，请重新启动',6000)
  }
  if(snapshot&&info.state==='running'&&lastFrame!==info.frame){
    const data=await r.arrayBuffer()
    if(ticket!==revision)return
    if(data.byteLength!==lcdData.byteLength)throw Error()
    lastFrame=info.frame
    feed.image.data=new Uint8Array(data);feed.needsUpdate=true
    powerDisplay.frame()
    lcd.visible=true;dirty=true;changed=true
  }
  misses=0
 }catch{
  if(ticket===revision&&++misses===4){
   if(kitAvailable===null)updateLens({})
   indicate('error');toast('本地连接已中断');resetScreen()
  }
 }finally{
  clearTimeout(timeout)
  pollRequest=null
  if(!transition&&!document.hidden){
   const idle=state==='setup'||state==='stopped'||state==='error'
   const delay=ticket!==revision||changed?0:misses?350:idle?1000:Math.max(0,40-(performance.now()-start))
   pollTimer=setTimeout(poll,delay)
  }
 }
}
document.addEventListener('visibilitychange',()=>{
 if(document.hidden)endShutter()
 else poll()
})
const detent=PI/12
function dialVector(e){
 pointer.set(e.clientX/width*2-1,1-e.clientY/height*2,0)
 ray.setFromCamera(pointer,press.view)
 const v=ray.ray.intersectPlane(press.plane,V())
 if(!v)return null
 v.sub(press.center)
 if(v.length()<press.dead)return null
 return new T.Vector2(v.x,press.d==='DIAL_TOP'?v.z:-v.y)
}
function startDial(e){
 const p=pieces.get(press.d)
 press.center=model.localToWorld(p.point.clone())
 press.plane=new T.Plane().setFromNormalAndCoplanarPoint(p.normal.clone().transformDirection(model.matrixWorld),press.center)
 press.dead=press.d==='DIAL_TOP'?3.5:2.5
 press.prev=dialVector(e)
 if(press.d==='DIAL_REAR'&&press.prev){
  // The model's local X is reversed. Tilt about the tangent at the actual
  // contact, before dial spin can rotate that axis away from the pointer.
  press.axis=V(-press.prev.y,press.prev.x,0).normalize()
  hold=press.hit;p.tilt=press.axis;dirty=true
 }
 press.residual=0
}
function dragDial(e){
 const p=pieces.get(press.d)
 p.tilt=null;p.trigger=0;p.amount=0
 const a=press.prev,b=press.prev=dialVector(e)
 if(!a||!b)return
 // Keep clockwise positive across the +/- pi seam. A chord through the
 // hub has no trustworthy direction. Re-anchor it without emitting ticks.
 const cross=a.cross(b),dot=a.dot(b)
 if(dot<0&&Math.abs(cross)<press.dead*a.distanceTo(b))return
 press.residual+=Math.atan2(cross,dot)
 while(Math.abs(press.residual)>=detent*.62){
  const sign=Math.sign(press.residual)
  press.residual-=sign*detent
  dial(press.d,sign)
 }
 dirty=true
}
function dial(which,sign){
 const p=pieces.get(which)
 if(!p)return
 sound(which==='DIAL_REAR'?'rear':'front')
 p.rot-=sign*detent
 if(media.reviewing())media.navigate(sign>0?'RIGHT':'LEFT')
 else if(['running','starting'].includes(state)&&!media.recording())transmit(which==='DIAL_REAR'?(sign>0?'D':'U'):(sign>0?'R':'L'))
 dirty=true
}
function toggleLCD(){changeView(pose==='lcd'?priorView:'lcd')}
canvas.addEventListener('pointerdown',e=>{
 if(!e.isPrimary||press)return
 if(e.button===2){
  e.preventDefault()
  const pan=pans.get(viewAt(e.clientY))
  press={id:e.pointerId,mode:'pan',x:e.clientX,y:e.clientY,ox:pan.x,oy:pan.y,pan}
  canvas.setPointerCapture(e.pointerId)
  clearHover()
  canvas.style.cursor='move'
  return
 }
 if(e.button!==0)return
 canvas.focus({preventScroll:true})
 const hit=pointing(e.clientX,e.clientY)
 const d=keyName(hit)?.startsWith('DIAL_')?keyName(hit):''
 press={hit,x:e.clientX,y:e.clientY,ox:ty,oy:tp,mode:'click',id:e.pointerId,d,view:viewAt(e.clientY)}
 if(hit==='LENS'){
  unlock()
  press.mode='lens'
  canvas.setPointerCapture(e.pointerId)
  clearHover()
  return
 }
 if(hit==='ZOOM_RING'||hit==='FOCUS_RING'){
  press.mode='zoom'
  press.turn=lensControls.start(press.view,width,height,hit)
  canvas.setPointerCapture(e.pointerId)
  ringHint(e,hit)
  return
 }
 if(hit==='LENS_AF'){
  unlock()
  canvas.setPointerCapture(e.pointerId)
  clearHover()
  return
 }
 if(hit.startsWith('BATTERY_')){
  unlock()
  press.mode='battery'
  press.part=parkedHit(hit)
  if(hit==='BATTERY_SD'){
   if(!press.part&&media.recording()){press=null;toast('请先停止录像');return}
   if(!press.part)press.cardDown=battery.pressCard()
   dirty=true
  }
  if(hit==='BATTERY_LOCK'){
   press.slide=battery.projectSlide(press.view,width,height)
   press.start=battery.fraction()
  }
  canvas.setPointerCapture(e.pointerId)
  clearHover()
  return
 }
 const xy=hit==='LCD'&&panelPoint(e)
 if(xy){
  press.mode='touch'
  canvas.setPointerCapture(e.pointerId)
  contact(...xy)
  return
 }
 if(hit==='LCD'&&pose!=='lcd'){
  press.start=tilt
  // Project the lower edge travel once, so changing the tilt cannot
  // change the sign of the drag. In a rear view pull up to open.
  const edge=a=>pinAt(a).multiply(worldScale).add(V(0,-51.1,4).applyAxisAngle(axisX,-a)).project(camera).multiply(V(width/2,-height/2,0))
  const path=edge(PI/2).sub(edge(0))
  if(pose==='rear'||Math.abs(path.x)<Math.abs(path.y)*.6)path.set(0,-Math.abs(path.y),0)
  press.direction=path.length()>5?path.clone().normalize():V(0,-1,0)
  press.distance=clamp(path.length(),height*.29,height*.42)
 }
 if(hit)unlock()
 if(d)startDial(e)
 else if(hit&&!usbSockets[hit]&&hit!=='LCD'&&!pieces.get(hit)?.slide){
  press.releaseSound=buttonSound(hit)
 }
 if(hit==='POWER'||hit==='MODE_SWITCH'){
  const part=pieces.get(hit)
  const project=point=>model.localToWorld(point).project(press.view).multiply(V(width/2,-height/2,0))
  const path=project(part.point.clone().addScaledVector(part.slide,part.stroke)).sub(project(part.point.clone()))
  press.direction=path.clone().normalize()
  press.distance=Math.max(12,path.length())
  press.start=Number(hit==='POWER'?!switchOn:cine)
  press.fraction=press.start
 }
 canvas.setPointerCapture(e.pointerId)
 clearHover()
 if(hit==='SHUTTER')return startShutter(e)
 if(directKeys.has(hit)){
  press.mode='button'
  hold=hit
  return action(hit)
 }
 if(hit&&!usbSockets[hit]&&hit!=='LCD'&&hit!=='POWER'&&hit!=='MODE_SWITCH'&&!d){
   hold=hit;mechanical(hit)
 }
})
canvas.addEventListener('pointermove',e=>{
 if(!press){hint(e);return}
 if(e.pointerId!==press.id)return
 if(press.mode==='pan'){
  press.pan.set(press.ox+e.clientX-press.x,press.oy+e.clientY-press.y)
  dirty=true
  return
 }
 if(press.mode==='touch'){
  const xy=panelPoint(e)
  if(!xy)return lift()
  // Keep the latest drag sample per animation frame, never drop down/up.
  press.next=xy
  if(!press.move)press.move=requestAnimationFrame(()=>{
   contact(...press.next)
   press.next=null;press.move=0
  })
  return
 }
 const dx=e.clientX-press.x,dy=e.clientY-press.y
 if(press.mode==='lens'){
  if(Math.hypot(dx,dy)>4||press.moved){
   press.moved=true
   moveLens(e)
  }
  return
 }
 if(press.mode==='zoom'){
  if(Math.hypot(dx,dy)>2||press.moved){
   press.moved=true
   press.turn(dx,dy)
  }
  ringHint(e,press.hit)
  return
 }
 if(press.mode==='battery'){
  if(Math.hypot(dx,dy)>4)press.moved=true
  if(press.moved&&press.part){
   movePart(press,e)
   dirty=true
  }
  if(press.moved&&press.slide){
   const {x,y}=press.slide
   battery.drag(press.start+(dx*x+dy*y)/Math.max(1,x*x+y*y))
   dirty=true
  }
  return
 }
 if(press.mode==='shutter'){
  if(e.clientX<0||e.clientY<0||e.clientX>=width||e.clientY>=height){
   endShutter();hold='';dirty=true;return
  }
  if(press.armed){
   press.over=fullTarget(e)
   fullPress.classList.toggle('over',press.over)
   dirty=true
  }
  return
 }
 if(press.mode==='click'&&Math.hypot(dx,dy)>5){
  if(pose==='lcd'&&!press.d&&!pieces.get(press.hit)?.slide){
   press.mode='cancel';hold='';return
  }
  press.mode=press.d?'dial':press.hit==='LCD'?'hinge':(['POWER','MODE_SWITCH'].includes(press.hit)?'toggle':'orbit')
  hold=''
  if(press.mode==='orbit'){
   changeView('free',false)
   canvas.style.cursor='grabbing'
  }
 }
 if(press.mode==='hinge'){
  const distance=dx*press.direction.x+dy*press.direction.y
  moveScreen(press.start+distance/press.distance*PI/2)
  canvas.style.cursor='grabbing'
 }
 if(press.mode==='toggle'){
  const travel=dx*press.direction.x+dy*press.direction.y
  press.fraction=clamp(press.start+travel/press.distance,0,1)
  dirty=true
 }
 if(press.mode==='dial'){
  for(const sample of e.getCoalescedEvents?.()||[])dragDial(sample)
  dragDial(e)
 }
 if(press.mode==='orbit'){
  ty=press.ox-dx*5/Math.min(width,height)
  tp=clamp(press.oy+dy*4.2/Math.min(width,height),-PI/2+.002,PI/2-.002)
 }
})
function moveLens(e){
 const {clientX:x,clientY:y}=e
 pointer.set(x/width*2-1,1-y/height*2,0)
 ray.setFromCamera(pointer,viewAt(y))
 canvas.style.cursor=lensTray.move(x,y,ray.ray)?'grabbing':'move'
 dirty=true
}
function movePart(p,e){
 const {clientX:x,clientY:y}=e
 const view=viewAt(y)
 pointer.set(x/width*2-1,1-y/height*2)
 ray.setFromCamera(pointer,view)
 battery.movePart(p.part,x,y,ray.ray,pose==='lcd')
 canvas.style.cursor=battery.aligned()?'grabbing':'move'
}
function release(e){
 if(!press||press.id!==e.pointerId)return
 if(press.mode==='pan'){
  if(e.type==='pointerup')press.pan.set(press.ox+e.clientX-press.x,press.oy+e.clientY-press.y)
  press=null
  if(canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId)
  clearHover();dirty=true
  return
 }
 lift()
 const p=press
 if(p.mode==='zoom'&&e.type==='pointerup'&&p.moved)p.turn(e.clientX-p.x,e.clientY-p.y)
 if(p.mode==='zoom'&&p.hit==='ZOOM_RING')lensControls.finish()
 if(p.mode==='dial'&&e.type==='pointerup')dragDial(e)
 const commit=p.armed&&e.type==='pointerup'&&!fullPress.hidden&&fullTarget(e)
 endShutter(commit)
 press=null;hold=''
 if(canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId)
 if(p.mode==='lens'){
  if(p.moved){
   if(e.type==='pointerup')moveLens(e)
   lensTray.finish(e.type==='pointerup')
  }else if(e.type==='pointerup')inspector.open('LENS')
  dirty=true;clearHover();return
 }
 if(p.mode==='zoom'&&!p.moved&&e.type==='pointerup'&&p.hit==='ZOOM_RING'&&
    (lensControls.retracted||lensControls.focal===180))lensControls.retract(!lensControls.retracted)
 if(p.mode==='battery'){
  if(p.part){
   const commit=e.type==='pointerup'
   if(p.moved){
    if(commit)movePart(p,e)
    battery.finishDrag(commit)
   }else if(commit)inspector.open(p.hit)
  }
  else if(p.cardDown)battery.releaseCard(!p.moved&&e.type==='pointerup')
  else if(p.moved&&p.slide)battery.release(e.type==='pointerup')
  else if(!p.moved&&e.type==='pointerup')battery.activate(p.hit)
  dirty=true;clearHover();return
 }
 if(commit){
  mechanical('SHUTTER')
  if(!p.physical&&p.canCapture&&state==='running'&&!transition)media.capture(cine||media.recording())
 }
 const switched=p.mode==='toggle'&&Number(p.fraction>=.5)!==p.start
 p.releaseSound?.(commit)
 if(p.hit==='LENS_AF'){
  if(e.type==='pointerup'&&p.mode==='click'&&pointing(e.clientX,e.clientY)===p.hit)lensControls.toggle()
  dirty=true;clearHover();return
 }
 if(e.type==='pointerup'&&p.hit&&(p.mode==='click'||switched)){
  if(directions.includes(p.hit))buttonSound('direction')()
  if(!usbSockets[p.hit]||pointing(e.clientX,e.clientY)===p.hit)action(p.hit,p.axis)
 }
 dirty=true
 clearHover()
}
for(const ev of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(ev,release)
canvas.addEventListener('pointerleave',()=>{
 if(press?.mode==='shutter'){endShutter();hold='';dirty=true}
 clearHover()
})
canvas.addEventListener('dblclick',e=>{
 if(e.button!==0)return
 const hit=pointing(e.clientX,e.clientY)
 if(hit==='LCD'&&panelPoint(e))return
 if(hit==='LCD')toggleLCD()
 else if(pose==='lcd')return
 else if(!hit)changeView('rear')
})
canvas.addEventListener('wheel',e=>{
 e.preventDefault()
 if(press)return
 const n=keyName(pointing(e.clientX,e.clientY))
 const d=Math.abs(e.deltaY)>Math.abs(e.deltaX)?e.deltaY:e.deltaX
 if((n==='ZOOM_RING'||n==='FOCUS_RING')&&!e.ctrlKey){
  lensControls.wheel(d,n)
  return ringHint(e,n)
 }
 if(parkedHit(n)){
  if(d<0)inspector.open(n)
  return
 }
 if(n?.startsWith('DIAL_')&&!e.ctrlKey){
  if(performance.now()-wheelAt>72&&Math.abs(d)>1){unlock();dial(n,Math.sign(d));wheelAt=performance.now()}
 }else if(pose!=='lcd'){zoomBy(Math.exp(-d*(e.ctrlKey?.018:.0022)));clearHover()}
},{passive:false})
canvas.addEventListener('gesturestart',e=>{
 if(press)return
 const key=pointing(e.clientX,e.clientY)
 if(parkedHit(key)&&inspector.open(key))e.preventDefault()
})
function help(){
 $('#lensHelp').hidden=!lens?.visible||lensControls.focal===null
 dialog.open?dialog.close():dialog.showModal()
}
$('#fullscreen').onclick=()=>{
 if(desktop)desktop.postMessage('fullscreen')
 else if(document.fullscreenElement)document.exitFullscreen()
 else document.documentElement.requestFullscreen()
}
$('#help').onclick=help;$('#dismiss').onclick=help
dialog.addEventListener('click',e=>{const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close()})
$('#power').onclick=()=>{unlock();sound(switchOn?'cine':'still');power(false)}
$('#restart').onclick=()=>power(true)
$('#plus').onclick=()=>zoomBy(1.15)
$('#minus').onclick=()=>zoomBy(1/1.15)
$('#fit').onclick=()=>changeView(pose==='free'?'rear':pose,true)
document.querySelectorAll('button[data-view]').forEach(el=>el.onclick=()=>el.dataset.view==='lcd'?toggleLCD():changeView(el.dataset.view))
new ResizeObserver(resize).observe(canvas)
window.addEventListener('blur',()=>{
 if(press?.mode==='zoom'&&press.hit==='ZOOM_RING')lensControls.finish()
 if(press?.mode==='lens')lensTray.finish(false)
 if(press?.mode==='battery'){
  if(press.part)battery.finishDrag(false)
  battery.releaseCard(false);battery.release(false)
 }
 lift();press=null;hold='';endShutter();clearHover();dirty=true
})
resize()
requestAnimationFrame(tick)
poll()
