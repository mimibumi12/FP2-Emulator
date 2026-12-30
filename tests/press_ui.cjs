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
  window.contacts=[]
  const decode=AudioContext.prototype.decodeAudioData
  AudioContext.prototype.decodeAudioData=async function(data){
   await new Promise(resolve=>setTimeout(resolve,180))
   return decode.call(this,data)
  }
  const connect=AudioNode.prototype.connect
  const levels=new WeakMap()
  AudioBufferSourceNode.prototype.connect=function(target,...args){
   levels.set(this,target instanceof GainNode?target.gain.value:1)
   return connect.call(this,target,...args)
  }
  const start=AudioBufferSourceNode.prototype.start
  AudioBufferSourceNode.prototype.start=function(when,offset,duration){
   const bank=this.buffer
   const sample=Math.round(offset*bank.sampleRate)
   const stop=sample+Math.round(duration*bank.sampleRate)
   const audible=bank.getChannelData(0).subarray(sample,stop).some(x=>Math.abs(x)>.001)
   const slot=Math.round(offset/.192)
   const long=slot>=17&&slot<=19||slot>=72&&slot<=78
   const tailStart=long ? .055 : slot<17 ? .015 : .020
   const tail=bank.getChannelData(0).subarray(sample+Math.round(tailStart*bank.sampleRate),stop)
   contacts.push({slot,audible,when,duration,level:levels.get(this),tail:tail.some(x=>Math.abs(x)>.0001)})
   return start.apply(this,arguments)
  }
  window.fetch=(url,options)=>{
   if(options?.method==='POST')events.push(url==='/api/key'?options.body:url)
   return fetch(url,options)
  }
 })
 await page.route('http://127.0.0.1:4242/**',async route=>{
  const path=new URL(route.request().url()).pathname
  if(path==='/api/display')return route.fulfill({json:{state:'running',firmware:'builtin',frame:0}})
  if(path==='/api/sd')return route.fulfill({json:{entries:[],exports:[],writable:true,native:true}})
  if(path.startsWith('/api/'))return route.fulfill({json:{}})
  const file=path==='/model.glb'?join(root,'model.glb'):join(root,'web',path==='/'?'index.html':path)
  const contentType={'.html':'text/html','.css':'text/css','.js':'text/javascript','.glb':'model/gltf-binary','.wav':'audio/wav'}[extname(file)]
  if(path==='/app.js')return route.fulfill({contentType,body:readFileSync(file,'utf8')+`
   window.test={
    ready:()=>width===innerWidth&&loaded&&!dirty&&state==='running'&&Math.abs(yaw-ty)<.0001&&Math.abs(pitch-tp)<.0001&&zoom===targetZoom,
    xy:(name,x,y,z=0)=>{
     const item=pieces.get(name)
     const view=pose==='lcd'&&item.normal.y===1?topCamera:camera
     const pt=item.joint.getWorldPosition(V()).add(V(x,y,z)).project(view)
     const px=(1+pt.x)*width/2,py=(1-pt.y)*height/2
     return [px,py,pointing(px,py)]
    },
    // Pitch leaves the horizontal screen axis unchanged at fixed yaw.
    // Measure the projected glass itself, not just the camera radius.
    tilt:degrees=>moveScreen(T.MathUtils.degToRad(degrees)),
    glassWidth:()=>{
     const edge=x=>lcd.localToWorld(V(x,0,0)).project(camera).x
     return (edge(.0334)-edge(-.0334))*width/2
    },
    wheel:()=>{
     const p=pieces.get('DIAL_REAR')
     const v=V(0,0,1).applyQuaternion(p.joint.quaternion)
     return [p.amount,8*v.x-3*v.y,3*v.x+8*v.y]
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
 const sounds=()=>page.evaluate(()=>contacts.splice(0))
 const menu=await pos('MENU')
 await press(menu)
 await expect('m') // must be sent before release
 await mouse.move(menu[0]-55,menu[1]+35)
 await mouse.up()
 await expect()
 await page.waitForFunction(()=>contacts.length===2,null,{timeout:3000})
 const first=await sounds()
 assert.deepEqual(first.map(s=>s.slot),[52,53])
 assert(first.every(s=>s.audible&&s.tail&&s.duration===.192))
 assert(first[1].when-first[0].when>.035)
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
 const keys=await sounds()
 assert.deepEqual(keys.map(s=>s.slot),[54,55,36,37,56,57,60,61,64,65,66,67,48,49,44,45])
 assert(keys.slice(0,-2).every(s=>s.level===1))
 const checkDirection=events=>assert(events.length===2&&events.every(s=>Math.abs(20*Math.log10(s.level)+3)<.01))
 checkDirection(keys.slice(-2))
 await press(right)
 await mouse.move(...await pos('DIAL_REAR',0,-9,'DOWN'),{steps:9})
 await mouse.up()
 assert.equal((await page.evaluate(()=>test.flush())).join(''),'DDDDDD')
 const rear=await sounds()
 assert.deepEqual(rear.map(s=>s.slot),[10,11,12,13,14,15])
 assert(rear.every((s,i)=>s.audible&&s.level===1&&s.tail&&(!i||s.when>=rear[i-1].when+.0139)))
 const wheel=await pos('DIAL_REAR',8,3,'RIGHT')
 await press(wheel)
 await page.waitForTimeout(180)
 const [amount,depth,side]=await page.evaluate(()=>test.wheel())
 assert.ok(amount>.95&&depth>.35&&Math.abs(side)<.04,JSON.stringify({amount,depth,side}))
 await mouse.up()
 await expect('r')
 checkDirection(await sounds())
 async function pitchSweep(){
  const span=()=>page.evaluate(()=>test.glassWidth())
  const widths=[await span()]
  await press([90,410])
  for(const y of [665,495,310,110,410]){
   await mouse.move(90,y,{steps:3})
   await ready()
   widths.push(await span())
  }
  await mouse.up()
  await expect()
  assert.equal(await page.getAttribute('body','data-view'),'free')
  console.log('LCD width in CSS pixels',widths.map(w=>w.toFixed(3)).join(', '))
  assert(Math.max(...widths)-Math.min(...widths)<.01,'Pitch changed the projected width')
  return widths[0]
 }
 const normal=await pitchSweep()
 await page.click('#plus')
 await page.waitForFunction(()=>document.querySelector('#fit').textContent==='115%')
 await ready()
 const enlarged=await pitchSweep()
 assert(Math.abs(enlarged/normal-1.15)<.001)
 await page.click('#fit')
 await ready()
 const tilt=degrees=>page.evaluate(v=>test.tilt(v),degrees)
 await sounds()
 await tilt(45)
 await tilt(55)
 await page.click('button[data-view=lcd]')
 await page.click('button[data-view=lcd]')
 assert.deepEqual((await sounds()).map(s=>s.slot),[72])
 await tilt(45)
 await ready()
 await pitchSweep()
 await tilt(0)
 await tilt(0)
 await ready()
 assert.deepEqual((await sounds()).map(s=>s.slot),[75])
 await page.click('button[data-view=front]')
 await ready()
 await mouse.click(...await pos('LENS_RELEASE'))
 assert.deepEqual((await sounds()).map(s=>s.slot),[70,71])
 await expect()
 await page.click('button[data-view=top]')
 await ready()
 // Quarter turns in both directions around the shutter.
 await sounds()
 const top=await pos('DIAL_TOP',10)
 const bottom=await pos('DIAL_TOP',0,0,'DIAL_TOP',10)
 for(const [a,b,code] of [[top,bottom,'R'],[bottom,top,'L']]){
  await press(a)
  await mouse.move(...b,{steps:9})
  await mouse.up()
  assert.equal((await page.evaluate(()=>test.flush())).join(''),code.repeat(6))
 }
 const front=await sounds()
 assert.equal(front.length,12)
 assert(front.every(s=>s.audible&&s.slot>=0&&s.slot<10))
 await mouse.click(...await pos('SHUTTER'))
 await expect('h')
 assert.deepEqual((await sounds()).map(s=>s.slot),[20,21])
 for(const name of ['REC','MODE_SWITCH','POWER']){
  await press(await pos(name))
  await expect()
  await page.evaluate(()=>test.cancel())
  await mouse.up()
  await expect()
 }
 assert.deepEqual((await sounds()).map(s=>s.slot),[26,27])
 await page.click('button[data-view=lcd]')
 await ready()
 assert.equal(await page.locator('#markers,#guide').count(),0)
 for(const width of [810,1280]){
  await page.setViewportSize({width,height:width===810?570:820})
  await ready()
  const [,shutterY]=await pos('SHUTTER')
  const [,menuY]=await pos('MENU')
  assert(shutterY<menuY)
  await mouse.click(...await pos('MENU'))
  await expect('m')
  await sounds()
  await mouse.click(...await pos('MODE_SWITCH'))
  await expect(width===810?'X':'Y')
  const lever=await sounds()
  assert.deepEqual(lever.map(s=>s.slot),[width===810?17:19])
  assert(lever[0].tail)
  await press(await pos('DIAL_TOP',10))
  await mouse.move(...await pos('DIAL_TOP',0,0,'DIAL_TOP',10),{steps:9})
  await mouse.up()
  assert.equal((await page.evaluate(()=>test.flush())).join(''),'RRRRRR')
  await mouse.click(...await pos('DIAL_REAR',0,9,'UP'))
  await expect('u')
 }
 assert.equal(await page.locator('#remote,[data-key]').count(),0)
 for(const [key,code] of Object.entries({MENU:'m',PLAY:'p',DISPLAY:'i',COLOR:'c',OK:'o'})){
  await press(await pos(key))
  if(key==='OK')await expect()
  else await expect(code)
  await mouse.up()
  if(key==='OK')await expect(code)
  else await expect()
  await page.touchscreen.tap(...await pos(key))
  await expect(code)
 }
 await mouse.click(...await pos('MENU'),{button:'right'})
 await expect()
 await page.click('button[data-view=lcd]')
 await ready()
 await pos('SHUTTER')
 assert(await page.isDisabled('#card'))
 assert.equal(await page.locator('#tilt,#degrees').count(),0)
 assert(await page.evaluate(()=>!document.dispatchEvent(new MouseEvent('contextmenu',{cancelable:true}))))
 assert.deepEqual(errors,[])
 console.log('OK · 按下即发、取消、确认、拨轮、转动机身、双视图按键、触屏与右键、实录音效分配与时序')
}
;(async()=>{
 const browser=await webkit.launch()
 try{await test(browser)}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
