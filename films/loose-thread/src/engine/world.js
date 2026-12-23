// One location + one continuous performance. Shots are camera moves over that performance.
import * as THREE from 'three';
import { G, NL, L_AO, L_KEY } from './core.js';
import { V, clamp, lerp, ss, D2R, fbm1, curve, path, E } from './math.js';
import { FX } from './fx.js';
import { Body, loadBody, gripMatrix } from './rig.js';
import { Actor } from './actor.js';
import { Face } from './face.js';
import { bakeRagdoll, playRagdoll, snapshot } from './ragdoll.js';
import { prop } from './kit.js';

export class World {
  constructor(o = {}) { Object.assign(this, { floor: 0, colliders: [] }, o); this.scene = new THREE.Scene(); this.camera = new THREE.PerspectiveCamera(35, 2.39, .06, 400); this.actors = []; this.cloths = []; this.ticks = []; this.lights = []; this.fx = new FX(this); this.dolls = []; this.t = null; this.key = null; this.ao = { center: V(0, 1, 0), size: 6, strength: .85 }; this.lens = { aperture: 0, focus: 5 }; this.vol = null; this.reflY = null; this.shutter = .5; this.env = {}; this.shot = null; this.clear = 0; this.shakes = []; }
  add(...o) { o.forEach(x => x && this.scene.add(x)); return o[0]; }
  async body(type, o = {}) { const b = new Body(await loadBody(type), o); const a = new Actor(b); a.type = type; a.name = o.name || type; this.scene.add(b.group); this.actors.push(a); if (o.face) { a.face = new Face(b, o.face, o.faceRes || 1024); } if (o.when) a.when = o.when; return a; }
  cloth(c, owner) { this.cloths.push(c); if (owner) { c.owner = owner; owner.b.group.add(c.group); } else this.scene.add(c.group); return c; }
  give(actor, sd, name, grip = {}, o = {}) { const m = typeof name === 'string' ? prop(name, o) : name; m.traverse(x => { x.frustumCulled = false; }); actor.b.hold(m, 'hand' + sd, gripMatrix(actor.b, sd, grip)); return m; }
  tick(f) { this.ticks.push(f); return this; }
  /** light: { p:[x,y,z]|fn, c:[r,g,b], r, k|fn(t), dir, cone, soft } */
  light(o) { this.lights.push(o); return o; }
  /** at time t the actor stops acting and physics takes over */
  drop(actor, t0, o = {}) { this.dolls.push({ actor, t0, o: { ...o, t0 } }); actor.dollAt = t0; }
  shake(t, amp, o = {}) { this.shakes.push({ t, amp, d: o.d ?? 6, f: o.f ?? 11 }); }

  prepare() { // bake ragdolls in time order, then freeze all particle lists
    for (const a of this.actors) a.prep(); this.dolls.sort((a, b) => a.t0 - b.t0); this.baking = true;
    for (const d of this.dolls) { const h = 1 / 60; for (const s of [3, 2, 1]) this.evalActors(d.t0 - h * s, h); const s0 = snapshot(d.actor.b); this.evalActors(d.t0, h); const s1 = snapshot(d.actor.b); const vel = s1.map((x, i) => x.clone().sub(s0[i]).divideScalar(h).clampLength(0, 9)); d.actor.doll = bakeRagdoll(d.actor.b, { now: s1, vel }, d.o, this); }
    this.baking = false; if (this.compose) this.compose(); this.fx.build(this.scene);
  }
  evalActors(t, dt) { for (const a of this.actors) { const vis = !a.when || (t >= a.when[0] && t < a.when[1]); a.b.visible = vis; if (!vis) continue; if (a.doll && t >= a.dollAt) { playRagdoll(a.b, a.doll, t); if (a.after) a.after(t, dt); } else if (a.keys.length) a.update(t, dt); if (a.face && !this.baking) a.face.update(t); } }
  update(t) {
    let dt = this.t === null ? 0 : t - this.t; if (dt < 0 || dt > .5) dt = 0; this.t = t; for (const a of this.actors) a.b.wind = this.wind ? this.wind(t) : null; this.evalActors(t, dt); for (const f of this.ticks) f(t, dt); for (const c of this.cloths) { if (c.owner && !c.owner.b.visible) continue; if (c.when && !(t >= c.when[0] && t < c.when[1])) { c.group.visible = false; continue; } c.group.visible = true; c.update(t, dt); }
  }
  reset() { this.t = null; for (const a of this.actors) a.reset(); for (const c of this.cloths) c.reset(); }
  setLights(t) { const L = []; for (const l of this.lights) { const k = typeof l.k === 'function' ? l.k(t) : (l.k ?? 1); if (k <= 0) continue; const p = typeof l.p === 'function' ? l.p(t) : l.p; if (!p) continue; L.push({ p, c: [l.c[0] * k, l.c[1] * k, l.c[2] * k], r: l.r ?? 8, dir: l.dir, cone: l.cone, soft: l.soft }); } const f = this.fx.activeLights(t); const cp = this.camera.position, foc = this.focusPoint || cp; const score = (l) => (Math.max(...l.c) * l.r) / (1 + .22 * Math.hypot(l.p[0] - foc.x, l.p[1] - foc.y, l.p[2] - foc.z) ** 1.6); L.sort((a, b) => score(b) - score(a)); const all = [...f.sort((a, b) => score(b) - score(a)).slice(0, 5), ...L].slice(0, NL); for (let i = 0; i < NL; i++) { const l = all[i]; if (!l) { G.uLP.value[i].set(0, 0, 0, 0); continue; } G.uLP.value[i].set(l.p[0], l.p[1], l.p[2], l.r); const ct = l.dir ? Math.cos((l.cone ?? 35) * D2R) : -2; G.uLC.value[i].set(l.c[0], l.c[1], l.c[2], ct); if (l.dir) { const d = V(...l.dir).normalize(); G.uLD.value[i].set(d.x, d.y, d.z, Math.cos((l.cone ?? 35) * (1 - (l.soft ?? .5)) * D2R)); } } const fk = f.reduce((s, l) => s + Math.max(...l.c), 0); G.uFlash.value.set(1, .74, .45, Math.min(.10, fk * .006)); }
  look(o) { // environment values, with per-shot overrides
    const e = { ...this.env, ...(o || {}) }; const s3 = (u, a) => a && u.value.set(...a); s3(G.uSky, e.sky); s3(G.uGround, e.ground); s3(G.uShade, e.shade); if (e.fog) G.uFog.value.set(...e.fog); if (e.fogH) G.uFogH.value.set(...e.fogH); if (e.rim) G.uRim.value.set(...e.rim); G.uReflAmt.value = e.refl ?? 1; this.vol = e.vol === undefined ? this.vol : e.vol; }
  get(name) { return this.actors.find(a => a.name === name); }
}

// ---------------------------------------------------------------- shots
const vec = (x, t, w) => { if (typeof x === 'function') x = x(t, w); if (!x) return null; if (x.isVector3) return x.clone(); if (Array.isArray(x[0])) return V(...path(x, t)); return V(...x); };
const num = (x, t) => typeof x === 'function' ? x(t) : Array.isArray(x) ? curve(x, t) : x;
/**
 * shot = { id, dur, w: worldName, t: start | fn(tau) | [[tau, sceneT, ease], ...], cam: { p, at, fov, roll, ap, focus, hand }, post, env, key }
 * p / at / fov accept constants, functions of tau, or key lists.
 */
export class ShotPlayer {
  constructor(R, worlds) { this.R = R; this.worlds = worlds; this.cur = null; }
  sceneTime(s, tau) { const T = s.t; if (typeof T === 'function') return T(tau); if (Array.isArray(T)) { if (tau <= T[0][0]) return T[0][1]; let i = 0; while (i < T.length - 2 && tau >= T[i + 1][0]) i++; const [a, x] = T[i], [b, y, e] = T[i + 1]; const u = (tau - a) / (b - a); return u >= 1 ? y + (u - 1) * (y - x) : lerp(x, y, E(e || 'lin')(u)); } return (T || 0) + tau * (s.rate ?? 1); }
  enter(s) { const w = this.worlds[s.w]; this.cur = s; w.shot = s; w.reset(); w.camSm = null; if (s.enter) s.enter(w); const t0 = this.sceneTime(s, 0); const pre = s.pre ?? .5; const n = Math.round(pre * 48); for (let i = n; i > 0; i--) w.update(t0 - i / 48); }
  pose(s, tau) { const w = this.worlds[s.w]; const t = this.sceneTime(s, tau); w.now = t; w.tau = tau; w.update(t); const c = s.cam, cam = w.camera; const p = vec(c.p, tau, w), at = vec(c.at, tau, w); w.focusPoint = at.clone(); const hh = c.hand ?? .25; const hs = s.seed ?? s.id.length * 7.3; p.x += fbm1(tau * .8, hs) * .035 * hh; p.y += fbm1(tau * .9, hs + 9) * .028 * hh; at.x += fbm1(tau * .9, hs + 21) * .030 * hh; at.y += fbm1(tau * 1.0, hs + 33) * .030 * hh; let sx = 0, sy = 0, sr = 0; const sk = (list, T) => { for (const q of list) { const x = T - q.t; if (x < 0 || x > 1.4) continue; const a = q.amp * Math.exp(-q.d * x); sx += a * fbm1(x * q.f + q.t * 13, 3); sy += a * fbm1(x * q.f + q.t * 17, 7); sr += a * fbm1(x * q.f * .8 + q.t * 19, 11); } }; sk(w.shakes, t); if (s.shake) sk(s.shake.map(([a, b, d, f]) => ({ t: a, amp: b, d: d ?? 6, f: f ?? 11 })), tau); const dist = p.distanceTo(at); at.x += sx * dist * .10; at.y += sy * dist * .10; p.x += sx * .05; p.y += sy * .05; cam.position.copy(p); cam.fov = num(c.fov ?? 34, tau); cam.up.set(0, 1, 0); cam.lookAt(at); cam.rotateZ((num(c.roll ?? 0, tau) + sr * 3.2) * D2R); cam.updateMatrixWorld(); const fc = c.focus ? vec(c.focus, tau, w) : at; w.lens = { aperture: num(c.ap ?? 0, tau), focus: Math.max(.25, typeof c.focus === 'number' ? c.focus : fc.clone().sub(p).dot(V(0, 0, -1).applyQuaternion(cam.quaternion))) }; w.shutter = s.shutter ?? .5; w.look(typeof s.env === 'function' ? s.env(tau, w) : s.env); w.setLights(t); const K = s.key ? { ...w.key0, ...(typeof s.key === 'function' ? s.key(tau, w) : s.key) } : w.key0; w.key = K ? { ...K, pos: vec(K.pos, tau, w), target: vec(K.target, tau, w), intensity: num(K.intensity ?? 1, tau) } : null; if (w.ao) w.ao = { ...w.ao, center: s.ao ? V(...s.ao) : at.clone().lerp(p, clamp(1.2 / Math.max(dist, 1.2)) * .3) }; const wv = s.weave ? s.weave(tau, w) : null; if (wv) { G.uWeave.value.set(wv.c[0], wv.c[1], wv.c[2], wv.r); G.uWeaveB.value.set(wv.a ?? 1, wv.w ?? .5, 0, wv.inv ? 1 : 0); } else G.uWeaveB.value.set(0, .5, 0, 0); if (s.each) s.each(tau, w); return w; }
  postFor(s, tau) { const P = this.R.post; const d = { exposure: 1, bloom: .5, sat: 1.05, con: 1.06, vig: .45, grain: .040, ca: .0012, invert: 0, fade: 0, duo: 0 }; const g = { ...d, ...(this.worlds[s.w].post || {}), ...(typeof s.post === 'function' ? s.post(tau) : s.post || {}) }; for (const k of ['exposure', 'bloom', 'sat', 'con', 'vig', 'grain', 'ca', 'invert', 'fade', 'duo']) P[k].value = num(g[k], tau); const v3 = (k, x) => P[k].value.set(...(x || [0, 0, 0])); v3('lift', g.lift); v3('gain', g.gain || [1, 1, 1]); v3('fadeCol', g.fadeCol); if (g.duoA) v3('duoA', g.duoA); if (g.duoB) v3('duoB', g.duoB); P.speed.value.set(...(g.speed || [.5, .5, 0, 0])); P.warp.value.set(...(g.warp || [.5, .5, 0, 0])); P.tint.value.set(...(g.tint || [0, 0, 0, 0])); P.cut.value.set(...(g.cut || [0, 0, 0, 0])); for (const f of s.frames || []) { const x = tau - f.t; if (x >= -1e-4 && x < (f.d ?? 1 / 12)) Object.entries(f).forEach(([k, val]) => { if (k === 'duoA' || k === 'duoB') P[k].value.set(...val); else if (P[k] && typeof val === 'number') P[k].value = val; else if (k === 'speed') P.speed.value.set(...val); }); } }
  frame(s, tau, dt, N) { if (this.cur !== s) this.enter(s); const w = this.worlds[s.w]; const stage = { get scene() { return w.scene; }, get camera() { return w.camera; }, get key() { return w.key; }, get ao() { return w.ao; }, get lens() { return w.lens; }, get vol() { return w.vol; }, get reflY() { return w.shot.noRefl ? null : w.reflY; }, get clear() { return w.clear; }, get shutter() { return s.shutter ?? .5; }, evaluate: (ts) => { this.pose(s, ts); } }; this.pose(s, Math.max(0, tau - dt * .25)); this.postFor(s, tau); this.R.bloomTh = s.bloomTh ?? w.bloomTh ?? .9; this.R.frame(stage, tau, dt, N); }
}
