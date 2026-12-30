import numpy as np,json,struct,io
from PIL import Image
buf=bytearray()
g=dict(asset=dict(version='2.0',generator='FP2 | STEP surface conversion'),scene=0,scenes=[dict(nodes=[0])],nodes=[dict(name='SIGMA FP2',children=[])],meshes=[],materials=[],accessors=[],bufferViews=[],images=[],textures=[])
def add(key,**kw):
 a=g[key];a.append(kw);return len(a)-1
def view(b,**kw):
 i=add('bufferViews',buffer=0,byteOffset=len(buf),byteLength=len(b),**kw)
 buf.extend(b);buf.extend(bytes(-len(buf)%4))
 return i
def texture(name,img):
 b=io.BytesIO()
 if not isinstance(img,Image.Image):img=Image.fromarray(np.clip(img,0,255).astype('uint8'))
 img.save(b,format='PNG')
 return add('textures',source=add('images',name=name,mimeType='image/png',bufferView=view(b.getvalue())))
def material(name,c,rough,metal=0,tex=None,nrm=None):
 a=np.array(c)/255
 col=np.where(a<.04045,a/12.92,((a+.055)/1.055)**2.4).tolist()
 p=dict(baseColorFactor=col+[1],roughnessFactor=rough,metallicFactor=metal)
 if tex!=None:p['baseColorTexture']=dict(index=tex)
 kw={} if nrm==None else dict(normalTexture=dict(index=nrm))
 return add('materials',name=name,pbrMetallicRoughness=p,**kw)
def acc(arr,index=False,pos=False):
 arr=np.ascontiguousarray(arr,dtype=('<u2' if arr.max()<65536 else '<u4') if index else '<f4')
 assert np.isfinite(arr).all()
 kw=dict(min=arr.min(0).tolist(),max=arr.max(0).tolist()) if pos else {}
 return add('accessors',bufferView=view(arr.tobytes(),target=34963 if index else 34962),componentType=(5123 if arr.itemsize==2 else 5125) if index else 5126,count=len(arr),type='SCALAR' if index else 'VEC'+str(arr.shape[1]),**kw)
def tangent(p,nn,t,uv):
 ab,ac=(p[t[:,1]]-p[t[:,0]],p[t[:,2]]-p[t[:,0]])
 d,e=(uv[t[:,1]]-uv[t[:,0]],uv[t[:,2]]-uv[t[:,0]])
 sign=np.sign(d[:,0]*e[:,1]-d[:,1]*e[:,0])[:,None]
 u=(ab*e[:,1,None]-ac*d[:,1,None])*sign
 w=(ac*d[:,0,None]-ab*e[:,0,None])*sign
 def unit(a):return a/np.maximum(np.linalg.norm(a,axis=1)[:,None],1e-24)
 def combine(a):
  r=np.zeros_like(p)
  for k in range(3):np.add.at(r,t[:,k],unit(a))
  return r
 u=combine(u);w=combine(w)
 u-=nn*np.sum(nn*u,axis=1)[:,None]
 sel=np.linalg.norm(u,axis=1)<1e-10
 u[sel]=np.cross(nn[sel],np.eye(3)[np.argmin(abs(nn[sel]),axis=1)])
 u=unit(u)
 return np.column_stack([u,np.where(np.sum(w*np.cross(nn,u),axis=1)<0,-1.,1.)])
def mesh(name,v,t,n,mats,uv):
 n=n.copy()
 ln=np.linalg.norm(n,axis=1); mask=ln<1e-12
 if mask.any():
  a,b,c=v[t].transpose(1,0,2);q=np.cross(b-a,c-a)
  for k in range(3):np.add.at(n,t[:,k],q*mask[t[:,k],None])
  ln=np.linalg.norm(n,axis=1); n[ln==0]=[0,1,0]
 n/=np.linalg.norm(n,axis=1)[:,None]
 v=(v-[15.25,.45,1.355])*[-.001,.001,-.001]
 n*=[-1.,1.,-1.]
 prim=[]
 for m in np.unique(mats):
  ix,idx=np.unique(t[mats==m].ravel(),return_inverse=True)
  attrs=dict(POSITION=acc(v[ix],pos=True),NORMAL=acc(n[ix]))
  if uv is not None and np.isfinite(uv[ix]).all():attrs['TEXCOORD_0']=acc(uv[ix])
  if "normalTexture" in g["materials"][m]: attrs["TANGENT"]=acc(tangent(v[ix],n[ix],idx.reshape(-1,3),uv[ix]))
  prim.append(dict(material=int(m),attributes=attrs,indices=acc(idx,True)))
 node=add('nodes',name=name,mesh=add('meshes',name=name,primitives=prim))
 g['nodes'][0]['children'].append(node)
def save(filename):
 g['buffers']=[dict(byteLength=len(buf))]
 j=json.dumps(g,separators=(',',':')).encode()
 j+=b' '*(-len(j)%4)
 with open(filename,'wb') as out:
  out.write(struct.pack('<4sIII4s',b'glTF',2,28+len(j)+len(buf),len(j),b'JSON')+j+struct.pack('<I4s',len(buf),b'BIN\0')+buf)
 print(filename,len(buf),len(g['materials']))
