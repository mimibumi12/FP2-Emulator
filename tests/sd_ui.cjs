// WebKit drop events, real loopback uploads and two QEMU reboots in a private HOME.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname,__dirname+'/../.local/checks']}))
const {spawn,execFileSync}=require('node:child_process')
const {once}=require('node:events')
const {mkdtempSync,rmSync,statSync,mkdirSync,copyFileSync}=require('node:fs')
const {join,resolve}=require('node:path')
const assert=require('node:assert/strict')
async function run(){
 const app=resolve(process.argv[2],'Contents'),runtime=join(app,'Resources/Runtime')
 const python=join(app,'MacOS/studio-python'),launcher=require('./paths.cjs').launcher(runtime)
 const bin=resolve(__dirname,'../.local/原厂资料/FP2_V101.BIN')
 const lab=join(app,'Resources/FP2-3290-Native.fp2sim')
 const home=mkdtempSync('/private/tmp/fp2-sd-'),env={...process.env,HOME:home}
 const card=join(home,'Library/Application Support/FP2 Studio/1002/Native3290/NativeSD256.img')
 const browser=await webkit.launch()
 let proc
 try{
  execFileSync(python,[launcher,'--prepare',bin],{cwd:runtime,env})
  const dcim=join(home,'Library/Application Support/FP2 Studio/1002/SD/DCIM/260101_0')
  mkdirSync(dcim,{recursive:true})
  copyFileSync(resolve(__dirname,'../archive/results/合并版3290/圆环/FP_00001.JPG'),join(dcim,'FP_00001.JPG'))
  proc=spawn(python,['-Bu',launcher],{cwd:runtime,env})
  proc.stderr.pipe(process.stderr)
  const exited=once(proc,'exit')
  const port=(await once(proc.stdout,'data'))[0].toString().match(/FP2_PORT=(\d+)/)[1]
  const origin='http://127.0.0.1:'+port
  const page=await browser.newPage({viewport:{width:1280,height:820}})
  const errors=[]
  page.on('pageerror',e=>{console.error(e);errors.push(e.message)})
  await page.addInitScript(()=>{window.webkit={messageHandlers:{desktop:{postMessage:()=>{}}}}})
  await page.route('**/app.js',async route=>{
   const response=await route.fetch()
   await route.fulfill({response,body:await response.text()+`
    window.previewAspect=()=>lcd.scale.x/lcd.scale.y*lcd.geometry.parameters.width/lcd.geometry.parameters.height
    window.restored=()=>lcd.scale.x===1&&lcd.scale.y===1&&lcd.material===screenMat
   `})
  })
  await page.goto(origin)
  const shot=async name=>{if(process.argv[3])await page.screenshot({path:join(process.argv[3],name+'.png')})}
  const ready=async()=>{
   await page.waitForSelector('body[data-state=running]',{timeout:45000})
   for(let i=0;i<100;i++){
    if((await (await fetch(origin+'/api/state')).json()).live)return
    await page.waitForTimeout(100)
   }
   throw Error('Viewfinder did not become ready')
  }
  const open=async()=>{
   await page.click('#card')
   await page.waitForSelector('#sdDrop:enabled',{timeout:3000})
   assert.match(await page.innerText('#sdEntries'),/FP2_V101.BIN/)
   assert(await page.evaluate(()=>{
    const box=document.querySelector('#storagePanel').getBoundingClientRect()
    return box.right===innerWidth&&box.width<innerWidth/2
   }))
  }
  const drop=async file=>{
   // A real File object from disk, passed to the sidebar through DataTransfer.
   await page.setInputFiles('#testFile',file)
   await page.evaluate(()=>{
    const dt=new DataTransfer()
    dt.items.add(document.querySelector('#testFile').files[0])
    for(const name of ['dragover','drop'])document.querySelector('#sdEntries').dispatchEvent(
     new DragEvent(name,{dataTransfer:dt,bubbles:true,cancelable:true}))
   })
  }
  await page.evaluate(()=>{
   const input=document.createElement('input')
   input.id='testFile';input.type='file';input.hidden=true
   document.body.append(input)
  })
  await ready()
  await page.click('button[data-view=lcd]')
  await page.waitForTimeout(800)
  await shot('dual')
  assert(await page.isDisabled('#card'))
  const insert=async value=>{
   const r=await fetch(origin+'/api/sd-contact',{method:'POST',headers:{Origin:origin},body:value?'1':'0'})
   assert.equal(r.status,200,await r.text())
   await page.waitForSelector(value?'#card:disabled':'#card:enabled')
  }
  await insert(false)
  await open()
  await shot('directory')
  assert.equal(await page.locator('#localFiles,#remount,#storageFolder,#previewFiles').count(),0)
  const old=statSync(card).ino
  assert.equal(statSync(card).size,256*1024**3)
  await drop({name:'short.bin',mimeType:'application/octet-stream',buffer:Buffer.from('123')})
  assert.match(await page.innerText('#sdMessage'),/完整/)
  assert.equal(statSync(card).ino,old)
  for(const [index,path] of [bin,lab].entries()){
   if(index)await open()
   assert.match(await page.innerText('#sdEntries'),index?/3288/:/3290/)
   const inode=statSync(card).ino
   await drop(path)
   await page.waitForSelector('#writeSD')
   assert.match(await page.innerText('#sdConfirmation'),/替换/)
   if(!index){
    await page.setViewportSize({width:810,height:570})
    await shot('confirm')
    await page.click('#cancelSD')
    assert.equal(statSync(card).ino,inode)
    await page.setInputFiles('#sdFile',path)
   }
   const response=page.waitForResponse(r=>r.url()===origin+'/api/sd'&&r.request().method()==='POST',{timeout:60000})
   await page.click('#writeSD')
   const reply=await Promise.race([response,exited.then(status=>{throw Error('Launcher exited '+status)})])
   const body=await reply.json()
   assert.equal(reply.status(),200,JSON.stringify(body))
   assert.notEqual(statSync(card).ino,inode)
   await page.waitForSelector('#storagePanel',{state:'hidden'})
   await ready()
   assert.match(await page.innerText('#version'),/3288/)
   console.log('PASS',index?'3290':'1.01','card replaced, installed firmware unchanged')
  }
  const post=async path=>{
   const result=await fetch(origin+'/api/'+path,{method:'POST',headers:{Origin:origin},body:''})
   assert.equal(result.status,200,await result.text())
  }
  await insert(true)
  await post('record')
  await page.waitForTimeout(1000)
  await post('finish')
  await insert(false)
  await open()
  assert.match(await page.innerText('#sdEntries'),/3290/)
  const row=name=>page.locator('#sdEntries button').filter({hasText:name}).first()
  await row('DCIM').click()
  await row('260101_0').click()
  await page.click('#sdUp')
  await row('260101_0').click()
  const response=page.waitForResponse(r=>r.url().includes('/api/sd/photo?file='))
  await row('FP_00001.JPG').click()
  assert.equal((await response).status(),200)
  await page.waitForSelector('#review')
  await page.waitForFunction(()=>Math.abs(previewAspect()-9/8)<.001)
  await shot('photo')
  await page.click('#endReview')
  assert(await page.evaluate(()=>restored()))
  await open()
  await row('本机导出').click()
  await row('.MOV').click()
  await page.waitForSelector('#moviePlay')
  assert(await page.evaluate(()=>Math.abs(previewAspect()-16/9)<.001))
  await page.click('#moviePlay')
  await page.waitForFunction(()=>Number(document.querySelector('#scrub').value)>0,null,{timeout:5000})
  await page.click('#endReview')
  assert(await page.evaluate(()=>restored()))
  console.log('PASS SD JPEG, parent navigation, local MOV playback')
  await open()
  await page.keyboard.press('Escape')
  await page.waitForSelector('#storagePanel',{state:'hidden'})
  assert.deepEqual(errors,[])
 }finally{
  if(proc)proc.stdin.end()
  await browser.close()
  if(proc&&proc.exitCode===null&&!proc.signalCode)await once(proc,'exit')
  rmSync(home,{recursive:true})
 }
}
run().catch(e=>{console.error(e);process.exitCode=1})
