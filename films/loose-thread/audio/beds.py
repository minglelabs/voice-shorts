"""Places: rain, rails, rooms, a bar band, and the people in them. All in film time, so cuts never make them jump."""
import glob, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy import signal
from scipy.io import wavfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dsp  # noqa: E402
from dsp import *  # noqa: E402,F403
import sfx  # noqa: E402
from score import Score, hz  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__)); VO = os.path.join(HERE, '..', 'out', 'voice')
TALK = {'Karen': 'So I told her, if you want the blue one, take the blue one, I am not going back to that shop again.', 'Rishi': 'No, the meeting moved to Thursday. I know. I know. Nobody told me either.', 'Moira': 'He said he would be ten minutes, and that was an hour ago, so I ordered without him.', 'Tessa': 'It is a lovely flat, but the stairs, honestly, five floors with the shopping.', 'Daniel': 'We could walk from here, it is not far, just past the bakery and over the bridge.',
        'Samantha': 'She laughed so hard she had to sit down. Right there on the pavement. I have never seen anything like it.', 'Reed (English (UK))': 'Same again, please, and one of those little bowls of olives if you have any left.', 'Rocko (English (US))': 'I am telling you, the second half was better. They just ran out of time.', 'Shelley (English (UK))': 'Did you remember the tickets? Tell me you remembered the tickets.', 'Eddy (English (US))': 'My brother fixed it with tape. It has been three years. It still works.', 'Grandpa (English (UK))': 'In my day it was a dance hall. Every Friday. You could not move in here.', 'Flo (English (US))': 'Okay, one more, and then I really have to go. Really. I mean it this time.'}
SHOUT = {'omg': ('Moira', 'Oh my God!'), 'thebaby': ('Tessa', 'The baby!'), 'stop': ('Rocko (English (US))', 'Stop the train!'), 'hey': ('Daniel', 'Hey! Hey!'), 'what': ('Rishi', 'What is he doing?'), 'out': ('Rocko (English (UK))', 'Get out of there!'), 'hurry': ('Shelley (English (UK))', 'Hurry!'), 'come': ('Karen', 'Come on! Come on!'), 'yeah': ('Rocko (English (US))', 'Yeah!'), 'did': ('Tessa', 'He did it!'), 'well': ('Daniel', 'Well done, lad!'), 'bravo': ('Rishi', 'Bravo!'), 'thank': ('Moira', 'Oh, thank God.'), 'run': ('Karen', 'Run!'), 'down': ('Daniel', 'Get down!'), 'move': ('Rocko (English (US))', 'Move! Move!'), 'bar': ('Tessa', 'Behind the bar!'),
         'pa': ('Samantha', 'Twill Street. This is Twill Street. Please stand behind the yellow line.')}
CALLS = [('pa', 28.2, .30, 0), ('omg', 38.2, .5, -.6), ('thebaby', 38.9, .5, .7), ('stop', 44.0, .5, .5), ('what', 50.3, .5, -.5), ('hey', 49.4, .5, .6), ('out', 54.0, .5, .5), ('hurry', 55.4, .5, -.7), ('come', 57.1, .5, .3), ('out', 58.0, .45, -.4), ('thank', 70.0, .4, .5), ('yeah', 75.4, .5, .6), ('did', 76.1, .5, -.5), ('well', 77.0, .45, .2), ('bravo', 78.6, .45, -.7), ('yeah', 80.0, .35, -.3), ('omg', 151.7, .45, .5), ('run', 152.3, .55, -.6), ('down', 153.3, .5, .6), ('move', 154.4, .5, -.2), ('bar', 155.5, .45, .4), ('run', 156.6, .4, .7)]


def _say(a):
    f, v, text, rate = a; p = os.path.join(VO, f + '.wav')
    if not os.path.exists(p): subprocess.run(['say', '-v', v, '-r', str(rate), '-o', p, '--file-format=WAVE', '--data-format=LEI16@48000', text], check=True)


def voices():
    os.makedirs(VO, exist_ok=True); jobs = [(f'walla_{i}', v, t, 170 + i * 5) for i, (v, t) in enumerate(TALK.items())] + [('x_' + k, v, t, 168 if k == 'pa' else 205) for k, (v, t) in SHOUT.items()]
    with ThreadPoolExecutor(6) as ex: list(ex.map(_say, jobs))


def rd(p): _, x = wavfile.read(p); return x.astype(float) / 32768


def walla(d, n=14, lo=250, hi=2600, sd=3):
    g = np.random.default_rng(sd); cl = [rd(p) for p in sorted(glob.glob(VO + '/walla_*.wav'))]; y = np.zeros((2, int(d * SR)))
    for i in range(n):
        t = -g.uniform(0, 5); p = g.uniform(-1, 1); k = g.uniform(.4, 1)
        while t < d: c = rs(cl[g.integers(len(cl))], g.uniform(.9, 1.12)); put(y, pan(c, p), t, k); t += len(c) / SR + g.uniform(.2, 2.5)
    y = np.stack([bp(q, lo, hi, 1) for q in y]); return conv(y, ir(1.1, 250, 4000)) * .8 + y * .35


def smooth(d, sd, k=.5): g = np.random.default_rng(sd); n = max(4, int(d * k) + 4); return lambda x: float(np.interp(x * (n - 1), np.arange(n), g.uniform(0, 1, n)))


def amb(kind, d, sd=1):
    dsp.seed(sd * 31 + len(kind)); n = int(d * SR); t = T(d)[:n]
    if kind == 'amb_station': h = sum(np.sin(2 * np.pi * 50 * k * t + k) / k ** 1.1 for k in (1, 2, 3, 4, 6, 8)) * .05; a = shaped(d, 420, 2.6)[:n] * .16; y = np.stack([h + a, h + shaped(d, 520, 2.6)[:n] * .16]); return y + walla(d, 8, 300, 1900, sd) * .10
    if kind == 'amb_bar':
        y = walla(d, 18, 220, 3000, sd) * .42; g = np.random.default_rng(sd)
        for _ in range(int(d * .9)): put(y, pan(modal(.5, np.array([2350, 3900, 5600]) * g.uniform(.8, 1.3), [.10, .06, .03]), g.uniform(-1, 1)), g.uniform(0, d), g.uniform(.02, .07))
        return y + np.stack([shaped(d, 260, 2.2)[:n], shaped(d, 300, 2.2)[:n]]) * .12
    if kind == 'amb_rain':
        o = []
        for c in range(2):
            y = shaped(d, 4200, 2.4)[:n] * .34 + shaped(d, 700, 2.2)[:n] * .16
            for f in np.exp(dsp.R.uniform(np.log(700), np.log(7000), 34)): im = (dsp.R.random(n) < 1.1e4 / f / SR) * dsp.R.uniform(.2, 1, n); y += signal.oaconvolve(im, bp(noise(.03), f * .7, f * 1.45) * ex(.03, .0035) * (1500 / f) ** .3)[:n] * .5  # many sizes of drop, so the rain never sings
            o.append(y)
        return np.stack(o)
    if kind == 'amb_wind': f1, f2 = smooth(d, sd + 1, .8), smooth(d, sd + 2, .8); return np.stack([shaped(d, lambda x: 220 + 620 * f(x), 1.5, lambda x: .35 + .65 * f(x))[:n] for f in (f1, f2)]) * 1.0
    if kind == 'amb_train': y = sfx.rumble(d, 1.75)[:n] * .12; w = amb('amb_wind', d, sd + 7); return np.stack([y, np.roll(y, 300)]) + w * .9
    if kind == 'amb_night':
        y = np.stack([shaped(d, 160, 2.2)[:n], shaped(d, 175, 2.2)[:n]]) * .30 + np.sin(2 * np.pi * 60 * t) * .012 + np.sin(2 * np.pi * 120 * t) * .008; g = np.random.default_rng(sd)
        for _ in range(int(d * .35)): put(y, pan(modal(.4, [g.uniform(900, 1700)], .03), g.uniform(-1, 1)), g.uniform(0, d), .05)
        return conv(y, ir(2.6, 150, 5000)) * .6 + y * .6
    if kind == 'amb_void': f = smooth(d, sd, .6); return np.stack([sum(np.sin(2 * np.pi * h * (1 + c * .0016) * t + h) * (.5 + .5 * np.sin(2 * np.pi * (.07 + h * 2e-4) * t + c)) for h in (73.4, 110, 146.8, 220.3, 440.6)) * .035 + shaped(d, lambda x: 900 + 900 * f(x), 1.2)[:n] * .05 for c in (0, 1)])
    if kind == 'amb_loom': return np.stack([shaped(d, 130, 1.8)[:n], shaped(d, 145, 1.8)[:n]]) * .34 + np.sin(2 * np.pi * 36.7 * t) * .05
    if kind == 'rail_sing': x = np.linspace(0, 1, n); return np.stack([sum(np.sin(2 * np.pi * f * (1 + .001 * c) * t + 3 * np.sin(2 * np.pi * r * t)) * (.4 + .6 * np.abs(np.sin(2 * np.pi * r * .7 * t + c))) for f, r in ((1870, 3.1), (2790, 4.7), (4130, 6.1), (5570, 5.3))) * .05 * x ** 1.3 for c in (0, 1)])


def band(d):
    """The trio at the Bobbin: plucked bass, brushes, vibes. An easy swing in F, made up for this room."""
    s = Score(d + .1); g = np.random.default_rng(11); q = 60 / 108; sw = lambda k: (k // 2) * q + (k % 2) * q * .64
    ch = [('D2', 'F4 A4 C5 E5'), ('G2', 'F4 B4 D5 A4'), ('C2', 'E4 G4 B4 D5'), ('A2', 'G4 Cs5 E5 Bb4'), ('F2', 'A4 C5 E5 G4'), ('Bb1', 'Ab4 D5 F5 C5'), ('E2', 'G4 Bb4 D5 F4'), ('A1', 'G4 Cs5 F5 Bb4')]; bar = 0
    while bar * 4 * q < d:
        r, up = ch[bar % 8]; t0 = bar * 4 * q; nx = ch[(bar + 1) % 8][0]; up = up.split(); walk = [hz(r), hz(r) * 1.4983, hz(r) * (1.1892 if bar % 2 else 1.2599) * 1.0, hz(nx) * (1.0595 if bar % 3 else .9439)]
        for i, f in enumerate(walk): s.plk(t0 + i * q + g.uniform(-.008, .008), f * (2 if f < 60 else 1), .62, 1.1, .16)
        for k in range(8):
            if k % 2 == 0 or k % 4 == 3: s.dr(t0 + sw(k), 'hat', .13 if k % 4 == 2 else .09, 1)
            if k in (2, 6): put(s.b['drm'], pan(shaped(.30, 3600, 2.0, lambda x: np.sin(np.pi * x)), .2).astype(np.float32), t0 + sw(k) - .05, .10)
        for k in (g.choice([1, 3]), 6): [s.bell(t0 + sw(int(k)), n, .10, 1.8) for n in up[:3]]
        if bar % 4 != 3:
            for k in sorted(g.choice(8, int(g.integers(3, 6)), False)): s.bell(t0 + sw(int(k)), hz(up[g.integers(4)]) * (2 if g.random() < .6 else 1), g.uniform(.12, .2), 1.6)
        bar += 1
    y = sum(v for v in s.b.values()).astype(float); return conv(y, ir(.7, 200, 6000)) * .35 + y


def crowd(kind, d, sd=5):
    dsp.seed(sd * 7 + len(kind)); n = d + .02; y = np.zeros((2, int(n * SR)))
    if kind == 'applause': return norm(sfx.crowd_claps(n, 46)) * .9 * np.minimum(1, T(n) / 1.4 + .25)
    if kind == 'applause_far': return np.stack([lp(q, 1700) for q in norm(sfx.crowd_claps(n, 30, 3.0))]) * .5
    if kind == 'gasp_crowd':
        for _ in range(16): put(y, pan(sfx.whoo(u(.35, .7), 900, u(1500, 2800), 1.2, .6), u(-1, 1)), u(0, .25), u(.2, .7)); q = int(u(.3, .5) * SR); x = np.linspace(0, 1, q); put(y, pan(sfx.voice(u(260, 520) * (1 + .3 * x), ((800, 180, 1), (1300, 200, .6), (2800, 300, .2)), q, .3) * np.sin(np.pi * x), u(-1, 1)), u(.05, .35), u(.1, .35))
        return norm(y)
    if kind == 'screams':
        for _ in range(int(7 * d) + 4): k = u(.45, 1.2); q = int(k * SR); x = np.linspace(0, 1, q); f = u(420, 880) * (1 + .28 * np.sin(np.pi * x ** .6) - .16 * x) * (1 + .014 * np.sin(2 * np.pi * u(6, 9) * x * k)); put(y, pan(sat(sfx.voice(f, ((1000, 230, 1.2), (1550, 240, .9), (3100, 420, .8)), q, .15) * 3, 2) * np.minimum(1, x * 14) * (1 - x) ** .6, u(-1, 1)), u(-.2, max(.01, d - .3)), u(.12, .4))
        return norm(y) * .8


if __name__ == '__main__': voices(); print(len(glob.glob(VO + '/walla_*.wav')), 'walla,', len(glob.glob(VO + '/x_*.wav')), 'calls')
