"""Synthesise every effect the film asks for once and report anything silent, clipped, broken or slow."""
import json, os, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import sfx  # noqa: E402
BEDS = ('amb_', 'quiet', 'silence', 'hush', 'screams', 'gasp_crowd', 'band', 'applause', 'rail_sing')


def one(a):
    k, d = a; t = time.time()
    try: y = np.asarray(sfx.K[k](d))
    except Exception as e: return k, d, 0, 0, f'{type(e).__name__}: {e}'
    p = float(np.abs(y).max()); bad = '' if np.isfinite(y).all() and .05 < p < 1.6 else 'level'; return k, d, p, time.time() - t, bad


if __name__ == '__main__':
    C = json.load(open(os.path.join(HERE, '../out/cues.json')))['cues']; ks = {}
    for c in C: ks.setdefault(c['kind'], set()).add(round(c.get('dur') or 0, 1))
    miss = [k for k in ks if k not in sfx.K and not k.startswith(BEDS)]; jobs = [(k, d) for k, ds in ks.items() if k in sfx.K for d in {min(ds), max(ds)}]; t = time.time()
    with ProcessPoolExecutor(4) as ex: R = list(ex.map(one, jobs))
    print('missing', miss); print(len(R), 'renders of', len(ks), 'kinds in', round(time.time() - t, 1), 's')
    for r in R:
        if r[4] or r[3] > 1.5: print('  ', r[0], 'd', r[1], 'peak %.2f' % r[2], '%.2fs' % r[3], r[4])
