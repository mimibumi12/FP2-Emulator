import * as T from './vendor/three.module.min.js'

// Free slotted plates on the two fixed SH-11 screw axles. The orbit rotates
// the view, so express screen gravity in the body's local hinge planes.
export function strapMotion(root){
 const plates=[]
 root.traverse(o=>{if(o.userData.axle)plates.push(o)})
 const joints=plates.map(plate=>{
  const joint=new T.Group()
  joint.name=plate.name+'_hinge'
  joint.position.fromArray(plate.userData.axle)
  plate.parent.add(joint)
  joint.add(plate)
  plate.position.sub(joint.position)
  return {joint,side:-Math.sign(joint.position.x),speed:0,drive:0}
 })
 let lastYaw,lastPitch
 return function advance(dt,yaw,pitch,split){
  const down=Math.cos(pitch),back=Math.sin(pitch)*Math.cos(yaw)
  const rest=Math.atan2(back,down)
  const reset=lastYaw===undefined||split
  const dx=reset?0:yaw-lastYaw,dy=reset?0:pitch-lastPitch
  lastYaw=yaw;lastPitch=pitch
  let changed=false
  for(const p of joints){
   const old=p.joint.rotation.x
   let angle=old
   if(reset){
    angle=split?0:rest
    p.speed=p.drive=0
   }else if(dt>0){
    // Pitch drives both mounts together. A yawing body accelerates the
    // left and right pivot in opposite directions. Bound sudden view jumps.
    const drive=T.MathUtils.clamp((dy*Math.cos(yaw)-dx*p.side*1.8*Math.cos(angle))/dt,-13,13)
    p.speed+=drive-p.drive
    p.drive=drive
    // Damped physical pendulum; substeps keep a fast drag stable at low FPS.
    const steps=Math.ceil(dt*240),h=dt/steps
    for(let i=0;i<steps;i++){
     const torque=back*Math.cos(angle)-down*Math.sin(angle)
     p.speed+=(560*torque-10*p.speed)*h
     angle+=h*p.speed
    }
    if(!drive&&Math.abs(p.speed)<.006&&Math.abs(angle-rest)<.001){
     angle=rest;p.speed=0
    }
   }
   p.joint.rotation.x=angle
   if(angle!==old)changed=true
  }
  return changed
 }
}
