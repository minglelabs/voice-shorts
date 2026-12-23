// Plays shots at 24 fps and lists heads that turn too far in a single frame while they can be seen (?s=scene,scene &lim=degrees &tag=name also saves every head angle to out/lab/heads_name_scene.json)
import { timeline, open } from '../film.js'; import { ShotPlayer } from '../engine/world.js'; import { V, D2R } from '../engine/math.js';
export default async function (cv, q, say) { const tl = await timeline(), lim = +(q.get('lim') || 20), tag = q.get('tag'), out = []; let n = 0;
  for (const sc of q.get('s').split(',')) { const S = tl.shots.filter(s => s.scene === sc), { worlds } = await open(null, tl, S), P = new ShotPlayer(null, worlds), log = {};
    for (const s of S) { const w = worlds[s.w]; P.enter(s); const last = new Map(), N = Math.round(s.dur * 24); n++;
      for (let f = 0; f < N; f++) { P.pose(s, f / 24); const cam = w.camera; cam.updateMatrixWorld(); cam.updateProjectionMatrix();
        for (const a of w.actors) { const b = a.b; if (!b.visible || a.rag || a.dead || b.bi.head === undefined) { last.delete(a); continue; } const r = b.R[b.bi.chest].clone().invert().multiply(b.R[b.bi.head]), o = last.get(a); last.set(a, r); const h = b.P[b.bi.head], d = h.distanceTo(cam.position), p = h.clone().project(cam), size = .24 / (d * 2 * Math.tan(cam.fov * D2R / 2)); if (!(Math.abs(p.x) < 1.05 && Math.abs(p.y) < 1.1 && p.z < 1 && size > .03)) continue;
          if (tag) (log[s.id] = log[s.id] || []).push([f, a.name || 'x', ...r.toArray().map(x => +x.toFixed(4)), +size.toFixed(3)]); if (!o) continue; const deg = 2 * Math.acos(Math.min(1, Math.abs(r.dot(o)))) / D2R; if (deg >= lim) out.push(`${s.id}@${f} ${a.name || 'x'} ${deg.toFixed(0)}deg ${(size * 100).toFixed(0)}%`); } } }
    if (tag) await fetch(`/png?f=lab/heads_${tag}_${sc}.json`, { method: 'POST', body: JSON.stringify(log) }); }
  await say(`${q.get('s')}: ${n} shots, fast heads ${out.length}: ${out.join(', ') || 'none'}`); }
