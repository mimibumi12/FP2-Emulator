"""Procedural FP2 finish maps. Dimensions use the unscaled STEP frame (mm)."""
import struct
import zlib
import numpy as np


# The corner blends and short sidewall returns were missing from the
# original rubber face set. Do not texture the lettering or switch apertures.
GRIP = [*range(174,183),195,208,209,210,231,259,264,265,4639,4730,
        *range(4754,4760)]
INDICATOR_RECESSES = [*range(3390,3396),*range(3401,3405),
                      *range(4305,4311),*range(4316,4320)]
# Seat and rounded nose below the knurling. They are part of the fixed trim.
DIAL_SEAT = [2159,3352]


def _normal_png(height):
    """Tangent normals with seamless periodic derivatives and glTF +V down."""
    def chunk(tag, data):
        return (struct.pack('>I',len(data))+tag+data+
                struct.pack('>I',zlib.crc32(tag+data)))
    h,w=height.shape
    x,y=[(np.roll(height,1,i)-np.roll(height,-1,i))*.5 for i in (1,0)]
    n=np.stack((x,y,np.ones_like(x)),axis=-1)
    rgb=np.rint(127.5*(1+n/np.linalg.norm(n,axis=2,keepdims=True))).astype(np.uint8)
    rows=b''.join(b'\0'+row.tobytes() for row in rgb)
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+
            chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b''))


def finishes(materials):
    """Generate one 16 mm grain tile and one repeating square-pyramid tile."""
    rng=np.random.default_rng(525)
    def soften(a):
        for axis in (0,1):
            a=(np.roll(a,1,axis)+2*a+np.roll(a,-1,axis))*.25
        return a
    # 50 micrometres per sample over the existing 16 mm powder-coat tile.
    grain=rng.normal(size=(320,320))
    kernel=np.exp(-.5*(np.arange(-3,4)/.72)**2)
    kernel/=kernel.sum()
    for axis in (0,1):
        grain=sum(w*np.roll(grain,i,axis) for i,w in zip(range(-3,4),kernel))
    grain*=.29
    # Keep the grip noise independent of the body map resolution.
    rng=np.random.default_rng(525)
    rng.normal(size=(512,512))
    # Four planar faces per stud like the moulded grip. Ease the sharp tips
    # and valleys, retaining a fine independent grain on each facet.
    y,x=np.indices((512,512))+.5
    h=16-np.maximum(abs(x%32-16),abs(y%32-16))
    rubber=soften(h)*.35+soften(rng.normal(size=h.shape))*.095
    for ix,rgb,rough,metal in [(0,[30,31,33],.575,.18),(1,[34,35,37],.66,.015)]:
        linear=((np.array(rgb)/255+.055)/1.055)**2.4
        materials[ix]['pbrMetallicRoughness'].update(
            baseColorFactor=[*linear,1],roughnessFactor=rough,metallicFactor=metal)
    # Match the printed shell's background to the solid graphite faces.
    base=((np.array([37,38,41])/255+.055)/1.055)**2.4
    coat=materials[0]['pbrMetallicRoughness']
    factor=coat['baseColorFactor'][:3]/base
    materials[15]['pbrMetallicRoughness'].update(
        baseColorFactor=[*factor,1],roughnessFactor=coat['roughnessFactor'],
        metallicFactor=coat['metallicFactor'])
    return [_normal_png(grain),_normal_png(rubber)]


def grip_chart(xyz,norm,tri,ids):
    """Unroll the grip as one strip from front to side to back.

    The broad rear panel is drafted by 2.7 degrees. Its 1.3 mm edge rolls
    into two compound fillets. Unwrap those by the arc excess over their
    XY projection instead of letting the pattern collapse on the return.
    """
    x,y,z=xyz.T
    nx,ny,nz=norm.T
    # Rear plane and the four surrounding rounded edges, including the
    # compound corner patches where both normal components are non-zero.
    phi=np.arccos(np.clip(nz,-1,1))
    excess=1.3*(phi-np.sin(phi))/np.maximum(np.hypot(nx,ny),1e-8)
    u=x+nx*excess
    v=y+ny*excess
    # Side panel, top shoulder, lower shoulder, then the front lip.
    edge=71.5+1.3*(np.pi/2-1)
    wrap=np.isin(ids,[208,209,210,231,259,264,265,4730,4754,182])
    u[wrap]=edge+20.45-z[wrap]
    v[wrap]=y[wrap]
    upper=np.isin(ids,[209,259,265])
    v[upper]=29.7+5.6*np.arctan2(y[upper]-29.7,x[upper]-65.9)
    top=np.isin(ids,[208,4754])
    v[top]=29.7+5.6*np.pi/2+65.9-x[top]
    lower=ids==182
    v[lower]=-19.24+5.6*np.arctan2(y[lower]+19.24,x[lower]-65.9)
    front=ids==195
    u[front]=edge+33.05+2.3*np.pi/2+69.2-x[front]
    corner=ids==4639
    u[corner]=edge+33.05+2.3*np.arctan2(-12.6-z[corner],x[corner]-69.2)
    v[front|corner]=y[front|corner]
    # Flat underside and edge facing the LCD.
    left=np.isin(ids,[177,178,179])
    u[left]=39.25-1.3*(np.pi/2-1)+z[left]-19.12
    bottom=ids==181
    v[bottom]=-24.84-1.3*(np.pi/2-1)+z[bottom]-(20.27+.047*(x[bottom]-65.9))
    uv=np.c_[u,-v]/17.6
    # Tangent frame follows the UV directions even across curved fillets.
    a,b,c=xyz[tri].transpose(1,0,2)
    p,q,r=uv[tri].transpose(1,0,2)
    du,dv=q-p,r-p
    sign=np.sign(du[:,0]*dv[:,1]-du[:,1]*dv[:,0])[:,None]
    def tangent(j):
        dirs=((b-a)*dv[:,j,None]-(c-a)*du[:,j,None])*sign
        dirs/=np.maximum(np.linalg.norm(dirs,axis=1,keepdims=True),1e-12)
        result=np.zeros_like(xyz)
        for k in tri.T:np.add.at(result,k,dirs)
        return result-norm*np.sum(norm*result,axis=1,keepdims=True)
    along=tangent(1)
    across=-tangent(0)
    missing=np.linalg.norm(along,axis=1)<1e-6
    along[missing]=np.cross(norm[missing],np.eye(3)[np.argmin(abs(norm[missing]),axis=1)])
    along/=np.linalg.norm(along,axis=1,keepdims=True)
    handed=np.where((np.cross(norm,along)*across).sum(1)<0,-1.,1.)
    return uv,along,handed


def _clip_cells(cells,axis):
    # Keep the polygon intact until it lies on a single pyramid facet.
    done=[]
    for _ in range(12):
        x=cells[:,:,:2]@axis
        low=np.floor(x.min(1)+1e-5)
        high=np.ceil(x.max(1)-1e-5)
        split=high-low>1
        done.append(cells[~split])
        if not split.any():break
        cells=cells[split]
        d=x[split]-np.floor((low[split]+high[split])*.5)[:,None]
        # Vertices on a plane belong to both halves. Interpolate only
        # at actual crossings, carrying barycentric weights and face id.
        d[np.abs(d)<1e-5]=0
        distinct=(np.abs(cells[:,:,2:5]-np.roll(cells[:,:,2:5],1,axis=1))>1e-9).any(-1)
        cross=d*np.roll(d,-1,axis=1)<0
        a,b=np.where(cross)
        c=(b+1)%cells.shape[1]
        w=(d[a,b]/(d[a,b]-d[a,c]))[:,None]
        cut=cells[a,b]*(1-w)+cells[a,c]*w
        children=[]
        for positive in (True,False):
            inside=(d>=0 if positive else d<=0)&distinct
            count=inside.astype(int)+cross
            # Last vertex is repeated as padding.
            last=(count.cumsum(1)-1)
            p,q=np.where(inside)
            target=np.empty_like(cells)
            target[p,last[p,q]-cross[p,q]]=cells[p,q]
            target[a,last[a,b]]=cut
            beyond=np.arange(cells.shape[1])>last[:,-1:]
            p,q=np.where(beyond)
            target[p,q]=target[p,last[p,-1]]
            children.append(target)
        cells=np.concatenate(children)
    else:
        raise ValueError('grip texture coordinate span')
    return np.concatenate(done)

def relief(pts,norm,tri,face):
    """Split the STEP skin at square cells and both diagonals. Match a
    shallow 0.16 mm physical relief to the normal map's 1.1 mm pitch.
    Heights are visual estimates, not measurements for manufacturing."""
    uv,tangent,hand=grip_chart(pts,norm,tri,face)
    # Adjacent chart seams and apertures need to remain on the source skin.
    t=tri
    _,co=np.unique(np.c_[pts,uv].round(5),axis=0,return_inverse=True)
    edges=np.stack((np.roll(co[t],1,axis=1),np.roll(co[t],-1,axis=1)),axis=-1)
    _,idx,count=np.unique(np.sort(edges.reshape(-1,2),axis=1),axis=0,return_inverse=True,return_counts=True)
    border=count[idx].reshape(-1,3)==1
    cells=np.empty((len(t),10,6))
    # A triangle intersected with a square can have up to seven
    # vertices. Carry padded rows until the final fan triangulation.
    pad=np.minimum(np.arange(cells.shape[1]),2)
    cells[:,:,:2]=uv[t[:,pad]]*16
    cells[:,:,2:5]=np.eye(3)[pad]
    cells[:,:,-1]=np.arange(len(t))[:,None]
    for axis in ((1,0),(0,1),(1,1),(1,-1)):
        cells=_clip_cells(cells,axis)
    # Fan triangulation. Reject padding and zero-area fragments.
    k=np.arange(1,cells.shape[1]-1)
    distinct=np.linalg.norm(cells[:,k,2:5]-cells[:,k+1,2:5],axis=2)>1e-7
    row,b=np.where(distinct)
    tri=(row[:,None]*cells.shape[1]+np.stack((b*0,b+1,b+2),axis=1))
    used,tri=np.unique(tri.ravel(),return_inverse=True)
    v=cells.reshape(-1,6)[used]
    src=v[:,-1].round().astype(int)
    w=v[:,2:5]
    def mix(a):return (a[t[src]]*w[:,:,None]).sum(1)
    p=mix(pts)
    n=mix(norm)
    n/=np.maximum(1e-9,np.linalg.norm(n,axis=1,keepdims=True))
    grid=v[:,:2]
    height=.16*(1-2*abs(grid%1-.5).max(axis=1))
    # Let the embossing run out over the last fraction of a cell
    # instead of leaving vertical fins against a control aperture.
    corners=pts[t]
    edges3d=np.roll(corners,1,axis=1)-np.roll(corners,-1,axis=1)
    area=np.linalg.norm(np.cross(edges3d[:,0],edges3d[:,1]),axis=1)
    altitude=area[:,None]/np.maximum(1e-9,np.linalg.norm(edges3d,axis=2))
    height=np.minimum(height,np.where(border[src],w*altitude[src],1.).min(1))
    locked=np.zeros(len(pts),bool)
    locked[edges[border]]=True
    height[((w>1-1e-6)&locked[co[t[src]]]).any(1)]=0
    tg=mix(tangent)
    tg-=n*np.sum(n*tg,axis=1,keepdims=True)
    tg/=np.maximum(1e-9,np.linalg.norm(tg,axis=1,keepdims=True))
    sign=np.where(mix(hand[:,None]).ravel()>0,1.,-1.)
    _,take,rel=np.unique(np.c_[p,grid].round(4),axis=0,return_index=True,return_inverse=True)
    # Match heights on all shared edges after the boundary correction.
    h=height[take].copy()
    np.minimum.at(h,rel,height)
    p[take]+=h[:,None]*n[take]
    p,n,grid,tg,sign,tri=p[take],n[take],grid[take],tg[take],sign[take],rel[tri]
    tri=tri.reshape(-1,3)
    tri=tri[(tri!=np.roll(tri,1,axis=1)).all(1)].ravel()
    assert np.isfinite(tg).all() and np.allclose(np.linalg.norm(tg,axis=1),1)
    return p,n,grid/16,tg,sign,tri
