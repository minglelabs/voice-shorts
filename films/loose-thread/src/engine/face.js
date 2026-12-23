// Faces are drawn, not modelled: vector eyes, brows and mouths painted to a canvas each frame.
import * as THREE from 'three';
import { clamp, lerp } from './math.js';

const S = 1024, MM = S / 170;                    // canvas covers 170 mm of head
const X = x => (x + 85) * MM, Y = y => S - (y + 108) * MM;
export const EXPR = {
  neutral: {}, calm: { open: .82, browY: -.3 }, focus: { open: .72, browY: -1.2, browA: 9, furrow: .5 }, angry: { open: .78, browY: -2.4, browA: 17, furrow: 1, mouthC: -1.6 }, shock: { open: 1.28, browY: 3.4, browA: -6, iris: .82, mouthO: .35 }, fear: { open: 1.2, browY: 2.6, browA: -15, iris: .85, mouthO: .22, mouthC: -1.4, furrow: .6 }, sad: { open: .66, browY: .6, browA: -17, mouthC: -2.2, furrow: .7 }, cry: { open: .42, browY: .2, browA: -22, mouthC: -3.2, mouthO: .30, furrow: 1, tears: 1 }, smile: { open: .84, browY: .8, mouthC: 2.4 }, relief: { open: .60, browY: 1.8, browA: -9, mouthC: 1.8, mouthO: .12 }, pain: { open: .30, browY: -1.6, browA: 6, furrow: 1, mouthC: -2, mouthO: .30, teeth: 1 }, yell: { open: .95, browY: -1.6, browA: 13, furrow: 1, mouthO: .95, teeth: 1 }, dead: { open: .0, browY: 1, mouthO: .06, mouthC: -.6 }, awe: { open: 1.16, browY: 2.6, mouthO: .16 }, sly: { open: .56, browY: .4, browA: 6, mouthC: 3.4 }, blankness: { open: .92, browY: .2, iris: .74 }, wail: { open: .16, browY: 1.5, browA: -16, furrow: .8, mouthO: 1.25, mouthW: 1.05, tears: .7 }, coo: { open: 1.2, browY: 3, mouthO: .28, mouthW: .7, mouthC: 1 }, effort: { open: .60, browY: -2, browA: 14, furrow: 1, mouthO: .22, teeth: 1, mouthC: -1 },
};
export const LOOK = {
  ravel: { iris: ['#8a4a10', '#f0a63a', '#2a1204'], brow: '#8f8fa0', browW: 3.0, lash: '#100a0c', lip: '#7c2f2c', lipK: .75, ew: 16.0, eh: 12.4, tilt: 5.5, crease: 1, fem: 1, shadow: 'rgba(70,24,16,.35)', white: '#efe6da' },
  joon: { iris: ['#2c1a10', '#6b4327', '#0c0605'], brow: '#17141a', browW: 4.4, lash: '#120d10', lip: '#b8705c', lipK: .35, ew: 15.2, eh: 11.0, tilt: 3.5, crease: .45, fem: 0, shadow: 'rgba(150,70,50,.22)', white: '#f3ece4' },
  mother: { iris: ['#33422a', '#7d8f55', '#11170c'], brow: '#3c2419', browW: 2.8, lash: '#1a0f0c', lip: '#a65a50', lipK: .5, ew: 15.8, eh: 12.6, tilt: 1.5, crease: .8, fem: 1, shadow: 'rgba(120,60,60,.32)', white: '#f0e8e0' },
  tailor: { iris: ['#b98a2a', '#ffe29a', '#1a0f02'], brow: '#9c968c', browW: 1.6, lash: '#1d1418', lip: '#7d1d24', lipK: .55, ew: 16.2, eh: 6.6, tilt: 7, crease: 1, fem: 0, shadow: 'rgba(60,40,70,.40)', white: '#e9e4d6', seam: 1, pin: 1 },
  baby: { iris: ['#2a1a12', '#6a4428', '#0a0504'], brow: '#7a5038', browW: 1.8, lash: '#1a0f0c', lip: '#c9685c', lipK: .5, ew: 17.5, eh: 15.5, tilt: 0, crease: .2, fem: 0, shadow: 'rgba(200,90,70,.30)', white: '#f6f0ea' },
  crowd: { iris: ['#2b2420', '#5b4a3e', '#0c0908'], brow: '#241a16', browW: 3.4, lash: '#1a1210', lip: '#9a5a4c', lipK: .4, ew: 14.4, eh: 9.6, tilt: 2, crease: .4, fem: 0, shadow: 'rgba(120,60,50,.22)', white: '#ece4da' },
};
const KEYS = ['open', 'browY', 'browA', 'furrow', 'iris', 'mouthO', 'mouthC', 'mouthW', 'teeth', 'tears', 'lx', 'ly', 'blink', 'wink', 'blood', 'seam', 'blush', 'sweat'];
const DEF = { open: .9, browY: 0, browA: 0, furrow: 0, iris: 1, mouthO: 0, mouthC: 0, mouthW: 1, teeth: 0, tears: 0, lx: 0, ly: 0, blink: 0, wink: 0, blood: 0, seam: 0, blush: 0, sweat: 0 };

export class Face {
  constructor(body, look = 'crowd', res = S) { this.b = body; this.L = LOOK[look] || LOOK.crowd; this.kind = look; this.c = document.createElement('canvas'); this.c.width = this.c.height = res; this.g = this.c.getContext('2d'); this.k = res / S; const t = this.t = new THREE.CanvasTexture(this.c); t.colorSpace = THREE.SRGBColorSpace; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.anisotropy = 8; t.premultiplyAlpha = true; body.u.uFace.value = t; body.u.uHasFace.value = 1; this.keys = [[0, 'neutral']]; this.eyes = null; this.voice = null; this.sig = ''; this.blinks = []; this.auto = true; }
  /** [[t, name | {params}], ...] blended over `fade` seconds */
  at(...k) { this.keys = k; return this; }
  mixAt(t) { const get = (e) => ({ ...DEF, ...(typeof e === 'string' ? EXPR[e] : { ...(EXPR[e.base] || {}), ...e }) }); const K = this.keys; let i = 0; while (i < K.length - 1 && t >= K[i + 1][0]) i++; const cur = get(K[i][1]); if (i === 0) return cur; const f = clamp((t - K[i][0]) / (K[i][2] ?? .14)); if (f >= 1) return cur; const p = get(K[i - 1][1]), o = {}; const u = f * f * (3 - 2 * f); for (const k of KEYS) o[k] = lerp(p[k], cur[k], u); return o; }
  update(t) { const p = this.mixAt(t); if (this.voice) { const v = this.voice(t); if (v) { p.mouthO = Math.max(p.mouthO * .5, v.o); p.mouthW = lerp(1, v.w, .8); p.teeth = Math.max(p.teeth, .3); } } if (this.auto && p.open > .2) { const s = this.b.seed; const per = 3.1 + (s % 1.7), ph = (t + s) % per; const bl = ph < .16 ? Math.sin(ph / .16 * Math.PI) : 0; p.blink = Math.max(p.blink, bl); } for (const b of this.blinks) { const d = Math.abs(t - b); if (d < .09) p.blink = Math.max(p.blink, 1 - d / .09); } if (this.eyes) { const e = this.eyes(t); p.lx += e[0]; p.ly += e[1]; }
    this.b.jaw = p.mouthO; const sig = KEYS.map(k => p[k].toFixed(2)).join(); if (sig === this.sig) return; this.sig = sig; this.draw(p); this.t.needsUpdate = true; }

  draw(p) {
    const g = this.g, L = this.L; g.setTransform(this.k, 0, 0, this.k, 0, 0); g.clearRect(0, 0, S, S); g.lineCap = 'round'; g.lineJoin = 'round'; const mm = MM;
    const ey = 7.5, ex = 30.5; const open = clamp(p.open * (1 - p.blink), 0, 1.35);
    if (this.kind === 'tailor') this.seamLine(p);
    for (const s of [-1, 1]) {
      g.save(); g.translate(X(ex * s), Y(ey)); g.scale(s * mm, -mm); g.rotate(L.tilt * Math.PI / 180); const w = L.ew, h = L.eh * open, hw = w; // outer = +x
      // eye socket tint
      const sg = g.createRadialGradient(0, 2, 2, 0, 2, 19); sg.addColorStop(0, L.shadow); sg.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = sg; g.beginPath(); g.ellipse(0, 1, 19, 13, 0, 0, 7); g.fill();
      const up = (q) => { q.moveTo(-hw, -1.2); q.bezierCurveTo(-hw * .55, h * .98, hw * .30, h * 1.12, hw, h * .16 + .8); }, lo = (q) => { q.bezierCurveTo(hw * .62, -h * .52 - .6, -hw * .30, -h * .60 - .6, -hw, -1.2); };
      if (open > .06) {
        g.save(); const cp = new Path2D(); up(cp); lo(cp); g.clip(cp); g.fillStyle = L.white; g.fillRect(-20, -20, 40, 40);
        const ir = 7.0 * p.iris * (L.pin ? .62 : 1), ix = clamp(p.lx * s, -1, 1) * 6.4 - .4, iy = clamp(p.ly, -1, 1) * 3.6 + .6; const G = g.createRadialGradient(ix, iy - 2.2, .5, ix, iy, ir); G.addColorStop(0, L.iris[1]); G.addColorStop(.72, L.iris[0]); G.addColorStop(1, L.iris[2]); g.fillStyle = G; g.beginPath(); g.arc(ix, iy, ir, 0, 7); g.fill(); g.lineWidth = .9; g.strokeStyle = L.iris[2]; g.stroke(); g.fillStyle = '#050304'; g.beginPath(); g.arc(ix, iy, ir * (L.pin ? .30 : .44), 0, 7); g.fill();
        const top = g.createLinearGradient(0, h, 0, h * .15); top.addColorStop(0, 'rgba(20,8,16,.75)'); top.addColorStop(1, 'rgba(20,8,16,0)'); g.fillStyle = top; g.fillRect(-20, -4, 40, 24);
        g.fillStyle = '#fff'; g.beginPath(); g.ellipse(ix - 2.3 * s, iy + 2.6, 1.9, 1.5, 0, 0, 7); g.fill(); g.globalAlpha = .75; g.beginPath(); g.arc(ix + 2.4 * s, iy - 2.6, .85, 0, 7); g.fill(); g.globalAlpha = 1; if (p.tears > 0) { g.fillStyle = 'rgba(215,232,255,.55)'; g.beginPath(); g.ellipse(0, -h * .50, w * .8, 1.7, 0, 0, 7); g.fill(); } g.restore();
      }
      // lashes: a tapered upper stroke
      g.strokeStyle = g.fillStyle = L.lash; const lk = L.fem ? 1 : .72; g.beginPath(); g.moveTo(-hw - .3, -1.0 - .2); g.bezierCurveTo(-hw * .55, h * .98 + .4, hw * .30, h * 1.12 + .5, hw + .4, h * .16 + .8); g.lineTo(hw + 3.4 * lk, h * .22 + 2.4 * lk); g.bezierCurveTo(hw * .55, h * 1.12 + 2.8 * lk, -hw * .30, h * 1.10 + 2.2 * lk, -hw - .3, -1.0); g.fill();
      g.lineWidth = .8 * lk + .25; g.globalAlpha = .75; g.beginPath(); g.moveTo(hw, h * .16 + .4); g.bezierCurveTo(hw * .62, -h * .52 - .9, -hw * .05, -h * .60 - .9, -hw * .35, -h * .50 - 1.0); g.stroke(); g.globalAlpha = 1;
      if (L.crease) { g.globalAlpha = .55 * L.crease; g.lineWidth = .8; g.beginPath(); g.moveTo(-hw * .72, h * .72 + 1.6); g.bezierCurveTo(-hw * .3, h * 1.18 + 3.0, hw * .35, h * 1.25 + 3.2, hw * .98, h * .55 + 2.9); g.stroke(); g.globalAlpha = 1; }
      g.restore();
      // brow
      g.save(); g.translate(X((ex - .5) * s), Y(ey + 15.0 + p.browY + open * 1.2)); g.scale(s * mm, -mm); g.rotate((L.tilt * .7 + p.browA) * Math.PI / 180); g.fillStyle = L.brow; const b = L.browW; g.beginPath(); g.moveTo(-15.5 - p.furrow * 1.6, -b * .55 - p.furrow * .8); g.bezierCurveTo(-9, b * .5, 1, 3.2 + b * .3, 16.5, .2); g.bezierCurveTo(6, 3.0 + b * 1.25, -7, 1.6 + b * 1.15, -15.8 - p.furrow * 1.6, b * .75 - p.furrow * .8); g.closePath(); g.fill(); g.restore();
      if (p.furrow > .05) { g.strokeStyle = `rgba(60,20,14,${.55 * p.furrow})`; g.lineWidth = 1.0 * mm; g.beginPath(); g.moveTo(X(4.0 * s), Y(ey + 9)); g.quadraticCurveTo(X(5.2 * s), Y(ey + 13), X(3.8 * s), Y(ey + 17)); g.stroke(); }
      if (p.tears > 0) { g.strokeStyle = `rgba(205,228,255,${.80 * p.tears})`; g.lineWidth = 2.2 * mm; g.beginPath(); g.moveTo(X(27 * s), Y(ey - 7)); g.bezierCurveTo(X(30 * s), Y(ey - 22), X(35 * s), Y(ey - 38), X(31 * s), Y(ey - 38 - 30 * p.tears)); g.stroke(); g.strokeStyle = `rgba(255,255,255,${.9 * p.tears})`; g.lineWidth = .7 * mm; g.stroke(); }
    }
    // nose shadow
    g.strokeStyle = this.kind === 'tailor' ? 'rgba(60,40,60,.45)' : 'rgba(80,30,20,.42)'; g.lineWidth = 1.1 * mm; for (const s of [-1, 1]) { g.beginPath(); g.ellipse(X(6.2 * s), Y(-31.5), 2.6 * mm, 1.2 * mm, 0, 0, 7); g.fillStyle = 'rgba(40,12,10,.42)'; g.fill(); }
    // mouth
    const my = -57.6, W = 19.5 * p.mouthW, O = p.mouthO * 16, C = p.mouthC; g.save(); g.translate(X(0), Y(my)); g.scale(mm, -mm); const cy = C * .9;
    if (L.lipK > 0) { g.fillStyle = L.lip; g.globalAlpha = L.lipK; g.beginPath(); g.moveTo(-W, cy); g.bezierCurveTo(-W * .5, 3.4 + O * .10, -W * .22, 5.6 + O * .12, 0, 4.0 + O * .10); g.bezierCurveTo(W * .22, 5.6 + O * .12, W * .5, 3.4 + O * .10, W, cy); g.bezierCurveTo(W * .5, -5.6 - O * 1.10, -W * .5, -5.6 - O * 1.10, -W, cy); g.fill(); g.globalAlpha = 1; }
    if (O > .5) { const m = new Path2D(); m.moveTo(-W * .86, cy * .8); m.bezierCurveTo(-W * .4, 1.6 + O * .10, W * .4, 1.6 + O * .10, W * .86, cy * .8); m.bezierCurveTo(W * .5, -O * 1.12 - 1, -W * .5, -O * 1.12 - 1, -W * .86, cy * .8); g.fillStyle = '#24060a'; g.fill(m); g.save(); g.clip(m); if (O > 4) { g.fillStyle = '#8a2f33'; g.beginPath(); g.ellipse(0, -O * .98, W * .55, O * .38, 0, 0, 7); g.fill(); } if (p.teeth > .05) { g.globalAlpha = clamp(p.teeth * 1.4); g.fillStyle = '#efe8dc'; g.fillRect(-W, -.8 - O * .04, W * 2, 5); if (p.teeth > .8) g.fillRect(-W, -O * 1.05 - 3, W * 2, 3.6); g.globalAlpha = 1; } g.restore(); g.strokeStyle = '#2a0a0c'; g.lineWidth = .8; g.stroke(m); }
    else { g.strokeStyle = this.kind === 'tailor' ? '#2a0c12' : '#3a1212'; g.lineWidth = 1.25; g.beginPath(); g.moveTo(-W, cy); g.bezierCurveTo(-W * .45, -C * .35 + .5, W * .45, -C * .35 + .5, W, cy); g.stroke(); g.lineWidth = .8; g.beginPath(); g.moveTo(-W, cy); g.lineTo(-W - 1.4, cy + Math.sign(C) * 1.0); g.moveTo(W, cy); g.lineTo(W + 1.4, cy + Math.sign(C) * 1.0); g.stroke(); }
    g.globalAlpha = .35; g.strokeStyle = '#3a1212'; g.lineWidth = .9; g.beginPath(); g.moveTo(-6, -8.6 - O * 1.0); g.quadraticCurveTo(0, -10.2 - O * 1.0, 6, -8.6 - O * 1.0); g.stroke(); g.globalAlpha = 1; g.restore();
    if (p.sweat > 0) { g.fillStyle = `rgba(225,238,255,${.7 * p.sweat})`; for (const [x, y] of [[-46, 24], [44, 30], [50, -8], [-52, -14]]) { g.beginPath(); g.ellipse(X(x), Y(y), 1.6 * mm, 2.6 * mm, 0, 0, 7); g.fill(); } }
    if (p.blood > 0) { g.strokeStyle = '#d3141c'; g.lineWidth = 1.3 * mm; for (const [x0, y0, x1, y1] of [[34, -14, 52, -26], [30, -20, 46, -30]]) { g.globalAlpha = p.blood; g.beginPath(); g.moveTo(X(x0), Y(y0)); g.lineTo(X(x1), Y(y1)); g.stroke(); } g.globalAlpha = 1; }
    if (p.seam > 0 && this.kind !== 'tailor') this.crawl(p.seam);
  }
  seamPt(v) { return [-24 + 40 * v + 6 * Math.sin(v * 5.2), 62 - 168 * v]; } // brow to jaw, off centre
  seamLine() { const g = this.g; g.strokeStyle = '#1b1216'; g.lineWidth = 1.3 * MM; g.beginPath(); for (let i = 0; i <= 40; i++) { const [x, y] = this.seamPt(i / 40); i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y)); } g.stroke(); g.lineWidth = 1.0 * MM; for (let i = 1; i < 22; i++) { const [x, y] = this.seamPt(i / 22), [a, b] = this.seamPt(i / 22 + .02); const dx = a - x, dy = b - y, l = Math.hypot(dx, dy); const nx = -dy / l * 4.6, ny = dx / l * 4.6; g.beginPath(); g.moveTo(X(x - nx), Y(y - ny - 1.2)); g.lineTo(X(x + nx), Y(y + ny + 1.2)); g.stroke(); } }
  crawl(k) { // white thread sewing its way up a living face
    const g = this.g; g.strokeStyle = 'rgba(30,8,10,.85)'; g.lineWidth = 1.6 * MM; const n = Math.floor(40 * clamp(k)); g.beginPath(); for (let i = 0; i <= n; i++) { const [x, y] = this.seamPt(1 - i / 40); i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y)); } g.stroke(); g.strokeStyle = '#fbf6ea'; g.lineWidth = 1.4 * MM; const m = Math.floor(22 * clamp(k)); for (let i = 1; i < m; i++) { const [x, y] = this.seamPt(1 - i / 22), [a, b] = this.seamPt(1 - i / 22 + .02); const dx = a - x, dy = b - y, l = Math.hypot(dx, dy); g.beginPath(); g.moveTo(X(x + dy / l * 5), Y(y - dx / l * 5 - 1)); g.lineTo(X(x - dy / l * 5), Y(y + dx / l * 5 + 1)); g.stroke(); } }
}
