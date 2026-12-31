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
 const display={state:'stopped',firmware:'builtin',frame:0,zoomIndex:0,focal10:180,lensAF:false}
 const errors=[],commands=[]
 let reject=false
 let requests=0
 page.on('pageerror',e=>errors.push(e.message))
 const url=host||'http://127.0.0.1:4242'
 if(!host)await page.route(url+'/**',async route=>{
  const path=new URL(route.request().url()).pathname
  if(path==='/api/display')return route.fulfill({json:display})
  if(route.request().method()==='POST'){
   commands.push(path)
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
    await new Promise(resolve=>setTimeout(resolve,20))
    display.zoomIndex=value
    // Deliberately report just one intermediate focal length: a small
    // wheel tick must follow the readback rather than a JS focal estimate.
    display.focal10=value===0?180:value===236?400:280
    return route.fulfill({status:204})
   }
  }
  if(path.startsWith('/api/'))return route.fulfill({json:{}})
  if(path==='/lens/S-R1840.glb'){
   requests++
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
    attached:()=>!!lens?.visible,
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
   }`})
 })
 await page.goto(url+'/')
 if(host){
  await checkLive(page)
  assert.deepEqual(errors,[])
  return
 }
 await page.waitForFunction(()=>window.probe?.ready())
 assert.equal(requests,0)
 display.lens='S-R1840'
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
 await page.mouse.click(ax,ay)
 await page.waitForFunction(()=>probe.selector()===0)
 assert.equal(display.lensAF,false)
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
 assert(commands.length&&commands.every(cmd=>['/api/lens/zoom','/api/lens/af'].includes(cmd)))
 display.lens=null
 await page.waitForFunction(()=>!probe.attached()&&probe.ready())
 assert.equal(requests,1)
 assert.deepEqual(errors,[])
 console.log('PASS S-R1840 framing, release, zoom drag, wheel, AF/MF switch, rejected inputs and detached body')
}
async function checkLive(page){
 const events=[]
 page.on('response',r=>{
  if(r.url().includes('/api/lens/'))events.push([new URL(r.url()).pathname,r.request().postData(),r.status()])
 })
 await page.waitForFunction(()=>window.probe?.attached()&&probe.live(),null,{timeout:45000})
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
  const s=await page.evaluate(async()=>await (await fetch('/api/state')).json())
  assert.deepEqual([s.state,s.lens,s.zoomIndex,s.focal10,s.lensAF],
   ['running','S-R1840',index,index?400:180,af])
  console.log('S-R1840',s.focal10/10,'mm',af?'AF':'MF',angle,'deg',z,'mm travel')
 }
 await check(0,false)
 for(const dir of [1,-1]){
  await page.mouse.move(x,y)
  await page.mouse.down()
  await page.mouse.move(x+dir*300,y,{steps:10})
  await page.mouse.up()
  await check(dir>0?236:0,false)
 }
 for(const af of [true,false]){
  await page.mouse.click(ax,ay)
  await check(0,af)
 }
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
  const child=spawn(join(root,'hardware/native/.venv/bin/python'),['-Bu','src/launcher.py','--local-studio'],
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
