// FP2 base. The STEP file supplies the closed lid and lock. The hidden
// surfaces and linkage are visual approximations from the user's close-ups.
// Coordinates below are millimetres in the bottom view (STEP X, Z, -Y).
import * as T from './vendor/three.module.min.js'
import {createTray} from './tray.js'
import {buildPack} from './bp91.js'
import {buildSlot,buildCard,seated as sdSeated,sdKey} from './sdcard.js'
import {mergeGeometries} from './vendor/utils/BufferGeometryUtils.js'

const V=(...a)=>new T.Vector3(...a)
const {clamp,lerp}=T.MathUtils
const pi=Math.PI
const doorKey='BATTERY_DOOR',lockKey='BATTERY_LOCK',packKey='BATTERY_PACK',tabKey='BATTERY_RELEASE'

function group(parent,name){
 const g=new T.Group()
 g.name=name
 parent.add(g)
 return g
}

function rect(x,y,w,h,r=.12,bottom=r){
 const s=new T.Shape(),l=x-w/2,b=y-h/2,u=x+w/2,t=y+h/2
 s.moveTo(l+bottom,b);s.lineTo(u-bottom,b)
 s.quadraticCurveTo(u,b,u,b+bottom);s.lineTo(u,t-r)
 s.quadraticCurveTo(u,t,u-r,t);s.lineTo(l+r,t)
 s.quadraticCurveTo(l,t,l,t-r);s.lineTo(l,b+bottom)
 s.quadraticCurveTo(l,b,l+bottom,b)
 return s
}

// A single nylon moulding. Sweep the hooked nose, raised finger ridge
// and recessed runner together so the shoulder cannot lag behind the tip.
function catchGeometry(){
 // Cross sections of the single moulding. The thumb shelf is wider and
 // sits proud of the angled runner. The hook's underside clears the cell.
 const points=[],tri=[],color=[],sections=104
 const smooth=T.MathUtils.smoothstep
 let previous
 for(let i=0;i<=sections;i++){
  const u=(1-Math.cos(pi*i/sections))/2
  const edge=Math.min(u,1-u)*6.96
  const roll=r=>r-Math.sqrt(Math.max(0,r*r-Math.max(0,r-edge)**2))
  const x=30.15+6.96*u
  const runnerX=30.29+6.62*u
  const arc=clamp((u-.218)/.782,0,1)
  const nose=3.32+2.48*(1-(1-arc**1.7)**1.84)+roll(.28)
  // The side view shows a lower heel, a sloping thumb ramp, then a
  // nearly vertical step down to the runner inside the black guide.
  const raised=smooth(u,.332,.472)
  const shoulder=5.99+1.13*u+.30*raised-roll(.25)
  const crown=30.74+.90*raised+.084*Math.sin(pi*u)-roll(.14)
  const back=10.65+.96*smooth(u,.12,.7)-roll(.19)
  const slope=lerp(nose,shoulder,.36)
  const loop=[
   [x,nose+.063,29.53,.67],[x,nose,29.64,.79],
   [x,nose+.018,30.015,.89],[x,nose+.07,30.19,.92],
   [x,nose+.20,30.34,.98],[x,slope-.24,30.5+.28*raised,1.04],
   [x,slope+.09,30.66+.55*raised,1.17],
   [x,shoulder-.81,crown-.06,1.21],
   [x,shoulder-.42,crown+.014,1.26],
   [x,shoulder-.14,crown-.003,1.18],
   [x,shoulder-.036,crown-.072,1.0],
   [x,shoulder,crown-.20,.94],
   [x,shoulder+.024,30.20,.87],
   [runnerX,shoulder+.105,30.05,.68],[runnerX,shoulder+.29,30.03,.78],
   [runnerX,lerp(shoulder,back,.50),29.94,.94],
   [runnerX,lerp(shoulder,back,.82),29.75,.72],
   [runnerX,back-.11,29.56,.50],[runnerX,back,29.42,.37],
   [runnerX,back,29.11,.33],[runnerX,back-.16,28.99,.34],
   [runnerX,8.22,28.99,.38],[runnerX,7.94,29.13,.49],
   [x,7.37,29.50,.61],[x,nose+.14,29.50,.67]]
  function section(side){
   for(const [px,y,z,light] of loop){
    points.push(px,y,z)
    const g=light*side*(.88+.12*smooth(edge,0,.31))
    color.push(g,g*(.978+.02*light),g*(.85+.142*light))
   }
  }
  const start=points.length/3,n=loop.length
  section(1)
  if(i)for(let k=0;k<n;k++){
   const l=(k+1)%n
   tri.push(previous+k,start+k,start+l,start+l,previous+l,previous+k)
  }
  previous=start
  if(i===0||i===sections){
   const cap=T.ShapeUtils.triangulateShape(loop.map(([,y,z])=>new T.Vector2(y,z)),[])
   const offset=points.length/3
   for(const face of cap)for(const j of i?face:face.reverse())tri.push(offset+j)
   section(.88)
  }
 }
 const mesh=new T.BufferGeometry()
 mesh.setAttribute('position',new T.Float32BufferAttribute(points,3))
 mesh.setAttribute('color',new T.Float32BufferAttribute(color,3))
 mesh.setIndex(tri)
 mesh.computeVertexNormals()
 return mesh
}

// Keep independent batches only where the material, motion or hit target
// differs. The small screws, contacts and hinge turns share their draws.
function batch(parent,key){
 const batches=new Map()
 function add(g,m){
  if(!batches.has(m))batches.set(m,[])
  if(g.index)g=g.toNonIndexed()
  if(!g.attributes.normal)g.computeVertexNormals()
  const pos=g.attributes.position
  if(m.normalMap){
   const uv=[],normal=g.attributes.normal
   // Each planar face of an extrusion needs two non-degenerate UV axes.
   for(let i=0;i<pos.count;i++){
    const x=pos.getX(i),y=pos.getY(i),z=pos.getZ(i)
    if(Math.abs(normal.getZ(i))>.6)uv.push(x/16,y/16)
    else if(Math.abs(normal.getX(i))>.6)uv.push(z/16,y/16)
    else uv.push(x/16,z/16)
   }
   g.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
  }else g.deleteAttribute('uv')
  batches.get(m).push(g)
 }
 function slab(shape,z,h,m,b=.045){
  b=Math.min(b,h*.4)
  add(new T.ExtrudeGeometry(shape,{depth:h-2*b,curveSegments:h>20?48:8,bevelEnabled:b>0,
   bevelThickness:b,bevelSize:b,bevelSegments:2}).translate(0,0,z+b),m)
 }
 function pad(x,y,z,w,h,d,m,r=.14,b=.035){slab(rect(x,y,w,h,r),z,d,m,b)}
 function pin(x,y,z,r,d,m){
  add(new T.CylinderGeometry(r,r,d,32).rotateX(pi/2).translate(x,y,z+d/2),m)
 }
 function finish(){
  for(const [m,geometries] of batches){
   const mesh=new T.Mesh(mergeGeometries(geometries),m)
   mesh.name=parent.name+' '+m.name
   mesh.userData.battery=key
   parent.add(mesh)
  }
 }
 return {add,slab,pad,pin,finish}
}

// The source solid unites the two sides of the seam. Follow the exact
// perimeter across material splits, including the two curved outer corners.
function rimOf(door,inverse){
 const edges=new Map(),verts=new Map()
 door.traverse(child=>{
  if(!child.isMesh)return
  const {index,attributes}=child.geometry
  const ids=[]
  for(let i=0;i<attributes.position.count;i++){
   const v=V().fromBufferAttribute(attributes.position,i).applyMatrix4(inverse)
   const k=v.toArray().map(p=>Math.round(p*1e4)).join(',')
   ids.push(k);verts.set(k,v)
  }
  for(let i=0;i<index.count;i++){
   const a=ids[index.getX(i)],b=ids[index.getX(i%3===2?i-2:i+1)]
   if(a===b)continue
   const key=a<b?a+'|'+b:b+'|'+a
   if(!edges.delete(key))edges.set(key,[a,b])
  }
 })
 const next=new Map(edges.values()),seen=new Set()
 let rim=[]
 for(let start of next.keys()){
  const loop=[]
  while(!seen.has(start)&&next.has(start)){
   seen.add(start);loop.push(verts.get(start));start=next.get(start)
  }
  if(loop.length>rim.length)rim=loop
 }
 if(rim.length<100)throw Error('Missing battery door perimeter')
 return rim
}

function seam(rim,z,expand){
 const p=[],lower=v=>V(v.x+(v.x-45)*expand,v.y+v.y*expand,z)
 for(let i=0;i<rim.length;i++){
  const a=rim[i],b=rim[(i+1)%rim.length]
  for(const v of [a,b,lower(a),lower(a),b,lower(b)])p.push(v.x,v.y,v.z)
 }
 return new T.BufferGeometry().setAttribute('position',new T.Float32BufferAttribute(p,3))
}

function screw(draw,x,y,z,side,steel,dark){
 draw.pin(x,y,z-.025,1.13,.05,dark)
 draw.pin(x,y,z+side*.09-.09,1.04,.18,steel)
 draw.pad(x,y,z+side*.194-.013,1.21,.32,.026,dark)
 draw.pad(x,y,z+side*.196-.013,.32,1.21,.026,dark)
}

// The spring projects from the well when the cell is out. Move successive
// rings of the swept tube instead of stretching the wire cross section.
function pressureSpring(base,metal){
 // In the empty-bay close-up the tapered spring nests into its own
 // annular seat. End the innermost turn against the rolled metal cap.
 const path=[],turns=7.35,segments=476,sides=12
 for(let j=0;j<=segments;j++){
  const t=j/segments,angle=2*pi*turns*t+2.74,r=5.03-3.56*t
  path.push(V(r*Math.cos(angle),r*Math.sin(angle),.20+.49*t))
 }
 const shape=new T.TubeGeometry(new T.CatmullRomCurve3(path),segments,.195,sides)
 const coil=new T.Mesh(shape,metal)
 coil.name='Battery pressure spring';coil.userData.battery=packKey
 // The closed hub reaches the BP-91's end face at z = -22.06 mm.
 coil.position.set(59.35,-.64,-22.96)
 base.add(coil)
 const pos=shape.attributes.position,rest=pos.array.slice()
 pos.setUsage(T.DynamicDrawUsage)
 const cap=batch(coil,packKey)
 cap.pin(0,0,.42,1.49,.37,metal)
 cap.add(new T.TorusGeometry(1.36,.095,10,48).translate(0,0,.805),metal)
 cap.pin(0,0,.75,1.29,.102,metal)
 cap.add(new T.SphereGeometry(1.27,32,10,0,2*pi,0,pi/2)
  .scale(1,.054/1.27,1).rotateX(pi/2).translate(0,0,.846),metal)
 cap.finish()
 const hub=coil.children[0]
 let last=0
 base.userData.contactSpring=lift=>{
  if(last===lift)return
  last=lift
  const dz=3.2*lift
  for(let j=0;j<=segments;j++){
   const rise=dz*j/segments
   for(let k=0;k<=sides;k++){
    const id=j*(sides+1)+k
    pos.setZ(id,rest[id*3+2]+rise)
   }
  }
  pos.needsUpdate=true
  shape.computeVertexNormals()
  shape.computeBoundingSphere()
  hub.position.z=dz
 }
}

// The room lights have no shadow maps. Estimate the solid angle of the
// mouth, with a soft brushed reflection of the opening on the three liners.
function shadeLining(shader){
 const vars='varying vec3 wellPoint,wellEye,wellNormal;\n'
 shader.vertexShader=vars+shader.vertexShader.replace('#include <begin_vertex>',`
   #include <begin_vertex>
   wellPoint=position;
   wellNormal=normal;
   wellEye=normalize(vec3(modelViewMatrix[0].z,modelViewMatrix[1].z,modelViewMatrix[2].z));
 `)
 shader.fragmentShader=vars+shader.fragmentShader.replace('#include <opaque_fragment>',`
   float depth=max(0.,30.9-wellPoint.z);
   float aperture=1.-depth/length(vec2(depth,17.));
   if(metalness>.5){
    vec3 n=normalize(wellNormal);
    vec3 ray=reflect(-wellEye,n);
    bool side=wellPoint.x<30.;
    float across=side?wellPoint.y-1.4:wellPoint.x-48.;
    float span=side?5.8:wellPoint.y>0.?17.8:13.;
    float edge=1.-.81*smoothstep(.50,1.08,abs(across/span));
    float shine=across+depth*.48*(side?ray.y:ray.x);
    float strip=exp(-pow(abs(shine/span-.35)*3.,2.));
    float facing=abs(dot(wellEye,n));
    float rib=smoothstep(.04,.28,abs(n.z));
    float exposure=(.087+.56*aperture)*edge;
    // Rough rolled steel spreads the studio's small, bright highlights.
    outgoingLight=exposure*outgoingLight/(1.+outgoingLight*1.65);
    // Reflected window light stretches down the satin sheet. The dark
    // return behind the catch and the rolled cut edges stay distinct.
    float glint=(.19+.81*aperture)*(.018+.069*strip+.019*rib)*edge;
    outgoingLight+=vec3(1.,.85,.66)*glint*(.64+.65*(1.-facing));
    // A ray reflected by the steel can see the spring and terminal block
    // on the floor. Blur grows with distance from the stamped end plate.
    if(ray.z<-.2){
     float path=max(0.,wellPoint.z+22.65)/-ray.z;
     vec2 p=wellPoint.xy+path*ray.xy;
     float blur=.43+.057*path;
     float coil=length(p-vec2(59.35,-.64))-3.34;
     float band=exp(-pow(abs(coil)/(1.74+blur),2.));
     vec2 row=p-vec2(35.06,-3.46);
     row.x-=2.8*clamp(floor(row.x/2.8+.5),0.,3.);
     float pads=exp(-dot(row,row)/(blur*blur+.12));
     outgoingLight+=vec3(1.,.85,.61)*edge*(.082*band+.22*pads)/(1.+.10*path);
    }
    // Filtered rolling lines run parallel to the slide direction.
    float line=across*26.+.31*sin(wellPoint.z*.72);
    float brush=(sin(line)+sin(line*1.77))*(1.-smoothstep(.64,2.7,fwidth(line)));
    outgoingLight*=1.+.019*brush;
   }else{
    outgoingLight*=.085+.62*aperture;
   }
   #include <opaque_fragment>
  `)
}

// IMG_2241 and 2244 show a single punch under the card throat, two
// recessed heads opposite and a third narrow folded sheet under the catch.
function lining(well,metal,edge,shade){
 for(const face of ['card','front','hinge']){
  const side=face==='hinge',top=face==='card'
  // Each profile lies in (width, depth), extruded towards the bay.
  const surface=(g,m=metal)=>{
   g.rotateX(pi/2)
   if(side)g.rotateZ(pi/2).translate(29.685,0,0)
   else if(top)g.translate(0,7.502,0)
   else g.rotateZ(pi).translate(96.92,-11.743,0)
   well.add(g,m)
  }
  const profile=side?rect(1.48,2.64,8.54,50.4,.28)
    :top?rect(49.94,2.64,29.35,50.66,.48):rect(48.46,2.87,20.53,51.12,.36)
  const holes=side?[[4.49,20.5,.67],[4.49,15.28,.72],[4.49,9.94,.63]]
    :top?[[48.67,21.64,1.02]]:[[53.62,24.84,.93],[47.06,21.53,.93]]
  for(const [x,z,r] of holes){
   const hole=new T.Path()
   hole.absarc(x,z,r,0,2*pi,false)
   profile.holes.push(hole)
   surface(new T.CylinderGeometry(r,r,.034,32).rotateX(pi/2).translate(x,z,-.023),shade)
   surface(new T.TorusGeometry(r+.02,.038,8,40).translate(x,z,.126))
   if(!top){
    surface(new T.CylinderGeometry(r*.84,r*.84,.06,32).rotateX(pi/2).translate(x,z,.028),side?metal:edge)
    if(side)surface(new T.SphereGeometry(.39,16,8).scale(1,1,.55).translate(x,z,.08))
   }
  }
  surface(new T.ExtrudeGeometry(profile,{depth:.122,curveSegments:12,bevelThickness:.022,
   bevelSize:.022,bevelSegments:3}))
  // Shallow convex pressings, with a smooth run-out at each end.
  const rails=side?[.18]:top?[41.56,56.62]:[42.76,53.86]
  for(const x of rails)surface(new T.CapsuleGeometry(.52,38.3,5,16).scale(1,1,.33).translate(x,-.27,.116))
  // Polished rolled lips catch light even in a nearly straight-on view.
  const [cx,w,lip]=side?[1.48,7.91,27.82]:top?[49.94,28.4,27.93]:[48.46,19.83,28.39]
  surface(new T.CylinderGeometry(.089,.089,w,12).rotateZ(pi/2).translate(cx,lip,.077),edge)
  if(side){
   for(const y of [3.21,5.56])surface(new T.CylinderGeometry(.107,.107,47.3,12)
    .translate(y,1.35,.115))
  }else if(top){
   surface(new T.ExtrudeGeometry(rect(33.28,1.02,4.02,47.38,.32),{depth:.122,
    bevelThickness:.022,bevelSize:.022,bevelSegments:2}))
  }
 }
}

function buildCompartment(base,lid,pack,tab,door,inverse){
 const material=(name,color,roughness,metalness=0)=>new T.MeshStandardMaterial({name,color,roughness,metalness})
 const plastic=material('Polymer',0x2a2a2b,.64),shade=material('Recess',0x090a0c,.82)
 const graphite=material('Inner cover',0x313234,.62,.08),edge=material('Edge',0x18191b,.48)
 const screwMat=material('Fasteners',0x343436,.45,.53),steel=material('Steel',0xbec0c0,.3,.78)
 const brass=material('Contacts',0xd8a04d,.31,.76)
 const white=new T.MeshPhysicalMaterial({name:'Battery catch',color:0xfaf4df,
  roughness:.33,ior:1.48,clearcoat:.18,clearcoatRoughness:.29,
  sheen:.36,sheenColor:0xffedca,sheenRoughness:.52,emissive:0x33291a,
  transparent:true,opacity:.992,vertexColors:true})
 // A milky nylon edge scatters light. Keep the runner in the shadow of
 // its guides without letting a sharp image of the cell show through.
 white.onBeforeCompile=shader=>{
  shader.fragmentShader=shader.fragmentShader.replace('#include <opaque_fragment>',`
   float wrap=1.-max(0.,dot(normal,normalize(vViewPosition)));
   vec3 scatter=vec3(1.,.94,.77)*(.092+.24*wrap*wrap);
   outgoingLight+=scatter*diffuseColor.rgb;
   #include <opaque_fragment>
  `)
 }
 const nickel=material('Leaf spring',0xae9c80,.39,.85)
 const liningMetal=material('Stamped lining',0xa39682,.36,.74)
 liningMetal.envMapIntensity=.59
 const plated=material('Plated terminal',0xc4b69b,.33,.76)
 const carrier=material('Terminal housing',0x18181a,.78,.05)
 const rail=material('Card guides',0x212124,.58,.11)
 const inner=material('Well lining',0x191919,.85)
 inner.envMapIntensity=.13
 inner.onBeforeCompile=liningMetal.onBeforeCompile=shadeLining
 const cut=material('Seam',0x17191a,.68)
 cut.side=T.DoubleSide
 door.traverse(o=>{
  if(o.material?.normalMap){
   graphite.normalMap=plastic.normalMap=rail.normalMap=o.material.normalMap
   rail.normalScale.set(.34,.34)
   graphite.normalScale.set(.38,.38);plastic.normalScale.set(.42,.42)
  }
 })
 // The STEP cut-outs for L/O/C and K came from different GLB materials.
 // Route just the recessed walls and floors to one finish, leaving the
 // little island inside O and the skin at 34.50 mm in body graphite.
 const letters=material('Lock engraving',0x060607,.83)
 letters.envMapIntensity=.08
 door.traverse(o=>{
  if(!o.isMesh)return
  if(o.material.name.startsWith('Anodised'))o.material=material('Lock bevel',0x222325,.65,.08)
  const g=o.geometry,pos=g.attributes.position,marked=[]
  for(let i=0;i<pos.count;i++){
   const v=V().fromBufferAttribute(pos,i).applyMatrix4(inverse)
   if(v.x>62.65&&v.x<64.5&&v.y>1.3&&v.y<8.3&&v.z>34.25)marked[i]=v.z<34.48?2:1
  }
  if(!marked.length)return
  const outside=[],inside=[]
  for(let i=0;i<g.index.count;i+=3){
   const a=g.index.getX(i),b=g.index.getX(i+1),c=g.index.getX(i+2)
   const list=marked[a]+marked[b]+marked[c]>3?inside:outside
   list.push(a,b,c)
  }
  if(!inside.length)return
  g.setIndex(outside.concat(inside))
  g.clearGroups()
  if(outside.length)g.addGroup(0,outside.length,0)
  g.addGroup(outside.length,inside.length,1)
  o.material=[o.material,letters]
 })
 const rim=rimOf(door,inverse)
 const fixed=batch(base,''),cover=batch(lid,doorKey),well=batch(base,packKey)
 // The open CAD lip is returned twice: a moving panel and a stationary
 // recess. The latter flares out slightly so there is no coplanar skin.
 cover.add(seam(rim,32,0),cut)
 fixed.add(seam(rim,30.8,.006),cut)
 const outline=new T.Shape(rim.map(p=>new T.Vector2(p.x,p.y)))
 cover.slab(outline,31.99,.06,edge,0)
 // Fill the entire track beneath the sliding STEP switch.
 cover.pad(56.6,4.75,32.8,5.24,9.04,.35,edge,.9,0)
 cover.pad(56.6,4.75,32.02,5.26,9.06,.8,plastic,.9,0)

 // Recessed inner door, moulded gasket and vented oval insert.
 // The relief on the lid straddles the two-height nylon tongue.
 const seal=rect(48.66,.3,41.6,26.6,1.05,4.6)
 const liner=rect(48.66,.3,41.15,26.14,.95,4.4)
 for(const part of [seal,liner])part.holes.push(rect(33.19,7.03,9.63,10.62,1.19))
 cover.slab(seal,31.65,.36,shade,.08)
 cover.slab(liner,31.15,.58,graphite,.11)
 cover.pad(33.19,7.03,31.968,9.67,10.66,.06,shade,1.19,.014)
 const recess=rect(33.19,7.03,9.20,10.22,1.08)
 const window=new T.Path()
 window.moveTo(30,4.10);window.lineTo(31.06,4.10)
 window.quadraticCurveTo(33.62,6.32,36.05,6.36)
 window.lineTo(36.05,9.49);window.quadraticCurveTo(36.05,10.13,35.47,10.13)
 window.lineTo(30.55,10.13);window.quadraticCurveTo(29.87,10.13,29.87,9.30)
 window.lineTo(29.87,4.51);window.closePath()
 recess.holes.push(window)
 cover.slab(recess,31.855,.122,edge,.037)
 cover.pad(33.07,7.53,31.938,6.51,5.43,.035,plastic,.43,.01)
 cover.pad(33.88,2.65,31.17,7.55,1.21,.74,graphite,.28)
 for(const rim of [true,false]){
  const peg=rect(0,0,rim?3.8:2.97,rim?2.04:1.48,rim?.98:.69)
  cover.add(new T.ExtrudeGeometry(peg,{depth:rim?.33:.53,bevelThickness:.063,
   bevelSize:.065,bevelSegments:3}).rotateZ(.34).translate(31.46,9.95,rim?31.39:31.23),rim?shade:screwMat)
 }
 cover.pad(42.28,-5.28,31.01,17.6,8.7,.26,shade,4.3,.08)
 const grille=rect(42.28,-5.28,16.95,8.03,3.96)
 for(const x of [-6,-2,2,6])for(const y of [-1.75,1.75])
  grille.holes.push(rect(42.28+x,-5.28+y,x*x>12?2.43:3.1,2.73,.5))
 cover.slab(grille,30.65,.4,edge,.055)
 cover.pad(42.28,-5.28,30.91,16.1,7.35,.14,shade,3.65)
 for(const [x,y] of [[66.8,10.9],[63.4,-9.9],[53.7,-10.25],[38.1,11.2],[30.56,-.35]])
  screw(cover,x,y,31.14,-1,screwMat,shade)
 for(const [x,y] of [[44.6,6.7],[60.1,-8.8],[30.7,-6.9]]){
  cover.pin(x,y,31,.91,.17,shade);cover.pin(x,y,30.95,.69,.1,plastic)
 }
 cover.pad(66.8,5.1,31.01,3.33,5.52,.23,shade,.4)
 cover.pad(66.85,5.1,30.54,2.9,2.85,.53,screwMat,.2)
 cover.pin(66.8,5.1,30.48,.94,.14,plastic)
 // Ribbed tongue between the spring barrels on the hinge side.
 cover.pad(25.07,-3.98,30.85,6.39,5.24,1.06,plastic,.22)
 for(const y of [-9.44,1.42]){
  cover.pad(24.49,y,30.92,7.47,2.35,1.07,graphite,.22)
  cover.pad(25.59,(y-3.98)*.5,31.57,5.25,3.1,.34,edge,.28)
 }
 cover.pad(22.01,-3.98,31.58,1.26,6.60,.37,edge,.13)
 for(const y of [-5.02,-2.96]){
  cover.pad(25.31,y,30.827,5.57,1.24,.15,shade,.59)
  cover.pad(25.24,y,30.802,5.31,1.02,.14,graphite,.49)
 }
 cover.finish()

 // The battery and SD openings belong to a single inset frame.
 const deck=rect(44.67,.3,51.45,27.8,.75)
 const cell=(extra=0)=>rect(48.46,-2.12,37.66+extra,19.33+extra,.72,8.9)
 // The runner and pack share a single continuous opening. Overlapping
 // cut-outs make the cap triangulator bridge the corner across the cell.
 const mouth=new T.Shape()
 mouth.moveTo(38.53,-11.785);mouth.lineTo(58.39,-11.785)
 mouth.quadraticCurveTo(67.29,-11.785,67.29,-2.885)
 mouth.lineTo(67.29,6.825);mouth.quadraticCurveTo(67.29,7.545,66.57,7.545)
 mouth.lineTo(37.61,7.545);mouth.quadraticCurveTo(37.32,7.55,37.32,7.79)
 mouth.lineTo(37.32,11.47);mouth.quadraticCurveTo(37.32,11.73,37.02,11.73)
 mouth.lineTo(35.7,11.73);mouth.quadraticCurveTo(35,11.73,34.38,11.55)
 mouth.lineTo(30.36,10.65);mouth.quadraticCurveTo(29.63,10.48,29.63,9.39)
 mouth.lineTo(29.63,-2.885);mouth.quadraticCurveTo(29.63,-11.785,38.53,-11.785)
 deck.holes.push(mouth)
 deck.holes.push(rect(51.20,9.94,27.10,3.8,.43))
 fixed.slab(deck,29.95,.92,plastic,.055)
 fixed.pad(33.31,10.90,27.44,8.24,6.7,1.39,shade,.28)
 fixed.pad(33.46,12.61,28.62,8.13,1.62,1.52,edge,.24)
 fixed.pad(36.95,10.89,28.74,.61,2.31,.56,shade,.18)
 fixed.pad(29.77,9.35,28.8,.28,3.22,.34,edge,.10)
 fixed.add(new T.CylinderGeometry(.078,.078,.69,14).rotateZ(pi/2).translate(30.04,8.28,29.37),nickel)
 fixed.pad(37.26,9.94,28.8,.18,3.68,.47,edge,.08)
 buildSlot(fixed)
 for(const y of [-7.15,-4.3,-1.45])fixed.pad(23.66,y,30.94,5.33,.65,.18,rail,.3,.055)
 // Steel hinge pin with a wound torsion spring and two fixed knuckles.
 for(const y of [-7.1,-1.1])fixed.pad(22.54,y,30.6,2.16,1.07,.76,edge)
 fixed.add(new T.CylinderGeometry(.52,.52,12.7,24).translate(24,-4.1,31.23),steel)
 for(const y of [-9.45,1.25])fixed.pad(24,y,30.54,2.85,2.55,1.32,edge,.35)
 for(const y of [-8.9,1.43])screw(fixed,26.3,y,31.17,1,screwMat,shade)
 const spring=[]
 for(let i=0;i<=288;i++){
  const t=i/288,phi=24*pi*t
  spring.push(V(24+.78*Math.cos(phi),-6.17+4.14*t,31.23+.78*Math.sin(phi)))
 }
 fixed.add(new T.TubeGeometry(new T.CatmullRomCurve3(spring),288,.14,8),screwMat)
 // The free leg of the torsion spring seats in the slotted hinge plate.
 fixed.pad(26.32,-3.77,30.84,2.61,13.25,.36,edge,.44,.06)
 fixed.pad(25.97,-2.04,31.19,1.95,.79,.055,shade,.39,.02)
 fixed.add(new T.CylinderGeometry(.14,.14,1.7,12).rotateZ(pi/2).translate(25.59,-2.03,31.24),screwMat)
 fixed.finish()

 // The left edge of the guide remains below the one-piece white catch.
 const wall=cell(1.6);wall.holes.push(cell())
 well.slab(wall,-23.26,52.2,inner,0)
 const lip=cell(.92);lip.holes.push(cell(-.03))
 well.slab(lip,28.88,1.06,edge,.04)
 well.slab(cell(1.5),-23.95,.70,inner,.1)
 well.slab(cell(-.4),-23.32,.31,carrier,.08)
 lining(well,liningMetal,plated,shade)
 // Black guide and the two short, stepped return tabs on the grip wall.
 for(const y of [-2.8,4.5])well.pad(67.16,y,-21.86,.16,1.21,48.4,inner,.07,.03)
 for(const z of [12.85,22.2]){
  well.pad(67.18,.55,z,.16,4.8,1.46,edge,.07,.028)
  well.pad(67.085,.55,z+.45,.08,3.97,.38,rail,.035,.018)
 }
 well.pad(66.94,-1.09,-22.88,.19,2.27,3.15,screwMat,.085,.038)
 // Stamped black backplate, stepped dividers and peened silver heads.
 well.pad(48.41,4.65,-23.03,35.32,.16,.065,shade,.064,.015)
 well.pad(47.17,-2.6,-23.03,.13,14.42,.065,shade,.054,.012)
 for(const [x,y] of [[43.38,3.73],[49.75,5.76],[53.37,6.22],[53.25,4.51],[64.56,5.94],
                     [54.1,-6.61],[47.27,-8.93],[53.61,-9.15],[57.31,-8.68]]){
  well.pin(x,y,-23.03,.58,.17,shade);well.pin(x,y,-22.87,.426,.23,nickel)
  well.add(new T.SphereGeometry(.402,16,8).scale(1,1,.32).translate(x,y,-22.64),plated)
 }
 well.pin(53.88,-7.94,-23.03,.59,.13,shade)
 well.pad(53.88,-8.15,-22.91,.66,.24,.04,screwMat,.1,.012)
 well.pin(59.35,-.64,-23.04,5.65,.097,shade)
 well.pin(59.35,-.64,-22.95,5.36,.052,screwMat)
 well.pin(59.35,-.64,-22.906,5.19,.05,inner)
 pressureSpring(base,nickel)

 // Four bent spring leaves. Their crowns meet the four BP-91 pads at
 // z=-21.54; their tails sit down inside separate keyed guide slots.
 well.slab(rect(39.26,-3.45,15.01,11.5,.83,4),-23.04,.29,shade,.05)
 well.slab(rect(39.26,-3.45,14.37,10.92,.74,3.82),-22.78,.43,carrier,.09)
 well.pad(39.26,-1.95,-22.39,12.75,6.8,.30,screwMat,.51)
 well.pad(39.26,-8.72,-22.52,2.86,1.9,.40,shade,.42)
 well.pad(39.26,-8.89,-22.13,1.8,1.05,.055,carrier,.25)
 well.pin(35.45,-6.84,-22.37,.53,.056,shade)
 well.pin(35.45,-6.84,-22.32,.40,.062,edge)
 for(const dir of [-1,1]){
  well.pad(39.26+dir*6.53,-1.94,-22.3,.36,5.38,.225,edge,.15)
  well.pad(39.26+dir*4.19,-8.18,-22.37,2.27,.22,.19,screwMat,.096)
 }
 const leaf=new T.Shape()
 leaf.moveTo(-4.26,-22.008);leaf.lineTo(-3.35,-22.008)
 leaf.bezierCurveTo(-2.92,-22.008,-2.68,-21.54,-1.95,-21.54)
 leaf.bezierCurveTo(-1.26,-21.54,-1.47,-21.93,-.34,-21.93)
 leaf.lineTo(.32,-21.93);leaf.lineTo(.32,-22.023)
 leaf.lineTo(-.34,-22.023)
 leaf.bezierCurveTo(-1.47,-22.023,-1.26,-21.633,-1.95,-21.633)
 leaf.bezierCurveTo(-2.68,-21.633,-2.92,-22.10,-3.35,-22.10)
 leaf.lineTo(-4.26,-22.10);leaf.closePath()
 for(let i=0;i<4;i++){
  const x=35.06+i*2.80
  well.pad(x,-1.95,-22.14,1.95,5.72,.083,shade,.20,.014)
  well.pad(x,-1.53,-22.08,.99,4.62,.04,inner,.14,.012)
  const strip=new T.ExtrudeGeometry(leaf,{depth:.68,curveSegments:10,bevelEnabled:false})
  well.add(strip.rotateX(pi/2).rotateZ(pi/2).translate(x-.34,0,0),brass)
  well.pad(x,-3.73,-22.02,1.19,1.17,.153,plated,.12,.03)
  well.pad(x,.13,-22.015,.77,.54,.115,nickel,.094,.018)
 }
 well.finish()
 const clip=batch(tab,tabKey)
 clip.add(catchGeometry(),white)
 clip.finish()
 // Soft contact shadow on the battery cap only. A fully retracted catch
 // or raised battery must leave neither a floating mark nor a pick target.
 // Clip the shadow to the stepped top edge of the BP-91. Points outside
 // the cell silhouette must not leave a dark patch hanging in the notch.
 const footprint=new T.Shape()
 footprint.moveTo(30.25,2.58);footprint.lineTo(37.49,2.58)
 for(let j=0;j<=24;j++){
  const x=lerp(37.49,32.34,j/24)
  footprint.lineTo(x,-3.26+Math.sqrt(10.31**2-(39.15-x)**2)-.015)
 }
 footprint.lineTo(30.25,4.466);footprint.closePath()
 const shadow=new T.Mesh(new T.ShapeGeometry(footprint),new T.ShaderMaterial({
  transparent:true,depthWrite:false,
  uniforms:{shift:{value:0},opacity:{value:0}},
  vertexShader:'varying vec2 p;void main(){p=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
  fragmentShader:`
   varying vec2 p;
   uniform float shift,opacity;
   void main(){
    float u=clamp((p.x-31.67)/5.44,0.,1.);
    float nose=3.22+2.48*(1.-pow(1.-pow(u,1.7),1.84))+shift;
    float d=max(abs(p.x-33.63)-3.49,nose-p.y);
    gl_FragColor=vec4(.016,.012,.007,opacity*(1.-smoothstep(-.24,.53,d)));
   }`
 }))
 shadow.name='Battery catch shadow'
 shadow.position.z=29.396
 shadow.raycast=()=>{}
 shadow.onBeforeRender=()=>{
  shadow.material.uniforms.shift.value=tab.position.y
  const seated=Math.abs(pack.position.z-3.82)<.001&&pack.scale.x===1
  shadow.material.uniforms.opacity.value=seated ? .62 : 0
 }
 base.add(shadow)
}

export function createBattery(root,sound,onContact,onSDContact){
 const door=root.getObjectByName(doorKey),lock=root.getObjectByName(lockKey)
 const base=group(root,'Battery compartment')
 base.position.set(.01525,-.00045,.001355)
 base.rotation.set(pi/2,pi,0,'YXZ');base.scale.setScalar(.001);base.updateMatrix()
 const hinge=group(base,'Battery hinge'),lid=group(hinge,'Battery lid')
 hinge.position.set(21.3,-4.1,32.5)
 lid.position.copy(hinge.position).negate()
 const cad=group(lid,'Battery CAD')
 cad.applyMatrix4(base.matrix.clone().invert())
 cad.add(door,lock)
 for(const item of [door,lock])item.traverse(o=>{if(o.isMesh)o.userData.battery=item.name})
 const pack=group(base,'Battery pack'),tab=group(base,'Battery release')
 buildCompartment(base,lid,pack,tab,door,cad.matrix)
 const card=group(base,'SD card')
 let grain
 door.traverse(o=>{if(o.material?.normalMap)grain=o.material.normalMap})
 const lightPack=buildPack(pack,batch,rect,packKey,grain)
 buildCard(card,batch,sdKey,grain)
 const state={slide:0,angle:0,tab:0,lift:0,path:0,sdLift:0,sdPath:0}
 const tray=createTray(base,pack,card,state)
 let sdOut=false,sdRaised=false,sdDown=false
 const queue=[]
 let dragging=false,opened=false,removed=false,ejected=false,connected=true
 const clamp01=x=>clamp(x,0,1),ease=t=>t*t*(3-2*t)
 function pose(){
  card.position.set(50.1,9.94,14.47+state.sdLift)
  card.quaternion.copy(sdSeated);card.scale.setScalar(1)
  lock.position.x=.002*state.slide
  hinge.rotation.y=-state.angle*pi/180
  // Release the spring-loaded catch once the cell clears its nose.
  const slide=state.tab*(1-ease(clamp01((state.path-.35)/.1)))
  tab.position.y=slide*3.98
  tab.position.x=-slide*.06
  tab.position.z=-slide*.19
  // The contacts separate as the spring pushes the pack off its seat.
  // Reconnect only after the insertion stroke has finished.
  const seated=state.lift===0&&state.path===0
  if(seated!==connected){
   connected=seated
   onContact(seated)
  }
  pack.position.set(48.46,-2.12,3.82+state.lift*8.4)
  lightPack(state.lift*8.4+65*ease(clamp01(state.path/.43)))
  base.userData.contactSpring?.(state.lift)
  pack.scale.setScalar(1)
  pack.quaternion.identity()
 }
 pose()
 function detached(key){
  if(!queue.length&&!tray.busy())return tray.parked(key)
 }
 function finishDrag(commit){
  const item=tray.finish(commit)
  if(!item)return
  if(!opened)open()
  if(item.sd)seatCard()
  else insert()
 }
 function restoreRemoved(){
  queue.length=0
  connected=false;removed=true;ejected=true
  Object.assign(state,{path:1,lift:1,tab:1})
  pose()
 }
 function step(duration,end,cue,curve=ease,contact){
  queue.push({duration,end,cue,curve,contact,elapsed:0})
 }
 function update(dt){
  const moving=tray.update(dt)
  if(!queue.length)return moving
  while(queue.length&&dt>0){
   const s=queue[0]
   if(!s.start){
    s.start={...state}
    if(s.cue)sound(s.cue)
    if(s.contact!=null)onSDContact(s.contact)
   }
   const part=Math.min(dt,s.duration-s.elapsed)
   s.elapsed+=part;dt-=part
   const t=s.curve(clamp01(s.elapsed/s.duration))
   for(const key in s.end)state[key]=lerp(s.start[key],s.end[key],t)
   if(s.elapsed>=s.duration)queue.shift()
  }
  pose()
  return true
 }
 function open(){
  opened=true
  step(.072,{slide:1})
  step(.215,{angle:99},'batteryUnlock',t=>1-(1-t)**2)
  step(.076,{angle:95},'batteryOpen')
 }
 function close(){
  if((sdRaised&&!sdOut)||(ejected&&!removed))return
  opened=false
  step(.22,{angle:0})
  step(.055,{slide:.82},'batteryClose')
  step(.085,{slide:0},'batteryLock')
 }
 function eject(){
  ejected=true
  step(.075,{tab:1})
  step(.145,{lift:1},'batteryEject',t=>1-(1-t)**3)
 }
 function insert(){
  if(removed)step(.34,{path:0})
  step(.16,{lift:0})
  step(.09,{tab:0},'batteryInsert')
  removed=false;ejected=false
 }
 function seatCard(){
  if(sdOut)step(.29,{sdPath:0})
  step(.18,{sdLift:-1.18},'sdPush')
  step(.085,{sdLift:0},'sdLatch',ease,true)
  sdOut=sdRaised=false
 }
 function pressCard(){
  if(queue.length||!opened||sdRaised)return false
  sdDown=true
  step(.095,{sdLift:-1.18},'sdPress')
  return true
 }
 function releaseCard(commit){
  if(!sdDown)return
  sdDown=false
  if(!commit)return step(.07,{sdLift:0})
  sdRaised=true
  step(.096,{sdLift:6.84},'sdPop',t=>1-(1-t)**3,false)
  step(.06,{sdLift:6.32})
 }
 function restoreSD(present){
  // A rejected physical change cannot leave an animation in flight.
  for(let i=queue.length-1;i>=0;i--){
   if('sdPath' in queue[i].end||'sdLift' in queue[i].end)queue.splice(i,1)
  }
  sdDown=false
  sdOut=sdRaised=!present
  Object.assign(state,{sdPath:present?0:1,sdLift:present?0:6.32})
  card.position.set(50.1,9.94,14.47+state.sdLift)
  card.quaternion.copy(sdSeated);card.scale.setScalar(1)
 }
 function activate(name){
  if(queue.length||dragging||tray.busy())return
  if(name===sdKey){
   if(sdOut)return
   else if(opened&&sdRaised){
    sdOut=true
    step(.68,{sdPath:1})
   }else if(pressCard())releaseCard(true)
   return
  }
  if(name===doorKey||name===lockKey)return opened?close():open()
  if(!opened)return
  if(removed)return
  if(name===tabKey){if(!ejected)eject();return}
  if(name!==packKey)return
  if(!ejected)return eject()
  removed=true
  step(.8,{path:1})
 }
 function drag(fraction){
  if(opened||queue.length)return
  dragging=true;state.slide=clamp01(fraction);pose()
 }
 function release(commit){
  if(!dragging)return
  dragging=false
  if(commit&&state.slide>=.5)open()
  else step(.11,{slide:0})
 }
 function projectSlide(camera,width,height){
  const project=x=>base.localToWorld(V(x,4.75,34.5)).project(camera)
  const d=project(55.6).sub(project(57.6))
  return {x:d.x*width/2,y:-d.y*height/2}
 }
 // The outside shell has hundreds of thousands of triangles. Check the
 // underside and its opening analytically before raycasting the small parts.
 const inverse=new T.Matrix4(),localRay=new T.Ray(),point=V()
 const bodyCore=new T.Box3(V(-38,-12,-33),V(68,15,33))
 const outerBody=new T.Box3(V(-47.3,-21.1,-35.9),V(77.7,89,35))
 const exterior=root.children.filter(o=>o!==base)
 const entry=V()
 const closedBounds=new T.Box3(V(19.3,-13.4,31.9),V(70.18,14,35))
 const bounds=new T.Box3(V(-41,-26,-24),V(71,26,147))
 function hit(raycaster){
  if(state.sdPath===1&&raycaster.intersectObject(card,true).length)return sdKey
  if(state.path===1&&raycaster.intersectObject(pack,true).length)return packKey
  base.updateWorldMatrix(true,false)
  localRay.copy(raycaster.ray).applyMatrix4(inverse.copy(base.matrixWorld).invert())
  const idle=!opened&&!removed&&!queue.length
  if(idle&&localRay.direction.z>-.02)return ''
  if(!localRay.intersectBox(idle?closedBounds:bounds,point))return ''
  base.updateWorldMatrix(false,true)
  const first=raycaster.intersectObject(idle?lid:base,true)[0]
  const key=first?.object.userData.battery
  if(!key)return ''
  point.copy(first.point).applyMatrix4(inverse)
  if(localRay.direction.z>-.02){
   // From the side, the raised lid and the extracted pack remain usable.
   // Reject the hidden side of the hull cheaply, and only test the full
   // exterior when a ray barely grazes it (e.g. past the extended LCD).
   if(point.z<34.499)return ''
   const distance=localRay.origin.distanceToSquared(point)
   if(localRay.intersectBox(bodyCore,entry)&&localRay.origin.distanceToSquared(entry)<distance)return ''
   if(localRay.intersectBox(outerBody,entry)&&localRay.origin.distanceToSquared(entry)<distance&&
      raycaster.intersectObjects(exterior,true)[0]?.distance<first.distance-.001)return ''
  }else if(point.z<34.499){
   // A hit below the skin must cross the actual door footprint first.
   localRay.at((34.5-localRay.origin.z)/localRay.direction.z,point)
   if(point.y< -13.45||point.y>14||point.x>70.3||point.x<19.3)return ''
   if(point.x<27.3&&(point.y>3.34||point.y< -11.54))return ''
  }
  if(opened&&key===lockKey)return doorKey
  if(!opened&&key===doorKey&&Math.abs(point.x-56.6)<3.4&&Math.abs(point.y-4.75)<4.9)return lockKey
  return key
 }
 return {hit,activate,drag,release,projectSlide,update,layout:tray.layout,restoreRemoved,
  pressCard,releaseCard,restoreSD,
  cardParked:()=>state.sdPath===1&&!queue.length,
  detached,finishDrag,movePart:tray.move,aligned:tray.aligned,margin:tray.margin,reach:tray.reach,
  setTopView:tray.setTopView,fraction:()=>state.slide}
}
