"""Static fit of the two Studio GLBs. Checks a seated lens, not insertion motion."""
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
