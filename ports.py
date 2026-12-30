"""Stationary FP2 base pad, tripod inserts and USB-C contacts, in STEP mm."""
import numpy as np

# The CAD includes the openings, ribs, moulded symbols and shell returns.
# Keep the original bodies. Only the plain bore walls lack threads, and
# the hollow USB shells omit their centre tongues.
def prepare(lookup, groups):
    slots = {}

    def assign(name, faces):
        ids = list(faces)
        assert not lookup[ids].any(), name
        if name not in slots:
            slots[name] = len(groups)
            groups.append([])
        lookup[ids] = slots[name]

    # Pick out the elastomer, leaving the surrounding aluminium casing,
    # retaining posts and the two metal inserts independent.
    assign('BasePad', [*range(1878,1909), *range(1917,1963), *range(1976,1999),
                       2007,2008,*range(2020,2105)])
    assign('PadStops', [*range(1909,1917), *range(1999,2007)])
    # The recessed HDMI / charging symbols are moulded, not painted ink.
    assign('ConnectorBoots', [1745,1753,1754,1755,1760,*range(1762,1868),
                              *range(4158,4161),*range(4164,4198),4199,4200])
    assign('SideFasteners', [*range(1661,1670),1671,*range(3997,4007),*range(4710,4720)])
    lookup[[1666,4002,4715]]=255  # new recessed heads share the bore finish
    assign('TripodCollar', [2009,2010,2011,2018,2019])
    assign('TripodLip', [2013,2017])
    assign('AuxiliaryLip', [*range(1963,1968),1974,1975])
    assign('BoreShadow', [1969,1970,1971,1972,2015])
    lookup[[1968,1973,2012,2014,2016]] = 255  # replaced below, exact STEP rims
    # The sockets are identical 16 mm apart. The actual metal starts
    # inside the lacquered chassis, not at the cosmetic opening.
    for start in (4020,4079):
        mouth = (2,3,4,6,7,9,42,46,50,51)
        interior = (10,11,12,13,14,15,16,17,18,19,29,30,31,32,33,34,35,36,37,38,39,40,43,47)
        assign('USBShield', [start+j for j in mouth])
        assign('USBLining', [start+j for j in interior])
        assign('BoreShadow', range(start+20,start+29))
    return slots


def _surface(points,normal,light):
    # Close each row circumferentially, preserving the STEP seam direction.
    rows,steps,_=points.shape
    a=np.arange(rows*steps).reshape(rows,steps)[:-1].ravel()
    b=a+1-steps*((a+1)%steps==0)
    faces=np.vstack((np.c_[a,b,a+steps],np.c_[b,b+steps,a+steps]))
    return points.reshape(-1,3),normal.reshape(-1,3),faces,np.repeat(light.reshape(-1,1),3,axis=1)


def _tripod_rim():
    # Rounded steel flange and recessed lead-in matching the two 52-sided
    # STEP loops of face 2012. Interior rings double the angular resolution.
    profile=np.array([(4,-34.2),(3.975,-34.24),(3.96,-34.46),(3.925,-34.54),
                      (3.88,-34.575),(3.83,-34.585),(3.65,-34.585),
                      (3.59,-34.57),(3.53,-34.53),(3.23,-34.27),
                      (3.17,-34.23),(3.12,-34.215),(3.05,-34.20),(2.8,-34.20)])
    r,y=profile.T
    theta=np.arange(104)*np.pi/52
    radial=np.c_[np.cos(theta),np.zeros(104),np.sin(theta)]
    points=radial[None,:,:]*r[:,None,None]
    points[:,:,1]=y[:,None]
    points[:,:,2]-=6.5
    for end in (points[0],points[-1]):
        end[1::2]=(end[::2]+np.roll(end[::2],-1,axis=0))*.5
    dr,dy=np.gradient(profile,axis=0).T
    normal=-radial[None,:,:]*dy[:,None,None]
    normal[:,:,1]=dr[:,None]
    normal/=np.linalg.norm(normal,axis=2,keepdims=True)
    light=np.broadcast_to(np.interp(r,[2.8,3.1,3.7,3.9,4],[.54,.68,1,.98,.29])[:,None],points.shape[:2])
    return _surface(points,normal,light)


def _thread(x, z, mouth, depth, radius, pitch, height):
    """One continuous helix, with a lead-in at both original circular ends."""
    # As on the STEP mesh, the rim is split into 52 equal arcs. Positive
    # depth goes into the body. The lead is right handed seen from below.
    steps = 52
    angle = np.arange(steps)[None,:] / steps
    d = np.linspace(0,depth,round(28*depth/pitch)+1)[:,None]
    flank = np.abs((d/pitch + angle) % 1 - .5)
    flank = np.clip((flank-.065)*2.45,0,1)
    lead = np.clip(np.minimum(d,depth-d)/(.6*pitch),0,1)
    r = radius+height*flank*lead
    theta = angle*(2*np.pi)
    points = np.stack((x+r*np.cos(theta), np.broadcast_to(mouth+d,r.shape), z+r*np.sin(theta)),2)
    tangent = np.roll(points,-1,axis=1)-np.roll(points,1,axis=1)
    normal = np.cross(tangent,np.gradient(points,axis=0))
    normal /= np.linalg.norm(normal,axis=2,keepdims=True)
    # Analytic cavity falloff deepens the roots without darkening the lip.
    light = (.92-.66*d/depth)*(1-.69*flank*lead)
    return _surface(points,normal,light)


def _tongues():
    """Rounded two-sided carriers, exposed centre shield and plated pads."""
    # Local y runs along the long side of the USB receptacle. The shield
    # return in the CAD is at x=-38.70 and the rear stop at x=-34.90.
    steel,polymer,pads = [],[],[]
    for y in (4.,20.):
        def tongue(material,x0,x1,hy,hz,fillet,bevel):
            # Parallel rounded-rectangle sections, with a rim chamfer on
            # the front face. Separate cap vertices keep the front flat.
            a = (np.arange(4)[:,None]+np.linspace(0,1,5))*np.pi/2
            directions = np.c_[np.cos(a.ravel()),np.sin(a.ravel())]
            corners = np.repeat([[1,1],[-1,1],[-1,-1],[1,-1]],5,axis=0)
            center = [y,7.5]+corners*[hy-fillet,hz-fillet]
            length = len(directions)
            front = center+(fillet-bevel)*directions
            edge = center+fillet*directions
            xyz = np.vstack([np.c_[np.full(length,x),ring] for x,ring in
                             ((x0,front),(x0,front),(x0+bevel,edge),(x1,edge))])
            norm = np.vstack([np.c_[np.full(length,n),directions*k]
                              for n,k in [(-1,0),(-1,0),(0,1),(0,1)]])
            u = np.arange(length)
            v = np.roll(u,-1)
            f = [np.c_[u[1:-1]*0,v[1:-1],u[1:-1]]]
            for offset in (length,2*length):
                i,j = offset+u,offset+v
                f.extend([np.c_[i,j,i+length],np.c_[j,j+length,i+length]])
            material.append((xyz,norm,np.vstack(f)))
        tongue(polymer,-38.47,-34.89,3.28,.34,.16,.07)
        tongue(steel,-38.49,-34.89,3.30,.083,.07,.028)
        # The fine contact geometry is visual, not a USB electrical model.
        for side in (1,-1):
            for channel in range(12):
                yc = y+(channel-5.5)*.5
                x = -38.26 if channel in (0,3,8,11) else -38.02
                p = np.array([[x,yc-.07],[x+.06,yc-.105],[-35.05,yc-.105],
                              [-35.05,yc+.105],[x+.06,yc+.105],[x,yc+.07]])
                h = np.array([.339,.354,.354,.354,.354,.339])
                xyz = np.c_[p,7.5+side*h]
                norm = np.tile([0.,0.,float(side)],(6,1))
                f = np.array([[0,1,4],[4,5,0],[1,2,3],[1,3,4]])
                pads.append((xyz,norm,f if side>0 else f[:,::-1]))
    for pieces in (steel,polymer,pads):
        xyz,norm,tri = zip(*pieces)
        offsets = np.cumsum([0]+[len(x) for x in xyz[:-1]])
        xyz=np.vstack(xyz)
        # Diffuse occlusion inside the receptacle; the leading contacts
        # remain visible while the buried ends recede into the dark shell.
        light=np.clip(.88-(xyz[:,0]+38.45)*.22,.086,.88)
        yield xyz,np.vstack(norm),np.vstack([f+k for k,f in zip(offsets,tri)]),np.repeat(light[:,None],3,axis=1)


def emit(doc, groups, slots, node, write_attr, data, material, detail, rubber, heads):
    """Emit portable glTF details; no run-time shaders or draw-time remeshing."""
    from parts import CENTER, SCALE
    liner = material('USB shield interior',[68,67,65],.52,.64)
    steel = material('USB nickel edge',[175,171,161],.34,.82)
    black = material('Anodised insert',[42,42,43],.47,.48)
    shadow = material('Socket depth',[6,7,8],.91)
    lip = material('Tripod satin steel',[211,205,191],.33,.78)
    groups[slots['SideFasteners']].extend(detail(black,*head) for head in heads)
    finishes = dict(SideFasteners=black,BasePad=rubber,ConnectorBoots=rubber,PadStops=black,
                    TripodCollar=black,TripodLip=lip,AuxiliaryLip=black,
                    BoreShadow=shadow,USBShield=steel,USBLining=liner)

    def read(k):
        a=doc['accessors'][k]
        view=doc['bufferViews'][a['bufferView']]
        # Copy the view before write_attr grows the underlying bytearray.
        return np.frombuffer(data,'<f4',3*a['count'],offset=view['byteOffset']).reshape(-1,3).copy()

    for name,k in slots.items():
        for p in groups[k]:
            p['material']=finishes[name]
            if p['material']!=rubber:continue
            fields=p['attributes']
            xyz=read(fields['POSITION'])
            # switch_coat already split the principal projections along
            # fillets. Reuse those charts without vertex-to-vertex UV jumps.
            assert 'TANGENT' in fields and 'TEXCOORD_0' in fields
            coord=xyz/SCALE+CENTER
            depth=(coord[:,0]+41.30 if name=='ConnectorBoots' else coord[:,1]+34.70)
            # Recessed alignment marks and grooves are the same moulding.
            # Restrict the falloff to local insets so the curved edge of
            # the rubber foot does not look like a second material.
            light=1-np.clip(depth/.33,0,1)*(.63 if name=='ConnectorBoots' else .34)
            if name=='BasePad':light[coord[:,0]<-35.6]=1
            fields['COLOR_0']=write_attr(np.repeat(light[:,None],3,axis=1).astype('<f4'))
        node(name,groups[k])

    # STEP supplies both centres, minor radii and depths. Use the camera
    # tripod's 20 tpi lead; the smaller auxiliary thread is illustrative.
    node('BottomThreads',[detail(lip,*_tripod_rim()),
                          detail(lip,*_thread(0,-6.5,-33.9,6.3,2.5,1.27,.615)),
                          detail(black,*_thread(-32.4,-5.7,-34.,2.4,1.5,.60,.24))])
    core=material('USB tongue resin',[19,19,21],.68)
    plating=material('USB recessed contacts',[153,124,77],.45,.69)
    node('USBContacts',[detail(mt,*mesh) for mt,mesh in zip((steel,core,plating),_tongues())])
