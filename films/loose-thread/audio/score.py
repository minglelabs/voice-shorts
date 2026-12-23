"""The original score of LOOSE THREAD, written for this film and played by the instruments in dsp.py.
Everything runs on the loom's clock: 144 beats a minute. Ravel and Joon live in fours; the Tailor waltzes in threes.
The four-note motif (A E D Bb) is plucked in the overture and only finds its last note, F#, in the final shot."""
import functools
import sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dsp  # noqa: E402
from dsp import *  # noqa: E402,F403
import sfx  # noqa: E402

B = 60 / 144; N_ = dict(C=0, Cs=1, Db=1, D=2, Eb=3, E=4, F=5, Fs=6, G=7, Ab=8, A=9, Bb=10, B=11)


def hz(n):
    """'A3' -> 220.0"""
    if not isinstance(n, str): return float(n)
    return 440 * 2 ** ((N_[n[:-1]] + 12 * (int(n[-1]) + 1) - 69) / 12)


def env(n, a, r, d): t = np.arange(n) / SR; return np.minimum(1, t / a) * np.minimum(1, np.maximum(0, d - t) / r)


# ---- instruments (all return stereo) ------------------------------------
@functools.lru_cache(4000)
def bow(f, d, br, a=.09, r=.30, v=.0035):
    n = int((d + .02) * SR); t = np.arange(n) / SR; L = np.zeros(n); Rr = np.zeros(n); g = np.random.default_rng(int(f * 97) % 9999)
    for i, det in enumerate((-7, -3, 2, 6, 10)):
        vib = 1 + v * np.sin(2 * np.pi * (5.1 + .23 * i) * t + g.uniform(0, 6)) * np.minimum(1, t / .5); y = saw(f * 2 ** (det / 1200) * vib, ph=g.uniform()); p = .5 + .42 * np.sin(i * 2.4); L += y * (1 - p); Rr += y * p
    nz = g.standard_normal(n) * .03; o = np.stack([L + nz, Rr + nz * .9]); c = min(9000, f * (2.2 + 9 * br) + 500 * br); return lp(hp(o, max(35, f * .7), 1), c, 2) * env(n, a, r, d) * .24


@functools.lru_cache(400)
def choir(f, d, a=.5, r=.8):
    n = int((d + .02) * SR); t = np.arange(n) / SR; o = np.zeros((2, n)); g = np.random.default_rng(int(f * 31) % 9999)
    for i in range(6):
        y = saw(f * 2 ** (g.uniform(-11, 11) / 1200) * (1 + .006 * np.sin(2 * np.pi * g.uniform(4.6, 5.8) * t + g.uniform(0, 6))), ph=g.uniform()); y = sum(bp(y, c - w, c + w, 1) * k for c, w, k in ((640, 120, 1.3), (1080, 150, .8), (2650, 260, .35), (3300, 300, .2))) + bp(g.standard_normal(n), 1500, 6000) * .02; p = g.uniform(.1, .9); o[0] += y * (1 - p); o[1] += y * p
    return o * env(n, a, r, d) * .45


@functools.lru_cache(4000)
def ks(f, d, br, dec=.9965):
    dsp.seed(int(f * 13 + br * 100) % 99999); y = pluck(f, d, br, dec); return wide(y * .8, .009, .22)


@functools.lru_cache(2000)
def harp(f, d):
    """the Tailor's spinet: two strings and a quill"""
    dsp.seed(int(f * 7)); y = pluck(f, d, .95, .992, .09) + .6 * pluck(f * 2.003, d, .95, .988, .09); q = bp(noise(.02), 2000, 9000) * ex(.02, .003); put(y, q, 0, .5); return wide(y * .45, .006, .15)


@functools.lru_cache(800)
def bell(f, d=2.4):
    dsp.seed(int(f)); y = modal(d, [f, f * 2.76, f * 5.4, f * 8.93], [d * .42, d * .20, d * .10, .05], [1, .32, .14, .06], .002); return wide(y * .55, .013, .3)


@functools.lru_cache(800)
def bassn(f, d, br=.5):
    n = int((d + .03) * SR); t = np.arange(n) / SR; y = lp(saw(f, n / SR)[:n] + .6 * saw(f * 1.004, n / SR)[:n], 180 + 1500 * br, 2) * (.4 + .6 * np.exp(-t * 7)) + np.sin(2 * np.pi * f * t) * .9; y = sat(y * .9, 1.8) * env(n, .004, .03, d); return np.stack([y, y]) * .55


@functools.lru_cache(400)
def brass(f, d, br=.7, a=.05):
    n = int((d + .05) * SR); t = np.arange(n) / SR; o = np.zeros((2, n)); g = np.random.default_rng(int(f * 3))
    for i, det in enumerate((-9, -4, 3, 8)): y = saw(f * 2 ** (det / 1200), n / SR + .01, g.uniform())[:n]; p = (.2, .8, .4, .6)[i]; o[0] += y * (1 - p); o[1] += y * p
    lo = lp(o, 420, 2); hi = lp(o, 700 + 2900 * br, 2); k = np.minimum(1, t / .12) * np.exp(-t * 1.1 / max(.4, d)); return sat((lo * (1 - k) + hi * k) * .5, 2.0) * env(n, a, .25, d) * .6


@functools.lru_cache(200)
def drum(kind, v=0):
    dsp.seed(500 + v * 17 + len(kind) * 101)
    if kind == 'kick': y = sat(drop(160, 46, .5, .028) * ex(.5, .13) * 1.5 + bp(noise(.5), 1500, 6000) * ex(.5, .003) * .5, 1.8)
    elif kind == 'taiko': y = drop(120 + v * 7, 58 + v * 3, 1.2, .05) * ex(1.2, .26) * 1.3 + bp(noise(1.2), 250, 1700) * ex(1.2, .030) * .8
    elif kind == 'low': y = drop(80, 34, 2.2, .07) * ex(2.2, .55) * 1.5 + lp(noise(2.2), 420) * ex(2.2, .09) * .8
    elif kind == 'snare': y = drop(260, 175, .4, .02) * ex(.4, .055) * .8 + bp(noise(.4), 1300, 8500) * ex(.4, .075) * 1.1
    elif kind == 'rim': y = modal(.12, [810, 1420, 2280], [.018, .012, .008]) + bp(noise(.12), 1800, 6000) * ex(.12, .005) * .6
    elif kind == 'hat': y = hp(noise(.12), 7000) * ex(.12, .018 + .008 * v)
    elif kind == 'shk': y = bp(noise(.10), 3500, 9500) * np.hanning(int(.10 * SR)) * .8
    elif kind == 'spool': y = modal(.14, np.array([520, 1110, 1790]) * (1 + .12 * v), [.022, .015, .010]) + bp(noise(.14), 900, 4200) * ex(.14, .007) * .7
    elif kind == 'beater': y = sfx.beat()
    elif kind == 'crash': y = hp(noise(3.0), 3200) * ex(3.0, .75, .002) * .7 + modal(3.0, [3120, 4470, 5630, 7310, 8890], .7, .10)
    elif kind == 'tick': y = modal(.06, [2300, 3900], .006) + hp(noise(.06), 4000) * ex(.06, .003)
    y = norm(y); w = {'hat': (.35, .5), 'shk': (.6, .35), 'rim': (.4, .6), 'spool': (.65, .38), 'tick': (.35, .6)}.get(kind, (.5, .5)); return np.stack([y * w[0], y * w[1]]) * 1.4


class Score:
    BUS = ('str', 'plk', 'bass', 'drm', 'vox')

    def __init__(s, dur, t0=0.): s.dur = dur; s.t0 = t0; s.b = {k: np.zeros((2, int((dur - t0) * SR)), np.float32) for k in s.BUS}
    def add(s, bus, y, t, g=1.): put(s.b[bus], y.astype(np.float32), t - s.t0, g)
    def strings(s, t, d, notes, g=.5, br=.35, a=.09, r=.3):
        for n in notes.split(): s.add('str', bow(round(hz(n), 3), round(d, 3), br, a, r), t, g)
    def choir(s, t, d, notes, g=.4, a=.5, r=.8):
        for n in notes.split(): s.add('vox', choir(round(hz(n), 3), round(d, 3), a, r), t, g)
    def plk(s, t, n, g=.5, d=1.8, br=.5): s.add('plk', ks(round(hz(n), 3), d, br), t, g)
    def harp(s, t, n, g=.5, d=1.1): s.add('plk', harp(round(hz(n), 3), d), t, g)
    def bell(s, t, n, g=.3, d=2.4): s.add('plk', bell(round(hz(n), 3), d), t, g)
    def bass(s, t, d, n, g=.6, br=.5): s.add('bass', bassn(round(hz(n), 3), round(d, 3), br), t, g)
    def brass(s, t, d, notes, g=.4, br=.7, a=.05):
        for n in notes.split(): s.add('str', brass(round(hz(n), 3), round(d, 3), br, a), t, g)
    def dr(s, t, k, g=.6, v=0): s.add('drm', drum(k, v), t, g)
    def pat(s, t0, t1, step, pats, g=1., swing=0.):
        """pats: {'kick': 'x...x...', ...}; x loud, o soft"""
        i = 0; t = t0
        while t < t1 - .01:
            for k, p in pats.items():
                c = p[i % len(p)]
                if c != '.': s.dr(t + (swing * step if i % 2 else 0), k, g * (1 if c == 'x' else .5), i % 4 if k in ('spool', 'taiko') else i % 2)
            i += 1; t = t0 + i * step
    def ost(s, t0, t1, step, notes, g=.3, br=.45, kind='bow', accent=4, g1=None):
        """repeating figure; g1 = gain at the end for a crescendo"""
        ns = notes.split(); i = 0; t = t0
        while t < t1 - .01:
            n = ns[i % len(ns)]; k = g if g1 is None else g + (g1 - g) * (t - t0) / (t1 - t0); k *= 1.25 if i % accent == 0 else .85
            if n != '-': (s.strings(t, step * .92, n, k, br, .008, .05) if kind == 'bow' else s.harp(t, n, k, .7) if kind == 'harp' else s.plk(t, n, k, .8, br))
            i += 1; t = t0 + i * step
    def rise(s, t0, t1, g=.4, f0=220., f1=880.):
        d = t1 - t0; n = int(d * SR); x = np.linspace(0, 1, n); y = sum(saw(f0 * m * (f1 / f0) ** (x ** 1.5)) for m in (1, 1.007, 1.5)); y = lp(y, 3200) * x ** 2.2 * .3 + shaped(d, lambda u: 400 + 5000 * u ** 2, 1.4, lambda u: u ** 2.5)[:n] * .8; s.add('str', wide(fade(y, .01, .01), .015, .5), t0, g)
