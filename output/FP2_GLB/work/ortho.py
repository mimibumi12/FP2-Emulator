import numpy as np
from numba import njit
from PIL import Image
@njit(cache=True)
def draw(v,t,w,h):
 z=np.full((h,w),-1000.)
 ii=np.full((h,w),-1)
 for k,tri in enumerate(t):
  a,b,c=v[tri[0]],v[tri[1]],v[tri[2]]
  u=b-a; f=c-a; det=u[0]*f[1]-f[0]*u[1]
  if det>=0:continue
  for j in range(max(0,int(min(a[1],b[1],c[1]))),min(h,int(max(a[1],b[1],c[1]))+1)):
   for i in range(max(0,int(min(a[0],b[0],c[0]))),min(w,int(max(a[0],b[0],c[0]))+1)):
    x=i-a[0];y=j-a[1]
    l=(x*f[1]-y*f[0])/det;m=(y*u[0]-x*u[1])/det
    if l>=0 and m>=0 and l+m<=1:
     d=a[2]+u[2]*l+f[2]*m
     if d>z[j,i]:z[j,i]=d;ii[j,i]=k
 return z,ii
axes={'F':(-1,2,-3),'B':(1,2,3),'T':(1,-3,2),'L':(3,2,-1),'R':(-3,2,1),'D':(1,3,-2)}
def mat(view):
 return np.eye(3)[np.abs(axes[view])-1]*np.sign(axes[view])[:,None]
if __name__=='__main__':
 data=np.load('body.npz');v,t,i=[data[k] for k in 'vti']
 for view in axes:
  p=v@mat(view).T
  p[:,1]*=-1
  origin=np.floor(p[:,:2].min(0))-1
  p[:,:2]=(p[:,:2]-origin)*8
  z,ii=draw(p,t,*np.ceil(p[:,:2].max(0)+8).astype(int))
  ids=i[ii];ids[ii<0]=-1
  np.savez(view+'.npz',z=z,ids=ids,origin=origin)
  rgb=np.random.default_rng(3).integers(60,248,(6000,3),dtype=np.uint8)[ids]
  rgb[ii<0]=245
  Image.fromarray(rgb).save(view+'.png')
