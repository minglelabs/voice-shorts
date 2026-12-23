"""python3 tools/qa.py   Looks at every rendered shot: length, darkness, frozen frames, one-frame flashes."""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out'); W, H = 160, 67


def look(s):
    p = f"{ROOT}/shots/{s['id']}.mp4"
    if not os.path.exists(p): return s['id'], None
    r = subprocess.run(['ffmpeg', '-loglevel', 'error', '-threads', '1', '-i', p, '-vf', f'scale={W}:{H}', '-pix_fmt', 'gray', '-f', 'rawvideo', '-'], capture_output=True).stdout; f = np.frombuffer(r, np.uint8).reshape(-1, H, W).astype(float); n = len(f); m = f.mean((1, 2)); hi = np.percentile(f, 98, axis=(1, 2)); d = np.abs(np.diff(f, axis=0)).mean((1, 2)) if n > 1 else np.zeros(1); out = []
    if n != s['f1'] - s['f0']: out.append(f"frames {n} != {s['f1'] - s['f0']}")
    dark = (hi < 40).mean()
    if dark > .25: out.append(f'dark {dark:.0%} (mean {m.mean():.1f}, p98 {hi.mean():.0f})')
    if (d < .02).mean() > .2: out.append(f'frozen {(d < .02).mean():.0%}')
    if n > 4: j = [i for i in range(1, n - 1) if abs(m[i] - m[i - 1]) > 14 and abs(m[i] - m[i + 1]) > 14 and (m[i] - m[i - 1]) * (m[i] - m[i + 1]) > 0]; out += [f'flash at {j}'] if j else []
    if (f > 250).mean() > .30: out.append(f'blown {(f > 250).mean():.0%}')
    return s['id'], out


if __name__ == '__main__':
    L = json.load(open(ROOT + '/shots.json')); only = set(sys.argv[1:])
    with ThreadPoolExecutor(3) as ex: R = list(ex.map(look, [s for s in L if not only or s['id'] in only]))
    print(sum(r[1] is not None for r in R), 'of', len(R), 'shots rendered'); [print('  ', i, '; '.join(o)) for i, o in R if o]
