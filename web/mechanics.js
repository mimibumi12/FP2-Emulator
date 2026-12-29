// Short contact impulses and damped casing resonances. All sounds are local.
const profiles={
 down:  [720, .006, .32, .004, .32],
 up:    [1060,.004, .19, .003, .22],
 switch:[495, .009, .39, .017, .68],
 rear:  [1510,.003, .17, .002, .32],
 front: [1220,.004, .19, .003, .36]
}
let ctx,nextTick=0
const buffers=new Map()
export function unlock(){
 try{
  ctx??=new AudioContext({latencyHint:'interactive'})
  if(ctx.state!=='running')ctx.resume().catch(()=>{})
 }catch{/* The controls still work with audio disabled. */}
}
function impact(name){
 if(buffers.has(name))return buffers.get(name)
 const [freq,decay,level,gap,rebound]=profiles[name]
 const sr=ctx.sampleRate
 const buf=ctx.createBuffer(1,Math.ceil(sr*(gap+7*decay)),sr)
 const samples=buf.getChannelData(0)
 for(const [offset,gain] of [[0,level],[gap,level*rebound]]){
  for(let i=Math.round(offset*sr);i<samples.length;i++){
   const t=i/sr-offset
   const w=t*freq*2*Math.PI
   const strike=(Math.random()*2-1)*Math.exp(-t/.0013)
   const shell=.50*Math.sin(w)+.24*Math.sin(w*2.73)+.14*Math.sin(w*4.19)
   samples[i]+=gain*(.78*strike+shell*Math.exp(-t/decay))
  }
 }
 buffers.set(name,buf)
 return buf
}
export function sound(name,delay=0){
 if(!ctx||ctx.state==='closed')return
 const source=ctx.createBufferSource()
 source.buffer=impact(name)
 source.playbackRate.value=.965+Math.random()*.07
 source.connect(ctx.destination)
 let when=ctx.currentTime+delay
 if(name==='front'||name==='rear'){
  // Coalesced mouse events can cross several detents in one frame.
  when=Math.max(when,nextTick)
  nextTick=when+.014
 }
 source.start(when)
}
