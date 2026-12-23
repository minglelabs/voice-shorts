// Bodies: loading, pose blending, IK, gait, attachments.
import * as THREE from 'three';
import { V, Q, D2R, clamp, lerp, ss, E, eul, frameQuat, noise1, fbm1 } from './math.js';
import { G, charMat, depthCharMat, L_AO, L_KEY } from './core.js';
import { PAINT } from './paint.js';

const cache = new Map();
export async function loadBody(name) {
  if (cache.has(name)) return cache.get(name);
  const p = (async () => {
    const meta = await (await fetch(`/assets/chars/${name}.json`)).json(); const buf = await (await fetch(`/assets/chars/${name}.bin`)).arrayBuffer(); const n = meta.verts; let o = 0;
    const take = (T, k, bytes) => { const a = new T(buf, o, k); o += k * bytes; return a; };
    const pos = take(Float32Array, n * 3, 4), nor = take(Int8Array, n * 4, 1), col = take(Uint8Array, n * 4, 1), mat = take(Uint8Array, n * 4, 1), si = take(Uint8Array, n * 4, 1), sw = take(Uint8Array, n * 4, 1), idx = take(Uint32Array, meta.tris * 3, 4);
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(nor, 4, true)); g.setAttribute('aCol', new THREE.BufferAttribute(col, 4, true)); g.setAttribute('aMat', new THREE.BufferAttribute(mat, 4)); g.setAttribute('skinIndex', new THREE.BufferAttribute(si, 4)); g.setAttribute('skinWeight', new THREE.BufferAttribute(sw, 4)); g.setIndex(new THREE.BufferAttribute(idx, 1));
    g.boundingSphere = new THREE.Sphere(V(), 1e6);
    return { meta, geo: g, lods: [g, null, null] };
  })();
  cache.set(name, p); return p;
}

/** Lighter index buffers over the same vertices: snap vertices to a grid and drop triangles that collapse. */
const CELL = [0, .010, .022];
export function lodGeo(data, l) { if (data.lods[l]) return data.lods[l]; const g = data.geo, P = g.attributes.position.array, M = g.attributes.aMat.array, I = g.index.array, n = P.length / 3, map = new Map(), rep = new Uint32Array(n), c = CELL[l] * (data.meta.headK || 1); for (let i = 0; i < n; i++) { const k = ((Math.round(P[i * 3] / c) + 512) * 1048576 + (Math.round(P[i * 3 + 1] / c) + 64) * 1024 + (Math.round(P[i * 3 + 2] / c) + 512)) * 32 + (M[i * 4 + 2] & 31); let r = map.get(k); if (r === undefined) { map.set(k, i); r = i; } rep[i] = r; } const out = []; for (let i = 0; i < I.length; i += 3) { const a = rep[I[i]], b = rep[I[i + 1]], d = rep[I[i + 2]]; if (a !== b && b !== d && a !== d) out.push(a, b, d); } const q = new THREE.BufferGeometry(); for (const k in g.attributes) q.setAttribute(k, g.attributes[k]); q.setIndex(new THREE.BufferAttribute(new Uint32Array(out), 1)); q.boundingSphere = g.boundingSphere; return data.lods[l] = q; }

const FING = ['thumb', 'index', 'middle', 'ring', 'pinky'];
export const HAND = { // curls per finger (thumb, index, middle, ring, pinky), degrees per joint
  relax: [18, 22, 28, 32, 36], open: [4, 3, 3, 4, 6], fist: [46, 82, 86, 88, 88], grip: [34, 62, 70, 74, 76], gun: [30, 34, 72, 76, 78], point: [40, 4, 80, 84, 86], pinch: [36, 46, 40, 34, 30], claw: [10, 34, 36, 38, 40], flat: [10, 0, 0, 0, 0], cup: [16, 24, 24, 24, 24],
};

// ---- a neutral standing pose; every channel may be overridden by a key
export const BASE = {
  hp: [0, .945, 0], hr: [0, 0, 0], sp: [2, 0, 0], hd: [0, 0, 0], sh: [0, 0],
  lh: [.245, -.50, .05], rh: [-.245, -.50, .05], lp: [.45, -.55, -.75], rp: [-.45, -.55, -.75], lw: [0, 0, 0], rw: [0, 0, 0],
  lf: [.105, 0, .02, 0, 10], rf: [-.105, 0, -.02, 0, -10], lk: [.10, 0, 1], rk: [-.10, 0, 1], lc: 'relax', rc: 'relax', air: 0,
};
export const mk = (...p) => Object.assign({}, ...p);

/** Walk / run cycle in root space. v = metres per second, ph = cycles. */
export function gait(v, ph, o = {}) {
  const run = ss(2.0, 3.6, v), amp = o.amp ?? 1; const st = lerp(.62, .36, run); const T = lerp(1.02, .62, run) * lerp(1, .86, ss(4, 7, v)); const L = v * T; const stepL = L * st;
  const foot = (p) => { p = ((p % 1) + 1) % 1; if (p < st) { const u = p / st; return [lerp(.5, -.5, u) * stepL, 0, lerp(lerp(-14, -4, run), lerp(34, 42, run), u ** 2.4) + (u < .2 ? 0 : 0)]; } const u = (p - st) / (1 - st); const e = u * u * (3 - 2 * u); return [lerp(-.5, .5, e) * stepL, Math.sin(Math.PI * u ** .8) * lerp(.10, .34, run), lerp(lerp(34, 62, run), lerp(-14, -6, run), e)]; };
  const a = foot(ph), b = foot(ph + .5), w = Math.sin(ph * 2 * Math.PI), c = Math.cos(ph * 2 * Math.PI);
  const sw = lerp(.24, .40, run) * amp, bend = lerp(.06, .30, run); const lean = lerp(3, 15, run) + (o.lean || 0);
  const bob = lerp(.018, .045, run) * Math.cos(ph * 4 * Math.PI + lerp(.4, 1.9, run));
  return mk(BASE, {
    hp: [w * -.012, .945 - lerp(.012, .055, run) + bob, 0], hr: [lean * .5, c * lerp(6, 11, run), w * lerp(2.5, 4, run)], sp: [lean * .6, -c * lerp(10, 24, run), -w * 3], hd: [-lean * .7, c * lerp(4, 11, run), 0],
    lf: [.085, a[1], a[0], a[2], 6], rf: [-.085, b[1], b[0], b[2], -6], air: 2,
    lh: [.215 - bend * .20, -.50 + bend * (.62 + .30 * -c), -c * sw + bend * .55], rh: [-.215 + bend * .20, -.50 + bend * (.62 + .30 * c), c * sw + bend * .55], lp: [.4, -.35, -1], rp: [-.4, -.35, -1], lc: run > .5 ? 'grip' : 'relax', rc: run > .5 ? 'grip' : 'relax',
  });
}

const _v = Array.from({ length: 14 }, () => V()), _q = Array.from({ length: 10 }, () => Q()), UP = V(0, 1, 0), FW = V(0, 0, 1), BK = V(0, 0, -1);
const VEC = ['hp', 'hr', 'sp', 'hd', 'sh', 'lh', 'rh', 'lp', 'rp', 'lw', 'rw', 'lf', 'rf', 'lk', 'rk'];

export class Body {
  constructor(data, o = {}) {
    this.data = data; const M = data.meta; this.name = o.name || M.name; this.BN = M.bones; this.bi = Object.fromEntries(M.bones.map((b, i) => [b, i])); this.J = {}; for (const k in M.joints) this.J[k] = V(...M.joints[k]);
    this.n = M.bones.length; this.P = Array.from({ length: this.n }, () => V()); this.R = Array.from({ length: this.n }, () => Q());
    this.k = this.J.hips.y / .965; this.scale = o.scale ?? 1;
    this.tex = new Float32Array(this.n * 16); const t = this.boneTex = new THREE.DataTexture(this.tex, this.n * 4, 1, THREE.RGBAFormat, THREE.FloatType); t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true;
    const u = this.u = {
      uBones: { value: t }, uScale: { value: 1 }, uOutline: { value: 0 }, uInk: { value: new THREE.Color(o.ink ?? 0x07060c) }, uTintA: { value: new THREE.Color(o.tintA ?? 0x445066) }, uTintB: { value: new THREE.Color(o.tintB ?? 0x333a48) }, uTintC: { value: new THREE.Color(o.tintC ?? 0x22242c) }, uPat: { value: new THREE.Vector4(...(o.pat || [0, 1, 0, 0])) },
      uHead: { value: V(...M.headCenter) }, uHeadK: { value: M.headK }, uFace: { value: null }, uHasFace: { value: 0 }, uChar: { value: new THREE.Vector4(0, 0, 0, 1) }, uSeam: { value: new THREE.Vector4(0, 0, 0, 0) }, uPart: { value: new THREE.Vector4(0, 0, 0, 0) }, uOwnRim: { value: V(...(o.rim || [0, 0, 0])) }, uSelfWeave: { value: 0 }, uLoose: { value: 0 },
      uYn: { value: new THREE.Vector2(this.J.hips.y, (this.J.head.y - this.J.hips.y) / .56) }, uArm: { value: new THREE.Vector4(this.J.upArmL.x, this.J.upArmL.y, (this.J.handL.distanceTo(this.J.upArmL)) / .4984, 0) }, uSkin: { value: new THREE.Color(o.skin ?? 0xa8683f) },
    };
    const paint = PAINT[o.paint] || PAINT[M.name] || PAINT.crowd;
    this.mat = charMat(paint, u); this.inkMat = charMat(paint, { ...u, uOutline: { value: o.outline ?? 1 } }, { side: THREE.BackSide });
    this.group = new THREE.Group(); const m = this.mesh = new THREE.Mesh(data.geo, this.mat); m.frustumCulled = false; m.layers.enable(L_AO); m.layers.enable(L_KEY); m.userData.depthMat = depthCharMat(u.uBones);
    const e = this.edge = new THREE.Mesh(data.geo, this.inkMat); e.frustumCulled = false; this.group.add(m, e);
    if (o.noInk) e.visible = false;
    this.attach = []; this.cloths = []; this.pos = V(); this.yaw = 0; this.seed = o.seed ?? Math.random() * 99; this.breathe = 1; this.look = null; this.lookW = 0; this.spring = {}; this.hairV = V(); this.hairA = V(); this.hairP = null; this.jaw = 0; this.over = null; this.fingerExtra = null;
    this.rest = {}; for (const S of ['L', 'R']) { const j = this.J; this.rest['up' + S] = j['foreArm' + S].clone().sub(j['upArm' + S]); this.rest['fo' + S] = j['hand' + S].clone().sub(j['foreArm' + S]); this.rest['th' + S] = j['shin' + S].clone().sub(j['thigh' + S]); this.rest['sn' + S] = j['foot' + S].clone().sub(j['shin' + S]); }
  }
  w(name, off, out = V()) { const i = this.bi[name]; out.copy(this.P[i]); if (off) out.add(_v[13].copy(off).multiplyScalar(this.scale).applyQuaternion(this.R[i])); return out; }
  bonePoint(name, rest, out = V()) { const i = this.bi[name]; return out.copy(rest).sub(this.J[name]).multiplyScalar(this.scale).applyQuaternion(this.R[i]).add(this.P[i]); }
  lod(l) { if (l === this._lod) return; this._lod = l; const g = lodGeo(this.data, l); this.mesh.geometry = g; this.edge.geometry = g; this.mesh.userData.lowGeo = lodGeo(this.data, Math.max(1, l)); }
  set visible(v) { this.group.visible = v; } get visible() { return this.group.visible; }

  /** Blend two resolved poses: limb targets are compared in world space so planted feet stay planted. */
  solve(root, pose, t, dt) {
    const { P, R, bi, J } = this, k = this.k, S = this.scale, s = k * S; const yawQ = _q[0].setFromAxisAngle(UP, root.yaw * D2R); this.pos.set(root.x, root.y, root.z); this.yaw = root.yaw;
    const br = Math.sin(t * 1.9 + this.seed) * this.breathe; const toW = (a, out) => out.set(a[0] * s, a[1] * s, a[2] * s).applyQuaternion(yawQ).add(this.pos);
    const hips = P[bi.hips]; toW(pose.hp, hips); hips.y += (J.hips.y - .965 * k) * S + .020 * s; const hq = R[bi.hips].copy(yawQ).multiply(eul(...pose.hr, _q[1]));
    const child = (b, pb, e) => { const i = bi[b], j = bi[pb]; P[i].copy(J[b]).sub(J[pb]).multiplyScalar(S).applyQuaternion(R[j]).add(P[j]); R[i].copy(R[j]); if (e) R[i].multiply(e); return i; };
    const sp = pose.sp; child('spine', 'hips', eul(sp[0] * .40, sp[1] * .35, sp[2] * .40, _q[1])); child('chest', 'spine', eul(sp[0] * .60 + br * .5, sp[1] * .65, sp[2] * .60, _q[1])); const ci = bi.chest;
    const hd = pose.hd; child('neck', 'chest', eul(hd[0] * .35, hd[1] * .40, hd[2] * .40, _q[1])); child('head', 'neck', eul(hd[0] * .65 - br * .3, hd[1] * .60, hd[2] * .60, _q[1]));
    if (this.look && this.lookW > 0) this.lookAt(this.look, this.lookW);
    const shY = J.upArmL.y; const cQ = R[ci], sc = _v[0].set(0, shY, 0).sub(J.chest).multiplyScalar(S).applyQuaternion(cQ).add(P[ci]);
    for (const [sd, sx, hK, pK, wK, fK, kK, si] of [['L', 1, 'lh', 'lp', 'lw', 'lf', 'lk', 0], ['R', -1, 'rh', 'rp', 'rw', 'rf', 'rk', 1]]) {
      // ---------------- arm
      const h = pose[hK]; const T = _v[1]; if (h.w) T.set(h[0], h[1], h[2]); else T.set(h[0] * s, h[1] * s, h[2] * s).applyQuaternion(cQ).add(sc);
      if (h.mix) T.lerp(_v[2].set(...h.mix.p), h.mix.w);
      child('clav' + sd, 'chest'); const cl = bi['clav' + sd]; const shp = _v[3].copy(J['upArm' + sd]).sub(J['clav' + sd]).multiplyScalar(S).applyQuaternion(R[cl]).add(P[cl]);
      const rel = _v[4].copy(T).sub(shp).applyQuaternion(_q[2].copy(cQ).invert()); const rl = rel.length() + 1e-5; const up = clamp((rel.y / rl + .25) / 1.25), fwd = clamp(rel.z / rl, -.5, 1); const ext = clamp(rl / ((this.rest['up' + sd].length() + this.rest['fo' + sd].length()) * S)); const shr = (pose.sh?.[si] || 0);
      R[cl].multiply(eul(0, -sx * fwd * 16 * ext, sx * (up * 26 * ext + shr), _q[1])); child('upArm' + sd, 'clav' + sd); const ui = bi['upArm' + sd]; const A = P[ui];
      const la = this.rest['up' + sd].length() * S, lb = this.rest['fo' + sd].length() * S; const pole = _v[5].set(...pose[pK]).normalize().applyQuaternion(cQ);
      const d = _v[6].copy(T).sub(A); let L = d.length(); if (L < 1e-4) { d.set(0, -1, 0); L = 1e-4; } d.divideScalar(L); L = clamp(L, Math.abs(la - lb) + .02, (la + lb) * .9985);
      const ca = clamp((la * la + L * L - lb * lb) / (2 * la * L), -1, 1), sa = Math.sqrt(1 - ca * ca); const pp = _v[7].copy(pole).addScaledVector(d, -pole.dot(d)); if (pp.lengthSq() < 1e-6) pp.set(0, -1, -.2).addScaledVector(d, -_v[8].set(0, -1, -.2).dot(d)); pp.normalize();
      const u1 = _v[8].copy(d).multiplyScalar(ca).addScaledVector(pp, sa); const el = _v[9].copy(A).addScaledVector(u1, la); const hw = _v[10].copy(A).addScaledVector(d, L); const u2 = _v[11].copy(hw).sub(el).normalize();
      frameQuat(this.rest['up' + sd], BK, u1, pp, R[ui]); const fi = bi['foreArm' + sd]; P[fi].copy(el); const bendAxisSide = _v[12].copy(pp).addScaledVector(u1, -ca * 0); frameQuat(this.rest['fo' + sd], BK, u2, bendAxisSide, R[fi]);
      const hi = bi['hand' + sd]; P[hi].copy(hw); const w = pose[wK]; const X = _v[2].copy(this.rest['fo' + sd]).normalize();
      if (w.q) { R[hi].copy(w.q); if (w.q2 !== undefined) R[hi].copy(R[fi]).slerp(w.q, w.q2); }
      else { // wrist: flex toward the palm, twist about the forearm, deviate toward the thumb
        const yb = _v[4].set(.743 * sx, .669, 0); _q[3].setFromAxisAngle(X, sx * w[1] * D2R); _q[4].setFromAxisAngle(FW, -sx * w[0] * D2R); _q[5].setFromAxisAngle(yb, -sx * w[2] * D2R); R[hi].copy(R[fi]).multiply(_q[3]).multiply(_q[5]).multiply(_q[4]);
      }
      // forearm shares the twist
      const rq = _q[3].copy(R[fi]).invert().multiply(R[hi]); const pr = rq.x * X.x + rq.y * X.y + rq.z * X.z; const tq = _q[4].set(X.x * pr, X.y * pr, X.z * pr, rq.w).normalize(); _q[5].identity().slerp(tq, .55); child('foreTwist' + sd, 'foreArm' + sd, _q[5]);
      this.fingers(sd, sx, pose[sd === 'L' ? 'lc' : 'rc']);
      // ---------------- leg
      child('thigh' + sd, 'hips'); const ti = bi['thigh' + sd], H = P[ti]; const f = pose[fK]; const FT = _v[1], fq = _q[6]; const lt = this.rest['th' + sd].length() * S, ls = this.rest['sn' + sd].length() * S; const ank = J['foot' + sd].y * S, ball = (J['toe' + sd].z - J['foot' + sd].z) * S, by = J['toe' + sd].y * S;
      let fy, tb = 0;
      if (f.w) { FT.set(f[0], f[1], f[2]); fy = f.q ? null : f[4]; if (f.q) fq.copy(f.q); else eul(f[3], fy, f[5] || 0, fq); }
      else { FT.set(f[0] * s, f[1] * s, f[2] * s); if (pose.air === 1) { FT.applyQuaternion(hq).add(hips); fq.copy(hq).multiply(eul(f[3], f[4], f[5] || 0, _q[7])); } else { FT.applyQuaternion(yawQ).add(this.pos); fq.copy(yawQ).multiply(eul(f[3], f[4], f[5] || 0, _q[7])); } }
      if (!(pose.air === 1 && !f.w)) { const pit = f[3] || 0; // roll over the ball of the foot (or the heel)
        const piv = pit > 0 ? ball : -.055 * S; const c = _v[2].set(0, ank - (pit > 0 ? by * .3 : 0), -piv); const flat = _v[4].set(0, ank - (pit > 0 ? by * .3 : 0), -piv).applyQuaternion(fq); FT.add(flat); const back = _v[5].set(0, 0, piv).applyQuaternion(_q[7].setFromAxisAngle(UP, Math.atan2(2 * (fq.x * fq.z + fq.w * fq.y), 1 - 2 * (fq.x * fq.x + fq.y * fq.y)))); FT.add(back); FT.y += pit > 0 ? by * .3 : 0; if (pit > 0) tb = -Math.min(pit, 60) * .9; }
      const kd = _v[6].copy(FT).sub(H); let l2 = kd.length(); kd.divideScalar(l2 + 1e-6); l2 = clamp(l2, Math.abs(lt - ls) + .03, (lt + ls) * .9988); const kp = _v[7].set(...pose[kK]); kp.applyQuaternion(hq); kp.addScaledVector(kd, -kp.dot(kd)); if (kp.lengthSq() < 1e-6) kp.set(0, 0, 1).applyQuaternion(hq); kp.normalize();
      const ck = clamp((lt * lt + l2 * l2 - ls * ls) / (2 * lt * l2), -1, 1), sk = Math.sqrt(1 - ck * ck); const k1 = _v[8].copy(kd).multiplyScalar(ck).addScaledVector(kp, sk); const kn = _v[9].copy(H).addScaledVector(k1, lt), an = _v[10].copy(H).addScaledVector(kd, l2), k2 = _v[11].copy(an).sub(kn).normalize();
      frameQuat(this.rest['th' + sd], FW, k1, kp, R[ti]); const sni = bi['shin' + sd]; P[sni].copy(kn); frameQuat(this.rest['sn' + sd], FW, k2, kp, R[sni]); const fti = bi['foot' + sd]; P[fti].copy(an); R[fti].copy(fq); child('toe' + sd, 'foot' + sd, eul(tb, 0, 0, _q[7]));
    }
    this.hair(dt); child('jaw', 'head', eul(this.jaw * 14, 0, 0, _q[1])); if (this.over) this.over(this);
    this.write();
  }
  /** what is behind the back is let go of, so the head never flips from one shoulder to the other */
  lookAt(target, w) { if (!(Math.abs(target.x + target.y + target.z) < 1e6)) return; const i = this.bi.head, n = this.bi.neck, c = this.bi.chest; const d = _v[0].copy(target).sub(this.P[i]).normalize().applyQuaternion(_q[2].copy(this.R[c]).invert()); let yaw = Math.atan2(d.x, d.z) / D2R, pit = -Math.asin(clamp(d.y, -1, 1)) / D2R; w *= 1 - ss(92, 172, Math.abs(yaw)); yaw *= ss(.08, .34, Math.hypot(d.x, d.z)); yaw = clamp(yaw, -78, 78); pit = clamp(pit, -42, 48);
    const q = _q[3].copy(this.R[c]).multiply(eul(pit, yaw, 0, _q[4])); _q[5].copy(this.R[c]).slerp(q, .42); this.R[n].slerp(_q[5], w); this.P[i].copy(this.J.head).sub(this.J.neck).multiplyScalar(this.scale).applyQuaternion(this.R[n]).add(this.P[n]); this.R[i].slerp(q, w); }
  fingers(sd, sx, c) { if (typeof c === 'string') c = HAND[c]; const { P, R, bi, J } = this, S = this.scale; const hi = bi['hand' + sd]; const X = _v[1].copy(this.rest['fo' + sd]).normalize();
    for (let f = 0; f < 5; f++) { let prev = hi, a = c[f]; for (let i = 1; i <= 3; i++) { const nm = FING[f] + i + sd, b = bi[nm]; P[b].copy(J[nm]).sub(J[this.BN[prev]]).multiplyScalar(S).applyQuaternion(R[prev]).add(P[prev]); let q;
      if (f === 0) q = i === 1 ? _q[3].setFromAxisAngle(X, -sx * a * .9 * D2R).multiply(_q[4].setFromAxisAngle(_v[2].set(.743 * sx, .669, 0), sx * a * .35 * D2R)) : _q[3].setFromAxisAngle(_v[2].set(.45 * sx, .40, -.62).normalize(), sx * a * .8 * D2R);
      else q = _q[3].setFromAxisAngle(FW, -sx * a * (i === 1 ? .85 : i === 2 ? 1.05 : .7) * D2R);
      R[b].copy(R[prev]).multiply(q); prev = b; } } }
  hair(dt) { // one damped pendulum drives four hair bones
    const { P, R, bi, J } = this; const hi = bi.head; const p = _v[0].copy(P[hi]); if (!this.hairP) { this.hairP = p.clone(); this.hairVel = V(); this.hairS = V(); this.hairSV = V(); }
    if (dt > 1e-5) { const v = _v[1].copy(p).sub(this.hairP).divideScalar(dt); this.hairP.copy(p); const a = _v[2].copy(v).sub(this.hairVel).divideScalar(dt); this.hairVel.copy(v); const W = this.wind || _v[5].set(0, 0, 0); const n = Math.min(8, Math.ceil(dt / .004)), h = dt / n; for (let i = 0; i < n; i++) { const f = _v[3].copy(v).multiplyScalar(-7).addScaledVector(W, 7).addScaledVector(a, -.55).addScaledVector(this.hairS, -150).addScaledVector(this.hairSV, -13); f.clampLength(0, 260); this.hairSV.addScaledVector(f, h); this.hairS.addScaledVector(this.hairSV, h); } this.hairS.clampLength(0, .85); }
    const loc = _v[4].copy(this.hairS).applyQuaternion(_q[1].copy(R[hi]).invert()); for (const [b, m, ph] of [['hairF', .7, 0], ['hairL', 1, 1], ['hairR', .5, 2], ['hairB', 1.1, 3]]) { const i = bi[b]; P[i].copy(J[b]).sub(J.head).multiplyScalar(this.scale).applyQuaternion(R[hi]).add(P[hi]); let pitch = -loc.z * 46 * m, roll = loc.x * 46 * m; if (b === 'hairB') pitch = Math.max(pitch, -8); if (b === 'hairF') pitch = Math.min(pitch, 9); R[i].copy(R[hi]).multiply(eul(pitch, 0, roll, _q[1])); } }
  write() { const { P, R, J, tex, BN } = this, S = this.scale; for (let i = 0; i < this.n; i++) { const q = R[i], p = P[i], r = J[BN[i]], o = i * 16; const x2 = q.x + q.x, y2 = q.y + q.y, z2 = q.z + q.z, xx = q.x * x2, xy = q.x * y2, xz = q.x * z2, yy = q.y * y2, yz = q.y * z2, zz = q.z * z2, wx = q.w * x2, wy = q.w * y2, wz = q.w * z2; const a = (1 - yy - zz) * S, b = (xy + wz) * S, c = (xz - wy) * S, d = (xy - wz) * S, e = (1 - xx - zz) * S, f = (yz + wx) * S, g = (xz + wy) * S, h = (yz - wx) * S, l = (1 - xx - yy) * S; tex[o] = a; tex[o + 1] = b; tex[o + 2] = c; tex[o + 3] = 0; tex[o + 4] = d; tex[o + 5] = e; tex[o + 6] = f; tex[o + 7] = 0; tex[o + 8] = g; tex[o + 9] = h; tex[o + 10] = l; tex[o + 11] = 0; tex[o + 12] = p.x - (a * r.x + d * r.y + g * r.z); tex[o + 13] = p.y - (b * r.x + e * r.y + h * r.z); tex[o + 14] = p.z - (c * r.x + f * r.y + l * r.z); tex[o + 15] = 1; }
    this.boneTex.needsUpdate = true;
    for (const a of this.attach) { const i = bi_(this, a.bone); a.obj.matrixAutoUpdate = false; a.obj.matrix.compose(P[i], R[i], _v[0].setScalar(S)).multiply(a.off); a.obj.matrixWorldNeedsUpdate = true; } }
  /** Parent an object to a bone. off = Matrix4 in the bone's rest-aligned frame. */
  hold(obj, bone, off = new THREE.Matrix4()) { this.drop(obj); this.attach.push({ obj, bone, off }); if (!obj.parent) this.group.add(obj); return obj; }
  drop(obj) { this.attach = this.attach.filter(a => a.obj !== obj); }
}
const bi_ = (b, n) => b.bi[n];

/** Matrix that puts a prop modelled along +z (barrel / blade), +y up, into a closed hand. */
export function gripMatrix(body, sd, { pos = [.075, -.030, .010], tilt = 0, roll = 0, scale = 1 } = {}) {
  const sx = sd === 'L' ? 1 : -1; const X = body.rest['fo' + sd].clone().normalize(), Yb = V(.743 * sx, .669, 0), Z = V(0, 0, 1);
  // barrel along the fingers, prop "up" toward the thumb
  const z = X.clone(), y = Z.clone(), x = y.clone().cross(z).normalize(); const m = new THREE.Matrix4().makeBasis(x, y, z); const r = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(tilt * D2R, 0, roll * D2R)); const k = body.k;
  const p = X.clone().multiplyScalar(pos[0] * k).addScaledVector(Yb, pos[1] * k).addScaledVector(Z, pos[2] * k); return new THREE.Matrix4().makeTranslation(p.x, p.y, p.z).multiply(m).multiply(r).scale(V(scale, scale, scale));
}
/** Hand rotation that points a gripped prop along dir with its top toward up. */
export function aimQuat(body, sd, dir, up = UP) { const X = body.rest['fo' + sd].clone().normalize(); return frameQuat(X, FW, V().copy(dir).normalize(), up); }
