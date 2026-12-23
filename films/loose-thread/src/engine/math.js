import * as THREE from 'three';
export const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
export const Q = () => new THREE.Quaternion();
export const D2R = Math.PI / 180;
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const ss = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
export const remap = (x, a, b, c, d) => lerp(c, d, clamp((x - a) / (b - a)));
export const ease = {
  lin: t => t, io: t => t * t * (3 - 2 * t), in: t => t * t, in3: t => t * t * t, out: t => 1 - (1 - t) ** 2, out3: t => 1 - (1 - t) ** 3, snap: t => 1 - (1 - t) ** 5,
  io3: t => t < .5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2, back: t => { const c = 1.6; return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2; },
  wind: t => { const c = 1.4; return (c + 1) * t ** 3 - c * t ** 2; }, elas: t => t === 0 ? 0 : t === 1 ? 1 : 2 ** (-9 * t) * Math.sin((t * 8 - .75) * 2.094) + 1, hold: t => t < .999 ? 0 : 1,
  hit: t => t < .72 ? .10 * ease.io(t / .72) - .10 * Math.sin(t / .72 * 3.14159) * 1.2 : lerp(.10, 1, 1 - (1 - (t - .72) / .28) ** 3),
};
export const E = (n) => typeof n === 'function' ? n : (ease[n] || ease.io);
export function rng(seed = 1) { let a = seed >>> 0; return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const hash = n => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
export const noise1 = (x, s = 0) => { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return lerp(hash(i + s * 57.3), hash(i + 1 + s * 57.3), u) * 2 - 1; };
export const fbm1 = (x, s = 0) => noise1(x, s) * .6 + noise1(x * 2.1 + 5, s + 1) * .28 + noise1(x * 4.3 + 9, s + 2) * .12;
export const eul = (p, y, r, o = Q()) => o.setFromEuler(new THREE.Euler(p * D2R, y * D2R, r * D2R, 'YXZ'));
/** Rotation that carries the frame (ax, ay) onto (bx, by). Second axes only need to be roughly perpendicular. */
const _m1 = new THREE.Matrix4(), _m2 = new THREE.Matrix4(), _a = V(), _b = V(), _c = V(), _d = V();
export function frameQuat(ax, ay, bx, by, out = Q()) {
  _a.copy(ax).normalize(); _c.crossVectors(_a, ay).normalize(); _b.crossVectors(_c, _a); _m1.makeBasis(_a, _b, _c);
  _a.copy(bx).normalize(); _c.crossVectors(_a, by); if (_c.lengthSq() < 1e-8) _c.crossVectors(_a, _d.set(.31, .52, .79)); _c.normalize(); _b.crossVectors(_c, _a); _m2.makeBasis(_a, _b, _c);
  return out.setFromRotationMatrix(_m2.multiply(_m1.transpose()));
}
/** piecewise curve from [[t, v, ease?], ...]; v is a number or an array */
export function curve(keys, t) {
  if (t <= keys[0][0]) return keys[0][1]; const n = keys.length; if (t >= keys[n - 1][0]) return keys[n - 1][1];
  let i = 0; while (i < n - 2 && t >= keys[i + 1][0]) i++;
  const [t0, a] = keys[i], [t1, b, e] = keys[i + 1]; const u = E(e)((t - t0) / (t1 - t0));
  return Array.isArray(a) ? a.map((x, j) => lerp(x, b[j], u)) : lerp(a, b, u);
}
/** smooth Catmull-Rom path through [[t, [x,y,z]], ...] */
export function path(keys, t) {
  const n = keys.length; if (t <= keys[0][0]) return keys[0][1].slice(); if (t >= keys[n - 1][0]) return keys[n - 1][1].slice();
  let i = 0; while (i < n - 2 && t >= keys[i + 1][0]) i++;
  const p1 = keys[i], p2 = keys[i + 1], p0 = keys[Math.max(0, i - 1)], p3 = keys[Math.min(n - 1, i + 2)]; const h = p2[0] - p1[0], u = (t - p1[0]) / h, u2 = u * u, u3 = u2 * u;
  return p1[1].map((a, j) => { const b = p2[1][j]; const m1 = i > 0 ? (b - p0[1][j]) / (p2[0] - p0[0]) * h : (b - a), m2 = i < n - 2 ? (p3[1][j] - a) / (p3[0] - p1[0]) * h : (b - a); return (2 * u3 - 3 * u2 + 1) * a + (u3 - 2 * u2 + u) * m1 + (-2 * u3 + 3 * u2) * b + (u3 - u2) * m2; });
}
/** Focus pull from a to b that moves evenly in blur rather than in metres. r = distance to a / distance to b. */
export const rack = (a, b, k, r = 1) => { const P = (q) => (q.isVector3 ? q.clone() : V(...q)); return P(a).lerp(P(b), k * r / (1 - k + k * r)); };
