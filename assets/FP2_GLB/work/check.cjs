const fs=require("fs"),val=require("gltf-validator")
val.validateBytes(new Uint8Array(fs.readFileSync("../Sigma_FP2.glb"))).then(r=>{fs.writeFileSync("report.json",JSON.stringify(r,null,2));console.log(r.issues.numErrors,r.issues.numWarnings,r.issues.messages.slice(0,4),r.info.totalTriangleCount)})
