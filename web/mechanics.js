// FP2 recordings with light rumble filtering. Long slots let the switch and LCD latch decay.
// Buttons have consecutive press/release slots for each take.
const slotSeconds=.192
const takes={
 front:[0,1,2,3,4,5,6,7,8,9],rear:[10,11,12,13,14,15,16],
 cine:[17,18],still:[19,78],
 SHUTTER:[20,22,24],REC:[26,28,30],AEL:[32,34,81],QS:[36,38,40,42],
 direction:[44,46],OK:[48,50],MENU:[52,54,89],MODE:[56,58,83],
 COLOR:[60,62,85],DISPLAY:[64,79],PLAY:[66,68,87],
 LENS_RELEASE:[70],lensLock:[71],unlatch:[72,73,74],latch:[75,76,77],
 batteryUnlock:[91,92,93],batteryOpen:[94],batteryClose:[95,96],
 batteryLock:[97,98],batteryEject:[99],batteryInsert:[100,101,102],
 sdPress:[103,104,105],sdPop:[106,107,108],sdPush:[109,110,111],sdLatch:[112,113,114]
}
const next=new Map()
function take(name){
 const choices=takes[name]||takes.QS
 const index=next.get(name)||0
 next.set(name,(index+1)%choices.length)
 return choices[index]
}

let ctx,bank,nextTick=0
const recording=fetch('/controls.wav').then(r=>r.ok?r.arrayBuffer():null).catch(()=>null)
export function unlock(){
 try{
  if(!ctx){
   ctx=new AudioContext({latencyHint:'interactive'})
   bank=recording.then(data=>data&&ctx.decodeAudioData(data)).catch(()=>null)
  }
  if(ctx.state!=='running')ctx.resume().catch(()=>{})
 }catch{/* The controls still work with audio disabled. */}
}

function play(index,earliest=0,level=1,dial=false){
 if(!bank)return
 return bank.then(buffer=>{
  if(!buffer||ctx.state==='closed')return
  const source=ctx.createBufferSource()
  source.buffer=buffer
  if(level===1)source.connect(ctx.destination)
  else{
   const volume=ctx.createGain()
   volume.gain.value=level
   source.connect(volume).connect(ctx.destination)
  }
  let when=Math.max(ctx.currentTime,earliest)
  if(dial){
   // Coalesced mouse events can cross several detents in one frame.
   when=Math.max(when,nextTick)
   nextTick=when+.014
  }
  source.start(when,index*slotSeconds,slotSeconds)
  return when
 })
}

export function sound(name){
 play(take(name),0,1,name==='front'||name==='rear')
}

export function buttonSound(name){
 const index=take(name)
 const level=name==='direction' ? 10**(-3/20) : 1
 // The recording has one distinct shutter contact. Use a softer copy
 // for half-press and reserve the full level for the committed gesture.
 const down=play(index,0,name==='SHUTTER' ? .32 : level)
 return async(full=false)=>{
  // The first tap may finish before decoding. Preserve the mechanical
  // gap on the audio clock, even if both events were queued together.
  const start=await down
  if(start==null)return
  const contact=full?await play(index,start+.046):start
  play(index+1,contact+.046,level)
 }
}

// The stock speaker and the sampled mechanical controls are independent.
// The board publishes DMA starts in a small ring even when no LCD frame
// changes. A boot or a stale poll must never repeat a previous sound.
let samples,boot,played=0,recLevel=0
async function loadEffects(){
 const r=await fetch('/api/speaker-bank')
 if(!r.ok)throw Error()
 const words=new Uint16Array(await r.arrayBuffer())
 const levels=words.slice(0,25),buffers=[]
 let at=32
 for(const count of words.slice(25,32)){
  const pcm=new Int16Array(words.buffer,at*2,count)
  const buffer=ctx.createBuffer(1,count,48000)
  const channel=buffer.getChannelData(0)
  for(let i=0;i<count;i++)channel[i]=pcm[i]/32768
  buffers.push(buffer)
  at+=count
 }
 return {levels,buffers}
}

function effect(id,level){
 if(!ctx||ctx.state!=='running'||!level||level>24)return
 const session=boot
 samples??=loadEffects().catch(()=>{samples=null})
 samples.then(data=>{
  if(!data||session!==boot||ctx.state!=='running')return
  const {levels,buffers}=data
  const code=levels[level]
  if(!buffers[id]||(code&256))return
  const source=ctx.createBufferSource(),gain=ctx.createGain()
  source.buffer=buffers[id]
  // Use the firmware's attenuation steps with conservative playback
  // headroom. This is not an acoustic calibration of the FP2 speaker.
  gain.gain.value=.45*10**(((code&255)-(levels[24]&255))/20)
  source.connect(gain).connect(ctx.destination)
  source.start()
 })
}

export function syncSpeaker(info){
 const s=info.state==='running'&&info.speaker
 if(!s){boot=undefined;recLevel=played=0;return}
 recLevel=s.rec
 if(boot!==s.boot){boot=s.boot;played=s.serial;return}
 for(let n=Math.max(played,s.serial-8);n<s.serial;n++){
  const i=2*(n%8)
  effect(s.events[i],s.events[i+1])
 }
 played=Math.max(played,s.serial)
}

// Studio's host recorder reports a successful transition separately.
// +29b744 and +29cfe4 select the stock REC start and stop sounds.
export function recordTone(on){
 effect(on?3:4,recLevel)
}
