import en from './en.js'

const button=document.getElementById('language')
const host=window.webkit?.messageHandlers?.desktop
const key='fp2.language'
let saved=window.fp2Language
try{saved=localStorage.getItem(key)||saved}catch{}
export let english=saved==='en'
export function t(source){
 if(!english||!source||typeof source!=='string')return source
 if(Object.hasOwn(en,source))return en[source]
 if(source.endsWith('。')&&Object.hasOwn(en,source.slice(0,-1)))return en[source.slice(0,-1)]
 if(!/[一-龥]/.test(source))return source
 return source
  .replace(/^FP2 分段 ([0-9A-F]+) 校验失败。$/,'Checksum failed for FP2 component $1.')
  .replace(/^FP2 分段 (\d+) 的编号或长度无效。$/,'Invalid index or size for FP2 component $1.')
  .replace(/^请选择完整固件 (.+)，开源代码 ZIP 无法启动相机。$/,'Choose the complete $1 firmware. The source ZIP cannot boot the camera.')
  .replace(/^请选择适马 FP2 原厂完整固件 (.+)。$/,'Choose the complete original FP2 firmware $1.')
  .replace(/^固件大小不符。请使用完整的 (.+)。$/,'Wrong firmware size. Choose the complete $1 file.')
  .replace(/^固件校验失败。.*仅支持 FP2 (.+) 原厂完整固件。$/,'Verification failed. This file size requires the original FP2 $1 package.')
  .replace(/^(.+) 的文件类型或大小不符合 FP2 1.01。$/,'$1 has the wrong file type or size for FP2 1.01.')
  .replace(/^(.+) 的剪辑编号已用尽。$/,'No clip numbers left for $1.')
  .replace(/^(.+).bin 校验失败，文件已变化或损坏。$/,'Verification failed for $1.bin. The file has changed or is damaged.')
}

// Bind only the original UI text and accessibility attributes, before
// controls create SVGs or populate the dialogs with the user's file names.
const bindings=[]
const walker=document.createTreeWalker(document,NodeFilter.SHOW_TEXT)
while(walker.nextNode()){
 const node=walker.currentNode,raw=node.data,source=raw.trim()
 if(Object.hasOwn(en,source))bindings.push(()=>{if(node.isConnected)node.data=raw.replace(source,t(source))})
}
for(const element of document.querySelectorAll('[title],[aria-label]')){
 for(const name of ['title','aria-label']){
  const source=element.getAttribute(name)
  if(source&&Object.hasOwn(en,source))bindings.push(()=>element.setAttribute(name,t(source)))
 }
}
function apply(){
 document.documentElement.lang=english?'en':'zh-CN'
 for(const render of bindings)render()
 button.textContent=english?'中文':'EN'
 button.title=english?'切换为简体中文':'Switch to English'
 button.setAttribute('aria-label',button.title)
 button.lang=english?'zh-CN':'en'
}
apply()
button.onclick=()=>{
 english=!english
 apply()
 const value=document.documentElement.lang
 try{localStorage.setItem(key,value)}catch{}
 host?.postMessage('language:'+value)
 window.dispatchEvent(new Event('studio-language'))
}
