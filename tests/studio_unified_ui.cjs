// Check one firmware manager before and after the on-camera update.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname,__dirname+'/../.checks']}))
const {join,resolve,extname}=require('node:path')
const assert=require('node:assert/strict')
const root=resolve(process.argv[2],'Contents/Resources/Runtime')
async function run(browser){
 const page=await browser.newPage({viewport:{width:810,height:570}})
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 await page.addInitScript(()=>{
  window.requests=[]
  window.webkit={messageHandlers:{desktop:{postMessage:m=>window.requests.push(m)}}}
 })
 await page.route('http://127.0.0.1:*/**',route=>{
  const {port,pathname:path}=new URL(route.request().url())
  const lab=port==='4243'
  const version=lab?'1.01.3290 · 9:8':'1.01.3288'
  if(path==='/api/display')return route.fulfill({json:{firmwareVersion:version,firmware:'builtin',frame:1,state:'running',nativeStill:true,live:true,sdExchange:true,storage:'sd'}})
  if(path==='/api/card')return route.fulfill({json:{recording:false,items:[]}})
  if(path==='/api/firmware')return route.fulfill({json:{active:'builtin',writable:true,items:[{id:'builtin',name:'FP2 '+version,version,installed:true}]}})
  if(path.startsWith('/api/'))return route.fulfill({status:404})
  const file=path==='/model.glb'?join(root,'model.glb'):join(root,'web',path==='/'?'index.html':path)
  const contentType={'.html':'text/html','.css':'text/css','.js':'text/javascript','.glb':'model/gltf-binary'}[extname(file)]
  return route.fulfill({path:file,contentType})
 })
 for(const lab of [false,true]){
  const version=lab?'1.01.3290 · 9:8':'1.01.3288'
  await page.goto('http://127.0.0.1:'+(lab?4243:4242)+'/')
  await page.waitForSelector('body[data-state=running]')
  await page.click('#firmware')
  await page.waitForSelector('#importFirmware:enabled')
  assert.equal(await page.locator('#switchMode,#studioModes').count(),0)
  assert.equal(await page.textContent('#firmware span'),'固件')
  assert.equal(await page.textContent('#firmwareList strong'),'FP2 '+version)
  assert.equal(await page.isVisible('#switchFirmware'),false)
  assert.doesNotMatch(await page.innerText('#firmwarePanel'),/普通模式|实验模式|进入固件实验|返回普通模式/)
  for(const width of [810,980,1340]){
   await page.setViewportSize({width,height:width===810?570:820})
   assert(await page.evaluate(()=>{
    const tools=document.querySelector('.tools').getBoundingClientRect()
    const status=document.querySelector('.status').getBoundingClientRect()
    const panel=document.querySelector('#firmwarePanel')
    return status.right<=tools.left+1&&tools.right<=innerWidth&&panel.scrollWidth===panel.clientWidth&&panel.scrollHeight===panel.clientHeight
   }),String(width))
  }
  if(process.argv[3])await page.locator('#firmwarePanel').screenshot({path:join(process.argv[3],lab?'updated.png':'factory.png')})
  await page.click('#importFirmware')
  assert.deepEqual(await page.evaluate(()=>window.requests),['firmware'])
 }
 assert.deepEqual(errors,[])
 console.log('PASS single camera before and after update, firmware import and layout at three widths')
}
;(async()=>{const browser=await webkit.launch()
 try{await run(browser)}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
