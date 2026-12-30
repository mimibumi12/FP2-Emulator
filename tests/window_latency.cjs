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
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.route('**/app.js',async route=>{
   const response=await route.fetch()
   const js=await response.text()
   assert(js.includes('renderer.render(scene,camera)'))
   await route.fulfill({response,body:js+`
    const original=renderer.render.bind(renderer)
    const probe=window.probe={hash:'', samples:[], pending:null}
    window.keyPoint=key=>{
     const pt=pieces.get(keyName(key)).joint.getWorldPosition(V())
     pt.y+=key==='UP'?9:key==='DOWN'?-9:0
     pt.project(camera)
     return [(1+pt.x)*width/2,(1-pt.y)*height/2]
    }
    let serial=-1
    document.addEventListener('pointerdown',e=>{
     if(e.target===canvas)probe.pending={key:pointing(e.clientX,e.clientY),at:performance.now()}
    },true)
    renderer.render=(...args)=>{
     original(...args)
     if(!lcd.visible||lcd.material!==screenMat||serial===lastFrame)return
     serial=lastFrame
     const at=performance.now(), input=probe.pending
     const pixels=feed.image.data
     crypto.subtle.digest('SHA-256',pixels).then(d=>{
      probe.hash=Array.from(new Uint8Array(d).slice(0,5),v=>v.toString(16).padStart(2,'0')).join('')
      if(input&&input===probe.pending){
       probe.samples.push([input.key,probe.hash,Math.round(at-input.at)])
      }
     })
    }
   `})
  })
  await page.goto('http://127.0.0.1:'+port)
  await page.waitForSelector('body[data-state=running]')
  await page.click('button[data-view=lcd]')
  await page.waitForTimeout(700)
  async function send(key,target){
   const index=await page.evaluate(()=>probe.samples.length)
   await page.mouse.click(...await page.evaluate(key=>keyPoint(key),key),{delay:65})
   await page.waitForFunction(([index,h])=>probe.samples.slice(index).some(row=>row[1]===h),[index,target],{timeout:4500})
   return page.evaluate(([index,h])=>probe.samples.slice(index).find(row=>row[1]===h)[2],[index,target])
  }
  const menu='07575be14c'
  console.log('first MENU',await send('MENU',menu))
  const times=[]
  for(let i=0;i<12;i++){
   await page.waitForTimeout(360)
   times.push(i%2?await send('UP',menu):await send('DOWN','af5214c824'))
  }
  console.log('direction ms',times)
  const sorted=times.slice().sort((a,b)=>a-b)
  console.log('median ms',(sorted[5]+sorted[6])/2)
  if(process.argv[3])await page.screenshot({path:process.argv[3]})
  if(process.env.TEST_IDLE){
   await page.waitForTimeout(13500)
   console.log('after 13.5 s idle DOWN ms',await send('DOWN','af5214c824'))
  }
  assert.deepEqual(errors,[])
 } finally {
  p.stdin.end()
  await browser.close()
  if(p.exitCode===null)await once(p,'exit')
  rmSync(home,{recursive:true})
 }
}
test().catch(e=>{console.error(e);process.exitCode=1})
