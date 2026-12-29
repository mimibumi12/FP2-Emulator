// WebKit + real scene geometry. Local API fixtures only, no VM or user profile.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname,__dirname+'/../.checks']}))
const {join,extname}=require('node:path')
const {readFileSync}=require('node:fs')
const assert=require('node:assert/strict')
const root=join(__dirname,'..')
async function test(browser){
 const page=await browser.newPage({viewport:{width:1280,height:820},hasTouch:true})
 const errors=[]
 page.on('pageerror',e=>errors.push(e))
 await page.addInitScript(()=>{
  const fetch=window.fetch
  window.events=[]
  window.fetch=(url,options)=>{
   if(options?.method==='POST')events.push(url==='/api/key'?options.body:url)
   return fetch(url,options)
  }
 })
 await page.route('http://127.0.0.1:4242/**',async route=>{
  const path=new URL(route.request().url()).pathname
  if(path==='/api/display')return route.fulfill({json:{state:'running',firmware:'builtin',frame:0}})
  if(path.startsWith('/api/'))return route.fulfill({json:{}})
  const file=path==='/model.glb'?join(root,'model.glb'):join(root,'web',path==='/'?'index.html':path)
  const contentType={'.html':'text/html','.css':'text/css','.js':'text/javascript','.glb':'model/gltf-binary'}[extname(file)]
  if(path==='/app.js')return route.fulfill({contentType,body:readFileSync(file,'utf8')+`
   window.test={
    ready:()=>loaded&&!dirty&&state==='running'&&Math.abs(yaw-ty)<.0001&&Math.abs(pitch-tp)<.0001,
    xy:(name,x,y,z=0)=>{
     const pt=pieces.get(name).joint.getWorldPosition(V()).add(V(x,y,z)).project(camera)
     const px=(1+pt.x)*width/2,py=(1-pt.y)*height/2
     return [px,py,pointing(px,py)]
    },
    flush:()=>queue.then(()=>events.splice(0)),
    cancel:()=>canvas.dispatchEvent(new PointerEvent('pointercancel',{pointerId:press.id}))
   }`})
  return route.fulfill({path:file,contentType})
 })
 await page.goto('http://127.0.0.1:4242/')
 const ready=()=>page.waitForFunction(()=>window.test?.ready())
 const expect=async(...expected)=>assert.deepEqual(await page.evaluate(()=>test.flush()),expected)
 const pos=async(name,x=0,y=0,hit=name,z=0)=>{
  const [px,py,target]=await page.evaluate(args=>test.xy(...args),[name,x,y,z])
  assert.equal(target,hit)
  return [px,py]
 }
 const mouse=page.mouse
 const press=async pt=>{await mouse.move(...pt);await mouse.down()}
 await ready()
 const menu=await pos('MENU')
 await press(menu)
 await expect('m') // must be sent before release
 await mouse.move(menu[0]-55,menu[1]+35)
 await mouse.up()
 await expect()
 assert.notEqual(await page.getAttribute('body','data-view'),'free')
 await press(menu)
 await page.evaluate(()=>test.cancel())
 await mouse.up()
 await expect('m')
 for(const [name,code] of Object.entries({QS:'q',MODE:'v',COLOR:'c',DISPLAY:'i',PLAY:'p'})){
  await press(await pos(name))
  await expect(code)
  await mouse.up()
  await expect()
 }
 await press(await pos('OK'))
 await expect()
 await page.evaluate(()=>test.cancel())
 await mouse.up()
 await expect()
 const right=await pos('DIAL_REAR',9,0,'RIGHT')
 await press(right)
 await expect()
 await mouse.up()
 await expect('r')
 await press(right)
 await mouse.move(...await pos('DIAL_REAR',0,-9,'DOWN'),{steps:9})
 await mouse.up()
 assert.equal((await page.evaluate(()=>test.flush())).join(''),'DDDDDD')
 await press([120,180])
 await mouse.move(180,220)
 await mouse.up()
 assert.equal(await page.getAttribute('body','data-view'),'free')
 await expect()
 await page.click('button[data-view=top]')
 await ready()
 // Quarter turns in both directions around the shutter.
 const top=await pos('DIAL_TOP',10)
 const bottom=await pos('DIAL_TOP',0,0,'DIAL_TOP',10)
 for(const [a,b,code] of [[top,bottom,'R'],[bottom,top,'L']]){
  await press(a)
  await mouse.move(...b,{steps:9})
  await mouse.up()
  assert.equal((await page.evaluate(()=>test.flush())).join(''),code.repeat(6))
 }
 await pos('SHUTTER')
 for(const name of ['REC','MODE_SWITCH','POWER']){
  await press(await pos(name))
  await expect()
  await page.evaluate(()=>test.cancel())
  await mouse.up()
  await expect()
 }
 await page.click('button[data-view=lcd]')
 for(const [key,code] of Object.entries({MENU:'m',PLAY:'p',DISPLAY:'i',COLOR:'c',UP:'u',DOWN:'d',LEFT:'l',RIGHT:'r',OK:'o'})){
  const button=page.locator('[data-key="'+key+'"]')
  const {x,y,width,height}=await button.boundingBox()
  await press([x+width/2,y+height/2])
  if(key==='OK')await expect()
  else await expect(code)
  await mouse.up()
  if(key==='OK')await expect(code)
  else await expect()
  await button.press('Enter')
  await expect(code)
  await button.press('Space')
  await expect(code)
  await button.tap()
  await expect(code)
 }
 await page.click('[data-key="MENU"]',{button:'right'})
 await expect()
 assert.deepEqual(errors,[])
 console.log('OK · 按下即发、取消、确认、拨轮、转动机身、放大按键、键盘与右键')
}
;(async()=>{
 const browser=await webkit.launch()
 try{await test(browser)}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
