"""Small synthesis toolbox: everything heard in the film is made from these."""
import numpy as np
from scipy import signal

SR = 48000
R = np.random.default_rng(7)


def seed(n):
    global R
    R = np.random.default_rng(n)


def T(d): return np.arange(max(1, int(d * SR))) / SR
def noise(d): return R.standard_normal(max(1, int(d * SR)))
def u(a, b): return float(R.uniform(a, b))
def ex(d, tau, a=.0008): t = T(d); return (1 - np.exp(-t / a)) * np.exp(-t / tau)
def hann(d): return np.hanning(max(2, int(d * SR)))
def _sos(kind, f, o): return signal.butter(o, np.clip(f, 12, SR * .49), kind, fs=SR, output='sos')
def lp(x, f, o=2): return signal.sosfilt(_sos('low', f, o), x)
def hp(x, f, o=2): return signal.sosfilt(_sos('high', f, o), x)
def bp(x, a, b, o=2): return signal.sosfilt(_sos('band', [a, b], o), x)
def sat(x, k=2.): return np.tanh(k * x) / np.tanh(k)
def norm(x, p=1.): return x * (p / (np.abs(x).max() + 1e-9))


def peak(x, f, q, g):
    """resonant boost"""
    b, a = signal.iirpeak(np.clip(f, 20, SR * .48), q, fs=SR); return x + g * signal.lfilter(b, a, x)


def osc(f, d=None, ph=0.):
    """sine whose frequency may be an array"""
    if np.isscalar(f): return np.sin(2 * np.pi * f * T(d) + ph)
    return np.sin(2 * np.pi * np.cumsum(f) / SR + ph)


def saw(f, d=None, ph=0., n=None):
    f = np.full(int(d * SR), float(f)) if np.isscalar(f) else f; p = (np.cumsum(f) / SR + ph) % 1; dt = f / SR; y = 2 * p - 1
    a = p < dt; b = p > 1 - dt; q = np.zeros_like(p); w = p[a] / dt[a]; q[a] = w + w - w * w - 1; w = (p[b] - 1) / dt[b]; q[b] = w * w + w + w + 1; return y - q


def drop(f0, f1, d, tau): t = T(d); return osc(f1 + (f0 - f1) * np.exp(-t / tau))


def modal(d, fs, taus, amps=None, a=.0004):
    t = T(d); y = np.zeros_like(t); fs = np.atleast_1d(fs); taus = np.broadcast_to(taus, fs.shape); amps = np.ones(len(fs)) if amps is None else np.broadcast_to(amps, fs.shape)
    for f, k, g in zip(fs, taus, amps):
        if f < SR * .45: y += g * np.sin(2 * np.pi * f * t + u(0, 6.28)) * np.exp(-t / k)
    return y * (1 - np.exp(-t / a))


def shaped(d, fc, bw=1., amp=None):
    """noise with a moving band: fc(u) in Hz, bw in octaves, amp(u), u in 0..1"""
    n = int(d * SR); w, h = 1024, 256; m = n // h + 5; Z = (R.standard_normal((513, m)) + 1j * R.standard_normal((513, m))); x = np.linspace(0, 1, m); f = np.maximum(np.fft.rfftfreq(w, 1 / SR), 20)[:, None]; c = np.array([fc(v) for v in x]) if callable(fc) else np.full(m, fc); b = np.array([bw(v) for v in x]) if callable(bw) else np.full(m, bw)
    M = np.exp(-.5 * (np.log2(f / np.maximum(c, 20)) / (b * .5)) ** 2); _, y = signal.istft(Z * M, SR, nperseg=w, noverlap=w - h); y = np.pad(y, (0, max(0, n - len(y))))[:n]; y /= np.sqrt(np.mean(y ** 2)) + 1e-9
    e = np.array([amp(v) for v in np.linspace(0, 1, 400)]) if amp else np.ones(400); return y * np.interp(np.linspace(0, 1, n), np.linspace(0, 1, 400), e) * .3


def put(y, x, t, g=1.):
    """add x into y at t seconds"""
    i = int(round(t * SR)); j = 0
    if i < 0: j = -i; i = 0
    n = min(x.shape[-1] - j, y.shape[-1] - i)
    if n > 0: y[..., i:i + n] += g * x[..., j:j + n]
    return y


def rs(x, r):
    """play x at speed r"""
    if abs(r - 1) < .01: return x
    n = int(len(x) / r); return np.interp(np.arange(n) * r, np.arange(len(x)), x)


def fade(x, a=.004, b=.02):
    x = x.copy(); n = min(int(a * SR), x.shape[-1]); m = min(int(b * SR), x.shape[-1]); x[..., :n] *= np.linspace(0, 1, n); x[..., x.shape[-1] - m:] *= np.linspace(1, 0, m); return x


def pan(x, p):
    a = (np.clip(p, -1, 1) + 1) * np.pi / 4; return np.stack([x * np.cos(a), x * np.sin(a)]) * 1.19


def wide(x, d=.011, k=.35):
    """cheap stereo from mono"""
    n = int(d * SR); y = np.concatenate([np.zeros(n), x[:-n]]) if len(x) > n else x * 0; return np.stack([x + k * y, x - k * y])


def pluck(f, d=1.6, bright=.5, decay=.996, pos=.18):
    """Karplus-Strong string"""
    P = SR / f; N = max(2, int(P)); x = R.uniform(-1, 1, N); x = lp(np.tile(x, 3), 800 + 9000 * bright, 1)[N:2 * N]; k = max(1, int(N * pos)); x = x - np.roll(x, k); n = int(d * SR * N / P) + 8; e = np.zeros(n); e[:N] = x; a = np.zeros(N + 2); a[0] = 1; g = decay ** (110 / max(60, f)) if f < 110 else decay; a[N] = -g * .5; a[N + 1] = -g * .5; y = signal.lfilter([1.], a, e); y = np.interp(np.arange(int(d * SR)) * ((N + .5) / P), np.arange(n), y); return norm(y - np.mean(y)) * np.minimum(1, (d - T(d)) / .05)


def ir(rt, lo=200, hi=7000, pre=.012, d=None, early=8):
    d = d or rt * 1.15; t = T(d); out = []
    for c in range(2):
        n = R.standard_normal(len(t)); y = bp(n, lo, hi, 1) * np.exp(-6.9 * t / rt) + .5 * lp(n, 900, 1) * np.exp(-6.9 * t / (rt * 1.25)) * .6; y *= np.minimum(1, t / .015)
        for _ in range(early): i = int(u(.004, .07) * SR); y[i:i + 24] += u(-1, 1) * 3 * np.hanning(24)[:len(y[i:i + 24])]
        out.append(np.concatenate([np.zeros(int(pre * SR)), y]))
    y = np.stack(out); return y / np.sqrt(np.sum(y ** 2, 1, keepdims=True))


def conv(x, h):
    if x.ndim == 1: x = np.stack([x, x])
    return np.stack([signal.oaconvolve(x[i], h[i])[:x.shape[1]] for i in range(2)])


def swell(x, a, b): return a + (b - a) * x
