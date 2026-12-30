// Local axes correspond to the underside of the 90-degree STEP panel.
// Screw centres and the two deck heights are taken from rear90.npz.
import * as T from './vendor/three.module.min.js'
import {mergeGeometries} from './vendor/utils/BufferGeometryUtils.js'

function legend(){
 const canvas=document.createElement('canvas')
 canvas.width=1330;canvas.height=614
 const c=canvas.getContext('2d')
 c.fillStyle=c.strokeStyle='#b6b5ae'
 function arc(x,y,r,start,end,stroke){
  c.lineWidth=stroke;c.beginPath();c.arc(x,y,r,start,end);c.stroke()
 }
 function line(points,w){
  c.lineWidth=w;c.beginPath()
  for(const [x,y] of points)c.lineTo(x,y)
  c.stroke()
 }
 const pi=Math.PI
 for(const x of [119,306])arc(x,135,94,pi*.48,pi*1.52,37)
 line([[215,135],[304,135]],37)
 c.font='900 125px Helvetica, Arial'
 c.fillText('UK',329,122,215);c.fillText('CA',329,244,215)
 c.font='bold 102px Helvetica, Arial';c.fillText('10',616,172,114)
 for(let i=0;i<2;i++){
  c.save();c.translate(673,135);c.rotate(i*pi)
  arc(0,0,97,.12,pi-.15,25)
  line([[64,23],[98,-2],[126,24]],16)
  c.restore()
 }
 arc(936,135,99,0,2*pi,18)
 line([[832,112],[1020,112],[943,57]],15)
 line([[832,157],[1020,157],[943,214]],15)
 line([[1118,62],[1266,62],[1240,214],[1147,214],[1118,62],[1097,62]],6)
 line([[1130,51],[1160,31],[1225,31],[1255,51]],7)
 line([[1086,21],[1295,245]],6);line([[1295,21],[1086,245]],6)
 for(const x of [1154,1230])arc(x,222,10,0,pi*2,6)
 c.fillRect(1104,275,189,44)
 c.font='54px Helvetica, Arial'
 c.fillText('SIGMA FP2 DIGITAL CAMERA   R53322',10,335,1065)
 c.fillText('MODEL C5X1 MADE IN JAPAN   RoHS',10,402,1064)
 c.fillText('NOT COMPATIBLE WITH CE RED',10,466,908)
 c.lineWidth=4;c.strokeRect(12,490,1280,94);line([[650,490],[650,584]],4)
 c.fillText('7.2V ⎓',223,557);c.fillText('USB 9/5V ⎓',838,557)
 const map=new T.CanvasTexture(canvas)
 map.colorSpace=T.SRGBColorSpace;map.anisotropy=8
 return new T.Mesh(new T.PlaneGeometry(28.5,13.15),
  new T.MeshStandardMaterial({name:'Rear pad printing',map,transparent:true,depthWrite:false,
   opacity:.56,roughness:.78,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-2}))
}

export function detailLCD(panel,pin90,pinRest,rest,support,hinge,ratio){
 const back=new T.Group()
 back.name='LCD rear hardware'
 back.position.set(.01525,-.00045,.001355).sub(pin90)
  .applyAxisAngle(new T.Vector3(1,0,0),rest-Math.PI/2).add(pinRest)
 back.rotation.x=rest
 back.scale.setScalar(.001)
 panel.add(back)
 const print=legend()
 print.position.set(19.2,-60.2,-18.294)
 back.add(print)
 const black=new T.MeshStandardMaterial({color:0x0a0a0b,roughness:.81})
 const satin=new T.MeshStandardMaterial({color:0x323334,metalness:.43,roughness:.54})
 const batches=new Map()
 function add(m,g,x,y,z,angle=0){
  if(!batches.has(m))batches.set(m,[])
  if(g.index)g=g.toNonIndexed()
  g.deleteAttribute('uv')
  batches.get(m).push(g.rotateZ(angle).translate(x,y,z))
 }
 // Shallow metal heads with physically recessed cross slots.
 const points=[[29.6,33.125],[29.6,43.225],[13.5,37.775],[-8,37.775],
  [-30,33.125],[-30,43.225],[30.55,84.425],[-32.7,84.425]]
 for(const [i,[x,y]] of points.entries()){
  const r=i<6?1.46:1.23,z=i<6?-17.21:-17.26
  add(black,new T.CircleGeometry(r*1.045,48),-x,-y,z+.011)
  const head=new T.Shape()
  head.absarc(0,0,r*.937,0,2*Math.PI,false)
  const cross=new T.Path()
  cross.moveTo(-.15*r,-.59*r)
  for(const [u,v] of [[.15,-.59],[.15,-.15],[.59,-.15],[.59,.15],[.15,.15],
                        [.15,.59],[-.15,.59],[-.15,.15],[-.59,.15],[-.59,-.15],[-.15,-.15]])
   cross.lineTo(u*r,v*r)
  cross.closePath()
  head.holes.push(cross)
  add(satin,new T.ExtrudeGeometry(head,{depth:.043,bevelThickness:.025,bevelSize:.04,
   bevelSegments:2,curveSegments:24}),-x,-y,z+.035,.29+i*.47)
 }
 // Grooved strain relief at the panel end of the flex ribbon.
 const sheet=new T.Shape()
 sheet.moveTo(15.86,-37.1);sheet.lineTo(15.86,-38.68)
 sheet.quadraticCurveTo(15.86,-39.41,16.55,-39.41);sheet.lineTo(25.45,-39.41)
 sheet.quadraticCurveTo(26.14,-39.41,26.14,-38.68);sheet.lineTo(26.14,-37.1)
 sheet.closePath()
 add(black,new T.ExtrudeGeometry(sheet,{depth:.08,bevelSize:.035,bevelThickness:.035}),0,0,-18.135)
 for(let j=0;j<4;j++)add(satin,new T.BoxGeometry(10,.12,.08),21,-37.46-j*.39,-18.012)
 for(const [mat,geometry] of batches)back.add(new T.Mesh(mergeGeometries(geometry),mat))

 // The flex must follow two different hinges. Define both attachments
 // in the fully open CAD pose and resample the bend as the panel moves.
 const anchor=new T.Vector3(.03625,.00765,-.02888)
  .sub(hinge).applyAxisAngle(new T.Vector3(1,0,0),(Math.PI/2-rest)*ratio).add(hinge)
 const geo=new T.PlaneGeometry(10.25,1,1,18)
 const weave=document.createElement('canvas')
 weave.width=weave.height=128
 const g=weave.getContext('2d')
 g.fillStyle='#27272a';g.fillRect(0,0,128,128)
 for(let j=-128;j<256;j+=8){
  g.strokeStyle='#333336';g.beginPath();g.moveTo(j,0);g.lineTo(j+128,128);g.stroke()
  g.strokeStyle='#1f1f21';g.beginPath();g.moveTo(j,0);g.lineTo(j-128,128);g.stroke()
 }
 const cloth=new T.CanvasTexture(weave)
 cloth.colorSpace=T.SRGBColorSpace
 const belt=new T.Mesh(geo,new T.MeshStandardMaterial({map:cloth,roughness:.8,side:T.DoubleSide}))
 belt.name='LCD flex';back.add(belt)
 const v=new T.Vector3(),p=geo.attributes.position,m=new T.Matrix4()
 return ()=>{
  support.updateMatrix();panel.updateMatrix();back.updateMatrix()
  m.multiplyMatrices(panel.matrix,back.matrix).invert().multiply(support.matrix)
  v.copy(anchor).applyMatrix4(m)
  for(let j=0;j<=18;j++){
   const t=j/18,s=t*t*(3-2*t)
   const y=T.MathUtils.lerp(v.y,-37.48,t)
   const z=T.MathUtils.lerp(v.z,-18.025,.74*t+.26*s)+.43*Math.sin(Math.PI*t)
   p.setXYZ(2*j,15.88,y,z);p.setXYZ(2*j+1,26.12,y,z)
  }
  p.needsUpdate=true;geo.computeVertexNormals();geo.computeBoundingSphere()
 }
}
