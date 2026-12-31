"""Studio GLBs: flange fit, bayonet travel and independent moving rings."""
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools/model'))
from parts import ROOT, read_glb, attr


def mount(path, offset, contact):
    doc, data = read_glb(path.read_bytes())
    triangles, names, contacts = [], [], []
    for mesh in doc['meshes']:
        for p in mesh['primitives']:
            xyz = attr(doc, data, p['attributes']['POSITION'])*1000 - offset
            if doc['materials'][p['material']]['name'] == contact:
                contacts.append(xyz)
            tri = xyz[attr(doc, data, p['indices']).reshape(-1, 3)]
            # The two models overlap only between the lens tail and the lock pin tip.
            keep = (tri[:, :, 2].max(1) >= -4.61) & (tri[:, :, 2].min(1) <= 1.1)
            triangles.append(tri[keep])
            names.extend([mesh['name']]*keep.sum())
    return np.concatenate(triangles), np.array(names), np.concatenate(contacts)


def candidates(a, b):
    # Split the larger set along its longest axis and prune disjoint bounding boxes.
    lo, hi = [t.min(1) for t in (a, b)], [t.max(1) for t in (a, b)]

    def pairs(x, y, side):
        use = ((hi[1-side][y] >= lo[side][x].min(0)) &
               (lo[1-side][y] <= hi[side][x].max(0))).all(1)
        y = y[use]
        if not len(y):
            return
        if len(x)*len(y) <= 1024:
            i, j = (y, x) if side else (x, y)
            u, v = np.where(((hi[0][i, None] >= lo[1][j]) & (lo[0][i, None] <= hi[1][j])).all(2))
            yield np.column_stack((i[u], j[v]))
            return
        if len(x) < len(y):
            x, y, side = y, x, 1-side
        centres = lo[side][x] + hi[side][x]
        order = centres[:, np.ptp(centres, axis=0).argmax()].argsort()
        for part in np.array_split(x[order], 2):
            yield from pairs(part, y, side)

    return np.concatenate(list(pairs(np.arange(len(a)), np.arange(len(b)), 0))).T


def crosses(a, b):
    # Segment / triangle intersection. Allow coplanar seating and end contacts.
    def dot(x, y):
        return np.einsum('ij,ij->i', x, y)
    e, f = b[:, 1]-b[:, 0], b[:, 2]-b[:, 0]
    hit = np.zeros(len(a), bool)
    for k in range(3):
        d = a[:, k]-a[:, k-1]
        h = np.cross(d, f)
        det = dot(e, h)
        inv = np.divide(1, det, out=np.zeros_like(det), where=np.abs(det)>1e-6)
        s = a[:, k-1]-b[:, 0]
        q = np.cross(s, e)
        u, v, t = dot(s, h)*inv, dot(d, q)*inv, dot(f, q)*inv
        hit |= (u>=0) & (v>=0) & (u+v<=1) & (t>1e-4) & (t<1-1e-4)
    return hit



def check_motion(path):
    """Bound every rotating triangle in radius and height about local +Z.

    The projection on the direction of the triangle centre gives a lower
    bound on radius even on the interior of an edge. Round out to microns.
    Rotation cannot change these bounds. Axial closing gaps vary linearly
    between poses, so checking the minimum relative offset covers the sweep.
    """
    doc, data = read_glb(path.read_bytes())
    nodes = doc['nodes']
    group = {n['name']: n for n in nodes if 'children' in n}
    zoom = group['ZoomRing']['extras']
    angle, front, middle = zoom['retractedPose']
    assert angle == zoom['parkedAngle'] < 0
    assert front == zoom['parkedTravel'] < middle < 0
    assert middle == group['MiddleSleeve']['extras']['parkedTravel']
    stops = zoom['scaleStops']
    assert [row[0] for row in stops] == [180, 200, 240, 280, 350, 400]
    assert [row[3] for row in stops] == [0, 41, 87, 130, 194, 236]
    assert all(a[1] < b[1] for a, b in zip(stops, stops[1:]))
    assert zoom['zoomMarks'] == [s[:3] for s in stops if s[0] != 200]
    assert {nodes[k]['name'] for k in group['FocusRing']['children']} == {'Focus', 'Focus flutes'}

    def bounds(name):
        rows = []
        for k in group[name]['children']:
            node = nodes[k]
            if 'mesh' not in node:
                continue
            for p in doc['meshes'][node['mesh']]['primitives']:
                xyz = attr(doc, data, p['attributes']['POSITION']).astype(float)*1000
                t = xyz[attr(doc, data, p['indices']).reshape(-1, 3)]
                xy = t[:, :, :2]
                axis = xy.mean(axis=1, keepdims=True)
                axis /= np.maximum(np.linalg.norm(axis, axis=2, keepdims=True), 1e-12)
                low = (xy*axis).sum(axis=2).min(axis=1)
                high = np.linalg.norm(xy, axis=2).max(axis=1)
                rows.append(np.column_stack([low, high, t[:, :, 2].min(1), t[:, :, 2].max(1)]))
        scale = np.array([-1000, 1000, -1000, 1000])
        return np.unique(np.ceil(np.vstack(rows)*scale), axis=0)/scale

    shell = bounds('S-R1840')
    focus, ring = bounds('FocusRing'), bounds('ZoomRing')
    tube, head = bounds('MiddleSleeve'), bounds('Extension')
    assert abs(head[:, 3].max()+front-40.9) < .002
    assert abs(2*ring[:, 1].max()-67.9) < .003
    assert np.allclose(group['FocusRing']['extras']['gripRangeMm'], [28.18, 34.13])
    assert min(ring[:, 0].min(), focus[:, 0].min()) > tube[:, 1].max()
    ratio = group['MiddleSleeve']['extras']['travelRatio']
    poses = [(s[2], s[2]*ratio) for s in stops] + [(front, middle)]
    offsets = [z for z, _ in poses]

    def gap(a, b, offset=0):
        # A must stay forward of B wherever their radial ranges coincide.
        candidates = a[a[:, 2] + offset <= b[:, 3].max()]
        for lo, hi, z, _ in candidates:
            below = b[(b[:, 0] <= hi) & (b[:, 1] >= lo), 3]
            assert not len(below) or z+offset > below.max(), (lo, hi, z, offset)

    gap(focus, ring)
    gap(focus, shell)
    gap(ring, shell)
    gap(tube, shell, min(m for _, m in poses))
    gap(head, tube, min(z-m for z, m in poses))
    for part in (focus, ring, shell):
        gap(head, part, min(offsets))
    print(f'PASS {len(stops)} marks, independent rings, parked at {angle} deg / 40.9 mm')


def check_mounting(body, names, lens):
    # Both models use +Y as the index direction and +Z out of the camera.
    # Compare the actual red dot with the centre of the locking pin.
    _, _, dot = mount(ROOT/'lens/S-R1840.glb', [0., 0., 0.], 'Alignment enamel')
    pin = names == 'MOUNT_PIN'

    def azimuth(points):
        angles = np.degrees(np.arctan2(-points[..., 0], points[..., 1]))
        return (angles.min()+angles.max())/2

    entry = float(azimuth(body[pin])-azimuth(dot))
    assert abs(entry-51.65) < .01, entry
    assert lens[:, :, 2].min()+5 > body[~pin, :, 2].max()

    def check(angle, lift, retract):
        cs, sn = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        moved = lens @ [[cs, sn, 0], [-sn, cs, 0], [0, 0, 1]] + [0, 0, lift]
        camera = body.copy()
        camera[pin, :, 2] -= retract
        i, j = candidates(camera, moved)
        hits = crosses(camera[i], moved[j]) | crosses(moved[j], camera[i])
        assert not hits.any(), (angle, lift, retract, hits.sum())

    # Installation and removal run the same path in opposite directions.
    # During insertion the protruding pin must follow the advancing flange.
    for lift in (4.5, 3.5, 2.5, 1.5, 1.1, .9, .6, .3, 0.):
        check(entry, lift, max(0, 1.1-lift))
    for angle in np.linspace(entry, 0., 29)[1:]:
        check(angle, 0., 1.1)
    for retract in (.8, .4, 0.):
        check(0., 0., retract)
    print(f'PASS aligned at {entry:.2f} deg, axial insertion, seated rotation and pin return')


if __name__ == '__main__':
    body, bn, pins = mount(ROOT/'assets/model.glb', [15.25, -.45, 21.355], 'Gold contacts')
    lens, ln, pads = mount(ROOT/'lens/S-R1840.glb', [0., 0., 0.], 'Gilded contacts')
    i, j = candidates(body, lens)
    hit = crosses(body[i], lens[j]) | crosses(lens[j], body[i])
    assert not hit.any(), set(zip(bn[i[hit]], ln[j[hit]]))

    tips = np.unique(pins[pins[:, 2]>-4.251].round(4), axis=0)[::-1]
    faces = pads[pads[:, 2]<-4.249]
    angles = np.degrees(np.arctan2(faces[:, 1], faces[:, 0]))
    groups = np.split(faces[angles.argsort()], np.where(np.diff(np.sort(angles))>2)[0]+1)
    centres = np.array([(p.min(0)+p.max(0))/2 for p in groups])
    assert tips.shape == centres.shape == (10, 3)
    error = np.linalg.norm(tips-centres, axis=1).max()
    assert error < .01, error
    print(f'PASS {len(i)} triangle pairs, 10 contacts. Largest centre offset {error:.4f} mm')
    check_motion(ROOT/'lens/S-R1840.glb')
    check_mounting(body, bn, lens)
