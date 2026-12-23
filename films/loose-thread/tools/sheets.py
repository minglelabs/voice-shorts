"""python3 tools/sheets.py scene [frames]   Contact sheet of finished shots, from the real renders."""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out'); L = json.load(open(ROOT + '/shots.json')); sc = sys.argv[1]; F = int(sys.argv[2]) if len(sys.argv) > 2 else 2; ids = sc.split(',') if ',' in sc or any(s['id'] == sc for s in L) else [s['id'] for s in L if s['scene'] == sc]; T = f'{ROOT}/lab/sh_{ids[0]}'; os.makedirs(T, exist_ok=True); [os.remove(f'{T}/{f}') for f in os.listdir(T)]
D = {s['id']: s for s in L}; jobs = [(i * F + k, x, (D[x]['f1'] - D[x]['f0']) / 24 * (k + .5) / F) for i, x in enumerate(ids) for k in range(F) if os.path.exists(f'{ROOT}/shots/{x}.mp4')]
def one(j): n, x, t = j; subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-threads', '1', '-ss', f'{t:.3f}', '-i', f'{ROOT}/shots/{x}.mp4', '-frames:v', '1', '-vf', f"scale=384:-2,drawtext=text='{x}':x=6:y=5:fontsize=15:fontcolor=yellow:box=1:boxcolor=black@0.5", f'{T}/{n:04d}.png'])
with ThreadPoolExecutor(4) as ex: list(ex.map(one, jobs))
c = 5; r = -(-len(jobs) // c); [os.rename(f'{T}/{f}', f'{T}/s{i:04d}.png') for i, f in enumerate(sorted(os.listdir(T)))]; o = f'{ROOT}/lab/sheet_{ids[0]}.jpg'; subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '1', '-i', f'{T}/s%04d.png', '-vf', f'tile={c}x{r}', '-frames:v', '1', '-q:v', '3', o]); print(o, len(jobs), 'frames')
