import * as T from './vendor/three.module.min.js'

// FP2 1.01 segment 2003. Tile 0 is the startup still, followed by
// 25 rotating ring frames and 16 settling/fading frames at 30 fps.
export function createPowerDisplay(lcd,screen,dirty){
 let mode='',since=0,readyAt=null,failed=false,skip=false
 const atlas=new T.TextureLoader().load('/power.png',dirty,undefined,()=>{failed=true})
 atlas.flipY=false
 const uniforms={atlas:{value:atlas},guest:screen.uniforms.guest,
  tile:{value:new T.Vector2()},mixGuest:{value:0},intensity:{value:1}}
 const material=new T.ShaderMaterial({
  uniforms,toneMapped:false,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-2,
  vertexShader:screen.vertexShader,
  fragmentShader:`
   varying vec2 t;
   uniform sampler2D atlas,guest;
   uniform vec2 tile;
   uniform float mixGuest,intensity;
   void main(){
    vec2 local=(t-.5)*vec2(1024.,682.)/300.+.5;
    vec2 uv=(clamp(local,0.005,0.995)+tile)/vec2(7.,6.);
    float ink=texture2D(atlas,uv).r;
    if(any(greaterThan(abs(local-.5),vec2(.5))))ink=0.;
    vec3 bg=texture2D(guest,t).bgr;
    gl_FragColor=vec4(mix(vec3(ink*intensity),bg,mixGuest),1.);
   }`
 })
 function start(next){
  mode=next
  since=performance.now()
  readyAt=null
  skip=false
  dirty()
 }
 function finish(){
  mode=''
  if(lcd.material===material)lcd.material=screen
  dirty()
 }
 function reveal(){
  if(mode!=='on')return
  skip=true
  if(readyAt!==null)finish()
 }
 function frame(){
  if(mode==='on'&&readyAt===null)readyAt=performance.now()
 }
 function update(now,zoomed){
  if(!mode)return
  if(failed){lcd.visible=readyAt!==null;finish();return}
  if(!atlas.image)return
  const elapsed=Math.max(0,now-since)
  let index=0,blend=0,level=1
  if(mode==='dark'){index=41;level=0}
  else if(mode==='off'){
   index=1+Math.floor(Math.max(0,elapsed-65)*.03)
   blend=Math.max(0,1-elapsed/65)
   if(index>=42){mode='dark';index=41;level=0}
  }else{
   if(readyAt!==null){
    blend=Math.max(0,(now-Math.max(readyAt,since+520))/50)
    if(skip||blend>=1){finish();return}
   }
   level=Math.min(1,elapsed/24)
  }
  const visible=mode!=='dark'||zoomed
  const tile=uniforms.tile.value
  if(lcd.material!==material||lcd.visible!==visible||tile.x!==index%7||tile.y!==Math.floor(index/7)
     ||blend!==uniforms.mixGuest.value||level!==uniforms.intensity.value){
   tile.set(index%7,Math.floor(index/7))
   uniforms.mixGuest.value=blend
   uniforms.intensity.value=level
   lcd.material=material;lcd.visible=visible;dirty()
  }
 }
 return {start,frame,update,reveal,finish}
}
