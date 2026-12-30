// WebKit + real GLB and pointer handling. Exercise a powered-off camera
// without starting QEMU or touching the user's installed system or media.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname,__dirname+'/../.checks']}))
const {join,extname,resolve}=require('node:path')
const {readFileSync}=require('node:fs')
const assert=require('node:assert/strict')
const root=process.argv[2]?resolve(process.argv[2],'Contents/Resources/Runtime'):resolve(__dirname,'..')
async function check(browser){
 const page=await browser.newPage({viewport:{width:1280,height:840}})
 const errors=[],requests=[]
 page.setDefaultTimeout(9500)
 await page.addInitScript(()=>{
  window.cues=[]
  const play=AudioBufferSourceNode.prototype.start
  AudioBufferSourceNode.prototype.start=function(when,offset){
   if(offset>=103*.192)cues.push(Math.round(offset/.192))
   return play.apply(this,arguments)
  }
 })
 page.on('pageerror',e=>errors.push(e.message))
 await page.route('http://127.0.0.1:4242/**',async route=>{
  const req=route.request(),path=new URL(req.url()).pathname
  if(req.method()==='POST'){
   requests.push([path,req.postData()])
   return route.fulfill({json:{state:'stopped'}})
  }
  if(path==='/api/display')return route.fulfill({json:{state:'stopped',firmware:'builtin',frame:0}})
  if(path.startsWith('/api/'))return route.fulfill({json:{}})
  const file=path==='/model.glb'?join(root,'model.glb'):join(root,'web',path==='/'?'index.html':path)
  const contentType={'.html':'text/html','.css':'text/css','.js':'text/javascript','.glb':'model/gltf-binary','.wav':'audio/wav'}[extname(file)]
  if(path==='/app.js')return route.fulfill({contentType,body:readFileSync(file,'utf8')+`
   window.probe={
    ready:()=>loaded&&state==='stopped',
    aim:(a,b)=>{yaw=ty=a;pitch=tp=b;dirty=true},
    xy:([x,y,z])=>{
     const v=model.getObjectByName('Battery compartment').localToWorld(V(x,y,z)).project(camera)
     const u=(1+v.x)*width/2,w=(1-v.y)*height/2
     return [u,w,pointing(u,w)]
    },
    films:()=>model.getObjectByName('Battery pack').children
     .filter(m=>m.material.map).map(m=>[new URL(m.material.map.image.src).pathname,Math.sign(m.position.y)]),
    clip:()=>{
     const tab=model.getObjectByName('Battery release')
     return [tab.children.length,tab.children[0].material.name]
    },
    snapshot:()=>[battery.fraction(),model.getObjectByName('Battery hinge').rotation.y,model.getObjectByName('Battery pack').position.toArray()],
    orbit:()=>[yaw,pitch,zoom],
    attitude:name=>model.getObjectByName(name).getWorldQuaternion(new T.Quaternion()).toArray(),
    sd:()=>model.getObjectByName('SD card').position.z,
    sdParked:()=>battery.cardParked(),
    near:()=>battery.aligned(),
    parked:(name='Battery pack')=>{
     const pack=model.getObjectByName(name)
     const pt=pack.getWorldPosition(V()).project(camera)
     const x=(1+pt.x)*width/2,y=(1-pt.y)*height/2
     return [x,y,pointing(x,y)]
    },
    removed:()=>!batteryPresent&&battery.fraction()===1&&model.getObjectByName('Battery pack').scale.x<.85,
    cancel:()=>canvas.dispatchEvent(new PointerEvent('pointercancel',{pointerId:press.id}))
   }
  `})
  return route.fulfill({path:file,contentType})
 })
 await page.goto('http://127.0.0.1:4242/')
 await page.waitForFunction(()=>window.probe?.ready())
 const aim=async(a,b)=>{
  await page.evaluate(([a,b])=>probe.aim(a,b),[a,b])
  await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
 }
 const snapshot=()=>page.evaluate(()=>probe.snapshot())
 const pos=async(point,key)=>{
  const [x,y,hit]=await page.evaluate(pt=>probe.xy(pt),point)
  if(key)assert.equal(hit,'BATTERY_'+key,JSON.stringify({point,hit}))
  else assert(!hit.startsWith('BATTERY_'),JSON.stringify({point,hit}))
  return [x,y]
 }
 const lock=[57.6,4.75,34.5],tab=[32.7,6.9,31],cell=[46,-2,30]
 for(const [a,b] of [[0,0],[0,1.57],[Math.PI,0],[Math.PI/2,0]]){
  await aim(a,b)
  await pos(lock)
 }
 await aim(0,-1.568)
 const mouse=page.mouse
 await page.waitForFunction(()=>probe.films().length===2)
 assert.deepEqual(await page.evaluate(()=>probe.films()),[['/bp91.png',-1],['/bp91-back.png',1]])
 assert.equal(await page.locator('.magnifier:visible').count(),0)
 const inspect=async(name,selector)=>{
  const orbit=await page.evaluate(()=>probe.orbit())
  const [x,y]=await page.evaluate(n=>probe.parked(n),name)
  const count=requests.length
  await mouse.move(x,y)
  await mouse.wheel(0,-110)
  await page.waitForSelector('#inspect[open]',{timeout:2200})
  const status=page.locator('#inspectFit')
  await mouse.move(640,406)
  await mouse.down();await mouse.move(658,585,{steps:8});await mouse.up()
  await mouse.wheel(0,-140)
  await page.waitForFunction(()=>parseInt(document.querySelector('#inspectFit').textContent)>100)
  await page.click('#inspectPlus')
  assert(parseInt(await status.textContent())>100)
  await page.click('#inspectFit')
  assert.equal(await status.textContent(),'100%')
  await page.keyboard.press('Escape')
  assert(await page.evaluate(()=>document.querySelector('#inspect').classList.contains('returning')))
  await page.waitForSelector('#inspect[open]',{state:'detached'})
  await page.waitForTimeout(320)
  await page.click(selector)
  await page.waitForSelector('#inspect[open]')
  await mouse.click(23,116)
  await page.waitForFunction(()=>!document.querySelector('#inspect').open)
  await page.waitForTimeout(320)
  await page.click(selector)
  await page.click('#inspectClose')
  await page.waitForFunction(()=>!document.querySelector('#inspect').open)
  assert.deepEqual(await page.evaluate(()=>probe.orbit()),orbit)
  assert.equal(requests.length,count)
 }
 const dragPart=async(name,target,commit=true)=>{
  const [x,y]=await page.evaluate(n=>probe.parked(n),name)
  const [u,v]=await page.evaluate(pt=>probe.xy(pt),target)
  const count=requests.length
  await mouse.move(x,y)
  await mouse.down()
  await mouse.move(u,v,{steps:10})
  await page.waitForTimeout(170)
  assert.equal(await page.evaluate(()=>probe.near()),commit)
  assert.equal(requests.length,count,'hover must not engage contacts')
  if(commit){
   await mouse.move(305,120,{steps:4})
   assert(!await page.evaluate(()=>probe.near()))
   await mouse.move(u,v,{steps:5})
   assert(await page.evaluate(()=>probe.near()))
  }
  await mouse.up()
  if(!commit)await page.waitForTimeout(300)
 }
 const [x,y]=await pos(lock,'LOCK')
 const initial=await snapshot()
 for(const cancel of [true,false]){
  await mouse.move(x,y)
  await mouse.down()
  await mouse.move(x-24,y,{steps:4})
  assert.equal((await snapshot())[0],1)
  if(cancel)await page.evaluate(()=>probe.cancel())
  await mouse.up()
  if(cancel){
   await page.waitForFunction(()=>probe.snapshot()[0]===0)
   assert.deepEqual(await snapshot(),initial)
  }
 }
 await page.waitForFunction(()=>Math.abs(probe.snapshot()[1]+95*Math.PI/180)<1e-6)
 const open=await snapshot()
 assert.deepEqual(await page.evaluate(()=>probe.clip()),[1,'Battery catch'])
 // The dark guide between the SD slot and the retainer stays exposed.
 await pos([37.48,9,30.87])
 const sd=[50.1,9.94,30.45]
 const tapCard=async()=>mouse.click(...await pos(sd,'SD'))
 await mouse.move(...await pos(sd,'SD'))
 await mouse.down()
 await page.waitForFunction(()=>probe.sd()<13.30)
 await page.evaluate(()=>probe.cancel())
 await mouse.up()
 await page.waitForFunction(()=>probe.sd()===14.47)
 assert.equal(requests.length,0)
 await tapCard()
 await page.waitForFunction(()=>probe.sd()===14.47+6.32)
 await tapCard()
 await page.waitForFunction(()=>probe.sdParked())
 for(const [width,height] of [[810,570],[680,510],[1280,840]]){
  await page.setViewportSize({width,height})
  await aim(.1,.2)
  assert(await page.evaluate(()=>{
   const [x,y,key]=probe.parked('SD card')
   return key==='BATTERY_SD'&&document.elementFromPoint(x,y)===document.querySelector('#scene')
  }),String(width))
 }
 await aim(0,-1.568)
 const [cx,cy,cardHit]=await page.evaluate(()=>probe.parked('SD card'))
 assert(cx<230&&cardHit==='BATTERY_SD')
 await mouse.click(cx,cy)
 await page.waitForSelector('#inspect[open]',{timeout:1800})
 await page.keyboard.press('Escape')
 await page.waitForSelector('#inspect[open]',{state:'detached'})
 await inspect('SD card','#inspectSD')
 await dragPart('SD card',cell,false)
 await dragPart('SD card',sd)
 await page.waitForFunction(()=>probe.sd()===14.47)
 await page.waitForFunction(()=>cues.length===5)
 assert.deepEqual(await page.evaluate(()=>cues),[103,104,106,109,112])
 assert.deepEqual(requests.splice(0),[['/api/sd-contact','0'],['/api/sd-contact','1']])
 console.log('PASS SD push, cancel, pop, extract, flip, seat, 5 recorded cues, 2 contact edges')
 await pos(cell,'PACK')
 await aim(0,0)
 await pos([20,-3,46],'DOOR')
 await aim(0,-1.568)
 await mouse.click(...await pos(tab,'RELEASE'))
 await page.waitForFunction(()=>probe.snapshot()[2][2]===12.22)
 await mouse.click(...await pos(cell,'PACK'))
 await page.waitForFunction(()=>probe.removed())
 await page.waitForTimeout(550)
 await pos(cell,'PACK')
 for(const [a,b] of [[0,-1.568],[0,0],[0,1.57],[2.3,-.1]]){
  await aim(a,b)
  const [px,py,hit]=await page.evaluate(()=>probe.parked())
  assert(px<230&&py<480&&hit==='BATTERY_PACK',JSON.stringify([px,py,hit]))
 }
 await pos(cell)
 await aim(0,-1.568)
 const xy=await page.evaluate(()=>probe.parked())
 await mouse.click(...await pos(cell,'PACK'))
 await page.waitForTimeout(280)
 assert.equal(requests.length,1,'clicking empty compartment cannot insert')
 await mouse.click(xy[0],xy[1])
 await page.waitForSelector('#inspect[open]')
 await mouse.move(430,400);await mouse.down();await mouse.move(992,405,{steps:12});await mouse.up()
 await page.keyboard.press('Escape')
 await page.waitForSelector('#inspect[open]',{state:'detached'})
 assert.equal(requests.length,1,'rotating in close-up cannot insert')
 await inspect('Battery pack','#inspectPack')
 await dragPart('Battery pack',sd,false)
 await dragPart('Battery pack',cell)
 console.log('PASS independent close-up, no click insertion, snap, move away, release')
 await page.waitForFunction(()=>Math.abs(probe.snapshot()[2][2]-3.82)<.0001)
 await page.waitForTimeout(150)
 assert.deepEqual(await snapshot(),open)
 await mouse.click(...await pos([19,-3,63],'DOOR'))
 await page.waitForFunction(()=>probe.snapshot()[0]===0)
 assert.deepEqual(await snapshot(),initial)
 assert.equal(await page.textContent('.brand small'),'作者 mimibumi')
 assert.deepEqual(errors,[])
 assert.deepEqual(requests,[['/api/battery','00'],['/api/battery','10']])
 console.log('PASS battery visibility, latch drag and cancel, open, eject, remove, insert, close, no firmware IO')
}
;(async()=>{
 const browser=await webkit.launch()
 try{await check(browser)}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
