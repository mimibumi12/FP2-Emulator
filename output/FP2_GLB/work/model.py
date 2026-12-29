from gl import *
from PIL import ImageDraw,ImageFont,ImageFilter
from scipy.ndimage import gaussian_filter
d=np.load('mesh.npz')
v,t,n,i=[d[k] for k in 'vtni']
r=np.load('ranges.npy')
x,y,z=r.mean(1).T
dx,dy,dz=(r[:,1]-r[:,0]).T
f=np.arange(len(x));vi=np.zeros(len(v),int);vi[t.ravel()]=i.repeat(3)
uv=np.full((len(v),2),np.nan)
def seq(a,b):return (f>=a)&(f<=b)
def plane(ids,axes,origin,size):
 m=np.isin(vi,ids)
 uv[m]=(v[m][:,axes]-origin)/size
def normap(name,h):
 a=(np.roll(h,1,1)-np.roll(h,-1,1))*.5
 b=(np.roll(h,-1,0)-np.roll(h,1,0))*.5
 nm=np.stack([a,b,np.ones_like(h)],2)
 return texture(name,127.5*(1+nm/np.linalg.norm(nm,axis=2,keepdims=True))+.5)
rand=np.random.default_rng(525)
noise=rand.normal(size=(256,256))
grain=normap('Powder coat',gaussian_filter(noise,.72,mode='wrap')*.32)
Y,X=np.indices((256,256))/16
h=4.5*np.maximum(0,1-np.hypot(X%1-.5,Y%1-.5)*2)**1.15
gripnorm=normap('Knurled rubber',gaussian_filter(h,.9,mode='wrap')+noise*.05)
black=[37,38,41];white=[255]*3
main=material('Graphite | fine grain',black,.56,.18,nrm=grain)
rubber=material('Grip | diamond stipple',[41,42,45],.52,.07,nrm=gripnorm)
dark=material('Anodised black',[22,23,26],.34,.45)
matt=material('Baffles',[9,10,12],.68)
key=material('Keys | black resin',[19,20,22],.29,.1)
soft=material('Connector covers',[48,49,53],.65)
silver=material('Machined steel',[206,204,199],.265,.88)
steel=material('Satin chrome',[178,178,175],.37,.82)
gold=material('Gold contacts',[243,185,102],.25,.84)
ink=material('Inlaid lettering',[210,211,209],.42,.12)
red=material('Carmine enamel',[199,16,24],.31,.1)
led=material('Indicator lens',[60,72,84],.16,.22)
a=np.full(len(f),main)
a[seq(0,173)|seq(4840,5441)]=dark
a[seq(0,5)|seq(5437,5441)]=key
a[seq(4792,4839)|seq(4778,4791)|seq(854,939)|seq(3442,3456)]=key
a[seq(2119,3198)&(y>26)]=dark
a[seq(3175,3180)]=key
a[seq(4320,4619)]=dark
a[[4323,4340,4587,4589,4609,4569]]=matt
a[4342]=steel
a[[4596,4608,4326]]=red
a[seq(3464,3969)]=dark
a[seq(3492,3871)]=matt
a[seq(3711,3829)&(z< -14.78)]=gold
a[seq(3468,3473)|seq(3965,3966)|(f==3879)]=silver
a[seq(3881,3885)]=red
a[seq(3887,3958)]=steel
a[seq(3960,3963)]=dark
a[seq(3390,3404)|seq(4305,4319)]=dark
a[[3399,4313,847,4141]]=led
a[seq(3405,3425)|seq(3384,3388)|seq(4643,4653)]=matt
a[[4655,4678,3427,4285,4601,840,942,955,974,992,1022]]=ink
a[seq(1754,1872)|seq(4158,4200)]=soft
a[[1764,1777,1792,1807,1812,1861,4169]]=matt
a[seq(4020,4138)|seq(1673,1679)|seq(1685,1695)|seq(4261,4271)|seq(211,225)]=dark
a[[4041,4100,1677,1691,4267,220,1666,4002,4715]]=matt
a[seq(1509,1561)]=dark
a[seq(1567,1610)&(x>62)&(x<65)]=soft
a[[310,279,600,4742,1220,1364,4227,4737]]=matt
a[seq(682,705)&(z>19.8)]=dark
a[[174,175,177,178,179,181,182,195,208,209,210,231,259,4639,4730,4754,4756,4758,4759]]=rubber
# Face-level projection for smooth tangent continuity
axis=np.argmin(np.ptp(r,axis=1),1)
axis[[174,175,177,178,179,181,195,4756,4758,4759]]=2
axis[[209,210,259,4730]]=0
for ax,pair in enumerate([[2,1],[0,2],[0,1]]):
 for m,sz in [(rubber,17.6),(main,16)]:
  sel=(axis[vi]==ax)&(a[vi]==m)
  uv[sel]=v[sel][:,pair]/[sz,-sz]
# Continuous strip around front and rear corners of the hand grip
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
# screen and optical filter
Y,X=np.mgrid[0:1:512j,0:1:1024j]
U=(X-.5)*75;V=(.5-Y)*56.6
p=(np.abs(U)<33.4)&(np.abs(V-2.1)<22.25)
glow=7*X+3*(1-Y)+5*np.exp(-((X-.64)**2+(Y-.28)**2)*5)
im=np.where(p[:,:,None],np.array([17,20,23]),np.array([7,8,10]))+glow[:,:,None]
a[691]=material('LCD | smoked glass',white,.185,.31,texture('Rear display',im))
plane([691],[0,1],[-37.9,33.35],[74.96,-56.6])
U=X*38.03-19.015;V=Y*27.53-13.765
edge=np.minimum(18.05-np.abs(U),12.03-np.abs(V))
im=np.array([54,4,29])+np.clip(1-X*.86-Y*.39,0,1)[:,:,None]*[87,14,45]
im+=np.exp(-((X-.28)**2+(Y-.46)**2)*9)[:,:,None]*[21,0,4]
im[edge<0]*=.55
im+=np.exp(-((edge+.1)/.19)**2)[:,:,None]*[67,27,95]
im+=np.exp(-((edge+.59)/.11)**2)[:,:,None]*[25,4,45]
a[3558]=material('CMOS | optical filter',white,.16,.45,texture('Dichroic coating',im))
plane([3558],[0,1],[19.015,13.765],[-38.03,-27.53])
# control-housing silkscreen
atlas=Image.new('RGB',(2048,2048),(20,21,23))
def patch(ids,axes,center,size,rect,col):
 u,w,W,H=rect
 atlas.paste(tuple(col),(u,w,u+W,w+H))
 sel=np.isin(vi,ids)
 uv[sel]=((v[sel][:,axes]-center)/np.array(size)*[1,-1]+.5)*[W,H]/2048+[u/2048,w/2048]
 def xy(x,y):return (round(u+W*(.5+(x-center[0])/size[0])),round(w+H*(.5-(y-center[1])/size[1])))
 return xy
def text(xy,x,y,s,W,H,colour=218,rot=0):
 font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf',160)
 layer=Image.new('L',(2000,260));ImageDraw.Draw(layer).text((0,0),s,font=font,fill=255)
 layer=layer.crop(layer.getbbox()).resize((W,H),Image.Resampling.LANCZOS).rotate(rot,expand=True)
 x,y=xy(x,y);atlas.paste((colour,)*3,(x-layer.width//2,y-layer.height//2,x+(layer.width+1)//2,y+(layer.height+1)//2),layer)
draw=ImageDraw.Draw(atlas)
def box(center,w,h,rad=0,colour=215,line=0):
 x,y=center;b=(x-w//2,y-h//2,x+w//2,y+h//2)
 c=(colour,)*3 if isinstance(colour,int) else colour
 if line:draw.rounded_rectangle(b,rad,outline=c,width=line)
 else:draw.rounded_rectangle(b,rad,fill=c)
top=patch([4283,1655],[0,2],[15,0],[108,-32],(0,0,2048,608),black)
text(top,-29.2,-12.47,'POWER',191,35)
text(top,-15.36,-12.47,'CINE',129,35)
text(top,-2.49,-12.47,'STILL',154,35)
for X in [-10.29,-8.54]:box(top(X,-12.47),9,38,2)
text(top,28.4,-13.4,'REC',100,29)
text(top,32.5,7.35,'Q',42,45,181)
box(top(35.85,7.35),47,37,3,178,5)
for ang in [1,-1]:
 cx,cy=top(35.85,7.35);draw.line((cx-22,cy-ang*16,cx+22,cy+ang*16),fill=(178,)*3,width=4)
backkeys=[]
for l,(ids,center,s,W) in enumerate([([4800,4801],[47.38,-16.75],'MENU',206),([4816,4817],[47.38,16.65],'QS',94),([4832,4833],[47.38,27.15],'AEL',124),([4770],[59.4,14.9],'FOCUS',300),([4761],[56.65,-15.5],'',0)]):
 backkeys+=ids
 xy=patch(ids,[0,1],center,[10,10],(l*400,640,400,400),[19,20,22] if l<3 else black)
 if s:text(xy,*center,s,W,64)
 else:
  for px in [-1,0,1]:
   for py in [-1,0,1]:box(xy(center[0]+px*.92,center[1]+py*.92),24,24,3)
for l,(j,X,s) in enumerate(zip([867,888,909,930],[-22.3,-9.8,9.8,22.3],['','','COLOR','MODE'])):
 backkeys.append(j)
 xy=patch([j],[0,1],[X,-29],[10,5],(l*500,1056,500,250),[19,20,22])
 if s:text(xy,X,-29,s,374 if l==2 else 310,76)
 else:
  box(xy(X,-29),192,132,13,207,14)
  if l==0:
   cx,cy=xy(X,-29);draw.polygon([(cx-25,cy-38),(cx-25,cy+38),(cx+39,cy)],fill=(218,)*3)
  else:
   for px in [-2.32,2.32]:box(xy(X+px,-29),11,120,3)
xy=patch([838],[0,1],[15,-29.5],[114,12],(0,1340,2048,216),black)
box(xy(30,-29.35),31,45,4,136,5);box(xy(30,-27.78),42,5,1,136);box(xy(30,-27.57),14,6,1,136)
xy=patch([4019],[2,1],[0,0],[34,64],(0,1576,240,456),black)
text(xy,3.5,11.9,'DC',24,11,223,90)
xy=patch([4326],[0,2],[28.4,-6.8],[8,-8],(280,1580,420,420),[17,17,19])
box(xy(28.4,-6.8),183,183,92,(250,26,44))
screws=[3893,3905,3917,3929,3941,3953]
for j in screws:xy=patch([j],[0,1],[x[j],y[j]],[3.2,3.2],(740,1580,420,420),[160,157,151])
for w,c in [(72,211),(55,84),(41,38)]:
 for k in [1,-1]:draw.line((950-92,1790-46*k,950+92,1790+46*k) if k==1 else (950-46,1790+92,950+46,1790-92),fill=(c,)*3,width=w)
for j in [1666,4002,4715]:
 xy=patch([j],[2,1],[z[j],y[j]],[3.2,3.2],(1200,1580,420,420),[36,37,40])
for w,c in [(68,71),(51,9)]:
 for a1,b1 in [(80,55),(-55,80)]:draw.line((1410-a1,1790-b1,1410+a1,1790+b1),fill=(c,)*3,width=w)
backkeys.extend([1666,4002,4715])
tex=texture('FP2 | screen printing',atlas)
a[backkeys+[4326]]=material('Printed controls',white,.34,.12,tex)
a[[4283,1655,838,4019]]=material('Printed panels',white,.55,.2,tex)
a[screws]=material('Mount fasteners',white,.36,.78,tex)
mesh('FP2 | Body',v,t,n,a[i],uv)
d=np.load('lug.npz')
v,t,n,i=[d[k] for k in 'vtni']
for s,origin,name in [(-1,[-41.3,0,-8.5],'L'),(1,[71.8,25,13.9],'R')]:
 def rot(v):return v[:,[2,1,0]]*[s,1,-s]
 mesh('Strap lug '+name,rot(v)+origin,t,rot(n),np.array([dark,steel,silver])[i],None)
save('../Sigma_FP2.glb')
