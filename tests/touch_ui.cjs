// WebKit mouse events → projected LCD → loopback → 1002's own AF box.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname,__dirname+'/../.local/checks']}))
const {spawn,execFileSync}=require('node:child_process')
const {once}=require('node:events')
const {mkdtempSync,rmSync}=require('node:fs')
const {join,resolve}=require('node:path')
const assert=require('node:assert/strict')

async function test(){
 const browser=await webkit.launch()
 const home=mkdtempSync('/private/tmp/fp2-touch-')
 const app=process.argv[2]&&resolve(process.argv[2],'Contents')
 const runtime=app?join(app,'Resources/Runtime'):resolve(__dirname,'..')
 const exec=app?join(app,'MacOS/studio-python'):join(runtime,'hardware/native/.venv/bin/python')
 execFileSync(exec,[require('./paths.cjs').launcher(runtime),'--prepare',resolve(__dirname,'../.local/原厂资料/FP2_V101.BIN')],
  {cwd:runtime,env:{...process.env,HOME:home}})
 const p=spawn(exec,['-Bu',require('./paths.cjs').launcher(runtime)],{cwd:runtime,env:{...process.env,HOME:home}})
 p.stderr.pipe(process.stderr)
 try{
  const port=(await once(p.stdout,'data'))[0].toString().match(/FP2_PORT=(\d+)/)[1]
  const page=await browser.newPage({viewport:{width:1280,height:820}})
  const errors=[],keys=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.url().endsWith('/api/key'))keys.push(r.postData())})
  await page.route('**/app.js',async route=>{
   const response=await route.fetch()
   await route.fulfill({response,body:await response.text()+`
    window.angle=()=>T.MathUtils.radToDeg(tilt)
    window.ready=()=>loaded&&!dirty&&state==='running'&&lcd.material===screenMat&&lcd.visible&&
     Math.abs(yaw-ty)<.0001&&Math.abs(pitch-tp)<.0001&&(pose!=='lcd'||camera===backCamera)
    window.project=(x,y)=>{
     const pt=lcd.localToWorld(V((x/1024-.5)*.0668,(.5-y/682)*.04449,0)).project(camera)
     return [(1+pt.x)*width/2,(1-pt.y)*height/2]
    }
    window.box=([x,y])=>{
     const bytes=feed.image.data
     let left=1024,right=0,top=682,bottom=0
     for(let j=y-38;j<=y+38;j++)for(let i=x-38;i<=x+38;i++){
      const k=4*(j*1024+i)
      if(bytes[k]<248||bytes[k+1]<248||bytes[k+2]<248)continue
      left=Math.min(left,i);right=Math.max(right,i);top=Math.min(top,j);bottom=Math.max(bottom,j)
     }
     return right-left>=48&&bottom-top>=48&&Math.abs((left+right)/2-x)<5&&Math.abs((top+bottom)/2-y)<5
    }
    window.cancel=()=>canvas.dispatchEvent(new PointerEvent('pointercancel',{pointerId:press.id}))
   `})
  })
  await page.goto('http://127.0.0.1:'+port)
  const ready=()=>page.waitForFunction(()=>window.ready?.(),null,{timeout:45000})
  const at=(x,y)=>page.evaluate(a=>project(...a),[x,y])
  const box=(x,y)=>page.waitForFunction(a=>box(a),[x,y],{timeout:7000})
  const samples=[]
  await page.route('**/api/touch',async route=>{
   const bytes=route.request().postDataBuffer()
   samples.push([bytes.readUInt16LE(),bytes.readUInt16LE(2)])
   await route.continue()
  })
  const up=[65535,65535],mouse=page.mouse
  const shot=async name=>{if(process.argv[3])await page.screenshot({path:join(process.argv[3],name+'.png')})}
  await ready()
  await mouse.click(...await at(250,342))
  await box(250,342)
  assert.equal(samples.length,2)
  assert.deepEqual(samples.at(-1),up)
  await shot('机背点选')
  await mouse.move(...await at(735,260))
  await mouse.down()
  await mouse.move(...await at(430,218),{steps:10})
  await box(430,218)
  await mouse.up()
  assert.equal(await page.evaluate(()=>angle()),0)
  // Dragging the bezel must tilt the LCD without delivering another contact.
  const edge=await at(510,734)
  await mouse.move(...edge)
  await mouse.down()
  await mouse.move(edge[0],edge[1]-108,{steps:5})
  await mouse.up()
  await ready()
  assert.ok(await page.evaluate(()=>angle())>10)
  assert.equal(samples.filter(([x])=>x===65535).length,2)
  await mouse.click(...await at(620,180))
  await box(620,180)
  await shot('翻屏点选')
  await page.click('button[data-view=lcd]')
  await ready()
  await mouse.click(...await at(750,324))
  await box(750,324)
  await shot('放大点选')
  await mouse.move(...await at(410,210))
  await mouse.down()
  await page.evaluate(()=>cancel())
  await mouse.up()
  await page.waitForTimeout(180)
  assert.deepEqual(samples.at(-1),up)
  for(const interrupt of ['leave','blur']){
   const before=samples.length
   await mouse.move(...await at(650,330))
   await mouse.down()
   if(interrupt==='leave')await mouse.move(90,320)
   else await page.evaluate(()=>window.dispatchEvent(new Event('blur')))
   await mouse.up()
   await page.waitForTimeout(150)
   assert.equal(samples.length,before+2)
   assert.deepEqual(samples.at(-1),up)
  }
  const n=samples.length
  await mouse.click(90,320)
  await mouse.click(...await at(250,342),{button:'right'})
  await page.click('#power')
  await page.waitForSelector('body[data-state=stopped]')
  await mouse.click(...await at(250,342))
  assert.equal(samples.length,n)
  await page.unroute('**/api/touch')
  const status=bytes=>page.evaluate(async bytes=>(await fetch('/api/touch',{
   method:'POST',body:new Uint8Array(bytes),headers:{'Content-Type':'text/plain'}
  })).status,bytes)
  assert.equal(await status([0,0,0,0]),409)
  assert.equal(await status([0,4,0,0]),400)
  assert.equal(await status([0,0,170,2]),400)
  assert.equal(await status([0,0,0]),400)
  assert.deepEqual(keys,[])
  assert.deepEqual(errors,[])
  console.log('OK · WebKit + QEMU: rear tap, drag, bezel, tilted panel, LCD, cancel, outside, right-click, standby')
 } finally {
  p.stdin.end()
  await browser.close()
  if(p.exitCode===null)await once(p,'exit')
  rmSync(home,{recursive:true})
 }
}
test().catch(e=>{console.error(e);process.exitCode=1})
