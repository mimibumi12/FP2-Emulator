// WebKit, isolated storage, real UI. Switching language must never issue camera commands.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname+'/../.checks']}))
const {join,resolve,extname}=require('node:path')
const assert=require('node:assert/strict')
const root=process.argv[2]?resolve(process.argv[2],'Contents/Resources/Runtime'):resolve(__dirname,'..')
async function test(browser){
 const page=await browser.newPage({viewport:{width:1280,height:840}})
 const errors=[],posts=[]
 page.on('pageerror',e=>errors.push(e.message))
 page.setDefaultTimeout(6500)
 await page.addInitScript(()=>{
  window.messages=[]
  window.webkit={messageHandlers:{desktop:{postMessage:value=>messages.push(value)}}}
 })
 let display={state:'running',firmware:'builtin',firmwareVersion:'1.01.3288',frame:0,live:true,source:'chart',storage:'internal',look:'标准'}
 await page.route('http://127.0.0.1:4242/**',async route=>{
  const req=route.request(),path=new URL(req.url()).pathname
  if(req.method()==='POST')posts.push(path)
  if(path==='/api/display')return route.fulfill({json:display})
  if(path==='/api/firmware')return route.fulfill({json:{active:'builtin',writable:true,items:[{name:'FP2 1.01',installed:true,id:'builtin'}]}})
  if(path==='/api/sd')return route.fulfill({json:{native:true,writable:true,exports:[{}],entries:[{name:'个人素材',folder:true}]}})
  if(path.startsWith('/api/'))return route.fulfill({json:{}})
  const file=path==='/model.glb'?join(root,'model.glb'):join(root,'web',path==='/'?'index.html':path)
  const contentType={'.html':'text/html','.css':'text/css','.js':'text/javascript','.glb':'model/gltf-binary','.wav':'audio/wav','.png':'image/png'}[extname(file)]
  return route.fulfill({path:file,contentType})
 })
 const ready=async()=>{await page.waitForSelector('#loading',{state:'hidden'});await page.waitForSelector('body[data-state=running]')}
 const checkEnglish=async()=>{
  const found=await page.evaluate(()=>[...document.querySelectorAll('body *:not(#language)')].flatMap(el=>[
   ...[...el.childNodes].filter(n=>n.nodeType===3).map(n=>n.data),el.title,el.getAttribute('aria-label')
  ]).filter(s=>typeof s==='string'&&/[\u3400-\u9fff]/u.test(s)&&s!=='个人素材'))
  assert.deepEqual(found,[])
 }
 const shot=async name=>{if(process.argv[3])await page.screenshot({path:join(process.argv[3],name+'.jpg'),quality:91})}
 await page.goto('http://127.0.0.1:4242/')
 await ready()
 assert.equal(await page.textContent('#state'),'运行中')
 await page.hover('.cardTool')
 await page.waitForSelector('#cardHint:visible')
 assert.equal(await page.textContent('#cardHint'),'取出 SD 卡后查看目录')
 await shot('zh')
 await page.click('#language',{timeout:1500})
 assert.equal(await page.getAttribute('html','lang'),'en')
 await checkEnglish()
 assert.deepEqual(await page.evaluate(()=>messages),['language:en'])
 assert.equal(await page.locator('#tilt,#degrees').count(),0)
 assert(await page.evaluate(()=>!document.querySelector('#scene').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true}))))
 await shot('en')
 for(const [button,dlg,wait] of [['help','instructions',null],['firmware','firmwarePanel','#firmwareList em'],['sceneInput','scenePanel',null],['card','storagePanel','#sdEntries button']]){
  if(button==='card'){
   assert(await page.isDisabled('#card'))
   await page.hover('.cardTool')
   await page.waitForSelector('#cardHint:visible')
   assert.match(await page.innerText('#cardHint'),/Remove the SD card/)
   await shot('hover')
   display.sdPresent=false
   await page.waitForSelector('#card:enabled')
   assert(await page.isHidden('#cardHint'))
  }
  await page.click('#'+button)
  await page.waitForSelector('#'+dlg+'[open]')
  if(wait)await page.waitForSelector(wait)
  await checkEnglish()
  if(button==='card')assert.match(await page.innerText('#sdEntries'),/个人素材/)
  await shot(dlg)
  await page.keyboard.press('Escape')
 }
 await page.click('button[data-view=lcd]')
 await page.click('#language')
 assert.equal(await page.getAttribute('body','data-view'),'lcd')
 assert.equal(await page.textContent('#state'),'运行中')
 await page.click('#language')
 assert.equal(await page.getAttribute('body','data-view'),'lcd')
 assert.equal(await page.evaluate(()=>document.querySelector('button[data-view=lcd]').getBoundingClientRect().width>70),true)
 await page.reload()
 await ready()
 assert.equal(await page.getAttribute('html','lang'),'en')
 for(const width of [810,960,1024,1340]){
  await page.setViewportSize({width,height:width<900?570:800})
  await page.waitForTimeout(150)
  assert(await page.evaluate(()=>{
   const [brand,status,tools]=['.brand','.status','.tools'].map(s=>document.querySelector(s).getBoundingClientRect())
   return tools.right<=innerWidth&&tools.left>=status.right-1&&brand.right<status.left&&status.height<=21
  }),String(width))
  await shot('en'+width)
 }
 display={...display,state:'stopped',batteryPresent:false,switchOn:true}
 await page.waitForSelector('body[data-state=stopped]')
 await checkEnglish()
 await page.click('#language')
 assert.equal(await page.textContent('#state'),'未装电池')
 assert.equal(await page.textContent('.brand small'),'作者 mimibumi')
 assert.deepEqual(posts,[])
 assert.deepEqual(errors,[])
 console.log('PASS bilingual controls, dialogs, reload, dual view, battery removed and no camera commands')
}
;(async()=>{const browser=await webkit.launch();try{await test(browser)}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1})
