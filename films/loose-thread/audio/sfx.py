"""Every sound effect, synthesised. fn(dur) -> mono float array; GAIN holds the level of each kind in dB."""
import numpy as np
from dsp import *
import dsp

SC = [293.66, 349.23, 440.0, 523.25, 587.33, 698.46]  # D minor-ish, shared with the score
MOTIF = [220.0, 329.63, 293.66, 233.08]; HOME = 369.99
K, GAIN = {}, {}


def fx(db, *names):
    def w(f):
        for n in names or (f.__name__,): K[n] = f; GAIN[n] = db
        return f
    return w


def pings(d, n, lo, hi, spread, t0=.004, t1=.12, a=1.):
    y = np.zeros(int(d * SR))
    for _ in range(n): f = np.exp(u(np.log(lo), np.log(hi))); q = modal(min(d, .4), [f, f * u(1.4, 1.7), f * u(2.1, 2.9)], u(t0, t1), [1, .5, .25]) * u(.2, 1) * a; put(y, q, min(R_exp(spread), d - .01))
    return y


def R_exp(m): return float(dsp.R.exponential(m))
def ticks(d, n, lo, hi, tau=.006): y = np.zeros(int(d * SR)); [put(y, bp(noise(.03), lo, hi) * ex(.03, u(.3, 1) * tau) * u(.2, 1), u(0, d * .95)) for _ in range(n)]; return y


# ---- guns ---------------------------------------------------------------
@fx(-7)
def shot(d=0):
    f = SC[int(u(0, 6))] * 2; y = hp(noise(.9), 900) * ex(.9, .011) * 1.0 + bp(noise(.9), 260, 2600) * ex(.9, .040) * 1.1 + drop(230, 52, .9, .030) * ex(.9, .085) * 1.5 + lp(noise(.9), 1500) * ex(.9, .20) * .30
    put(y, modal(.12, [2100, 3350, 5200], .012), .034, .16); put(y, pluck(f, .6, .8, .990), .012, .11); return norm(sat(y * .9, 2.2))


@fx(-12)
def smg(d=0): y = hp(noise(.35), 1100) * ex(.35, .006) + bp(noise(.35), 320, 3000) * ex(.35, .024) * 1.1 + drop(250, 78, .35, .018) * ex(.35, .045) * 1.2 + lp(noise(.35), 1300) * ex(.35, .10) * .18; put(y, modal(.06, [2900, 4100], .007), .028, .2); return norm(sat(y, 2.2))


@fx(-9)
def rotary(d=0): y = bp(noise(.4), 180, 2200) * ex(.4, .032) * 1.2 + drop(170, 44, .4, .026) * ex(.4, .070) * 1.8 + hp(noise(.4), 1500) * ex(.4, .007) * .8; return norm(sat(y, 3.2))


@fx(-19)
def hit_glass(d=0): return norm(hp(noise(.5), 3000) * ex(.5, .007) * .8 + pings(.5, 9, 2300, 9500, .05))
@fx(-17)
def hit_wood(d=0): k = u(.8, 1.3); return norm(modal(.3, np.array([360, 590, 960, 1490, 2300]) * k, [.035, .028, .020, .014, .010], [1, .9, .7, .5, .3]) + bp(noise(.3), 500, 3800) * ex(.3, .014) * 1.4 + ticks(.3, 6, 1500, 6000) * .4)
@fx(-17)
def hit_stone(d=0): return norm(bp(noise(.4), 700, 5200) * ex(.4, .018) * 1.2 + drop(150, 70, .4, .02) * ex(.4, .035) + ticks(.4, 12, 1800, 7000) * .5)
@fx(-17)
def hit_metal(d=0): k = u(.75, 1.35); y = modal(.7, np.array([1180, 1870, 2790, 4060, 6150]) * k, [.16, .12, .09, .06, .04], [1, .8, .7, .5, .4]) * .6 + hp(noise(.7), 2500) * ex(.7, .005); return norm(y + (osc(np.linspace(u(2600, 3800), u(900, 1500), int(.7 * SR))) * ex(.7, .12, .02) * .35 if u(0, 1) < .45 else 0))
@fx(-15)
def hit_stuff(d=0): return norm(lp(noise(.3), 650) * ex(.3, .035) * 1.6 + drop(120, 60, .3, .02) * ex(.3, .05) + bp(noise(.3), 2000, 6000) * ex(.3, .010) * .25)
@fx(-9)
def hit_red(d=0): y = drop(130, 48, 1.2, .03) * ex(1.2, .09) * 1.4 + lp(noise(1.2), 900) * ex(1.2, .05); put(y, pluck(146.8, 1.1, .7, .993), .01, .7); return norm(y)
@fx(-25)
def casing(d=0): k = u(.85, 1.2); y = np.zeros(int(.6 * SR)); t = 0; [put(y, modal(.18, np.array([3900, 6100, 8800]) * k, [.05, .03, .02], [1, .6, .4]), t0, g) for t0, g in [(0, 1), (.13, .6), (.21, .35), (.26, .2)]]; return norm(y)
@fx(-15)
def gun_draw(d=0): y = shaped(.30, lambda x: 900 + 3200 * x, 1.4, lambda x: np.sin(np.pi * x)) * 1.5; y = np.pad(y, (0, int(.1 * SR))); put(y, modal(.1, [1900, 3100, 4700], .012), .26, .8); return norm(y)
@fx(-14)
def gun_cock(d=0): y = np.zeros(int(.4 * SR)); put(y, modal(.1, [1500, 2600, 4300], .014) + bp(noise(.1), 1500, 6000) * ex(.1, .006), .0); put(y, modal(.12, [1100, 2100, 3700], .018) + bp(noise(.12), 900, 5000) * ex(.12, .008), .12, 1.2); return norm(y)
@fx(-11)
def gun_cut(d=0): y = shaped(.5, lambda x: 5200 - 2600 * x, .8, lambda x: np.exp(-5 * x)); put(y, modal(.5, [830, 1430, 2210, 3320, 5010], [.2, .16, .12, .09, .06]), .02, .5); return norm(y)
@fx(-10)
def spinup(d=.6): n = int(max(.4, d + .2) * SR); f = 40 + 260 * np.linspace(0, 1, n) ** 1.6; return norm(lp(saw(f), 1800) * np.linspace(.2, 1, n) + bp(dsp.R.standard_normal(n), 800, 3000) * .15 * np.linspace(0, 1, n))
@fx(-12)
def spindown(d=.8): n = int(max(.5, d + .3) * SR); f = 300 * (1 - np.linspace(0, 1, n)) ** 1.4 + 25; return norm(lp(saw(f), 1500) * np.linspace(1, .05, n))
@fx(-4)
def explosion(d=0):
    y = drop(95, 27, 3.4, .22) * ex(3.4, .75, .003) * 1.6 + shaped(3.4, lambda x: 1500 * np.exp(-5 * x) + 110, 2.6, lambda x: np.exp(-5.5 * x)) * 5 + hp(noise(3.4), 1200) * ex(3.4, .03) * .9 + ticks(3.4, 90, 600, 5000, .01) * np.exp(-T(3.4) * 1.4) * .5; return norm(sat(y * .8, 2.4))


# ---- breakage -----------------------------------------------------------
@fx(-17)
def glass(d=0): return norm(hp(noise(1.0), 2400) * ex(1.0, .018) + pings(1.0, 42, 1900, 10500, .16, .01, .10) * .8)
@fx(-7)
def window(d=0): return norm(hp(noise(2.4), 1600) * ex(2.4, .06) * 1.1 + pings(2.4, 170, 1500, 11000, .34, .01, .14) * .7 + drop(140, 50, 2.4, .04) * ex(2.4, .11) * 1.4 + bp(noise(2.4), 300, 1500) * ex(2.4, .05))
@fx(-7)
def porcelain(d=0): return norm(bp(noise(2.2), 900, 7000) * ex(2.2, .03) * 1.2 + pings(2.2, 80, 900, 5200, .22, .01, .09) + drop(180, 80, 2.2, .03) * ex(2.2, .06))
@fx(-9, 'crash', 'crash_wood')
def crash(d=0): y = drop(120, 42, 1.4, .05) * ex(1.4, .14) * 1.3 + bp(noise(1.4), 200, 3200) * ex(1.4, .07) * 1.2; [put(y, hit_wood() * u(.2, .8), R_exp(.18)) for _ in range(12)]; return norm(sat(y, 1.6))
@fx(-13)
def crumble(d=0): return norm(shaped(1.3, lambda x: 900 - 500 * x, 2.2, lambda x: np.exp(-4 * x) * min(1, x * 30)) * 2 + ticks(1.3, 26, 1200, 5000) * np.exp(-T(1.3) * 2) * .3 + drop(100, 50, 1.3, .05) * ex(1.3, .10) * .5)
@fx(-10)
def burst_soft(d=0): return norm(lp(noise(1.6), 1100) * ex(1.6, .10, .002) * 1.6 + shaped(1.6, lambda x: 2600 - 1800 * x, 2, lambda x: np.exp(-4 * x)) + drop(120, 45, 1.6, .05) * ex(1.6, .16))


# ---- bodies -------------------------------------------------------------
@fx(-9)
def thud(d=0): return norm(drop(130, 43, .7, .035) * ex(.7, .11) * 1.4 + lp(noise(.7), 480) * ex(.7, .045) + bp(noise(.7), 900, 3000) * ex(.7, .010) * .3)
@fx(-11)
def land(d=0): return norm(drop(110, 46, .5, .03) * ex(.5, .08) * 1.3 + bp(noise(.5), 300, 2600) * ex(.5, .022) * .8 + shaped(.5, 1500, 1.6, lambda x: np.exp(-9 * x)) * .5)
@fx(-13)
def body(d=0): y = np.zeros(int(1.0 * SR)); [put(y, thud()[:int(.5 * SR)] * g, t) for t, g in [(0, 1), (.10 + u(0, .05), .55), (.24 + u(0, .08), .35)]]; return norm(y + shaped(1.0, 700, 2, lambda x: np.exp(-6 * x)) * .5)
@fx(-8)
def punch(d=0): return norm(sat(drop(190, 58, .4, .022) * ex(.4, .06) * 1.6 + bp(noise(.4), 500, 3500) * ex(.4, .012) * 1.3, 2.4))
@fx(-8)
def kick(d=0): return norm(sat(drop(160, 44, .5, .03) * ex(.5, .09) * 1.7 + bp(noise(.5), 350, 2600) * ex(.5, .018) * 1.1, 2.2))
@fx(-6, 'impact_big')
def impact_big(d=0): return norm(sat(drop(110, 26, 2.6, .10) * ex(2.6, .55, .002) * 1.8 + lp(noise(2.6), 900) * ex(2.6, .10) + hp(noise(2.6), 2000) * ex(2.6, .02) * .5, 2.2))
@fx(-17)
def step(d=0): return norm(drop(120, 60, .25, .02) * ex(.25, .035) + bp(noise(.25), 700, 3500) * ex(.25, .012) * .8)
@fx(-19)
def heel(d=0): k = u(.9, 1.12); return norm(modal(.18, np.array([420, 880, 1720]) * k, [.018, .014, .010]) + bp(noise(.18), 1200, 5200) * ex(.18, .006) + drop(140, 80, .18, .02) * ex(.18, .03))
@fx(-19)
def gravel(d=0): return norm(ticks(.30, 34, 900, 6500, .010) * np.exp(-T(.30) * 9) + drop(100, 60, .3, .02) * ex(.3, .04) * .5)
@fx(-7)
def boom_step(d=0): return norm(sat(drop(85, 29, 1.3, .06) * ex(1.3, .24, .002) * 1.6 + lp(noise(1.3), 320) * ex(1.3, .07) + bp(noise(1.3), 800, 2500) * ex(1.3, .012) * .3, 1.8))
@fx(-14)
def grab(d=0): return norm(drop(170, 70, .5, .02) * ex(.5, .05) + bp(noise(.5), 700, 4200) * ex(.5, .012) * 1.3 + shaped(.5, 1800, 1.8, lambda x: np.exp(-8 * x)))
@fx(-16)
def pat(d=0): y = np.zeros(int(.6 * SR)); [put(y, lp(noise(.12), 900) * ex(.12, .02) + drop(120, 70, .12, .02) * ex(.12, .03), t) for t in (0, .24)]; return norm(y)
@fx(-9)
def stab(d=0): y = shaped(.6, lambda x: 6200 - 4200 * x, 1, lambda x: np.exp(-7 * x)); put(y, punch(), .03, .8); put(y, modal(.5, [2300, 3700, 5900], [.18, .14, .09]), 0, .3); return norm(y)


# ---- air, cloth, thread -------------------------------------------------
def whoo(d, lo, hi, bw=1.2, p=.5): return norm(shaped(d, lambda x: lo + (hi - lo) * np.exp(-((x - p) / .26) ** 2), bw, lambda x: np.exp(-((x - p) / .20) ** 2)))
@fx(-13, 'tray_throw')
def tray_throw(d=0): return norm(put(whoo(.6, 300, 1900, 1.3), modal(.45, [610, 1290, 2070, 3300], [.2, .15, .1, .06]), .05, .25))
@fx(-17, 'swing', 'throw')
def swing(d=0): return whoo(.34, 350, u(1200, 2000))
@fx(-19)
def cloth_fast(d=0): return norm(whoo(.42, 500, u(1700, 2600), 1.8) + ticks(.42, 8, 900, 4000) * .2)
@fx(-23)
def cloth_soft(d=0): return norm(whoo(.8, 900, 1900, 2.0))
@fx(-12, 'whoosh')
def whoosh(d=0): return whoo(.75, 180, 1500, 1.6)
@fx(-9, 'whoosh_big')
def whoosh_big(d=0): return norm(whoo(1.5, 90, 1100, 2.0) + whoo(1.5, 1500, 5200, 1.2) * .3)
@fx(-10, 'whoosh_in', 'slow_in')
def whoosh_in(d=0): n = max(.9, min(1.6, d or 1.1)); return norm(shaped(n, lambda x: 160 + 3400 * x ** 2.2, 1.7, lambda x: x ** 2.4 * (1 if x < .97 else (1 - x) / .03)) + osc(np.linspace(45, 120, int(n * SR))) * np.linspace(0, 1, int(n * SR)) ** 3 * .5)
@fx(-17)
def slide(d=.6): n = max(.35, min(3, d + .15)); return norm(shaped(n, lambda x: 1500 - 700 * x, 2.0, lambda x: min(1, x * 12) * (1 - x) ** .7) + ticks(n, int(40 * n), 700, 3500) * .3 * np.linspace(1, 0, int(n * SR)))
@fx(-13)
def skid(d=0): n = 1.0; return norm(shaped(n, lambda x: 2100 - 900 * x, .5, lambda x: min(1, x * 20) * (1 - x)) + shaped(n, 900, 2, lambda x: (1 - x) ** 2))
@fx(-14)
def skitter(d=1.6): n = 1.8; y = np.zeros(int(n * SR)); [put(y, modal(.12, np.array([1900, 3100, 4700]) * u(.8, 1.2), .02) * (1 - i / 26) + bp(noise(.12), 2000, 7000) * ex(.12, .008) * .6, 1.55 * (i / 26) ** 1.5) for i in range(26)]; return norm(y + shaped(n, lambda x: 3800 - 1600 * x, 1, lambda x: (1 - x) ** 1.6) * .35)
@fx(-14)
def rip(d=0): n = .55; t = T(n); return norm(bp(noise(n), 900, 7500) * (.25 + .75 * (np.sin(2 * np.pi * np.cumsum(70 + 160 * t / n) / SR) > .2)) * np.exp(-((t / n - .4) / .33) ** 2))
@fx(-19)
def rip_soft(d=.8): n = max(.5, d); t = T(n); return norm(bp(noise(n), 700, 4500) * (np.sin(2 * np.pi * np.cumsum(18 + 30 * t / n) / SR) > .55) * np.sin(np.pi * t / n))
@fx(-17)
def snip(d=0): y = np.zeros(int(.6 * SR)); put(y, shaped(.16, lambda x: 3200 + 4200 * x, .7, lambda x: x ** 1.3) * 1.4, 0); put(y, modal(.45, np.array([2650, 4180, 6330, 8900]), [.11, .08, .05, .03], [1, .8, .6, .4]) + hp(noise(.45), 3000) * ex(.45, .004), .155); return norm(y)
@fx(-14)
def blades(d=0): n = 1.3; y = shaped(n, lambda x: 2600 + 3600 * min(1, x * 3), .5, lambda x: min(1, x * 9) * np.exp(-4 * x)); put(y, modal(1.1, [1830, 2960, 4410, 6620], [.45, .34, .24, .15], [1, .8, .6, .4]), .12, .45); return norm(y)
@fx(-11)
def slash(d=0): return norm(put(whoo(.46, 600, 3400, 1.2, .4), modal(.36, [2400, 3900, 6100], [.13, .1, .06]), .08, .30))
@fx(-5)
def slash_big(d=0): y = np.zeros(int(2.2 * SR)); put(y, whoo(.7, 250, 3800, 1.6, .45) * 1.1, 0); put(y, modal(1.8, [610, 1010, 1690, 2620, 4210, 6300], [.8, .65, .5, .38, .26, .16], [1, .8, .8, .7, .5, .3]), .28, .28); put(y, drop(120, 30, 1.6, .08) * ex(1.6, .30), .28, .9); return norm(sat(y, 1.5))
@fx(-14)
def needle(d=0): y = whoo(.22, 1800, 6500, .7, .3); y = np.pad(y, (0, int(.25 * SR))); put(y, modal(.3, [3300, 5250, 7900], [.05, .04, .02]) + hp(noise(.3), 2500) * ex(.3, .004), .10, .7); return norm(y)
@fx(-18)
def string_tick(d=0): f = SC[int(u(0, 6))] * 2; return norm(pluck(f, 1.3, .7, .994))
@fx(-9)
def twang(d=0): y = pluck(73.4, 2.2, .9, .9965) + .7 * pluck(146.8, 2.2, .9, .995) + .3 * pluck(149.2, 2.2, .8, .995); n = len(y); v = 1 + .012 * np.exp(-T(2.2) * 4); return norm(sat(np.interp(np.cumsum(v), np.arange(n), y, right=0) * 1.1, 1.6))
@fx(-15)
def thread_hum(d=1.): n = max(.5, d + .3); return norm(sum(osc(f * (1 + .002 * np.sin(2 * np.pi * u(3, 7) * T(n)))) if False else np.sin(2 * np.pi * f * T(n) + 2.2 * np.sin(2 * np.pi * u(4, 8) * T(n))) for f in (293.7, 440, 587.3, 880.9)) * np.sin(np.pi * np.linspace(0, 1, int(n * SR))) ** .6)
@fx(-15)
def tape(d=.3): n = .55; y = shaped(n, lambda x: 2600 + 2400 * x, .8, lambda x: x ** .5 * (1 if x < .8 else 0)); put(y, modal(.12, [2100, 3400, 5600], .015) + bp(noise(.12), 1500, 6000) * ex(.12, .006), .44, 1.2); return norm(y + ticks(n, 30, 2500, 7000, .003) * .5)
@fx(-10, 'zip')
def zip_(d=.6):
    n = max(.35, min(2.2, d)); y = np.zeros(int((n + .1) * SR)); t = 0
    while t < n: x = t / n; put(y, modal(.03, [1700 + 1900 * x, 3100 + 2700 * x], .005) + bp(noise(.03), 1500, 7000) * ex(.03, .003) * .7, t); t += 1 / (70 + 150 * x)
    return norm(y)
@fx(-12)
def zipline(d=1.): n = max(.6, d); m = int(n * SR); f = np.linspace(520, 1250, m); return norm(lp(saw(f), 4200) * .35 * (1 + .4 * np.sin(2 * np.pi * 37 * T(n))[:m]) + shaped(n, lambda x: 1400 + 2600 * x, .8) [:m] * 1.2) * np.minimum(1, np.linspace(0, 12, m)) * np.minimum(1, np.linspace(12, 0, m))
@fx(-11)
def weave_in(d=1.6): n = 2.2; y = np.zeros(int(n * SR)); [put(y, pluck(SC[i % 6] * (1 + i // 6), .9, .6, .992) * .5, 1.2 * (i / 26) ** .7) for i in range(26)]; return norm(y + shaped(n, lambda x: 400 + 3500 * x, 1.4, lambda x: np.sin(np.pi * x)) * .5)
@fx(-10, 'weave_out')
def weave_out(d=2.4): n = 3.4; y = np.zeros(int(n * SR)); [put(y, pluck(SC[(i * 5) % 6] * (1 + (i * 3) // 34), 1.4, .45, .995) * .5, 2.0 * (i / 34)) for i in range(34)]; return norm(y + shaped(n, lambda x: 700 + 4200 * x, 1.2, lambda x: np.sin(np.pi * x)) * .35)
@fx(-9)
def unravel(d=2.4): n = max(1.2, d) + .3; m = int(n * SR); t = T(n); f = 34 - 14 * t / n; y = bp(noise(n), 700, 5200)[:m] * (np.sin(2 * np.pi * np.cumsum(9 + 26 * (t / n) ** 1.4) / SR) > .1) * .8 + shaped(n, lambda x: 500 + 2600 * x, 1.6)[:m] * 1.2; [put(y, pluck(SC[5 - i % 6] * (2 if i < 20 else 1), .5, .5, .985) * .45, n * .9 * (i / 44) ** .75) for i in range(44)]; return fade(norm(y) * np.minimum(1, t * 6), .01, .25)
@fx(-13)
def unpick(d=4.6): n = d + .5; y = np.zeros(int(n * SR)); [put(y, pluck(SC[int(u(0, 6))] * [.5, 1, 2][int(u(0, 3))], 1.0, .5, .99) * u(.2, .7), n * .92 * (i / 60) ** 1.0) for i in range(60)]; return norm(y + ticks(n, 90, 1500, 5500) * .3)
@fx(-17)
def threads_fall(d=5.3): n = d + 1.5; y = np.zeros(int(n * SR)); [put(y, pluck(SC[int(u(0, 6))] * [1, 2, 4][int(u(0, 3))], 1.8, .35, .996) * u(.15, .7), 5.2 * (1 - (1 - i / 54) ** .55)) for i in range(54)]; return norm(y)
@fx(-16)
def thread_die(d=2.): n = max(1., d); t = T(n); return norm(sum(np.sin(2 * np.pi * f * t * (1 - .012 * t / n)) * a for f, a in ((293.7, 1), (440, .6), (587, .3))) * (1 - t / n) * (.7 + .3 * np.sin(2 * np.pi * 7 * t)))


# ---- machines -----------------------------------------------------------
@fx(-13)
def shed(d=0): y = np.zeros(int(.35 * SR)); [put(y, modal(.12, np.array([310, 540, 870]) * u(.9, 1.1), .022) + bp(noise(.12), 600, 3000) * ex(.12, .01), t) for t in (0, .055)]; return norm(y + whoo(.35, 300, 1200, 1.6, .3) * .5)
@fx(-13)
def shuttle(d=0): return norm(put(whoo(.26, 700, 3600, .9, .42), modal(.1, [700, 1150, 1900], .016), .14, .5))
@fx(-6)
def beat(d=0): return norm(sat(drop(140, 41, .8, .035) * ex(.8, .15, .001) * 1.7 + modal(.8, [210, 340, 590, 910], [.07, .05, .035, .02], [1, .7, .5, .4]) * .7 + bp(noise(.8), 500, 3800) * ex(.8, .012) * .8, 1.8))
@fx(-12)
def sew(d=1.2):
    n = max(.4, d); y = np.zeros(int((n + .1) * SR)); t = 0
    while t < n: put(y, modal(.07, np.array([520, 1240, 2380, 3900]) * u(.96, 1.05), [.016, .012, .008, .005]) + bp(noise(.07), 1500, 6000) * ex(.07, .004) * .8, t); put(y, drop(120, 60, .06, .01) * ex(.06, .015), t + .03, .8); t += 1 / 15
    return norm(y + lp(saw(75, n + .1), 900)[:len(y)] * .18)
@fx(-13)
def loom_run(d=1.3):
    n = max(.6, d); y = np.zeros(int((n + .4) * SR)); t = 0
    while t < n: put(y, modal(.08, np.array([430, 760, 1330]) * u(.95, 1.05), .014) + bp(noise(.08), 900, 4200) * ex(.08, .007) * .7, t); t += .052
    return norm(put(y, whoo(n, 500, 2600, 1.4), 0, .5))
@fx(-9)
def loom(d=1.4): n = max(.8, min(3, d)) + .8; m = int(n * SR); y = (lp(saw(36.7, n), 260) + lp(saw(55.06, n), 300) * .7)[:m] * np.sin(np.pi * np.linspace(0, 1, m)) ** .5; [put(y, beat() * .55, .1 + i * .4167) for i in range(int((n - .7) / .4167))]; return norm(sat(y, 1.5))
@fx(-14)
def zmotor(d=1): return norm(lp(saw(90, d), 1200))
@fx(-14, 'grind')
def grind(d=.3): n = max(.3, d) + .15; return norm(sat(shaped(n, lambda x: 380 + 200 * x, 2.0, lambda x: np.sin(np.pi * x) ** .5) * 3 * (1 + .7 * np.sin(2 * np.pi * 43 * T(n))), 2) + lp(noise(n), 160) * .8)
@fx(-6)
def slam(d=0): return norm(sat(drop(95, 31, 1.4, .05) * ex(1.4, .22, .001) * 1.8 + bp(noise(1.4), 200, 2600) * ex(1.4, .045) * 1.1 + ticks(1.4, 30, 600, 4000, .010) * np.exp(-T(1.4) * 5) * .6, 2.2))
@fx(-11)
def creak(d=0): n = 1.0; t = T(n); f = 46 + 40 * np.sin(np.pi * t / n) + 9 * np.sin(2 * np.pi * 3.1 * t); y = saw(f); y = sum(peak(y * 0 + y, c, 14, 0) * 0 + bp(y, c * .93, c * 1.07) * g for c, g in ((420, 1), (910, .8), (1730, .5), (2650, .3))); return norm(y * np.sin(np.pi * t / n) ** .7)
@fx(-10)
def groan(d=1.2): n = max(.8, d) + .3; t = T(n); f = 31 + 17 * np.sin(np.pi * t / n * 1.3) + 4 * np.sin(2 * np.pi * 1.7 * t); y = saw(f); y = sum(bp(y, c * .9, c * 1.1) * g for c, g in ((95, 1.5), (230, 1.2), (520, .8), (1150, .5), (2100, .25))); return norm(sat(y * 2, 1.6) * np.sin(np.pi * t / n) ** .5)
@fx(-16)
def lamp_buzz(d=2.): n = max(.5, d); t = T(n); return norm(sum(np.sin(2 * np.pi * 120 * k * t) / k ** .8 for k in (1, 2, 3, 5, 8, 13)) * (.75 + .25 * np.sign(np.sin(2 * np.pi * 5.3 * t + np.sin(t * 9) * 3)))) * .5
@fx(-9)
def lamp_off(d=0): return norm(modal(1.2, [140, 233, 377, 610], [.12, .09, .06, .04], [1.4, 1, .8, .5]) + bp(noise(1.2), 400, 2800) * ex(1.2, .012) + drop(100, 48, 1.2, .04) * ex(1.2, .14))
@fx(-14)
def neon_die(d=1.2): n = max(.6, d); t = T(n); g = (np.sin(2 * np.pi * 11 * t + 5 * np.sin(6 * t)) > -.2 + 1.2 * t / n); return norm(sat(sum(np.sin(2 * np.pi * 120 * k * t) / k for k in (1, 2, 3, 4, 6, 9, 14)) * 1.2, 2) * g + hp(noise(n), 4000) * (g[:] * .2))
@fx(-18)
def glass_rattle(d=1.2): n = max(.8, d); y = np.zeros(int(n * SR)); [put(y, modal(.1, np.array([2600, 4300, 6100]) * u(.85, 1.2), .018) * u(.2, .9), u(0, n * .92)) for _ in range(int(30 * n))]; return norm(y)


# ---- metal --------------------------------------------------------------
@fx(-6)
def gong(d=0): f = 118; r = [1, 1.52, 2.03, 2.74, 3.51, 4.37, 5.6, 7.2, 9.1]; y = modal(4.5, f * np.array(r), [2.4, 2.0, 1.7, 1.3, 1.0, .8, .6, .4, .3], [1, .9, .9, .8, .7, .6, .5, .35, .25], .004); return norm(y + bp(noise(4.5), 500, 5000) * ex(4.5, .03) * 1.2 + shaped(4.5, 2600, 2, lambda x: min(1, x * 14) * np.exp(-5 * x)) * 1.2)
@fx(-10)
def clang(d=0): k = u(.9, 1.15); return norm(modal(1.4, np.array([520, 1130, 1790, 2840, 4390, 6700]) * k, [.40, .33, .26, .18, .12, .07], [1, .9, .8, .7, .5, .3]) * .7 + hp(noise(1.4), 1800) * ex(1.4, .007))
@fx(-7)
def clang_big(d=0): return norm(modal(2.6, [233, 391, 688, 1120, 1870, 2960, 4700], [1.0, .85, .7, .5, .36, .24, .14], [1, 1, .9, .8, .6, .5, .3]) * .7 + drop(120, 50, 2.6, .04) * ex(2.6, .12) + hp(noise(2.6), 1500) * ex(2.6, .010))
@fx(-14)
def blades_strain(d=2.4): n = max(.6, d); t = T(n); return norm(sum(np.sin(2 * np.pi * f * t + 1.2 * np.sin(2 * np.pi * (11 + i * 2.3) * t)) * a for i, (f, a) in enumerate(((1830, 1), (2960, .7), (4410, .4)))) * (.5 + .5 * np.sin(2 * np.pi * 13 * t)) * np.sin(np.pi * t / n) ** .5) * .6
@fx(-17)
def coin(d=0): y = np.zeros(int(1.6 * SR)); t = 0; g = .16; [put(y, modal(.3, [4180, 6930, 9400], [.10, .07, .04]) * .9 ** i, sum(.16 * .84 ** j for j in range(i))) for i in range(16)]; return norm(y)
@fx(-13)
def brake_snap(d=0): return norm(modal(.4, [980, 1610, 2540, 4020], [.05, .04, .03, .02]) + bp(noise(.4), 1000, 5000) * ex(.4, .010))
@fx(-15)
def clack(d=0): return norm(modal(.3, [640, 1090, 1880], [.03, .02, .015]) + bp(noise(.3), 900, 4500) * ex(.3, .007))
@fx(-19)
def pin(d=0): return norm(modal(1.2, [3520, 5270, 7940], [.35, .22, .12], [1, .5, .3]))


# ---- trains -------------------------------------------------------------
@fx(-13, 'stroller_roll')
def stroller(d=1.):
    n = max(.5, d) + .1; y = lp(noise(n), 420) * np.linspace(.4, 1, int(n * SR)) * .7; t = 0; f = 5.
    while t < n: put(y, modal(.06, np.array([760, 1420, 2510]) * u(.9, 1.1), .010) * .6 + bp(noise(.06), 900, 3500) * ex(.06, .006) * .5, t); t += 1 / f; f = min(17, f * 1.10)
    sq = osc(1900 + 160 * np.sin(2 * np.pi * 4.3 * T(n))) * (np.sin(2 * np.pi * 4.3 * T(n)) > .4) * .12; return fade(norm(y + sq), .02, .05)


def rumble(n, sp=1.):
    y = lp(noise(n), 130) * 2.2 + bp(noise(n), 130, 700) * .5 + hp(noise(n), 2500) * .05; t = u(0, .2)
    while t < n: [put(y, drop(120, 55, .2, .02) * ex(.2, .035) + modal(.2, [390, 820, 1460], .018) * .35, t + o, g) for o, g in ((0, 1), (.10 / sp, .85))]; t += .62 / sp
    return y


@fx(-13)
def train_far(d=2.): n = d + .1; return norm(lp(rumble(n, .7), 420)) * .8
@fx(-8)
def train_in(d=2.): n = d + .1; return norm(rumble(n, 1.2) + bp(noise(n), 400, 2600) * .5)
@fx(-5)
def train_pass(d=2.): n = d + .15; return norm(sat(rumble(n, 1.7) + bp(noise(n), 300, 5200) * .9, 1.4))
@fx(-10)
def brakes(d=2.): n = d + .1; t = T(n); m = len(t); y = sum(a * np.sin(2 * np.pi * np.cumsum(f * (1 + .010 * np.sin(2 * np.pi * r * t + p))) / SR + p) for f, a, r, p in ((2310, 1, 5.1, 0), (2890, .8, 6.7, 1), (3650, .6, 4.3, 2), (4720, .5, 7.7, 3), (6100, .3, 9.1, 4))); return fade(norm(y * (.6 + .4 * lp(noise(n), 14)[:m] * 6) + bp(noise(n), 2000, 7000) * .9), .05, .1) * .8
@fx(-10)
def screech(d=1.4): n = d + .1; t = T(n); y = sum(a * np.sin(2 * np.pi * np.cumsum(f * (1 - .10 * t / n + .013 * np.sin(2 * np.pi * r * t))) / SR) for f, a, r in ((1740, 1, 6.1), (2620, .8, 7.7), (3890, .6, 5.3), (5300, .3, 8.9))); return fade(norm(y + bp(noise(n), 1200, 6000) * 1.1), .05, .12)
@fx(-9)
def horn(d=1.4): n = max(.6, d) + .1; m = int(n * SR); y = sum(lp(saw(f * (1 + .001 * i), n), 2600)[:m] for i, f in enumerate((277.2, 329.6, 415.3))); return fade(norm(peak(sat(y * .5, 1.8), 900, 2, .8)), .05, .10)
@fx(-9)
def pass_by(d=0): return whoo(.55, 120, 1500, 2.2, .45)


# ---- people -------------------------------------------------------------
def voice(f, fm, n, breath=.08): y = saw(f)[:n]; b = noise(n / SR + .01)[:n]; y = y * (1 - breath) + b * breath * 2; return sum(bp(y, c - w, c + w) * g for c, w, g in fm)


@fx(-13)
def baby(d=1.):
    n = d + .02; m = int(n * SR); y = np.zeros(m); t = -u(0, .5)
    while t < n:
        k = u(.55, .95); q = int(k * SR); x = np.linspace(0, 1, q); f = u(400, 460) * (1 + .28 * np.sin(np.pi * x ** .7) - .10 * x) * (1 + .016 * np.sin(2 * np.pi * 7.5 * x * k)); e = np.minimum(1, x * 9) * np.minimum(1, (1 - x) * 5); put(y, voice(f, ((1050, 260, 1.2), (1650, 260, .8), (3300, 420, .7)), q, .10) * e * u(.75, 1), t); put(y, whoo(.22, 1500, 2800, 1.2) * .10, t + k + .02); t += k + u(.22, .34)
    return fade(norm(y), .02, .04)
@fx(-20)
def coo(d=0): q = int(.55 * SR); x = np.linspace(0, 1, q); return norm(voice(330 * (1 + .25 * np.sin(np.pi * x)), ((700, 160, 1.2), (1250, 200, .6), (2900, 300, .2)), q, .12) * np.sin(np.pi * x) ** .8)
@fx(-17)
def sob(d=6.):
    n = d + .02; y = np.zeros(int(n * SR)); t = u(0, .2)
    while t < n - .3:
        for i in range(int(u(2, 5))): put(y, whoo(.16, 900, u(1500, 2300), 1.6) * u(.25, .5), t); t += u(.14, .20)
        k = u(.5, .95); q = int(k * SR); x = np.linspace(0, 1, q); f = u(270, 330) * (1 - .22 * x) * (1 + .02 * np.sin(2 * np.pi * 6.3 * x * k)); put(y, voice(f, ((620, 140, 1.3), (1080, 170, .7), (2600, 300, .25)), q, .30) * np.sin(np.pi * x) ** .7 * (.65 + .35 * np.sin(2 * np.pi * 7.5 * x * k)) * u(.5, 1), t); t += k + u(.25, .6)
    return fade(norm(y), .02, .15)
def clapn(k=1.): return (bp(noise(.09), 700 * k, 2700 * k) * ex(.09, .011) + bp(noise(.09), 1500 * k, 5200 * k) * ex(.09, .005) * .6)
@fx(-12)
def clap_one(d=1.4): n = max(.4, d) + .2; y = np.zeros(int(n * SR)); t = .02; g = .5; i = 0; return _clap1(y, n)
def _clap1(y, n):
    t = .02; g = .46
    while t < n - .1: put(y, clapn(.95) * u(.8, 1), t); t += g; g = max(.27, g * .93)
    return norm(y)
def crowd_claps(n, people, rate=3.6, cont=True):
    y = np.zeros((2, int(n * SR)))
    for p in range(people):
        k = u(.75, 1.35); r = rate * u(.8, 1.25); pn = u(-1, 1); t = u(0, 1 / r); g = u(.25, 1); c = [pan(clapn(k), pn) for _ in range(4)]
        while t < n: put(y, c[int(u(0, 4))], t, g * u(.7, 1)); t += u(.9, 1.1) / r
    return y
@fx(-19)
def paper(d=0): return norm(ticks(.5, 26, 1800, 8000, .008) * np.exp(-T(.5) * 5) + whoo(.5, 2200, 4200, 1.4, .3) * .4)
@fx(-14)
def splash(d=0): return norm(shaped(.7, lambda x: 900 + 2200 * np.exp(-6 * x), 2.0, lambda x: min(1, x * 40) * np.exp(-6 * x)) * 2 + pings(.7, 14, 600, 2400, .10, .01, .04) * .3 + drop(120, 60, .7, .02) * ex(.7, .04) * .6)
@fx(-13)
def door(d=0): y = np.zeros(int(1.2 * SR)); put(y, modal(.2, [830, 1410, 2300], .02), 0, .6); put(y, creak()[:int(.6 * SR)], .10, .35); put(y, thud(), .55, .4); return norm(y)
@fx(-15, 'spray')
def spray(d=1.4): n = max(.4, d) + .1; return fade(norm(shaped(n, lambda x: 4200 - 800 * x, 1.8, lambda x: min(1, x * 20) * (1 - .4 * x))), .01, .1)
@fx(-9)
def whirl(d=1.4): n = max(.4, d) + .1; t = T(n); r = 2.2 + 5 * t / n; a = np.cumsum(r) / SR; return fade(norm(shaped(n, lambda x: 900 + 2200 * x, 1.0) * (.35 + .65 * (.5 + .5 * np.sin(2 * np.pi * a))) + sum(np.sin(2 * np.pi * f * t) for f in (587, 880, 1175)) * .10 * (.5 + .5 * np.sin(2 * np.pi * a * 2))), .05, .08)
@fx(-5)
def release(d=0): y = np.zeros(int(1.8 * SR)); put(y, twang()[:int(1.7 * SR)], 0, .8); put(y, whoosh_big()[:int(1.4 * SR)], 0, .7); [put(y, smg(), .02 + i * .012, .3) for i in range(8)]; return norm(sat(y, 1.6))
@fx(-9)
def ring_out(d=1.6): n = 2.4; t = T(n); return norm(np.sin(2 * np.pi * 3950 * t) * np.exp(-t * 1.6) * .25 + np.sin(2 * np.pi * 5230 * t) * np.exp(-t * 2.2) * .12 + lp(noise(n), 300) * np.exp(-t * 2.4)) * .5
@fx(-3, 'title')
def title(d=0): y = np.zeros(int(4 * SR)); put(y, impact_big(), 0, 1); put(y, gong()[:int(3.9 * SR)], 0, .35); return norm(sat(y, 1.4))


def heart(d, bpm=78):
    n = d + .05; y = np.zeros(int(n * SR)); t = .02
    while t < n: put(y, drop(82, 38, .3, .03) * ex(.3, .07, .004), t); put(y, drop(74, 36, .3, .03) * ex(.3, .06, .004), t + .20, .65); t += 60 / bpm
    return y * .9
K['heart'] = heart; GAIN['heart'] = -9


def run(kind, d):
    y = np.zeros(int((d + .2) * SR)); t = 0; per = .19
    f = {'run_metal': lambda: clang()[:int(.22 * SR)] * .35 + step()[:int(.22 * SR)], 'run_wood': lambda: hit_wood()[:int(.22 * SR)] * .5 + step()[:int(.22 * SR)], 'run_wet': lambda: splash()[:int(.22 * SR)] * .6 + step()[:int(.22 * SR)]}[kind]
    while t < d: put(y, f(), t); t += per * u(.94, 1.06)
    return norm(y)
for k_, g_ in (('run_metal', -14), ('run_wood', -15), ('run_wet', -15)): K[k_] = (lambda kk: lambda d: run(kk, d))(k_); GAIN[k_] = g_
K['pluck'] = lambda d=0, note=0: norm(pluck((MOTIF + [HOME])[note], 3.2, .62, .9975) + .35 * pluck((MOTIF + [HOME])[note] / 2, 3.2, .4, .9975)); GAIN['pluck'] = -7
