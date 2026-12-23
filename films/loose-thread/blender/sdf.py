"""Small signed-distance-field modelling kit that runs inside Blender (numpy + openvdb).

Every garment / body part is a list of tagged primitives. The same primitives give the
surface, the exact normals, the ambient occlusion and the skin weights, so a character
is fully described by a few dozen lines of numbers.
"""
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import openvdb as vdb

EPS = 1e-9


def v(*a):
    return np.array(a, dtype=np.float64)


def norm(a):
    a = np.asarray(a, dtype=np.float64)
    return a / (np.linalg.norm(a) + EPS)


def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def smax(a, b, k):
    return -smin(-a, -b, k)


# ---------------------------------------------------------------- primitives
def sphere(c, r):
    c = np.asarray(c, float)
    return lambda p: np.linalg.norm(p - c, axis=1) - r


def ellipsoid(c, r, R=None):
    c = np.asarray(c, float)
    r = np.asarray(r, float)

    def f(p):
        q = p - c
        if R is not None:
            q = q @ R
        k0 = np.linalg.norm(q / r, axis=1)
        k1 = np.linalg.norm(q / (r * r), axis=1) + EPS
        return np.where(k0 < 1e-4, -r.min(), k0 * (k0 - 1.0) / k1)
    return f


def rcone(a, b, r1, r2):
    """Round cone between two points."""
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    ba = b - a
    l2 = ba @ ba
    rr = r1 - r2
    a2 = max(l2 - rr * rr, 1e-9)
    il2 = 1.0 / l2

    def f(p):
        pa = p - a
        y = pa @ ba
        z = y - l2
        q = pa * l2 - ba * y[:, None]
        x2 = np.einsum('ij,ij->i', q, q)
        y2 = y * y * l2
        z2 = z * z * l2
        k = np.sign(rr) * rr * rr * x2
        d3 = (np.sqrt(x2 * a2 * il2) + y * rr) * il2 - r1
        d1 = np.sqrt(x2 + z2) * il2 - r2
        d2 = np.sqrt(x2 + y2) * il2 - r1
        return np.where(np.sign(z) * a2 * z2 > k, d1, np.where(np.sign(y) * a2 * y2 < k, d2, d3))
    return f


def ribbon(pts, widths, thick, out):
    """Flattened tapered sweep (hair locks, straps, lapels). `out` = outward normal per point."""
    pts = [np.asarray(q, float) for q in pts]
    n = len(pts)
    outs = [norm(o) for o in out]
    th = thick if hasattr(thick, '__len__') else [thick] * n
    cc = np.mean(pts, axis=0)
    rad = max(np.linalg.norm(q - cc) for q in pts) + max(max(widths), max(th))

    def f(p):
        # far from this clump the bounding sphere is a good enough lower bound
        far = np.linalg.norm(p - cc, axis=1) - rad
        near = far < .012
        out_ = np.maximum(far, .012)
        if near.any():
            out_[near] = exact(p[near])
        return out_

    def exact(p):
        best = np.full(len(p), 1e9)
        for i in range(n - 1):
            a, b = pts[i], pts[i + 1]
            ab = b - a
            L2 = ab @ ab + EPS
            t = np.clip((p - a) @ ab / L2, 0, 1)
            q = p - (a + ab * t[:, None])
            T = ab / np.sqrt(L2)
            N = outs[i][None, :] * (1 - t[:, None]) + outs[i + 1][None, :] * t[:, None]
            N = N - (N @ T)[:, None] * T
            N /= (np.linalg.norm(N, axis=1, keepdims=True) + EPS)
            S = np.cross(np.broadcast_to(T, N.shape), N)
            w = widths[i] * (1 - t) + widths[i + 1] * t
            h = th[i] * (1 - t) + th[i + 1] * t
            s = np.einsum('ij,ij->i', q, S) / w
            m = np.einsum('ij,ij->i', q, N) / h
            u = (q @ T) / h
            k = np.sqrt(s * s + m * m + u * u)
            k1 = np.sqrt((s / w) ** 2 + (m / h) ** 2 + (u / h) ** 2) + EPS
            d = np.where(k < 1e-3, -np.minimum(w, h), k * (k - 1) / k1)
            best = np.minimum(best, d)
        return best
    return f


def box(c, half, r=0.0, R=None):
    c = np.asarray(c, float)
    half = np.asarray(half, float) - r

    def f(p):
        q = p - c
        if R is not None:
            q = q @ R
        q = np.abs(q) - half
        return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(axis=1), 0) - r
    return f


def torus(c, R0, r, axis=(0, 1, 0), sx=1.0, sz=1.0):
    c = np.asarray(c, float)
    ax = norm(axis)
    h = norm(np.cross(ax, [0, 0, 1])) if abs(ax[2]) < .9 else v(1, 0, 0)
    g = np.cross(h, ax)

    def f(p):
        q = p - c
        y = q @ ax
        x = (q @ h) / sx
        z = (q @ g) / sz
        m = np.sqrt(x * x + z * z) - R0
        return np.sqrt(m * m + y * y) - r
    return f


def loft(keys, n=2.0, axis_x=0.0, capk=0.01):
    """Vertical loft. keys = [(y, rx, rz, cz), ...] sorted by y. Superellipse exponent n."""
    K = np.array(keys, float)
    ys = K[:, 0]
    # monotone-ish cubic through the control rows
    m = np.zeros_like(K)
    m[1:-1] = (K[2:] - K[:-2]) / (ys[2:] - ys[:-2])[:, None]
    m[0] = (K[1] - K[0]) / (ys[1] - ys[0])
    m[-1] = (K[-1] - K[-2]) / (ys[-1] - ys[-2])

    def f(p):
        y = np.clip(p[:, 1], ys[0], ys[-1])
        i = np.clip(np.searchsorted(ys, y, side='right') - 1, 0, len(ys) - 2)
        h = ys[i + 1] - ys[i]
        t = (y - ys[i]) / h
        t2, t3 = t * t, t * t * t
        a = (2 * t3 - 3 * t2 + 1)[:, None] * K[i] + ((t3 - 2 * t2 + t) * h)[:, None] * m[i] \
            + (-2 * t3 + 3 * t2)[:, None] * K[i + 1] + ((t3 - t2) * h)[:, None] * m[i + 1]
        rx, rz, cz = np.maximum(a[:, 1], 1e-3), np.maximum(a[:, 2], 1e-3), a[:, 3]
        x = np.abs(p[:, 0] - axis_x) / rx
        z = np.abs(p[:, 2] - cz) / rz
        k0 = (x ** n + z ** n) ** (1.0 / n)
        k1 = np.sqrt((x / rx) ** 2 + (z / rz) ** 2) + EPS
        d = np.where(k0 < 1e-3, -np.minimum(rx, rz), k0 * (k0 - 1) / k1)
        cap = np.maximum(ys[0] - p[:, 1], p[:, 1] - ys[-1])
        return smax(d, cap, capk)
    return f


def halfspace(point, normal):
    n = norm(normal)
    c = np.asarray(point, float)
    return lambda p: (p - c) @ n


def offset(f, r):
    return lambda p: f(p) - r


def shell(f, t):
    return lambda p: np.abs(f(p)) - t


def mirror(c):
    return np.asarray(c, float) * v(-1, 1, 1)


def rot(axis, deg):
    a = norm(axis)
    t = np.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


# ---------------------------------------------------------------- parts
class Part:
    """One garment / body part: smooth boolean list with bone tags."""

    def __init__(self, name, color, mat=0, spec=0.0, h=0.006, wk=70.0, paint=None):
        self.name, self.color, self.mat, self.spec, self.h, self.wk = name, color, mat, spec, h, wk
        self.ops = []
        self.disp = None
        self.fixed = None          # rigid bone
        self.paint = paint         # optional fn(p, n) -> colours

    def add(self, f, bone, k=0.02):
        self.ops.append(('u', f, bone, k))
        return self

    def cut(self, f, k=0.004):
        self.ops.append(('s', f, None, k))
        return self

    def keep(self, f, k=0.004):
        self.ops.append(('i', f, None, k))
        return self

    def hollow(self, t):
        self.ops.append(('h', None, None, t))
        return self

    def eval(self, p):
        d = None
        for op, f, _, k in self.ops:
            if op == 'u':
                e = f(p)
                d = e if d is None else smin(d, e, k)
            elif op == 's':
                d = smax(d, -f(p), k)
            elif op == 'i':
                d = smax(d, f(p), k)
            elif op == 'h':
                d = np.abs(d) - k
        if self.disp is not None:
            d = d + self.disp(p)
        return d

    def grad(self, p, e=0.0012):
        """Tetrahedral differences: four samples instead of six."""
        g = np.zeros_like(p)
        for k in ((1, -1, -1), (-1, -1, 1), (-1, 1, -1), (1, 1, 1)):
            k = np.array(k, float)
            g += _eval_chunks(self.eval, p + k * e)[:, None] * k
        return g / (4 * e)

    def weights(self, p, bones):
        W = np.zeros((len(p), len(bones)))
        if self.fixed is not None:
            W[:, bones[self.fixed]] = 1
            return W
        acc = {}
        for op, f, b, _ in self.ops:
            if op != 'u':
                continue
            d = f(p)
            acc[b] = np.minimum(acc[b], d) if b in acc else d
        D = np.stack(list(acc.values()), 1)
        D = D - D.min(axis=1, keepdims=True)
        E = np.exp(-self.wk * D)
        for i, b in enumerate(acc):
            W[:, bones[b]] += E[:, i]
        return W


_POOL = ThreadPoolExecutor(max_workers=3)


def _eval_chunks(f, P, chunk=24000):
    """numpy drops the GIL inside big ufuncs, so cache-sized chunks on a few threads pay off."""
    out = np.empty(len(P))

    def run(i):
        out[i:i + chunk] = f(P[i:i + chunk])
    list(_POOL.map(run, range(0, len(P), chunk)))
    return out


def mesh_part(part, lo, hi, h=None, block=12):
    """Block-sparse sampling, openvdb meshing, then Newton projection on the true surface."""
    h = h or part.h
    lo = np.asarray(lo, float)
    hi = np.asarray(hi, float)
    nb = np.ceil((hi - lo) / (h * block)).astype(int)
    dims = nb * block
    gx, gy, gz = np.meshgrid(*[np.arange(n) for n in nb], indexing='ij')
    B = np.stack([gx.ravel(), gy.ravel(), gz.ravel()], 1)
    C = lo + (B + 0.5) * block * h
    dc = _eval_chunks(part.eval, C)
    act = np.abs(dc) < block * h * 0.95 * 1.25
    vol = np.empty(dims, np.float32)
    # inactive blocks keep a constant sign
    sg = np.sign(dc).reshape(nb) * 3 * h
    vol[:] = np.repeat(np.repeat(np.repeat(sg, block, 0), block, 1), block, 2)
    off = np.stack(np.meshgrid(*[np.arange(block)] * 3, indexing='ij'), -1).reshape(-1, 3)
    A = B[act] * block
    I = (A[:, None, :] + off[None]).reshape(-1, 3)
    vals = _eval_chunks(part.eval, lo + I * h)
    vol[I[:, 0], I[:, 1], I[:, 2]] = np.clip(vals, -3 * h, 3 * h)
    g = vdb.FloatGrid(3 * h)
    g.copyFromArray(vol)
    pts, quads = g.convertToQuads(0.0)
    P = np.asarray(pts, float) * h + lo
    Q = np.asarray(quads, np.int64)[:, ::-1]
    for _ in range(3):
        d = _eval_chunks(part.eval, P)
        G = part.grad(P)
        g2 = np.einsum('ij,ij->i', G, G) + 1e-3
        step = np.clip(d / g2, -h, h)[:, None] * G
        P = P - step * 0.9
    G = part.grad(P, e=max(0.0016, h * 0.35))
    N = G / (np.linalg.norm(G, axis=1, keepdims=True) + EPS)
    # triangulate along the shorter diagonal and drop slivers
    a, b, c, d_ = P[Q[:, 0]], P[Q[:, 1]], P[Q[:, 2]], P[Q[:, 3]]
    s = np.linalg.norm(a - c, axis=1) <= np.linalg.norm(b - d_, axis=1)
    T = np.where(s[:, None], Q[:, [0, 1, 2, 0, 2, 3]], Q[:, [0, 1, 3, 1, 2, 3]]).reshape(-1, 3)
    # orient by the gradient
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    flip = np.einsum('ij,ij->i', fn, N[T[:, 0]] + N[T[:, 1]] + N[T[:, 2]]) < 0
    T[flip] = T[flip][:, ::-1]
    area = np.linalg.norm(fn, axis=1)
    T = T[area > 1e-12]
    return P, N, T
