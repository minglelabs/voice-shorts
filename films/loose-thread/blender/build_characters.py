"""blender -b --factory-startup -P blender/build_characters.py -- [names...]"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import characters as C          # noqa: E402
from sdf import mesh_part, _eval_chunks  # noqa: E402

OUT = os.path.join(HERE, '..', 'assets', 'chars')
os.makedirs(OUT, exist_ok=True)


TINT = {'tintA': 1, 'tintB': 2, 'tintB2': 2, 'tintC': 3}


def build(name):
    t0 = time.time()
    F = C.CAST[name]()
    parts = F.parts
    J = F.J
    xs = max(J['middle4L'][0], J['index4L'][0]) + .06
    lo_all, hi_all = np.array([-xs, -.02, -.34]), np.array([xs, F.H + .10, .34])

    def union(p):
        d = None
        for q in parts:
            e = q.eval(p)
            d = e if d is None else np.minimum(d, e)
        return d

    VP, VN, VC, VM, VW, VI, TR = [], [], [], [], [], [], []
    base = 0
    info = []
    for q in parts:
        P, N, T = mesh_part(q, lo_all, hi_all)
        if len(P) == 0:
            print('  EMPTY', name, q.name)
            continue
        W = q.weights(P, C.BI)
        fx = (F.weights_fix or {}).get(q.name)
        if fx:
            W = fx(P, W, C.BI)
        # ambient occlusion straight from the distance field
        occ = np.zeros(len(P))
        tot = 0
        for s, w in ((.010, .30), (.026, .30), (.060, .25), (.120, .15)):
            d = _eval_chunks(union, P + N * s)
            occ += w * np.clip((s - d) / s, 0, 1)
            tot += w
        ao = 1 - np.clip(occ / tot, 0, 1)
        idx = np.argsort(-W, axis=1)[:, :4]
        w4 = np.take_along_axis(W, idx, 1)
        w4 /= w4.sum(1, keepdims=True) + 1e-9
        col = np.repeat(np.asarray(q.color, float)[None], len(P), 0)
        VP.append(P); VN.append(N)
        VC.append(np.concatenate([np.sqrt(np.clip(col, 0, 1)), ao[:, None]], 1))
        VM.append(np.stack([np.full(len(P), q.mat), np.full(len(P), int(q.spec * 255)), np.full(len(P), parts.index(q)), np.full(len(P), TINT.get(q.name, 0))], 1))
        VW.append(w4); VI.append(idx); TR.append(T + base)
        info.append([q.name, len(P), len(T)])
        base += len(P)
    P = np.concatenate(VP).astype('<f4')
    N = np.concatenate(VN)
    n8 = np.concatenate([np.clip(np.round(N * 127), -127, 127), np.zeros((len(N), 1))], 1).astype('i1')
    c8 = np.clip(np.round(np.concatenate(VC) * 255), 0, 255).astype('u1')
    m8 = np.concatenate(VM).astype('u1')
    w = np.concatenate(VW)
    w8 = np.clip(np.round(w * 255), 0, 255).astype(int)
    w8[:, 0] += 255 - w8.sum(1)
    w8 = np.clip(w8, 0, 255).astype('u1')
    i8 = np.concatenate(VI).astype('u1')
    T = np.concatenate(TR).astype('<u4')
    blob = P.tobytes() + n8.tobytes() + c8.tobytes() + m8.tobytes() + i8.tobytes() + w8.tobytes() + T.tobytes()
    with open(os.path.join(OUT, name + '.bin'), 'wb') as f:
        f.write(blob)
    meta = dict(name=name, verts=len(P), tris=len(T), H=F.H, headCenter=list(map(float, F.hc)), headK=F.headk, bones=C.BONES,
                joints={k: [round(float(x), 5) for x in J[k]] for k in J}, parts=info, cloth=F.cloth)
    json.dump(meta, open(os.path.join(OUT, name + '.json'), 'w'))
    print(f'{name}: {len(P)} verts {len(T)} tris {time.time() - t0:.1f}s', info, flush=True)


if __name__ == '__main__':
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    for n in argv or C.CAST:
        build(n)
