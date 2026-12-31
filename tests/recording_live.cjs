// Live Studio + isolated original 1.01 disk + WebKit. No mocked API replies.
const assert=require('node:assert/strict')
const {once}=require('node:events')
const {spawn,execFileSync}=require('node:child_process')
const {mkdtempSync,mkdirSync,copyFileSync,readdirSync,rmSync,statSync}=require('node:fs')
const {join,basename}=require('node:path')
const {webkit}=require(require.resolve('playwright',{paths:[__dirname+'/../.local/checks']}))
const root=join(__dirname,'..')

async function test(browser,origin,home){
 const page=await browser.newPage({viewport:{width:1280,height:820}})
 page.setDefaultTimeout(30000)
 const errors=[],calls=[]
 page.on('pageerror',e=>errors.push(e.message))
 page.on('response',r=>{
  const path=new URL(r.url()).pathname
  if(['/api/record','/api/finish','/api/speaker-bank'].includes(path))calls.push([path,r.status()])
 })
 // Observe real AudioBuffer starts. Cut only the last edge to the speakers.
 await page.addInitScript(()=>{
  const connect=AudioNode.prototype.connect,start=AudioBufferSourceNode.prototype.start
  window.tones=[]
  AudioNode.prototype.connect=function(dst,...rest){
   if(dst===this.context.destination)return dst
   return connect.call(this,dst,...rest)
  }
  AudioBufferSourceNode.prototype.start=function(...args){
   if([3600,6000].includes(this.buffer?.length))tones.push([this.buffer.length,this.buffer.sampleRate])
   return start.call(this,...args)
  }
 })
 // Append read-only probes to the actual served module for projection and lights.
 await page.route(origin+'/app.js',async route=>{
  const response=await route.fetch()
  await route.fulfill({response,body:(await response.text())+`
   window.recProbe={
    ready:()=>loaded&&state==='running'&&!media.busy()&&yaw===ty&&pitch===tp,
    xy:()=>{const p=pieces.get('REC').joint.getWorldPosition(V()).project(camera)
            return [(1+p.x)*width/2,(1-p.y)*height/2]},
    lit:()=>recLights.filter(({glow,lamp})=>glow.visible&&lamp.emissive.r*lamp.emissiveIntensity>0)
                    .map(({lamp})=>lamp.name).sort()
   }`})
 })
 await page.goto(origin)
 await page.waitForFunction(()=>window.recProbe?.ready(),null,{timeout:60000})
 await page.waitForFunction(async()=>{
  const s=await (await fetch('/api/state')).json()
  return s.live&&s.recNotify&&s.speaker?.rec===16&&s.lensMounted
 })
 const view=async name=>{
  await page.click('button[data-view='+name+']')
  await page.waitForFunction(()=>recProbe.ready())
 }
 const lights=()=>page.evaluate(()=>recProbe.lit())
 async function click(route){
  const position=await page.evaluate(()=>recProbe.xy())
  const response=page.waitForResponse(origin+'/api/'+route)
  await page.mouse.click(...position)
  const r=await response
  const data=await r.json()
  assert.equal(r.status(),200,JSON.stringify(data))
  return data
 }
 await view('top')
 assert.deepEqual(await lights(),[])
 const start=await click('record')
 assert.equal(start.recording,true)
 await page.waitForSelector('#recording:visible')
 await page.waitForFunction(()=>tones.length&&recProbe.lit().length===2)
 assert.deepEqual(await lights(),['REC front','REC top'])
 assert.deepEqual(await page.evaluate(()=>tones),[[3600,48000]])
 if(process.argv[2])await page.screenshot({path:join(process.argv[2],'live-top.png')})
 await view('front')
 assert.deepEqual(await lights(),['REC front','REC top'])
 if(process.argv[2])await page.screenshot({path:join(process.argv[2],'live-front.png')})
 await view('top')
 await page.waitForFunction(async()=> (await (await fetch('/api/card')).json()).elapsed>=1)
 const result=await click('finish')
 assert.equal(result.recording,false)
 assert(result.item.video)
 await page.waitForSelector('#recording',{state:'hidden'})
 await page.waitForFunction(()=>tones.length===2&&recProbe.lit().length===0)
 assert.deepEqual(await page.evaluate(()=>tones),[[3600,48000],[6000,48000]])
 if(process.argv[2])await page.screenshot({path:join(process.argv[2],'live-stop.png')})
 assert.deepEqual(await lights(),[])
 const saved=readdirSync(home,{recursive:true}).filter(p=>basename(p)===result.item.name)
 assert.equal(saved.length,1,JSON.stringify(saved))
 const file=join(home,saved[0])
 const probe=JSON.parse(execFileSync('ffprobe',['-v','error','-show_streams','-print_format','json',file]))
 const video=probe.streams.find(s=>s.codec_type==='video')
 assert(video&&video.width===1920&&video.height===1080&&Number(video.nb_frames)>=24)
 const decoded=execFileSync('ffmpeg',['-nostdin','-v','error','-xerror','-i',file,
  '-map','0:v:0','-progress','pipe:1','-f','null','-'],{encoding:'utf8'})
 const frames=Number([...decoded.matchAll(/^frame=(\d+)/gm)].at(-1)[1])
 assert.equal(frames,Number(video.nb_frames))
 assert.deepEqual(calls.map(x=>x[0]).sort(),['/api/finish','/api/record','/api/speaker-bank'])
 assert(calls.every(x=>x[1]===200))
 assert.deepEqual(errors,[])
 console.log('PASS Studio REC, both lamps on/off, 3600/6000 @48 kHz, decoded MOV',
             result.item.name,video.codec_name,frames,'frames',statSync(file).size,'bytes')
 await page.close()
}

;(async()=>{
 const home=mkdtempSync('/tmp/fp2-rec-')
 try{
  const original=join(home,'Library/Application Support/FP2 Studio/1002/Original')
  mkdirSync(original,{recursive:true})
  copyFileSync(join(root,'.local/原厂资料/FP2_V101.BIN'),join(original,'FP2_V101.BIN'))
  const child=spawn(join(root,'hardware/native/.venv/bin/python'),['-Bu','src/launcher.py','--local-studio'],
   {cwd:root,env:{...process.env,HOME:home,TMPDIR:home,FP2_UPDATE_LAB:'0'},stdio:['pipe','pipe','inherit']})
  const exit=once(child,'exit')
  try{
   const line=(await once(child.stdout,'data'))[0].toString()
   const browser=await webkit.launch()
   try{await test(browser,'http://127.0.0.1:'+line.match(/FP2_PORT=(\d+)/)[1],home)}
   finally{await browser.close()}
  }finally{
   child.stdin.end()
   assert.equal((await exit)[0],0)
  }
 }finally{rmSync(home,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1})
