// Dimensions in the battery compartment's bottom view (X, Z, -Y), in mm.
import * as T from './vendor/three.module.min.js'

const finish=(name,color,roughness,metalness=0)=>new T.MeshStandardMaterial({name,color,roughness,metalness})
const dark=finish('SD socket',0x151517,.63)
const rim=finish('SD guide',0x29292b,.54,.23)
const lining=finish('SD slot lining',0x070709,.82)
const ink=finish('SD orientation mark',0xd8d5c9,.63)
const shape=xy=>new T.Shape(xy.map(([x,y])=>new T.Vector2(x,y)))

export function buildSlot(fixed){
 // Open throat with a bowed front lip and the stamped insertion mark.
 const bow=new T.Shape()
 bow.moveTo(37.63,8.49);bow.lineTo(41.1,8.49)
 bow.quadraticCurveTo(50.1,7.49,59.1,8.49)
 bow.lineTo(62.88,8.49);bow.lineTo(62.88,8.06);bow.lineTo(59.1,8.06)
 bow.quadraticCurveTo(50.1,7.06,41.1,8.06)
 bow.lineTo(37.63,8.06);bow.closePath()
 fixed.slab(bow,26.86,4.09,rim,.043)
 fixed.pad(50.1,11.55,26.6,26.22,.46,4.19,dark,.11)
 // Continuous pocket for the full 32 mm stroke. Print the arrow on
 // the rear slope so the label disappears behind the seated card.
 fixed.pad(50.1,10,-3.42,25.64,3.12,.38,lining)
 for(const x of [37.75,62.45])fixed.pad(x,9.94,-3.24,.49,3.05,30.32,lining,.08)
 for(const y of [8.58,11.29])fixed.pad(50.1,y,-3.24,24.66,.36,30.44,lining,.08)
 for(const x of [37.72,63.55]){
  fixed.pad(x,9.95,26.12,x<50?.59:2.32,3.74,4.83,rim,.22,.08)
  fixed.pad(x<50?37.64:62.56,9.94,26.47,.56,2.77,4.13,dark,.15)
 }
 fixed.pad(58.85,11.28,26.5,5.93,.35,3.76,dark)
 for(const symbol of [
  [[-2.63,.84],[-2.63,0],[-1.37,-.88],[2.63,-.88],[2.63,.84],[2.37,.84],
   [2.37,-.68],[-1.29,-.68],[-2.37,.11],[-2.37,.84]],
  [[-.75,.68],[.75,.68],[0,-.41]]
 ])fixed.add(new T.ShapeGeometry(shape(symbol)).rotateX(Math.PI/2).translate(58.85,11.044,28.77),ink)

}

// Rebuild the printing from IMG_2246 at card scale. The two transfer
// ratings on this simulated variant are 2.8 times the pictured 280/100.
function label(){
 const canvas=document.createElement('canvas')
 canvas.width=1000;canvas.height=1260
 const ctx=canvas.getContext('2d')
 function block(x,y,w,h,r,color){
  ctx.fillStyle=color;ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fill()
 }
 const cream='#f4f2e7',red='#e01e19',gold='#d1a95c'
 function text(value,x,y,w,font,color=cream){
  ctx.save();ctx.fillStyle=color;ctx.font=font;ctx.translate(x,y)
  ctx.scale(w/ctx.measureText(value).width,1)
  ctx.fillText(value,0,0);ctx.restore()
 }
 ctx.beginPath();ctx.roundRect(0,0,1000,1260,70);ctx.clip()
 ctx.fillStyle='#1c1b19';ctx.fillRect(0,0,1000,1260)
 text('SanDisk',85,111,248,'italic 62px Arial',gold)
 text('Extreme PRO',79,215,818,'italic 900 119px Arial',gold)
 block(84,247,816,8,3,gold)
 for(const [num,suffix,y] of [['784','R',364],['280','W',463]]){
  text(num,83,y,201,'900 93px Arial')
  text('MB/s '+suffix,302,y,271,'bold 66px Arial')
 }
 text('SD',658,339,166,'italic 900 84px Arial','#bdbbb1')
 text('XC',652,393,162,'italic 900 56px Arial','#bdbbb1')
 text('Ⅱ',855,388,45,'bold 63px Georgia')
 text('V',635,501,82,'italic 900 110px Arial')
 text('60',717,501,99,'bold 77px Arial')
 ctx.strokeStyle=cream;ctx.lineWidth=12
 ctx.beginPath();ctx.moveTo(863,425);ctx.lineTo(863,472)
 ctx.quadraticCurveTo(863,501,909,501);ctx.quadraticCurveTo(954,501,954,472)
 ctx.lineTo(954,425);ctx.stroke()
 text('3',885,476,43,'bold 64px Arial')
 text('▼',12,456,44,'46px Arial')
 ctx.beginPath();ctx.arc(35,495,13,Math.PI,0);ctx.stroke()
 block(12,496,46,37,5,cream);block(31,505,8,19,4,'#141414')
 text('256',79,771,518,'266px Arial',red)
 text('GB',619,769,153,'bold 110px Arial',red)
 block(26,824,948,400,40,'#c0b9a7')
 block(26,1018,948,206,[0,0,38,38],red)
 block(86,991,814,5,1,'#302b28')
 text('SanDisk',132,1183,739,'bold 198px Georgia')
 const map=new T.CanvasTexture(canvas)
 map.colorSpace=T.SRGBColorSpace;map.anisotropy=8
 return new T.MeshStandardMaterial({name:'Extreme PRO 256 GB',map,roughness:.52,transparent:true,alphaTest:.5})
}

export function buildCard(card,batch,key,grain){
 // Local +Y enters the slot first. The chamfer and switch are opposite
 // one another. The two banks of gold contacts face the camera back.
 const draw=batch(card,key)
 const shell=finish('SD moulding',0x201f1f,.54)
 shell.normalMap=grain
 shell.normalScale.setScalar(.34)
 const gold=finish('SD terminals',0xffcc55,.31,.53)
 const slider=finish('SD write protect',0x545355,.48)
 const pcb=finish('SD substrate',0x29291f,.64)
 const outline=shape([[-11.81,-15.91],[11.81,-15.91],[11.91,-15.78],[11.91,5.06],[11.28,5.06],
  [11.28,6.66],[11.91,6.66],[11.91,12.07],[8.06,15.91],[-11.75,15.91],[-11.91,15.77],
  [-11.91,8.28],[-11.16,8.28],[-11.16,1.96],[-11.91,1.96],[-11.91,-15.78]])
 draw.slab(outline,-.63,1.52,shell,.08)
 // Mould parting line and the two breaks in the centre grip on the exposed end.
 draw.pad(0,-15.997,-.56,22.92,.026,.046,dark,.01,.004)
 for(const x of [-3.08,3.08])draw.pad(x,-15.998,-.53,.086,.028,1.28,dark,.01,.004)
 draw.pad(-11.57,6.73,-.45,.87,3.24,1.19,slider,.17,.08)
 draw.pad(0,-1.05,.886,21.15,26.65,.089,lining,1.64,.031)
 draw.pad(0,-15.04,.87,15.78,.71,.09,lining,.32,.03)
 draw.pad(0,-15,.93,15.34,.39,.098,rim,.18,.034)
 // Stepped lower shell with five raised separator ribs.
 draw.pad(0,-5.29,-1.013,23.18,20.92,.44,shell,.35,.08)
 draw.pad(.05,10.14,-.723,15.48,10.55,.13,pcb,.13)
 draw.pad(9.04,8.15,-.715,2.23,7.84,.12,pcb,.18)
 draw.pad(-9,10.26,-.715,2.36,10.41,.12,pcb,.18)
 for(const [x,y,h] of [[-10.89,11.28,9.14],[-7.05,10.43,10.79],[.52,10.43,10.79],[7.94,9.16,8.15],[10.28,7.96,7.55]]){
  draw.pad(x,y,-1.04,.37,h,.46,dark,.11,.045)
 }
 for(const [x,w] of [[-10.02,1.28],[-8.31,1.81],[-5.7,1.96],[-3.16,1.96],[-.66,1.96],
  [1.87,1.96],[4.4,1.96],[6.86,1.91],[9.08,1.85]]){
  const y=x>8?10.75:13.31
  draw.pad(x,y,-.774,w,x>8?3.38:3.95,.063,gold,.075,.014)
 }
 for(const [x,w,h] of [[-6.06,1.83,2.97],[-4.09,.82,2.01],[-3.02,.82,2.01],[-1.05,1.78,3.31],
  [1.91,1.82,2.74],[3.86,.82,2.01],[4.92,.82,2.01],[6.94,1.88,2.82]]){
  draw.pad(x,8.09,-.774,w,h,.063,gold,.05,.012)
 }
 draw.finish()
 const face=new T.Mesh(new T.PlaneGeometry(20.16,25.62),label())
 face.position.set(0,-1.05,.99)
 face.userData.battery=key
 card.add(face)
}

export const sdKey='BATTERY_SD'
export const seated=new T.Quaternion().setFromAxisAngle(new T.Vector3(0,1,-1).normalize(),Math.PI)
