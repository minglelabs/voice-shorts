// Opens every render batch cold, exactly as tools/render.mjs groups them, plays it at 24 fps and lists bodies or cameras with a value that is not a number (?s=scene,scene)
import { timeline, open } from '../film.js'; import { ShotPlayer } from '../engine/world.js';
export default async function (cv, q, say) { const tl = await timeline(), only = q.get('s').split(','), chunks = [], bad = new Map(); let n = 0, frames = 0; const fr = (s) => Math.ceil((s.T0 + s.dur) * 24 - 1e-6) - Math.ceil(s.T0 * 24 - 1e-6), ok = (v) => Number.isFinite(v.x + v.y + v.z);
  for (const s of tl.shots) { const c = chunks.at(-1); if (c && c[0].scene === s.scene && c.reduce((a, b) => a + fr(b), 0) < 150) c.push(s); else chunks.push([s]); }
  for (const c of chunks) { if (!only.includes(c[0].scene)) continue; const { worlds } = await open(null, tl, c), P = new ShotPlayer(null, worlds);
    for (const s of c) { const w = worlds[s.w]; P.enter(s); n++; for (let f = 0; f < fr(s); f++) { P.pose(s, f / 24); frames++; const hit = (k) => bad.set(`${s.id}.${k}`, bad.get(`${s.id}.${k}`) ?? f); if (!ok(w.camera.position) || !Number.isFinite(w.camera.fov)) hit('camera'); for (const a of w.actors) if (a.b.visible && a.b.P.some(p => !ok(p))) hit(a.name || 'x'); } } }
  await say(`${q.get('s')}: ${n} shots, ${frames} frames, broken ${bad.size}: ${[...bad].map(([k, f]) => `${k}@${f}`).join(', ') || 'none'}`); }
