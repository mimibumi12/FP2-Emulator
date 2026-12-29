// node tests/firmware_ui.cjs. Exercise the Studio UI in WebKit with local
// fixtures in place of the native picker and API. No user settings or camera.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname,__dirname+'/../.checks']}))
const {join,extname}=require('node:path')
const assert=require('node:assert/strict')
const root=join(__dirname,'..')
const stock={id:'builtin',name:'FP2 1.01',custom:false,changed:[]}
const custom={id:'f3a04a31'.repeat(8),name:'FP2 1.01 <img> 菜单测试',custom:true,changed:['1002']}
async function test(browser){
 const page=await browser.newPage({viewport:{width:810,height:570}})
 page.setDefaultTimeout(12000)
 const errors=[],requests=[],items=[stock]
 let active='builtin',deny=false,recording=false,release
 page.on('pageerror',e=>errors.push(e))
 await page.addInitScript(()=>{
  window.picks=[]
  window.webkit={messageHandlers:{desktop:{postMessage:m=>window.picks.push(m)}}}
 })
 await page.route('http://127.0.0.1:4242/**',async route=>{
  const req=route.request(),path=new URL(req.url()).pathname
  if(req.method()==='POST')requests.push([path,req.postData()])
  if(path==='/api/display'){
   const info={state:'running',firmware:active,frame:1,sdExchange:active==='builtin',source:'chart',storage:'sd'}
   if(!req.url().includes('after=1'))return route.fulfill({
    headers:{'X-FP2-State':JSON.stringify(info)},body:Buffer.alloc(1024*682*4)
   })
   return route.fulfill({json:info})
  }
  if(path==='/api/card')return route.fulfill({json:{recording,elapsed:5}})
  if(path==='/api/firmware'){
   if(req.method()==='GET')return route.fulfill({json:{items,active,writable:true}})
   if(deny)return route.fulfill({status:409,json:{error:'固件校验未通过'}})
   await new Promise(done=>release=done)
   active=req.postData()
   return route.fulfill({json:{state:'starting'}})
  }
  if(path.startsWith('/api/'))return route.fulfill({status:404})
  const file=path==='/model.glb'?join(root,'model.glb'):join(root,'web',path==='/'?'index.html':path)
  const contentType={'.html':'text/html','.css':'text/css','.js':'text/javascript','.glb':'model/gltf-binary'}[extname(file)]
  return route.fulfill({path:file,contentType})
 })
 await page.goto('http://127.0.0.1:4242/')
 const click=id=>page.click('#'+id)
 const result=detail=>page.evaluate(detail=>dispatchEvent(new CustomEvent('firmware-import',{detail})),detail)
 const dialog=page.locator('#firmwarePanel'),switcher=page.locator('#switchFirmware')
 await page.waitForSelector('body[data-state=running]')
 await click('firmware')
 await page.waitForSelector('#firmwareList input:checked')
 assert(await switcher.isDisabled())
 assert.match(await dialog.innerText(),/01_main\.bin.*resources\/3004/)
 await click('importFirmware')
 assert.equal(await page.evaluate(()=>window.picks.join('')),'firmware')
 await page.keyboard.press('Escape')
 assert(await dialog.isVisible())
 await result({cancelled:true})
 assert(await page.isEnabled('#importFirmware'))
 await click('importFirmware')
 await result({error:'不支持的文件'})
 assert.equal(await page.textContent('#firmwareNotice'),'不支持的文件')
 await click('importFirmware')
 items.push(custom)
 await result({item:custom})
 await page.waitForSelector('#switchFirmware:enabled')
 assert.equal(await page.locator('#firmwareList img').count(),0)
 assert.equal(await page.locator('input:checked').inputValue(),custom.id)
 assert.deepEqual(requests,[])
 if(process.argv.includes('--preview')){
  const out=join(require('node:fs').mkdtempSync('/private/tmp/fp2-ui-'),'panel.png')
  await page.screenshot({path:out})
  console.log(out)
 }
 deny=true
 await switcher.click()
 await page.waitForSelector('#firmwareNotice.error')
 assert.equal(await page.textContent('#firmwareNotice'),'固件校验未通过')
 assert.equal(active,'builtin')
 deny=false
 async function toggle(id){
  await switcher.click()
  for(let i=0;!release&&i<100;i++)await page.waitForTimeout(20)
  assert(release)
  assert(await switcher.isDisabled())
  await page.keyboard.press('Escape')
  assert(await dialog.isVisible())
  await page.evaluate(()=>{for(const s of ['#restart','#switchFirmware','[data-key="MENU"]'])document.querySelector(s).click()})
  release();release=null
  await dialog.waitFor({state:'hidden'})
  assert.equal(active,id)
  await page.waitForSelector('body[data-state=running]')
 }
 await toggle(custom.id)
 assert.equal(await page.textContent('#version'),'FW f3a04a31')
 await page.waitForFunction(()=>document.querySelector('#sdHint')?.textContent.includes('需重启'))
 await click('firmware')
 await page.locator('#firmwareList label').first().click()
 assert.equal(await switcher.textContent(),'切回默认并重启')
 await toggle('builtin')
 assert.equal(await page.textContent('#version'),'FW 1.01')
 await page.waitForFunction(()=>document.querySelector('#sdHint')?.textContent.includes('自动更新'))
 recording=true
 await page.reload()
 await page.waitForSelector('#recording')
 await click('firmware')
 await click('restart')
 assert(await dialog.isHidden())
 assert.equal(await page.textContent('#toast'),'请先结束录像')
 assert.deepEqual(requests,[custom.id,custom.id,'builtin'].map(id=>['/api/firmware',id]))
 assert.deepEqual(errors,[])
 console.log('OK · 固件导入、取消、错误、切换、防重复、回退、录像保护')
}
;(async()=>{
 const browser=await webkit.launch()
 try{await test(browser)}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
