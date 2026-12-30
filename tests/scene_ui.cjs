// Real renderer, launcher and QEMU. Observe pixels without replacing the UI or API.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname,__dirname+'/../.local/checks']}))
const {spawn,execFileSync}=require('node:child_process')
const {once}=require('node:events')
const {mkdtempSync,rmSync}=require('node:fs')
const {join,resolve}=require('node:path')
const assert=require('node:assert/strict')

async function test(){
 const browser=await webkit.launch()
 const home=mkdtempSync('/private/tmp/fp2-scene-')
 const root=resolve(__dirname,'..'),py=join(root,'hardware/native/.venv/bin/python')
 const app=process.argv[3]?resolve(process.argv[3],'Contents'):null
 const runtime=app?join(app,'Resources/Runtime'):root
 const exec=app?join(app,'MacOS/studio-python'):py
 execFileSync(exec,[require('./paths.cjs').launcher(runtime),'--prepare',resolve(__dirname,'../.local/原厂资料/FP2_V101.BIN')],
  {cwd:runtime,env:{...process.env,HOME:home}})
 const p=spawn(exec,['-Bu',require('./paths.cjs').launcher(runtime)],{cwd:runtime,env:{...process.env,HOME:home}})
 p.stderr.pipe(process.stderr)
 try{
  const port=(await once(p.stdout,'data'))[0].toString().match(/FP2_PORT=(\d+)/)[1]
  const page=await browser.newPage({viewport:{width:1280,height:820}})
  const errors=[],keys=[],touches=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.url().endsWith('/api/touch'))touches.push(r)})
  page.on('request',r=>{if(r.url().endsWith('/api/key'))keys.push(r.postData())})
  await page.route('**/app.js',async route=>{
   const response=await route.fetch()
   await route.fulfill({response,body:await response.text()+`
    window.pixel=(x,y)=>Array.from(feed.image.data.slice((y*1024+x)*4,(y*1024+x)*4+3)).reverse().join()
    window.pos=name=>{
     const v=pieces.get(name).joint.getWorldPosition(V()).project(camera)
     return [(1+v.x)*width/2,(1-v.y)*height/2]
    }
    window.atRest=()=>loaded&&!dirty&&Math.abs(yaw-ty)<.0001&&Math.abs(pitch-tp)<.0001
    window.stock=()=>lcd.material===screenMat
    window.hash=async()=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',feed.image.data)).slice(0,5),x=>x.toString(16).padStart(2,'0')).join('')
    window.frameID=()=>lastFrame
   `})
  })
  await page.goto('http://127.0.0.1:'+port)
  const click=async key=>page.mouse.click(...await page.evaluate(key=>pos(key),key))
  const ready=()=>page.waitForFunction(()=>window.atRest?.())
  const shot=async name=>{if(process.argv[2])await page.screenshot({path:join(process.argv[2],name+'.png')})}
  await page.waitForFunction(()=>window.pixel?.(146,340)==='255,0,9'&&stock())
  await ready()
  await shot('camera')
  await page.click('#sceneInput')
  await shot('source')
  await page.setInputFiles('#sceneFile',{name:'bad.png',mimeType:'image/png',buffer:Buffer.from('invalid')})
  await page.waitForFunction(()=>/请选择|无法读取/.test(document.querySelector('#sceneNote').textContent))
  assert.equal(await page.evaluate(()=>pixel(146,340)),'255,0,9')
  const buffer=execFileSync(py,['-B','-c','from image_source import fixture;import sys;sys.stdout.buffer.write(fixture())'],{cwd:__dirname})
  await page.setInputFiles('#sceneFile',{name:'local.png',mimeType:'image/png',buffer})
  await page.waitForFunction(()=>pixel(320,341)==='228,0,0'&&pixel(720,341)==='0,255,0')
  await page.click('#sceneInput')
  await page.click('[data-source=chart]')
  await page.waitForFunction(()=>pixel(146,340)==='255,0,9')
  await page.click('button[data-view=top]')
  await ready()
  const [x,y]=await page.evaluate(()=>pos('SHUTTER'))
  await page.mouse.move(x,y)
  await page.mouse.down()
  const b=await page.locator('#fullPress').boundingBox()
  assert(b)
  await page.mouse.move(b.x+b.width/2,b.y+b.height/2,{steps:8})
  await page.mouse.up()
  await page.waitForFunction(()=>document.querySelector('#toast').textContent.includes('.JPG'))
  await page.click('button[data-view=rear]')
  await ready()
  await page.click('#card')
  await page.getByRole('button',{name:'本机导出'}).click()
  await shot('storage')
  await page.locator('#sdEntries button').filter({hasText:'.JPG'}).first().click()
  await page.waitForFunction(()=>!stock())
  await page.mouse.click(...await page.evaluate(()=>pos('LCD')))
  // Tapping the local preview dismisses it without touching the guest.
  await page.waitForFunction(()=>stock()&&document.querySelector('#review').hidden)
  await page.click('#card')
  await page.getByRole('button',{name:'本机导出'}).click()
  await page.locator('#sdEntries button').filter({hasText:'.JPG'}).first().click()
  await page.waitForFunction(()=>!stock())
  await page.mouse.click(...await page.evaluate(()=>pos('PLAY')))
  await page.waitForFunction(()=>stock()&&document.querySelector('#review').hidden)
  assert.equal(await page.evaluate(()=>stock()&&document.querySelector('#review').hidden),true)
  assert(keys.includes('p'))
  assert.equal(await page.isVisible('#freshPlayback'),false)
  await page.click('button[data-view=lcd]')
  await page.waitForSelector('body[data-state=running]',{timeout:45000})
  const waitFrame=async check=>{
   for(let i=0;i<90;i++){
    const f=await page.evaluate(async()=>[await hash(),stock(),frameID(),pixel(146,340),document.body.dataset.state])
    if(f[1]&&check(f))return f
    await page.waitForTimeout(150)
   }
   throw Error('LCD did not present expected frame '+await page.evaluate(()=>[pixel(146,340),frameID(),document.body.dataset.state]))
  }
  const review=f=>{
   const [r,g,b]=f[3].split(',').map(Number)
   return r>=250&&r<255&&g<=4&&b>=5&&b<=12
  }
  const play=await waitFrame(review)
  console.log('LCD playback',play)
  await page.waitForTimeout(600)
  await click('DISPLAY')
  console.log('DISPLAY',await waitFrame(f=>f[2]>play[2]&&review(f)&&f[0]!==play[0]))
  await page.waitForTimeout(650)
  await shot('playback')
  await click('DISPLAY')
  await page.waitForFunction(()=>pixel(821,113)==='255,255,255'&&pixel(821,241)==='255,255,255')
  await page.waitForTimeout(650)
  await shot('histogram')
  assert.equal(await page.isVisible('#freshPlayback'),false)
  await click('MENU')
  console.log('PLAY tab',await waitFrame(f=>f[0]==='c1a59ce2ab'))
  await page.waitForTimeout(400)
  await shot('menu')
  assert.deepEqual(errors,[])
  assert.deepEqual(touches,[],'local preview must not send contacts to the camera')
  console.log('WebKit + QEMU · chart, invalid and valid upload, shutter, local preview, PLAY, remount, DISPLAY, stock PLAY tab',keys)
 } finally {
  p.stdin.end()
  await browser.close()
  if(p.exitCode===null)await once(p,'exit')
  rmSync(home,{recursive:true})
 }
}
test().catch(e=>{console.error(e);process.exitCode=1})
