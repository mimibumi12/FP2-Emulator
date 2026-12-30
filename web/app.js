import {createPowerDisplay} from './power.js'
import {createMedia} from './card.js'
import {createFirmware} from './firmware.js'
import {unlock,sound} from './mechanics.js'
import * as T from './vendor/three.module.min.js'
import {GLTFLoader} from './vendor/loaders/GLTFLoader.js'
import {RoomEnvironment} from './vendor/RoomEnvironment.js'

const $=s=>document.querySelector(s)
const icons={
 picture:'M3 4h18v16H3z M3 16l5-5 4 4 3-3 6 6 M15 8a1 1 0 1 1-2 0 1 1 0 1 1 2 0',
 chip:'M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
 folder:'M3 6V4h7l2 3h9v13H3z M9 13h6m-3-3v6',
 camera:'M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
 scan:'M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6 M7 7h3v3H7z M14 7h3v3h-3z M7 14h3v3H7z M14 14h1v2h2v1',
 sd:'M5 21V8l5-5h9v18z M10 7v2m3-3v3m3-3v3 M8 15h8',
 prev:'M15 6l-6 6 6 6',next:'M9 6l6 6-6 6',start:'M7 5l11 7-11 7z',pause:'M8 5v14 M16 5v14',
 power:'M12 2v9 M6 5a9 9 0 1 0 12 0',
 restart:'M3 4v6h6 M3.4 10A9 9 0 1 1 5 18',
 help:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M9.6 9a2.45 2.45 0 1 1 3.8 2.1Q12 12 12 13.4M12 16.5v.1',
 expand:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
 focus:'M3 8V5a2 2 0 0 1 2-2h3m8 0h3a2 2 0 0 1 2 2v3m0 8v3a2 2 0 0 1-2 2h-3m-8 0H5a2 2 0 0 1-2-2v-3 M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
 rear:'M4 5h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2 M5 8h10v8H5z M18.3 9h.3m-.3 3h.3m-.3 3h.3',
 front:'M4 6h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V8q0-2 2-2 M5 4h4 M16 12.5a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M18.5 9h.5',
 top:'M3 7h18v10H3z M9 7V5h6v2 M5 10h4 M19 12a2.2 2.2 0 1 1-4.4 0 2.2 2.2 0 0 1 4.4 0',
 zoom:'M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2 M6 14v2h3m6-8h3v2 M18 8l-4 4 M6 16l4-4',
 minus:'M5 12h14',plus:'M5 12h14 M12 5v14',close:'M5 5l14 14M5 19L19 5'
}
document.querySelectorAll('[data-ico]').forEach(el=>{
 el.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+icons[el.dataset.ico]+'"/></svg>'
})
const desktop=window.webkit?.messageHandlers?.desktop
if(desktop) document.body.classList.add('desktop')
const labels={MENU:'菜单 / 返回',OK:'确认',AEL:'曝光锁定',QS:'快速设置',
 PLAY:'回放',DISPLAY:'显示信息',COLOR:'色彩模式',MODE:'拍摄模式',
 UP:'上',DOWN:'下',LEFT:'左',RIGHT:'右',POWER:'电源',MODE_SWITCH:'CINE / STILL',
 SHUTTER:'半按快门 · 按住拖动全按',REC:'录制键',LENS_RELEASE:'镜头释放',DIAL_TOP:'前拨轮 · 滚动翻页'}
const command={MENU:'m',OK:'o',AEL:'a',QS:'q',PLAY:'p',DISPLAY:'i',COLOR:'c',MODE:'v',
 UP:'u',DOWN:'d',LEFT:'l',RIGHT:'r'}
const canvas=$('#scene'), tip=$('#tip'), notice=$('#toast'), dialog=$('#instructions')
let noticeTimer
function toast(s,ms=2400){
 notice.textContent=s;notice.style.opacity=1;clearTimeout(noticeTimer)
 noticeTimer=setTimeout(()=>notice.style.opacity=0,ms)
}
const fail=s=>{$('#loading').hidden=true;$('#problem').hidden=false;$('#problem').textContent=s}
const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true,powerPreference:'high-performance'})
renderer.setPixelRatio(Math.min(devicePixelRatio,2))
renderer.outputColorSpace=T.SRGBColorSpace
renderer.toneMapping=T.ACESFilmicToneMapping
renderer.toneMappingExposure=1.06
const scene=new T.Scene(),camera=new T.PerspectiveCamera(16,1,1,1600)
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
const model=new T.Group()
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
const presets={rear:[.32,.186],top:[0,PI/2-.001],front:[PI-.27,.14],lcd:[0,PI/4]}
let pose='rear',yaw=presets.rear[0],pitch=presets.rear[1],ty=yaw,tp=pitch,zoom=1,targetZoom=1
let focus=0,dirty=true,showHints=false,loaded=false,state='',lastFrame=-1,transition=false,revision=0
let width,height,dist,hover='',hold='',press=null,wheelAt=0
const frameTarget=V(),pointer=V(),ray=new T.Raycaster()
const panel=new T.Group(),support=new T.Group(),axisX=V(1,0,0)
const hinge=V(),link=V(),pinAtRest=V(),glass=V(),worldScale=V(-1000,1000,-1000)
let tilt=0,rest=PI/4,ratio=1/3
const tiltControl=$('#tilt')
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
 screenCenter.copy(lcd.position).multiply(worldScale)
 screenUp.set(0,Math.cos(tilt),-Math.sin(tilt))
 presets.lcd[1]=Math.min(tilt,PI/2-.0001)
 tiltControl.value=Math.round(T.MathUtils.radToDeg(tilt))
 $('#degrees').textContent=tiltControl.value+'°'
 dirty=true
}
tiltControl.oninput=()=>setTilt(T.MathUtils.degToRad(+tiltControl.value))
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
 support.add(root.getObjectByName('LCD_support'))
 setTilt(0)
 tiltControl.disabled=false
}
const boundsPoints=[],movingBounds=[],projection=new T.Matrix4(),projected=new T.Vector3()
// Center the articulated silhouette, including the screen protruding past
// the strap lugs. Keep the full-size LCD preset aligned with its own normal.
function frameBody(){
 camera.clearViewOffset()
 if(!boundsPoints.length||focus>.999)return
 panel.updateWorldMatrix(true,false);support.updateWorldMatrix(true,false)
 for(const [v,local,part] of movingBounds)v.copy(local).applyMatrix4(part.matrixWorld)
 projection.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse)
 let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity
 for(const v of boundsPoints){
  projected.copy(v).applyMatrix4(projection)
  x0=Math.min(x0,projected.x);x1=Math.max(x1,projected.x)
  y0=Math.min(y0,projected.y);y1=Math.max(y1,projected.y)
 }
 const margin=Math.max(76,height*.115)
 const factor=Math.min(1,1.76*zoom/(x1-x0),(2-4*margin/height)*zoom/(y1-y0))
 const scale=1/(factor+(1-factor)*focus)
 camera.setViewOffset(width,height,
  width*((x0+x1)*(1-focus)/4+(1-scale)/2),
  height*(-(y0+y1)*(1-focus)/4+(1-scale)/2),width*scale,height*scale)
}
const directions=['RIGHT','UP','LEFT','DOWN']
// A dial press can still turn into a drag. Confirmation, capture and switches
// remain release actions. The dedicated keys own the gesture from down to up.
const directKeys=new Set(['MENU','QS','MODE','COLOR','DISPLAY','PLAY'])
const keyName=name=>directions.includes(name)?'DIAL_REAR':name
const dirAxis={UP:[1,0,0],DOWN:[-1,0,0],LEFT:[0,-1,0],RIGHT:[0,1,0]}
const faceDisplay={MENU:'菜单 / 返回',QS:'快速设置',COLOR:'色彩',MODE:'模式',PLAY:'回放',DISPLAY:'显示',AEL:'曝光锁定',POWER:'电源',DIAL_REAR:'方向 / 确认',DIAL_TOP:'前拨轮',SHUTTER:'快门',REC:'录制',MODE_SWITCH:'拍摄切换',LENS_RELEASE:'镜头释放'}
function resize(){
 width=canvas.clientWidth;height=canvas.clientHeight
 camera.aspect=width/height;camera.updateProjectionMatrix()
 renderer.setSize(width,height,false)
 const freeH=height-Math.max(154,height*.215)
 const fit=Math.max(139/camera.aspect,86*height/freeH)
 dist=fit/(2*Math.tan(camera.fov*PI/360))+16
 dirty=true
}
function changeView(mode,reset=true){
 pose=mode
 document.body.dataset.view=mode
 if(presets[mode]){
  const [a,b]=presets[mode]
  ty=a+Math.round((yaw-a)/(PI*2))*PI*2;tp=b
 }
 if(reset)targetZoom=1
 document.querySelectorAll('[data-view]').forEach(el=>el.classList.toggle('active',el.dataset.view===mode))
 dirty=true;clearHover()
}
function zoomBy(ratio){
 targetZoom=clamp(targetZoom*ratio,.64,pose==='lcd'?1.3:2.55);dirty=true
}
function updateCamera(){
 const cy=Math.cos(pitch)
 const close=Math.max(76/camera.aspect,46*height/(height-Math.max(175,height*.245)))/(2*Math.tan(camera.fov*PI/360))
 const topView=Math.sin(Math.abs(pitch))**2
 frameTarget.set(0,0,topView*21).lerp(screenCenter,focus)
 const distance=T.MathUtils.lerp(dist*(1+.23*topView),close,focus)/zoom*(showHints&&pose!=='lcd'?1.13:1)
 // The glass and the guest image are separated by 0.04 mm. Keep
 // depth precision around the body even at the farthest overview.
 camera.near=Math.max(1,distance-190)
 camera.far=distance+190
 camera.position.set(Math.sin(yaw)*cy,Math.sin(pitch),Math.cos(yaw)*cy).multiplyScalar(distance).add(frameTarget)
 camera.lookAt(frameTarget);camera.updateMatrixWorld();frameBody()
 const shadow=$('.shadow')
 const sx=height/(2*Math.tan(camera.fov*PI/360)*distance)
 const ground=height/2+sx*(27+15*cy)
 shadow.style.top=ground+'px';shadow.style.width=(sx*126)+'px'
 shadow.style.height=(sx*11)+'px';shadow.style.opacity=String((1-focus)*Math.max(.3,cy)*.95)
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
    cap.roughness=node.name==='POWER'?.48:.35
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
  if(o.name==='CINE_indicator'){
   o.material=o.material.clone()
   o.material.color.setHex(0xb70f18)
   o.material.roughness=.74
   o.material.metalness=0
   o.material.envMapIntensity=.09
  }
 })
 loaded=true;dirty=true;$('#loading').hidden=true
}
new GLTFLoader().load('/model.glb',g=>assemble(g.scene),e=>{
 if(e.total)$('#loading').style.setProperty('--progress',(100*e.loaded/e.total)+'%')
},e=>{console.error(e);fail('无法载入机身模型，请检查 model.glb')})
const hints=new Map()
function marker(name,p){
 let dot=hints.get(name)
 if(!dot){
  dot=document.createElement('div');dot.className='dot'
  dot.innerHTML='<b>'+faceDisplay[name]+'</b>';$('#markers').appendChild(dot);hints.set(name,dot)
 }
 const lower=['DISPLAY','COLOR','MODE','PLAY','LENS_RELEASE'].includes(name)
 const upper=['POWER','MODE_SWITCH','REC','SHUTTER','DIAL_TOP'].includes(name)
 let dx=0,dy=0
 if(lower)dy=clamp(height-118-p.y,28,78)
 else if(upper)dy=name==='SHUTTER'?76:-83
 else dx=clamp(width-83-p.x,50,width*.136)
 dot.style.left=p.x+'px';dot.style.top=p.y+'px';dot.hidden=false
 dot.style.setProperty('--x',dx+'px')
 dot.style.setProperty('--y',dy+'px')
 dot.style.setProperty('--len',Math.abs(dx||dy)+'px')
 dot.style.setProperty('--rot',(dx?0:dy<0?-90:90)+'deg')
}
function positionOf(part){
 const w=part.joint.getWorldPosition(V())
 const normal=part.normal.clone().transformDirection(model.matrixWorld)
 if(normal.dot(camera.position.clone().sub(w).normalize())<.3)return null
 w.project(camera)
 return {x:(1+w.x)*.5*width,y:(1-w.y)*.5*height}
}
function drawHints(){
 hints.forEach(d=>d.hidden=true)
 if(!showHints || pose==='lcd')return
 Object.keys(faceDisplay).forEach(name=>{
  const part=pieces.get(name);if(!part)return
  const xy=positionOf(part)
  if(!xy)return
  if (part.normal.y && pitch<.52 || !part.normal.y && Math.abs(pitch)>1.08) return
  if (name==='DIAL_TOP') xy.x+=width*.044
  marker(name,xy)
 })
}
const powerDisplay=createPowerDisplay(lcd,screenMat,()=>dirty=true)
let last=performance.now()
function tick(now){
 const delta=Math.min(.1,(now-last)/1000);last=now
 function ease(a,b,k=15){
  if(Math.abs(a-b)<.00007)return b
  dirty=true;return a+(b-a)*(1-Math.exp(-k*delta))
 }
 yaw=ease(yaw,ty);pitch=ease(pitch,tp);zoom=ease(zoom,targetZoom)
 focus=ease(focus,pose==='lcd'?1:0)
 for(const [n,p] of pieces){
  const push=n==='SHUTTER'&&press?.armed?(press.over?1:.5):n==='POWER'?Number(state==='stopped'):n==='MODE_SWITCH'?Number(cine):(keyName(hold)===n||p.trigger>now?1:0)
  const dragging=press?.mode==='toggle'&&press.hit===n
  p.amount=dragging?press.fraction:ease(p.amount,push,p.slide?26:42);p.angle=press?.mode==='dial'&&press.d===n?p.rot-press.residual:ease(p.angle,p.rot,32)
  const j=p.joint
  j.position.copy(p.point).addScaledVector(p.slide||p.normal,p.stroke*p.amount*(p.slide?1:-1))
  j.quaternion.setFromAxisAngle(p.normal,p.angle)
  if(p.tilt && p.amount)j.quaternion.multiply(new T.Quaternion().setFromAxisAngle(p.tilt,.048*p.amount))
 }
 powerDisplay.update(now,focus>=.96)
 if(dirty||press){
  for(const child of model.children)if(child!==lcd)child.visible=focus<.96
  document.body.classList.toggle('large',focus>.28||zoom>1.18)
  if(!press?.d&&press?.mode!=='hinge')updateCamera()
  drawHints();renderer.render(scene,camera);dirty=false
 }
 requestAnimationFrame(tick)
}
let cine=false,deliveredCine=false
const media=createMedia({desktop,toast,lcd,screenMat,dirty:()=>dirty=true,
 reload:async()=>{await power(true);if(state==='starting'||state==='running')transmit('p')},
 view:()=>{if(pose!=='lcd')changeView('rear')},ready:()=>state==='running'&&!transition})
function restartBlock(){
 if(media.recording())return '请先结束录像'
 if(transition||press||media.busy())return '请等待当前操作完成'
}
const firmware=createFirmware({desktop,toast,blocked:restartBlock,switchTo:id=>power(true,id)})
const fullPress=$('#fullPress')
function fullTarget(e){
 const r=fullPress.getBoundingClientRect()
 return e.clientX>=r.left&&e.clientX<=r.right&&e.clientY>=r.top&&e.clientY<=r.bottom
}
function startShutter(e){
 if(state==='setup')return toast('请先点击右上角「选择固件」')
 press.mode='shutter'
 if(state!=='running'||transition){toast('请等待相机启动');return}
 media.exit()
 transmit('h')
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
function endShutter(){
 fullPress.hidden=true
 fullPress.classList.remove('over')
}
function mechanical(name){
 const p=pieces.get(keyName(name));if(!p)return
 p.trigger=performance.now()+96
 if(dirAxis[name])p.tilt=V(...dirAxis[name])
 dirty=true
}
function pointing(x,y){
 if(!loaded)return ''
 if(pose==='lcd')return 'LCD'
 pointer.set(x/width*2-1,1-y/height*2,0)
 ray.setFromCamera(pointer,camera)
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
  const distance=intersection.distanceTo(camera.position)
  if(!best||distance<best.distance)best={distance,name:result}
 }
 return best?.name||''
}
// Use the rendered plane (including tilt, perspective and LCD zoom), not
// the larger mechanical hit volume that includes the folding bezel.
function panelPoint(e){
 if(state!=='running'||transition||!lcd.visible||lcd.material!==screenMat||media.reviewing())return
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
 tip.style.opacity=0;hover='';canvas.style.cursor='grab'
}
function hint(e){
 const n=pointing(e.clientX,e.clientY)
 if(!n || n==='LCD'){clearHover();if(n==='LCD')canvas.style.cursor=panelPoint(e)?'pointer':pose==='lcd'?'zoom-out':'ns-resize';return}
 canvas.style.cursor='pointer'
 tip.textContent=labels[n]
 tip.style.left=clamp(e.clientX+18,10,width-tip.offsetWidth-12)+'px'
 tip.style.top=clamp(e.clientY-42,15,height-46)+'px'
 tip.style.opacity='1';hover=n
}
let queue=Promise.resolve(),sending=false,pending=''
async function post(path,body=''){
 const response=await fetch('/api/'+path,{method:'POST',body,headers:{'Content-Type':'text/plain'},
  signal:AbortSignal.timeout(path==='key'||path==='touch'?1800:20000)})
 if(response.status===429)throw new Error('按键过快，请稍后再试')
 if(!response.ok&&path==='firmware'){
  const data=await response.json().catch(()=>null)
  throw new Error(data?.error||'无法切换固件，请检查固件状态')
 }
 if(!response.ok)throw new Error('操作未送达，请检查固件状态')
 return response
}
function transmit(code){
 if(state==='setup')return toast('请先点击右上角「选择固件」')
 if(!['running','starting'].includes(state)||transition){toast('请先打开电源');return}
 if(pending.length>=24){toast('按键过快，请稍后再试');return}
 powerDisplay.reveal()
 pending+=code
 if(state==='starting')toast('按键已排队，等待固件启动',1400)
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
 if(s==='error')powerDisplay.finish()
 if((!state||state==='setup')&&s==='starting')powerDisplay.start('on')
 if(s==='setup'||state==='setup'){
  for(const id of ['power','restart','sceneInput','readImage','card'])$('#'+id).disabled=s==='setup'
 }
 state=s;document.body.dataset.state=s
 $('#state').textContent=({setup:'未加载固件',starting:'正在启动',running:'运行中',stopped:'已关机',error:'连接异常'})[s]||'等待连接'
 $('#power').title=s==='stopped'||s==='error'?'开机':'关机'
 dirty=true
}
function resetScreen(){
 lastFrame=-1;lcd.visible=false;dirty=true
}
async function power(force,id){
 if(state==='setup')return toast('请先点击右上角「选择固件」')
 if(force){
  const reason=restartBlock()
  if(reason){
   if(id)throw Error(reason)
   return toast(reason)
  }
 }
 if(transition)return
 const path=id?'firmware':force||state==='error'?'restart':state==='stopped'?'start':'stop'
 const wasLive=lastFrame!==-1
 lift()
 media.reset();endShutter()
 transition=true;revision++;pending=''
 clearTimeout(pollTimer);pollRequest?.abort()
 resetScreen();indicate(path==='stop'?'stopped':'starting')
 powerDisplay.start(path==='stop'?(wasLive?'off':'dark'):'on')
 try{
   await Promise.all([queue,panelQueue])
   const r=await post(path,id)
   if(path==='restart'||id)deliveredCine=false
   cine=deliveredCine
   if(id)shownWarning=''
   const result=await r.json()
   indicate(result.state)
   if(result.error)toast(result.error,6000)
 }catch(e){
   powerDisplay.finish()
   if(id)throw e
   indicate('error');resetScreen();toast(e.message)
 }
 finally{transition=false;poll()}
}
function action(n){
 if(state==='setup')return toast('请先点击右上角「选择固件」')
 if(!n)return
 mechanical(n)
 if(n==='POWER'){sound('switch');return power(false)}
 if(n==='PLAY'&&media.reviewing())media.exit()
 if(media.reviewing()&&media.navigate(n))return
 if(n==='REC'){
  if(!media.recording()&&state==='running'&&!media.scanning())transmit('h')
  return media.capture(true)
 }
 if(media.recording()){toast('请先结束录像');return}
 if(n==='MODE_SWITCH'){
  if(transmit(cine?'Y':'X')){
   sound('switch');cine=!cine;toast(cine?'CINE':'STILL',1100)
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
  firmware.update(info.firmware,info.firmwareVersion)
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
  if(ticket===revision&&++misses===4){indicate('error');toast('本地连接已中断');resetScreen()}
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
document.addEventListener('visibilitychange',poll)
const detent=PI/12
function dialVector(e){
 pointer.set(e.clientX/width*2-1,1-e.clientY/height*2,0)
 ray.setFromCamera(pointer,camera)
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
 else if(!media.recording())transmit(which==='DIAL_REAR'?(sign>0?'D':'U'):(sign>0?'R':'L'))
 dirty=true
}
function toggleLCD(){changeView(pose==='lcd'?'rear':'lcd')}
canvas.addEventListener('pointerdown',e=>{
 if(e.button!==0||!e.isPrimary||press)return
 canvas.focus({preventScroll:true})
 const hit=pose==='lcd'?'LCD':pointing(e.clientX,e.clientY)
 const d=keyName(hit)?.startsWith('DIAL_')?keyName(hit):''
 press={hit,x:e.clientX,y:e.clientY,ox:ty,oy:tp,mode:'click',id:e.pointerId,d}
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
 if(hit&&hit!=='LCD')unlock()
 if(d)startDial(e)
 else if(hit&&hit!=='LCD'&&!pieces.get(hit)?.slide){
  press.downAt=performance.now()
  sound('down')
 }
 if(hit==='POWER'||hit==='MODE_SWITCH'){
  const part=pieces.get(hit)
  const project=point=>model.localToWorld(point).project(camera).multiply(V(width/2,-height/2,0))
  const path=project(part.point.clone().addScaledVector(part.slide,part.stroke)).sub(project(part.point.clone()))
  press.direction=path.clone().normalize()
  press.distance=Math.max(12,path.length())
  press.start=Number(hit==='POWER'?state==='stopped':cine)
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
 if(hit&&hit!=='LCD'&&hit!=='POWER'&&hit!=='MODE_SWITCH'&&!d){
   hold=hit;mechanical(hit)
 }
})
canvas.addEventListener('pointermove',e=>{
 if(!press){hint(e);return}
 if(e.pointerId!==press.id)return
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
 if(pose==='lcd')return
 if(press.mode==='shutter'){
  if(press.armed){
   press.over=fullTarget(e)
   fullPress.classList.toggle('over',press.over)
   dirty=true
  }
  return
 }
 if(press.mode==='click'&&Math.hypot(dx,dy)>5){
  press.mode=press.d?'dial':press.hit==='LCD'?'hinge':(['POWER','MODE_SWITCH'].includes(press.hit)?'toggle':'orbit')
  hold=''
  if(press.mode==='orbit'){
   changeView('free',false)
   canvas.style.cursor='grabbing'
  }
 }
 if(press.mode==='hinge'){
  const distance=dx*press.direction.x+dy*press.direction.y
  setTilt(press.start+distance/press.distance*PI/2)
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
function release(e){
 if(!press||press.id!==e.pointerId)return
 lift()
 const p=press
 if(p.mode==='dial'&&e.type==='pointerup')dragDial(e)
 const commit=p.armed&&e.type==='pointerup'&&!fullPress.hidden&&fullTarget(e)
 endShutter()
 press=null;hold=''
 if(canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId)
 if(commit){sound('down');mechanical('SHUTTER');media.capture(cine||media.recording())}
 const switched=p.mode==='toggle'&&Number(p.fraction>=.5)!==p.start
 if(p.downAt!=null)sound('up',Math.max(0,.046-(performance.now()-p.downAt)/1000))
 if(e.type==='pointerup'&&p.hit&&(p.mode==='click'||switched)){
  if(directions.includes(p.hit)){sound('down');sound('up',.046)}
  action(p.hit)
 }
 dirty=true
 clearHover()
}
for(const ev of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(ev,release)
canvas.addEventListener('pointerleave',clearHover)
canvas.addEventListener('dblclick',e=>{
 const hit=pointing(e.clientX,e.clientY)
 if(hit==='LCD'&&panelPoint(e))return
 if(hit==='LCD'||pose==='lcd')toggleLCD()
 else if(!hit)changeView('rear')
})
canvas.addEventListener('wheel',e=>{
 e.preventDefault()
 if(pose==='lcd'||press)return
 const n=keyName(pointing(e.clientX,e.clientY))
 const d=Math.abs(e.deltaY)>Math.abs(e.deltaX)?e.deltaY:e.deltaX
 if(n?.startsWith('DIAL_')&&!e.ctrlKey){
  if(performance.now()-wheelAt>72&&Math.abs(d)>1){unlock();dial(n,Math.sign(d));wheelAt=performance.now()}
 }else{zoomBy(Math.exp(-d*(e.ctrlKey?.018:.0022)));clearHover()}
},{passive:false})
function guide(){
 showHints=!showHints
 $('#guide').setAttribute('aria-pressed',showHints)
 dirty=true;clearHover()
}
function help(){dialog.open?dialog.close():dialog.showModal()}
$('#fullscreen').onclick=()=>{
 if(desktop)desktop.postMessage('fullscreen')
 else if(document.fullscreenElement)document.exitFullscreen()
 else document.documentElement.requestFullscreen()
}
document.querySelectorAll('[data-key]').forEach(el=>{
 const key=el.dataset.key
 const activate=()=>{unlock();sound('down');sound('up',.046);action(key)}
 if(key!=='OK')el.onpointerdown=e=>{
  if(e.button===0&&e.isPrimary)activate()
 }
 // Keyboard and assistive activations have no preceding pointer press.
 el.onclick=e=>{if(key==='OK'||e.detail===0)activate()}
})
$('#guide').onclick=guide
$('#help').onclick=help;$('#dismiss').onclick=help
dialog.addEventListener('click',e=>{const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close()})
$('#power').onclick=()=>{unlock();sound('switch');power(false)}
$('#restart').onclick=()=>power(true)
$('#plus').onclick=()=>zoomBy(1.15)
$('#minus').onclick=()=>zoomBy(1/1.15)
$('#fit').onclick=()=>changeView(pose==='free'?'rear':pose)
document.querySelectorAll('[data-view]').forEach(el=>el.onclick=()=>changeView(el.dataset.view==='lcd'&&pose==='lcd'?'rear':el.dataset.view))
window.addEventListener('resize',resize)
window.addEventListener('blur',()=>{lift();press=null;hold='';endShutter();clearHover();dirty=true})
resize()
requestAnimationFrame(tick)
poll()
