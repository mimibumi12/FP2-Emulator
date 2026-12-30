"""Check the exported Studio GLB without loading firmware or the STEP files."""
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/model'))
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
    # Rotating the front dial cannot pull the stationary lip around with it.
    assert min(positions(p)[:,:,1].min() for p in meshes['DIAL_TOP'])>31.19
    assert all(p['material']==2 for p in meshes['DIAL_TOP'])
    assert {p['material'] for p in meshes['MOUNT_PIN']}=={6,7,10}
    enamel=next(positions(p) for p in meshes['MOUNT_PIN'] if p['material']==10)
    assert np.allclose(np.ptp(enamel[:,:,:2],axis=(0,1)),1.22,atol=.005)
    for p in meshes['SHUTTER']:
        mat=doc['materials'][p['material']]
        assert mat['name']=='Gloss black shutter' and mat['pbrMetallicRoughness']['roughnessFactor']<.18
    for side in ('L','R'):
        plate='Strap lug '+side+' plate'
        ring,=meshes[plate]
        cap,=[p for p in meshes['Strap lug '+side] if p['material']!=2]
        def roughness(p):
            return doc['materials'][p['material']]['pbrMetallicRoughness']['roughnessFactor']
        steel=doc['materials'][ring['material']]['pbrMetallicRoughness']
        assert steel['metallicFactor']>.9 and roughness(ring)<.14
        assert roughness(cap)==.55
        # The coin recess ends on the flat land, before the chamfer.
        xyz=field(cap,'POSITION')/SCALE+CENTER
        x,y,z=([-41.3,0,-8.5] if side=='L' else [71.8,25,13.9])
        # Measure the round upper bearing, excluding the wider strap slot.
        plate_xyz=field(ring,'POSITION')/SCALE+CENTER
        bearing=plate_xyz[plate_xyz[:,1]>=y]
        outer_radius=np.hypot(bearing[:,1]-y,bearing[:,2]-z).max()
        head_radius=np.hypot(xyz[:,1]-y,xyz[:,2]-z).max()
        assert .91<head_radius/outer_radius<.94,(head_radius,outer_radius)
        assert .38<outer_radius-head_radius<.52
        assert np.allclose((xyz.min(0)+xyz.max(0))[1:]/2,[y,z],atol=.001)
        assert np.allclose(np.abs(plate_xyz[:,0]-x).max(),3.95,atol=.001)
        w=np.abs(xyz[:,0]-x)
        assert 11.0<y-plate_xyz[:,1].min()<11.3
        # Undo the slight angle of the slot relative to the chassis.
        u,v=(xyz[:,2]-z)*(-np.sign(x)),xyz[:,1]-y
        along,across=v*np.cos(.15)-u*np.sin(.15),v*np.sin(.15)+u*np.cos(.15)
        floor=(abs(across)<1.04)&(w>4.1)&(w<5.45)&(np.hypot(u,v)<5)
        assert 4.65<np.max(abs(along[floor]))<4.95
        assert .58<w.max()-w[floor].min()<.8
        assert np.all(w[(w>4.1)&(abs(across)<1.)&(abs(along)<4.7)]<5.46)
        tri=positions(cap)
        a,b,c=tri.transpose(1,0,2)
        assert np.all(np.sum(np.cross(b-a,c-a)*field(cap,'NORMAL')[triangles(cap)].mean(1)*np.sign(SCALE),1)>0)
        edges=np.stack([tri,np.roll(tri,-1,axis=1)],2).reshape(-1,6).round(5)
        assert sorted(map(tuple,edges))==sorted(map(tuple,np.roll(edges,3,axis=1)))
        axle=next(n for n in doc['nodes'] if n['name']==plate)['extras']['axle']
        assert np.allclose(axle,([x,y,z]-CENTER)*SCALE,atol=1e-8)
    for name in ('BATTERY_DOOR','BATTERY_LOCK','BottomThreads','USBContacts'):
        assert meshes[name]
    rubber={p['material'] for p in meshes['BasePad']+meshes['ConnectorBoots']}
    assert len(rubber)==1 and doc['materials'][next(iter(rubber))]['name']=='Moulded elastomer'
    assert {p['material'] for p in meshes['FOCUS']}==rubber
    assert {p['material'] for p in meshes['BATTERY_LOCK']}=={0}
    capsule=np.vstack([positions(p) for p in meshes['BATTERY_DOOR'] if p['material'] in rubber])
    assert np.allclose(np.ptp(capsule[:,:,[0,2]],axis=(0,1)),[18.48,9.975],atol=.01)
    assert {p['material'] for p in meshes['SideFasteners']}=={p['material'] for p in meshes['AuxiliaryLip']}
    for m in meshes.values():
        for p in m:
            assert triangles(p).max()<len(field(p,'POSITION'))
            assert all(np.isfinite(field(p,k)).all() for k in p['attributes'])
    print('Single hinge floor at all sample points. Both slide wells use the body grain.')


if __name__=='__main__':
    check(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'assets/model.glb')
