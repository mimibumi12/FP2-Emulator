import * as T from './vendor/three.module.min.js'

const $=s=>document.querySelector(s)
const clock=sec=>[Math.floor(sec/60),Math.floor(sec%60)].map(v=>String(v).padStart(2,'0')).join(':')
async function request(path,body){
 const r=await fetch('/api/'+path,{method:body==null?'GET':'POST',body,cache:'no-store',
  signal:AbortSignal.timeout(path==='qr'||path.startsWith('scene/')?18000:12000)})
 const json=await r.json()
 if(!r.ok)throw Error(json.error||'无法访问虚拟存储')
 return json
}
export function createMedia({desktop,toast,reload,lcd,screenMat,dirty,view,ready}){
 const recording=$('#recording'),panel=$('#review'),transport=$('.transport'),scrub=$('#scrub')
 const picker=$('#qrFile'),read=$('#readImage')
 let medium="SD 卡",sdExchange=null
 let items=[],position=0,video=null,texture=null,material=null,show=false,busy=false
 let recordingStart=0,timer=0,generation=0,displayTicket=0,selection=null,scan=false,uploading=false
 function setRecording(active,elapsed=0){
  clearInterval(timer)
  recording.hidden=!active
  recordingStart=active?Date.now()-elapsed*1000:0
  if(active){
   const update=()=>recording.querySelector('span').textContent=clock((Date.now()-recordingStart)/1000)
   update()
   timer=setInterval(update,250)
  }
 }
 function dispose(){
  ++displayTicket
  if(video){
   video.pause();video.removeAttribute('src');video.load();video=null
  }
  lcd.material=screenMat
  texture?.dispose();material?.dispose()
  texture=material=null
  dirty()
 }
 function exit(){
  show=false
  panel.hidden=true
  document.body.classList.remove('reviewing')
  dispose()
 }
 async function capture(movie){
  if(!ready())return toast('请等待相机启动')
  if(busy)return
  if(scan)return toast('请先退出读取设置')
  const ticket=generation
  busy=true
  exit()
  try{
   const result=await request(movie?(recordingStart?'finish':'record'):'photo','')
   if(ticket!==generation)return
   setRecording(result.recording)
   if(result.item){
    toast('已保存到'+medium+'  ·  '+result.item.name,1800)
   }
  }catch(e){
   if(ticket===generation){
    setRecording(false)
    toast(e.message)
   }
  }finally{busy=false}
 }
 function renderMovie(v){
  if(video!==v)return
  scrub.max=isFinite(v.duration)?v.duration:0
  scrub.value=v.currentTime
  $('#duration').textContent=clock(v.currentTime)+' / '+clock(+scrub.max)
  $('#moviePlay').classList.toggle('playing',!v.paused)
  dirty()
 }
 function toggleMovie(){
  if(!video)return
  if(video.paused)video.play().catch(()=>toast('无法播放此录像'))
  else video.pause()
 }
 async function display(index){
  dispose()
  const ticket=displayTicket
  position=(index+items.length)%items.length
  const file=items[position]
  const url='/api/media/'+file.id
  $('.fileinfo strong').textContent=file.name
  $('.fileinfo small').textContent='本机预览 · '+medium+' · '+(items.length-position)+' / '+items.length
  $('#prevFile').disabled=$('#nextFile').disabled=items.length<2
  transport.hidden=!file.video
  try{
   let t
   if(file.video){
    const v=video=document.createElement('video')
    v.muted=true;v.playsInline=true;v.preload='auto'
    v.ontimeupdate=v.onseeked=v.onloadeddata=v.onplay=v.onpause=()=>renderMovie(v)
    v.onerror=()=>{if(video===v)toast('无法播放此录像')}
    v.src=url
    t=new T.VideoTexture(v)
    // The panel is 3:2. Letterbox the recorded 16:9 sensor area.
    t.repeat.set(1,16/9/1.5);t.offset.y=(1-t.repeat.y)/2
    renderMovie(v)
    const update=()=>{if(v!==video)return;if(!v.paused)dirty();requestAnimationFrame(update)}
    update()
   }else{
    t=await new T.TextureLoader().loadAsync(url)
   }
   if(!show||ticket!==displayTicket){t.dispose();return}
   t.colorSpace=T.SRGBColorSpace
   texture=t
   material=new T.MeshBasicMaterial({map:t,toneMapped:false,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-2})
   lcd.material=material
   dirty()
  }catch{
   if(ticket===displayTicket){exit();toast('无法打开这份影像')}
  }
 }
 async function playback(){
  if(show){exit();return}
  if(!ready()||busy)return
  if(recordingStart)return toast('请先结束录像')
  if(scan)return toast('请先退出读取设置')
  const ticket=generation
  try{
   const data=await request('card')
   if(!ready()||ticket!==generation)return
   items=data.items
   if(!items.length)return toast(medium+'中暂无影像',1400)
   show=true;view()
   document.body.classList.add('reviewing')
   panel.hidden=false
   display(0)
  }catch(e){toast(e.message)}
 }
 function navigate(n){
  if(['LEFT','UP','RIGHT','DOWN'].includes(n)){
   if(items.length>1)display(position+(['LEFT','UP'].includes(n)?1:-1))
  }else if(n==='OK'&&video)toggleMovie()
  else {exit();return n==='MENU'||n==='OK'}
  return true
 }
 const scene=$('#scenePanel'),library=$('#storagePanel'),file=$('#sceneFile')
 const note=$('#sceneNote'),hint=note.textContent
 const audioTest=$('#audioTest')
 audioTest.onchange=async()=>{
  audioTest.disabled=true
  try{
   const info=await request('audio-test',audioTest.checked?'1':'0')
   audioTest.checked=info.audioTest
  }catch(e){
   audioTest.checked=!audioTest.checked
   note.textContent=e.message
  }finally{audioTest.disabled=false}
 }
 for(const dialog of [scene,library]){
  dialog.querySelector('.title button').onclick=()=>dialog.close()
  dialog.onclick=e=>{
   if(e.target!==dialog)return
   const r=dialog.getBoundingClientRect()
   if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close()
  }
 }
 function update(info){
  $('#freshPlayback').hidden=!(info.newPhotos&&info.playback&&info.state==='running')
  if(!info.source)return
  if(!audioTest.disabled)audioTest.checked=!!info.audioTest
  if(sdExchange!==info.sdExchange){
   sdExchange=info.sdExchange
   $('#sdHint').textContent=info.nativeStill?'照片由机身写入所选存储。':sdExchange?'按播放键自动更新 SD 卡。':'当前固件需重启载入 SD 卡新文件。'
  }
  medium=info.storage==='internal'?'内置存储':'SD 卡'
  $('#card span').textContent=info.storage==='usb'?'USB':info.storage==='internal'?'内置':'SD'
  $('#card').title=info.storage==='usb'?'未模拟 USB 存储设备':'虚拟存储 · '+medium
  $('#sceneLook').textContent='模拟色彩 · '+info.look
  for(const el of scene.querySelectorAll('[data-source]'))
   el.setAttribute('aria-pressed',el.dataset.source===info.source)
 }
 function openPanel(dialog){
  if(!ready()||busy)return toast('请等待相机就绪')
  if(recordingStart)return toast('请先结束录像')
  exit()
  dialog.showModal()
  return true
 }
 $('#sceneInput').onclick=()=>{
  if(!openPanel(scene))return
  note.textContent=hint
 }
 async function choose(source,data=''){
  if(busy)return
  if(data.size>32*1024*1024){note.textContent='图片需在 32 MB 以内';return}
  busy=true
  note.textContent='正在处理画面…'
  scene.querySelector('.sourceList').inert=true
  try{
   const info=await request('scene/'+source,data)
   update(info)
   scene.close()
   if(!info.live)toast('返回取景后可查看画面')
  }catch(e){note.textContent=e.message}
  finally{busy=false;scene.querySelector('.sourceList').inert=false}
 }
 for(const el of scene.querySelectorAll('[data-source]')){
  el.onclick=()=>el.dataset.source==='image'?file.click():choose(el.dataset.source)
 }
 file.onchange=()=>{
  const image=file.files[0]
  file.value=''
  if(image)choose('image',image)
 }
 $('#card').onclick=async()=>{
  if(!openPanel(library))return
  const preview=$('#previewFiles'),folder=$('#storageFolder')
  folder.hidden=!desktop
  preview.disabled=folder.disabled=true
  $('#librarySummary').textContent='正在读取…'
  try{
   const data=await request('card')
   const internal=data.storage==='internal'
   $('#librarySummary').textContent=(data.usb?'未模拟 USB 存储设备。当前浏览':'')+(internal?'内部存储':'SD 卡')+' · '+data.items.length+' 份影像'
   preview.disabled=!data.items.length
   folder.disabled=!data.persistent
   folder.onclick=()=>desktop.postMessage(internal?'internal':'card')
  }catch(e){$('#librarySummary').textContent=e.message}
 }
 $('#previewFiles').onclick=()=>{library.close();playback()}
 $('#freshPlayback').onclick=reload
 $('#remount').onclick=()=>{library.close();reload()}
 $('#prevFile').onclick=()=>navigate('LEFT')
 $('#nextFile').onclick=()=>navigate('RIGHT')
 $('#endReview').onclick=exit
 $('#moviePlay').onclick=toggleMovie
 scrub.oninput=()=>{if(video)video.currentTime=+scrub.value}
 function prompt(){
  read.classList.toggle('waiting',!!selection)
  read.classList.toggle('scan',scan||!!selection||uploading)
  read.querySelector('span').textContent=uploading?'识别中…':selection?'已选图片':'选择图片'
 }
 async function sendImage(){
  if(!scan||uploading||!selection)return
  const file=selection,ticket=generation
  selection=null
  uploading=true;read.disabled=true;prompt()
  try{
   await request('qr',file)
   if(ticket===generation&&scan)toast('图片已送入取景，等待相机识别',1700)
  }catch(e){if(ticket===generation)toast(e.message,3600)}
  finally{uploading=false;read.disabled=false;prompt()}
 }
 function scanner(active){
  if(scan===!!active)return
  scan=!!active
  prompt()
  if(scan){exit();sendImage()}
 }
 read.onclick=()=>picker.click()
 picker.onchange=()=>{
  const file=picker.files[0]
  if(!file)return
  picker.value=''
  if(file.size>16*1024*1024)return toast('图片需在 16 MB 以内')
  selection=file;prompt()
  if(scan)sendImage()
  else toast('已选图片，请进入 SYSTEM → 管理设置 → 读取设置',4200)
 }
 function reset(){
  ++generation
  setRecording(false);exit()
  selection=null;scanner(false);prompt()
 }
 // WebKit may restore its content process while the encoder is still active.
 request('card').then(info=>{if(!generation&&info.recording)setRecording(true,info.elapsed)}).catch(()=>{})
 return {capture,reset,exit,update,navigate,scanner,busy:()=>busy||uploading,scanning:()=>scan,reviewing:()=>show,recording:()=>!!recordingStart}
}
