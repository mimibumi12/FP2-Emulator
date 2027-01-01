import {t,english} from './language.js'
const $=s=>document.querySelector(s)

export function createFirmware({desktop,toast,blocked,switchTo}){
 const panel=$('#firmwarePanel'),list=$('#firmwareList'),notice=$('#firmwareNotice')
 const open=$('#firmware'),close=$('#closeFirmware'),pick=$('#importFirmware'),run=$('#switchFirmware')
 let active='',selected='',busy='',writable=false
 const versions=new Map()
 function update(id,version){
  if(id===undefined)return
  const changed=version&&version!==versions.get(id)
  if(version)versions.set(id,version)
  if(!changed&&id===active)return
  active=id
  renderHeader()
 }
 window.addEventListener('studio-language',renderHeader)
 function renderHeader(){
  const id=active
  if(id==='')return
  const setup=id===null
  open.disabled=false
  open.querySelector('span').textContent=t(setup?'选择固件':'固件')
  open.setAttribute('aria-label',t(setup?'选择固件':'固件管理'))
  if(setup){
   $('#version').textContent=''
   open.title=t('选择原厂完整固件 FP2_V101.BIN')
   open.removeAttribute('aria-controls')
   return
  }
  open.setAttribute('aria-controls',panel.id)
  const base=versions.get(id)
  const tag=id==='builtin'?(!base||base==='unknown'?t('版本未知'):base):(base?base+' · ':'')+id.slice(0,8)
  $('#version').textContent='FW '+tag
  open.title=t('固件管理')+' · '+t(id==='builtin'?'机身固件':'本机副本')+' '+tag
 }
 function message(text,error=false){
  notice.textContent=t(text)
  notice.classList.toggle('error',error)
 }
 function controls(task=''){
  busy=task
  close.disabled=!!busy
  pick.disabled=!!busy||!desktop||!writable
  run.hidden=!selected||selected===active
  run.disabled=!!busy||!selected||selected===active
  run.textContent=t(busy==='switch'?'正在重启…':selected==='builtin'&&active!=='builtin'?'切回默认并重启':'切换并重启')
  list.inert=!!busy
 }
 function row(item){
  const label=document.createElement('label'),radio=document.createElement('input')
  const body=document.createElement('span'),name=document.createElement('strong'),detail=document.createElement('small')
  radio.type='radio';radio.name='firmware';radio.value=item.id
  radio.checked=item.id===selected
  name.textContent=item.version==='unknown'?'FP2 · '+t('版本未知'):item.name
  name.title=name.textContent
  detail.textContent=item.id==='builtin'?t(item.installed||item.version==='unknown'?'机身固件':'本机原厂'):
    (item.version?'FP2 '+item.version+' · ':'')+
    (item.custom?t('自定义')+' · '+item.changed.map(t).join(' / '):t('原厂副本'))+' · '+item.id.slice(0,8)
  body.append(name,detail)
  if(item.installed)label.dataset.installed=''
  label.append(radio,body)
  if(item.id===active){
   const marker=document.createElement('em')
   marker.textContent=t('当前')
   label.append(marker)
  }
  return label
 }
 function hint(){
  if(!desktop)return message('请在 Mac 版 FP2 Studio 中导入固件。')
  if(!writable)return message('当前窗口无法写入固件库。')
  message(list.querySelector('[data-installed]')?'机身升级请在 SYSTEM 第 5 页选择「固件更新 → 相机」。':'各副本独立保存设置，共用虚拟 SD 卡和内置存储。重新打开应用时使用本机默认固件。')
 }
 async function load(id){
  controls('load')
  message('正在读取固件库…')
  try{
   const response=await fetch('/api/firmware',{cache:'no-store',signal:AbortSignal.timeout(8000)})
   if(!response.ok)throw Error()
   const data=await response.json()
   if(data.supported?.length){
    $('#supportedBins').textContent=data.supported.map(s=>s.filename).join(english?', ':'、')
   }
   update(data.active,data.items.find(i=>i.id===data.active)?.version)
   for(const item of data.items)if(item.version)versions.set(item.id,item.version)
   writable=data.writable
   selected=id||active
   list.replaceChildren(...data.items.map(row))
   list.querySelector('input:checked')?.closest('label').scrollIntoView({block:'nearest'})
   if(id)message(id===active?'已在使用此副本。':'已选中导入的副本。点击「切换并重启」运行。')
   else hint()
  }catch{
   selected=''
   writable=false
   message('无法读取固件库，请关闭此面板后重试。',true)
  }finally{controls()}
 }
 open.onclick=()=>{
  const reason=blocked()
  if(reason)return toast(reason)
  if(active===null){
   if(!desktop)return toast('请在 Mac 版 FP2 Studio 中选择固件。')
   busy='setup'
   open.disabled=true
   try{desktop.postMessage('setup')}
   catch{busy='';open.disabled=false;toast('无法打开文件选择器。')}
   return
  }
  if(panel.open)return
  list.replaceChildren()
  panel.showModal()
  load()
 }
 close.onclick=()=>panel.close()
 panel.oncancel=e=>{if(busy)e.preventDefault()}
 panel.onclick=e=>{
  if(busy||e.target!==panel)return
  const r=panel.getBoundingClientRect()
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)panel.close()
 }
 list.onchange=e=>{
  selected=e.target.value
  hint()
  controls()
 }
 pick.onclick=()=>{
  controls('import')
  message('请选择固件。导入时会在本机校验文件。')
  try{desktop.postMessage('firmware')}
  catch{controls();message('无法打开文件选择器。',true)}
 }
 window.addEventListener('firmware-import',e=>{
  const result=e.detail
  if(busy==='setup'){
   busy=''
   open.disabled=!!result.ready&&active===null
   if(result.error)toast(result.error,5500)
   else if(result.ready)toast('固件已载入，正在启动相机',1600)
   return
  }
  if(busy!=='import')return
  if(result.item)return load(result.item.id)
  controls()
  if(result.lens==='S-R1840')return message('镜头固件已保存。退出并重新打开应用即可挂载 S-R1840。')
  if(result.cancelled)hint()
  else message(result.error||'无法导入该固件。',true)
 })
 run.onclick=async()=>{
  const id=selected
  controls('switch')
  message('正在切换固件，请稍候…')
  try{
   await switchTo(id)
   update(id)
   panel.close()
  }catch(e){
   message(e.name==='Error'?e.message:'未收到切换结果，请检查当前固件。',true)
  }finally{controls()}
 }
 return {update}
}
