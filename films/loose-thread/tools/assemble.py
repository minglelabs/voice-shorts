"""python3 tools/assemble.py [--draft | --phone]   Joins the shots, letterboxes to 1920x1080, burns the subtitles, adds the mix.
Writes out/loose-thread.mp4 (master), out/loose-thread-web.mp4 (lighter) and out/loose-thread.srt."""
import json, os, subprocess, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); OUT = ROOT + '/out'
if '--phone' in sys.argv:  # under 30 MB for phones and chat apps, made from the finished master in two passes
    for n, more in ((1, ['-an', '-f', 'null', os.devnull]), (2, ['-c:a', 'aac', '-b:a', '96k', '-af', 'alimiter=limit=.6:level=false:attack=3:release=60', '-movflags', '+faststart', '-metadata', 'title=LOOSE THREAD', OUT + '/loose-thread-phone.mp4'])):
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', OUT + '/loose-thread.mp4', '-vf', 'scale=960:540:flags=lanczos', '-c:v', 'libx264', '-preset', 'slower', '-b:v', '470k', '-maxrate', '1800k', '-bufsize', '3600k', '-pass', str(n), '-passlogfile', OUT + '/phone', *more], check=True)
    sys.exit()
L = json.load(open(OUT + '/shots.json')); J = json.load(open(OUT + '/cues.json')); draft = '--draft' in sys.argv
for s, q in zip(L, J['shots']): assert s['id'] == q['id'] and abs(s['T0'] - q['T0']) < .002, ('sound and picture disagree at', s['id'])
open(OUT + '/list.txt', 'w').writelines(f"file '{OUT}/shots/{s['id']}.mp4'\n" for s in L)
ts = lambda t, c='.': f"{int(t // 3600):0{1 if c == '.' else 2}d}:{int(t // 60 % 60):02d}:" + (f"{t % 60:05.2f}" if c == '.' else f"{t % 60:06.3f}".replace('.', ','))
V = sorted(J['vo'], key=lambda v: v['T']); rows = []
for i, v in enumerate(V):
    a = v['T'] - .04; b = max(v['T'] + v['dur'] + .30, a + 1.1); b = min(b, V[i + 1]['T'] - .06) if i + 1 < len(V) else b; rows.append((a, b, v))
HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Line,Avenir Next,42,&H00F4F1EC,&H00F4F1EC,&H00000000,&H00000000,0,0,0,0,100,100,0.3,0,1,1.6,0,2,120,120,46,1
Style: Wire,Avenir Next,42,&H00E3D9CC,&H00E3D9CC,&H00000000,&H00000000,0,-1,0,0,100,100,0.3,0,1,1.6,0,2,120,120,46,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
with open(OUT + '/subs.ass', 'w') as f: f.write(HEAD); f.writelines(f"Dialogue: 0,{ts(a)},{ts(b)},{'Wire' if v['who'] == 'heddle' else 'Line'},,0,0,0,,{{\\fad(60,90)}}{v['text']}\n" for a, b, v in rows)
with open(OUT + '/loose-thread.srt', 'w') as f: f.writelines(f"{i + 1}\n{ts(a, ',')} --> {ts(b, ',')}\n{v['text']}\n\n" for i, (a, b, v) in enumerate(rows))
if '--subs' in sys.argv: sys.exit(print(len(rows), 'subtitles'))
miss = [s['id'] for s in L if not os.path.exists(f"{OUT}/shots/{s['id']}.mp4")]
if miss: sys.exit(f'missing {len(miss)} shots: ' + ' '.join(miss[:20]))
pic = f"pad=1920:1080:0:138:black,ass={OUT}/subs.ass,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709"; col = ['-profile:v', 'high', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-r', '24', '-c:a', 'aac']; end = ['-movflags', '+faststart', '-shortest', '-metadata', 'title=LOOSE THREAD']
def x264(pre, crf, rate): return ['-c:v', 'libx264', '-preset', pre, '-crf', str(crf), '-maxrate', f'{rate}M', '-bufsize', f'{rate * 2}M', *col]
src = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', OUT + '/list.txt', '-i', OUT + '/audio/mix.wav']
if draft: cmd = [*src, '-vf', pic + ',scale=960:540,format=yuv420p', '-map', '0:v', '-map', '1:a', *x264('veryfast', 24, 6), '-b:a', '192k', *end, OUT + '/draft.mp4']
else: cmd = [*src, '-filter_complex', f'[0:v]{pic},format=yuv420p,split[a][b]', '-map', '[a]', '-map', '1:a', *x264('medium', 19, 26), '-b:a', '320k', *end, OUT + '/loose-thread.mp4', '-map', '[b]', '-map', '1:a', *x264('medium', 24, 7), '-b:a', '320k', *end, OUT + '/loose-thread-web.mp4']
r = subprocess.run(cmd); sys.exit(r.returncode)
