// Default: fixture metadata and real meshes. --live boots a private Studio
// session and checks the physical gestures against the two running firmwares.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname+'/../.local/checks']}))
const {join,extname}=require('node:path')
const {readFileSync}=require('node:fs')
const assert=require('node:assert/strict')
const root=join(__dirname,'..')

async function test(browser,host){
 const preview=process.argv[2]
 const page=await browser.newPage({viewport:{width:1280,height:820},deviceScaleFactor:preview&&!host?2:1})
 const display={state:'stopped',firmware:'builtin',frame:0,zoomIndex:0,focal10:180,lensAF:false,
  lens:'S-R1840',lensMounted:true,lensRetracted:false,focusRing:0}
 const errors=[],commands=[],edges=[]
 let holdZoom=null,holdMount=null
 let reject=false
 let requests=0
 page.on('pageerror',e=>errors.push(e.message))
 await page.addInitScript(()=>{
  window.cues=[]
  window.lockCues=[]
  const start=AudioBufferSourceNode.prototype.start
  AudioBufferSourceNode.prototype.start=function(when,offset){
   const slot=Math.round(offset/.192)
   cues.push(slot)
   if(slot===71&&window.probe?.mountFrames)lockCues.push(probe.joint())
   return start.apply(this,arguments)
  }
 })
 const url=host||'http://127.0.0.1:4242'
 if(!host)await page.route(url+'/**',async route=>{
  const path=new URL(route.request().url()).pathname
  if(path==='/api/display')return route.fulfill({json:display})
  if(route.request().method()==='POST'){
   commands.push(path)
   if(path==='/api/shutter'||path==='/api/photo'){
    edges.push([path==='/api/photo'?'photo':route.request().postData(),performance.now()])
    return route.fulfill({json:{}})
   }
   if(path==='/api/lens/mount'||path==='/api/lens/retract'){
    if(reject)return route.fulfill({status:409})
    const value=route.request().postData()
    assert(['0','1'].includes(value))
    if(path.endsWith('mount')){
     if(holdMount)await holdMount.gate
     display.lensMounted=value==='1'
    }
    else{display.lensRetracted=value==='1';display.zoomTarget=display.zoomIndex=0;display.focal10=180}
    return route.fulfill({status:204})
   }
   if(path==='/api/lens/focus'){
    const value=Number(route.request().postData())
    assert(Number.isInteger(value)&&value!==0&&Math.abs(value)<=127)
    if(reject)return route.fulfill({status:409})
    display.focusRing+=value
    return route.fulfill({status:204})
   }
   if(path==='/api/lens/af'){
    const value=route.request().postData()
    assert(['0','1'].includes(value))
    if(reject)return route.fulfill({status:409})
    display.lensAF=value==='1'
    return route.fulfill({status:204})
   }
   if(path==='/api/lens/zoom'){
    if(reject)return route.fulfill({status:409})
    const value=Number(route.request().postData())
    assert(Number.isInteger(value)&&value>=0&&value<=236)
    if(holdZoom){
     holdZoom.requests.push(value)
     await holdZoom.gate
     display.zoomTarget=value
     return route.fulfill({status:204})
    }
    await new Promise(resolve=>setTimeout(resolve,20))
    display.zoomTarget=display.zoomIndex=value
    // Deliberately report just one intermediate focal length: a small
    // wheel tick must follow the readback rather than a JS focal estimate.
    display.focal10=value===0?180:value===236?400:280
    return route.fulfill({status:204})
   }
  }
  if(path.startsWith('/api/'))return route.fulfill({json:{}})
  if(path==='/lens/S-R1840.glb'){
   requests++
   await new Promise(resolve=>setTimeout(resolve,1200))
   return route.fulfill({path:join(root,path),contentType:'model/gltf-binary'})
  }
  const file=require('./paths.cjs').resource(root,path)
  const contentType={'.html':'text/html','.css':'text/css','.js':'text/javascript','.glb':'model/gltf-binary','.wav':'audio/wav','.png':'image/png'}[extname(file)]
  return route.fulfill({path:file,contentType})
 })
 await page.route(url+'/app.js',async route=>{
  const app=host?await (await route.fetch()).text():readFileSync(join(root,'web/app.js'),'utf8')
  await route.fulfill({contentType:'text/javascript',body:app+`
   window.probe={
    ready:()=>loaded&&!dirty&&state==='stopped'&&(pose==='lcd'||(yaw===ty&&pitch===tp)),
    live:()=>loaded&&state==='running'&&lastFrame>0&&lensControls.focal!==null,
    rest:()=>Math.abs(ty-yaw)<.0001&&Math.abs(tp-pitch)<.0001,
    attached:()=>!!lens?.visible,
    seated:()=>lensTray.seated,
    startup:[],
    pixel:v=>{const p=v.project(camera);return [(1+p.x)*width/2,(1-p.y)*height/2]},
    release:()=>probe.pixel(pieces.get('LENS_RELEASE').joint.getWorldPosition(V())),
    shutter:()=>probe.pixel(pieces.get('SHUTTER').joint.getWorldPosition(V())),
    mount:()=>probe.pixel(V(-15.25,-.45,-21.355)),
    joint:()=>{
     const p=lens.getWorldPosition(V())
     const q=model.getWorldQuaternion(new T.Quaternion()).invert().multiply(lens.getWorldQuaternion(new T.Quaternion()))
     const u=V(1,0,0).applyQuaternion(q)
     return {time:performance.now(),gap:-p.z-21.355,side:Math.hypot(p.x+15.25,p.y+.45),
      angle:Math.atan2(u.y,u.x)*180/Math.PI,button:pieces.get('LENS_RELEASE').amount,pin:-lockPin.position.z*1000}
    },
    parked:()=>probe.pixel(lens.parent.getWorldPosition(V())),
    focus:()=>lens.getObjectByName('FocusRing').rotation.z,
    folded:()=>lens.getObjectByName('MiddleSleeve').position.z,
    size:()=>new T.Box3().setFromObject(lens,true).getSize(V()).toArray(),
    flange:()=>lens.getWorldPosition(V()).toArray(),
    contact:(angle=0,z=22)=>{
     const view=pose==='lcd'?topCamera:camera
     const a=angle*Math.PI/180
     const p=lens.localToWorld(V(-Math.sin(a)*.0337,Math.cos(a)*.0337,z/1000)).project(view)
     const x=(1+p.x)*width/2,y=(1-p.y)*height/2
     return [x,y,pointing(x,y)]
    },
    left:()=>{changeView('free');ty=-Math.PI/2;tp=.16;dirty=true},
    paddle:()=>{
     const selector=lens.getObjectByName('FocusSelector')
     const parts={}
     selector.traverse(o=>{
      if(!o.isMesh)return
      const attr=o.geometry.attributes.position,pt=V()
      let lo=Infinity,hi=-Infinity
      for(let i=0;i<attr.count;i++){
       pt.fromBufferAttribute(attr,i)
       const z=1000*(pt.z+selector.position.z)
       lo=Math.min(lo,z);hi=Math.max(hi,z)
      }
      parts[o.material.name]=[lo,hi]
     })
     return [parts['Selector | moving plate'],parts['Switch paint']]
    },
    selector:()=>lens.getObjectByName('FocusSelector').position.z,
    position:()=>{
     const ring=lens.getObjectByName('ZoomRing')
     const extension=lens.getObjectByName('Extension')
     return [ring.rotation.z*180/Math.PI,extension.position.z*1000]
    },
    marks:()=>lens.getObjectByName('ZoomRing').userData.zoomMarks,
    framed:()=>{
     const view=pose==='lcd'?topCamera:camera
     const bar=document.querySelector('header').getBoundingClientRect().bottom
     const bottom=pose==='lcd'?splitY:height-bar
     const p=V()
     let inside=true
     lens.traverse(o=>{
      if(!o.isMesh)return
      const pos=o.geometry.attributes.position
      for(let i=0;i<pos.count;i++){
       p.fromBufferAttribute(pos,i).applyMatrix4(o.matrixWorld).project(view)
       const y=(1-p.y)*height/2
       if(Math.abs(p.x)>=1||y<=bar||y>=bottom){inside=false;break}
      }
     })
     return inside
    },
    hit:(name,top)=>{
     const view=pose==='lcd'&&top?topCamera:camera
     const p=pieces.get(name).joint.getWorldPosition(V()).project(view)
     return pointing((1+p.x)*width/2,(1-p.y)*height/2)
    }
   }
   const network=window.fetch
   window.fetch=(path,options)=>{
    if(path==='/api/lens/mount'&&probe.mountFrames)probe.mountFrames.push({...probe.joint(),command:options.body})
    return network(path,options)
   }
   canvas.addEventListener('pointermove',()=>{
    if(press?.hit==='ZOOM_RING'&&probe.turns){
     probe.turns.push([performance.now(),probe.position()[0]])
    }
   },true)
   // Observe the rendered projections, not only the final loaded flag.
   scene.onAfterRender=()=>{
    if(probe.mountFrames)probe.mountFrames.push(probe.joint())
    if(probe.turns?.length){
     const [t,prior]=probe.turns.at(-1)
     const angle=probe.position()[0]
     if(angle!==prior&&probe.turns.at(-1).length===2)probe.turns.at(-1).push(performance.now()-t,angle)
    }
    if(pose!=='rear'||probe.startup.length>=120)return
    const p=pieces.get('LENS_RELEASE')?.joint.getWorldPosition(V()).project(camera)
    probe.startup.push([!!lensTray?.seated,lensControls.focal,!!lensControls.retracted,
                        p?.x,p?.y,camera.zoom])
   }`})
 })
 await page.goto(url+'/')
 if(host){
  await checkLive(page)
  assert.deepEqual(errors,[])
  return
 }
 await page.waitForFunction(()=>window.probe?.ready())
 assert.equal(requests,1)
 assert(await page.evaluate(()=>probe.attached()),'body was shown before the mounted lens')
 await page.waitForFunction(()=>probe.attached()&&probe.ready())
 const [x,y,z]=await page.evaluate(()=>probe.flange())
 assert(Math.hypot(x+15.25,y+.45,z+21.355)<.001)
 const [diameter,vertical,length]=await page.evaluate(()=>probe.size())
 assert(Math.abs(diameter-67.9)<1&&Math.abs(vertical-67.9)<1&&length>40&&length<85)
 const shot=name=>page.screenshot({path:join(preview,'FP2-S-R1840-'+name+'.jpg'),quality:96,
   style:'header,footer,#toast,#tip{visibility:hidden!important}'})
 for(const size of [{width:1280,height:820},{width:810,height:570}]){
  await page.setViewportSize(size)
  for(const mode of ['rear','front','top','lcd']){
   await page.click('button[data-view="'+mode+'"]')
   await page.waitForFunction(()=>probe.ready())
   assert(await page.evaluate(()=>probe.framed()),mode+' at '+size.width)
   if(mode==='front'){
    assert.equal(await page.evaluate(()=>probe.hit('LENS_RELEASE',false)),'LENS_RELEASE')
    assert.notEqual((await page.evaluate(()=>probe.contact(-78,7)))[2],'LENS_AF')
   }
   if(mode==='top'||mode==='lcd')assert.equal(await page.evaluate(()=>probe.hit('SHUTTER',true)),'SHUTTER')
   if(mode==='rear'||mode==='lcd')assert.equal(await page.evaluate(()=>probe.hit('MENU',false)),'MENU')
   if(preview&&size.width===1280&&(mode==='front'||mode==='top'))await shot(mode)
   if(mode==='top'||mode==='lcd'){
    const [x,y,name]=await page.evaluate(()=>probe.contact())
    assert.equal(name,'ZOOM_RING')
    assert.equal((await page.evaluate(()=>probe.contact(-78,7)))[2],'LENS_AF')
    const marks=await page.evaluate(()=>probe.marks())
    const read=async i=>{
     const [,angle,offset]=marks[i]
     await page.waitForFunction(([a,z])=>{
      const [r,d]=probe.position()
      return Math.abs(a-r)<.01&&Math.abs(d-z)<.01
     },[angle,offset])
    }
    const drag=async dir=>{
     await page.mouse.move(x,y)
     await page.mouse.down()
     await page.mouse.move(x+size.width*.35*dir,y,{steps:8})
     await page.mouse.up()
    }
    if(mode==='top'&&size.width===1280){
     // Hold the first write, then let the camera lag behind the final
     // command. The physical model must follow the hand in both directions.
     let resume
     holdZoom={requests:[],gate:new Promise(resolve=>resume=resolve)}
     await page.mouse.move(x,y)
     await page.mouse.down()
     await page.evaluate(()=>probe.turns=[])
     for(let i=1;i<=20;i++){
      await page.mouse.move(x+15*i,y)
      await page.waitForTimeout(18)
     }
     await page.waitForTimeout(160)
     const endpoint=(await page.evaluate(()=>probe.position()))[0]
     await page.mouse.move(x+245,y,{steps:5})
     const reverse=(await page.evaluate(()=>probe.position()))[0]
     await page.mouse.move(x+300,y,{steps:5})
     await page.mouse.up()
     const times=await page.evaluate(()=>probe.turns.map(x=>x[2]).filter(Number.isFinite))
     console.log('Before first reply: angle, reverse, render deltas (ms)',endpoint,reverse,times.map(Math.round))
     assert(Math.abs(endpoint-marks[4][1])<.01&&reverse<endpoint-2&&times.length>1)
     assert.equal(holdZoom.requests.length,1)
     resume()
     for(let n=0;n<60&&display.zoomTarget!==236;n++)await page.waitForTimeout(20)
     assert.equal(display.zoomTarget,236)
     assert(holdZoom.requests.length<=2)
     holdZoom=null
     display.zoomIndex=130;display.focal10=280
     await page.waitForTimeout(1100)
     assert(Math.abs((await page.evaluate(()=>probe.position()))[0]-endpoint)<.01,'late readback rolled back the ring')
     display.zoomIndex=236;display.focal10=400
     await drag(-1)
     await read(0)
     await page.waitForTimeout(120)
     assert.equal(display.zoomIndex,0,'unpowered lens did not return to 18 mm')
    }
    await drag(1)
    await read(4)
    await page.waitForFunction(()=>probe.ready())
    if(preview&&size.width===1280&&mode==='top')await shot('tele')
    assert.equal(await page.getAttribute('body','data-view'),mode)
    await drag(-1)
    await read(0)
    if(mode==='top'){
     await page.mouse.move(x,y)
     await page.mouse.wheel(0,-80)
     await read(2)
     assert.match(await page.textContent('#tip'),/28 mm/)
     assert.equal(await page.textContent('#fit'),'100%')
     await drag(-1)
     await read(0)
    }
   }
  }
  await page.click('button[data-view="lcd"]')
 }
 await page.evaluate(()=>probe.left())
 await page.waitForFunction(()=>probe.ready())
 // The long graphite slider and the short printed bar must move together.
 async function verifyPaddle(af){
  const [[start,end],[near,far]]=await page.evaluate(()=>probe.paddle())
  assert(Math.abs(end-start-7.29)<.01)
  assert(Math.abs(far-near-1.08)<.01)
  assert(Math.abs((near+far)/2-(af?10.21:8.76))<.01)
  assert(Math.abs((start+end)/2-(af?9.025:7.575))<.01)
  assert(start>3.72&&end<12.88)
 }
 const [ax,ay,selector]=await page.evaluate(()=>probe.contact(-80,8.76))
 assert.equal(selector,'LENS_AF')
 assert.equal((await page.evaluate(()=>probe.contact(-65,8.25)))[2],'LENS_AF')
 assert.equal(await page.evaluate(()=>probe.selector()),0)
 await verifyPaddle(false)
 await page.mouse.click(ax,ay)
 await page.waitForFunction(()=>Math.abs(probe.selector()-.00145)<1e-6)
 assert.equal(display.lensAF,true)
 await verifyPaddle(true)
 display.state='running'
 await page.waitForSelector('body[data-state=running]')
 const [sx,sy,key]=await page.evaluate(()=>probe.contact(-78,31))
 assert.equal(key,'FOCUS_RING')
 await page.mouse.move(sx,sy)
 await page.mouse.wheel(0,-80)
 await page.waitForFunction(()=>probe.focus()>0,null,{timeout:2000})
 await page.waitForTimeout(120)
 assert(display.focusRing>0&&display.lensAF)
 assert(!/MF/.test(await page.textContent('#tip')))
 display.state='stopped'
 await page.waitForFunction(()=>probe.ready())
 await page.mouse.click(ax,ay)
 await page.waitForFunction(()=>probe.selector()===0)
 assert.equal(display.lensAF,false)
 await page.waitForFunction(()=>cues.length>=2,null,{timeout:2000})
 assert.deepEqual(await page.evaluate(()=>cues.splice(0)),[17,19])
 reject=true
 await page.mouse.click(ax,ay)
 await page.waitForFunction(()=>document.querySelector('#toast').textContent.includes('AF'))
 assert.equal(await page.evaluate(()=>probe.selector()),0)
 await verifyPaddle(false)
 await page.click('button[data-view="top"]')
 await page.waitForFunction(()=>probe.ready())
 const [mx,my]=await page.evaluate(()=>probe.contact())
 await page.mouse.move(mx,my)
 await page.mouse.wheel(0,-80)
 await page.waitForFunction(()=>document.querySelector('#toast').textContent.includes('变焦'))
 assert.deepEqual(await page.evaluate(()=>probe.position()),[0,0])
 assert(commands.length&&commands.every(cmd=>['/api/lens/zoom','/api/lens/af','/api/lens/focus'].includes(cmd)))
 reject=false
 display.state='running'
 await page.waitForSelector('body[data-state=running]')
 const [fx,fy,ring]=await page.evaluate(()=>probe.contact(0,31))
 assert.equal(ring,'FOCUS_RING')
 await page.mouse.move(fx,fy)
 await page.mouse.down()
 await page.mouse.move(fx+105,fy,{steps:7})
 await page.mouse.up()
 await page.waitForFunction(()=>probe.focus()>0)
 await page.waitForTimeout(160)
 assert(Math.abs(await page.evaluate(()=>probe.focus())-display.focusRing*Math.PI/120)<1e-5)
 const last=display.focusRing
 await page.mouse.move(fx,fy)
 await page.mouse.wheel(0,80)
 await page.waitForFunction(n=>probe.focus()<n*Math.PI/120,last)
 display.state='stopped'
 await page.waitForFunction(()=>probe.ready())
 await page.mouse.click(mx,my)
 await page.waitForFunction(()=>Math.abs(probe.folded()+.01191)<1e-8)
 assert.equal(display.lensRetracted,true)
 const [fold,delta]=await page.evaluate(()=>probe.position())
 assert(Math.abs(fold+31.6)<.01&&Math.abs(delta+27.5)<.01)
 const shotStep=async name=>{if(preview)await page.screenshot({path:join(preview,'FP2-S-R1840-'+name+'.png'),style:'#toast,#tip{visibility:hidden!important}'})}
 await shotStep('retracted')
 await page.click('button[data-view="front"]')
 await page.waitForFunction(()=>probe.ready())
 async function movement(attach,perform){
  let resume
  holdMount={gate:new Promise(resolve=>resume=resolve)}
  await page.evaluate(()=>{lockCues.length=0;probe.mountFrames=[probe.joint()]})
  await perform()
  await page.waitForFunction(()=>probe.mountFrames.some(f=>f.command))
  const frames=await page.evaluate(()=>{const frames=probe.mountFrames;probe.mountFrames=null;return frames})
  const report=frames.find(f=>f.command)
  const turning=frames.filter(f=>f.side<.05&&f.angle>4&&f.angle<48)
  console.log('Mount sequence',report.command,'frames',frames.length,'duration (ms)',Math.round(report.time-frames[0].time))
  assert.equal(report.command,attach?'1':'0')
  assert.equal(await page.isVisible('#inspectLens'),false,'pending mount cannot be inspected')
  assert.equal(display.lensMounted,!attach)
  assert(turning.length>0&&turning.every(f=>Math.abs(f.gap)<.05&&f.button>.95&&f.pin>1.04),
   JSON.stringify(turning))
  assert(frames.some(f=>f.gap>4.7&&f.side<.05&&Math.abs(f.angle-51.65)<.2),'bayonet pre-alignment')
  if(attach){
   const clicks=await page.evaluate(()=>lockCues)
   assert.equal(clicks.length,1,'one lock click on insertion, before the delayed HTTP response')
   const click=clicks[0]
   assert(Math.abs(click.angle)<.2&&Math.abs(click.gap)<.05&&click.button<.1&&click.pin<.1,JSON.stringify(click))
   assert(Math.abs(report.gap)<.05&&Math.abs(report.angle)<.2&&report.button<.1&&report.pin<.1,JSON.stringify(report))
  }else assert(report.gap>4.7||report.side>30,'released before clearing the mount')
  resume()
  holdMount=null
 }
 await movement(false,async()=>page.mouse.click(...await page.evaluate(()=>probe.release())))
 await page.waitForSelector('#inspectLens:visible')
 assert.equal(display.lensMounted,false)
 await page.mouse.click(...await page.evaluate(()=>probe.parked()))
 await page.waitForSelector('#inspect[open]')
 await page.keyboard.press('Escape')
 await page.waitForSelector('#inspect[open]',{state:'detached'})
 async function drop(on){
  const [cx,cy]=await page.evaluate(()=>probe.parked())
  const [mx,my]=on?await page.evaluate(()=>probe.mount()):[230,100]
  await page.mouse.move(cx,cy);await page.mouse.down()
  await page.mouse.move(mx,my,{steps:8});await page.waitForTimeout(170)
  assert.equal(display.lensMounted,false)
  await page.mouse.up()
 }
 await page.evaluate(()=>cues.length=0)
 await drop(false)
 await page.waitForSelector('#inspectLens:visible')
 assert.equal(display.lensMounted,false)
 assert.equal(await page.evaluate(()=>cues.includes(71)),false,'cancelled drop played a lock click')
 await movement(true,()=>drop(true))
 await page.waitForFunction(()=>probe.seated()&&Math.abs(probe.flange()[2]+21.355)<.0001)
 assert(display.lensMounted&&display.lensRetracted)
 await page.click('button[data-view="top"]')
 await page.waitForFunction(()=>probe.ready())
 await page.mouse.click(...(await page.evaluate(()=>probe.contact())).slice(0,2))
 await page.waitForFunction(()=>probe.folded()===0)
 assert(!display.lensRetracted)
 display.halfContact=true;display.state='running'
 await page.waitForSelector('body[data-state=running]')
 const shutter=await page.evaluate(()=>probe.shutter())
 for(const gesture of ['click','cancel','full','leave','blur']){
  await page.mouse.move(...shutter);await page.mouse.down()
  if(gesture==='full'){
   await page.waitForTimeout(180)
   assert.deepEqual(edges.map(e=>e[0]),['1'])
   const target=await page.locator('#fullPress').boundingBox()
   await page.mouse.move(target.x+target.width/2,target.y+target.height/2)
  }
  if(gesture==='cancel')await page.dispatchEvent('canvas','pointercancel',{pointerId:1})
  if(gesture==='leave')await page.mouse.move(-15,-12)
  if(gesture==='blur')await page.evaluate(()=>window.dispatchEvent(new Event('blur')))
  if(['cancel','leave','blur'].includes(gesture)){
   await page.waitForTimeout(230)
   assert.equal(edges.at(-1)?.[0],'0',gesture)
  }
  await page.mouse.up()
  await page.waitForTimeout(300)
  assert.deepEqual(edges.map(e=>e[0]),gesture==='full'?['1','photo','0']:['1','0'],gesture)
  assert(edges.at(-1)[1]-edges[0][1]>=110)
  edges.length=0
 }
 display.lens=null
 display.state='stopped'
 await page.waitForFunction(()=>!probe.attached()&&probe.ready())
 assert.equal(requests,1)
 Object.assign(display,{lens:'S-R1840',lensMounted:false,sdPresent:false,batteryPresent:false,switchOn:false})
 await page.reload()
 await page.waitForFunction(()=>window.probe?.ready()&&document.querySelectorAll('.magnifier:not([hidden])').length===3)
 await shotStep('tray')
 for(const key of ['Lens','Pack','SD']){
  await page.click('#inspect'+key)
  await page.waitForSelector('#inspect[open]')
  await page.keyboard.press('Escape')
  await page.waitForSelector('#inspect[open]',{state:'detached'})
 }
 await page.click('button[data-view="lcd"]')
 await page.waitForFunction(()=>probe.ready())
 await page.mouse.click(...await page.evaluate(()=>probe.parked()))
 await page.waitForSelector('#inspect[open]')
 await page.keyboard.press('Escape')
 assert.deepEqual(errors,[])
 console.log('PASS S-R1840 initial frame, rings, AF/MF audio, stow, tray inspection and reattachment, shutter levels')
}
async function checkLive(page){
 const events=[]
 page.on('response',r=>{
  if(r.url().includes('/api/lens/')||r.url().endsWith('/api/shutter'))events.push([new URL(r.url()).pathname,r.request().postData(),r.status()])
 })
 const state=()=>page.evaluate(async()=>await (await fetch('/api/state')).json())
 await page.waitForFunction(()=>window.probe?.attached()&&probe.live()&&probe.rest(),null,{timeout:45000})
 await page.waitForFunction(()=>probe.startup.length>=2)
 const samples=await page.evaluate(()=>probe.startup)
 assert(samples.every(([mounted,focal,closed])=>mounted&&focal===180&&!closed),JSON.stringify(samples.slice(0,6)))
 const drift=Math.max(...samples.flatMap(row=>row.slice(3).map((v,i)=>Math.abs(v-samples[0][i+3]))))
 console.log('First rear renders',samples.length,'max projection/scale drift',drift)
 assert(drift<1e-6)
 const initial=await state()
 assert(initial.lensMounted&&!initial.lensRetracted&&initial.halfContact)
 // Exercise the visible half-press before touching the lens selector.
 await page.click('button[data-view=top]')
 await page.waitForFunction(()=>probe.rest())
 async function waitState(predicate,timeout=12000){
  const start=performance.now()
  let sample
  do{
   sample=await state()
   if(predicate(sample))return sample
   await page.waitForTimeout(80)
  }while(performance.now()-start<timeout)
  throw new Error('Camera state timeout '+JSON.stringify({sample,events}))
 }
 const startFocus=await waitState(s=>s.live&&s.focusPosition===7153&&s.focusDistanceMm===0x7fffffff)
 await page.mouse.move(...await page.evaluate(()=>probe.shutter()))
 await page.mouse.down()
 try{
  const moving=await waitState(s=>Number.isInteger(s.focusPosition)&&
    Math.abs(s.focusPosition-startFocus.focusPosition)>30&&s.focusDistanceMm>300&&s.focusDistanceMm<900,8000)
  assert.equal(startFocus.lensAF,true)
  assert.deepEqual(events.at(-1),['/api/shutter','1',204])
  console.log('Half press: motor',startFocus.focusPosition,moving.focusPosition,'distance',moving.focusDistanceMm)
 }finally{await page.mouse.up()}
 await page.waitForTimeout(350)
 assert.deepEqual(events.at(-1),['/api/shutter','0',204])
 assert(!(await state()).newPhotos)
 await page.click('button[data-view=lcd]')
 // layoutViews updates the physical top camera in the next render tick.
 await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
 const [x,y,ring]=await page.evaluate(()=>probe.contact())
 const [ax,ay,selector]=await page.evaluate(()=>probe.contact(-72,6.94))
 assert.equal(ring,'ZOOM_RING')
 assert.equal(selector,'LENS_AF')
 async function check(index,af){
  const [,angle,z]=await page.evaluate(i=>probe.marks()[i?4:0],index)
  await page.waitForFunction(([a,d,mode])=>{
   const [r,z]=probe.position()
   return Math.abs(r-a)<.01&&Math.abs(z-d)<.01&&Math.abs(probe.selector()-(mode ? .00145 : 0))<1e-6
  },[angle,z,af],{timeout:12000}).catch(async error=>{
   const {zoomIndex,focal10,lensAF,frame}=await page.evaluate(async()=>await (await fetch('/api/state')).json())
   console.error({events,zoomIndex,focal10,lensAF,frame},await page.evaluate(()=>probe.position()))
   throw error
  })
  const s=await waitState(s=>s.zoomTarget===index&&s.zoomIndex===index&&
    s.focal10===(index?400:180)&&Number.isInteger(s.focusPosition))
  assert.deepEqual([s.state,s.lens,s.zoomIndex,s.focal10,s.lensAF],
   ['running','S-R1840',index,index?400:180,af])
  console.log('S-R1840',s.focal10/10,'mm',af?'AF':'MF',angle,'deg',z,'mm travel')
 }
 await check(0,true)
 await page.mouse.click(ax,ay)
 await check(0,false)
 await page.evaluate(()=>probe.turns=[])
 for(const dir of [1,-1]){
  await page.mouse.move(x,y)
  await page.mouse.down()
  for(let i=1;i<=18;i++){
   await page.mouse.move(x+dir*8*i,y)
   await page.waitForTimeout(20)
  }
  await page.mouse.move(x+dir*300,y)
  await page.mouse.up()
  const released=performance.now()
  await check(dir>0?236:0,false)
  console.log('Mouse up to sensor verification (ms)',Math.round(performance.now()-released))
 }
 const elapsed=await page.evaluate(()=>probe.turns.map(row=>row[2]).filter(Number.isFinite))
 const samplesMs=elapsed.sort((a,b)=>a-b)
 assert(samplesMs.length)
 console.log('Input to WebGL submission (ms): count, median, p95',samplesMs.length,
  samplesMs[Math.floor(samplesMs.length/2)],samplesMs[Math.floor(samplesMs.length*.95)])
 const [fx,fy,name]=await page.evaluate(()=>probe.contact(0,31))
 assert.equal(name,'FOCUS_RING')
 for(const af of [true,false]){
  await page.mouse.click(ax,ay)
  await check(0,af)
  if(af){
   const before=await state()
   await page.mouse.move(fx,fy)
   await page.mouse.wheel(0,80)
   await page.waitForFunction(()=>probe.focus()<0)
   const after=await waitState(s=>s.focusRing<before.focusRing)
   assert(after.focusRing<before.focusRing&&after.lensAF)
   console.log('AF input',before.focusRing,after.focusRing)
  }
 }
 const prior=await state()
 await page.mouse.move(fx,fy);await page.mouse.down()
 await page.mouse.move(fx+95,fy,{steps:5});await page.mouse.up()
 await page.waitForFunction(()=>probe.focus()>0)
 await page.waitForTimeout(550)
 const focused=await state()
 assert(focused.focusRing>0)
 console.log('Focus ring travel',focused.focusRing,'motor samples',prior.focusPosition,focused.focusPosition)
 await page.mouse.click(x,y)
 await page.waitForFunction(()=>Math.abs(probe.folded()+.01191)<1e-8)
 assert((await state()).lensRetracted)
 await page.click('button[data-view=lcd]')
 await page.click('button[data-view=front]')
 await page.waitForFunction(()=>probe.rest())
 await page.mouse.click(...await page.evaluate(()=>probe.release()))
 await page.waitForSelector('#inspectLens:visible')
 assert(!(await state()).lensMounted)
 await page.mouse.move(...await page.evaluate(()=>probe.parked()))
 await page.mouse.down()
 const [u,v]=await page.evaluate(()=>probe.mount())
 await page.mouse.move(u,v,{steps:6});await page.waitForTimeout(200);await page.mouse.up()
 await page.waitForFunction(()=>probe.seated()&&Math.abs(probe.flange()[2]+21.355)<.0001)
 const remount=await state()
 assert(remount.lensMounted&&remount.lensRetracted)
 assert.equal(remount.lensAF,false,'reattaching must preserve a manual MF selection')
 await page.click('button[data-view=top]')
 await page.waitForFunction(()=>probe.rest())
 await page.mouse.click(...(await page.evaluate(()=>probe.contact())).slice(0,2))
 await page.waitForFunction(()=>probe.folded()===0)
 assert(!(await state()).lensRetracted)
 const manual=await waitState(s=>s.live&&!s.lensAF&&s.focusPosition===7153)
 await page.mouse.move(...await page.evaluate(()=>probe.shutter()));await page.mouse.down()
 await page.waitForTimeout(450)
 assert.deepEqual(events.at(-1),['/api/shutter','1',204])
 assert.equal((await state()).focusPosition,manual.focusPosition,'MF should not start an AF sweep')
 await page.mouse.up()
 await page.waitForTimeout(300)
 assert.deepEqual(events.at(-1),['/api/shutter','0',204])
 assert(events.every(e=>e[2]===204))
 await page.click('#power')
 await page.waitForSelector('body[data-state=stopped]')
 await page.waitForFunction(()=>probe.ready())
 const [ox,oy]=await page.evaluate(()=>probe.contact())
 await page.mouse.move(ox,oy)
 await page.mouse.down()
 await page.mouse.move(ox+320,oy,{steps:10})
 await page.mouse.up()
 await waitState(s=>s.state==='stopped'&&s.zoomTarget===236&&s.zoomIndex===236&&s.focal10===400,8000)
 assert(Math.abs((await page.evaluate(()=>probe.position()))[0]-45.2)<.01)
 console.log('PASS unpowered zoom target and position')
 console.log('PASS focus input, retract, remove, reattach, extend, half-hold and release')
 console.log('PASS WebKit + FP2 + S-R1840 zoom and AF/MF selector')
}
async function live(browser){
 const {spawn}=require('node:child_process')
 const {once}=require('node:events')
 const {mkdtempSync,rmSync,mkdirSync,copyFileSync}=require('node:fs')
 // Keep the UNIX debug socket under macOS's path-length limit.
 const home=mkdtempSync(join(root,'.z'))
 try{
  const original=join(home,'Library/Application Support/FP2 Studio/1002/Original')
  mkdirSync(original,{recursive:true})
  copyFileSync(join(root,'.local/原厂资料/FP2_V101.BIN'),join(original,'FP2_V101.BIN'))
  const contents=process.argv[3]&&require('node:path').resolve(process.argv[3],'Contents')
  if(contents){
   const folder=join(original,'../Lens')
   mkdirSync(folder)
   const plf=require('node:child_process').execFileSync('/usr/bin/unzip',
    ['-p',join(root,'.local/原厂资料/S-R1840V020.zip'),'4016V020.plf'])
   require('node:fs').writeFileSync(join(folder,'4016V020.plf'),plf,{mode:0o600})
  }
  const executable=contents?join(contents,'MacOS/studio-python'):join(root,'hardware/native/.venv/bin/python')
  const args=contents?['-Bu',join(contents,'Resources/Runtime/launcher.py')]:['-Bu','src/launcher.py','--local-studio']
  const child=spawn(executable,args,
   {cwd:root,env:{...process.env,HOME:home,TMPDIR:home,FP2_UPDATE_LAB:'0'},stdio:['pipe','pipe','inherit']})
  const exit=once(child,'exit')
  try{
   const line=(await once(child.stdout,'data'))[0].toString()
   await test(browser,'http://127.0.0.1:'+line.match(/FP2_PORT=(\d+)/)[1])
  }finally{
   child.stdin.end()
   assert.equal((await exit)[0],0)
  }
 }finally{rmSync(home,{recursive:true,force:true})}
}
;(async()=>{const browser=await webkit.launch()
 try{if(process.argv[2]==='--live')await live(browser)
 else await test(browser)}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
