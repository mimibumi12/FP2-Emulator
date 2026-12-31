// WebKit uses the actual mesh and pointer handlers. Only the board replies
// are fixtures here. The firmware USB sequence is tested separately.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname,__dirname+'/../.local/checks']}))
const {resolve,extname}=require('node:path')
const {readFileSync}=require('node:fs')
const assert=require('node:assert/strict')
const root=resolve(__dirname,'..')
async function test(browser){
 const page=await browser.newPage({viewport:{width:1280,height:820}})
 const display={state:'running',frame:0,firmware:'builtin',sdPresent:true,usbPorts:0,usbReader:false}
 const posts=[],errors=[]
 let fail=false,reads=0,displays=0
 page.setDefaultTimeout(7000)
 page.on('pageerror',e=>errors.push(e.message))
 await page.route('http://127.0.0.1:4242/**',async route=>{
  const req=route.request(),url=new URL(req.url()),path=url.pathname
  if(req.method()==='POST')posts.push([path,req.postData(),req.headers()['content-type']])
  if(path==='/api/display'){
   displays++
   return route.fulfill({json:display})
  }
  if(path==='/api/usb'){
   if(fail)return route.fulfill({status:409,json:{error:'无法切换虚拟 USB 连接。'}})
   const {port,connected}=req.postDataJSON(),bit=port===2?1:2
   if(connected)display.usbPorts|=bit
   else display.usbPorts&=~bit
   if(!(display.usbPorts&1))display.usbReader=false
   return route.fulfill({json:{usbPorts:display.usbPorts,usbReader:display.usbReader}})
  }
  if(path==='/api/sd'){
   reads++
   const entries=url.searchParams.get('dir')?[{name:'FP_00001.JPG'}]:[{name:'DCIM',folder:true}]
   // Even a stale writable root must not permit a drop in USB mode.
   return route.fulfill({json:{entries,exports:[],writable:true,native:true,size:3,filename:'FP2_V101.BIN'}})
  }
  if(path.startsWith('/api/'))return route.fulfill({json:{}})
  const file=require('./paths.cjs').resource(root,path)
  const contentType={'.html':'text/html','.css':'text/css','.js':'text/javascript','.glb':'model/gltf-binary','.wav':'audio/wav','.png':'image/png'}[extname(file)]
  if(path!=='/app.js')return route.fulfill({path:file,contentType})
  return route.fulfill({contentType,body:readFileSync(file,'utf8')+`
   window.probe={
    ready:()=>loaded&&state==='running',
    aim:a=>{changeView('free');yaw=ty=a;pitch=tp=0;dirty=true},
    xy:([x,y,z])=>{
     const p=V(x,y,z).project(camera)
     const u=(1+p.x)*width/2,v=(1-p.y)*height/2
     return [u,v,pointing(u,v)]
    },
    settled:mask=>usbPorts===mask&&!usbPending.size&&yaw===ty&&pitch===tp&&
     ['USB_10G','USB_AUX'].every((key,i)=>{
      const obj=model.getObjectByName(key)
      return mask&(1<<i)?obj.visible&&obj.position.x===0:!obj.visible
     })
   }`})
 })
 await page.goto('http://127.0.0.1:4242/')
 await page.waitForFunction(()=>window.probe?.ready())
 const aim=async side=>page.evaluate(async s=>{
  probe.aim(s*Math.PI/2)
  await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))
 },side)
 const hit=async(point,key)=>{
  const [x,y,actual]=await page.evaluate(p=>probe.xy(p),point)
  if(key)assert.equal(actual,key)
  else assert(!actual.startsWith('USB_'))
  return [x,y]
 }
 const settled=mask=>page.waitForFunction(m=>probe.settled(m),mask)
 const aux=[-56.35,19.55,6.145],fast=[-56.35,3.55,6.145]
 await aim(1)
 await hit(aux);await hit(fast)
 await aim(-1)
 await hit([-56.35,11.55,6.145]);await hit([-56.35,14,-5])
 const [x,y]=await hit(fast,'USB_10G')
 await page.mouse.move(x,y)
 assert.match(await page.textContent('#tip'),/10G.*插入/)
 await page.mouse.down();await page.mouse.move(x+70,y);await page.mouse.up()
 assert.deepEqual(posts,[])
 await aim(-1)
 await page.mouse.click(...await hit(aux,'USB_AUX'))
 await settled(2)
 assert(await page.isDisabled('#card'))
 assert.match(await page.innerText('#toast'),/10G/)
 fail=true
 await page.mouse.click(...await hit(fast,'USB_10G'))
 await page.waitForFunction(()=>document.querySelector('#toast').textContent.includes('无法切换'))
 await settled(2)
 fail=false
 await page.mouse.click(...await hit(fast,'USB_10G'))
 await settled(3)
 assert.equal(await page.getAttribute('body','data-view'),'rear')
 assert.match(await page.innerText('#toast'),/储存装置/)
 assert(await page.isDisabled('#card'))
 assert.equal(reads,0)
 display.usbReader=true
 await page.waitForSelector('#storagePanel[open] #sdEntries button')
 assert(await page.isDisabled('#sdDrop')&&await page.isHidden('#sdDrop'))
 assert(await page.isDisabled('#sdFile')&&await page.isDisabled('#writeSD'))
 await page.evaluate(()=>{
  const dt=new DataTransfer()
  dt.items.add(new File(['abc'],'FP2_V101.BIN'))
  for(const name of ['dragover','drop'])document.querySelector('#sdEntries').dispatchEvent(
   new DragEvent(name,{dataTransfer:dt,bubbles:true,cancelable:true}))
 })
 assert(await page.isHidden('#sdConfirmation'))
 await page.click('#sdEntries button')
 await page.waitForSelector('#sdEntries >> text=FP_00001.JPG')
 await page.keyboard.press('Escape')
 await page.waitForSelector('#storagePanel',{state:'hidden'})
 const start=displays
 for(let n=0;n<35&&displays<start+3;n++)await page.waitForTimeout(40)
 assert(displays>=start+3&&reads===2)
 assert(await page.isHidden('#storagePanel'))
 await page.click('#card')
 await page.waitForSelector('#storagePanel[open] #sdEntries button')
 display.usbReader=false
 await page.waitForSelector('#storagePanel',{state:'hidden'})
 assert(await page.isDisabled('#card'))
 await page.click('#language')
 await aim(-1)
 const plug=await hit(fast,'USB_10G')
 await page.mouse.move(...plug)
 assert.match(await page.textContent('#tip'),/disconnect/)
 await page.mouse.click(...plug)
 await settled(2)
 await page.mouse.click(...await hit(aux,'USB_AUX'))
 await settled(0)
 assert.deepEqual(posts,[[1,true],[2,true],[2,true],[2,false],[1,false]].map(([port,connected])=>
  ['/api/usb',JSON.stringify({port,connected}),'application/json']))
 display.sdPresent=false
 await page.waitForSelector('#card:enabled')
 await page.click('#card')
 await page.waitForSelector('#sdDrop:enabled:visible')
 assert.deepEqual(errors,[])
 console.log('PASS both USB sockets, drag and occlusion, failed connection, SD reader, read-only access, re-open, unplug and detached SD')
}
;(async()=>{const b=await webkit.launch();try{await test(b)}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1})
