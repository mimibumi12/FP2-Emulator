"""Rear subassembly from Sigma's LCD-open CAD. Millimetres in the CAD frame."""
from pathlib import Path
import hashlib
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
STEP = ROOT/'.local/原厂资料/Sigma_FP2_LCD90degree_without_cover_ver1.STEP'
DIGEST = '789c6a99ce92c25386f1f25989e499eedab9179b5bda5a683f80ff60ff45433a'
CACHE = ROOT/'assets/FP2_GLB/work/rear90.npz'
# SolidWorks has united the shells. Traverse the original OCC face order.
# The open well (6011) already covers the closed floor (4742, 4750)
# at Z=14.5 mm. Keep its matching hinge returns only once as well.
OLD = [(311,653),(667,829),(1098,1100),(1124,1154),(1156,1156),
       (1159,1164),(1192,1362),(4742,4742),(4750,4751)]
NEW = [(325,1303),(5969,6000),(6011,7641)]
ARM = [(6091,6118),(6615,6615),(6629,6674),(6677,6681),
       (6726,6738),(7246,7255),(7257,7257),(7260,7340),(7352,7375),
       (7383,7403),(7405,7414),(7513,7536)]
PANEL = [(6119,6614),(6616,6628),(6675,6676),(6682,6725),
         (6739,7245),(7256,7256),(7258,7259)]
GLASS = 6874

def in_ranges(ids, spans):
    return np.logical_or.reduce([(ids>=a)&(ids<=b) for a,b in spans])

def rx(degrees):
    rad=np.deg2rad(degrees)
    c,s=np.cos(rad),np.sin(rad)
    return np.array([[1.,0,0],[0,c,-s],[0,s,c]])

# The upper pin is concentric with the 1, 1.35, 1.6, 2.4 and 2.6 mm
# cylindrical faces on the two sides of the display. The link sweeps 30 deg
# between the two supplied positions. Interpolate the link separately.
BASE=np.array([0.,-18.5,13.45])
PIN0=np.array([0.,26.2,16.25])
def pin(angle): return BASE+rx(angle)@(PIN0-BASE)
def screen(v): return (v-pin(30))@rx(45).T+pin(15)
def cache(mesh):
    assert hashlib.sha256(STEP.read_bytes()).hexdigest()==DIGEST
    v,n,t,i=(mesh[k] for k in 'vnti')
    assert i.max()==8342
    keep=in_ranges(i,NEW)
    ids,tri=np.unique(t[keep],return_inverse=True)
    np.savez_compressed(CACHE,v=v[ids],n=n[ids],t=tri.reshape(-1,3),i=i[keep],step=DIGEST)

def frame_grain(pts,norm,tri,sign):
    """Project the 16 mm body powder coat in the LCD's own coordinate frame."""
    # Recreate the flat CAD pose for UVs. Split only where the broad
    # surfaces meet the sidewalls so the grain also covers narrow edges.
    basis=rx(45)
    major=np.abs((norm@basis.T)[tri].mean(axis=1)).argmax(axis=1)
    key,idx=np.unique(tri+major[:,None]*len(pts),return_inverse=True)
    axis,source=np.divmod(key,len(pts))
    pts,norm=pts[source],norm[source]
    u=basis[[2,0,0]][axis]
    v=-basis[[1,2,1]][axis]
    coords=pts-pin(15)
    uv=np.column_stack(((coords*u).sum(1),(coords*v).sum(1)))/16
    tangent=u-norm*(u*norm).sum(1)[:,None]
    tangent/=np.linalg.norm(tangent,axis=1,keepdims=True)
    handed=np.where((np.cross(norm,tangent)*v).sum(1)<0,-1.,1.)
    return pts,norm,idx.reshape(-1,3),uv,np.column_stack([tangent*sign,handed])

def rear():
    d=np.load(CACHE)
    assert d['step']==DIGEST and hashlib.sha256(STEP.read_bytes()).hexdigest()==DIGEST
    v,n,t,i=(d[k] for k in 'vnti')
    glass=v[t[i==GLASS].ravel()]
    low,high=glass.min(0),glass.max(0)
    assert np.allclose(high-low,[74.96,0,56.6],atol=1e-5)
    assert np.allclose(pin(30)[1:],[low[1]-4,low[2]+7.15],atol=1e-5)
    pivot=screen((low+high)/2+[0,0,-2.1])
    axis=rx(45)@np.array([0,1.,0])
    uv=(v[:,[0,2]]-low[[0,2]])/[74.96,56.6]
    display=in_ranges(i,PANEL);arm=in_ranges(i,ARM)
    assert not np.any(display&arm)
    # The narrow display flex meets both hinges. Blend only the cable ends,
    # keeping the housing and the metal linkage rigid.
    masks=[('LCD well',~(display|arm),2),('LCD support',arm,2),
           ('LCD frame',display&(i!=GLASS),0),('LCD',i==GLASS,12)]
    for name,mask,mat in masks:
        indices,tri=np.unique(t[mask],return_inverse=True)
        pts,nor=v[indices].copy(),n[indices].copy()
        if name=='LCD support':
            src=pts.copy()
            pts=(pts-BASE)@rx(-15).T+BASE
            nor=nor@rx(-15).T
            wire=np.unique(t[(i>=6726)&(i<=6738)])
            mix=(np.clip((src[:,1]-10)/8,0,1)*np.isin(indices,wire))[:,None]
            pts=pts*(1-mix)+screen(src)*mix
            nor=nor*(1-mix)+(n[indices]@rx(45).T)*mix
        elif name in ('LCD frame','LCD'):
            pts,nor=screen(pts),nor@rx(45).T
        # At trimmed poles OCCT can return a zero differential. Reconstruct
        # only the affected normals from the incident, oriented triangles.
        lengths=np.linalg.norm(nor,axis=1)
        bad=lengths<1e-12
        if bad.any():
            corners=tri.reshape(-1,3)
            u,w,h=pts[corners].transpose(1,0,2)
            fn=np.cross(w-u,h-u)
            nor[bad]=0
            for j in range(3):
                hits=corners[:,j]
                np.add.at(nor,hits,fn*bad[hits,None])
            nor[np.linalg.norm(nor,axis=1)<1e-16]=[0,0,1]
        nor/=np.linalg.norm(nor,axis=1,keepdims=True)
        yield name,mat,pts,nor,tri.reshape(-1,3),uv[indices] if mat==12 else None,pivot,axis

if __name__=='__main__':
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    from OCP.BRepGProp import BRepGProp_Face
    from OCP.gp import gp_Pnt,gp_Vec
    reader=STEPControl_Reader()
    reader.ReadFile(str(STEP))
    reader.TransferRoots()
    shape=reader.OneShape()
    BRepMesh_IncrementalMesh(shape,.03,False,.245,True)
    exp=TopExp_Explorer(shape,TopAbs_FACE)
    v,n,t,i=[],[],[],[]
    index=-1
    while exp.More():
        index+=1
        face=TopoDS.Face_s(exp.Current());exp.Next()
        loc=TopLoc_Location()
        tri=BRep_Tool.Triangulation_s(face,loc)
        if not tri:continue
        ni=len(v)
        g=BRepGProp_Face(face)
        point,normal=gp_Pnt(),gp_Vec()
        for j in range(1,tri.NbNodes()+1):
            v.append(tri.Node(j).Transformed(loc.Transformation()).Coord())
            g.Normal(*tri.UVNode(j).Coord(),point,normal)
            n.append(normal.Coord())
        faces=np.array([tri.Triangle(j+1).Get() for j in range(tri.NbTriangles())])+ni-1
        if face.Orientation()==TopAbs_REVERSED: faces=faces[:,::-1]
        t.extend(faces);i.extend([index]*len(faces))
    cache(dict(v=np.array(v),n=np.array(n),t=np.array(t),i=np.array(i)))
