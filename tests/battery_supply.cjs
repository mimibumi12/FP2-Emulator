// Real WebKit gestures, loopback bridge and QEMU in an isolated profile.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname+'/../.local/checks']}))
const {join,resolve}=require('node:path')
const {spawn,execFileSync}=require('node:child_process')
const {once}=require('node:events')
const {mkdtempSync,rmSync}=require('node:fs')
const assert=require('node:assert/strict')
const root=resolve(__dirname,'..')
async function run(){
 const contents=process.argv[2]&&resolve(process.argv[2],'Contents')
 const runtime=contents?join(contents,'Resources/Runtime'):root
 const python=contents?join(contents,'MacOS/studio-python'):join(runtime,'hardware/native/.venv/bin/python')
 const home=mkdtempSync('/private/tmp/fp2-batt-')
 const env={...process.env,HOME:home}
 const browser=await webkit.launch()
 let proc
 try{
  execFileSync(python,[require('./paths.cjs').launcher(runtime),'--prepare',join(root,'.local/原厂资料/FP2_V101.BIN')],{env,cwd:runtime})
  proc=spawn(python,['-Bu',require('./paths.cjs').launcher(runtime)],{env,cwd:runtime})
  proc.stderr.resume()
  const origin='http://127.0.0.1:'+(await once(proc.stdout,'data'))[0].toString().match(/FP2_PORT=(\d+)/)[1]
  const page=await browser.newPage({viewport:{width:1280,height:840}})
  const errors=[],writes=[]
  page.setDefaultTimeout(40000)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.method()==='POST')writes.push([new URL(r.url()).pathname,r.postData()])})
  await page.route('**/app.js',async route=>{
   const response=await route.fetch()
   await route.fulfill({response,body:await response.text()+`
    function project(p){
     p.project(camera)
     const x=(p.x+1)*width/2,y=(1-p.y)*height/2
     return [x,y,pointing(x,y)]
    }
    const obj=name=>model.getObjectByName('Battery '+name)
    window.test={
     aim:(a,b,z)=>{changeView('free');yaw=ty=a;pitch=tp=b;zoom=targetZoom=z;dirty=true},
     ready:()=>loaded&&state==='running'&&lcd.visible&&lcd.material===screenMat&&!transition,
     idle:()=>!transition&&state==='stopped'&&!lcd.visible,
     point:p=>project(obj('compartment').localToWorld(V(...p))),
     power:()=>project(pieces.get('POWER').joint.getWorldPosition(V())),
     pack:()=>project(obj('pack').getWorldPosition(V())),
     sd:()=>project(model.getObjectByName('SD card').getWorldPosition(V())),
     sdParked:()=>battery.cardParked(),
     sdHeight:()=>model.getObjectByName('SD card').position.z,
     lever:()=>pieces.get('POWER').amount,
     slide:()=>battery.fraction()
    }`})
  })
  const ready=()=>page.waitForFunction(()=>window.test?.ready())
  const shot=async name=>{if(process.argv[3])await page.screenshot({path:join(process.argv[3],name+'.png')})}
  const wait=ms=>page.waitForTimeout(ms)
  async function aim(a=0,b=-1.568,z=1){
   await page.evaluate(p=>test.aim(...p),[a,b,z]);await wait(200)
  }
  const xy=async key=>page.evaluate(k=>k==='park'?test.pack():k==='sdPark'?test.sd():k==='power'?test.power():test.point(({SD:[50.1,9.94,30.45],LOCK:[57.6,4.75,34.5],PACK:[48,-2,30],RELEASE:[32.7,6.7,31],DOOR:[19,-3,63]})[k]),key)
  async function tap(key){
   const [x,y,name]=await xy(key)
   assert.equal(name,key==='park'?'BATTERY_PACK':key==='sdPark'?'BATTERY_SD':key==='power'?'POWER':'BATTERY_'+key)
   if(key==='park'||key==='sdPark'){
    const [u,v]=await xy(key==='park'?'PACK':'SD')
    await page.mouse.move(x,y);await page.mouse.down()
    await page.mouse.move(u,v,{steps:10})
    await wait(160)
    await page.mouse.up()
   }else await page.mouse.click(x,y)
   await page.mouse.move(45,110)
  }
  await page.goto(origin)
  await ready()
  await aim()
  await tap('LOCK');await wait(500)
  assert(await page.evaluate(()=>test.ready()))
  await shot('installed')
  const contact=async(key,value)=>{
   const ack=page.waitForResponse(r=>r.url()===origin+'/api/sd-contact')
   await tap(key)
   const reply=await ack
   const body=await reply.json()
   assert.equal(reply.status(),200,JSON.stringify(body))
   assert.equal(body.sdPresent,value)
   await wait(300)
   assert.equal((await (await fetch(origin+'/api/state')).json()).sdPresent,value)
  }
  await contact('SD',false)
  await shot('popped')
  await tap('SD')
  await page.waitForFunction(()=>test.sdParked())
  await shot('no-card')
  assert.equal((await fetch(origin+'/api/sd?dir=')).status,200)
  assert(await page.isEnabled('#card'))
  await page.reload()
  await ready()
  await aim()
  await page.waitForFunction(()=>test.sdParked())
  await contact('sdPark',true)
  assert.equal((await fetch(origin+'/api/sd?dir=')).status,409)
  assert(await page.isDisabled('#card'))
  await page.waitForFunction(()=>test.sdHeight()===14.47)
  assert.deepEqual(writes.splice(0),[['/api/sd-contact','0'],['/api/sd-contact','1']])
  console.log('PASS live SD ejection, removal, absent after reload, reload into closed slot and remount')

  await tap('RELEASE');await page.waitForFunction(()=>test.idle())
  await wait(240)
  assert(await page.isDisabled('#restart'))
  assert.equal(await page.textContent('#state'),'未装电池')
  assert.equal(await page.evaluate(()=>test.lever()),0)
  await tap('PACK');await wait(1050)
  await shot('empty')
  await aim(.04,.06)
  await shot('parked')
  const [x,y]=await xy('park')
  assert(x<230&&y<500)
  await aim(0,1.569)
  await tap('power');await wait(400)
  assert((await page.evaluate(()=>test.lever()))>.99)
  await page.click('#power');await wait(450)
  assert((await page.evaluate(()=>test.lever()))<.01)
  assert(await page.evaluate(()=>test.idle()))
  assert.deepEqual(writes,[['/api/battery','01'],['/api/battery','00'],['/api/battery','01']])
  await aim()
  await tap('park');await ready()
  assert.equal(writes.at(-1)[1],'11')
  console.log('PASS contact loss, switch independent from battery, no start without battery, automatic cold boot')
  await page.click('#power');await page.waitForFunction(()=>test.idle())
  await tap('RELEASE');await wait(500)
  await tap('PACK');await wait(1040)
  await tap('DOOR');await wait(500)
  assert.equal(await page.evaluate(()=>test.slide()),0)
  await page.reload()
  await page.waitForFunction(()=>window.test?.idle()&&document.querySelector('#state').textContent==='未装电池')
  await wait(400)
  await aim();await tap('park');await wait(1800)
  assert(await page.evaluate(()=>test.idle()))
  assert.equal(writes.at(-1)[1],'10')
  await page.click('#power');await ready()
  assert.equal(writes.at(-1)[0],'/api/start')
  assert.deepEqual(errors,[])
  console.log('PASS empty compartment survives reload, reinsertion with OFF stays off, manual start')
 }finally{
  if(proc)proc.stdin.end()
  await browser.close()
  if(proc&&proc.exitCode===null&&!proc.signalCode)await once(proc,'exit')
  rmSync(home,{recursive:true})
 }
}
run().catch(e=>{console.error(e);process.exitCode=1})
