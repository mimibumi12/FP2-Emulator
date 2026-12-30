// Test the unmodified local server and renderer. A temporary WebKit route
// observes texture uploads and render submission, never replaces the frames.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname,__dirname+'/../.local/checks']}))
const {spawn,execFileSync}=require('node:child_process')
const {once}=require('node:events')
const {mkdtempSync,rmSync}=require('node:fs')
const {join,resolve}=require('node:path')
const assert=require('node:assert/strict')

async function test(){
 const browser=await webkit.launch()
 const home=mkdtempSync('/private/tmp/fp2-window-latency-')
 const app=process.argv[2]?resolve(process.argv[2],'Contents'):null
 const runtime=app?join(app,'Resources/Runtime'):resolve(__dirname,'..')
 const py=app?join(app,'MacOS/studio-python'):join(runtime,'hardware/native/.venv/bin/python')
 execFileSync(py,[require('./paths.cjs').launcher(runtime),'--prepare',resolve(__dirname,'../.local/原厂资料/FP2_V101.BIN')],
  {cwd:runtime,env:{...process.env,HOME:home}})
 const p=spawn(py,['-Bu',require('./paths.cjs').launcher(runtime)],{cwd:runtime,env:{...process.env,HOME:home}})
 p.stderr.resume()
 try{
  const port=(await once(p.stdout,'data'))[0].toString().match(/FP2_PORT=(\d+)/)[1]
  const page=await browser.newPage({viewport:{width:1220,height:790}})
  const errors=[],writes=[]
  page.on('request',r=>{
   if(r.method()==='POST')writes.push([new URL(r.url()).pathname,r.postData()])
  })
  page.on('pageerror',e=>errors.push(e.message))
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text())})
  page.setDefaultTimeout(15000)
  await page.route('**/app.js',async route=>{
   const response=await route.fetch()
   const js=await response.text()
   await route.fulfill({response,body:js+`
    const original=renderer.render.bind(renderer)
    window.controlPoint=name=>{
     const part=pieces.get(name)
     const view=part.normal.y?topCamera:camera
     const pt=part.joint.getWorldPosition(V()).project(view)
     return [(1+pt.x)*width/2,(1-pt.y)*height/2]
    }
    window.shown=[]
    window.isMenu=async()=>lcd.material===screenMat&&Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",feed.image.data)).slice(0,5),v=>v.toString(16).padStart(2,"0")).join("")==="07575be14c"
    renderer.render=(...args)=>{
     original(...args)
     const u=lcd.material.uniforms
     const tile=u?.tile?.value
     const id=!lcd.visible?-2:tile?tile.x+7*tile.y:-1
     if(shown.at(-1)?.id!==id)shown.push({id,at:Math.round(performance.now())})
    }
   `})
  })
  await page.goto('http://127.0.0.1:'+port)
  const wait=id=>page.waitForFunction(id=>window.shown?.at(-1)?.id===id,id)
  const shot=async name=>{
   if(process.argv[3])await page.screenshot({path:join(process.argv[3],name+'.png')})
  }
  const toggle=()=>page.click('#power')
  await page.waitForSelector('#loading',{state:'hidden'})
  await wait(0)
  await page.waitForTimeout(600)
  await shot('startup')
  await wait(-1)
  await page.click('[data-view=lcd]')
  await page.waitForTimeout(800)
  await toggle()
  await page.waitForFunction(()=>shown.at(-1).id>=4)
  await shot('ring')
  await page.waitForFunction(()=>shown.at(-1).id>=20)
  await shot('shutdown')
  await wait(41)
  await page.waitForTimeout(165)
  await shot('off')
  const tiles=await page.evaluate(()=>shown.filter(e=>e.id>0))
  console.log('shutdown frames',tiles.map(e=>e.id).join(','),'duration ms',tiles.at(-1).at-tiles[0].at)
  assert(tiles.length>=15 && tiles.every((e,i)=>!i||e.id>tiles[i-1].id))
  const tap=async name=>page.mouse.click(...await page.evaluate(n=>controlPoint(n),name),{delay:100})
  for(const name of ['MENU','PLAY','SHUTTER','REC','MODE_SWITCH'])await tap(name)
  assert.deepEqual(writes.map(([path])=>path),['/api/stop'])
  assert.equal(await page.textContent('#toast'),'')
  await toggle()
  await wait(0)
  await wait(-1)
  await page.waitForTimeout(600)
  assert.deepEqual(writes.map(([path])=>path),['/api/stop','/api/start','/api/key'])
  assert.equal(writes.at(-1)[1],'X')
  await tap('MODE_SWITCH')
  await page.waitForTimeout(900)
  assert.equal(writes.at(-1)[1],'Y')
  await toggle()
  await page.waitForFunction(()=>shown.at(-1).id>=2)
  await toggle()
  await wait(0)
  await page.waitForSelector('body[data-state=running]')
  await tap('MENU')
  await wait(-1)
  await page.waitForFunction(()=>isMenu(),null,{timeout:2000})
  await page.waitForTimeout(1500)
  assert.equal(await page.evaluate(()=>shown.at(-1).id),-1)
  await shot('resumed')
  await page.click('#restart')
  await wait(0)
  await wait(-1)
  assert.deepEqual(errors,[])
  console.log('cold boot, shutdown, wake, interrupted shutdown, MENU and reboot OK')
 } finally {
  p.stdin.end()
  await browser.close()
  if(p.exitCode===null)await once(p,'exit')
  rmSync(home,{recursive:true})
 }
}
test().catch(e=>{console.error(e);process.exitCode=1})
