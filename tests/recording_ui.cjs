// WebKit on the Studio mesh, including rejected and delayed encoder requests.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname+'/../.local/checks']}))
const {join,extname}=require('node:path')
const {readFileSync}=require('node:fs')
const assert=require('node:assert/strict')
const root=join(__dirname,'..')
async function test(browser){
 const page=await browser.newPage({viewport:{width:1280,height:820}})
 page.setDefaultTimeout(10000)
 const calls=[],errors=[]
 let active=false,deny=true,gate,notify=true
 page.on('pageerror',e=>errors.push(e.message))
 await page.route('http://127.0.0.1:4242/**',async route=>{
  const path=new URL(route.request().url()).pathname
  if(path==='/api/display')return route.fulfill({json:{state:'running',firmware:'builtin',frame:0,recNotify:notify}})
  if(path==='/api/card')return route.fulfill({json:{recording:active,elapsed:4}})
  if(path==='/api/record'||path==='/api/finish'){
   calls.push(path)
   if(deny)return route.fulfill({status:409,json:{error:'测试拒绝'}})
   if(gate)await gate
   active=path==='/api/record'
   return route.fulfill({json:{recording:active}})
  }
  if(path.startsWith('/api/'))return route.fulfill({json:{}})
  const file=require('./paths.cjs').resource(root,path)
  const contentType={'.html':'text/html','.js':'text/javascript','.css':'text/css','.glb':'model/gltf-binary','.wav':'audio/wav','.png':'image/png'}[extname(file)]
  if(path==='/app.js')return route.fulfill({contentType,body:readFileSync(file,'utf8')+`
   window.captures=[]
   window.probe={
    ready:()=>loaded&&state==='running'&&!dirty&&!media.busy()&&yaw===ty&&pitch===tp,
    rec:()=>{
     const p=pieces.get('REC').joint.getWorldPosition(V()).project(camera)
     return [(1+p.x)*width/2,(1-p.y)*height/2]
    },
    lights:()=>{
     const lit=[]
     model.traverse(o=>{
      if(!o.isMesh)return
      for(const m of [].concat(o.material)){
       if(m.name.startsWith('REC ')&&m.emissive.r*m.emissiveIntensity>0)lit.push(m.name)
      }
     })
     return lit.sort()
    }
   }`})
  if(path==='/mechanics.js')return route.fulfill({contentType,body:readFileSync(file,'utf8')
   .replace(/export (async )?function recordTone\(on\)\s*\{/,'export function recordTone(on){captures.push(on);return;} $1function original(on){')})
  return route.fulfill({path:file,contentType})
 })
 await page.goto('http://127.0.0.1:4242/')
 const ready=()=>page.waitForFunction(()=>window.probe?.ready())
 const lights=()=>page.evaluate(()=>probe.lights())
 const audio=()=>page.evaluate(()=>captures)
 const click=async()=>page.mouse.click(...await page.evaluate(()=>probe.rec()))
 await ready()
 await page.click('button[data-view=top]');await ready()
 await click();await ready()
 assert.deepEqual(calls,['/api/record'])
 assert.deepEqual(await lights(),[])
 assert.deepEqual(await audio(),[])
 deny=false
 let resume
 gate=new Promise(resolve=>resume=resolve)
 await click()
 await page.waitForTimeout(150)
 assert.deepEqual(await lights(),[])
 assert.deepEqual(await audio(),[])
 resume();gate=null
 await page.waitForSelector('#recording:visible')
 await ready()
 assert.deepEqual(await lights(),['REC front','REC top'])
 assert.deepEqual(await audio(),[true])
 if(process.argv[2])await page.screenshot({path:join(process.argv[2],'top.png')})
 await page.click('button[data-view=front]');await ready()
 if(process.argv[2])await page.screenshot({path:join(process.argv[2],'front.png')})
 notify=false
 await page.waitForFunction(()=>probe.lights().length===1)
 assert.deepEqual(await lights(),['REC top'])
 await page.reload();await ready()
 await page.waitForSelector('#recording:visible')
 assert.deepEqual(await lights(),['REC top'])
 assert.deepEqual(await audio(),[])
 await page.click('button[data-view=top]');await ready()
 await click();await page.waitForSelector('#recording',{state:'hidden'});await ready()
 assert.deepEqual(await lights(),[])
 assert.deepEqual(await audio(),[false])
 assert.deepEqual(calls,['/api/record','/api/record','/api/finish'])
 assert.deepEqual(errors,[])
 console.log('PASS REC start, rejection, delayed response, front tally option, restored recording and stop')
}
;(async()=>{const browser=await webkit.launch();try{await test(browser)}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1})
