// The film: scene order, timeline, dialogue placement. Shot lists are pure data; worlds are built on demand.
import { ShotPlayer } from './engine/world.js';
import { loadProps } from './engine/kit.js';
export const ORDER = ['loom', 'station', 'bar', 'fight', 'undone', 'street', 'train', 'midnight', 'outro'];
const LOUD = new Set(['m1', 'm2', 'r10', 'j6', 'r11', 'j7']);
export async function loadLines() { const r = await fetch('/audio/lines.json'); const J = r.ok ? await r.json() : {}; const L = (id) => J[id]?.dur ?? 1.5; L.J = J; return L; }
/** whole timeline without building any set */
export async function timeline(names = ORDER) { const L = await loadLines(); const out = []; let T = 0; const mods = {}; for (const n of names) { let m; try { m = await import(`./shots/${n}.js`); } catch (e) { if (String(e).includes('Failed to fetch')) continue; throw e; } mods[n] = m; const S = m.shots(L); S.forEach((s, i) => { s.scene = n; s.idx = i; s.T0 = T; T += s.dur; out.push(s); }); }
  const vo = []; for (const s of out) for (const [id, off, o] of s.vo || []) { const l = L.J[id], loud = LOUD.has(id); if (!l) { console.warn('no line', id); continue; } vo.push({ id, who: l.who, as: o?.as, T: s.T0 + off, dur: l.dur, text: l.text, m: loud ? l.mouth.map(([a, b]) => [Math.min(1.15, a * 2.1), b]) : l.mouth, shot: s.id, g: o?.g ?? 1, fx: o?.fx }); } for (const s of out) s.lips = vo.filter(v => v.T < s.T0 + s.dur + .1 && v.T + v.dur > s.T0 - .6); return { shots: out, vo, dur: T, mods, L }; }
export async function open(R, tl, need) { await loadProps(); const worlds = {}; for (const n of new Set(need.map(s => s.scene))) Object.assign(worlds, await tl.mods[n].build(tl.L, tl)); return { player: new ShotPlayer(R, worlds), worlds }; }
