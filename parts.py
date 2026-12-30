"""Retain the textured FP2 body and assemble the two original CAD poses at 45 degrees."""
import tilt
import markings
from pathlib import Path
import json
import hashlib
import re
import struct
import numpy as np

ROOT = Path(__file__).resolve().parent
INPUT = ROOT/'output/FP2_GLB'
STEP = ROOT/'原厂资料/Sigma_FP2_ver1.STEP'
MESH = INPUT/'work/mesh.npz'
CENTER = np.array([15.25, .45, 1.355])
SCALE = np.array([-.001, .001, -.001])
BACK, TOP, FRONT = [0, 0, -1], [0, 1, 0], [0, 0, 1]
# Ranges are inclusive, in the order used by the saved STEP tessellation.
# Stroke/slide lengths are illustrative bounds, not calibrated measurements.
PARTS = {
    'MENU': ([(4795,4803)], [47.38,-16.75,21.35], BACK,.45),
    'QS': ([(4811,4819)], [47.38,16.65,21.35], BACK,.45),
    'AEL': ([(4827,4835)], [47.38,27.15,21.35], BACK,.45),
    'OK': ([(0,5),(5437,5441)], [54.65,-.05,22.305], BACK,.55),
    'DIAL_REAR': ([(6,159),(4847,5436)], [54.65,-.05,22], BACK,.38),
    'DIAL_TOP': ([(2159,3174),(3181,3352)], [48.9,35,-4.1], TOP,0),
    'SHUTTER': ([(3175,3180)], [48.9,35.9,-4.1], TOP,.67),
    'REC': ([(4324,4328)], [28.4,35,-6.8], TOP,.5),
    'POWER': ([(4346,4573)], [-29.2,35.7,-4], TOP,2.0),
    'MODE_SWITCH': ([(4592,4613)], [-8.3,35.3,-4], TOP,2.0),
    'PLAY': ([(863,872)], [-22.3,-29,18.1], BACK,.7),
    'DISPLAY': ([(884,893)], [-9.8,-29,18.1], BACK,.7),
    'COLOR': ([(905,914)], [9.8,-29,18.1], BACK,.7),
    'MODE': ([(926,935)], [22.3,-29,18.1], BACK,.7),
    'FOCUS': ([(4780,4788)], [65.9,25.05,23.15], BACK,.55),
    'LENS_RELEASE': ([(3443,3456)], [28.98,-25.19,-18.45], FRONT,.75),
}
# Stationary STEP faces only. Keep the moving REC cap, mount steel and
# fasteners on their original materials.
REC_WELL = [4320,4321,4322,4329,4330,4331]
REC_FLOOR = [4323]
MOUNT_COLLAR = [1649,1650,1652,1653,1654,3382,3463,3464,3465,3466,3467,
                3967,3968,3969,3971]
# End returns of the stationary front dial trim (same finish as face 2119).
DIAL_RETURNS = [3365,3369]
# Fixed rim, chamfer and inner wall of the two slide switches.
SWITCH_RIMS = [*range(4332,4340),*range(4574,4587),*range(4614,4620)]

def coat_ring(xyz,normals,record):
    """Unroll the cylindrical walls and fillets without stretching the grain."""
    x,y,z=(xyz/SCALE+CENTER).T
    if record:
        a,b,height,turns=x-28.4,z+6.8,y,2
        tangent=np.stack([-b,np.zeros_like(a),a],axis=1)
    else:
        a,b,height,turns=x,y,z,13
        tangent=np.stack([-b,a,np.zeros_like(a)],axis=1)
    # Integer repeats at approximately 16 mm per tile. Split only vertices
    # shared by triangles on opposite sides of the angular seam.
    angle=np.arctan2(b,a)/(2*np.pi)
    tangent*=np.sign(SCALE)
    tangent-=normals*np.sum(normals*tangent,axis=1)[:,None]
    tangent/=np.linalg.norm(tangent,axis=1)[:,None]
    return angle*turns,(np.hypot(a,b)+height)/16,turns,np.c_[tangent,np.ones(len(a))]
def read_glb(blob):
    sig, version, size, length, kind = struct.unpack_from('<4sIII4s',blob)
    assert sig==b'glTF' and version==2 and size==len(blob) and kind==b'JSON'
    return json.loads(blob[20:20+length]),blob[28+length:]

def attr(g,b,k):
    a=g['accessors'][k]
    v=g['bufferViews'][a['bufferView']]
    assert 'byteStride' not in v
    dt={5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']]
    n={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]
    return np.frombuffer(b,dtype=dt,offset=v.get('byteOffset',0)+a.get('byteOffset',0),count=n*a['count']).reshape(-1,n)

def key(coords):
    return np.ascontiguousarray(coords,dtype='<f4').reshape(-1,9).view('V36').ravel()

def sockets(mesh):
    """Line stationary pockets revealed by translating the original STEP caps."""
    v,t,i=(mesh[k] for k in 'vti')
    positions=[];normals=[];faces=[]
    base=0
    for name,(spans,center,axis,stroke) in PARTS.items():
        if name in ('POWER','MODE_SWITCH'):continue  # separate slide wells
        # Include the centre in a dial's envelope to get just its outer
        # rim. The independently moving centre receives its own pocket.
        inner={'DIAL_REAR':'OK','DIAL_TOP':'SHUTTER'}.get(name)
        if inner:spans=spans+PARTS[inner][0]
        selected=t[tilt.in_ranges(i,spans)]
        indices,tri=np.unique(selected,return_inverse=True)
        verts,remap=np.unique(v[indices].round(6),axis=0,return_inverse=True)
        tri=remap[tri].reshape(-1,3)
        edges=np.vstack([tri[:,[a,b]] for a,b in ((0,1),(1,2),(2,0))])
        pairs,count=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True)
        boundary=pairs[(count==1)&(pairs[:,0]!=pairs[:,1])]
        normal=np.array(axis)*np.sign(SCALE)
        u=np.array([1.,0.,0.]);w=np.cross(normal,u)
        ids=np.unique(boundary)
        delta=verts[ids]-center
        order=ids[np.argsort(np.arctan2(delta@w,delta@u))]
        sides=np.sort(np.column_stack((order,np.roll(order,-1))),axis=1)
        assert set(map(tuple,sides))==set(map(tuple,boundary)), name
        rim=verts[order]
        # Follow the curved opening, then extend it below the deepest
        # stroke, allowing extra room for the rear dial's rocking motion.
        depth=(rim-center)@normal
        floor=rim-np.outer(depth-depth.min()+stroke+1,normal)
        inward=np.cross(normal,np.roll(floor,-1,axis=0)-np.roll(floor,1,axis=0))
        inward/=np.linalg.norm(inward,axis=1,keepdims=True)
        n=len(rim)
        positions.extend([rim,floor,floor,floor.mean(axis=0,keepdims=True)])
        normals.extend([inward,inward,np.tile(normal,(n+1,1))])
        a=base+np.arange(n);b=np.roll(a,-1)
        faces.extend([np.column_stack((a,b,a+n)),np.column_stack((b,b+n,a+n)),
                      np.column_stack((a+2*n,b+2*n,np.full(n,base+3*n)))])
        base+=3*n+1
    return np.vstack(positions),np.vstack(normals),np.vstack(faces)

def main():
    blob=(INPUT/'Sigma_FP2.glb').read_bytes()
    step=STEP.read_bytes()
    assert hashlib.sha256(blob).hexdigest()=='900075ee27b6c1d8ac01bb942a3ac99653d16e5e5764ba231bb30150b719e80d'
    assert hashlib.sha256(step).hexdigest()=='54f3b24ebd35ee183144e3b93e127b4c8724cb26b32ac3f3efa509470a2126bb'
    assert STEP.name in (INPUT/'work/mesh.py').read_text()
    g,b=read_glb(blob)
    m=np.load(MESH)
    ids=m['i']
    assert ids.max()+1==step.count(b'ADVANCED_FACE')==5442
    # Verify each topological vertex from the STEP file independently.
    # The OCC import reorders faces, so STEP entity IDs are not face numbers.
    points=dict(re.findall(rb"#(\d+)\s*=\s*CARTESIAN_POINT\s*\(\s*'[^']*',\s*\(\s*([^)]+)\)",step))
    vertices=re.findall(rb"#\d+\s*=\s*VERTEX_POINT\s*\(\s*'[^']*',\s*#(\d+)",step)
    assert len(vertices)==7288
    cloud=set(map(tuple,m['v'].round(4)))
    assert all(tuple(np.fromstring(points[v].decode(),sep=',').round(4)) in cloud for v in vertices)
    original=key(((m['v']-CENTER)*SCALE)[m['t']])
    primitives=g['meshes'][0]['primitives']
    def triangles(prim):
        return attr(g,b,prim['indices']).reshape(-1,3)
    current=np.concatenate([key(attr(g,b,p['attributes']['POSITION'])[triangles(p)]) for p in primitives])
    # Match complete oriented triangles, not bounding boxes. Preserve every
    # byte of the exported vertex data (normals, UVs and tangents included).
    ix=original.argsort(kind='stable')
    jx=current.argsort(kind='stable')
    assert np.array_equal(original[ix],current[jx])
    face_id=np.empty_like(ids);face_id[jx]=ids[ix]
    lookup=np.zeros(5442,dtype=np.uint8)
    groups=[[] for _ in range(len(PARTS)+1)]
    for k,(name,(ranges,*_)) in enumerate(PARTS.items(),1):
        for lo,hi in ranges:
            assert not lookup[lo:hi+1].any()
            lookup[lo:hi+1]=k
    # Replace only the closed panel, well and rear vents, preserving the
    # original closed connector covers and unrelated body controls.
    lookup[tilt.in_ranges(np.arange(len(lookup)),tilt.OLD)]=255
    # The source union omits the floor under each closed switch.
    # Replace the cut-out floor faces, keeping the original vertical walls.
    lookup[4340:4346]=255
    lookup[4587:4592]=255
    data=bytearray()
    doc={k:v for k,v in g.items() if k not in ('accessors','bufferViews','buffers','meshes','nodes','images')}
    doc.update(accessors=[],bufferViews=[],meshes=[],nodes=[dict(name='SIGMA FP2',children=[])],images=[])
    def add(section,value):
        items=doc[section];items.append(value);return len(items)-1
    def view(raw,**extra):
        record=dict(buffer=0,byteOffset=len(data),byteLength=len(raw),**extra)
        data.extend(raw);data.extend(bytes(-len(data)%4))
        return add('bufferViews',record)
    for im in g['images']:
        src=g['bufferViews'][im['bufferView']]
        start=src['byteOffset']
        add('images',{**im,'bufferView':view(b[start:start+src['byteLength']])})
    def write_attr(buf,index=False,pos=False):
        arr=np.ascontiguousarray(buf)
        if index:arr=arr.astype('<u2' if arr.max()<65535 else '<u4')
        a=dict(bufferView=view(arr.tobytes(),target=34963 if index else 34962),
               componentType=(5123 if arr.itemsize==2 else 5125) if index else 5126,
               type='SCALAR' if index else 'VEC'+str(arr.shape[1]),count=len(arr))
        if pos:a.update(min=arr.min(0).tolist(),max=arr.max(0).tolist())
        return add('accessors',a)
    print_image=add('images',dict(name='FP2 control legends',mimeType='image/png',
                                  bufferView=view(markings.OUT.read_bytes())))
    print_tex=add('textures',dict(source=print_image))
    shell=15  # replace the original panels material after remapping every face
    doc['materials'][shell]=dict(name='Printed graphite',normalTexture=dict(index=0,texCoord=1),
        pbrMetallicRoughness=dict(baseColorTexture=dict(index=print_tex),roughnessFactor=.56,metallicFactor=.18))
    caps=add('materials',dict(name='Printed keys',pbrMetallicRoughness=dict(
        baseColorTexture=dict(index=print_tex),roughnessFactor=.36,metallicFactor=.12)))

    def split(p,labels,tris=None):
        if tris is None:tris=triangles(p)
        for group in np.unique(labels):
            if group==255: continue
            sel=tris[labels==group].ravel()
            used,index=np.unique(sel,return_inverse=True)
            assert np.array_equal(used[index],sel)
            attrs=p['attributes']
            material=p['material']
            if group==list(PARTS).index('DIAL_TOP')+1 and material==0:
                # All knurled faces belong to the same anodised ring.
                material=2
                attrs={k:attrs[k] for k in ('POSITION','NORMAL')}
            fields={name:write_attr(attr(g,b,k)[used],pos=name=='POSITION') for name,k in attrs.items()}
            if material==shell:
                # Keep lettering on UV0. Match the existing powder coat's
                # 16 mm repeat on UV1 across the top and printed rear faces.
                xyz=attr(g,b,p['attributes']['POSITION'])[used]
                cad=xyz/SCALE+CENTER
                nn=attr(g,b,p['attributes']['NORMAL'])[used]
                top=cad[:,1]>33
                coords=np.column_stack([cad[:,0],-np.where(top,cad[:,2],cad[:,1])])
                side=cad[:,0]<-41
                coords[side,0]=cad[side,2]
                fields['TEXCOORD_1']=write_attr((coords/16).astype('<f4'))
                tangent=nn*nn[:,0,None]-np.array([1.,0,0])
                tangent[side]=[0,0,-1]
                tangent/=np.linalg.norm(tangent,axis=1)[:,None]
                fields['TANGENT']=write_attr(np.column_stack([tangent,np.where(top,1.,-1.)]).astype('<f4'))
            if group==list(PARTS).index('MODE_SWITCH')+1 and material==10:
                material=4
            groups[group].append(dict(material=material,attributes=fields,indices=write_attr(index,True)))
    def switch_coat(xyz,normal,tri):
        # Same CAD-space UVs as the printed top. Project vertical walls
        # separately so the 16 mm grain doesn't smear down the sides.
        axis=np.abs(normal[tri].mean(axis=1)).argmax(axis=1)
        packed,index=np.unique(tri+axis[:,None]*len(xyz),return_inverse=True)
        axis,source=np.divmod(packed,len(xyz))
        xyz,normal=xyz[source],normal[source]
        u=np.array([[0,0,-1],[-1,0,0],[-1,0,0]])[axis]
        v=np.array([[0,-1,0],[0,0,1],[0,-1,0]])[axis]
        coords=xyz/SCALE+CENTER
        uv=np.column_stack([(coords*d*np.sign(SCALE)).sum(1) for d in (u,v)])/16
        tangent=u-normal*(u*normal).sum(1)[:,None]
        tangent/=np.linalg.norm(tangent,axis=1,keepdims=True)
        sign=np.sign((np.cross(normal,tangent)*v).sum(1))
        assert np.all(np.abs(sign)==1)
        fields=dict(POSITION=write_attr(xyz,pos=True),NORMAL=write_attr(normal),
                    TEXCOORD_0=write_attr(uv.astype('<f4')),
                    TANGENT=write_attr(np.column_stack([tangent,sign]).astype('<f4')))
        return dict(material=0,attributes=fields,indices=write_attr(index.ravel(),True))

    cursor=0
    for p in primitives:
        count=len(triangles(p))
        ids_here=face_id[cursor:cursor+count]
        for record,faces in ((True,REC_WELL),(True,REC_FLOOR),(False,MOUNT_COLLAR)):
            mask=np.isin(ids_here,faces)
            if not mask.any():continue
            assert p['material'] in (0,2,3)
            assert not lookup[ids_here[mask]].any()
            tri=triangles(p)[mask]
            used,index=np.unique(tri.ravel(),return_inverse=True)
            xyz,normal=[attr(g,b,p['attributes'][field])[used] for field in ('POSITION','NORMAL')]
            if faces is REC_FLOOR:
                # Match the flat top panel exactly, without radial stretching.
                j=np.arange(len(used))
                uv=(xyz/SCALE+CENTER)[:,[0,2]]/[16,-16]
                tangent=np.tile([-1,0,0,1],(len(used),1))
            else:
                u,v,turns,tangent=coat_ring(xyz,normal,record)
                a=u[index].reshape(-1,3)
                seam=(np.ptp(a,axis=1)[:,None]>turns/2)&(a<0)
                packed,index=np.unique(index+len(used)*seam.ravel(),return_inverse=True)
                j=packed%len(used)
                uv=np.c_[u[j]+turns*(packed//len(used)),v[j]]
            fields=dict(POSITION=write_attr(xyz[j],pos=True),NORMAL=write_attr(normal[j]),
                        TEXCOORD_0=write_attr(uv.astype('<f4')),TANGENT=write_attr(tangent[j].astype('<f4')))
            groups[0].append(dict(material=0,attributes=fields,indices=write_attr(index,True)))
        rims=np.isin(ids_here,SWITCH_RIMS)
        if rims.any():
            assert p['material']==2 and not lookup[ids_here[rims]].any()
            xyz,normal=[attr(g,b,p['attributes'][k]) for k in ('POSITION','NORMAL')]
            groups[0].append(switch_coat(xyz,normal,triangles(p)[rims]))
        trim=np.isin(ids_here,DIAL_RETURNS)
        if trim.any():
            assert p['material']==0 and not lookup[ids_here[trim]].any()
            attrs={name:p['attributes'][name] for name in ('POSITION','NORMAL')}
            split(dict(p,material=2,attributes=attrs),lookup[ids_here[trim]],triangles(p)[trim])
        mask=rims|trim|np.isin(ids_here,REC_WELL+REC_FLOOR+MOUNT_COLLAR)
        if mask.any():
            split(p,lookup[ids_here[~mask]],triangles(p)[~mask])
            cursor+=count
            continue
        if p['material'] in (14,15):
            materials=np.full(count,p['material'])
            materials[np.isin(ids_here,[4283,1655,838,4770,4761,4019])]=shell
            materials[np.isin(ids_here,[4800,4801,4816,4817,4832,4833,867,888,909,930])]=caps
            for mt in np.unique(materials):
                mask=materials==mt
                split(dict(p,material=int(mt)),lookup[ids_here[mask]],triangles(p)[mask])
        else:
            split(p,lookup[ids_here])
        cursor+=count
    def node(name,prims,**kw):
        assert prims
        mesh=add('meshes',dict(name=name,primitives=prims))
        doc['nodes'][0]['children'].append(add('nodes',dict(name=name,mesh=mesh,**kw)))
    pts,norm,tri=sockets(m)
    fields={'POSITION':write_attr(((pts-CENTER)*SCALE).astype('<f4'),pos=True),
            'NORMAL':write_attr((norm*np.sign(SCALE)).astype('<f4'))}
    groups[0].append(dict(material=3,attributes=fields,indices=write_attr(tri.ravel(),True)))
    node('FP2 Body',groups[0])
    for k,(name,(ranges,center,axis,travel)) in enumerate(PARTS.items(),1):
        extras=dict(pivot=((center-CENTER)*SCALE).round(9).tolist(),axis=axis,travel=travel/1000)
        if name=='POWER':extras.update(slideAxis=[0,0,-1])
        if name=='MODE_SWITCH':extras.update(slideAxis=[1,0,0])
        node(name,groups[k],extras=extras)
        print(name,extras['pivot'],len(groups[k]))
    for lug in g['meshes'][1:]:
        groups.append([])
        for p in lug['primitives']:
            split(p,np.full(len(triangles(p)),len(groups)-1,dtype=int))
        node(lug['name'],groups[-1])
    for name,mat,pts,norm,tri,uv,pivot,axis in tilt.rear():
        if name=='LCD frame':
            pts,norm,tri,uv,tangent=tilt.frame_grain(pts,norm,tri,np.sign(SCALE))
        fields={'POSITION':write_attr(((pts-CENTER)*SCALE).astype('<f4'),pos=True),
                'NORMAL':write_attr((norm*np.sign(SCALE)).astype('<f4'))}
        if name=='LCD frame':fields['TANGENT']=write_attr(tangent.astype('<f4'))
        if uv is not None:fields['TEXCOORD_0']=write_attr(uv.astype('<f4'))
        opts={}
        if name=='LCD':
            opts['extras']=dict(pivot=((pivot-CENTER)*SCALE).tolist(),axis=(axis*np.sign(SCALE)).tolist(),travel=0,tilt=45,
                hinge=((tilt.BASE-CENTER)*SCALE).tolist(),link=((tilt.PIN0-tilt.BASE)*SCALE).tolist(),linkSweep=30)
        node(name,[dict(material=mat,attributes=fields,indices=write_attr(tri.ravel(),True))],**opts)

    def inlay(name,mat,edge):
        center=(edge.min(0)+edge.max(0))/2
        dx,_,dz=(edge-center).T
        pts=np.vstack([center,edge[np.argsort(np.arctan2(-dz,dx))]])
        xyz=((pts-CENTER)*SCALE).astype('<f4')
        normal=np.tile([0,1,0],(len(pts),1)).astype('<f4')
        index=np.arange(1,len(pts))
        tri=np.stack([np.zeros_like(index),index,np.roll(index,-1)],axis=1)
        if mat==0:
            node(name,[switch_coat(xyz,normal,tri)])
        else:
            fields=dict(POSITION=write_attr(xyz,pos=True),NORMAL=write_attr(normal))
            node(name,[dict(material=mat,attributes=fields,indices=write_attr(tri.ravel(),True))])

    # Share the full lower contour of each CAD wall, including both arcs.
    verts,tris=m['v'],m['t']
    for name,faces in [('Power well',[4334,4335,4336,4337,4574]),
                       ('Mode well',[4583,4584,4585,4616])]:
        edge=verts[np.unique(tris[np.isin(ids,faces)])]
        edge=np.unique(edge[np.isclose(edge[:,1],32.85)].round(7),axis=0)
        assert len(edge)==54
        inlay(name,0,edge)
    # Markings stay on the floor when the caps slide over them.
    angle=np.arange(96)*2*np.pi/96
    for name,mat,x,z in [('CINE indicator',10,-8.3,-4),('Power indicator',9,-29.2,2.8)]:
        inlay(name,mat,np.stack([x+4*np.cos(angle),np.full_like(angle,32.87),z-4*np.sin(angle)],axis=1))
    doc['buffers']=[dict(byteLength=len(data))]
    j=json.dumps(doc,separators=(',',':')).encode()
    j+=b' '*(-len(j)%4)
    result=struct.pack('<4sIII4s',b'glTF',2,28+len(j)+len(data),len(j),b'JSON')+j+struct.pack('<I4s',len(data),b'BIN\0')+data
    assert sum('pivot' in n.get('extras',{}) for n in doc['nodes'])==17
    target=ROOT/'model.glb'
    if not target.exists() or target.read_bytes()!=result:
        target.write_bytes(result)
    print('STEP triangles matched byte for byte:',len(ids))
if __name__=='__main__':
    main()
