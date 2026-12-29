import * as T from './vendor/three.module.min.js'

const $=s=>document.querySelector(s)
const clock=sec=>[Math.floor(sec/60),Math.floor(sec%60)].map(v=>String(v).padStart(2,'0')).join(':')
async function request(path,body){
 const r=await fetch('/api/'+path,{method:body==null?'GET':'POST',body,cache:'no-store',
  signal:AbortSignal.timeout(path==='qr'?16000:8500)})
 const json=await r.json()
 if(!r.ok)throw Error(json.error||'无法访问 SD 卡')
 return json
}
export function createMedia({desktop,toast,lcd,screenMat,dirty,view,ready}){
 const recording=$('#recording'),panel=$('#review'),transport=$('.transport'),scrub=$('#scrub')
 const picker=$('#qrFile'),read=$('#readImage')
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
    toast('已保存  '+result.item.name,1500)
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
  $('.fileinfo small').textContent='SD  ·  '+(items.length-position)+' / '+items.length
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
  if(scan){picker.click();return}
  const ticket=generation
  try{
   const data=await request('card')
   if(!ready()||ticket!==generation)return
   items=data.items
   if(!items.length)return toast('SD 卡中暂无影像',1400)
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
 $('#card').onclick=()=>desktop?desktop.postMessage('card'):playback()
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
 return {capture,reset,exit,playback,navigate,scanner,busy:()=>busy||uploading,scanning:()=>scan,reviewing:()=>show,recording:()=>!!recordingStart}
}
