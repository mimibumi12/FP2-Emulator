// WebKit: run the real mechanics module and Web Audio nodes into a silent
// sink. A supplied, locally read speaker bank can replace the tiny test bank.
const {webkit}=require(require.resolve('playwright',{paths:[__dirname+'/../.local/checks']}))
const {join}=require('node:path')
const {readFileSync}=require('node:fs')
const assert=require('node:assert/strict')

async function check(browser){
 const samples=[6755,3650,3105,3600,6000,5232,5232]
 const bank=process.argv[2]?readFileSync(process.argv[2]):Buffer.alloc(64+2*samples.reduce((a,b)=>a+b))
 if(!process.argv[2]){
  samples.forEach((n,i)=>bank.writeUInt16LE(n,50+i*2))
  bank.writeUInt16LE(0x250,32)
  bank.writeUInt16LE(0x256,48)
 }
 const page=await browser.newPage()
 const errors=[]
 let requests=0
 page.on('pageerror',e=>errors.push(e.message))
 await page.route('http://127.0.0.1:4242/**',route=>{
  const path=new URL(route.request().url()).pathname
  if(path==='/api/speaker-bank'){
   requests++
   return route.fulfill({body:bank,contentType:'application/octet-stream'})
  }
  if(path==='/mechanics.js')return route.fulfill({path:join(__dirname,'../web/mechanics.js'),contentType:'text/javascript'})
  if(path==='/')return route.fulfill({body:'<button>test</button>',contentType:'text/html'})
  return route.fulfill({status:404})
 })
 await page.goto('http://127.0.0.1:4242/')
 await page.evaluate(async()=>{
  const {syncSpeaker,recordTone,unlock}=await import('/mechanics.js')
  const sink=AudioNode.prototype.connect
  // Do not send any output to system speakers.
  AudioNode.prototype.connect=function(dst,...args){
   if(dst===this.context.destination)return dst
   return sink.call(this,dst,...args)
  }
  const start=AudioBufferSourceNode.prototype.start
  window.played=[]
  AudioBufferSourceNode.prototype.start=function(...args){
   played.push([this.buffer.length,this.buffer.sampleRate,this.buffer.getChannelData(0)[0]])
   return start.call(this,...args)
  }
  document.querySelector('button').onclick=unlock
  window.sync=(serial,rec=16,boot=1)=>syncSpeaker({state:'running',speaker:{
   serial,rec,boot,events:[5,16,0,16,1,16,2,16,5,0]}})
  window.record=recordTone
  sync(0)
 })
 await page.click('button')
 await page.evaluate(()=>{sync(1);sync(1);sync(2)})
 await page.waitForFunction(()=>played.length>=2,null,{timeout:5000})
 await page.evaluate(()=>{
  record(true);record(false)
  sync(4);sync(5,0);record(true);sync(4,0)
 })
 await page.waitForFunction(()=>played.length>=6,null,{timeout:5000})
 await page.evaluate(()=>{sync(5,16,2);sync(5,16,2)})
 const actual=await page.evaluate(()=>played)
 assert.deepEqual(actual.map(a=>a[0]),[5232,6755,3600,6000,3650,3105])
 assert(actual.every(a=>a[1]===48000))
 if(process.argv[2])assert.deepEqual(actual.map(a=>a[2]*32768),[-80,147,0,0,147,37])
 assert.equal(requests,1)
 assert.deepEqual(errors,[])
 console.log('PASS WebKit silent speaker sink, AF, single + split shutter, REC, mute, replay protection')
}
;(async()=>{
 const browser=await webkit.launch()
 try{await check(browser)}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
