// Only the native file sheet is simulated. Use the real launcher pipe and QEMU.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname,__dirname+'/../.local/checks']}))
const {spawn}=require('node:child_process')
const {createInterface}=require('node:readline')
const {mkdtempSync,rmSync,existsSync,readdirSync}=require('node:fs')
const {join,resolve}=require('node:path')
const assert=require('node:assert/strict')

async function test(){
 const home=mkdtempSync('/private/tmp/fp2-first-')
 const app=process.argv[2]&&resolve(process.argv[2],'Contents')
 const local=app===resolve(__dirname,'../FP2 Studio.app/Contents')&&!existsSync(join(app,'MacOS/studio-python'))
 const runtime=app&&!local?join(app,'Resources/Runtime'):resolve(__dirname,'..')
 const exec=app&&!local?join(app,'MacOS/studio-python'):join(runtime,'hardware/native/.venv/bin/python')
 const browser=await webkit.launch()
 const proc=spawn(exec,['-Bu',require('./paths.cjs').launcher(runtime),...(local?['--local-studio']:[])],{cwd:runtime,env:{...process.env,HOME:home}})
 const lines=createInterface({input:proc.stdout})[Symbol.asyncIterator]()
 const original=join(home,'Library/Application Support/FP2 Studio/1002/Original')
 try{
  const origin='http://127.0.0.1:'+(await lines.next()).value.match(/FP2_PORT=(\d+)/)[1]
  const state=async()=>await (await fetch(origin+'/api/state')).json()
  assert.equal((await state()).state,'setup')
  const page=await browser.newPage({viewport:{width:810,height:570}})
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.addInitScript(()=>{
   window.picks=[]
   window.webkit={messageHandlers:{desktop:{postMessage:m=>window.picks.push(m)}}}
  })
  await page.goto(origin)
  await page.waitForSelector('body[data-state=setup] #loading',{state:'hidden'})
  assert.equal(await page.locator('#tilt').count(),0)
  assert.equal(await page.textContent('#firmware span'),'选择固件')
  assert.equal(await page.textContent('#version'),'')
  assert.deepEqual(await page.evaluate(()=>window.picks),[])
  assert(await page.isDisabled('#power')&&await page.isDisabled('#restart'))
  assert(!existsSync(original))
  if(process.argv[3])await page.screenshot({path:process.argv[3]})
  await page.click('[data-view=front]')
  await page.click('[data-view=rear]')
  const pick=async path=>{
   await page.click('#firmware')
   assert.equal(await page.evaluate(()=>window.picks.shift()),'setup')
   assert(await page.isDisabled('#firmware'))
   let result={cancelled:true}
   if(path){
    proc.stdin.write(JSON.stringify({setup:path})+'\n')
    const line=(await lines.next()).value
    assert(line.startsWith('FP2_IMPORT='))
    result=JSON.parse(line.slice(11))
   }
   await page.evaluate(detail=>dispatchEvent(new CustomEvent('firmware-import',{detail})),result)
   return result
  }
  await pick()
  assert(await page.isEnabled('#firmware'))
  assert((await pick(require('./paths.cjs').launcher(runtime))).error)
  assert.match(await page.textContent('#toast'),/FP2/)
  for(const action of ['start','restart','stop']){
   const r=await fetch(origin+'/api/'+action,{method:'POST',headers:{Origin:origin},body:''})
   assert.equal((await r.json()).state,'setup')
  }
  assert.equal((await state()).state,'setup')
  assert((await pick(resolve(__dirname,'../.local/原厂资料/FP2_V101.BIN'))).ready)
  await page.waitForSelector('body[data-state=running]',{timeout:40000})
  const persistent=local||(app&&existsSync(join(app,'MacOS/native-update-qemu-system-aarch64')))
  assert.equal(await page.textContent('#version'),persistent?'FW 1.01.3288':'FW 1.01')
  assert(await page.isEnabled('#power'))
  await page.click('#firmware')
  await page.waitForSelector('#firmwareList input:checked')
  if(persistent){
   assert.equal(await page.locator('#switchMode,#studioModes').count(),0)
   assert(await page.isHidden('#switchFirmware'))
   assert(await page.isEnabled('#importFirmware'))
   if(app&&!local&&existsSync(join(runtime,'lens/S-R1840.glb'))){
    await page.click('#importFirmware')
    assert.equal(await page.evaluate(()=>picks.at(-1)),'firmware')
    proc.stdin.write(JSON.stringify({import:resolve(__dirname,'../.local/原厂资料/S-R1840V020.zip')})+'\n')
    const line=(await lines.next()).value
    assert(line.startsWith('FP2_IMPORT='))
    const result=JSON.parse(line.slice(11))
    assert.equal(result.lens,'S-R1840')
    await page.evaluate(detail=>dispatchEvent(new CustomEvent('firmware-import',{detail})),result)
    assert.match(await page.textContent('#firmwareNotice'),/S-R1840/)
   }
   if(process.argv[4])await page.locator('#firmwarePanel').screenshot({path:process.argv[4]})
  }
  assert.deepEqual(readdirSync(original),['FP2_V101.BIN'])
  assert.deepEqual(errors,[])
  console.log('OK · 先显示机身、取消、错误重选、电源保护、原窗口启动、固件管理')
 }finally{
  proc.stdin.end()
  await browser.close()
  if(proc.exitCode===null)await new Promise(done=>proc.once('exit',done))
  rmSync(home,{recursive:true,force:true})
 }
}
test().catch(e=>{console.error(e);process.exitCode=1})
