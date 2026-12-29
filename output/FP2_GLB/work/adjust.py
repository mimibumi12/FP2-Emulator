p='gl.py'
s=open(p).read().replace('def mesh(','''def tangent(p,nn,t,uv):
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
def mesh(''').replace('  prim.append','  if "normalTexture" in g["materials"][m]: attrs["TANGENT"]=acc(tangent(v[ix],n[ix],idx.reshape(-1,3),uv[ix]))\n  prim.append')
open(p,'w').write(s)
p='model.py'
s=open(p).read().replace('768j','1024j').replace('patch([4283]','patch([4283,1655]').replace('4283,838','4283,1655,838').replace('-11.43','-12.47').replace("-11.45,'REC',108,35","-13.4,'REC',100,29").replace('for k in np.where((a==rubber)|(a==main))[0]:\n pass\n','')
s=s.replace('tex=texture(\'FP2',"""for j in [1666,4002,4715]:
 xy=patch([j],[2,1],[z[j],y[j]],[3.2,3.2],(1200,1580,420,420),[36,37,40])
for w,c in [(68,71),(51,9)]:
 for a1,b1 in [(80,55),(-55,80)]:draw.line((1410-a1,1790-b1,1410+a1,1790+b1),fill=(c,)*3,width=w)
backkeys.extend([1666,4002,4715])
tex=texture('FP2""")
s=s.replace('# screen and optical filter','''# Continuous strip around front and rear corners of the hand grip
X,Y,Z=v.T
m=vi==195
uv[m,0]=(X[m]-69.2)/17.6
m=vi==4639
uv[m,0]=2.3*np.arctan2(X[m]-69.2,-12.6-Z[m])/17.6
m=np.isin(vi,[210,231,4730])
uv[m,0]=(2.3*np.pi/2+Z[m]+12.6)/17.6
m=vi==4756
uv[m,0]=(2.3*np.pi/2+33.05+1.3*np.arctan2(Z[m]-20.45,X[m]-70.2))/17.6
m=np.isin(vi,[174,175,177,178,179,181,4758,4759])
uv[m,0]=(3.6*np.pi/2+33.05+70.14-X[m])/17.6
for j in [209,259]:
 m=vi==j
 uv[m,0]=(2.3*np.pi/2+Z[m]+12.6)/17.6
 uv[m,1]=-(29.7+5.6*np.arctan2(Y[m]-29.7,X[m]-65.9))/17.6
m=np.isin(vi,[208,4754])
uv[m,0]=(2.3*np.pi/2+Z[m]+12.6)/17.6
uv[m,1]=-(29.7+5.6*np.pi/2+65.9-X[m])/17.6
# screen and optical filter''')
open(p,'w').write(s)
p='render.py'
s=open(p).read().replace('(0,-.01,1)','(0,.01,1)').replace('(.42,-1,.37)','(.47,-1,.305)').replace('(-.46,1,.33)','(-.45,1,.28)').replace('=.52','=.36').replace('o.data.energy=pow','o.data.energy=pow*.77')
open(p,'w').write(s)
