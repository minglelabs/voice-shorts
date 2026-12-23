"""python3 audio/mix.py [parts]   Builds every stem in parallel, then mixes and masters to out/audio/mix.wav.
Parts already on disk are reused unless named: vo sfx beds score."""
import json, os, re, subprocess, sys, time
for _k in ('OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'OMP_NUM_THREADS'): os.environ.setdefault(_k, '1')
import warnings; warnings.filterwarnings('ignore', message='Chunk')
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
from scipy.ndimage import maximum_filter1d, minimum_filter1d, uniform_filter1d
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import dsp, sfx, beds, score, compose  # noqa: E401,E402
from dsp import SR, put, pan, rs, lp, hp, conv, ir, fade  # noqa: E402

OUT = os.path.join(HERE, '..', 'out', 'audio'); J = json.load(open(os.path.join(HERE, '..', 'out', 'cues.json'))); DUR = J['dur']; N = int((DUR + .05) * SR); SCN = []
for q in J['shots']:
    if not SCN or SCN[-1][0] != q['scene']: SCN.append([q['scene'], q['T0'], 0])
    SCN[-1][2] = q['T0'] + q['dur']
ROOM = {'loom': (3.2, .30), 'station': (2.3, .26), 'bar': (.8, .14), 'fight': (.95, .17), 'undone': (.95, .18), 'street': (1.5, .20), 'train': (1.0, .12), 'midnight': (3.0, .28), 'outro': (4.0, .40)}
BED = {'amb_loom': -12, 'amb_station': -13, 'amb_bar': -15, 'amb_rain': -15, 'amb_wind': -12, 'amb_train': -9, 'amb_night': -10, 'amb_void': -10, 'rail_sing': -13, 'band': -8}; CROWD = {'applause': -11, 'applause_far': -14, 'gasp_crowd': -13, 'screams': -13}
MARK = ('quiet', 'silence', 'hush')
db = lambda x: 10 ** (x / 20)


def save(name, t0, y): np.save(f'{OUT}/{name}.npy', y.astype(np.float32)); json.dump(t0, open(f'{OUT}/{name}.json', 'w')); return name


def joined(C):
    """cues that carry on over a cut become one long sound with a level for every piece"""
    out = []; last = {}
    for c in sorted(C, key=lambda c: c['T']):
        p = last.get(c['kind'])
        if c.get('dur') and p and p['dur'] and c['T'] <= p['T'] + p['dur'] + .15 and c.get('cont', True): p['dur'] = max(p['dur'], c['T'] + c['dur'] - p['T']); p['seg'].append((c['T'], c)); continue
        c = dict(c, seg=[(c['T'], c)]); out.append(c)
        if c.get('dur'): last[c['kind']] = c
    return out


def level(c):
    d = c.get('dist') or 3; k = c['kind']; g = 20 * np.log10(max(.05, c.get('g') or 1)); t = c['T']
    if k in ('train_far', 'train_in', 'brakes', 'horn'): return g + {'train_far': np.interp(t, [43, 50], [-9, 0]), 'train_in': np.interp(t, [50, 59.5], [-12, 0]), 'brakes': np.interp(t, [53, 59], [-11, 0]), 'horn': np.interp(t, [52, 57], [-6, 0]) if t < 100 else -3}[k]
    return g - min(13, max(0, 3.3 * np.log2(max(d, 1.5) / 3)))


VARY = {'smg': 7, 'rotary': 5, 'hit_glass': 6, 'hit_wood': 8, 'hit_stone': 6, 'hit_metal': 6, 'hit_stuff': 6, 'glass': 6, 'casing': 5, 'crumble': 5, 'gravel': 5, 'needle': 5, 'throw': 4, 'heel': 5, 'cloth_fast': 5}


def sfx_scene(name):
    _, a, b = next(s for s in SCN if s[0] == name); t0 = max(0, a - .5); n = int((min(DUR + .05, b + 4.5) - t0) * SR); y = np.zeros((2, n)); w = np.zeros((2, n)); rt, send = ROOM[name]; dsp.seed(len(name) * 997 + int(a)); bank = {}; g_ = np.random.default_rng(int(a) + 5)
    for c in joined([c for c in J['cues'] if c['scene'] == name and c['kind'] not in MARK and c['kind'] not in BED and c['kind'] not in CROWD]):
        k = c['kind']; r = c.get('rate') or 1; d = c.get('dur') or 0
        if k == 'pluck': x = sfx.K[k](0, int(c.get('note') or 0))
        elif k in VARY:
            v = bank.setdefault(k, []); 
            if len(v) < VARY[k]: v.append(sfx.K[k](0)); x = v[-1]
            else: x = v[g_.integers(len(v))]
            x = rs(x, g_.uniform(.94, 1.06))
        else: x = sfx.K[k](d)
        if r < .75 and not d: x = rs(x, max(.52, r ** .38)); x = lp(x, 5200, 1)  # slow motion: lower, longer, softer on top
        lv = level(c) + sfx.GAIN[k]; x = fade(np.asarray(x, float), .001, .02); D = c.get('dist') or 3
        if D > 14 and k not in ('train_far', 'train_in', 'brakes', 'horn', 'rail_sing'): x = lp(x, 9000 * 14 / D, 1)
        if len(c['seg']) > 1: ts = [q[0] - c['T'] for q in c['seg']]; gs = [db(level(q[1]) - level(c)) for q in c['seg']]; x = x * np.interp(np.arange(len(x)) / SR, ts, gs)
        s = pan(x, (c.get('pan') or 0) * .75); put(y, s, c['T'] - t0, db(lv)); put(w, s, c['T'] - t0, db(lv) * send)
    return save('sfx_' + name, t0, y + conv(w, ir(rt, 180, 6500)) * 1.0)


def bed(kind):
    C = [c for c in J['cues'] if c['kind'] == kind]; G = []
    for c in sorted(C, key=lambda c: c['T']):
        a, b = c['T'], c['T'] + c['dur']
        if G and a <= G[-1][1] + .06: G[-1][1] = max(b, G[-1][1])
        else: G.append([a, b])
    t0, t1 = G[0][0], G[-1][1] + (3 if kind in CROWD else 0); d = t1 - t0 + .1
    if kind == 'band': y = beds.band(d)
    elif kind in CROWD: y = np.zeros((2, int(d * SR))); [put(y, beds.crowd(kind, b - a + (.6 if kind != 'gasp_crowd' else 0), i + 3), a - t0) for i, (a, b) in enumerate(G)]
    else: y = beds.amb(kind, d, 3)
    y = np.asarray(y, float); n = y.shape[1]; t = np.arange(n) / SR + t0; e = np.zeros(n)
    for a, b in G: e = np.maximum(e, np.clip((t - a) / (.05 if a > 1 else 1.5) + .0, 0, 1) * np.clip((b + (.9 if kind in CROWD else .04) - t) / (.8 if kind in CROWD else .06), 0, 1))
    y = y * e; r = np.sqrt((y ** 2).sum() / max(1, (e > .5).sum() * 2)); y = y / (r + 1e-9) * db(-12 if kind != 'band' else -14)
    if kind in ('applause', 'screams', 'gasp_crowd'): y = y + conv(y, ir(2.0 if kind == 'applause' else 1.0, 200, 6000)) * .3
    return save('bed_' + kind, t0, y * db({**BED, **CROWD}[kind]))


def room(_):
    """the empty club after the shooting: broken window, rain outside, one tired sign"""
    a, b = 150.1, 269.2; d = b - a; r = np.stack([lp(q, 1500) for q in beds.amb('amb_rain', d, 8)]) * .55 + beds.amb('amb_night', d, 9) * .8; n = r.shape[1]; t = np.arange(n) / SR; return save('bed_room', a, r / np.sqrt((r ** 2).mean()) * db(-33) * np.clip(t / 1.5, 0, 1) * np.clip((d - t) / .05, 0, 1))


def calls(_):
    beds.voices(); dsp.seed(3); y = np.zeros((2, int(165 * SR))); h = ir(2.2, 250, 4200); h2 = ir(.9, 250, 5000)
    for k, t, g, p in beds.CALLS: x = beds.rd(f'{beds.VO}/x_{k}.wav'); x = dsp.bp(x, 500, 3200, 2) if k == 'pa' else dsp.sat(rs(x, 1.04) * 2.0, 1.6); x = x / np.abs(x).max(); s = pan(x, p); z = np.pad(s, ((0, 0), (0, 2 * SR))); put(y, z * .30 + conv(z, h if t < 100 else h2) * 1.3, t, g * db(-15))
    return save('bed_calls', 0., y)


def vo(_):
    y = np.zeros((2, N)); LOUD = {'m1': 3.5, 'm2': 3, 'r10': 4, 'j6': 4, 'r11': 4, 'j7': 5, 'h3': 1, 't6': 3, 'j10': 2, 't9': 2}; dsp.seed(9)
    for v in J['vo']:
        _, x = wavfile.read(os.path.join(HERE, '..', 'out', 'voice', v['id'] + '.wav')); x = x.astype(float) / 32768; sc = next(s[0] for s in SCN if s[1] - .01 <= v['T'] < s[2]); rt, send = ROOM[sc]; g = db(LOUD.get(v['id'], 0)) * (v.get('g') or 1); x = np.concatenate([x, np.zeros(int(1.6 * SR))])
        if v.get('fx') == 'inside': x = lp(x, 1500, 2) * 1.5; x = x + .45 * np.roll(x, int(.021 * SR)) + .3 * np.roll(x, int(.037 * SR)); send = .5
        s = np.stack([x, x]); put(y, s, v['T'], g); 
        if v['who'] != 'heddle': put(y, conv(s, ir(rt, 220, 5200)), v['T'], g * send * .75)
    return save('vo', 0., y)


def music(part):
    s = compose.compose(J, part); dsp.seed(77); g = {'str': -4.0, 'plk': -1.0, 'bass': -3.5, 'drm': -6.5, 'vox': -4.0}; wet = {'str': .22, 'plk': .30, 'bass': .0, 'drm': .10, 'vox': .40}; h = ir(2.4, 180, 6000); y = np.zeros((2, s.b['str'].shape[1])); w = np.zeros_like(y)
    for k, v in s.b.items(): y += v * db(g[k]); w += v * db(g[k]) * wet[k]
    return save('score_' + part, s.t0, y + conv(w, h))


def env_marks(kinds, lo, a=.05, r=.25):
    """gain curve at 200 Hz that dips to lo while any of these marks is on"""
    n = int(DUR * 200) + 20; e = np.ones(n)
    for c in J['cues']:
        if c['kind'] in kinds: i, j = int(c['T'] * 200), int((c['T'] + (c['dur'] or .3)) * 200); e[i:j] = lo
    k = np.exp(-1 / (a * 200)); q = np.exp(-1 / (r * 200)); g = 1.; o = np.empty(n)
    for i, v in enumerate(e): g = v + (g - v) * (k if v < g else q); o[i] = g
    return np.interp(np.arange(N) / SR, np.arange(n) / 200, o)


FADER = [(17.3, 37.2, -2.5), (92.6, 149.0, -2.5), (219, 238.5, -1.5), (323.2, 336, -3), (342, 348.6, -1.5), (358.5, 379, -2), (379.3, 409.1, -1.5)]  # music and rooms step back in the quiet scenes


def fader():
    n = int(DUR * 50) + 5; e = np.zeros(n)
    for a, b, g in FADER: e[int(a * 50):int(b * 50)] = g
    e = uniform_filter1d(e, 41); return db(np.interp(np.arange(N) / SR, np.arange(n) / 50, e))


def tone(x): return x + (hp(x, 2600, 1) * (db(3.6) - 1)) - lp(x, 105, 1) * (1 - db(-2.2))


def follow(x, a=.05, r=.35, h=240):
    m = np.abs(x).max(0)[:N // h * h].reshape(-1, h).max(1); k, q = np.exp(-h / SR / a), np.exp(-h / SR / r); o = np.empty(len(m)); g = 0.
    for i, v in enumerate(m): g = v + (g - v) * (k if v > g else q); o[i] = g
    return np.interp(np.arange(N), np.arange(len(o)) * h, o)


def limit(y, c, w=.004):
    k = int(w * SR) | 1; p = np.maximum(*[np.abs(resample_poly(q, 4, 1)).reshape(-1, 4).max(1) for q in y])  # true peaks, between the samples too
    g = np.minimum(1, c / np.maximum(maximum_filter1d(p, k), 1e-9)); g = uniform_filter1d(minimum_filter1d(g, k), k); return y * g


def lufs(p): e = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', p, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr; s = e[e.rindex('Summary'):]; return [float(re.search(k + r':\s+(-?[\d.]+)', s).group(1)) for k in ('I', 'LRA', 'Peak')]


def gather(pre):
    y = np.zeros((2, N))
    for f in sorted(os.listdir(OUT)):
        if f.startswith(pre) and f.endswith('.npy'): put(y, np.load(f'{OUT}/{f}').astype(float), json.load(open(f'{OUT}/{f[:-4]}.json')))
    return y


def run(j): f, a = j; t = time.time(); return globals()[f](a), time.time() - t


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True); want = sys.argv[1:] or ['vo', 'sfx', 'beds', 'score']; T_ = time.time(); jobs = []
    if 'score' in want: jobs += [('music', p) for p in ('fight', 'opening', 'midnight', 'undone', 'chase', 'bar', 'coda')]
    if 'sfx' in want: jobs += [('sfx_scene', s) for s in ('fight', 'station', 'street', 'undone', 'midnight', 'train', 'loom', 'bar', 'outro')]
    if 'beds' in want: jobs += [('calls', 0), ('room', 0)] + [('bed', k) for k in (*BED, *CROWD)]
    if 'vo' in want: jobs.append(('vo', 0))
    with ProcessPoolExecutor(4) as ex:
        for name, s in ex.map(run, jobs): print(f'{name} {s:.0f}s', end='  ', flush=True)
    print(f'\nstems {time.time() - T_:.0f}s'); V, X, A, M = (gather(k) for k in ('vo', 'sfx_', 'bed_', 'score'))
    under = 1 / (1 + (follow(V) / .055) ** 1.6 * 1.25); hush = env_marks(('hush',), .22, .03, .06); quiet = env_marks(('quiet',), .5, .3, .5); inner = env_marks(('silence',), 0., .08, .25)
    A = (A * inner + np.stack([lp(q, 380) for q in A]) * (1 - inner) * .45) * quiet * hush * (.26 + .74 * under); X = X * hush * (.42 + .58 * under); big = 1 / (1 + np.maximum(0, follow(X, .01, .30) - .30) * 1.1); M = M * hush * (.30 + .70 * under) * big
    fd = fader(); A = A * fd; M = M * fd; y = V * db(3.0) + X * db(-1.5) + A + M * db(-1.0); y = np.stack([tone(hp(q, 28, 2)) for q in y]); e = follow(y, .015, .22); y = y * np.where(e > .32, (np.maximum(e, 1e-6) / .32) ** (1 / 2.2 - 1), 1)
    y[:, -int(1.2 * SR):] *= np.linspace(1, 0, int(1.2 * SR)); wavfile.write(OUT + '/pre.wav', SR, (y.T * .5).astype(np.float32)); I = lufs(OUT + '/pre.wav')[0]; y = limit(y * .5 * db(-15.0 - I), db(-1.6)); wavfile.write(OUT + '/mix.wav', SR, (np.clip(y, -1, 1).T * 32767).astype('<i2')); print('LUFS %.1f  LRA %.1f  peak %.1f dB' % tuple(lufs(OUT + '/mix.wav')), f'{time.time() - T_:.0f}s'); os.remove(OUT + '/pre.wav')
    np.savez_compressed(OUT + '/levels.npz', **{k: np.sqrt(np.add.reduceat((v ** 2).mean(0), np.arange(0, N, SR // 2)) / (SR // 2)) for k, v in dict(vo=V * db(3.0), sfx=X * db(-1.5), bed=A, mus=M * db(-1.0)).items()})
