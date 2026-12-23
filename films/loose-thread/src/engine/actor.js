// Keyframed performance for one body: root path + pose keys, blended in world space.
import * as THREE from 'three';
import { V, D2R, clamp, lerp, ss, E, noise1, fbm1 } from './math.js';
import { Body, BASE, HAND, gait, mk, aimQuat } from './rig.js';
import { POSE } from './poses.js';

const CH3 = ['hp', 'hr', 'sp', 'hd', 'sh', 'lp', 'rp', 'lw', 'rw', 'lk', 'rk'];
const LAG = { hp: 0, hr: .012, sp: 0, hd: -.035, lh: -.010, rh: -.010 };
/** A look moves by angle, not by position, so a glance from the hand to the skyline is a turn of the head and not a jump. Never faster than 420 degrees a second. */
const gaze = (from, to, H, k, dt) => { const a = from.clone().sub(H), c = to.clone().sub(H), la = a.length(), lc = c.length(); if (!(la > 1e-3 && lc > 1e-3)) return to.clone(); a.divideScalar(la); c.divideScalar(lc); const ang = Math.acos(clamp(a.dot(c), -1, 1)); if (ang > 1e-4) { const x = a.clone().cross(c); if (x.lengthSq() < 1e-8) x.set(0, 1, 0); a.applyAxisAngle(x.normalize(), Math.min(ang * k, 7.4 * Math.max(0, dt))); } return a.multiplyScalar(lerp(la, lc, k)).add(H); };
const mix = (a, b, u) => a.map((x, i) => lerp(x, b[i] ?? x, u));

export class Actor {
  constructor(body) { this.b = body; this.keys = []; this.adds = []; this.phase = 0; this.on = true; this.aim = []; this.pins = []; this.dist = null; }
  /** k(t, [x, y, z], yaw, pose, opts)  opts: e (ease), arc (jump height), v (gait speed) */
  k(t, pos, yaw, pose = 'stand', o = {}) { if (pos && pos.length === 2) pos = [pos[0], 0, pos[1]]; const last = this.keys[this.keys.length - 1]; pos = pos || last.pos; if (yaw === null || yaw === undefined) yaw = last.yaw; const list = Array.isArray(pose) ? pose : [pose]; let p = null, loco = null, dyn = null; for (const q of list) { if (typeof q === 'function') { dyn = q; p = p || mk(BASE); continue; } if (typeof q === 'string' && (q === 'walk' || q === 'run')) { loco = q; p = mk(BASE); } else p = mk(p || BASE, typeof q === 'string' ? POSE[q] || (console.warn('no pose', q), {}) : q); } const only = loco ? Object.assign({}, ...list.filter(q => typeof q !== 'function' && (typeof q !== 'string' || (q !== 'walk' && q !== 'run'))).map(q => typeof q === 'string' ? POSE[q] : q)) : null; this.keys.push({ t, pos, yaw, p, loco, only, dyn, e: o.e || 'io', arc: o.arc || 0, v: o.v, pe: o.pe, lift: o.lift }); this.dist = null; return this; }
  /** hold the previous key until t */
  h(t, o = {}) { const l = this.keys[this.keys.length - 1]; this.keys.push({ ...l, t, e: 'lin', arc: 0, ...o }); return this; }
  /** after a somersault: same orientation, but the angles start again from zero so the next key does not unwind it */
  unroll(x = 360, y = 0) { const l = this.keys[this.keys.length - 1]; this.keys.push({ ...l, t: l.t + .0005, p: { ...l.p, hr: [l.p.hr[0] - x, l.p.hr[1], l.p.hr[2]] }, yaw: l.yaw - y, e: 'hold', arc: 0 }); return this; }
  add(t, ch, amp, o = {}) { this.adds.push({ t, ch, amp, f: o.f || 5, d: o.d || 7, a: o.a || .03 }); return this; }
  /** keep a hand (or gun) aimed at a point or callback between t0 and t1 */
  aimAt(t0, t1, hand, target, o = {}) { this.aim.push({ t0, t1, hand, target, i: o.i ?? .12, o: o.o ?? .15, reach: o.reach ?? .92, up: o.up, bend: o.bend, off: o.off || [0, 0, 0] }); return this; }
  /** pin a hand or foot to a world point / callback */
  pin(t0, t1, limb, target, o = {}) { this.pins.push({ t0, t1, limb, target, i: o.i ?? .12, o: o.o ?? .15, q: o.q }); return this; }
  /** gun recoil at time t */
  kick(t, hand, k = 1) { (this.kicks = this.kicks || []).push({ t, hand, k }); return this; }
  /** ride on something: fn(t) -> { p: Vector3, q: Quaternion } moves the whole body rigidly (a child in someone's arms) */
  ride(fn) { const v = new THREE.Vector3(); this.b.over = (b) => { const m = fn(this.now); if (!m) return; for (let i = 0; i < b.n; i++) { v.copy(b.P[i]).applyQuaternion(m.q).add(m.p); b.P[i].copy(v); b.R[i].premultiply(m.q); } }; return this; }
  kickAt(t, hand) { let s = 0; if (this.kicks) for (const q of this.kicks) { if (q.hand !== hand) continue; const x = t - q.t; if (x >= 0 && x < .5) s += q.k * Math.min(1, x / .012) * Math.exp(-15 * x); } return Math.min(s, 1.8); }
  look(keys) { this.lookKeys = keys; return this; } // [[t, target|null, weight], ...]
  prep() { const K = this.keys; this.dist = [0]; for (let i = 1; i < K.length; i++) { const a = K[i - 1].pos, b = K[i].pos; this.dist.push(this.dist[i - 1] + Math.hypot(a[0] - b[0], a[2] - b[2])); } }
  seg(t) { const K = this.keys; let i = 0; while (i < K.length - 2 && t >= K[i + 1].t) i++; return i; }
  root(t) { const K = this.keys; if (K.length === 1 || t <= K[0].t) return { x: K[0].pos[0], y: K[0].pos[1], z: K[0].pos[2], yaw: K[0].yaw, i: 0, u: 0, raw: 0 }; const i = this.seg(t), a = K[i], b = K[i + 1]; const raw = clamp((t - a.t) / (b.t - a.t)), u = E(b.e)(raw); let y = lerp(a.pos[1], b.pos[1], b.arc ? raw : u) + b.arc * 4 * raw * (1 - raw); const hu = b.arc ? (b.pe ? u : raw) : u;
    // smooth the path through running keys so corners are not robotic
    let x = lerp(a.pos[0], b.pos[0], hu), z = lerp(a.pos[2], b.pos[2], hu); return { x, y, z, yaw: lerp(a.yaw, b.yaw, u), i, u, raw }; }
  speedAt(t) { const e = .03, a = this.root(t - e), b = this.root(t + e); return Math.hypot(a.x - b.x, a.z - b.z) / (2 * e); }
  poseOf(k, t, r) { if (!k.loco) return k.dyn ? mk(k.p, k.dyn(t)) : k.p; const v = k.v ?? (k.loco === 'run' ? 4.6 : 1.35); const T = lerp(lerp(1.02, .62, ss(2, 3.6, v)), lerp(1.02, .62, ss(2, 3.6, v)) * .86, ss(4, 7, v)); const ph = (t * 1 / T) + this.b.seed * .37; const p = gait(v, ph, k.only?.gait || {}); return k.only || k.dyn ? mk(p, k.only || {}, k.dyn ? k.dyn(t) : {}) : p; }
  channel(ch, t) { const K = this.keys; if (K.length === 1) return this.poseOf(K[0], t)[ch]; const tt = clamp(t, K[0].t, K[K.length - 1].t); const i = this.seg(tt), a = K[i], b = K[i + 1]; const u = E(b.pe || b.e)(clamp((tt - a.t) / (b.t - a.t))); return mix(this.poseOf(a, t)[ch], this.poseOf(b, t)[ch], u); }
  worldFoot(k, p, f) { const s = this.b.k * this.b.scale; const c = Math.cos(k.yaw * D2R), n = Math.sin(k.yaw * D2R); const x = f[0] * s, z = f[2] * s; return [k.pos[0] + c * x + n * z, k.pos[1] + f[1] * s, k.pos[2] - n * x + c * z, f[3] || 0, k.yaw + (f[4] || 0), f[5] || 0]; }
  /** sample at scene time t */
  update(t, dt) {
    const b = this.b, K = this.keys; if (!K.length) return; const r = this.root(t); const pose = {};
    for (const ch of CH3) pose[ch] = this.channel(ch, t + (LAG[ch] || 0)).slice();  // a copy: what follows adds to it, and the pose library is shared
    const i = r.i, a = K[i], c = K[Math.min(i + 1, K.length - 1)]; const raw = r.raw, u = E(c.pe || c.e)(raw); const pa = this.poseOf(a, t), pc = this.poseOf(c, t); pose.air = 0; const s = b.k * b.scale;
    for (const h of ['lh', 'rh']) { const tt = t + (LAG[h] || 0); pose[h] = this.channel(h, tt); // swing hands on arcs around the shoulder
      const i2 = this.seg(clamp(tt, K[0].t, K[K.length - 1].t)); const A = this.poseOf(K[i2], tt)[h], C = this.poseOf(K[Math.min(i2 + 1, K.length - 1)], tt)[h]; const sx = h === 'lh' ? .16 : -.16; const la = Math.hypot(A[0] - sx, A[1], A[2]), lc = Math.hypot(C[0] - sx, C[1], C[2]); const p = pose[h]; const lp = Math.hypot(p[0] - sx, p[1], p[2]) + 1e-5; const w = K.length > 1 ? (la * 0 + lerp(la, lc, .5)) : la; const u2 = K.length > 1 ? E(K[Math.min(i2 + 1, K.length - 1)].pe || K[Math.min(i2 + 1, K.length - 1)].e)(clamp((tt - K[i2].t) / ((K[Math.min(i2 + 1, K.length - 1)].t - K[i2].t) || 1))) : 0; const want = lerp(la, lc, u2); const g = lerp(1, want / lp, .75); pose[h] = [sx + (p[0] - sx) * g, p[1] * g, p[2] * g]; }
    for (const h of ['lc', 'rc']) { const A = typeof pa[h] === 'string' ? HAND[pa[h]] : pa[h], C = typeof pc[h] === 'string' ? HAND[pc[h]] : pc[h]; const m = mix(A, C, u); pose[h] = Array.isArray(m) ? m.slice() : m; }
    const hq = new THREE.Quaternion(), hipW = V();
    for (const f of ['lf', 'rf']) { // feet: planted in the world, airborne in hip space, or cycling with the gait
      const res = (k, p) => { if (k.loco || p.air === 2) return { m: 'root', v: p[f] }; if (p.air === 1) return { m: 'hip', v: p[f] }; return { m: 'world', v: this.worldFoot(k, p, p[f]) }; };
      const A = res(a, pa), C = res(c, pc); const toWorld = (q, k, p) => { if (q.m === 'world') return { w: q.v, q: null }; const v = q.v; const yq = new THREE.Quaternion().setFromAxisAngle(V(0, 1, 0), r.yaw * D2R);
        if (q.m === 'root') { const x = V(v[0] * s, v[1] * s, v[2] * s).applyQuaternion(yq); return { w: [r.x + x.x, r.y + x.y, r.z + x.z, v[3], r.yaw + v[4], v[5] || 0] }; }
        const HP = pose.hp; hipW.set(HP[0] * s, HP[1] * s, HP[2] * s).applyQuaternion(yq).add(V(r.x, r.y + .02 * s, r.z)); hq.copy(yq).multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(pose.hr[0] * D2R, pose.hr[1] * D2R, pose.hr[2] * D2R, 'YXZ'))); const x = V(v[0] * s, v[1] * s, v[2] * s).applyQuaternion(hq).add(hipW); const fq = hq.clone().multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(v[3] * D2R, v[4] * D2R, (v[5] || 0) * D2R, 'YXZ'))); return { w: [x.x, x.y, x.z, v[3], r.yaw + v[4], v[5] || 0], q: fq, air: true }; };
      const wa = toWorld(A, a, pa), wc = toWorld(C, c, pc); const du = E(c.e)(raw); let uu = du, lift = 0; if (A.m === 'world' && C.m === 'world') { const d = Math.hypot(wa.w[0] - wc.w[0], wa.w[2] - wc.w[2]); const lead = f === 'lf' ? 0 : .12; const s0 = clamp((raw - .08 - lead * .5) / (.80 - lead * .2)); uu = d < .02 ? du : E('io')(s0); lift = d < .04 ? 0 : Math.sin(Math.PI * uu) * clamp(d * .22, .03, .16) * (c.lift ?? 1); }
      const w = wa.w.map((x, j) => { let y = wc.w[j]; if (j === 4) { while (y - x > 180) y -= 360; while (y - x < -180) y += 360; } return lerp(x, y, uu); }); w[1] += lift; w.w = true; if (wa.air || wc.air) { const e = (q) => q.q || new THREE.Quaternion().setFromEuler(new THREE.Euler(q.w[3] * D2R, q.w[4] * D2R, q.w[5] * D2R, 'YXZ')); w.q = e(wa).clone().slerp(e(wc), uu); }
      pose[f] = w; }
    for (const A of this.adds) { const x = t - A.t; if (x < 0 || x > 1.6) continue; const g = Math.min(1, x / A.a) * Math.exp(-A.d * x) * Math.cos(A.f * x); const p = pose[A.ch]; if (p) for (let j = 0; j < 3; j++) p[j] += (A.amp[j] || 0) * g; }
    const am = this.idle ?? 1; if (am) { pose.hp[0] += fbm1(t * .5, b.seed) * .008 * am; pose.sp[1] += fbm1(t * .45, b.seed + 3) * 2 * am; pose.hd[1] += fbm1(t * .6, b.seed + 5) * 2.5 * am; pose.hd[0] += fbm1(t * .5, b.seed + 8) * 1.5 * am; for (const h of ['lh', 'rh']) { pose[h][1] += fbm1(t * .7, b.seed + (h === 'lh' ? 11 : 17)) * .008 * am; pose[h][2] += fbm1(t * .8, b.seed + (h === 'lh' ? 21 : 27)) * .008 * am; } }
    // world targets for hands / feet
    const val = (x) => typeof x === 'function' ? x(t) : x; const wt = (o) => ss(o.t0 - o.i, o.t0, t) * (1 - ss(o.t1, o.t1 + o.o, t));
    for (const p of this.pins) { const w = wt(p); if (w <= 0) continue; const T = val(p.target); if (!T) continue; const v = T.isVector3 ? [T.x, T.y, T.z] : T; if (p.limb === 'lh' || p.limb === 'rh') { const h = pose[p.limb]; h.mix = { p: v, w: Math.max(w, h.mix?.w || 0) }; if (p.q) { const q = val(p.q); const ky = p.limb === 'lh' ? 'lw' : 'rw'; pose[ky] = Object.assign(pose[ky].slice(), { q, q2: w }); } } else { const f = pose[p.limb]; for (let j = 0; j < 3; j++) f[j] = lerp(f[j], v[j], w); if (v.length > 3) for (let j = 3; j < 6; j++) f[j] = lerp(f[j], v[j] || 0, w); } }
    this.aimNow = {};
    for (const p of this.aim) { const w = wt(p); if (w <= 0) continue; const T0 = val(p.target); if (!T0) continue; const T = T0.isVector3 ? T0.clone() : V(...T0); const sd = p.hand, sx = sd === 'L' ? 1 : -1; const yq = new THREE.Quaternion().setFromAxisAngle(V(0, 1, 0), (r.yaw + pose.hr[1] + pose.sp[1]) * D2R); const shp = V(sx * .16 * s, (pose.hp[1] + (b.J.upArmL.y - b.J.hips.y) / b.k * Math.cos((pose.hr[0] + pose.sp[0] * .7) * D2R)) * s, Math.sin((pose.hr[0] + pose.sp[0] * .7) * D2R) * .42 * s).applyQuaternion(yq).add(V(r.x + 0, r.y, r.z)); if (b.P[b.bi['upArm' + sd]].lengthSq() > 0 && this.warm) shp.copy(b.P[b.bi['upArm' + sd]]);
      const d = T.clone().sub(shp).normalize(); const L = (b.rest['up' + sd].length() + b.rest['fo' + sd].length()) * b.scale * p.reach; const hp = shp.clone().addScaledVector(d, L); if (p.off) hp.add(V(...p.off).applyQuaternion(yq)); const kk = this.kickAt(t, sd); if (kk > .003) { hp.addScaledVector(d, -.060 * kk * s); hp.y += .030 * kk * s; T.y += T.distanceTo(hp) * .16 * kk; } const h = pose[sd === 'L' ? 'lh' : 'rh']; h.mix = { p: [hp.x, hp.y, hp.z], w: Math.max(w, h.mix?.w || 0) }; const q = aimQuat(b, sd, T.clone().sub(hp), p.up ? V(...p.up) : V(sx * -.12, 1, 0)); const ky = sd === 'L' ? 'lw' : 'rw'; pose[ky] = Object.assign(pose[ky].slice(), { q, q2: w }); this.aimNow[sd] = d; }
    if (this.lookKeys) { const L = this.lookKeys; let j = 0; while (j < L.length - 1 && t >= L[j + 1][0]) j++; const cur = L[j], tg = val(cur[1]); const p = tg ? (tg.isVector3 ? tg.clone() : V(...tg)) : null; const w0 = cur[2] ?? (cur[1] ? 1 : 0); this.lw = this.lw ?? w0; const kk = dt > 0 ? 1 - Math.exp(-dt * (cur[3] || 11)) : this.warm ? 0 : 1; this.lw = lerp(this.lw, p ? w0 : 0, kk); if (p) { this.lp = this.lp && this.warm ? gaze(this.lp, p, b.P[b.bi.head], kk, dt) : p; } b.look = this.lp || null; b.lookW = this.lp ? this.lw : 0; } else b.lookW = 0;
    this.pose = pose; this.now = t; b.solve(r, pose, t, dt); this.warm = true;
    if (this.after) this.after(t, dt);
  }
  reset() { this.warm = false; this.lp = null; this.lw = undefined; this.b.hairP = null; }
}
