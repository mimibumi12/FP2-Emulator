"""Parametric visual model of Panasonic's LUMIX S 18-40 at the 18 mm detent.

Millimetres internally. +Y at the zoom index. Positive Z points out of the
camera, with Z=0 at the flange. Uses NumPy and Pillow. No external textures.
"""
import json
import struct
from io import BytesIO
from math import pi, tau, radians, sin, cos, atan2
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / 'S-R1840.glb'
R, FRONT = 33.95, 68.4
# The extension is referenced to the *open* 18 mm end. The white dot marks
# the separate closed position; the six printed focal lengths are not evenly spaced.
# Focal length (0.1 mm), angle, extension displacement, V020 input index.
STOPS = [[180,0,0,0],[200,7.65,-1.8,41],[240,16.55,-4.1,87],
         [280,24.9,-6.1,130],[350,38.0,-6.7,194],[400,45.2,-5.0,236]]
# Preserve the five original preview keys for older clients.
MARKS = [stop[:3] for stop in STOPS if stop[0]!=200]
PARKED = (31.6, 40.9)
MIDDLE = 46.45
LIP = 6.12
# Transport is a mechanical stop beyond the optical range. Both sleeves
# translate toward the mount as the printed white dot reaches the index.
RETRACTED = [-PARKED[0], round(PARKED[1]-FRONT, 3), round(34.54-MIDDLE, 3)]
FOCUS_GRIP = (28.18, 34.13)


# Rectify the supplied close-up by 10.5 degrees. The collar spans ~393
# pixels along the optical axis. Its two narrow witness marks are 46 px apart.
SELECTOR_ANGLE = -80
TRACK_Z = 8.30
SELECTOR_TRAVEL = 1.45
MF_Z = TRACK_Z + .46
AF_Z = MF_Z + SELECTOR_TRAVEL
SLOT = (5.22, 9.16, .69)  # circumferential height, axial length, corner radius
MOVERS = {
    'ZoomRing': {'Zoom','Zoom grip','Zoom shoulder'},
    'FocusRing': {'Focus','Focus flutes'},
    'FocusSelector': {'AF-MF slider'},
    'MiddleSleeve': {'Outer slide','Felt wiper'},
    'Extension': {'Telescoping sleeve','Filter thread','Front plate','Front baffle',
                  'Cover glass','Front meniscus','Internal grooves','Second surface',
                  'Seven iris blades','Pupil','Iris liner','Cell shoulders','Optical centre','Rim seat'}
}
g = dict(asset=dict(version='2.0',generator='FP2 Studio | S-R1840 visual reconstruction'),
         scene=0, scenes=[dict(nodes=[0])], nodes=[dict(name='S-R1840', children=[])],
         meshes=[], materials=[], bufferViews=[], accessors=[], images=[], textures=[])
bin_data = bytearray()
parts = {}


def view(buf, target=None):
    bin_data.extend(bytes(-len(bin_data) % 4))
    d = dict(buffer=0, byteOffset=len(bin_data), byteLength=len(buf))
    if target: d.update(target=target)
    g['bufferViews'].append(d)
    bin_data.extend(buf)
    return len(g['bufferViews']) - 1


def texture(name,img):
    f = BytesIO()
    img.save(f, 'PNG', optimize=True)
    g['images'].append(dict(bufferView=view(f.getvalue()),mimeType='image/png',name=name))
    g['textures'].append(dict(source=len(g['images'])-1))
    return len(g['textures'])-1


# A repeatable two-scale stipple on the collar, a finer satin mould finish
# on the two tubes. Heights and microsurface roughness share a noise field.
rng = np.random.default_rng(1840)
g['extensionsUsed']=['KHR_texture_transform']
def material_tile(label,sigma):
    h=rng.normal(size=(384,384))
    for i in range(sigma):
        h=(4*h+np.roll(h,1,0)+np.roll(h,-1,0)+np.roll(h,1,1)+np.roll(h,-1,1))/8
    h=h/h.std()
    dh=np.stack([np.roll(h,1,1)-np.roll(h,-1,1), np.roll(h,-1,0)-np.roll(h,1,0),np.full_like(h,5.)],axis=2)
    dh/=np.linalg.norm(dh,axis=2,keepdims=True)
    normal=texture(label+' normal',Image.fromarray(np.rint((dh+1)*127.5).astype('uint8')))
    mr=np.empty_like(dh,dtype='uint8')
    mr[:]=255
    mr[:,:,1]=np.clip(218-20*h+6*rng.normal(size=h.shape),130,255).astype('uint8')
    return normal,texture(label+' roughness',Image.fromarray(mr))
MOLD=material_tile('Orange peel',4)
FINE=material_tile('Satin',1)

def mat(name, rgb, rough, metal=0, tex=None, alpha=1, relief=0, scale=(16,1),tile=FINE):
    base=[((i/255+.055)/1.055)**2.4 if i>10 else i/3294.6 for i in rgb]
    pbr=dict(baseColorFactor=base+[alpha],metallicFactor=metal,roughnessFactor=rough)
    if tex: pbr['baseColorTexture']=dict(index=texture(name,tex))
    d=dict(name=name,pbrMetallicRoughness=pbr)
    if relief:
        tx={'KHR_texture_transform':dict(scale=scale)}
        d['normalTexture']=dict(index=tile[0],scale=relief,extensions=tx)
        pbr['metallicRoughnessTexture']=dict(index=tile[1],extensions=tx)
        pbr['roughnessFactor']=min(1,rough/.855)
    if alpha<1: d['alphaMode']='BLEND'
    g['materials'].append(d)
    return len(g['materials'])-1


def array(values, coord=False, idx=False):
    a = np.array(values,dtype=('<u2' if np.max(values)<65536 else '<u4') if idx else '<f4')
    assert np.isfinite(a).all()
    d = dict(bufferView=view(a.tobytes(),34963 if idx else 34962),count=len(a),
             componentType=(5123 if a.itemsize==2 else 5125) if idx else 5126,
             type='SCALAR' if idx else 'VEC%d'%a.shape[1])
    if coord: d.update(min=a.min(axis=0).tolist(),max=a.max(axis=0).tolist())
    g['accessors'].append(d)
    return len(g['accessors'])-1


def save():
    triangles = 0
    joints = {}
    for name, members in MOVERS.items():
        assert members <= parts.keys()
        joint = dict(name=name, children=[])
        if name=='FocusSelector': joint.update(extras=dict(afTravelMm=SELECTOR_TRAVEL,centreMm=TRACK_Z,mfZ=MF_Z,afZ=AF_Z))
        if name=='ZoomRing':
            joint.update(extras=dict(zoomMarks=MARKS, scaleStops=STOPS,
                                     retractedPose=RETRACTED, parkedAngle=RETRACTED[0],
                                     parkedTravel=RETRACTED[1]))
        if name=='MiddleSleeve': joint.update(extras=dict(travelRatio=0.0,parkedTravel=RETRACTED[2]))
        if name=='FocusRing': joint.update(extras=dict(gripRangeMm=FOCUS_GRIP))
        g['nodes'][0]['children'].append(len(g['nodes']))
        g['nodes'].append(joint)
        for member in members: joints[member] = joint
    for name, materials in parts.items():
        primitives = []
        for mid, data in materials.items():
            p, n, uv, faces = [], [], [], []
            count = 0
            for xyz, norm, tex, ids in data:
                p.append(xyz); n.append(norm); faces.append(ids + count)
                if tex is not None: uv.append(tex)
                count += len(xyz)
            xyz = np.concatenate(p)
            norm = np.concatenate(n)
            assert np.allclose(np.linalg.norm(norm,axis=1),1,atol=.0001)
            ids = np.concatenate(faces)
            assert ids.max() < count and ids.min() >= 0
            a,b,c = xyz[ids].transpose(1,0,2)
            assert np.min(np.linalg.norm(np.cross(b-a,c-a),axis=1))>1e-10, name
            attr = dict(POSITION=array(xyz*.001,True),NORMAL=array(norm))
            if uv:
                assert len(uv)==len(p)
                attr['TEXCOORD_0']=array(np.concatenate(uv))
            primitives.append(dict(attributes=attr,indices=array(ids.ravel(),idx=True),material=mid))
            triangles += len(ids)
        joints.get(name,g['nodes'][0])['children'].append(len(g['nodes']))
        g['nodes'].append(dict(name=name,mesh=len(g['meshes'])))
        g['meshes'].append(dict(name=name, primitives=primitives))
    g['buffers']=[dict(byteLength=len(bin_data))]
    bin_data.extend(bytes(-len(bin_data)%4))
    header = json.dumps(g,separators=(',',':')).encode()
    header += b' '*(-len(header)%4)
    file = (struct.pack('<4sIIII', b'glTF',2,len(bin_data)+len(header)+28,len(header),0x4e4f534a)
            +header+struct.pack('<I4s',len(bin_data),b'BIN\0')+bin_data)
    OUTPUT.write_bytes(file)
    print(OUTPUT.name,len(parts),'parts',triangles,'triangles',len(file),'bytes')


def unit(v):
    return v / np.linalg.norm(v,axis=-1,keepdims=True)


def strip(name, mid, p, uv=None, smooth=False, wrap=False, flip=False):
    # Each row follows the circumference, each column follows the section.
    p = np.array(p)
    rows, cols, _ = p.shape
    ids = np.arange(rows * cols,dtype=np.int32).reshape(rows,cols)[:-1,:-1].ravel()
    ids = ids[:,None] + np.array([0,1,cols,1,cols+1,cols])
    f = ids.reshape(-1,3)
    if flip: f = f[:,::-1]
    xyz = p.reshape(-1,3)
    a,b,c = xyz[f].transpose(1,0,2)
    n = np.zeros_like(xyz)
    fn = unit(np.cross(b-a,c-a))
    for k in range(3): np.add.at(n,f[:,k],fn)
    if wrap:
        N = n.reshape(p.shape)
        N[:,0] += N[:,-1]
        N[:,-1] = N[:,0]
    n = unit(n)
    if smooth is not False:
        # Analytic normals remove triangulation bias on polished circular bands.
        n = np.array(smooth).reshape(-1,3)
        if flip: n = -n
    if uv is None and 'normalTexture' in g['materials'][mid]:
        theta=np.unwrap(np.arctan2(-p[:,:,0],p[:,:,1]),axis=1)
        uv=np.stack((theta/tau+.5,-p[:,:,2]/13.1),axis=2)
    tex = None if uv is None else np.array(uv).reshape(-1,2)
    parts.setdefault(name,{}).setdefault(mid,[]).append((xyz,n,tex,f))


def lathe(name, mid, profile, sides=192, arc=(-pi,pi), uv=None, center=(0,0), flip=False):
    a = np.linspace(*arc,sides+1)
    x,y = -np.sin(a),np.cos(a)
    for (r1,z1),(r2,z2) in zip(profile,profile[1:]):
        if min(r1,r2)<=0: raise ValueError(name)
        pts = [np.column_stack((r*x+center[0],r*y+center[1],np.full_like(x,z))) for r,z in ((r1,z1),(r2,z2))]
        normals = unit(np.column_stack((x*(z2-z1),y*(z2-z1),np.full_like(x,r1-r2))))
        tex = None if uv is None else [np.column_stack(uv(a,r,z)) for r,z in ((r1,z1),(r2,z2))]
        if uv is None and 'normalTexture' in g['materials'][mid] and abs(z1-z2)<1.e-6:
            tex=[np.column_stack((a/tau+.5,np.full_like(a,r/13.1))) for r in (r1,r2)]
        strip(name,mid,pts,tex,[normals,normals],flip=flip)


def ribs(name,mid,z0,z1,base,r,count):
    # Repeated, individually chamfered lands. The two rings have different
    # pitch and flank angles. The peak fades to a narrow V at each end.
    a=(np.arange(count)[:,None]+np.array([0,.045,.068,.268,.29,.318,.682,.71,.732,.932,.955])).ravel()
    a=np.r_[a,count]*tau/count
    teeth=np.r_[np.tile([0,0,.035,.942,.982,1,1,.982,.942,.035,0],count),0]
    rows=[]
    for z,f in [(z0,0),(z0+.065,.15),(z0+.305,.8),(z0+.39,.97),
                (z0+.44,1),(z1-.44,1),(z1-.39,.97),(z1-.305,.8),
                (z1-.065,.15),(z1,0)]:
        radius=base+(r-base)*f*teeth
        rows.append(np.column_stack((-np.sin(a)*radius,np.cos(a)*radius,np.full_like(a,z))))
    # The grip flats are straight, with narrow highlight chamfers. Averaging
    # tessellation normals across the top rounds off an entire tooth.
    p=np.array(rows)
    across=unit(np.diff(p,axis=1))
    across=np.concatenate([across[:,-1:],across,across[:,:1]],axis=1)
    along=unit(np.diff(p,axis=0))
    along=np.concatenate([along[:1],along,along[-1:]],axis=0)
    tang=unit(across[:,:-1]+across[:,1:])
    normal=unit(np.cross(tang,unit(along[:-1]+along[1:])))
    # Use exact land normals at the two edges of each crest.
    for column in (5,6):
        mask=np.arange(column,p.shape[1],11)
        normal[4:6,mask]=np.stack((-np.sin(a[mask]),np.cos(a[mask]),np.zeros(len(mask))),axis=1)
    strip(name,mid,rows,smooth=normal,wrap=True)


def label(im, text, x, y, w, h, rgb, face='Arial', reverse=False):
    font = ImageFont.truetype('/System/Library/Fonts/Supplemental/'+face+'.ttf',180)
    mask = Image.new('L',(int(font.getlength(text))+36,300))
    ImageDraw.Draw(mask).text((8,0),text,fill=255,font=font)
    mask = mask.crop(mask.getbbox()).resize((round(w),round(h)), Image.Resampling.LANCZOS)
    if reverse: mask = mask.transpose(Image.Transpose.ROTATE_180)
    im.paste(rgb,(round(x-w/2),round(y-h/2)),mask)


def outline_digits(im, text, x, y, w, h, color):
    # Squared, radiused digit punches on both the focal band and the barrel.
    # Drawing the strokes explicitly keeps the 1, 4 and short hyphen true to
    # the lettering, independent of the host font renderer.
    widths={'1':56,'-':53}
    total=sum(widths.get(d,79) for d in text)+(len(text)-1)*13
    s=6
    m=Image.new('L',(total*s,100*s))
    d=ImageDraw.Draw(m)
    origin=0
    for digit in text:
        def rect(l,t,r,b,rad=0,value=255):
            d.rounded_rectangle(((origin+l)*s,t*s,(origin+r)*s-1,b*s-1),radius=rad*s,fill=value)
        def line(points,width=14):
            d.line([((origin+i)*s,j*s) for i,j in points],fill=255,width=width*s,joint="curve")
        if digit=='1':
            line([(4,7),(30,7),(34,10),(34,100)],15)
        elif digit=='-':rect(0,47,53,60,2)
        elif digit=='4':
            rect(52,0,67,100,1)
            line([(56,5),(10,57),(8,67),(79,67)],14)
            rect(44,0,65,14,4)
        elif digit=='8':
            rect(2,0,77,54,17);rect(0,44,79,100,17)
            rect(16,13,63,43,7,0);rect(14,56,65,87,7,0)
        elif digit=='0':
            rect(0,0,79,100,20);rect(15,13,64,87,9,0)
        elif digit=='2':
            line([(7,27),(7,17),(12,9),(20,7),(60,7),(69,10),(72,18),(72,35),(68,42),(60,46),(18,56),(10,60),(7,66),(7,93),(79,93)])
        elif digit in '35':
            if digit=='3':
                line([(2,7),(58,7),(68,10),(71,18),(71,34),(65,45),(56,48),(19,48)])
            else:
                line([(76,7),(9,7),(7,48),(24,48)])
            line([(18,48),(58,48),(68,52),(72,60),(72,81),(69,89),(59,93),(1,93)])
        origin+=widths.get(digit,79)+13
    m=m.crop(m.getbbox()).resize((round(w),round(h)),Image.Resampling.LANCZOS)
    im.paste(color,(round(x-w/2),round(y-h/2)),m)

def collar_surface(name,mid,r,lo,hi):
    # Mill the rounded opening through the cylinder. UV and analytic normals
    # remain continuous around the slot, including the short corner arcs.
    w,h,b=SLOT
    centre=radians(SELECTOR_ANGLE)
    left,right=centre-w/(2*r),centre+w/(2*r)
    def uv(a,r,z):
        return a/tau+.5,np.full_like(a,(hi-z)/(hi-lo))
    for arc in [(-pi,left),(right,pi)]:
        lathe(name,mid,[(r,lo),(r,hi)],round((arc[1]-arc[0])*128),arc,uv)
    arc=np.linspace(0,pi/2,13)
    x=np.r_[w/2-b+b*np.cos(arc),np.linspace(w/2-b,-w/2+b,19)[1:-1],-w/2+b-b*np.sin(arc)][::-1]
    dz=h/2-b+np.sqrt(np.maximum(0,b*b-np.maximum(0,abs(x)-w/2+b)**2))
    a=centre+x/r
    normal=np.column_stack((-np.sin(a),np.cos(a),np.zeros_like(a)))
    for z0,z1 in [(lo+0*x,TRACK_Z-dz),(TRACK_Z+dz,hi+0*x)]:
        rows=[np.column_stack((-r*np.sin(a),r*np.cos(a),z)) for z in (z0,z1)]
        tex=[np.column_stack((a/tau+.5,(hi-z)/(hi-lo))) for z in (z0,z1)]
        strip(name,mid,rows,tex,[normal,normal])


def lens_legend(im,x,y,w,h,ink,small):
    # Coordinates in the developed print band. Curves preserve the distinctive
    # flat footless 1 and swept 4 of the title, and the smaller baseline min.
    scale=6
    width,height=(1193,106) if small else (270,70)
    stamp=Image.new('L',(width*scale,height*scale))
    pen=ImageDraw.Draw(stamp)
    def fill(start,*segments,value=255):
        points=[start]
        for segment in segments:
            if len(segment)==2:
                points.append(segment)
            else:
                a=points[-1]
                for u in np.linspace(0,1,20)[1:]:
                    v=1-u
                    points.append(tuple(v**3*j+3*u*v*v*k+3*u*u*v*l+u**3*m
                                        for j,k,l,m in zip(a,segment[:2],segment[2:4],segment[4:])))
        pen.polygon([(a*scale,b*scale) for a,b in points],fill=value)
    def box(x1,y1,x2,y2,r=0,value=255):
        pen.rounded_rectangle((x1*scale,y1*scale,x2*scale-1,y2*scale-1),r*scale,fill=value)
    if not small:
        fill((0,0),(13,0),(23,0,25,5,25,13),(25,70),(14,70),(14,14),
             (14,11,13,11,10,11),(0,11))
        box(48,0,97,39,14); box(47,31,98,70,14)
        box(58,10,87,30,5,0); box(58,40,87,60,5,0)
        box(111,30,140,41,1)
        fill((193,0),(193,44),(202,44),(202,54),(193,54),(193,70),
             (182,70),(182,54),(156,54),(151,54,148,51,150,45),(160,11),
             (162,3,166,0,175,0))
        fill((182,10),(182,44),(161,44),(170,14),(171,11,172,10,175,10),value=0)
        box(212,0,260,70,15); box(223,10,249,60,6,0)
        stamp=stamp.crop(stamp.getbbox())
    else:
        # 0.15m/0.49ft[min.]-∞. The suffix and infinity sit above the baseline.
        def zero(origin):
            pen.ellipse((origin*scale,4*scale,(origin+68)*scale,105*scale),fill=255)
            pen.ellipse(((origin+16)*scale,18*scale,(origin+52)*scale,91*scale),fill=0)
        def hump(o,y,dx,dy,b):
            fill((o,y),(o+dx,y),(o+dx,y+dy*.11),
                 (o+dx*1.4,y-dy*.10,o+3.55*dx,y-dy*.12,o+3.55*dx,y+dy*.32),
                 (o+3.55*dx,b),(o+2.55*dx,b),(o+2.55*dx,y+dy*.36),
                 (o+2.55*dx,y+dy*.11,o+dx,y+dy*.12,o+dx,y+dy*.37),
                 (o+dx,b),(o,b))
        zero(0)
        box(81,86,98,103,2)
        fill((106,24),(130,5),(142,5),(142,103),(126,103),(126,28),(114,38))
        fill((227,6),(227,20),(188,20),(187,44),(205,40,233,45,233,72),
             (233,101,207,111,170,100),(171,85),(201,96,217,89,217,72),
             (217,57,198,54,172,59),(174,6))
        hump(249,31,16,72,103);hump(290,31,16,72,103)
        fill((358,104),(391,4),(405,4),(372,104))
        zero(412)
        box(494,86,511,103,2)
        fill((560,5),(578,5),(578,68),(591,68),(591,82),(578,82),
             (578,103),(562,103),(562,82),(518,82),(518,69))
        fill((562,26),(562,68),(534,68),value=0)
        fill((607,102),(608,87),(641,99,651,80,652,60),(638,76,598,66,598,36),
             (598,15,612,4,632,4),(656,4,668,19,668,48),(668,96,644,113,607,102))
        pen.ellipse((614*scale,18*scale,650*scale,54*scale),fill=0)
        fill((689,103),(689,44),(677,44),(677,31),(689,31),(688,9,698,-3,724,2),
             (724,15),(709,12,705,18,705,31),(721,31),(721,44),(705,44),(705,103))
        fill((738,31),(738,15),(754,10),(754,31),(771,31),(771,44),(754,44),
             (754,79),(754,90,760,92,772,89),(772,102),(747,109,738,102,738,81),(738,44),
             (728,44),(728,31))
        for left,sign in [(791,1),(1042,-1)]:
            fill((left,20),(left+22*sign,20),(left+22*sign,31),(left+12*sign,31),
                 (left+12*sign,92),(left+22*sign,92),(left+22*sign,103),(left,103))
        hump(821,45,13,58,103);hump(854.15,45,13,58,103)
        box(913,45,926,103);box(913,22,926,35,2)
        hump(940,45,13,58,103)
        box(997,90,1009,103,1)
        box(1056,55,1080,69,1)
        # The terminals of the infinity sign are almost circular.
        fill((1140,52),(1151,36,1156,34,1166,34),(1196,34,1196,90,1166,90),
             (1156,90,1151,88,1140,72),(1129,88,1124,90,1114,90),
             (1084,90,1084,34,1114,34),(1124,34,1129,36,1140,52))
        fill((1133,62),(1119,41,1117,45,1114,45),(1099,45,1099,79,1114,79),
             (1117,79,1119,83,1133,62),value=0)
        fill((1147,62),(1161,41,1163,45,1166,45),(1181,45,1181,79,1166,79),
             (1163,79,1161,83,1147,62),value=0)
    # Reduce ink spread before resampling, including flat cuts at the
    # print extents. The small line needs more clearance at ft and [min.].
    radius=6 if small else 3
    src=np.pad(np.asarray(stamp),radius)
    reduced=np.asarray(stamp).copy()
    for i,j in ((1,0),(0,1),(-1,0),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
        step=round(radius/np.hypot(i,j))
        top,left=radius+i*step,radius+j*step
        np.minimum(reduced,src[top:top+stamp.height,left:left+stamp.width],out=reduced)
    mask=Image.fromarray(reduced).resize((round(w),round(h)),Image.Resampling.LANCZOS)
    im.paste(ink,(round(x-mask.width/2),round(y-mask.height/2)),mask)


def badge():
    # Rectified 370 x 305 close-up. Only the silver ink has faces, so the
    # entire cut-out exposes the original textured collar at every angle.
    w,h,corner=7.86,5.08,.54
    path=[(262,98)]
    def curve(b,c,end):
        a=path[-1]
        for t in np.linspace(0,1,17)[1:]:
            v=1-t
            path.append(tuple(v**3*j+3*t*v*v*k+3*t*t*v*l+t**3*m for j,k,l,m in zip(a,b,c,end)))
    # Sloping terminal, straight cap, tapered shoulder and diagonal waist.
    curve((258,68),(249,45),(227,45))
    path.append((117,45))
    curve((101,45),(84,72),(84,95))
    path.append((84,111))
    curve((84,145),(98,161),(124,163.3))
    path.append((219,173.6))
    curve((230,175),(234,181),(234,194))
    path.append((234,203))
    curve((234,217),(229,223),(215,223))
    path.append((127,223))
    curve((114,223),(110,216),(110,204))
    hole=np.array(path+[(345-x,302-y) for x,y in path],dtype=float)
    # Centre the actual extremities in the unrolled band, independently
    # of the perspective and asymmetric margins in the photo.
    hole-=(hole.min(axis=0)+hole.max(axis=0))/2
    hole*=np.array([w/370,-h/305])

    # Slice in arc length at each contour vertex. Even in a close-up the
    # film follows the barrel without a flat bridge across the opening.
    x,y=hole.T
    dx,dy=(np.roll(hole,-1,axis=0)-hole).T
    fillet=w/2-corner+corner*np.sin(np.linspace(0,pi/2,17))
    cuts=np.unique(np.r_[x,fillet,-fillet,np.linspace(-w/2,w/2,65)])
    def half_height(u):
        d=max(0,abs(u)-w/2+corner)
        return h/2-corner+max(0,corner**2-d**2)**.5
    verts=[]
    faces=[]
    for l,r in zip(cuts,cuts[1:]):
        mid=(l+r)*.5
        active=np.flatnonzero((x>mid)!=((x+dx)>mid))
        edges=[(-half_height(l),-half_height(r))]
        for i in active:
            edges.append((y[i]+(l-x[i])*dy[i]/dx[i], y[i]+(r-x[i])*dy[i]/dx[i]))
        edges.append((half_height(l),half_height(r)))
        edges.sort(key=sum)
        assert len(edges)%2==0
        for (bl,br),(tl,tr) in zip(edges[::2],edges[1::2]):
            n=len(verts)
            verts.extend(((l,bl),(r,br),(l,tl),(r,tr)))
            if tl-bl>1e-7: faces.append((n,n+1,n+2))
            if tr-br>1e-7: faces.append((n+1,n+3,n+2))
    u,v=np.array(verts).T
    a=radians(-29.8)+u/33.25
    normal=np.column_stack((-np.sin(a),np.cos(a),np.zeros_like(a)))
    xyz=normal*33.268
    xyz[:,2]=8.15+v
    uv=np.column_stack((a/tau+.5,-xyz[:,2]/13.1))
    ink=mat('S | grey screen print',(84,87,92),.56,.50,relief=.055)
    parts['Stationary collar'][ink]=[(xyz,normal,uv,np.asarray(faces))]


def graphic(name,r,lo,hi,print_fn,substrate,rough,relief,tile):
    W=8192
    H=round(W*(hi-lo)/(tau*r))
    img=Image.new('RGB',(W,H),substrate)
    def point(deg,z): return W*(.5+deg/360), H*(hi-z)/(hi-lo)
    def text(s,a,z,w,h,col=(216,217,216),face='Arial'):
        xy=point(a,z)
        if face=='legend':
            lens_legend(img,*xy,w*W/(r*tau),h*H/(hi-lo),col,s=='0.15m/0.49ft[min.]-∞')
        elif face=='square':outline_digits(img,s,*xy,w*W/(r*tau),h*H/(hi-lo),col)
        elif face=='vertical':
            stamp=Image.new('L',(840,168),0)
            label(stamp,s,420,84,832,164,255,'Arial')
            stamp=stamp.filter(ImageFilter.MaxFilter(5))
            mask=stamp.transpose(Image.Transpose.ROTATE_270).resize((round(w*W/(r*tau)),round(h*H/(hi-lo))),Image.Resampling.LANCZOS)
            img.paste(col,(round(xy[0]-mask.width/2),round(xy[1]-mask.height/2)),mask)
        else:label(img,s,*xy,w*W/(r*tau),h*H/(hi-lo),col,face)
    print_fn(point,text,ImageDraw.Draw(img))
    m=mat(name+' | screened',(255,255,255),rough,.08,img,relief=relief,
          scale=(14,14*(hi-lo)/(tau*r)),tile=tile)
    if name=='Stationary collar':
        collar_surface(name,m,r,lo,hi)
        return
    lathe(name,m,[(r,lo),(r,hi)],480,uv=lambda a,r,z:(a/tau+.5,np.full_like(a,(hi-z)/(hi-lo))))

def zoom(p,t,d):
    for mark,deg,_,_ in STOPS:
        t(str(mark//10),-deg,16.47,3.04 if mark!=180 else 2.65,1.97,(219,221,220),'square')
    x,y=p(PARKED[0],16.47)
    d.ellipse((x-30,y-30,x+30,y+30),fill=(231,233,231))

def fixed(p,t,d):
    t('18-40',35.1,9.96,14.30,3.70,(222,223,220),'legend')
    t('0.15m/0.49ft[min.]-∞',36.1,5.99,24.10,1.91,(217,218,216),'legend')
    d.rounded_rectangle((*p(-.555,14.21),*p(.555,4.25)),radius=2,fill=(224,225,222))
    # Letters share a baseline. The two short strokes are tied directly
    # to the rest positions of the white tab instead of font spacing.
    a=SELECTOR_ANGLE+8.02
    t('AF',a,TRACK_Z+4.20,1.91,3.02,(230,231,229),'vertical')
    t('MF',a,TRACK_Z-2.18,1.91,3.27,(230,231,229),'vertical')
    for z in [AF_Z,MF_Z]:
        d.rounded_rectangle((*p(a-1.65,z+.23),*p(a-.18,z-.23)),radius=2,fill=(230,231,229))
    t('LUMIX',78.35,8.50,12.30,2.35,(209,210,210),'Arial Bold')
    t('S-R1840',154,9.53,10.2,1.35,(135,136,134))
    t('Panasonic',154,7.17,11.4,1.29,(136,137,134))

def bezel():
    # Front photo: the nameplate is the band between r=188 and 224 px.
    W,H=8192,216
    img=Image.new('RGB',(W,H),(50,50,55))
    label(img,'LUMIX',W/2,H*.5,10.05*W/(tau*24.02),2.03*H/4.21,(143,144,147),'Arial')
    img=Image.fromarray(np.roll(np.asarray(img),W//2,axis=1))
    label(img,'S 1:4.5-6.3 / 18-40mm  Φ62',W/2,H*.5,32.8*W/(tau*24.02),1.79*H/4.21,(146,146,151),'Arial',True)
    img=Image.fromarray(np.roll(np.asarray(img),W//2,axis=1))
    return mat('Front inscriptions',(255,255,255),.44,.11,img,relief=.065,scale=(16,.37))


collar_rgb=(22,23,26)
body=mat('Pebbled collar',collar_rgb,.46,.08,relief=.39,tile=MOLD)
polymer=mat('Grip | hard rubber',(25,26,29),.45,.07,relief=.115)
black=mat('Light trap',(7,7,9),.69,.04)
inner=mat('Black resin',(19,20,23),.43,.18)
rim=mat('Turned graphite bevel',(31,33,38),.34,.49)
flutes=mat('Focus | narrow flute',(27,28,31),.41,.18,relief=.11)
trim=mat('Silk matte land',(23,24,27),.45,.13,relief=.08)
silver=mat('Brushed mount',(159,164,173),.25,.9)
nickel=mat('Nickel hardware',(117,119,123),.30,.84)
gold=mat('Gilded contacts',(244,187,88),.23,.86)
red=mat('Alignment enamel',(192,16,29),.30,.17)
white=mat('Switch paint',(218,218,213),.49)
sleeve=mat('Satin inner tube',(31,33,38),.376,.30,relief=.135)
slide=mat('Satin outer tube',(30,31,35),.402,.26,relief=.16)
band=mat('Fine anodized filter seat',(30,31,35),.345,.37,relief=.085)
iris=mat('Iris graphite',(20,20,24),.395,.28)
cell=mat('Lacquered black optical cell',(15,14,20),.35,.61)
bevel=mat('Optical retaining chamfer',(28,26,36),.32,.62)
groove=mat('Matte baffle grooves',(36,36,43),.46,.17)
# Transparent dielectric surfaces. The host's environment map supplies the
# reflections, with the angular response encoded as glTF thin-film materials.
g['extensionsUsed'].extend(['KHR_materials_ior','KHR_materials_iridescence','KHR_materials_specular'])

def coated_glass(name,tint,rough,opacity,ior,strength,film_ior,nm,spec):
    index=mat(name,tint,rough,alpha=opacity)
    g['materials'][index]['extensions']={
        'KHR_materials_ior':dict(ior=ior),
        'KHR_materials_specular':dict(specularColorFactor=spec),
        'KHR_materials_iridescence':dict(iridescenceFactor=strength,
            iridescenceIor=film_ior,iridescenceThicknessMinimum=nm,
            iridescenceThicknessMaximum=nm)}
    return index

# Visual estimates for four air/glass interfaces at different depths.
coating=coated_glass('Neutral protective glass',(25,33,47),.093,.083,1.48,.35,1.36,380,[.84,.91,1])
anti=coated_glass('Violet back coat',(32,26,48),.084,.22,1.59,.90,1.32,263,[.88,.64,1])
frontglass=coated_glass('Front element',(17,21,33),.068,.34,1.56,.92,1.28,492,[.57,.81,1])
insideglass=coated_glass('Inner optical coating',(13,19,23),.067,.56,1.82,1,1.35,383,[.72,1,.86])

# Barrel layout from the top and side images. Separate stepped contact rim,
# packing, pebbled ID band, zoom skirt, zoom grip, satin land, and focus grip.
lathe('Barrel core',black,[(22.92,1.56),(29.96,1.57),(29.96,33.91),(28.87,33.91),(28.87,3.1),(22.92,3.1)])
lathe('Seal',rim,[(30.9,1.52),(31.32,1.56),(31.46,1.74),(31.47,1.87),(31.29,1.97),(30.2,1.97)])
lathe('Seal',black,[(31.1,1.94),(31.36,1.99),(31.35,2.15),(31.23,2.23),(30.2,2.23)])
lathe('Stationary collar',body,[(30.2,2.22),(32.76,2.22),(32.96,2.25),(33.11,2.33),(33.2,2.48),
 (33.24,2.60),(33.25,2.74)])
graphic('Stationary collar',33.25,2.74,14.40,fixed,collar_rgb,.452,.37,MOLD)
badge()
lathe('Stationary collar',body,[(33.25,14.40),(33.24,14.51),(33.18,14.59),(33.06,14.64),(31.91,14.64)])
lathe('Stationary collar',black,[(31.91,14.63),(32.87,14.66),(32.87,14.82),(31.91,14.83)])
lathe('Zoom',inner,[(31.87,14.84),(33.08,14.84),(33.19,14.87),(33.24,14.95),(33.25,15.04)])
graphic('Zoom',33.25,15.04,17.95,zoom,(28,29,33),.40,.09,FINE)
lathe('Zoom shoulder',trim,[(33.25,17.95),(33.29,17.99),(33.37,18.08),(33.39,18.16)])
ribs('Zoom grip',polymer,18.16,25.08,33.39,R,120)
lathe('Zoom grip',polymer,[(33.39,25.08),(33.29,25.12),(33.19,25.14),(32.87,25.16)])
lathe('Zoom shoulder',black,[(32.87,25.14),(33.04,25.19),(33.04,25.34),(32.87,25.34)])
lathe('Focus',trim,[(31.9,25.35),(32.98,25.35),(33.15,25.39),(33.22,25.49),
 (33.28,25.85),(33.40,28.08),(33.43,28.18)])
ribs('Focus flutes',flutes,*FOCUS_GRIP,33.43,33.89,150)
lathe('Focus',trim,[(33.43,34.13),(33.30,34.27),(33.12,34.36),(32.77,34.38),
 (32.61,34.35),(32.49,34.28),(32.44,34.11),(32.32,34.04),(31.83,34.04),
 (31.72,34.10),(31.61,34.16),(28.41,34.16),(28.21,34.11),(28.01,33.99)])
lathe('Focus',black,[(28.01,33.99),(27.89,33.81),(27.63,33.72),(27.59,33.43),(27.5,33.43)])
# Stepped telescopic tubes; each lip overlaps the next tube but clears it.
lathe('Outer slide',slide,[(27.4,20.23),(27.4,MIDDLE-.28),(27.36,MIDDLE-.17),
 (27.29,MIDDLE-.07),(27.17,MIDDLE-.016),(27.00,MIDDLE),(26.56,MIDDLE),(26.47,MIDDLE-.047)])
lathe('Felt wiper',black,[(26.47,MIDDLE-.047),(26.33,MIDDLE-.19),(26.1,MIDDLE-.22),
 (26.02,MIDDLE-.45),(25.91,MIDDLE-.53),(25.88,MIDDLE-.81)])
lathe('Telescoping sleeve',sleeve,[(25.8,31.4),(25.8,FRONT-LIP-.32),(25.82,FRONT-LIP-.27),
 (25.91,FRONT-LIP-.20),(26.15,FRONT-LIP-.17),(26.39,FRONT-LIP-.145),
 (26.53,FRONT-LIP-.11),(26.63,FRONT-LIP-.045),(27.0,FRONT-LIP)])
lathe('Rim seat',black,[(27,FRONT-LIP),(27.8,FRONT-LIP),(28.03,FRONT-LIP+.20),
 (28.2,FRONT-LIP+.24),(28.42,FRONT-LIP+.21),(28.68,FRONT-LIP)])
lathe('Rim seat',inner,[(28.68,FRONT-LIP),(32.73,FRONT-LIP),(32.9,FRONT-LIP+.06),(33.02,FRONT-LIP+.14)])
lathe('Telescoping sleeve',band,[(33.02,FRONT-LIP+.14),(33.11,FRONT-LIP+.28),(33.14,FRONT-LIP+.46),(33.14,FRONT-.40)])
lathe('Telescoping sleeve',rim,[(33.14,FRONT-.4),(33.11,FRONT-.21),(33.01,FRONT-.09),
 (32.89,FRONT-.03),(32.55,FRONT),(32.11,FRONT),(32.01,FRONT-.05),(31.92,FRONT-.12),
 (31.72,FRONT-.14),(31.68,FRONT-.05),(31.23,FRONT-.05),(31.04,FRONT-.10),(30.63,FRONT-.23)],320)


def thread():
    a=np.linspace(-pi,pi,257)
    rows=[]
    for i in range(-1,5):
        for fraction,radius in [(0,30.63),(.09,30.63),(.42,30.98),(.58,30.98),(.91,30.63)]:
            t=np.clip((a+pi)/tau+i+fraction,0,4)
            rad=30.63+(radius-30.63)*np.clip(np.minimum(t,4-t)/.3,0,1)
            rows.append(np.stack((-rad*np.sin(a),rad*np.cos(a),FRONT-.23-.75*t),axis=1))
    # Drop triangles collapsed at either end of the thread.
    v=np.array(rows)
    rows,cols,_=v.shape
    f=np.arange(rows*cols).reshape(rows,cols)[:-1,:-1].ravel()[:,None]+[0,1,cols,1,cols+1,cols]
    f=f.reshape(-1,3)
    xyz=v.reshape(-1,3)
    p,q,r=xyz[f].transpose(1,0,2)
    normals=np.cross(q-p,r-p)
    keep=np.linalg.norm(normals,axis=1)>1e-7
    f=f[keep]
    verts=np.unique(f)
    n=np.zeros_like(xyz)
    for k in range(3): np.add.at(n,f[:,k],unit(normals[keep]))
    entry=parts.setdefault('Filter thread',{}).setdefault(inner,[])
    entry.append((xyz[verts],unit(n[verts]),None,np.searchsorted(verts,f)))


thread()
lathe('Filter thread',rim,[(30.63,FRONT-3.23),(30.55,FRONT-3.5),(30.4,FRONT-3.61)])
lathe('Front baffle',inner,[(30.4,FRONT-3.61),(30.2,FRONT-3.78),(29.92,FRONT-3.78),(29.86,FRONT-3.71),(29.82,FRONT-3.63),(29.64,FRONT-3.63),(29.57,FRONT-3.78),
 (29.48,FRONT-3.87),(29.48,FRONT-4.22),(29.35,FRONT-4.26),(28.94,FRONT-4.26),(28.87,FRONT-4.22),(28.74,FRONT-4.21),(28.65,FRONT-4.26),(28.2,FRONT-4.26),
 (28.02,FRONT-4.40),(27.76,FRONT-4.56),(27.66,FRONT-4.64)])
lathe('Front baffle',black,[(27.66,FRONT-4.64),(27.66,FRONT-5.12),(26.25,FRONT-5.12),(26.12,FRONT-5.22)])
lathe('Front plate',bezel(),[(26.12,FRONT-5.22),(21.91,FRONT-5.22)],512,
       uv=lambda a,r,z:(.5-a/tau,np.full_like(a,(26.12-r)/4.21)))
lathe('Front baffle',inner,[(21.91,FRONT-5.22),(21.84,FRONT-5.29),(21.84,FRONT-5.36)])
for k in range(6):
    r=21.84-.65*k
    z=FRONT-5.36-.32*k
    lathe('Front baffle',groove,[(r,z),(r-.07,z-.15),(r-.15,z-.205),(r-.54,z-.25),(r-.65,z-.32)],256)
lathe('Front baffle',groove,[(17.94,FRONT-7.28),(17.57,FRONT-7.31),(17.4,FRONT-7.4),(17.31,FRONT-7.55),
       (16.41,FRONT-7.56),(16.16,FRONT-7.61),(16.04,FRONT-7.78)])
lathe('Cell shoulders',cell,[(16.04,FRONT-7.78),(15.98,FRONT-8.13),(15.82,FRONT-8.23),(15.82,FRONT-8.78)],256)


def cap(name,mid,r,z,sag,back=False):
    # Shallow spherical cap with continuous shading at all subdivisions.
    t=np.linspace(-pi,pi,129)
    radial=np.linspace(r,.035,16)[:,None]
    a=np.broadcast_to(t,(len(radial),len(t)))
    x,y=-np.sin(a),np.cos(a)
    h=z+sag*(1-(radial/r)**2)
    xyz=np.stack((x*radial,y*radial,np.broadcast_to(h,a.shape)),axis=2)
    d=2*sag*radial/(r*r)
    normals=unit(np.stack((x*d,y*d,np.ones_like(a)),axis=2))
    strip(name,mid,xyz,smooth=normals,flip=back)
    # Close the last 35-micron circle without coincident pole triangles.
    # A visible pinhole otherwise lets the inspector background show through.
    if not back:
        ring=xyz[-1,:-1]
        vertices=np.vstack((ring,[0.,0.,z+sag]))
        vectors=np.vstack((normals[-1,:-1],[0.,0.,1.]))
        ids=np.arange(len(ring))
        faces=np.column_stack((ids,(ids+1)%len(ring),np.full_like(ids,len(ring))))
        parts[name][mid].append((vertices,vectors,None,faces))


# Optical stack is visual, not a ray-tracing prescription.
cap('Cover glass',coating,16.00,FRONT-7.80,1.70)
cap('Front meniscus',frontglass,15.81,FRONT-8.8,2.58)
r=15.82
z=FRONT-8.78
for i,(stop,depth) in enumerate([(14.84,.88),(13.63,1.12),(12.98,.62),(11.43,1.5),(10.98,.48),(9.65,1.10),(8.09,1.14),(7.13,.73)]):
    lathe('Internal grooves',cell,[(r,z),(r-.06,z-depth*.37),(stop+.20,z-depth*.75),(stop+.14,z-depth*.89)],256)
    lathe('Cell shoulders',bevel if i%2==0 else rim,[(stop+.14,z-depth*.89),(stop+.08,z-depth),(stop,z-depth)],256)
    r,z=stop,z-depth
cap('Second surface',anti,10.95,FRONT-13.51,.49)
cap('Optical centre',insideglass,7.12,z-.02,1.10)
lathe('Iris liner',black,[(r,z),(7.13,z-.81),(6.82,z-1.06),(6.78,z-1.28),(5.86,z-1.63),
 (5.84,z-1.86),(5.61,z-1.91),(5.61,z-2.32),(5.34,z-2.5),(5.34,z-2.75)])
for k in range(7):
    u=np.linspace(0,1,24)
    blades=[]
    for v in np.linspace(0,1,5):
        a=(k+u)*tau/7+v*.65
        radius=5.47*(1-v)+v*(2.56+.39*(u-.5)**2)
        blades.append(np.stack((-radius*np.sin(a),radius*np.cos(a),np.full_like(a,z-2.84)-.09*u),axis=1))
    strip('Seven iris blades',iris,blades)
cap('Pupil',mat('Optical cavity',(2,2,3),.46,.08),2.66,z-4.05,.19)
lathe('Iris liner',black,[(2.56,z-2.94),(2.56,z-4.12)])
lathe('Rear flare trap',black,[(9,1),(9,14.1),(4.25,14.1),(4.25,16.7),(4.24,16.7)],flip=True)


def local_point(deg,r):
    a=radians(deg)
    return np.array([cos(a)*r,sin(a)*r])


def patch(name,mid,angle,z,levels):
    # Rounded rectangle on cylindrical barrel or rear contact plane.
    corners=[]
    for w,h,b,r in levels:
        outer=[]
        for k in range(4):
            a=np.linspace(k*pi/2,(k+1)*pi/2,6)
            x=(w*.5-b)*(1 if k in (0,3) else -1) + b*np.cos(a)
            y=(h*.5-b)*(1 if k<2 else -1) + b*np.sin(a)
            if name=='Contacts':
                c=radians(angle)
                outer.extend(np.column_stack((z*cos(c)-x*sin(c)+y*cos(c),z*sin(c)+x*cos(c)+y*sin(c),np.full_like(a,r))))
            else:
                c=radians(angle)+x/33.4
                outer.extend(np.column_stack((-r*np.sin(c),r*np.cos(c),z+y)))
        corners.append(np.array(outer+[outer[0]]))
    for a,b in zip(corners,corners[1:]):
        strip(name,mid,[a,b],wrap=True)
    # Close the remaining flat at the centre, visible on the painted line
    # and contact pads in macro views.
    border=corners[-1][:-1]
    xyz=np.vstack((border,border.mean(axis=0)))
    k=np.arange(len(border))
    f=np.column_stack((k,(k+1)%len(k),np.full_like(k,len(k))))
    a,b,c=xyz[f].transpose(1,0,2)
    n=np.tile(unit(np.cross(b-a,c-a).mean(axis=0)),(len(xyz),1))
    uv=None
    if 'normalTexture' in g['materials'][mid]:
        uv=np.column_stack((np.arctan2(-xyz[:,0],xyz[:,1])/tau+.5,-xyz[:,2]/13.1))
    parts[name][mid].append((xyz,n,uv,f))


def selector_surface(name,mid,levels,z=TRACK_Z,close=False):
    # Build concentric loops in the unrolled collar. The straight spans
    # follow the barrel, so a long flat slider never cuts across the tube.
    loops=[]
    for width,height,rad,r in levels:
        q=[]
        for k in range(4):
            theta=np.linspace(k*pi/2,(k+1)*pi/2,13)
            x=(width/2-rad)*(1 if k in (0,3) else -1)+rad*np.cos(theta)
            y=(height/2-rad)*(1 if k<2 else -1)+rad*np.sin(theta)
            if q:
                q.extend(np.linspace(q[-1],(x[0],y[0]),19)[1:-1])
            q.extend(zip(x,y))
        q.extend(np.linspace(q[-1],q[0],19)[1:])
        x,y=np.array(q).T
        a=radians(SELECTOR_ANGLE)+x/33.25
        loops.append(np.column_stack((-r*np.sin(a),r*np.cos(a),z+y)))
    if close:
        # Subdivide in the radial direction to keep the curved face smooth.
        for f in np.linspace(.87,.03,8):
            a=radians(SELECTOR_ANGLE)+f*x/33.25
            loops.append(np.column_stack((-r*np.sin(a),r*np.cos(a),z+y*f)))
    for a,b in zip(loops,loops[1:]):
        strip(name,mid,[a,b],wrap=True)
    if close:
        apex=np.array([-r*sin(radians(SELECTOR_ANGLE)),r*cos(radians(SELECTOR_ANGLE)),z])
        points=np.vstack((loops[-1][:-1],apex))
        k=np.arange(len(points)-1)
        faces=np.column_stack((k,(k+1)%len(k),np.full_like(k,len(k))))
        normals=unit(np.column_stack((points[:,:2],np.zeros(len(points)))))
        uv=None
        if 'normalTexture' in g['materials'][mid]:
            uv=np.column_stack((np.arctan2(-points[:,0],points[:,1])/tau+.5,-points[:,2]/13.1))
        parts[name][mid].append((points,normals,uv,faces))


# The lip is cut into the barrel. A continuous dark bed remains visible
# on both sides of the stepped thumb piece in either detent.
keytop=mat('Selector | satin key',(48,49,52),.40,.09,relief=.072)
bed=mat('Selector | moulded track',(44,46,50),.39,.10,relief=.15)
paddle=mat('Selector | moving plate',(45,46,51),.425,.12,relief=.05)
selector_surface('Selector recess',body,[(*SLOT,33.25),(5.16,9.1,.66,33.23),
                 (5.06,9.0,.61,33.17),(5.00,8.94,.58,33.08)])
selector_surface('Selector recess',black,[(5.00,8.94,.58,33.08),(4.98,8.92,.57,32.71),
                 (4.90,8.84,.54,32.61)],close=True)
selector_surface('Selector recess',bed,[(4.68,8.50,.46,32.62),(4.59,8.42,.44,32.71),
                 (4.47,8.28,.41,32.74)],close=True)

# Whole paddle travels. The indicator sits off-centre on a raised thumb
# pad. The stationary end of the well shows on the opposite side at AF.
plate_z=TRACK_Z-SELECTOR_TRAVEL/2
selector_surface('AF-MF slider',paddle,[(4.60,7.29,.47,32.79),(4.59,7.27,.45,33.04),
                 (4.55,7.24,.45,33.17),(4.41,7.12,.39,33.23),
                 (4.26,6.98,.36,33.25)],plate_z,True)
selector_surface('AF-MF slider',inner,[(4.25,2.39,.36,33.26),(4.28,2.36,.33,33.35),
                 (4.31,2.33,.32,33.48)],MF_Z)
selector_surface('AF-MF slider',keytop,[(4.31,2.33,.32,33.48),(4.25,2.29,.31,33.57),
                 (4.18,2.23,.30,33.65),(4.07,2.10,.28,33.69)],MF_Z,True)
selector_surface('AF-MF slider',white,[(3.40,1.08,.36,33.697),(3.34,1.02,.33,33.714)],MF_Z,True)
mount_dot=78.35
patch('Mount dot',red,mount_dot,4.68,[(2.11,2.09,1,33.26),(1.93,1.93,.93,33.41),(.1,.12,.035,33.49)])


# Rear mount. Index socket is cut through the annulus around the measured FP2 lock pin.
outer,inside=30.74,24.15
screws = [14,114,178,272]


def socket(cx,cy,angle,half,depth):
    # Join the circular recess to a sector of the flange without a coplanar decal.
    edge=np.linspace(-half,half,25)
    t=np.r_[edge,np.full(24,half),edge[-2::-1],np.full(24,-half)]+angle
    rho=np.r_[np.full(25,inside),np.linspace(inside,outer,25)[1:],np.full(24,outer),np.linspace(outer,inside,25)[1:]]
    a=np.arctan2(rho*np.cos(t)-cy,-rho*np.sin(t)-cx)
    def circle(r,z):
        return np.column_stack((cx+r*np.cos(a),cy+r*np.sin(a),np.full_like(a,z)))
    outside=np.column_stack((-rho*np.sin(t),rho*np.cos(t),np.zeros_like(t)))
    strip('Flange',silver,[outside,circle(1.68,0)],wrap=True)
    bore=1.39 if depth>1 else 1.59
    strip('Flange',nickel,[circle(1.68,0),circle(bore,.09),circle(bore,depth)],wrap=True)
    strip('Flange',black,[circle(bore,depth),circle(.025,depth)],wrap=True)


holes = [(-21.2194,-17.8052,1.28)]+[(*local_point(i,27.7),.45) for i in screws]
arcs = sorted((atan2(-x,y)%tau,x,y,d) for x,y,d in holes)
half=.079
for i,(t,x,y,d) in enumerate(arcs):
    socket(x,y,t,half,d)
    end=arcs[i+1][0] if i+1<len(arcs) else arcs[0][0]+tau
    lathe('Flange',silver,[(inside,0),(outer,0)],int(60*(end-t)),(t+half,end-half))
lathe('Flange',silver,[(outer,0),(31,.18),(31,.55),(31.14,.63),(31.16,.70),(31,1.4),(30.82,1.53),(30,1.53)])
# The FP2 exterior STEP leaves no undercut behind its four mount lands.
# Keep the entire lug swept radius below the 24.40 mm throat. The narrowed
# root preserves visible lug relief; this is a visual fit, not a locking CAD.
neck=23.20
lathe('Flange',nickel,[(23.10,-4.60),(neck,-4.48),(neck,-1.93),
 (23.24,-1.82),(23.87,-1.37),(inside,-1.12),(inside,0)])
lathe('Seal',black,[(31.15,.71),(31.47,.91),(31.53,1.15),(31.47,1.36),(31,1.5)])
# The body pin is 130 degrees from +Y in the local lens frame. These
# four entry sectors are measured from +X before the clockwise turn.
entry=130.-mount_dot
section=[(neck,-4.28),(24.06,-4.28),(24.29,-4.05),
         (24.29,-2.31),(24.08,-2.11),(neck,-2.11)]
for x,y in [(12,45),(111,143),(192,224),(282,315)]:
    arc=(radians(x-90-entry),radians(y-90-entry))
    lathe('Bayonet',silver,section,27,arc)
    for end,flip in [(arc[0],False),(arc[1],True)]:
        wall=np.array([[-sin(end)*q,cos(end)*q,z] for q,z in section])
        # End faces split at the two chamfers.
        side=np.array([wall[[0,1,2]],wall[[5,4,3]]])
        strip('Bayonet',nickel,side,flip=flip)
lathe('Rear flange',silver,[(22.8,-4.6),(22.90,-4.6),(22.93,-4.56),
 (22.96,-4.56),(22.99,-4.6),(23.10,-4.6)])
lathe('Rear baffle',black,[(22.8,-4.6),(22.8,-4.18),(19.97,-4.18),(19.97,-4.34),(17.8,-4.34),
 (17.8,-3.85),(16.4,-3.85),(16.4,-3.28),(15.6,-3.28),(15.6,-2.73),(14.8,-2.73),(14.8,-2.1),
 (14,-2.1),(14,-1.55),(13.3,-1.55),(13.3,-.96),(12.5,-.96),(12.5,1.2),(9.01,1.2)],flip=True)
for i in range(10):
    patch('Contacts',gold,61.65+6.3*i,21.25,[(1.5,2.13,.22,-4.18),(1.43,2.03,.2,-4.25),(.16,.17,.04,-4.25)])
cap('Rear optic',coated_glass('Rear coating',(18,29,29),.105,.57,1.59,.73,1.36,410,[.76,1,.88]),12.49,.97,-1.1,True)
for angle in [30,148,226,318]:
    centre=local_point(angle,18.72)
    lathe('Retainer screws',inner,[(.038,-4.48),(.79,-4.48),(.86,-4.41),(.86,-4.34)],28,center=centre)
    for t in [0,pi/2]:
        direction=t+radians(angle)
        axis=np.array([cos(direction),sin(direction),0])
        axis2=np.array([-sin(direction),cos(direction),0])
        c=np.r_[centre,-4.493-.002*t]
        strip('Retainer screws',black,[[c+i*axis+j*axis2 for i in (-.59,.59)] for j in (.125,-.125)])
for ang in screws:
    ctr=local_point(ang,27.7)
    lathe('Flange screws',nickel,[(.03,.12),(1.33,.12),(1.54,.24),(1.54,.44)],36,center=ctr)
    for t in [0,pi/2]:
        # Cross recess in the screw heads.
        direction=t+radians(ang)
        axis=np.array([cos(direction),sin(direction),0])
        axis2=np.array([-sin(direction),cos(direction),0])
        c=np.r_[ctr,.108-.002*t]
        strip('Flange screws',black,[[c+i*axis+j*axis2 for i in (-.95,.95)] for j in (.19,-.19)])
save()
