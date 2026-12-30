const {existsSync}=require('node:fs')
const {join}=require('node:path')

// Standalone apps use a flat Python runtime. Also support already published bundles.
exports.launcher=root=>join(root,existsSync(join(root,'src/launcher.py'))?'src/launcher.py':'launcher.py')
exports.resource=(root,path)=>{
  if(['/model.glb','/bp91.png','/bp91-back.png','/power.png','/controls.wav'].includes(path)){
    const asset=join(root,'assets',path)
    if(existsSync(asset))return asset
    if(path==='/model.glb')return join(root,'model.glb')
  }
  return join(root,'web',path==='/'?'index.html':path)
}
