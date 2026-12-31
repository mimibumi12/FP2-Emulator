// Operate the actual STEP parts in WebKit with the camera switched off.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname+'/../.local/checks']}))
const {join,resolve,extname}=require('node:path')
const {readFileSync}=require('node:fs')
const assert=require('node:assert/strict')
const root=process.argv[2]?resolve(process.argv[2],'Contents/Resources/Runtime'):resolve(__dirname,'..')
async function test(browser){
 const page=await browser.newPage({viewport:{width:1240,height:820}})
 page.setDefaultTimeout(12000)
 const errors=[],posts=[]
 let state='stopped'
 page.on('pageerror',e=>{errors.push(e.message);console.error(e)})
 await page.addInitScript(()=>{
  window.cues=[]
  const start=AudioBufferSourceNode.prototype.start
  AudioBufferSourceNode.prototype.start=function(when,offset){
   cues.push(Math.round(offset/.192))
   return start.apply(this,arguments)
  }
 })
 await page.route('http://127.0.0.1:4242/**',async route=>{
  const req=route.request(),path=new URL(req.url()).pathname
  if(req.method()==='POST'){
   posts.push([path,req.postData()||''])
   if(path==='/api/start')state='running'
   if(path==='/api/stop')state='stopped'
   return route.fulfill({json:{state}})
  }
  if(path==='/api/display')return route.fulfill({json:{state,firmware:'builtin',frame:0}})
  if(path.startsWith('/api/'))return route.fulfill({json:{}})
  const file=require('./paths.cjs').resource(root,path)
  const contentType={'.html':'text/html','.css':'text/css','.js':'text/javascript','.glb':'model/gltf-binary','.wav':'audio/wav','.png':'image/png'}[extname(file)]
  if(path==='/app.js')return route.fulfill({contentType,body:readFileSync(file,'utf8')+`
   const project=p=>{
    p.project(camera)
    const x=(1+p.x)*width/2,y=(1-p.y)*height/2
    return [x,y,pointing(x,y)]
   }
   window.probe={
    ready:()=>loaded&&!transition&&state==='stopped',
    view:(a,b,z)=>{changeView('free');ty=yaw=a;tp=pitch=b;targetZoom=zoom=z;updateCamera();dirty=true},
    point:(n,x=0,y=0,z=0)=>project(pieces.get(n).joint.getWorldPosition(V()).add(V(x,y,z))),
    bottom:(x,y,z)=>project(model.getObjectByName('Battery compartment').localToWorld(V(x,y,z))),
    center:n=>project(new T.Box3().setFromObject(model.getObjectByName(n)).getCenter(V())),
    pin:()=>model.getObjectByName('MOUNT_PIN').position.z*1000,
    pos:n=>pieces.get(n).amount,
    angle:n=>pieces.get(n).rot,
    hinge:()=>model.getObjectByName('Battery hinge').rotation.y,
    lugs:()=>['L','R'].map(id=>model.getObjectByName('Strap_lug_'+id+'_plate_hinge').rotation.x),
    trial:seconds=>{
     const dt=1/120
     swing(dt,0,0,true)
     for(let i=1;i<=seconds*120;i++)swing(dt,.72*i/(seconds*120),0,false)
     const peak=Math.abs(probe.lugs()[0])
     for(let i=0;i<300;i++)swing(dt,.72,0,false)
     return [peak,...probe.lugs()]
    },
    setDial:x=>{const p=pieces.get('DIAL_TOP');p.angle=p.rot=x;dirty=true},
    detail:(x,y,z,k)=>{
     const pt=V(x-15.25,y-.45,z-1.355)
     camera.zoom=k;camera.clearViewOffset()
     pt.project(camera)
     camera.setViewOffset(width,height,pt.x*width/2,-pt.y*height/2,width,height)
     renderScene()
    }
   }`})
  return route.fulfill({path:file,contentType})
 })
 await page.goto('http://127.0.0.1:4242/')
 await page.waitForFunction(()=>window.probe?.ready())
 const get=(method,...args)=>page.evaluate(([method,...args])=>probe[method](...args),[method,...args])
 const view=async(a,b,z=1)=>{await get('view',a,b,z);await page.waitForTimeout(120)}
 const shot=async name=>{if(process.argv[3])await page.screenshot({path:join(process.argv[3],name+'.png')})}
 const point=async(n,...offset)=>{
  const [x,y,hit]=await get('point',n,...offset)
  assert.equal(hit,n)
  return [x,y]
 }
 const mouse=page.mouse
 const press=async xy=>{await mouse.move(...xy);await mouse.down()}
 const wait=async(ms=200)=>page.waitForTimeout(ms)
 await view(0,1.569)
 // Pan over the shutter without pressing it. The projected control and
 // its pick ray must move together, with no rotation or change of scale.
 const [sx,sy]=await point('SHUTTER')
 const before=posts.length
 await mouse.move(sx,sy)
 await mouse.down({button:'right'})
 await mouse.move(sx+81,sy-42,{steps:4})
 await mouse.up({button:'right'})
 await wait()
 const [px,py]=await point('SHUTTER')
 assert(Math.hypot(px-sx-81,py-sy+42)<1,JSON.stringify({sx,sy,px,py}))
 assert.equal(posts.length,before)
 assert.equal(await get('pos','SHUTTER'),0)
 await page.click('#fit')
 await view(0,1.569)
 const [rx,ry]=await point('SHUTTER')
 assert(Math.hypot(rx-sx,ry-sy)<.1)
 await mouse.click(...await point('MODE_SWITCH'))
 await wait(300)
 assert((await get('pos','MODE_SWITCH'))>.97,'mode switch must latch with power off')
 await press(await point('SHUTTER'))
 await wait()
 assert(Math.abs(await get('pos','SHUTTER')-.5)<.05)
 const target=await page.locator('#fullPress').boundingBox()
 await mouse.move(target.x+target.width/2,target.y+target.height/2)
 await wait()
 assert((await get('pos','SHUTTER'))>.95)
 await mouse.up()
 await mouse.click(...await point('REC'))
 for(const [key,x,y] of [['DIAL_TOP',10,0],['DIAL_REAR',8,0]]){
  if(key==='DIAL_REAR')await view(0,0)
  const xy=await get('point',key,x,y)
  await mouse.move(...xy.slice(0,2));await mouse.wheel(0,45);await wait()
  assert(Math.abs(await get('angle',key))>.2)
 }
 for(const n of ['AEL','QS','OK','MENU','COLOR','MODE','PLAY','DISPLAY']){
  await press(await point(n));await wait(130)
  assert((await get('pos',n))>.9,n);await mouse.up()
 }
 for(const [x,y] of [[9,0],[0,9],[-9,0],[0,-9]]){
  const xy=await get('point','DIAL_REAR',x,y);await press(xy.slice(0,2));await wait(120)
  assert((await get('pos','DIAL_REAR'))>.9)
  await mouse.up()
 }
 assert.equal(await page.textContent('#toast'),'')
 await view(Math.PI-.27,.14);await shot('front')
 await press(await point('LENS_RELEASE'));await wait(220)
 assert((await get('pin'))< -1.04);await shot('pin-in')
 await mouse.up();await wait(280);assert(Math.abs(await get('pin'))<.002)
 assert.deepEqual(posts,[])
 console.log('PASS off-state keys, mode, shutter, dials and coupled mount pin')
 const [slow]=await get('trial',.9)
 const [fast,left,right]=await get('trial',.1)
 assert(fast>slow+.1&&left===0&&right===0,JSON.stringify({fast,slow,left,right}))
 await view(0,.58)
 await wait(1600)
 for(const angle of await get('lugs'))assert(Math.abs(angle-.58)<.01,angle)
 console.log('PASS plate deflection (rad), slow/fast yaw',slow,fast)
 await view(0,-1.568)
 await wait(1200)
 await shot('base')
 const bottom=async(name,...xyz)=>{
  const [x,y,hit]=await get('bottom',...xyz)
  assert.equal(hit,'BATTERY_'+name)
  await mouse.click(x,y)
  await mouse.move(60,150)
 }
 await page.evaluate(()=>cues.splice(0))
 await bottom('LOCK',57.6,4.75,34.5)
 await page.waitForFunction(()=>Math.abs(probe.hinge()+95*Math.PI/180)<.001)
 await view(.56,-1.16)
 await wait(1100)
 await shot('open')
 await view(0,-1.568)
 await bottom('RELEASE',32.7,6.9,31)
 await wait(430)
 await bottom('PACK',46,-2,30)
 await wait(1100)
 await shot('empty')
 const [bx,by]=await get('center','Battery pack')
 const [tx,ty]=await get('bottom',46,-2,30)
 await mouse.move(bx,by);await mouse.down()
 await mouse.move(tx,ty,{steps:10});await mouse.up()
 await wait(1300)
 await bottom('DOOR',19,-3,63)
 await wait(600)
 assert(Math.abs(await get('hinge'))<.001)
 assert.deepEqual(await page.evaluate(()=>cues.splice(0)),[91,94,99,100,95,97])
 assert.deepEqual(posts.splice(0),[['/api/battery','00'],['/api/battery','10']])
 console.log('PASS cover, latch and battery contacts')
 await page.click('#power')
 await page.waitForFunction(()=>document.body.dataset.state==='running')
 await wait()
 assert.deepEqual(posts,[['/api/start',''],['/api/key','X']])
 console.log('PASS wake only delivers the latched switch')
 if(process.argv[3]){
  await page.addStyleTag({content:'header,footer,.shadow,#toast,#tip{visibility:hidden!important}'})
  const detail=async(n,a,b,...xyz)=>{
   await view(a,b);await wait(1600)
   await get('detail',...xyz)
   await shot(n)
  }
  await detail('pin',Math.PI-.52,-.14,24,-19,-20,5.5)
  await detail('port',-Math.PI/2-.15,-.12,-40,1,2,2.5)
  await detail('grip',.83,.08,65,4,17,2)
  await detail('thread',.28,-1.25,-2,-34,-6,4.5)
  await detail('wheel',Math.PI-.49,.51,48,32,-6,3.3)
  await detail('rear',.33,.18,15,.45,1,1)
 }
 assert.deepEqual(errors,[])
}
;(async()=>{const browser=await webkit.launch()
 try{await test(browser)}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
