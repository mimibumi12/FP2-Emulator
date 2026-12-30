// BP-91 in the drawer's millimetre frame. -Z enters the camera first;
// +Z faces the door. The rounded shell is -Y, the keyed flat face +Y.
import * as T from './vendor/three.module.min.js'

const pi=Math.PI
const poly=points=>new T.Shape(points.map(([x,y])=>new T.Vector2(x,y)))

// The two films have different widths, and each has a clipped top-left
// corner. Use the filmed markings directly, including the rotated polarity
// legends; there is no identifying code on the model's moulded end.
function sticker(pack,key,url,x,y,z,w,h){
 const side=Math.sign(y)
 const l=-w/2,r=w/2,b=-h/2,t=h/2
 const s=new T.Shape()
 s.moveTo(l,b+.76)
 s.lineTo(l,t-1.47);s.lineTo(l+1.47,t);s.lineTo(r-.72,t)
 s.quadraticCurveTo(r,t,r,t-.72);s.lineTo(r,b+.72)
 s.quadraticCurveTo(r,b,r-.72,b);s.lineTo(l+.76,b)
 s.quadraticCurveTo(l,b,l,b+.76)
 const g=new T.ShapeGeometry(s)
 const {position,uv}=g.attributes
 for(let i=0;i<position.count;i++)uv.setXY(i,position.getX(i)/w+.5,position.getY(i)/h+.5)
 const map=new T.TextureLoader().load(url)
 map.colorSpace=T.SRGBColorSpace;map.anisotropy=8
 const face=new T.Mesh(g,new T.MeshStandardMaterial({map,color:0xdfdedb,roughness:.59}))
 face.rotation.set(-side*pi/2,0,side*pi/2)
 face.position.set(x,y,z)
 face.userData.battery=key
 face.name=side<0?'BP-91 rating':'BP-91 safety and recycling'
 pack.add(face)
}

// The bottom contour uses two circular shoulders; the broad face between
// them is flat. The small end index is recessed rather than painted.
function shoulders(){
 const s=new T.Shape()
 s.moveTo(-18.21,4.29)
 s.lineTo(-18.21,-.22)
 s.absarc(-9.42,-.22,8.79,pi,1.5*pi,false)
 s.lineTo(9.42,-9.01)
 s.absarc(9.42,-.22,8.79,1.5*pi,2*pi,false)
 s.lineTo(18.21,4.29);s.closePath()
 return s
}

export function buildPack(pack,batch,rect,packKey,grain){
 const draw=batch(pack,packKey)
 function finish(name,color,roughness,metalness=0,texture=0){
  const m=new T.MeshStandardMaterial({name,color,roughness,metalness})
  if(grain&&texture){m.normalMap=grain;m.normalScale.setScalar(texture)}
  return m
 }
 const shell=finish('BP-91 textured shell',0x303032,.58,.05,.61)
 const rail=finish('BP-91 runners',0x222224,.57,.03,.36)
 const edge=finish('BP-91 seams',0x101012,.76)
 const gold=finish('BP-91 recessed gold',0xf9c568,.35,.51)
 const plate=finish('BP-91 folded contacts',0xe3d1af,.38,.62)

 // XZ footprint extruded from the flat outer face towards the rounded shell.
 function planar(s,y,depth,mat,b=.04){
  draw.add(new T.ExtrudeGeometry(s,{depth:depth-2*b,bevelThickness:b,bevelSize:b,
   bevelSegments:3,curveSegments:12}).rotateX(pi/2).translate(0,y-b,0),mat)
 }
 // Side profile in (Y,Z), swept across X.
 function across(s,x,width,mat,b=.04){
  draw.add(new T.ExtrudeGeometry(s,{depth:width-2*b,bevelThickness:b,bevelSize:b,
   bevelSegments:3,curveSegments:12}).rotateX(pi/2).rotateZ(pi/2).translate(x+b,0,0),mat)
 }
 const body=shoulders()
 body.holes.push(rect(-10.70,1.07,4.04,2.24,.27))
 draw.slab(body,-24.98,50.64,shell,.115)
 draw.pad(-10.70,1.07,25.08,4.12,2.33,.38,edge,.22)
 draw.pad(-10.70,1.07,25.42,3.75,1.98,.08,rail,.2,.02)
 // Shallow recess frame around the front film. This panel spans the flat
 // between the two curved flanks and stops before the keyed terminal step.
 planar(rect(0,.52,17.42,46.35,.76),-9.08,.13,edge,.037)
 sticker(pack,packKey,'/bp91.png',0,-9.225,.52,45.91,17.0)

 // The terminal end has two different levels. The four contact pads line
 // up with the four leaves in the compartment when the spring is loaded.
 const nose=shoulders()
 const pads=[-13.4,-10.6,-7.8,-5.0]
 for(const x of pads)nose.holes.push(rect(x,.17,2.21,5.24,.39))
 draw.slab(nose,-25.51,.56,rail,.063)
 // Dark gasket set into the lip along the two sides of the raised step.
 draw.pad(-1.23,-2.95,-25.54,.41,12.06,.051,edge,.15,.01)
 draw.pad(-9.84,3.155,-25.54,16.61,.34,.051,edge,.15,.01)
 for(const x of pads){
  draw.pad(x,.17,-25.32,2.25,5.35,.4,edge,.43,.035)
  draw.pad(x,.17,-25.36,1.94,5.00,.07,gold,.33,.018)
 }
 const step=new T.Shape()
 step.moveTo(-18.18,3.29);step.lineTo(-1.38,3.29)
 step.quadraticCurveTo(-1.02,3.29,-1.02,2.93)
 step.lineTo(-1.02,-9.01);step.lineTo(9.42,-9.01)
 step.absarc(9.42,-.22,8.79,1.5*pi,2*pi,false)
 step.lineTo(18.21,4.29);step.lineTo(-18.18,4.29);step.closePath()
 step.holes.push(rect(2.37,.07,2.84,6.87,.21))
 draw.slab(step,-25.88,.42,shell,.07)
 draw.pad(2.37,.07,-25.68,2.49,6.43,.22,rail,.19)

 // Mould split, asymmetric register and stepped shoulder under the catch.
 draw.pad(0,4.39,-25.81,36.32,.126,51.42,edge,.04,.015)
 // The long shoulder on the catch side is a continuous circular return.
 // Sweep the section along Z and use radial normals up to its tangent
 // with the flat face. This avoids both a lengthwise bevel and flat bands.
 const shoulder=new T.Shape()
 const cx=-9.31,cy=-1.14,r=10.31,a=Math.acos((-16.12-cx)/r)
 shoulder.moveTo(17.91,4.46);shoulder.lineTo(-18.22,4.46)
 shoulder.lineTo(-18.22,cy+r*Math.sin(a))
 shoulder.absarc(cx,cy,r,a,pi/2,true)
 shoulder.lineTo(cx,6.48);shoulder.lineTo(17.91,6.48);shoulder.closePath()
 const sweep=new T.ExtrudeGeometry(shoulder,{depth:51.38,bevelEnabled:false,curveSegments:32})
 const pos=sweep.attributes.position,n=sweep.attributes.normal
 for(let j=0;j<pos.count;j++){
  const u=pos.getX(j)-cx,v=pos.getY(j)-cy
  if(Math.abs(Math.hypot(u,v)-r)<.001&&n.getY(j)>.1)n.setXYZ(j,u/r,v/r,0)
 }
 draw.add(sweep.translate(0,0,-25.82),shell)
 // The second set of contacts is on +Y. Model open-ended channels, not
 // pads stuck on top of the rear label. The metal turns over the -Z edge.
 const rear=new T.Shape()
 rear.moveTo(cx,-25.82)
 for(const x of [-4.76,.64,6.04,11.44]){
  const l=x-1.81,r=x+1.81
  rear.lineTo(l,-25.82);rear.lineTo(l,-17.59)
  rear.quadraticCurveTo(l,-17.21,l+.38,-17.21)
  rear.lineTo(r-.38,-17.21);rear.quadraticCurveTo(r,-17.21,r,-17.59)
  rear.lineTo(r,-25.82)
  planar(rect(x,-21.48,3.63,8.67,.11),8.63,2.19,edge,.02)
  const leaf=new T.Shape()
  leaf.moveTo(8.94,-17.49);leaf.lineTo(8.94,-24.99)
  leaf.quadraticCurveTo(8.94,-25.82,8.11,-25.82)
  leaf.lineTo(7.13,-25.82);leaf.lineTo(7.13,-25.63)
  leaf.lineTo(8.11,-25.63);leaf.quadraticCurveTo(8.75,-25.63,8.75,-24.99)
  leaf.lineTo(8.75,-17.49);leaf.closePath()
  across(leaf,x-1.62,3.24,plate,.048)
 }
 rear.lineTo(17.87,-25.82);rear.lineTo(17.87,25.56)
 rear.lineTo(cx,25.56);rear.closePath()
 planar(rear,9.17,2.74,shell,.077)
 planar(rect(4.32,6.78,23.24,34.63,.79),9.206,.079,edge,.021)
 sticker(pack,packKey,'/bp91-back.png',4.32,9.224,6.78,34.22,22.81)

 // Recessed rectangular landings and a trapezoidal indexing notch on
 // the square guide side, visible in profile near the insertion end.
 across(poly([[4.54,-25.75],[4.54,25.5],[9.04,25.5],[9.04,21.38],
  [5.75,21.38],[5.75,16.91],[9.04,16.91],[9.04,-8.64],
  [5.75,-8.64],[5.75,-13.07],[9.04,-13.07],[9.04,-15.11],
  [6.68,-17.02],[6.68,-19.58],[9.04,-21.48],[9.04,-25.75]]),
  17.81,.49,shell,.075)
 draw.finish()

 // Suppress studio reflections on the part still inside the narrow bay.
 // Use the battery's own Z coordinate, including both rotated label planes.
 const raised={value:0}
 for(const mesh of pack.children){
  mesh.updateMatrix()
  const row=new T.Vector4().fromArray(mesh.matrix.clone().transpose().elements,8)
  mesh.material.onBeforeCompile=shader=>{
   shader.uniforms.packLift=raised
   shader.uniforms.toPackZ={value:row}
   shader.vertexShader='uniform vec4 toPackZ; varying float packZ;\n'+shader.vertexShader.replace(
    '#include <begin_vertex>','#include <begin_vertex>\npackZ=dot(toPackZ,vec4(position,1.));')
   shader.fragmentShader='uniform float packLift; varying float packZ;\n'+shader.fragmentShader.replace(
    '#include <opaque_fragment>',`
     float direct=smoothstep(23.6,25.45,packZ+packLift);
     outgoingLight*=.018+.982*direct;
     #include <opaque_fragment>
    `)
  }
 }
 return rise=>{raised.value=rise}
}
