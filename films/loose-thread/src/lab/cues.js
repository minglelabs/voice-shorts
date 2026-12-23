// Every sound cue in film time. A cue registered in scene time is heard in each shot whose clock passes over it.
import { timeline, ORDER } from '../film.js'; import { loadProps } from '../engine/kit.js'; import { V, D2R } from '../engine/math.js'; import { ShotPlayer } from '../engine/world.js';
export default async function (cv, q, say) {
  await loadProps(); const tl = await timeline(ORDER); const out = [], beds = new Set(['amb_loom', 'amb_station', 'amb_bar', 'amb_rain', 'amb_wind', 'amb_train', 'amb_night', 'amb_void', 'band', 'rail_sing']); const T = ShotPlayer.prototype.sceneTime;
  for (const n of ORDER) {
    const S = tl.shots.filter(s => s.scene === n); if (!S.length) continue; const W = await tl.mods[n].build(tl.L, tl);
    for (const s of S) {
      const w = W[s.w]; const st = (u) => T.call(null, s, u), t0 = st(0), t1 = st(s.dur); const cam = (u) => { w.now = st(u); w.tau = u; let p = s.cam.p; if (typeof p === 'function') { try { p = p(u, w); } catch { return null; } } else if (Array.isArray(p[0])) { let i = 0; while (i < p.length - 2 && u >= p[i + 1][0]) i++; p = p[i][1]; } return p.isVector3 ? p : V(...p); };
      const rate = (u) => (st(Math.min(s.dur, u + .02)) - st(Math.max(0, u - .02))) / (Math.min(s.dur, u + .02) - Math.max(0, u - .02));
      for (const e of w.events) {
        const bed = beds.has(e.kind), end = e.t + (e.dur || 0); if (bed || (e.dur && e.t < t0 && end > t0)) { if (!(end > t0 && e.t < t1)) continue; const a = e.t <= t0 ? 0 : inv(st, e.t, s.dur), b = end >= t1 ? s.dur : inv(st, end, s.dur); if (b - a > .05) out.push({ T: s.T0 + a, kind: e.kind, g: e.g, dur: b - a, off: Math.max(0, st(a) - e.t), bed, shot: s.id, cont: e.t < t0, scene: n }); continue; }
        if (e.t < t0 - 1e-6 || e.t >= t1) continue; const u = inv(st, e.t, s.dur); let pan = 0, dist = 3; if (e.p) { const c = cam(u); let at = s.cam.at; try { at = typeof at === 'function' ? at(u, w) : Array.isArray(at[0]) ? at[0][1] : at; } catch { at = null; } if (c && at) { const a = at.isVector3 ? at.clone() : V(...at), f = a.sub(c).setY(0).normalize(), d = V(...e.p).sub(c); dist = d.length(); pan = Math.max(-1, Math.min(1, d.dot(V(-f.z, 0, f.x)) / Math.max(1, dist))); } } const r = rate(u); out.push({ T: s.T0 + u, kind: e.kind, g: e.g, dur: e.dur ? Math.min(e.dur / Math.max(.15, r), s.dur - u + .4) : 0, rate: +r.toFixed(3), pan: +pan.toFixed(2), dist: +dist.toFixed(1), note: e.note, dir: e.dir, who: e.who, shot: s.id, scene: n });
      }
    }
    await say(`${n}: ${out.filter(e => e.scene === n).length} cues`);
  }
  out.sort((a, b) => a.T - b.T); const J = { dur: tl.dur, shots: tl.shots.map(s => ({ id: s.id, scene: s.scene, T0: +s.T0.toFixed(4), dur: s.dur, rate: +((T.call(null, s, s.dur) - T.call(null, s, 0)) / s.dur).toFixed(3) })), vo: tl.vo.map(v => ({ id: v.id, who: v.who, as: v.as, T: +v.T.toFixed(4), dur: v.dur, g: v.g, fx: v.fx, text: v.text, shot: v.shot })), cues: out.map(e => ({ ...e, T: +e.T.toFixed(4) })) };
  await fetch('/png?f=cues.json', { method: 'POST', body: JSON.stringify(J) }); const c = {}; out.forEach(e => c[e.kind] = (c[e.kind] || 0) + 1); await say(Object.entries(c).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k}:${v}`).join(' '));
}
function inv(f, y, d) { let a = 0, b = d; for (let i = 0; i < 40; i++) { const m = (a + b) / 2; if (f(m) < y) a = m; else b = m; } return (a + b) / 2; }
