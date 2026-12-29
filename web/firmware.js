const $=s=>document.querySelector(s)

export function createFirmware({desktop,toast,blocked,switchTo}){
 const panel=$('#firmwarePanel'),list=$('#firmwareList'),notice=$('#firmwareNotice')
 const open=$('#firmware'),close=$('#closeFirmware'),pick=$('#importFirmware'),run=$('#switchFirmware')
 let active='',selected='',busy='',writable=false
 function update(id){
  if(!id||id===active)return
  active=id
  const tag=id==='builtin'?'1.01':id.slice(0,8)
  $('#version').textContent='FW '+tag
  open.title='固件管理 · '+(id==='builtin'?'内置原厂 1.01':'本机副本 '+tag)
 }
 function message(text,error=false){
  notice.textContent=text
  notice.classList.toggle('error',error)
 }
 function controls(task=''){
  busy=task
  close.disabled=!!busy
  pick.disabled=!!busy||!desktop||!writable
  run.disabled=!!busy||!selected||selected===active
  run.textContent=busy==='switch'?'正在重启…':selected==='builtin'&&active!=='builtin'?'切回内置并重启':'切换并重启'
  list.inert=!!busy
 }
 function row(item){
  const label=document.createElement('label'),radio=document.createElement('input')
  const body=document.createElement('span'),name=document.createElement('strong'),detail=document.createElement('small')
  radio.type='radio';radio.name='firmware';radio.value=item.id
  radio.checked=item.id===selected
  name.textContent=item.name
  name.title=item.name
  detail.textContent=item.id==='builtin'?'内置原厂':
    (item.custom?'自定义 · '+item.changed.join(' / '):'原厂副本')+' · '+item.id.slice(0,8)
  body.append(name,detail)
  label.append(radio,body)
  if(item.id===active){
   const marker=document.createElement('em')
   marker.textContent='当前'
   label.append(marker)
  }
  return label
 }
 function hint(){
  if(!desktop)return message('请在 Mac 版 FP2 Studio 中导入固件。')
  if(!writable)return message('当前窗口无法写入固件库。')
  message('各副本独立保存设置，共用虚拟 SD 卡和内置存储。重新打开应用时使用内置固件。')
 }
 async function load(id){
  controls('load')
  message('正在读取固件库…')
  try{
   const response=await fetch('/api/firmware',{cache:'no-store',signal:AbortSignal.timeout(8000)})
   if(!response.ok)throw Error()
   const data=await response.json()
   update(data.active)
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
  if(busy!=='import')return
  const result=e.detail
  if(result.item)return load(result.item.id)
  controls()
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
