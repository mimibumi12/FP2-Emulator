"""Small hardware in millimetres. Local u,v span the head, w faces out."""
import numpy as np


class Head:
    def __init__(self):
        self.patches=[]

    def patch(self,points,faces,normal,light):
        points,faces=np.asarray(points),np.array(faces)
        n=np.broadcast_to(normal,points.shape)
        a,b,c=points[faces].transpose(1,0,2)
        winding=(np.cross(b-a,c-a)*n[faces].mean(1)).sum(1)
        assert np.all(abs(winding)>1e-10)
        faces[winding<0]=faces[winding<0,::-1]
        self.patches.append((points,n,faces,np.broadcast_to(light,points.shape)))

    def fan(self,edge,center,normal,light=1.):
        i=np.arange(len(edge))
        self.patch(np.vstack([edge,center]),np.c_[i,np.roll(i,-1),i*0+len(i)],normal,light)

    def strip(self,a,b,normal,light):
        i=np.arange(len(a)-1)
        j=i+len(a)
        self.patch(np.vstack([a,b]),np.vstack([np.c_[i,i+1,j],np.c_[j,i+1,j+1]]),normal,light)

    def cad(self,center):
        p,n,f,light=zip(*self.patches)
        offsets=np.cumsum([0]+list(map(len,p[:-1])))
        side=np.sign(center[0])
        def rotate(a):
            return np.vstack(a)[:,[2,1,0]]*[side,1,-side]
        return rotate(p)+center,rotate(n),np.vstack([t+k for t,k in zip(f,offsets)]),np.vstack(light)


def coin_head(center):
    """SH-11 fitted on the camera, scaled from the two side photographs."""
    head=Head()
    # Parallel slot walls, a shallow curved floor, a very small eased lip.
    # The cutter stops just before the circular chamfer on both ends.
    half,length=1.04,4.84
    rows,cols=81,13
    x,y=np.meshgrid(np.linspace(-half,half,cols),np.linspace(-length,length,rows))
    y*=1-.038*(abs(x)/half)**16/length
    z=4.82+23-np.sqrt(23**2-y*y)
    floor=np.c_[x.ravel(),y.ravel(),z.ravel()]
    normal=np.c_[x.ravel()*0,-y.ravel()/23,np.sqrt(1-(y.ravel()/23)**2)]
    grid=np.arange(x.size).reshape(x.shape)
    a=grid[:-1,:-1].ravel()
    c=a+cols
    head.patch(floor,np.vstack([np.c_[a,a+1,c],np.c_[c,a+1,c+1]]),normal,
               (.77+.08*(y/length)**2-.20*(abs(x)/half)**6).reshape(-1,1))
    loop=np.r_[grid[0,:-1],grid[:-1,-1],grid[-1,:0:-1],grid[:0:-1,0],0]
    edge=floor[loop]
    xy=edge[:,:2]
    radial=xy/np.linalg.norm(xy,axis=1,keepdims=True)
    up=np.array([0.,0.,1.])
    def at(p,height):
        return np.c_[p,np.full(len(p),height)]
    # A small radius on the wall/land junction catches a narrow highlight.
    tangent=np.roll(xy[:-1],-1,axis=0)-np.roll(xy[:-1],1,axis=0)
    tangent/=np.linalg.norm(tangent,axis=1,keepdims=True)
    inward=at(np.vstack([tangent,tangent[0]])[:,::-1]*[-1,1],0)
    wall=at(xy,5.45)
    lip=at(xy-.058*inward[:,:2],5.51)
    head.strip(edge,wall,np.tile(inward,(2,1)),.42)
    head.strip(wall,lip,np.tile((inward+up)/np.sqrt(2),(2,1)),.98)
    land=at(radial*5.075,5.51)
    head.strip(lip,land,up,1.)
    r=at(radial,0)
    shoulder=at(radial*5.45,5.16)
    head.strip(land,shoulder,np.tile((r+up)/np.sqrt(2),(2,1)),.96)
    base=at(radial*5.45,3.95)
    head.strip(shoulder,base,np.tile(r,(2,1)),.88)
    head.fan(base[:-1],[0,0,3.95],-up,.42)
    # The installed screw is clocked a few degrees off the camera's Y axis.
    co,si=np.cos(.15),np.sin(.15)
    rot=np.array([[co,si,0],[-si,co,0],[0,0,1]])
    head.patches=[(p@rot,n@rot,tri,light) for p,n,tri,light in head.patches]
    return head.cad(center)


def strap_plate(xyz,normal,center):
    # Close the gap between the two lobes. Warp continuously through the
    # waist and move the strap slot with the lower lobe, leaving its radii.
    x,y,z=(xyz-center).T
    def blend(d):
        t=np.clip((d-3.45)/3.94,0,1)
        return t*t*(3-2*t),6*t*(1-t)/3.94
    k,slope=blend(-y)
    taper=np.exp(-((y+4.92)/1.1)**2)
    scale=1-.054*taper+.012*k
    rate=.108*taper*(y+4.92)/1.1**2-.012*slope
    a,b,c=normal.T
    n=np.c_[a,(b-c*z*rate/scale)/(1-.57*slope),c/scale]
    n/=np.linalg.norm(n,axis=1,keepdims=True)
    return np.c_[x,y+.57*k,z*scale]+center,n


def cross_head(edge):
    # Keep the exact 52-vertex STEP boundary, replacing only its printed face.
    center=edge.mean(0)
    rim=(edge-center)[:,[2,1,0]]*[-np.sign(center[0]),1,np.sign(center[0])]
    head=Head()
    angle=.57
    def turn(xy,a):
        return xy@np.array([[np.cos(a),np.sin(a)],[-np.sin(a),np.cos(a)]])
    xy=np.vstack([turn(np.array([[.79,-.18],[.79,.18],[.18,.18]]),angle+i*np.pi/2) for i in range(4)])
    cut=np.c_[xy,np.zeros(len(xy))]
    foot=cut*[.72,.72,1]-[0,0,.29]
    idx=np.argsort(np.arctan2(rim[:,1],rim[:,0]))
    rim=rim[idx]
    match=(xy@rim[:,:2].T).argmax(1)
    for i,j in zip(range(len(cut)),np.roll(np.arange(len(cut)),-1)):
        a,b=match[i],match[j]
        run=rim[np.arange(a,b+1+(b<a)*len(rim))%len(rim)]
        k=np.arange(1,len(run)+1)
        head.patch(np.vstack([cut[i],run,cut[j]]),np.c_[k*0,k,k+1],[0,0,1],1.)
        n=np.cross(cut[j]-cut[i],foot[i]-cut[i])
        head.strip(cut[[i,j]],foot[[i,j]],n/np.linalg.norm(n),.23)
    head.fan(foot,[0,0,-.29],[0,0,1],.06)
    return head.cad(center)
