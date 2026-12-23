"""Hard-surface props for LOOSE THREAD. blender -b --factory-startup -P blender/build_props.py
Everything is modelled along +z (muzzle / blade tip / direction of travel), +y up."""
import json
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'assets')


def lin(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]


class Prop:
    def __init__(s, name):
        s.name, s.P, s.N, s.C, s.T, s.n = name, [], [], [], [], 0

    def mesh(s, bm, color, spec=.2, bevel=0., seg=2, angle=32, emis=0, M=None):
        me = bpy.data.meshes.new('t')
        if M is not None:
            bm.transform(M)
            if M.to_3x3().determinant() < 0:
                bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new('t', me)
        bpy.context.scene.collection.objects.link(ob)
        if bevel:
            m = ob.modifiers.new('b', 'BEVEL')
            m.width, m.segments, m.limit_method, m.angle_limit = bevel, seg, 'ANGLE', math.radians(28)
            m.harden_normals = False
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        e = bpy.data.meshes.new_from_object(ev)
        e.set_sharp_from_angle(angle=math.radians(angle))
        e.calc_loop_triangles()
        nl = len(e.loops)
        vi = np.empty(nl, np.int32); e.loops.foreach_get('vertex_index', vi)
        co = np.empty(len(e.vertices) * 3, np.float32); e.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
        nr = np.empty(nl * 3, np.float32); e.corner_normals.foreach_get('vector', nr); nr = nr.reshape(-1, 3)
        tr = np.empty(len(e.loop_triangles) * 3, np.int32); e.loop_triangles.foreach_get('loops', tr)
        key = np.round(np.concatenate([co[vi], nr * .5], 1), 4)
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        inv = inv.reshape(-1)
        c = lin(color) if isinstance(color, str) else color
        s.P.append(co[vi][first]); s.N.append(nr[first])
        s.C.append(np.tile(np.array([*c, spec + (2 if emis else 0)], np.float32), (len(first), 1)))
        s.T.append(inv[tr].reshape(-1, 3) + s.n); s.n += len(first)
        bpy.data.objects.remove(ob); bpy.data.meshes.remove(me); bpy.data.meshes.remove(e)
        return s

    # ---- shapes
    def box(s, c, size, color, spec=.2, r=.002, rot=None, seg=2, taper=None, **k):
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
        for v in bm.verts:
            if taper:
                f = 1 + (taper - 1) * (v.co.z + .5)
                v.co.x *= f; v.co.y *= f
            v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
        M = Matrix.Translation(c) @ (rot.to_4x4() if rot else Matrix.Identity(4))
        return s.mesh(bm, color, spec, r, seg, M=M, **k)

    def cyl(s, a, b, r1, color, spec=.2, r2=None, n=20, bevel=0., cap=True, **k):
        a, b = Vector(a), Vector(b); d = b - a
        bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=cap, segments=n, radius1=r1, radius2=r1 if r2 is None else r2, depth=d.length)
        M = Matrix.Translation((a + b) / 2) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        return s.mesh(bm, color, spec, bevel, M=M, **k)

    def ball(s, c, r, color, spec=.2, sc=(1, 1, 1), **k):
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=r)
        return s.mesh(bm, color, spec, M=Matrix.Translation(c) @ Matrix.Diagonal((*sc, 1)), angle=80, **k)

    def lathe(s, prof, color, spec=.2, n=28, M=None, angle=40, **k):
        """prof = [(radius, y), ...] spun around +y"""
        bm = bmesh.new(); rings = []
        for r, y in prof:
            rings.append([bm.verts.new((r * math.cos(t * 2 * math.pi / n), y, r * math.sin(t * 2 * math.pi / n))) for t in range(n)] if r > 1e-5 else [bm.verts.new((0, y, 0))])
        for a, b in zip(rings, rings[1:]):
            for i in range(n):
                j = (i + 1) % n
                q = [a[i % len(a)], a[j % len(a)], b[j % len(b)], b[i % len(b)]]
                q = list(dict.fromkeys(q))
                if len(q) > 2:
                    bm.faces.new(q)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return s.mesh(bm, color, spec, M=M, angle=angle, **k)

    def extrude(s, poly, t, color, spec=.2, bevel=.002, M=None, axis='x', seg=2, holes=(), **k):
        """2-D outline (u, v) extruded by thickness t, centred. axis x: (u,v)->(z,y); axis y: ->(x,z); axis z: ->(x,y)"""
        cu = bpy.data.curves.new('c', 'CURVE'); cu.dimensions = '2D'; cu.fill_mode = 'BOTH'; cu.extrude = t / 2
        for pl in (poly, *holes):
            sp = cu.splines.new('POLY'); sp.points.add(len(pl) - 1); sp.use_cyclic_u = True
            for p, (u, v) in zip(sp.points, pl):
                p.co = (u, v, 0, 1)
        ob = bpy.data.objects.new('c', cu); bpy.context.scene.collection.objects.link(ob)
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bpy.data.objects.remove(ob); bpy.data.meshes.remove(me)
        bmesh.ops.dissolve_limit(bm, angle_limit=.01, verts=bm.verts, edges=bm.edges); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        A = {'z': Matrix.Identity(4), 'x': Matrix(((0, 0, 1, 0), (0, 1, 0, 0), (1, 0, 0, 0), (0, 0, 0, 1))), 'y': Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))}[axis]
        return s.mesh(bm, color, spec, bevel, seg, M=(M or Matrix.Identity(4)) @ A, **k)

    def tube(s, pts, r, color, spec=.2, n=10, closed=False, **k):
        pts = [Vector(p) for p in pts]; bm = bmesh.new(); rings = []; m = len(pts)
        up = Vector((0, 1, 0)); prev = None
        for i, p in enumerate(pts):
            a = pts[(i - 1) % m] if (closed or i) else p; b = pts[(i + 1) % m] if (closed or i < m - 1) else p
            d = (b - a).normalized()
            x = prev - d * prev.dot(d) if prev else (up.cross(d) if abs(d.y) < .95 else Vector((1, 0, 0)).cross(d))
            x.normalize(); prev = x; y = d.cross(x); rr = r(i / (m - 1)) if callable(r) else r
            rings.append([bm.verts.new(p + (x * math.cos(t * 2 * math.pi / n) + y * math.sin(t * 2 * math.pi / n)) * rr) for t in range(n)])
        for i in range(m if closed else m - 1):
            a, b = rings[i], rings[(i + 1) % m]
            for t in range(n):
                bm.faces.new((a[t], a[(t + 1) % n], b[(t + 1) % n], b[t]))
        if not closed:
            bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return s.mesh(bm, color, spec, angle=50, **k)


R = lambda ax, deg: Matrix.Rotation(math.radians(deg), 3, ax)
props = []


def new(n):
    p = Prop(n); props.append(p); return p


arc = lambda c, r, a0, a1, n: [(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]

# ------------------------------------------------------------------ Ravel's pistol: a spool where the hammer should be
g = new('pistol'); K, BR, RD, ST = '#15151d', '#c8923c', '#d0202a', '#7d8494'
g.extrude([(-.070, .018), (.155, .018), (.165, .030), (.165, .052), (-.062, .056), (-.076, .044)], .026, K, .7, .003)
g.extrude([(-.060, .020), (.095, .020), (.092, .002), (.030, -.002), (.022, .004), (-.050, .006)], .022, ST, .8, .002)
g.extrude([(-.062, .010), (-.014, .010), (-.030, -.100), (-.080, -.092)], .028, '#3a1a16', .3, .006)
g.tube([(0, .002, .030), (0, -.024, .026), (0, -.030, .006), (0, -.018, -.010)], .0035, ST, .8)
g.cyl((0, .040, .150), (0, .040, .182), .0105, BR, .9, bevel=.001); g.cyl((0, .040, .181), (0, .040, .1835), .0060, '#050505', 0)
for x in (-.016, .016):
    g.cyl((x * .8, .040, -.040), (x * 1.25, .040, -.040), .0230, BR, .9, bevel=.0015)
g.cyl((-.0135, .040, -.040), (.0135, .040, -.040), .0195, RD, .15, n=28)
g.box((0, .0585, .140), (.004, .007, .010), BR, .8, .001); g.box((0, .0590, -.020), (.012, .006, .008), BR, .8, .001)
for i in range(6):
    g.box((0, .040, .020 + i * .011), (.0275, .016, .0035), '#2a2a36', .7, .0006)

# ------------------------------------------------------------------ the dummies' gun: an old sewing machine that spits lead
g = new('smg'); EN, GO = '#101014', '#c79a3f'
g.extrude([(-.16, .010), (.10, .010), (.13, .030), (.26, .034), (.28, .050), (.28, .092), (.10, .100), (.02, .118), (-.14, .108), (-.18, .070)], .050, EN, .8, .012, seg=3)
g.cyl((0, .064, .27), (0, .064, .42), .0165, '#3b3f49', .8, bevel=.002); g.cyl((0, .064, .41), (0, .064, .47), .0120, GO, .9, r2=.0090, bevel=.001)
g.cyl((0, .064, .468), (0, .064, .471), .0062, '#020202', 0)
for z in (.30, .33, .36, .39):
    g.cyl((0, .064, z), (0, .064, z + .008), .0215, '#24262e', .7, bevel=.001)
g.cyl((.026, .070, -.090), (.046, .070, -.090), .046, EN, .8, bevel=.004); g.cyl((.044, .070, -.090), (.050, .070, -.090), .030, GO, .9, bevel=.002)   # hand wheel
g.cyl((.050, .098, -.090), (.074, .098, -.090), .006, '#e8dcc0', .4, bevel=.001)
g.cyl((-.030, -.035, .055), (.030, -.035, .055), .066, '#8f1a22', .2, n=36, bevel=.002)
for x in (-.036, .036):
    g.cyl((x - .004, -.035, .055), (x + .004, -.035, .055), .074, GO, .9, n=36, bevel=.002)
g.box((0, .010, .055), (.040, .040, .060), EN, .7, .006)
g.extrude([(-.120, .020), (-.070, .020), (-.085, -.095), (-.135, -.085)], .036, '#5a3a1e', .35, .010)
g.tube([(0, .050, -.17), (0, .040, -.26), (0, -.020, -.36), (0, -.080, -.36), (0, -.030, -.25), (0, .020, -.17)], .010, EN, .8)
g.extrude([(.170, .030), (.215, .030), (.205, -.060), (.175, -.060)], .032, '#5a3a1e', .35, .008)
for z in (-.10, -.02, .06, .20):   # gold filigree
    g.tube([(.0262, .055 + .012 * math.sin(i * .9 + z * 9), z + i * .010) for i in range(7)], .0016, GO, .9, n=6); g.tube([(-.0262, .055 + .012 * math.sin(i * .9 + z * 9), z + i * .010) for i in range(7)], .0016, GO, .9, n=6)

# ------------------------------------------------------------------ the Bale's rotary: six needles on a crank
g = new('rotarybody')
g.cyl((0, 0, -.35), (0, 0, .10), .125, EN, .8, bevel=.02, n=32); g.cyl((0, 0, .09), (0, 0, .13), .135, GO, .9, bevel=.006, n=32)
g.cyl((.14, .03, -.20), (.18, .03, -.20), .15, EN, .8, bevel=.008, n=36); g.cyl((.18, .03, -.20), (.19, .03, -.20), .09, GO, .9, bevel=.003, n=36)
g.tube([(0, .12, -.25), (0, .24, -.20), (0, .24, .02), (0, .12, .06)], .020, '#5a3a1e', .35); g.box((0, -.17, -.20), (.10, .14, .16), '#8f1a22', .3, .02)
g.tube([(-.05, -.16, -.34), (-.05, -.26, -.38), (-.05, -.28, -.30)], .022, '#5a3a1e', .35)
g = new('rotarybarrels')
for i in range(6):
    a = i * math.pi / 3; x, y = .062 * math.cos(a), .062 * math.sin(a)
    g.cyl((x, y, .10), (x, y, .92), .0200, '#5b606c', .9, n=14); g.cyl((x, y, .92), (x, y, .94), .0120, '#020202', 0, n=12)
for z in (.30, .60, .88):
    g.cyl((0, 0, z), (0, 0, z + .03), .092, GO if z > .8 else '#24262e', .8, n=30, bevel=.004)

# ------------------------------------------------------------------ the Tailor's shears, one blade each hand
for nm, sx in (('bladeA', 1), ('bladeB', -1)):
    g = new(nm); SI, IV = '#dfe6f2', '#1a1418'
    out = [(.02, -.020), (.10, -.034), (.30, -.040), (.60, -.034), (.86, -.016), (1.02, .012), (.84, .016), (.50, .020), (.16, .022), (.02, .018)]
    g.extrude(out, .0080, SI, 1.0, .0030, seg=1); g.extrude([(.06, .010), (.50, .006), (.84, .004), (.84, .012), (.50, .017), (.06, .018)], .0125, '#aab4c6', 1.0, .003, seg=1)
    g.cyl((-.012, .0, .045), (.012, .0, .045), .0210, GO, .95, bevel=.003); g.cyl((-.0145, .0, .045), (.0145, .0, .045), .0085, IV, .5, bevel=.002)
    g.extrude([(.03, -.014), (.03, .014), (-.10, .016), (-.12, .0), (-.10, -.012)], .018, IV, .6, .005)
    ring = [(sx * 0, .012 + .050 * math.cos(t * math.tau / 28), -.185 + .092 * math.sin(t * math.tau / 28)) for t in range(28)]
    g.tube(ring, .0115, IV, .7, closed=True, n=12); g.tube([(0, .002, -.10), (0, .004, -.095), (0, .006, -.090)], .013, GO, .9)

# snips, card, needle, thimble-sized things
g = new('snips')
for sx in (1, -1):
    g.extrude([(.0, sx * .002), (.055, sx * .001), (.050, sx * .008), (.0, sx * .012)], .0022, '#d9a441', 1., .0006); g.tube([(0, sx * .007, .002), (0, sx * .014, -.020), (0, sx * .013, -.050), (0, sx * .004, -.066), (0, 0, -.068)], .0034, '#d9a441', .95)
g = new('needle'); g.cyl((0, 0, -.40), (0, 0, .30), .0070, '#e6ecf6', 1., n=12); g.cyl((0, 0, .30), (0, 0, .46), .0070, '#e6ecf6', 1., r2=.0004, n=12); g.tube([(0, .010 * math.sin(t * math.tau / 14), -.425 + .034 * math.cos(t * math.tau / 14)) for t in range(14)], .0050, '#e6ecf6', 1., closed=True, n=8)
g = new('pin'); g.cyl((0, 0, -.030), (0, 0, .030), .0009, '#e6ecf6', 1., r2=.0003, n=8); g.ball((0, 0, -.032), .0042, '#ff2a30', .8)

# ------------------------------------------------------------------ stroller (old, mended)
g = new('stroller'); FR, CL = '#6d7480', '#5b4a6b'
for x in (-.23, .23):
    g.tube([(x, .16, .36), (x, .46, .06), (x, .92, -.42), (x * .92, 1.02, -.50)], .011, FR, .7); g.tube([(x, .16, -.34), (x, .50, .10), (x, .62, .26)], .011, FR, .7)
g.tube([(-.21, 1.02, -.50), (-.12, 1.045, -.515), (.12, 1.045, -.515), (.21, 1.02, -.50)], .016, '#17171c', .3)
g.tube([(-.23, .30, -.12), (.23, .30, -.12)], .009, FR, .7); g.tube([(-.23, .32, .20), (.23, .32, .20)], .009, FR, .7)
g.extrude([(-.22, .40), (.20, .34), (.30, .40), (.30, .46), (.18, .43), (-.14, .50), (-.36, .84), (-.41, .82)], .42, CL, .05, .02)
g.box((0, .335, .02), (.34, .05, .34), '#3e3350', .05, .02); g.box((.10, .48, .245), (.12, .09, .02), '#c9a04a', .05, .006, rot=R('X', -30)); g.box((-.12, .70, -.265), (.11, .11, .02), '#7a9a6b', .05, .006, rot=R('X', 32))
hood = []
for i in range(7):
    a = math.radians(66 + i * 15); hood.append([(math.cos(t) * .225, .60 + math.sin(a) * .40 * (.35 + .65 * math.sin(t)) * 1.0, -.25 + math.cos(a) * .42 * (.25 + .75 * math.sin(t))) for t in [math.pi * j / 14 for j in range(15)]])
bm = bmesh.new(); V_ = [[bm.verts.new(p) for p in r] for r in hood]
for r0, r1 in zip(V_, V_[1:]):
    for j in range(14):
        bm.faces.new((r0[j], r0[j + 1], r1[j + 1], r1[j]))
bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=.012); g.mesh(bm, '#6b587c', .05, angle=30)
for r in hood[::2]:
    g.tube(r, .008, FR, .5, n=6)
g = new('wheel'); g.tube([(0, .115 * math.cos(t * math.tau / 30), .115 * math.sin(t * math.tau / 30)) for t in range(30)], .017, '#1b1b20', .15, closed=True); g.cyl((-.012, 0, 0), (.012, 0, 0), .026, FR, .7, bevel=.003)
for i in range(8):
    a = i * math.pi / 4; g.cyl((0, 0, 0), (0, .105 * math.cos(a), .105 * math.sin(a)), .0036, FR, .8, n=8)

# ------------------------------------------------------------------ bar furniture and glass
g = new('stool'); g.lathe([(0, .74), (.17, .74), (.19, .765), (.19, .79), (.165, .815), (0, .82)], '#7a1f26', .4); g.lathe([(0, .0), (.21, .0), (.21, .015), (.05, .035), (.026, .06), (.026, .72), (.07, .74), (0, .745)], '#b98a3e', .9); g.tube([(.16 * math.cos(t * math.tau / 28), .28, .16 * math.sin(t * math.tau / 28)) for t in range(28)], .010, '#b98a3e', .9, closed=True)
for a in range(4):
    g.cyl((0, .28, 0), (.16 * math.cos(a * math.pi / 2), .28, .16 * math.sin(a * math.pi / 2)), .007, '#b98a3e', .9, n=8)
g = new('table'); g.lathe([(0, .70), (.40, .70), (.42, .712), (.42, .735), (.40, .745), (0, .745)], '#3b2016', .55, n=40); g.lathe([(0, 0), (.25, 0), (.25, .02), (.06, .05), (.032, .10), (.032, .66), (.10, .70), (0, .70)], '#17130f', .5)
g = new('chair'); W_ = '#4a2718'
for x in (-.17, .17):
    g.tube([(x, 0, .18), (x, .44, .17)], .015, W_, .4); g.tube([(x, 0, -.20), (x, .44, -.17), (x * .95, .92, -.26)], .015, W_, .4)
g.box((0, .455, 0), (.40, .04, .38), '#7a1f26', .3, .015); g.tube([(-.16, .90, -.257), (-.08, .955, -.275), (.08, .955, -.275), (.16, .90, -.257)], .020, W_, .4)
for x in (-.08, 0, .08):
    g.tube([(x, .47, -.18), (x, .93, -.268)], .009, W_, .4)
bt = {'bottleA': ([(0, 0), (.036, 0), (.038, .006), (.038, .165), (.030, .200), (.0135, .230), (.0130, .285), (.0155, .287), (.0155, .300), (0, .300)]), 'bottleB': ([(0, 0), (.044, 0), (.046, .008), (.046, .120), (.034, .150), (.014, .170), (.013, .225), (.016, .227), (.016, .240), (0, .240)]), 'bottleC': ([(0, 0), (.030, 0), (.031, .005), (.031, .200), (.024, .235), (.0125, .260), (.0120, .330), (.015, .332), (.015, .345), (0, .345)])}
for n_, pf in bt.items():
    g = new(n_); g.lathe(pf, '#ffffff', .9, n=18); ys = pf[3][1]; rr = pf[3][0]; g.lathe([(rr + .0008, ys * .28), (rr + .0008, ys * .82)], '#e9dfc4', .05, n=18); top = pf[-1][1]; g.lathe([(0, top), (.0135, top), (.0135, top + .020), (0, top + .020)], '#1a1512', .4, n=14)
g = new('tumbler'); g.lathe([(0, .006), (.030, .006), (.036, .085), (.040, .085), (.034, 0), (0, 0)], '#ffffff', 1., n=20)
g = new('tray'); g.lathe([(0, 0), (.185, 0), (.205, .018), (.212, .018), (.190, -.006), (0, -.006)], '#cfd5df', 1., n=44); g.lathe([(.150, .0015), (.156, .0015)], '#8d95a5', 1., n=44)
g = new('shaker'); g.lathe([(0, 0), (.036, 0), (.046, .13), (.047, .14), (.042, .145), (.030, .185), (.020, .195), (.020, .215), (0, .218)], '#d8dde6', 1.)
g = new('extinguisher'); g.lathe([(0, 0), (.070, 0), (.075, .01), (.075, .36), (.060, .41), (.026, .435), (.026, .46), (0, .46)], '#c41c22', .7); g.box((0, .49, .02), (.03, .04, .12), '#18181c', .5, .006); g.tube([(0, .47, .05), (0, .44, .14), (0, .28, .15), (0, .18, .10)], .012, '#101014', .3); g.lathe([(.0765, .12), (.0765, .28)], '#efe8d8', .1)
g = new('lamp'); g.lathe([(.030, .16), (.030, .13), (.17, .01), (.18, 0), (.172, 0), (.026, .118)], '#1d5a4a', .7); g.ball((0, .035, 0), .045, '#fff2cc', 0, emis=1); g.cyl((0, .15, 0), (0, .19, 0), .034, '#c79a3f', .9, bevel=.004)
g = new('mic'); g.cyl((0, 0, 0), (0, .02, 0), .15, '#17171c', .6, bevel=.004, n=30); g.cyl((0, .02, 0), (0, 1.35, 0), .009, '#9aa2b0', .9, n=12); g.ball((0, 1.42, .02), .045, '#c9cfda', .9, (1, 1.4, 1))

json_, blob = {}, b''
for p in props:
    P, N, C, T = (np.concatenate(x) for x in (p.P, p.N, p.C, p.T))
    parts = [P.astype('<f4').tobytes(), N.astype('<f4').tobytes(), C.astype('<f4').tobytes(), T.astype('<u4').tobytes()]
    json_[p.name] = dict(o=len(blob), v=len(P), t=len(T), min=P.min(0).round(4).tolist(), max=P.max(0).round(4).tolist()); blob += b''.join(parts)
os.makedirs(OUT, exist_ok=True)
open(os.path.join(OUT, 'props.bin'), 'wb').write(blob); json.dump(json_, open(os.path.join(OUT, 'props.json'), 'w'))
print('PROPS', len(props), 'items', sum(v['t'] for v in json_.values()), 'tris', round(len(blob) / 1e6, 2), 'MB')
