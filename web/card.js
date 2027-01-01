import {recordTone} from './mechanics.js'
import {t,english} from './language.js'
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
export function createMedia({drawIcon,toast,reload,writeCard,lcd,screenMat,dirty,view,ready,updateRecordLights}){
 const recording=$('#recording'),panel=$('#review'),transport=$('.transport'),scrub=$('#scrub')
 const picker=$('#qrFile'),read=$('#readImage')
 let medium='SD 卡',look='',storage='',cardAvailable=false
 let reader=false,openReader=false
 function cardAccess(available,readOnly=false){
  if(cardAvailable!==available||reader!==readOnly){
   cardAvailable=available
   reader=readOnly
   openReader=reader
   $('#card').disabled=!available
   sdFile.disabled=$('#writeSD').disabled=reader
   labels()
   ++browseId
   rootInfo=null;drop.disabled=true;entries.replaceChildren();clearCandidate()
   if(!available){
    if(library.open)library.close()
    if(show)exit()
   }else if(library.open){
    openReader=false
    browse([])
   }
  }
  // Open once when the board confirms its SD reader. A user may dismiss
  // the panel without the next frame bringing it back.
  if(openReader&&!busy&&!recordingStart&&!$('dialog[open]'))openCard()
 }
 function labels(){
  if(look)$('#sceneLook').textContent=t('模拟色彩')+' · '+t(look)
  if(cardAvailable)$('#card').title=t('SD 卡目录')
  else $('#card').removeAttribute('title')
  if(show&&items[position])fileInfo(items[position])
  prompt()
 }
 window.addEventListener('studio-language',labels)
 $('#card').removeAttribute('title')
 let items=[],position=0,video=null,texture=null,material=null,show=false,busy=false
 let recordingStart=0,timer=0,generation=0,displayTicket=0,selection=null,scan=false,uploading=false
 function setRecording(active,elapsed=0){
  clearInterval(timer)
  recording.hidden=!active
  recordingStart=active?Date.now()-elapsed*1000:0
  updateRecordLights()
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
  lcd.scale.set(1,1,1)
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
   const wasRecording=!!recordingStart
   const result=await request(movie?(recordingStart?'finish':'record'):'photo','')
   if(ticket!==generation)return
   setRecording(result.recording)
   if(movie&&wasRecording!==!!result.recording)recordTone(!!result.recording)
   if(result.item){
    toast(t('已保存到')+(english?' ':'')+t(medium)+'  ·  '+result.item.name,1800)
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
 function fileInfo(file){
  $('.fileinfo small').textContent=t(file.photo?'SD 卡':'本机导出')+' · '+(position+1)+' / '+items.length
 }
 async function display(index){
  dispose()
  const ticket=displayTicket
  position=(index+items.length)%items.length
  const file=items[position]
  const url=file.photo?'/api/sd/photo?file='+encodeURIComponent(file.photo):'/api/media/'+file.id
  $('.fileinfo strong').textContent=file.name
  fileInfo(file)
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
    renderMovie(v)
    const update=()=>{if(v!==video)return;if(!v.paused)dirty();requestAnimationFrame(update)}
    update()
   }else{
    t=await new T.TextureLoader().loadAsync(url)
   }
   if(!show||ticket!==displayTicket){t.dispose();return}
   // Fit the preview inside the glass without changing the guest LCD.
   const {width,height}=lcd.geometry.parameters
   const aspect=file.video?16/9:t.image.width/t.image.height
   const ratio=aspect/(width/height)
   lcd.scale.set(Math.min(1,ratio),Math.min(1,1/ratio),1)
   t.colorSpace=T.SRGBColorSpace
   texture=t
   material=new T.MeshBasicMaterial({map:t,toneMapped:false,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-2})
   lcd.material=material
   dirty()
  }catch{
   if(ticket===displayTicket){exit();toast('无法打开这份影像')}
  }
 }
 function playback(files,file){
  if(!ready())return toast('请先打开电源')
  if(busy||recordingStart)return
  library.close()
  if(scan)return toast('请先退出读取设置')
  items=files
  show=true;view()
  document.body.classList.add('reviewing')
  panel.hidden=false
  display(files.indexOf(file))
 }
 function navigate(n){
  if(['LEFT','UP','RIGHT','DOWN'].includes(n)){
   if(items.length>1)display(position+(['LEFT','UP'].includes(n)?1:-1))
  }else if(n==='OK'&&video)toggleMovie()
  else {exit();return n==='MENU'||n==='OK'}
  return true
 }
 const scene=$('#scenePanel'),library=$('#storagePanel'),file=$('#sceneFile')
 const note=$('#sceneNote'),hint='PNG、JPEG、HEIC，最多 32 MB。图片只在本次会话使用。'
 const audioTest=$('#audioTest')
 audioTest.onchange=async()=>{
  audioTest.disabled=true
  try{
   const info=await request('audio-test',audioTest.checked?'1':'0')
   audioTest.checked=info.audioTest
  }catch(e){
   audioTest.checked=!audioTest.checked
   note.textContent=t(e.message)
  }finally{audioTest.disabled=false}
 }
 for(const dialog of [scene,library]){
  dialog.querySelector('.title button').onclick=()=>dialog.close()
  dialog.onclick=e=>{
   if(e.target!==dialog||dialog.inert)return
   const r=dialog.getBoundingClientRect()
   if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close()
  }
 }
 function update(info){
  $('#freshPlayback').hidden=!(info.newPhotos&&info.playback&&info.state==='running')
  if(!info.source)return
  if(!audioTest.disabled)audioTest.checked=!!info.audioTest
  medium=info.storage==='internal'?'内置存储':'SD 卡'
  const target=info.storage==='usb'?'USB':medium
  if(look!==info.look||storage!==target){
   look=info.look;storage=target;labels()
  }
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
  note.textContent=t(hint)
 }
 async function choose(source,data=''){
  if(busy)return
  if(data.size>32*1024*1024){note.textContent=t('图片需在 32 MB 以内');return}
  busy=true
  note.textContent=t('正在处理画面…')
  scene.querySelector('.sourceList').inert=true
  try{
   const info=await request('scene/'+source,data)
   update(info)
   scene.close()
   if(!info.live)toast('返回取景后可查看画面')
  }catch(e){note.textContent=t(e.message)}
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
 const drop=$('#sdDrop'),confirm=$('#sdConfirmation'),message=$('#sdMessage'),sdFile=$('#sdFile')
 const entries=$('#sdEntries'),up=$('#sdUp')
 let location=[],rootInfo=null,candidate=null,browseId=0,sdSelection=0
 function sdMessage(text='',success=false){
  message.hidden=!text
  message.classList.toggle('success',success)
  message.textContent=t(text)
 }
 function clearCandidate(){
  ++sdSelection
  candidate=null
  confirm.hidden=true
  drop.hidden=reader
  sdMessage()
 }
 function icon(kind){
  const el=document.createElement('i')
  el.dataset.ico=kind
  drawIcon(el)
  return el
 }
 function renderDirectory(path,rows){
  location=path
  $('#sdPath span').textContent=path.join(' / ')||t('根目录')
  up.disabled=!path.length
  entries.replaceChildren()
  const files=rows.filter(item=>item.id||item.photo)
  for(const item of rows){
   const preview=!!(item.id||item.photo)
   const row=document.createElement(item.folder||preview?'button':'div')
   const name=document.createElement('span')
   name.textContent=item.name
   name.title=item.name
   const detail=document.createElement('small')
   if(item.folder){
    row.append(icon('folder'),name)
    row.onclick=()=>item.exports?renderDirectory([item.name],item.exports):browse([...path,item.name])
    detail.append(icon('next'))
   }else{
    const size=item.size
    if(size!=null)detail.textContent=size>=1048576?(size/1048576).toFixed(1)+' MiB':size<1024?size+' B':Math.ceil(size/1024)+' KiB'
    if(item.version)detail.textContent=item.version+' · '+detail.textContent
    row.append(icon(item.video?'start':item.version?'chip':/\.txt$/i.test(item.name)?'textfile':'picture'),name)
    if(preview)row.onclick=()=>playback(files,item)
   }
   row.append(detail)
   entries.append(row)
  }
  if(!rows.length)entries.textContent=t('空目录')
 }
 async function browse(path){
  const id=++browseId
  up.disabled=true
  entries.textContent=t('正在读取…')
  try{
   const info=await request('sd?dir='+encodeURIComponent(path.join('/')))
   if(id!==browseId)return
   if(!path.length){
    rootInfo=info
    drop.disabled=reader||!info.writable
    drop.querySelector('small').textContent='.BIN · .fp2sim · .sim'+(info.native?' · SET.TXT':'')
    if(!reader&&!info.writable)sdMessage(!ready()?'关机后只能浏览。开机并返回取景画面后可写卡。':
     info.native?'请返回取景画面后再写卡。':'请切回机身固件后再写卡。')
    if(!reader&&info.exports.length)info.entries.push({folder:true,name:t('本机导出'),exports:info.exports})
   }
   renderDirectory(path,info.entries)
  }catch(e){
   if(id===browseId){entries.textContent=t(e.message);location=path;up.disabled=!path.length}
  }
 }
 up.onclick=()=>browse(location.slice(0,-1))
 async function stage(files){
  if(reader||library.inert||!rootInfo?.writable)return
  clearCandidate()
  const ticket=sdSelection,input=files[0]
  if(files.length!==1)return sdMessage('请一次选择一个完整升级包或 SET.TXT。')
  const config=input.name.toUpperCase()==='SET.TXT'
  let detail
  try{
   if(config){
    if(!rootInfo.native)return sdMessage('请切回内置虚拟机身后再写入 SET.TXT。')
    if(!input.size||input.size>64)return sdMessage('SET.TXT 应为 1 至 64 字节。')
    const raw=String.fromCharCode(...new Uint8Array(await input.arrayBuffer()))
    if(ticket!==sdSelection)return
    if(!/^(?:mimiMod=on\r?\nfirst=(?:ratio|color|quality|live)|FP2PHOTO1 0 1000 X 0 0 0)(?:\r?\n)?$/.test(raw))
     return sdMessage('SET.TXT 内容无效，请检查 mimiMod 开关和首选项。')
    detail=t('写入 DCIM/LAB/SET.TXT，替换已有的 mimiMod 配置。插回卡后，在支持 mimiMod 的机身上按 MENU → AEL。')
   }else{
    if(!/\.(bin|fp2sim|sim)$/i.test(input.name)||input.size<rootInfo.minSize||input.size>rootInfo.maxSize)
     return sdMessage('请一次选择一个完整升级包或 SET.TXT。')
    // Preview only. The server independently checks the full directory
    // and every component and derives the destination from the actual bytes.
    const header=new DataView(await input.slice(0,26).arrayBuffer())
    if(ticket!==sdSelection)return
    if(String.fromCharCode(...new Uint8Array(header.buffer,0,12))!=='SIGMA FP II ')
     return sdMessage('无法识别 FP2 升级包头。')
    const word=header.getUint32(20,true),major=word>>>28,minor=(word>>>20)&255,extra=(word>>>16)&15
    if(major>9||minor>99)return sdMessage('FP2 版本号无法对应三位升级文件名。')
    const release=String(minor).padStart(2,'0')
    const version=major+'.'+release+(extra?'.'+extra:'')+'.'+(word&65535).toString(16).toUpperCase().padStart(4,'0')
    detail=version+' → FP2_V'+major+release+'.BIN\n'+t('校验后写入卡根目录，替换同名升级文件。请在机身菜单确认升级。')+
     (rootInfo.native?'':t('临时卡写入后会重启模拟器。'))
   }
  }catch{
   if(ticket===sdSelection)sdMessage('无法读取文件，请重新选择。')
   return
  }
  candidate={file:input,config}
  drop.hidden=true
  confirm.hidden=false
  confirm.querySelector('strong').textContent=input.name
  confirm.querySelector('small').textContent=detail
 }
 drop.onclick=()=>sdFile.click()
 sdFile.onchange=()=>{stage(sdFile.files);sdFile.value=''}
 library.ondragover=e=>{
  e.preventDefault()
  const accept=!reader&&rootInfo?.writable&&!library.inert
  e.dataTransfer.dropEffect=accept?'copy':'none'
  library.classList.toggle('dragging',!!accept)
 }
 library.ondragleave=e=>{if(!library.contains(e.relatedTarget))library.classList.remove('dragging')}
 library.ondrop=e=>{
  e.preventDefault()
  library.classList.remove('dragging')
  stage(e.dataTransfer.files)
 }
 library.oncancel=e=>{if(library.inert)e.preventDefault()}
 library.onclose=()=>{if(library.open)return;++browseId;clearCandidate();entries.replaceChildren();rootInfo=null;library.classList.remove('dragging')}
 $('#cancelSD').onclick=clearCandidate
 $('#writeSD').onclick=async()=>{
  if(reader||!candidate||library.inert)return
  library.inert=true
  const {file,config}=candidate
  sdMessage('正在校验文件并写入虚拟卡…')
  try{
   const native=rootInfo.native
   await writeCard(file,native,config)
   if(config){
    clearCandidate()
    if(library.open)await browse(['DCIM','LAB'])
    if(library.open&&rootInfo?.native)sdMessage('配置已写入。插回卡后按 MENU → AEL',true)
    return
   }
   library.close()
   toast(native?'已写入虚拟 SD 卡，请插回相机':'已写入虚拟 SD 卡，正在重启模拟器',3000)
  }catch(e){sdMessage(e.message)}
  finally{library.inert=false}
 }
 function openCard(){
  if(!cardAvailable||busy||recordingStart)return
  openReader=false
  exit()
  library.showModal()
  rootInfo=null;drop.disabled=true;clearCandidate()
  drop.querySelector('small').textContent=''
  browse([])
 }
 $('#card').onclick=openCard
 $('#freshPlayback').onclick=reload
 $('#prevFile').onclick=()=>navigate('LEFT')
 $('#nextFile').onclick=()=>navigate('RIGHT')
 $('#endReview').onclick=exit
 $('#moviePlay').onclick=toggleMovie
 scrub.oninput=()=>{if(video)video.currentTime=+scrub.value}
 function prompt(){
  read.classList.toggle('waiting',!!selection)
  read.classList.toggle('scan',scan||!!selection||uploading)
  read.querySelector('span').textContent=t(uploading?'识别中…':selection?'已选图片':'选择图片')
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
 return {capture,reset,exit,update,cardAccess,navigate,scanner,busy:()=>busy||uploading,scanning:()=>scan,reviewing:()=>show,recording:()=>!!recordingStart}
}
