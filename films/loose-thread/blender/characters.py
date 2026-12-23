"""Original cast of LOOSE THREAD, described as tagged signed-distance primitives."""
import numpy as np
from sdf import *

FINGERS = ['thumb', 'index', 'middle', 'ring', 'pinky']
BONES = ['hips', 'spine', 'chest', 'neck', 'head']
for s in 'LR':
    BONES += [b + s for b in ('clav', 'upArm', 'foreArm', 'foreTwist', 'hand')]
    BONES += [f'{f}{i}{s}' for f in FINGERS for i in (1, 2, 3)]
    BONES += [b + s for b in ('thigh', 'shin', 'foot', 'toe')]
BONES += ['hairF', 'hairL', 'hairR', 'hairB', 'jaw']
BI = {b: i for i, b in enumerate(BONES)}

# material ids understood by the shader
M_CLOTH, M_SKIN, M_FACE, M_HAIR, M_LEATHER, M_METAL, M_LINEN, M_RUBBER = range(8)


def hexc(h):
    h = h.lstrip('#')
    c = np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)   # to linear


class Fig:
    """Joint layout for one body. All sizes in metres, +z is forward, +x is the body's left."""

    def __init__(s, H=1.74, female=True, shoulder=0.158, hipw=0.085, leg=1.0, armk=1.0, headk=1.0, build=1.0, sole=0.03):
        k = H / 1.74
        s.H, s.k, s.female, s.build, s.headk = H, k, female, build, headk
        J = s.J = {}
        hy = 0.965 * k * leg + sole * 0.4
        up = (H - hy) / (1.74 - 0.977)
        s.hy, s.up = hy, up
        Y = lambda y: hy + (y - 0.965) * up
        s.Y = Y
        J['hips'] = v(0, hy, 0)
        J['spine'] = v(0, Y(1.065), 0.004)
        J['chest'] = v(0, Y(1.205), 0.0)
        J['neck'] = v(0, Y(1.440), -0.018)
        J['head'] = v(0, Y(1.525), -0.004)
        s.hc = v(0, Y(1.525) + 0.100 * headk, 0.014)        # centre of the skull
        d = norm([0.669, -0.743, 0.0])
        s.ad = d
        ua, fa = 0.262 * k * armk, 0.236 * k * armk
        for side, sx in (('L', 1), ('R', -1)):
            m = v(sx, 1, 1)
            D = d * m
            J['clav' + side] = v(0.022, Y(1.415), 0.004) * m
            sh = v(shoulder, Y(1.400), -0.012) * m
            J['upArm' + side] = sh
            J['foreArm' + side] = sh + D * ua + v(0, 0, -0.004)
            J['foreTwist' + side] = J['foreArm' + side] + D * fa * 0.55 + v(0, 0, 0.004)
            J['hand' + side] = J['foreArm' + side] + D * fa + v(0, 0, 0.008)
            w = J['hand' + side]
            X = D                                   # along the fingers
            Yb = norm(v(0.743, 0.669, 0) * m)       # back of the hand
            Z = v(0, 0, 1.0)                        # thumb side
            hk = k * (0.94 if female else 1.04)
            s.hk = hk
            F = lambda a, b, c: w + (X * a + Yb * b + Z * c) * hk
            base = {'index': (0.088, .002, .027), 'middle': (0.092, .004, .009),
                    'ring': (0.087, .002, -.009), 'pinky': (0.078, -.001, -.025)}
            lens = {'index': (.040, .025, .020), 'middle': (.044, .028, .021),
                    'ring': (.040, .026, .020), 'pinky': (.031, .020, .017)}
            spread = {'index': .06, 'middle': .0, 'ring': -.05, 'pinky': -.12}
            for f in base:
                a, b, c = base[f]
                p = np.array([a, b, c])
                dirv = norm([1, -0.10, spread[f]])
                for i, L in enumerate(lens[f]):
                    J[f'{f}{i + 1}{side}'] = F(*p)
                    p = p + dirv * L
                J[f'{f}4{side}'] = F(*p)
            p = np.array([.022, -.008, .024])
            dirv = norm([.72, -.30, .62])
            for i, L in enumerate((.040, .032, .025)):
                J[f'thumb{i + 1}{side}'] = F(*p)
                p = p + dirv * L
                dirv = norm(dirv + v(.25, 0, -.12))
            J[f'thumb4{side}'] = F(*p)
            J['thigh' + side] = v(hipw, hy - 0.042 * k, 0.0) * m
            J['shin' + side] = v(hipw + .006, 0.505 * k * leg + sole * .5, 0.012) * m
            J['foot' + side] = v(hipw + .012, 0.078 * k + sole, -0.022) * m
            J['toe' + side] = v(hipw + .020, 0.022 * k + sole, 0.105 * k) * m
        for b, off in (('hairF', (0, .085, .05)), ('hairL', (.06, .06, 0)), ('hairR', (-.06, .06, 0)), ('hairB', (0, .05, -.06))):
            J[b] = s.hc + v(*off) * headk
        J['jaw'] = s.hc + v(0, -.03, 0) * headk


# ---------------------------------------------------------------- body pieces
def hand_part(F, color, mat=M_SKIN, long=1.0, thick=1.0, spec=.12, name='hands'):
    P = Part(name, color, mat, spec, h=0.0030, wk=170)
    J, k = F.J, F.hk * thick
    for S in 'LR':
        sx = 1 if S == 'L' else -1
        w = J['hand' + S]
        X = F.ad * v(sx, 1, 1)
        Yb = norm(v(0.743 * sx, 0.669, 0))
        Z = v(0, 0, 1.)
        R = np.stack([X, Yb, Z], 1)
        P.add(rcone(w - X * .03, w + X * .012, .0225 * k, .0215 * k), 'hand' + S, .02)
        P.add(ellipsoid(w + (X * .050 + Yb * .000) * F.hk, v(.052, .0165, .0385) * k, R), 'hand' + S, .02)
        P.add(rcone(w + (X * .030 - Yb * .006 + Z * .020) * F.hk, w + (X * .055 - Yb * .006 + Z * .026) * F.hk, .016 * k, .012 * k), 'hand' + S, .014)
        for f in FINGERS:
            r = {'thumb': .0106, 'index': .0088, 'middle': .0091, 'ring': .0086, 'pinky': .0076}[f] * k
            for i in (1, 2, 3):
                a, b = J[f'{f}{i}{S}'], J[f'{f}{i + 1}{S}']
                if long != 1.0 and i == 3:
                    b = a + (b - a) * long
                P.add(rcone(a, b, r * (1 - .07 * (i - 1)), r * (1 - .07 * i)), f'{f}{i}{S}', .006 if i > 1 else .010)
    return P


def head_part(F, color, sex='f', jaw=1.0, nose=1.0, cheek=1.0, chin=1.0, neck=1.0, lips=1.0, ears=True, long=1.0, name='head'):
    """Stylised head. Eyes, brows and mouth line are painted by the shader, volumes are here."""
    P = Part(name, color, M_FACE, .10, h=0.0034, wk=60)
    c, k = F.hc, F.headk
    A = lambda x, y, z: c + v(x, y * (long if y < 0 else 1), z) * k
    m = 1.0 if sex == 'm' else 0.0
    P.add(ellipsoid(A(0, .030, -.016), v(.0735, .0830, .0905) * k), 'head', .02)
    P.add(ellipsoid(A(0, -.012, .012), v(.0650 + .002 * m, .0780, .0700) * k), 'head', .035)
    for sx in (1, -1):
        P.add(rcone(A(.0500 * sx * (1 + .05 * m) * jaw, -.040, .006), A(.0170 * sx * chin, -.0900 - .004 * m, .0560), (.0190 + .002 * m) * k, .0135 * k), 'head', .040)
        P.add(ellipsoid(A(.0420 * sx * cheek, -.016, .0440), v(.0190, .0150, .0190) * k), 'head', .030)
        P.add(rcone(A(.012 * sx, .0290, .0755), A(.0430 * sx, .0290, .0600), (.0068 + .0016 * m) * k, .0065 * k), 'head', .022)
        P.cut(ellipsoid(A(.0310 * sx, .0070, .0920), v(.0200, .0125, .0190) * k), .016 * k)
        if ears:
            R = rot((0, 1, 0), 24 * sx) @ rot((1, 0, 0), -10)
            P.add(ellipsoid(A(.0790 * sx, -.004, -.014), v(.0080, .0300, .0185) * k, R), 'head', .004)
            P.cut(ellipsoid(A(.0880 * sx, .000, -.008), v(.0070, .0190, .0105) * k, R), .004 * k)
    P.add(rcone(A(0, -.0900 - .004 * m, .0580), A(0, -.0890, .0600), (.0150 * chin + .0015 * m) * k, .0140 * k), 'head', .026)
    # nose
    nz = nose
    P.add(rcone(A(0, .0200, .0790), A(0, -.0230 * 1.0, .0790 + .0190 * nz), .0056 * k, .0070 * k), 'head', .016)
    P.add(sphere(A(0, -.0255, .0800 + .0180 * nz), .0076 * k), 'head', .010)
    for sx in (1, -1):
        P.add(sphere(A(.0092 * sx, -.0290, .0850 + .0040 * nz), .0056 * k), 'head', .009)
    # lips
    P.add(ellipsoid(A(0, -.0570, .0660), v(.0270, .0170, .0160) * k), 'head', .016)
    P.add(ellipsoid(A(0, -.0530, .0785), v(.0200, .0042, .0052) * k * lips), 'head', .008)
    P.add(ellipsoid(A(0, -.0622, .0765), v(.0175, .0048, .0056) * k * lips), 'head', .008)
    P.cut(ellipsoid(A(0, -.0576, .0865), v(.0210, .0012, .0060) * k), .003 * k)
    # neck
    ny = F.J['neck']
    P.add(rcone(ny + v(0, -.05, .000), F.J['head'] + v(0, .015, .000), .0520 * k * neck, .0465 * k * neck), 'neck', .030)
    P.add(rcone(F.J['head'] + v(0, .0, .004), F.J['head'] + v(0, .04, .0), .0450 * k * neck, .0480 * k * neck), 'head', .030)
    return P


def lock(c, k, a0, e0, pts, w, t=.010):
    """One hair clump. Starts on the scalp at azimuth a0 (0 = front, 90 = left) / elevation e0."""
    raise NotImplementedError


class Hair:
    """Collects tapered clumps laid over a skull-shaped cap."""

    def __init__(s, F, color, name='hair', cap=1.0, h=0.0036, spec=.55):
        s.F, s.c, s.k = F, F.hc, F.headk
        s.P = Part(name, color, M_HAIR, spec, h=h, wk=55)
        s.cap = cap

    def skull(s, grow=.008, front=-.004, low=-.035, back=-.075, side=.0):
        """Scalp shell: a grown skull with the face opening cut away."""
        c, k = s.c, s.k
        A = lambda x, y, z: c + v(x, y, z) * k
        s.P.add(ellipsoid(A(0, .032, -.020), v(.0735 + grow, .0830 + grow, .0905 + grow) * k), 'head', .01)
        return s

    def scalp(s, az, el, lift=.0):
        """Point on the scalp and its outward normal. az: 0 front, 90 left, 180 back."""
        a, e = np.radians(az), np.radians(el)
        n = v(np.sin(a) * np.cos(e), np.sin(e), np.cos(a) * np.cos(e))
        r = v(.0735, .0830, .0905) + .006 + lift
        return s.c + (v(0, .032, -.020) + n * r) * s.k, n

    def lock(s, az, el, dirs, w=.022, t=.0095, bone='head', k=.004, lift=0., taper=(1., 1.05, .85, .5, .10)):
        """dirs: list of (dx,dy,dz) steps in head space (metres), swept from the scalp point."""
        p, n = s.scalp(az, el, lift)
        pts, outs = [p], [n]
        for d in dirs:
            p = p + np.asarray(d, float) * s.k
            pts.append(p)
            o = p - (s.c + v(0, .0, -.012) * s.k)
            outs.append(norm(o * v(1, .35, 1)))
        m = len(pts)
        tp = np.interp(np.linspace(0, 1, m), np.linspace(0, 1, len(taper)), taper)
        # resample smoothly
        P_ = np.array(pts)
        O_ = np.array(outs)
        u = np.linspace(0, m - 1, (m - 1) * 3 + 1)
        i = np.clip(u.astype(int), 0, m - 2)
        f = (u - i)[:, None]
        Pm = np.vstack([2 * P_[0] - P_[1], P_, 2 * P_[-1] - P_[-2]])
        a, b, c, d = Pm[i], Pm[i + 1], Pm[i + 2], Pm[i + 3]
        Q = .5 * ((2 * b) + (-a + c) * f + (2 * a - 5 * b + 4 * c - d) * f ** 2 + (-a + 3 * b - 3 * c + d) * f ** 3)
        O = O_[i] * (1 - f) + O_[i + 1] * f
        W = np.interp(u, np.arange(m), tp) * w * s.k
        half = len(Q) // 2
        s.P.add(ribbon(Q[:half + 1], W[:half + 1], t * s.k, O[:half + 1]), 'head', k)
        s.P.add(ribbon(Q[half:], W[half:], np.linspace(t, t * .45, len(Q) - half) * s.k, O[half:]), bone, k)
        return s


def strand(H, ctrl, free=(), w=.022, t=.010, bone='head', k=.004, taper=(.75, 1., 1., .8, .12), split=.55):
    """Clump that follows the skull through (az, el, lift) points, then falls free."""
    s = H
    pts, outs = [], []
    for az, el, li in ctrl:
        p, n = s.scalp(az, el, li)
        pts.append(p)
        outs.append(n)
    for d in free:
        p = pts[-1] + np.asarray(d, float) * s.k
        pts.append(p)
        outs.append(norm((p - (s.c + v(0, 0, -.012) * s.k)) * v(1, .35, 1)))
    P_, O_ = np.array(pts), np.array(outs)
    m = len(P_)
    u = np.linspace(0, m - 1, (m - 1) * 4 + 1)
    i = np.clip(u.astype(int), 0, m - 2)
    f = (u - i)[:, None]
    Pm = np.vstack([2 * P_[0] - P_[1], P_, 2 * P_[-1] - P_[-2]])
    a, b, c, d = Pm[i], Pm[i + 1], Pm[i + 2], Pm[i + 3]
    Q = .5 * ((2 * b) + (-a + c) * f + (2 * a - 5 * b + 4 * c - d) * f ** 2 + (-a + 3 * b - 3 * c + d) * f ** 3)
    O = O_[i] * (1 - f) + O_[i + 1] * f
    x = np.linspace(0, 1, len(Q))
    W = np.interp(x, np.linspace(0, 1, len(taper)), taper) * w * s.k
    T = t * s.k * np.interp(x, [0, .5, 1], [.8, 1, .45])
    h = max(2, int(len(Q) * split))
    s.P.add(ribbon(Q[:h + 1], W[:h + 1], T[:h + 1], O[:h + 1]), 'head', k)
    s.P.add(ribbon(Q[h:], W[h:], T[h:], O[h:]), bone, k)


def short_hair(F, color, seed=1, fringe=1.0, part=0, spec=.45, h=.0036, volume=1.0, sides=1.0):
    """Layered short cut radiating from a whorl at the crown."""
    H = Hair(F, color, spec=spec, h=h)
    H.skull(.006)
    P, c, k = H.P, H.c, H.k
    A = lambda x, y, z: c + v(x, y, z) * k
    P.cut(ellipsoid(A(0, -.034, .078), v(.0625, .0840, .0600) * k), .006)
    P.cut(box(A(0, -.092, 0), v(.2, .050, .2) * k), .010)
    r = np.random.default_rng(seed)
    V_ = volume
    J = lambda a: r.uniform(-a, a)
    tip = (.62, 1., 1., .80, .06)
    for i, az in enumerate((-50, -35, -20, -6, 9, 23, 37, 51)):
        sw = part * .010
        n = 3 if fringe > .7 else 2
        g = fringe * (1.0 + J(.16) - .10 * (abs(az) > 40))
        fr = [(sw * (.5 + .4 * j) + J(.003), -.0225 * g, (.008, .002, -.004)[j]) for j in range(n)]
        strand(H, [(az * .30 + 10 * part, 84, .010), (az * .72 + 5 * part, 60, .023 * V_ + J(.003)), (az, 39, .023 * V_ + J(.004))], fr, .0205, .0120, 'hairF', k=.0025, taper=tip)
    for az in (-43, -27, -13, 2, 16, 30, 44):
        strand(H, [(az * .5, 74, .006), (az, 52, .012 * V_), (az, 36, .012)], [(J(.003), -.020 * fringe, .006), (J(.004), -.018 * fringe, -.001)], .0165, .0095, 'hairF', k=.0025, taper=tip)
    for sx in (1, -1):
        for az, e1 in ((62, 24), (79, 20), (96, 16), (112, 10)):
            strand(H, [(sx * az * .5, 80, .010), (sx * az * .9, 52, .021 * V_ + J(.003)), (sx * az, e1, .013 * sides)], [(sx * J(.002), -.023, J(.003)), (-sx * .003, -.021, .002)], .0215, .0110, 'hairL' if sx > 0 else 'hairR', k=.0025, taper=tip)
    for i, az in enumerate((128, 146, 164, 182, 200, 218, 236)):
        strand(H, [(az, 82, .010), (az, 54, .022 * V_ + J(.003)), (az, 22, .019 * V_ + J(.003)), (az, -8, .009)], [(J(.004), -.020, .004 * np.cos(np.radians(az))), (J(.003), -.012, .003 * np.cos(np.radians(az)))], .0240, .0130, 'hairB', k=.0025, taper=(.62, 1, 1, .8, .10))
        strand(H, [(az + 9, 14, .005), (az + 9, -12, .005), (az + 9, -34, .002)], [(0, -.012, 0)], .0190, .0080, 'head', k=.0025)
    for az in (-150, -100, -50, 10, 60, 120, 170):
        strand(H, [(az, 88, .013), (az + 6, 74, .026 * V_), (az + 22, 56, .025 * V_)], [(.004 * np.sin(np.radians(az)), .002, .006 * np.cos(np.radians(az)))], .0195, .0100, 'head', k=.0025, taper=(.6, 1, .9, .1))
    return P


def tied_hair(F, color, bun=True, length=0.0, seed=0, spec=.4, h=.0044, curtain=1.0):
    """Centre-parted, swept back; either a loose bun or a long fall."""
    H = Hair(F, color, spec=spec, h=h)
    H.skull(.006)
    P, c, k = H.P, H.c, H.k
    A = lambda x, y, z: c + v(x, y, z) * k
    P.cut(ellipsoid(A(0, -.034, .077), v(.0615, .0840, .0600) * k), .006)
    P.cut(box(A(0, -.100, 0), v(.2, .050, .2) * k), .010)
    r = np.random.default_rng(seed + 11)
    J = lambda a: r.uniform(-a, a)
    for sx in (1, -1):
        # combed back from the hairline, groove by groove
        for i, a0 in enumerate((5, 17, 29, 41, 53, 65)):
            e1 = 27 - i * 2.2
            strand(H, [(sx * a0, e1, -.003), (sx * (a0 * 1.12 + 6), 50 - i * 3, .013), (sx * (92 + a0 * .45), 60 - a0 * .55, .014), (sx * 158, 30 - i * 3, .011)], [], .0165, .0100, 'head', k=.0022, taper=(.45, 1, 1.05, .9, .5))
        for e0 in (22, 4, -14):
            strand(H, [(sx * 84, e0, .000), (sx * 118, e0 + 4, .009), (sx * 164, e0 * .4 + 12, .010)], [], .0190, .0090, 'head', k=.0022, taper=(.5, 1, .8, .5))
        # wisps that have escaped at the temples
        if curtain:
            strand(H, [(sx * 34, 34, .004), (sx * 46, 27, .012)], [(sx * .006, -.020, .003), (sx * .001, -.026, .001), (-sx * .004, -.024, .001), (-sx * .003, -.016, .003)], .0085, .0060, 'hairL' if sx > 0 else 'hairR', k=.002, taper=(.7, 1, .8, .5, .06))
            strand(H, [(sx * 50, 24, .004), (sx * 60, 17, .011)], [(sx * .003, -.024, .000), (sx * .000, -.024, .002), (-sx * .002, -.018, .002)], .0075, .0055, 'hairL' if sx > 0 else 'hairR', k=.002, taper=(.7, 1, .8, .5, .06))
        if length:
            for i, az in enumerate((74, 96, 118, 140, 162, 178)):
                n = max(2, int(length / .045))
                st = [(J(.004), -length / n, .003 * np.cos(np.radians(az)) + J(.004)) for _ in range(n)]
                strand(H, [(sx * az * .6, 74, .008), (sx * az, 44, .014), (sx * az, 12, .013), (sx * az, -14, .008)], st, .0260, .0120, 'hairB' if az > 110 else ('hairL' if sx > 0 else 'hairR'))
    if bun:
        P.add(ellipsoid(A(0, .030, -.130), v(.038, .036, .032) * k), 'hairB', .008)
        for a in range(0, 360, 60):
            q = A(.020 * np.cos(np.radians(a)), .030 + .020 * np.sin(np.radians(a)), -.140)
            P.add(ellipsoid(q, v(.017, .017, .018) * k), 'hairB', .005)
    return P


def ravel_hair(F):
    """Silver, asymmetrical: short on the right, a long blade of hair sweeping to the left jaw."""
    H = Hair(F, hexc('#d9dbe6'))
    H.skull(.006)
    P, c, k = H.P, H.c, H.k
    A = lambda x, y, z: c + v(x, y, z) * k
    # open the face: cut the cap in front and below the ears
    P.cut(ellipsoid(A(0, -.036, .075), v(.0610, .0830, .0600) * k), .006)
    P.cut(box(A(0, -.108, 0), v(.2, .055, .2) * k), .010)
    L = H.lock
    # long sweep, starting from a parting on the right side of the crown
    L(-18, 62, [(.030, .012, .034), (.030, -.012, .026), (.022, -.036, .010), (.010, -.044, -.004), (-.004, -.040, -.004)], .026, .012, 'hairF')
    L(-6, 66, [(.032, .008, .026), (.030, -.016, .016), (.018, -.040, .004), (.006, -.046, -.006), (-.006, -.044, .000)], .026, .012, 'hairL')
    L(10, 70, [(.036, .004, .014), (.026, -.022, .008), (.012, -.044, .000), (.002, -.046, -.004), (-.008, -.036, .004)], .026, .012, 'hairL')
    L(-32, 56, [(.022, .012, .036), (.026, -.010, .026), (.020, -.026, .012), (.014, -.030, .002)], .020, .010, 'hairF')
    L(-30, 50, [(.006, .008, .034), (.008, -.014, .018), (.004, -.026, .004)], .017, .009, 'hairF')
    # left curtain, chin length
    for az, el, x in ((58, 48, .010), (80, 46, .008), (102, 44, .006)):
        L(az, el, [(x + .012, -.030, .006), (x, -.044, .004), (-.004, -.046, .006), (-.012, -.034, .010)], .025, .012, 'hairL')
    # back, layered and kicked outward
    for i, az in enumerate((124, 146, 168, 190, 212, 234)):
        s_, c_ = np.sin(np.radians(az)), np.cos(np.radians(az))
        kick = .012 + .006 * (i % 2)
        L(az, 42, [(.012 * s_, -.034, .014 * c_), (.004 * s_, -.044, .004 * c_), (kick * s_ * .4, -.030, kick * c_ * .3), (kick * s_, -.020, kick * c_)], .027, .013, 'hairB')
        L(az + 10, 12, [(.006 * s_, -.030, .008 * c_), (.002 * s_, -.034, .002 * c_), (kick * s_, -.022, kick * c_)], .024, .011, 'hairB')
    # right side: clipped short and swept back
    for az, el in ((-52, 40), (-66, 28), (-80, 38), (-96, 24), (-110, 40)):
        L(az, el, [(-.010, -.008, -.024), (-.004, -.018, -.028), (.004, -.018, -.022)], .019, .008, 'hairR')
    # crown volume
    for az in (-150, -90, 180, 90, 135):
        s_, c_ = np.sin(np.radians(az)), np.cos(np.radians(az))
        L(az, 74, [(.030 * s_, .004, .032 * c_), (.026 * s_, -.024, .028 * c_), (.010 * s_, -.036, .012 * c_)], .028, .012, 'head')
    return P


def joon_hair(F):
    """Black, soft two-block cut with a messy fringe."""
    return short_hair(F, hexc('#1c1a24'), seed=7, fringe=1.15, part=.5, spec=.45, volume=1.12)


def joon_hair_old(F):
    H = Hair(F, hexc('#1b1a22'), spec=.45)
    H.skull(.007)
    P, c, k = H.P, H.c, H.k
    A = lambda x, y, z: c + v(x, y, z) * k
    P.cut(ellipsoid(A(0, -.036, .078), v(.0620, .0840, .0600) * k), .006)
    P.cut(box(A(0, -.090, 0), v(.2, .050, .2) * k), .010)
    L = H.lock
    fr = [(-46, .006, -.004), (-30, .003, .002), (-14, -.004, .000), (2, .005, -.004), (17, -.003, .003), (32, .004, -.002), (47, -.006, .002)]
    for az, dx, j in fr:
        s_ = np.sin(np.radians(az))
        L(az * .8, 60, [(.022 * s_ + dx, .010, .036), (.016 * s_ + dx, -.012, .026), (.006 * s_ + dx, -.030, .008 + j), (dx * .5, -.026 + j, -.002)], .0195, .0115, 'hairF')
    for az in (-64, -84, -104, 64, 84, 104):
        s_, c_ = np.sin(np.radians(az)), np.cos(np.radians(az))
        L(az, 46, [(.014 * s_, -.022, .010 * c_ + .004), (.004 * s_, -.034, .004), (-.004 * s_, -.026, .006)], .023, .011, 'hairL' if az > 0 else 'hairR')
    for i, az in enumerate((125, 147, 169, 191, 213, 235)):
        s_, c_ = np.sin(np.radians(az)), np.cos(np.radians(az))
        L(az, 40, [(.012 * s_, -.030, .014 * c_), (.002 * s_, -.036, .003 * c_), (-.004 * s_, -.028, -.004 * c_)], .026, .012, 'hairB')
        L(az + 8, 8, [(.004 * s_, -.026, .006 * c_), (-.003 * s_, -.026, -.002 * c_)], .020, .008, 'head')
    for j, az in enumerate((-140, -100, -60, -20, 20, 60, 100, 140, 180)):
        s_, c_ = np.sin(np.radians(az)), np.cos(np.radians(az))
        L(az, 72, [(.026 * s_, .010 + .004 * (j % 2), .028 * c_), (.026 * s_, -.012, .028 * c_), (.012 * s_, -.028, .014 * c_)], .025, .012, 'head')
    return P


# ---------------------------------------------------------------- garments
def arms(P, F, r, cuff=None, k=.03, puff=0.0, upto='hand', clav=True, start=0.0):
    """Sleeves: r = (shoulder, bicep, elbow, forearm, wrist)."""
    J = F.J
    for S in 'LR':
        sh, el, tw, wr = J['upArm' + S], J['foreArm' + S], J['foreTwist' + S], J['hand' + S]
        cl = J['clav' + S]
        if clav:
            P.add(rcone(cl + (sh - cl) * .35 + v(0, -.020, 0), sh + v(-.010 * np.sign(sh[0]), -.016, 0), r[0] * .78, r[0] * .88), 'clav' + S, k * .8)
        mid = sh + (el - sh) * .45
        P.add(rcone(sh + (el - sh) * .06, mid, r[0] * .92, r[1]), 'upArm' + S, k * .7)
        P.add(rcone(mid, el, r[1], r[2]), 'upArm' + S, .02)
        P.add(rcone(el, tw, r[2], r[3]), 'foreArm' + S, .02)
        e = tw + (wr - tw) * (1 - start)
        P.add(rcone(tw, e, r[3], r[4]), 'foreTwist' + S, .015)
        if cuff:
            d = norm(wr - tw)
            P.add(rcone(e - d * cuff[1], e, cuff[0], cuff[0]), 'foreTwist' + S, .004)
    return P


def folds(amp, freq, bands):
    """Soft directional wrinkles near joints. bands = [(centre, radius, axis), ...]"""
    def f(p):
        d = np.zeros(len(p))
        for i, (c, r, ax) in enumerate(bands):
            q = p - np.asarray(c, float)
            w = np.exp(-np.einsum('ij,ij->i', q, q) / (r * r))
            u = q @ norm(ax)
            d += w * amp * np.sin(u * freq + 1.7 * i + 6 * np.sin(q[:, 2] * 14 + i))
        return d
    return f


def limb_folds(F, amp=.0022, freq=190):
    b = []
    for S in 'LR':
        sx = 1 if S == 'L' else -1
        b.append((F.J['foreArm' + S], .085, F.ad * v(sx, 1, 1) + v(0, 0, .3)))
        b.append((F.J['upArm' + S], .080, v(.5 * sx, 1, .2)))
        b.append((F.J['shin' + S], .110, v(.15, 1, .2)))
        b.append((F.J['foot' + S] + v(0, .07, 0), .080, v(0.1, 1, -.25)))
    b.append((F.J['spine'], .13, v(.25, 1, .1)))
    return folds(amp, freq, b)


def legs(P, F, r, k=.03, hem=None, flare=0.0):
    """r = (thigh, mid thigh, knee, calf, ankle)"""
    J = F.J
    for S in 'LR':
        a, b, c = J['thigh' + S], J['shin' + S], J['foot' + S]
        m = a + (b - a) * .5
        n = b + (c - b) * .32 + v(0, 0, -.012)
        P.add(rcone(a + v(0, .015, 0), m, r[0], r[1]), 'thigh' + S, k)
        P.add(rcone(m, b, r[1], r[2]), 'thigh' + S, .02)
        P.add(rcone(b, n, r[2], r[3]), 'shin' + S, .02)
        P.add(rcone(n, c + v(0, .01, 0), r[3], r[4]), 'shin' + S, .02)
        if hem:
            P.add(torus(c + v(0, hem[1], .004), hem[0], hem[2]), 'shin' + S, .012)
    return P


def shoes(F, color, sole_color, sole=.03, w=1.0, l=1.0, toe=1.0, shaft=0.0, shaft_r=(.050, .058), heel=0.0, mat=M_LEATHER, spec=.35, point=0.0):
    A = Part('shoe', color, mat, spec, h=.0052, wk=60)
    B = Part('sole', sole_color, M_RUBBER, .05, h=.0052, wk=60)
    J, k = F.J, F.k
    for S in 'LR':
        an, to = J['foot' + S], J['toe' + S]
        sx = 1 if S == 'L' else -1
        x = an[0]
        top = sole
        A.add(rcone(v(x, top + .046 * k, an[2] - .018 * k), v(x + .006 * sx, top + .034 * k, .060 * k * l), .0400 * w * k, .0365 * w * k), 'foot' + S, .02)
        A.add(rcone(v(x + .008 * sx, top + .026 * k, .085 * k * l), v(x + .008 * sx, top + (.022 - .004 * point) * k, (.140 + .05 * point) * k * l), .0350 * w * toe * k, (.0290 - .014 * point) * w * toe * k), 'toe' + S, .02)
        A.add(rcone(v(x, top + .055 * k, an[2]), an + v(0, .035 * k, 0), .040 * w * k, .043 * w * k), 'foot' + S, .02)
        if shaft:
            A.add(rcone(an + v(0, .03, 0), v(x, shaft, .000), shaft_r[0], shaft_r[1]), 'shin' + S, .018)
            A.add(torus(v(x, shaft, .000), shaft_r[1] - .002, .007), 'shin' + S, .006)
        A.keep(halfspace((0, top + .002, 0), (0, -1, 0)), .003) if S == 'R' else None
        B.add(rcone(v(x, .045 * w, an[2] - .020 * k), v(x + .006 * sx, .045 * w, .050 * k * l), .0455 * w * k, .0430 * w * k), 'foot' + S, .01)
        B.add(rcone(v(x + .007 * sx, .040 * w, .050 * k * l), v(x + .008 * sx, .036 * w, (.142 + .05 * point) * k * l), .0430 * w * k, (.0350 - .016 * point) * w * toe * k), 'toe' + S, .01)
    B.keep(halfspace((0, sole + .003, 0), (0, 1, 0)), .003)
    B.keep(halfspace((0, .001, 0), (0, -1, 0)), .003)
    if heel:
        B.cut(box((0, 0, .030 * k), (1, sole * .55, .028 * k)), .006)
    return [A, B]


# ================================================================= RAVEL
def ravel():
    F = Fig(H=1.76, female=True, shoulder=.160, hipw=.084, leg=1.035, headk=.97, sole=.038)
    Y, J, k = F.Y, F.J, F.k
    out = []
    indigo, dark, red = hexc('#262b4d'), hexc('#15161f'), hexc('#d4232c')
    skin = hexc('#a8683f')
    out.append(head_part(F, skin, 'f', jaw=.94, nose=.92, cheek=1.02, chin=.86, neck=.90, lips=1.12))
    out.append(ravel_hair(F))
    # cropped, tailored coat body
    C = Part('coat', indigo, M_CLOTH, .10, h=.0058, wk=55)
    C.add(loft([(Y(1.015), .150, .112, .000), (Y(1.06), .137, .103, .002), (Y(1.11), .131, .099, .004), (Y(1.19), .141, .107, .006),
                (Y(1.275), .158, .124, .012), (Y(1.35), .163, .113, .004), (Y(1.405), .142, .088, -.006), (Y(1.445), .098, .072, -.012), (Y(1.475), .070, .064, -.012)], 2.25), 'chest', .03)
    arms(C, F, (.0565, .0505, .0445, .0430, .0370), cuff=(.0410, .045), k=.035)
    # stand collar, open at the throat
    col = Part('collar', indigo, M_CLOTH, .10, h=.0040, wk=60)
    col.add(loft([(Y(1.425), .074, .070, -.010), (Y(1.465), .070, .068, -.010), (Y(1.515), .083, .080, -.008)], 2.0, capk=.004), 'neck', .01).hollow(.0042)
    col.keep(halfspace((0, Y(1.512), 0), (0, 1, -.35)), .004)
    col.cut(box((0, Y(1.49), .085), (.032, .06, .06)), .012)
    C.disp = limb_folds(F, .0020, 170)
    C.ops_bones = True
    out += [C, col]
    # epaulette straps
    Yk = Part('yoke', hexc('#1b1f3a'), M_LEATHER, .22, h=.0040, wk=70)
    for S in 'LR':
        sx = 1 if S == 'L' else -1
        a_ = v(.085 * sx, Y(1.462), -.010)
        sh = J['upArm' + S] + v(.018 * sx, .050, .002)
        Yk.add(ribbon([a_, (a_ + sh) / 2 + v(0, .010, 0), sh, sh + v(.030 * sx, -.034, 0)], [.019, .024, .028, .024], .0060, [(.2 * sx, 1, 0), (.3 * sx, 1, 0), (.6 * sx, 1, 0), (1 * sx, .5, 0)]), 'clav' + S, .006)
    out.append(Yk)
    # belt + buckle + spool pouches
    B = Part('belt', hexc('#0f0f15'), M_LEATHER, .35, h=.0044, wk=60)
    B.add(loft([(Y(1.000), .160, .121, .000), (Y(1.022), .156, .119, .000), (Y(1.044), .150, .115, .001)], 2.25, capk=.006), 'hips', .01)
    for a in (-62, -98, 62, 98, 180):
        s_, c_ = np.sin(np.radians(a)), np.cos(np.radians(a))
        B.add(box((.166 * s_, Y(1.018), .128 * c_), (.023, .028, .014), .006, rot((0, 1, 0), a)), 'hips', .004)
    out.append(B)
    bk = Part('buckle', hexc('#d8a441'), M_METAL, .9, h=.0032, wk=60)
    bk.add(box((0, Y(1.022), .1215), (.026, .018, .007), .004), 'hips', .002)
    bk.cut(box((0, Y(1.022), .13), (.016, .009, .012), .002), .002)
    out.append(bk)
    # trousers
    T = Part('trousers', dark, M_CLOTH, .14, h=.0060, wk=55)
    T.add(loft([(Y(.885), .120, .095, -.008), (Y(.935), .158, .115, -.010), (Y(.985), .155, .112, -.006), (Y(1.035), .140, .104, 0)], 2.2), 'hips', .03)
    legs(T, F, (.0830, .0720, .0540, .0520, .0400), k=.035)
    T.disp = limb_folds(F, .0016, 180)
    out.append(T)
    # knee guards, thigh straps, holsters
    G = Part('guards', hexc('#23263c'), M_LEATHER, .35, h=.0042, wk=80)
    H_ = Part('holster', hexc('#0f0f15'), M_LEATHER, .35, h=.0042, wk=80)
    for S in 'LR':
        sx = 1 if S == 'L' else -1
        kn, th = J['shin' + S], J['thigh' + S]
        G.add(ellipsoid(kn + v(0, .006, .040), v(.044, .060, .024)), 'shin' + S, .01)
        G.add(ellipsoid(kn + v(0, -.10, .036), v(.036, .085, .018)), 'shin' + S, .01)
        for yy, rr in ((.30, .0785), (.46, .0735)):
            p = th + (kn - th) * yy
            H_.add(torus(p, rr, .0075), 'thigh' + S, .003)
        p = th + (kn - th) * .36
        H_.add(box(p + v(.080 * sx, 0, .004), (.017, .092, .034), .010, rot((0, 0, 1), 4 * sx)), 'thigh' + S, .004)
    out += [G, H_]
    out += shoes(F, hexc('#1a1820'), hexc('#8f1f24'), sole=.038, w=.96, l=1.0, shaft=.335, shaft_r=(.0500, .0610), heel=1.0, spec=.4)
    # fingerless gloves are painted; bare fingertips
    out.append(hand_part(F, hexc('#17171f'), M_LEATHER, thick=.98))
    # the red scarf, wound twice
    S_ = Part('scarf', red, M_CLOTH, .05, h=.0046, wk=45)
    S_.add(torus((0, Y(1.462), -.002), .0800, .0255, (.10, 1, .18), 1.05, 1.0), 'neck', .01)
    S_.add(torus((.004, Y(1.436), .010), .0880, .0265, (-.16, 1, .24), 1.08, 1.02), 'chest', .012)
    S_.add(ellipsoid((-.052, Y(1.435), .088), v(.034, .030, .026)), 'chest', .012)
    S_.disp = lambda p: .0030 * np.sin(np.arctan2(p[:, 0], p[:, 2]) * 9 + p[:, 1] * 210) + .0016 * np.sin(p[:, 1] * 420 + p[:, 0] * 60)
    out.append(S_)
    F.parts = out
    F.weights_fix = {'coat': torso_fix(F), 'trousers': None}
    F.cloth = {'waist': [float(Y(1.03)), .152, .116, .0], 'scarf': [[-.055, float(Y(1.43)), .10], [-.03, float(Y(1.44)), -.105]]}
    return F


def torso_fix(F):
    """Blend hips / spine / chest / neck along the height for one-piece torsos."""
    y0, y1, y2, y3 = F.Y(1.02), F.Y(1.10), F.Y(1.24), F.Y(1.45)

    def f(p, W, bones):
        c = bones['chest']
        w = W[:, c].copy()
        y = p[:, 1]
        a = np.clip((y - y0) / (y1 - y0), 0, 1)
        b = np.clip((y - y1) / (y2 - y1), 0, 1)
        n = np.clip((y - (y3 - .02)) / .05, 0, 1) * .6
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        W[:, bones['hips']] += w * (1 - a)
        W[:, bones['spine']] += w * a * (1 - b)
        W[:, c] = w * a * b * (1 - n)
        W[:, bones['neck']] += w * a * b * n
        return W
    return f


# ================================================================= JOON
def joon():
    F = Fig(H=1.77, female=False, shoulder=.183, hipw=.086, leg=1.0, headk=1.0, sole=.034)
    Y, J, k = F.Y, F.J, F.k
    skin, ochre, denim, jean = hexc('#e6b48c'), hexc('#d9962a'), hexc('#4f6f94'), hexc('#2f3550')
    out = [head_part(F, skin, 'm', jaw=.95, nose=.86, cheek=1.0, chin=.92, neck=1.0, lips=.95), joon_hair(F)]
    # hoodie body
    B = Part('hoodie', ochre, M_CLOTH, .03, h=.0060, wk=55)
    B.add(loft([(Y(.965), .152, .116, 0), (Y(1.00), .162, .124, 0), (Y(1.08), .160, .122, .002), (Y(1.20), .166, .126, .004),
                (Y(1.30), .176, .130, .004), (Y(1.375), .172, .114, -.004), (Y(1.42), .140, .092, -.012), (Y(1.455), .086, .076, -.014), (Y(1.48), .068, .066, -.012)], 2.3), 'chest', .03)
    B.disp = limb_folds(F, .0028, 150)
    out.append(B)
    # hood bunched at the neck, drawstrings
    Hd = Part('hood', ochre * .93, M_CLOTH, .03, h=.0050, wk=45)
    Hd.add(torus((0, Y(1.462), -.022), .0820, .0240, (0, 1, .42), 1.06, 1.0), 'chest', .02)
    Hd.add(ellipsoid((0, Y(1.440), -.098), v(.094, .050, .040)), 'chest', .03)
    Hd.add(ellipsoid((0, Y(1.385), -.120), v(.060, .055, .024)), 'chest', .03)
    Hd.disp = lambda p: .0026 * np.sin(p[:, 0] * 95 + 3 * np.sin(p[:, 1] * 40))
    out.append(Hd)
    St = Part('strings', hexc('#efe6d2'), M_CLOTH, .03, h=.0030, wk=60)
    for sx in (1, -1):
        St.add(rcone((.036 * sx, Y(1.435), .076), (.040 * sx, Y(1.36), .118), .0040, .0040), 'chest', .004)
        St.add(rcone((.040 * sx, Y(1.36), .118), (.041 * sx, Y(1.27), .136), .0040, .0044), 'chest', .004)
    out.append(St)
    # open denim jacket: shell with a front opening
    C = Part('jacket', denim, M_CLOTH, .08, h=.0060, wk=55)
    C.add(loft([(Y(1.035), .176, .136, 0), (Y(1.06), .180, .140, 0), (Y(1.14), .180, .138, .002), (Y(1.24), .186, .142, .004),
                (Y(1.32), .192, .142, .003), (Y(1.385), .180, .122, -.004), (Y(1.43), .146, .100, -.012), (Y(1.465), .096, .086, -.014)], 2.35), 'chest', .03)
    arms(C, F, (.0655, .0605, .0550, .0520, .0455), cuff=(.0490, .036), k=.04)
    C.disp = limb_folds(F, .0030, 150)
    # opening: a wedge that widens to the hem
    op = lambda p: np.maximum(np.abs(p[:, 0]) - (.040 + .10 * np.clip(Y(1.44) - p[:, 1], 0, 1)), .03 - p[:, 2])
    C.cut(op, .006)
    C.cut(offset(lambda p: B.eval(p), .0015), .002)
    out.append(C)
    Cl = Part('jcollar', denim * .9, M_CLOTH, .08, h=.0042, wk=55)
    for sx in (1, -1):
        Cl.add(ribbon([(.018 * sx, Y(1.500), -.094), (.070 * sx, Y(1.496), -.062), (.092 * sx, Y(1.474), .000), (.078 * sx, Y(1.430), .066), (.070 * sx, Y(1.385), .112)],
                      [.022, .024, .026, .026, .016], .0052, [(.2 * sx, .5, -1), (.8 * sx, .6, -.6), (1 * sx, .8, .1), (.6 * sx, .6, .8), (.4 * sx, .4, 1)]), 'chest', .01)
    out.append(Cl)
    # jeans, sneakers
    T = Part('jeans', jean, M_CLOTH, .06, h=.0062, wk=55)
    T.add(loft([(Y(.875), .118, .096, -.008), (Y(.93), .152, .116, -.010), (Y(.985), .150, .113, -.006), (Y(1.03), .142, .108, 0)], 2.3), 'hips', .03)
    legs(T, F, (.0880, .0780, .0640, .0610, .0560), k=.035, hem=(.052, .010, .0085))
    T.disp = limb_folds(F, .0032, 140)
    out.append(T)
    out += shoes(F, hexc('#efeee8'), hexc('#fbfaf5'), sole=.034, w=1.06, l=1.02, toe=1.05, mat=M_CLOTH, spec=.12)
    out.append(hand_part(F, skin, M_SKIN))
    F.parts = out
    F.weights_fix = {'hoodie': torso_fix(F), 'jacket': torso_fix(F)}
    F.cloth = {}
    return F


# ================================================================= THE TAILOR
def tailor():
    F = Fig(H=2.12, female=False, shoulder=.205, hipw=.086, leg=1.085, armk=1.10, headk=1.04, sole=.026)
    Y, J, k = F.Y, F.J, F.k
    ivory, bone, dark = hexc('#e9e1cd'), hexc('#f3efe6'), hexc('#22202a')
    out = [head_part(F, bone, 'm', jaw=.86, nose=1.18, cheek=1.06, chin=.80, neck=.80, lips=.60, long=1.13)]
    # vest + shirt core
    V = Part('vest', hexc('#c9bfa6'), M_CLOTH, .10, h=.0066, wk=50)
    V.add(loft([(Y(.985), .134, .104, 0), (Y(1.06), .128, .098, 0), (Y(1.13), .126, .096, .002), (Y(1.24), .148, .112, .004),
                (Y(1.33), .160, .114, .002), (Y(1.40), .142, .090, -.008), (Y(1.445), .080, .070, -.014)], 2.3), 'chest', .03)
    out.append(V)
    # tall wing collar and cravat
    W = Part('wing', hexc('#fbf8f0'), M_CLOTH, .10, h=.0040, wk=60)
    W.add(loft([(Y(1.425), .066, .064, -.014), (Y(1.47), .058, .058, -.014), (Y(1.520), .061, .062, -.012)], 2.0, capk=.003), 'neck', .01).hollow(.0036)
    W.cut(box((0, Y(1.50), .060), (.010, .05, .04)), .006)
    out.append(W)
    Cr = Part('cravat', hexc('#8f1d26'), M_CLOTH, .25, h=.0040, wk=60)
    Cr.add(ellipsoid((0, Y(1.437), .066), v(.026, .020, .017)), 'chest', .008)
    Cr.add(ribbon([(0, Y(1.430), .070), (.004, Y(1.385), .098), (-.003, Y(1.325), .116)], [.022, .034, .026], .010, [(0, .3, 1), (0, .2, 1), (0, .1, 1)]), 'chest', .008)
    out.append(Cr)
    # long jacket, sharp shoulders, nipped waist, open to the button
    C = Part('suit', ivory, M_CLOTH, .08, h=.0066, wk=50)
    C.add(loft([(Y(.930), .172, .136, -.002), (Y(.985), .160, .126, 0), (Y(1.06), .146, .113, 0), (Y(1.12), .142, .110, .002), (Y(1.22), .164, .126, .004),
                (Y(1.32), .184, .130, .002), (Y(1.385), .178, .112, -.006), (Y(1.43), .132, .090, -.014), (Y(1.462), .082, .078, -.016)], 2.4), 'chest', .03)
    arms(C, F, (.0600, .0530, .0470, .0450, .0410), cuff=(.0440, .012), k=.03)
    for S in 'LR':
        sx = 1 if S == 'L' else -1
        sh = J['upArm' + S]
        C.add(ellipsoid(sh + v(.006 * sx, .022, 0), v(.072, .030, .062), rot((0, 0, 1), -10 * sx)), 'clav' + S, .02)
    C.disp = limb_folds(F, .0016, 150)
    btn = Y(1.115)
    op = lambda p: np.maximum(np.abs(p[:, 0]) - (.004 + np.where(p[:, 1] > btn, .36 * (p[:, 1] - btn), .55 * (btn - p[:, 1]))), .02 - p[:, 2])
    C.cut(op, .003)
    C.cut(offset(lambda p: V.eval(p), .0015), .002)
    out.append(C)
    # peaked lapels
    Lp = Part('lapel', ivory * .88, M_CLOTH, .16, h=.0040, wk=55)
    for sx in (1, -1):
        Lp.add(ribbon([(.020 * sx, Y(1.500), -.090), (.066 * sx, Y(1.490), -.056), (.092 * sx, Y(1.462), .012), (.094 * sx, Y(1.405), .082), (.070 * sx, Y(1.310), .130), (.034 * sx, Y(1.215), .132), (.008 * sx, Y(1.125), .116)],
                      [.020, .023, .028, .038, .036, .024, .008], .0050, [(.2 * sx, .5, -1), (.8 * sx, .6, -.6), (1 * sx, .8, .2), (.6 * sx, .5, .9), (.35 * sx, .15, 1), (.25 * sx, .0, 1), (.1 * sx, 0, 1)]), 'chest', .008)
        Lp.add(ribbon([(.100 * sx, Y(1.400), .092), (.142 * sx, Y(1.432), .072)], [.022, .006], .0050, [(.4 * sx, .3, 1), (.5 * sx, .4, .9)]), 'chest', .010)
    out.append(Lp)
    # trousers and long pointed shoes
    T = Part('slacks', ivory * .94, M_CLOTH, .06, h=.0066, wk=50)
    T.add(loft([(Y(.880), .112, .092, -.006), (Y(.935), .142, .110, -.008), (Y(.985), .140, .106, -.004), (Y(1.03), .130, .100, 0)], 2.3), 'hips', .03)
    legs(T, F, (.0800, .0700, .0560, .0520, .0500), k=.03, hem=(.046, .000, .006))
    T.disp = limb_folds(F, .0016, 130)
    out.append(T)
    out += shoes(F, hexc('#4a1a1e'), hexc('#17141a'), sole=.026, w=.90, l=1.05, point=1.0, heel=1.0, spec=.8)
    # gloves with silver thimbles
    out.append(hand_part(F, hexc('#f7f4ee'), M_CLOTH, long=1.10, thick=.96, name='gloves', spec=.05))
    Th = Part('thimbles', hexc('#cfd6e2'), M_METAL, 1.0, h=.0026, wk=220)
    for S in 'LR':
        for f in FINGERS:
            a, b = J[f'{f}3{S}'], J[f'{f}4{S}']
            b2 = a + (b - a) * 1.18
            Th.add(rcone(a + (b - a) * .45, b2, .0092 * F.hk, .0072 * F.hk), f'{f}3{S}', .001)
            Th.add(torus(a + (b - a) * .42, .0086 * F.hk, .0016, b - a), f'{f}3{S}', .001)
    out.append(Th)
    # wrist pincushion
    Pc = Part('cushion', hexc('#b3202b'), M_CLOTH, .05, h=.0040, wk=60)
    w, e = J['handL'], J['foreTwistL']
    bk = norm(v(.743, .669, 0))
    c = w + (e - w) * .22 + bk * .046
    Pc.add(ellipsoid(c, v(.034, .024, .034), np.stack([norm(w - e), bk, v(0, 0, 1.)], 1)), 'foreTwistL', .01)
    out.append(Pc)
    Pn = Part('pins', hexc('#e8edf5'), M_METAL, 1.0, h=.0018, wk=60)
    rng = np.random.default_rng(4)
    for i in range(13):
        d = norm(bk + rng.normal(0, .55, 3))
        q = c + d * .020
        Pn.add(rcone(q, q + d * .030, .0011, .0011), 'foreTwistL', .001)
        Pn.add(sphere(q + d * .032, .0034), 'foreTwistL', .001)
    out.append(Pn)
    F.parts = out
    F.weights_fix = {'suit': torso_fix(F), 'vest': torso_fix(F)}
    F.cloth = {'waist': [float(Y(1.03)), .152, .120, .0], 'tape': [[.075, float(Y(1.455)), .040], [-.075, float(Y(1.455)), .040]]}
    return F


# ================================================================= DUMMIES (the Tailor's mannequins)
def dummy(bulk=1.0, H=1.84):
    F = Fig(H=H, female=False, shoulder=.186 * (1 + (bulk - 1) * .8), hipw=.090 * (1 + (bulk - 1) * .5), headk=.98, sole=.032)
    Y, J, k, b = F.Y, F.J, F.k, bulk
    linen, coat = hexc('#cdbd9c'), hexc('#4a5238')
    out = []
    Hd = Part('linen', linen, M_LINEN, .02, h=.0044, wk=50)
    c = F.hc
    Hd.add(ellipsoid(c + v(0, .012, -.004), v(.074, .104, .088)), 'head', .02)
    Hd.add(ellipsoid(c + v(0, -.040, .022), v(.054, .062, .060)), 'head', .04)
    Hd.add(rcone(J['neck'] + v(0, -.03, 0), J['head'] + v(0, .02, 0), .044, .040), 'neck', .015)
    out.append(Hd)
    Kn = Part('collarbrass', hexc('#b98a3a'), M_METAL, .9, h=.0036, wk=60)
    Kn.add(torus(J['head'] + v(0, -.028, 0), .0455, .0065), 'neck', .003)
    out.append(Kn)
    C = Part('raincoat', coat, M_LEATHER, .30, h=.0072, wk=45)
    q = lambda r: r * b
    C.add(loft([(Y(.955), q(.182), q(.146), 0), (Y(1.03), q(.176), q(.142), 0), (Y(1.12), q(.176), q(.140), .002), (Y(1.24), q(.188), q(.144), .004),
                (Y(1.33), q(.196), q(.142), .002), (Y(1.395), q(.182), q(.122), -.006), (Y(1.44), q(.132), q(.100), -.012), (Y(1.478), .088, .084, -.010)], 2.4), 'chest', .03)
    arms(C, F, (q(.0720), q(.0660), q(.0600), q(.0580), q(.0540)), k=.04)
    C.disp = limb_folds(F, .0036, 120)
    out.append(C)
    # hood pushed half back
    Ho = Part('hoodcoat', coat * .9, M_LEATHER, .30, h=.0056, wk=45)
    Ho.add(ellipsoid(c + v(0, .012, -.030), v(.104, .122, .112)), 'head', .02).hollow(.0050)
    Ho.cut(halfspace(c + v(0, 0, .010), (0, -.42, -1.0)), .006)
    Ho.cut(halfspace(c + v(0, -.118, 0), (0, 1, 0)), .006)
    out.append(Ho)
    # flap collar, belt, straps
    Cl = Part('flap', coat * .82, M_LEATHER, .30, h=.0050, wk=50)
    for sx in (1, -1):
        Cl.add(ribbon([(.020 * sx, Y(1.492), -.098), (.078 * sx, Y(1.488), -.060), (.104 * sx, Y(1.466), .010), (.076 * sx, Y(1.425), q(.090)), (.034 * sx, Y(1.385), q(.128))],
                      [.026, .028, .032, .034, .020], .0060, [(.2 * sx, .5, -1), (.8 * sx, .6, -.6), (1 * sx, .8, .1), (.6 * sx, .6, .8), (.3 * sx, .4, 1)]), 'chest', .01)
    Cl.add(loft([(Y(1.040), q(.184), q(.150), 0), (Y(1.060), q(.183), q(.149), 0), (Y(1.082), q(.182), q(.147), 0)], 2.4, capk=.006), 'spine', .01)
    out.append(Cl)
    T = Part('legs', hexc('#23242b'), M_CLOTH, .05, h=.0080, wk=50)
    T.add(loft([(Y(.875), q(.120), q(.098), -.006), (Y(.93), q(.152), q(.116), -.008), (Y(.985), q(.150), q(.112), 0)], 2.3), 'hips', .03)
    legs(T, F, (q(.0900), q(.0800), q(.0660), q(.0640), q(.0560)), k=.035)
    T.disp = limb_folds(F, .0030, 130)
    out.append(T)
    out += shoes(F, hexc('#15151a'), hexc('#0b0b0e'), sole=.032, w=1.08, l=1.0, shaft=.26, shaft_r=(.054, .062), spec=.5)
    out.append(hand_part(F, hexc('#a97a45'), M_LEATHER, thick=1.10, name='woodhands', spec=.4))
    F.parts = out
    F.weights_fix = {'raincoat': torso_fix(F)}
    F.cloth = {'waist': [float(Y(.99)), .182 * b, .146 * b, .0]}
    return F


# ================================================================= MOTHER
def bun_hair(F, color, bun=True, length=0.0, seed=0, fringe=True, spec=.4):
    H = Hair(F, color, spec=spec, h=.0044)
    H.skull(.006)
    P, c, k = H.P, H.c, H.k
    A = lambda x, y, z: c + v(x, y, z) * k
    P.cut(ellipsoid(A(0, -.034, .076), v(.0610, .0840, .0600) * k), .006)
    P.cut(box(A(0, -.100, 0), v(.2, .050, .2) * k), .010)
    L = H.lock
    if fringe:
        for az in (-40, -22, -6, 12, 30, 46):
            s_ = np.sin(np.radians(az))
            L(az, 58, [(.030 * s_ + .012 * np.sign(az), .006, .032), (.030 * s_, -.016, .016), (.018 * s_, -.034, -.004)], .019, .010, 'hairF')
    for az in (62, 84, 106, 128, 150, 172, 194, 216, 238, 260, 282, 298):
        s_, c_ = np.sin(np.radians(az)), np.cos(np.radians(az))
        st = [(.012 * s_, -.028, .012 * c_), (.002 * s_, -.034, .002 * c_ - .004)]
        n = int(length / .04)
        st += [(.002 * s_ * (-1) ** i, -.040, .002 * c_) for i in range(n)]
        if not n:
            st += [(-.012 * s_, -.010, -.014)]
        L(az, 44, st, .026, .012, 'hairB' if 110 < az < 250 else ('hairL' if az < 180 else 'hairR'))
    if bun:
        P.add(ellipsoid(A(0, .030, -.128), v(.040, .038, .034) * k), 'hairB', .010)
        P.add(torus(A(0, .028, -.108), .024 * k, .008 * k, (0, 0, 1)), 'hairB', .004)
    return P


def mother():
    F = Fig(H=1.63, female=True, shoulder=.150, hipw=.086, headk=.98, sole=.02)
    Y, J = F.Y, F.J
    skin, card = hexc('#dba883'), hexc('#5d7a5c')
    out = [head_part(F, skin, 'f', jaw=.92, nose=.86, chin=.86, neck=.90), tied_hair(F, hexc('#4a2e22'), seed=3)]
    B = Part('blouse', hexc('#d8cdb8'), M_CLOTH, .03, h=.0064, wk=55)
    B.add(loft([(Y(.97), .142, .108, 0), (Y(1.08), .126, .096, .002), (Y(1.18), .137, .106, .006), (Y(1.275), .152, .122, .012), (Y(1.35), .154, .110, .002),
                (Y(1.41), .130, .086, -.008), (Y(1.45), .080, .068, -.014)], 2.2), 'chest', .03)
    out.append(B)
    C = Part('cardigan', card, M_CLOTH, .02, h=.0062, wk=55)
    C.add(loft([(Y(.905), .190, .152, 0), (Y(1.00), .176, .140, 0), (Y(1.08), .154, .122, .002), (Y(1.18), .152, .119, .006), (Y(1.275), .166, .134, .010),
                (Y(1.35), .168, .124, .002), (Y(1.41), .144, .098, -.008), (Y(1.448), .092, .080, -.014)], 2.25), 'chest', .03)
    arms(C, F, (.0560, .0520, .0490, .0470, .0420), cuff=(.0450, .05), k=.035)
    C.disp = limb_folds(F, .0032, 130)
    C.cut(lambda p: np.maximum(np.abs(p[:, 0]) - (.030 + .05 * np.clip(Y(1.42) - p[:, 1], 0, 1)), .02 - p[:, 2]), .006)
    C.cut(offset(lambda p: B.eval(p), .0015), .002)
    out.append(C)
    T = Part('tights', hexc('#6b5a55'), M_CLOTH, .05, h=.0070, wk=55)
    T.add(loft([(Y(.88), .118, .094, -.008), (Y(.935), .152, .114, -.010), (Y(.985), .146, .108, -.004)], 2.2), 'hips', .03)
    legs(T, F, (.0800, .0680, .0510, .0500, .0360), k=.035)
    out.append(T)
    out += shoes(F, hexc('#5a4334'), hexc('#2b221d'), sole=.02, w=.92, l=.96, spec=.15)
    out.append(hand_part(F, skin, M_SKIN))
    F.parts = out
    F.weights_fix = {'blouse': torso_fix(F), 'cardigan': torso_fix(F)}
    F.cloth = {'waist': [float(Y(1.03)), .140, .108, .0]}
    return F


# ================================================================= CROWD
def crowd(kind):
    spec = {
        'cA': dict(H=1.78, female=False, sh=.186), 'cB': dict(H=1.66, female=True, sh=.152), 'cC': dict(H=1.72, female=False, sh=.176),
        'cD': dict(H=1.70, female=False, sh=.182), 'cE': dict(H=1.70, female=True, sh=.154),
    }[kind]
    F = Fig(H=spec['H'], female=spec['female'], shoulder=spec['sh'], sole=.028)
    Y, J, fe = F.Y, F.J, spec['female']
    skin = hexc({'cA': '#d9a57f', 'cB': '#e3b594', 'cC': '#8d5a3c', 'cD': '#cf9a77', 'cE': '#6f4630'}[kind])
    W = hexc('#ffffff')
    out = [head_part(F, skin, 'f' if fe else 'm', neck=.95)]
    hc = {'cA': '#2a211d', 'cB': '#54392a', 'cC': '#15120f', 'cD': '#8f8a84', 'cE': '#1a1310'}[kind]
    if kind in ('cB', 'cE'):
        out.append(tied_hair(F, hexc(hc), bun=(kind == 'cB'), length=.17 if kind == 'cE' else 0, seed=ord(kind[1]), h=.0050))
    else:
        out.append(short_hair(F, hexc(hc), seed=ord(kind[1]), fringe={'cA': .5, 'cC': .9, 'cD': .3}[kind], part={'cA': 1, 'cC': -.6, 'cD': 1}[kind], h=.0050, volume={'cA': .8, 'cC': 1.15, 'cD': .6}[kind]))
    b = 1.0 if fe else 1.08
    # outer layer tinted at run time (white here)
    C = Part('tintA', W, M_CLOTH, .05, h=.0092, wk=48)
    hem = {'cA': .80, 'cB': .82, 'cC': .95, 'cD': .92, 'cE': .95}[kind]
    q = lambda r: r * b
    C.add(loft([(Y(hem), q(.176 if hem < .9 else .166), q(.142), 0), (Y(1.0), q(.164), q(.128), 0), (Y(1.09), q(.150 if fe else .160), q(.118), .002), (Y(1.20), q(.158), q(.122), .004),
                (Y(1.29), q(.170), q(.130), .006), (Y(1.365), q(.168), q(.118), -.002), (Y(1.42), q(.136), q(.094), -.010), (Y(1.462), .086, .080, -.014)], 2.3), 'chest', .03)
    arms(C, F, (q(.0620), q(.0580), q(.0530), q(.0510), q(.0450)), k=.035)
    C.disp = limb_folds(F, .0030, 120)
    out.append(C)
    if kind in ('cA', 'cD', 'cB'):
        Cl = Part('tintB', W, M_CLOTH, .05, h=.0060, wk=50)
        for sx in (1, -1):
            Cl.add(ribbon([(.018 * sx, Y(1.490), -.090), (.070 * sx, Y(1.486), -.056), (.092 * sx, Y(1.462), .010), (.076 * sx, Y(1.40), q(.106)), (.030 * sx, Y(1.28), q(.139))],
                          [.022, .024, .028, .032, .014], .0085, [(.2 * sx, .5, -1), (.8 * sx, .6, -.6), (1 * sx, .8, .1), (.6 * sx, .5, .8), (.3 * sx, .2, 1)]), 'chest', .01)
        out.append(Cl)
    if kind == 'cC':
        Hd = Part('tintB', W, M_CLOTH, .03, h=.0066, wk=45)
        Hd.add(torus((0, Y(1.462), -.022), .0820, .0240, (0, 1, .42), 1.06, 1.0), 'chest', .02)
        Hd.add(ellipsoid((0, Y(1.430), -.100), v(.092, .054, .040)), 'chest', .03)
        out.append(Hd)
    if kind == 'cE':
        Hd = Part('tintB', W, M_CLOTH, .03, h=.0066, wk=45)
        Hd.add(torus((0, Y(1.450), -.004), .0840, .0250, (.1, 1, .20), 1.05, 1.0), 'chest', .02)
        out.append(Hd)
    if kind == 'cD':
        Ht = Part('tintB2', W, M_CLOTH, .05, h=.0056, wk=60)
        c = F.hc
        Ht.add(ellipsoid(c + v(0, .066, -.012), v(.090, .062, .104)), 'head', .01)
        Ht.cut(halfspace(c + v(0, .040, 0), (0, 1, .10)), .004)
        Ht.add(ellipsoid(c + v(0, .046, .000), v(.132, .012, .150)), 'head', .012)
        out.append(Ht)
    T = Part('tintC', W, M_CLOTH, .05, h=.0098, wk=48)
    T.add(loft([(Y(.875), .120, .096, -.008), (Y(.93), .154, .116, -.010), (Y(.99), .150, .112, -.004)], 2.2), 'hips', .03)
    r = (.0820, .0700, .0540, .0520, .0420) if fe else (.0900, .0800, .0650, .0620, .0560)
    legs(T, F, r, k=.035)
    out.append(T)
    out += shoes(F, hexc('#2a2628'), hexc('#121114'), sole=.028, w=1.0, l=1.0)
    for p in out[-2:]:
        p.h = .0085
    hp = hand_part(F, skin, M_SKIN)
    hp.h = .0046
    out.append(hp)
    out[0].h = .0048
    for q_ in out:
        q_.h *= 1.42
    F.parts = out
    F.weights_fix = {'tintA': torso_fix(F)}
    F.cloth = {}
    return F


# ================================================================= BABY
def baby():
    F = Fig(H=.56, female=True, shoulder=.052, hipw=.028, headk=.62, armk=1.0, sole=.01)
    Y, J, c = F.Y, F.J, F.hc
    skin, yel = hexc('#efbf9f'), hexc('#e8b93a')
    out = [head_part(F, skin, 'f', jaw=.98, nose=.45, cheek=1.12, chin=1.05, neck=.9, lips=.75)]
    out[0].h = .0026
    B = Part('blanket', yel, M_CLOTH, .03, h=.0036, wk=60)
    B.add(loft([(.012, .040, .036, .0), (.06, .074, .064, 0), (.16, .100, .084, .004), (.27, .108, .090, .006), (.37, .104, .086, .004), (.44, .084, .072, 0), (.475, .058, .054, 0)], 2.1), 'chest', .02)
    B.disp = lambda p: .0036 * np.sin(p[:, 1] * 70 + 5 * p[:, 0] * 10 + 2 * np.sin(p[:, 2] * 40)) + .0024 * np.sin(np.arctan2(p[:, 0], p[:, 2]) * 7 + p[:, 1] * 40)
    out.append(B)
    H = Part('wrap', yel * .95, M_CLOTH, .03, h=.0034, wk=60)
    H.add(ellipsoid(c + v(0, -.004, -.016), v(.078, .086, .082)), 'head', .01).hollow(.0060)
    H.cut(halfspace(c + v(0, 0, .012), (0, -.18, -1.0)), .004)
    H.cut(halfspace(c + v(0, -.075, 0), (0, 1, 0)), .004)
    H.disp = lambda p: .0022 * np.sin(np.arctan2(p[:, 0], p[:, 1] - c[1]) * 9)
    out.append(H)
    T = Part('tuft', hexc('#3a241a'), M_HAIR, .3, h=.0028, wk=60)
    for a in (-18, 0, 20):
        s_ = np.sin(np.radians(a))
        T.add(ribbon([c + v(.010 * s_, .060, .036), c + v(.020 * s_ + .004, .050, .052), c + v(.030 * s_ + .008, .036, .056)], [.007, .006, .001], .004, [(0, 1, .5), (0, .6, 1), (0, .2, 1)]), 'head', .002)
    out.append(T)
    S = Part('sleeve', hexc('#f2e7cf'), M_CLOTH, .03, h=.0032, wk=90)
    arms(S, F, (.0200, .0190, .0185, .0180, .0165), cuff=(.0178, .010), k=.006, clav=False)
    out.append(S)
    out.append(hand_part(F, skin, M_SKIN, thick=1.55))
    out[-1].h = .0017
    F.parts = out
    F.weights_fix = {}
    F.cloth = {}
    return F


CAST = {
    'baby': baby,
    'ravel': ravel, 'joon': joon, 'tailor': tailor, 'dummy': dummy, 'bale': lambda: dummy(1.62, 2.45), 'mother': mother,
    'cA': lambda: crowd('cA'), 'cB': lambda: crowd('cB'), 'cC': lambda: crowd('cC'), 'cD': lambda: crowd('cD'), 'cE': lambda: crowd('cE'),
}
