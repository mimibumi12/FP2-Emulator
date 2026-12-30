"""Check the exported Studio GLB without loading firmware or the STEP files."""
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from parts import ROOT, read_glb, attr, SCALE, CENTER


def check(path):
    doc,data=read_glb(path.read_bytes())
    meshes={m['name']:m['primitives'] for m in doc['meshes']}
    def field(p,name):
        return attr(doc,data,p['attributes'][name])
    def triangles(p):
        return attr(doc,data,p['indices']).reshape(-1,3)
    def positions(p):
        return field(p,'POSITION')[triangles(p)]/SCALE+CENTER

    # Count intersections *at the recess floor*, ignoring the moving screen.
    # The two STEP poses used different triangulations for the same plane.
    hits=np.zeros(24,dtype=int)
    xy=np.column_stack([np.linspace(-13.91,25.13,len(hits)),np.full(len(hits),-21.63)])
    for p in meshes['FP2 Body']+meshes['LCD well']:
        xyz=positions(p)
        plane=xyz[np.all(abs(xyz[:,:,2]-14.5)<1e-4,axis=1),:,:2]
        if not len(plane):continue
        edges=np.roll(plane,-1,axis=1)-plane
        d=xy[:,None,None,:]-plane
        cross=edges[:,:,0]*d[:,:,:,1]-edges[:,:,1]*d[:,:,:,0]
        hits+=np.all(cross>0,axis=2).sum(1)
    assert np.all(hits==1),hits

    # Both moulded recesses should carry the same normal map as the top.
    rims=0
    for p in meshes['FP2 Body']+meshes['Power well']+meshes['Mode well']:
        xyz=positions(p)
        lo,hi=xyz.min(1),xyz.max(1)
        within=((lo>[-35,32.84,-9.8])&(hi<[-2.5,35.01,8.6])).all(1)
        if not within.any():continue
        mat=doc['materials'][p['material']]
        if mat['name']=='Printed graphite':continue
        assert mat['name']=='Graphite | fine grain',mat['name']
        assert np.isfinite(field(p,'TANGENT')).all()
        uv=field(p,'TEXCOORD_0')[triangles(p)[within]]
        a,b,c=uv.transpose(1,0,2)
        assert np.all(abs(np.linalg.det(np.stack([b-a,c-a],axis=1)))>1e-12)
        rims+=len(uv)
    assert rims==2056+2*54,rims
    print('Single hinge floor at all sample points. Both slide wells use the body grain.')


if __name__=='__main__':
    check(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'model.glb')
