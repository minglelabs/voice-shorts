// Renders whole shots to disk. Every frame belongs to the film's own 24 fps grid, so the pieces join without drift.
import { Renderer } from './engine/core.js';
import { timeline, open, ORDER } from './film.js';
const q = new URLSearchParams(location.search), post = (u, b) => fetch(u, { method: 'POST', body: b }), say = (m) => post('/log', m);
for (const k of ['error', 'warn']) { const f = console[k]; console[k] = (...m) => { say((k === 'error' ? 'ERR ' : 'WARN ') + m.map(String).join(' ').slice(0, 900)); f(...m); }; } addEventListener('error', e => say('ERR ' + e.message)); document.getElementById('c').addEventListener('webglcontextlost', () => say('ERR context lost'));
const FPS = 24, MAX = +(q.get('max') || 0), W = +(q.get('w') || 1920), H = +(q.get('h') || 804), N0 = +(q.get('n') || 12);
const apOf = (s) => { const a = s.cam.ap; return typeof a === 'number' ? a : Array.isArray(a) ? Math.max(...a.map(k => k[1])) : 0; };
try {
  const tl = await timeline(ORDER);
  if (q.get('list')) { await say('DONE ' + JSON.stringify(tl.shots.map(s => ({ id: s.id, scene: s.scene, T0: s.T0, dur: s.dur, f0: Math.ceil(s.T0 * FPS - 1e-6), f1: Math.ceil((s.T0 + s.dur) * FPS - 1e-6) })))); }
  else {
    const ids = q.get('id').split(','), list = ids.map(id => tl.shots.find(s => s.id === id)); const cv = document.getElementById('c'), R = new Renderer(cv, W, H), { player } = await open(R, tl, list), gl = R.r.getContext();
    for (const s of list) {
      const f0 = Math.ceil(s.T0 * FPS - 1e-6), f1 = Math.ceil((s.T0 + s.dur) * FPS - 1e-6), N = Math.round(N0 * (apOf(s) >= .006 ? 1.5 : 1)); await post('/open', JSON.stringify({ id: s.id, w: W, h: H, fps: FPS, out: `shots/${s.id}.part.mp4` })); const t0 = performance.now(); let last = Promise.resolve(); const bufs = [0, 1, 2].map(() => new Uint8Array(W * H * 4)); const wait = [null, null, null];
      let seen = 0; for (let f = f0; f < (MAX ? Math.min(f1, f0 + MAX) : f1); f++) { player.frame(s, f / FPS - s.T0, 1 / FPS, N); const k = (f - f0) % 3; if (wait[k]) await wait[k]; gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, bufs[k]); const b = bufs[k]; for (let i = 0; i < b.length; i += 4 * 997) if (b[i] + b[i + 1] + b[i + 2] > 40) { seen++; break; } last = wait[k] = last.then(() => post('/frame?id=' + s.id, b)); }
      await last; await post('/close?id=' + s.id); const e = gl.getError(); await say(`SHOT ${s.id} ${f1 - f0} frames, ${((performance.now() - t0) / (f1 - f0)).toFixed(0)} ms/frame, N ${N}, gl ${e}${seen ? '' : ' BLACK'}`);
    }
    await say('DONE');
  }
} catch (e) { await say('FAIL ' + (e.stack || e)); }
