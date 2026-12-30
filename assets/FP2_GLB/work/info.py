import numpy as np
from ortho import mat
d=np.load('body.npz')
v,t,i=[d[k] for k in 'vti']
cnt=np.bincount(i)
print([(int(j),int(cnt[j])) for j in np.argsort(-cnt)[:15]])
ranges=np.full((i.max()+1,2,3),1e3)
for col in range(3):
 np.minimum.at(ranges[:,0,:],i,v[t[:,col]])
 np.minimum.at(ranges[:,1,:],i,-v[t[:,col]])
ranges[:,1]*=-1
np.save('ranges',ranges)
for view in 'FBTLRD':
 data=np.load(view+'.npz'); ids,z,org=[data[k] for k in ('ids','z','origin')]
 def query(x,y):
  a,b=ids[y,x],z[y,x]
  return f'{a}({b:.2f})'
 a,n=np.unique(ids,return_counts=True)
 with open(view+'.txt','w') as out:
  for j,num in sorted(zip(a,n),key=lambda p:-p[1]):
   if j<0 or num<4:continue
   r=ranges[j]@mat(view).T
   print('%4d %6d'%(j,num),' '.join('%5.2f'%x for x in [*r.mean(0),*np.ptp(r,axis=0)]),file=out)
 print(view,org)
