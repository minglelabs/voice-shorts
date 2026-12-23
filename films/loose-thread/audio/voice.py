"""Render the dialogue, treat it per character, and measure mouth shapes for the drawn faces.
Uses Kokoro if assets/voice/ holds the model, otherwise the voices built into macOS."""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy import signal
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); OUT = os.path.join(ROOT, 'out', 'voice'); SR = 48000
sys.path.insert(0, HERE)
from lines import LINES  # noqa: E402

MAC = {'ravel': ('Samantha', 168, -2.2), 'joon': ('Reed (English (US))', 176, 0.6), 'tailor': ('Daniel', 158, -3.4), 'heddle': ('Moira', 176, -0.5), 'mother': ('Karen', 178, 1.0)}


def read(p):
    sr, x = wavfile.read(p); x = x.astype(float) / 32768
    return signal.resample_poly(x, SR, sr) if sr != SR else x


def mac(who, text, rate, pitch):
    v, wpm, st = MAC[who]
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(['say', '-v', v, '-r', str(int(wpm * rate)), '-o', d + '/a.aiff', text], check=True)
        k = 2 ** ((st + pitch) / 12)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', d + '/a.aiff', '-af', f'aresample={SR},asetrate={int(SR * k)},aresample={SR},atempo={1 / k:.5f}', '-ac', '1', '-c:a', 'pcm_s16le', d + '/a.wav'], check=True)
        return read(d + '/a.wav')


def bp(x, lo, hi, o=2):
    return signal.sosfilt(signal.butter(o, [lo, hi], 'band', fs=SR, output='sos'), x)


def shelf(x, f, db, hi=True):
    s = signal.butter(1, f, 'high' if hi else 'low', fs=SR, output='sos')
    return x + signal.sosfilt(s, x) * (10 ** (db / 20) - 1)


def comp(x, th=.18, ratio=3.0, at=.004, rl=.09):
    e = np.abs(x); a, r = np.exp(-1 / (at * SR)), np.exp(-1 / (rl * SR)); n = 48
    m = e[:len(e) // n * n].reshape(-1, n).max(1); a, r = a ** n, r ** n; g = np.empty(len(m)); y = 0
    for i, v in enumerate(m):
        y = max(v, y * r + v * (1 - r)) if v < y else y * a + v * (1 - a); g[i] = y
    g = np.interp(np.arange(len(x)), np.arange(len(m)) * n + n / 2, g); return x * np.where(g > th, (g / th) ** (1 / ratio - 1), 1)


def shift(x, st):
    k = 2 ** (st / 12); f, t, Z = signal.stft(x, SR, nperseg=2048, noverlap=1536); mag, ph = np.abs(Z), np.angle(Z); n = np.arange(Z.shape[0]); src = n / k; M = np.stack([np.interp(src, n, mag[:, i], right=0) for i in range(mag.shape[1])], 1); hop = 512
    om = 2 * np.pi * n * hop / 2048; d = np.diff(ph, axis=1, prepend=ph[:, :1]) - om[:, None]; d -= 2 * np.pi * np.round(d / 2 / np.pi); fr = om[:, None] + d; F = np.stack([np.interp(src, n, fr[:, i]) for i in range(fr.shape[1])], 1) * k; P = np.cumsum(F, 1)
    _, y = signal.istft(M * np.exp(1j * P), SR, nperseg=2048, noverlap=1536); y = y[:len(x)]; return np.pad(y, (0, len(x) - len(y)))


def treat(who, x):
    x = signal.sosfilt(signal.butter(2, 85, 'high', fs=SR, output='sos'), x); x = x / (np.abs(x).max() + 1e-9) * .8; x = comp(x)
    if who == 'heddle':  # on the wire
        y = bp(x, 380, 3100, 3); y = np.tanh(y * 5) * .30; n = bp(np.random.default_rng(len(x)).normal(0, 1, len(x)), 900, 4200) * .010; return y + n * (np.abs(signal.hilbert(y)) > .001)
    if who == 'tailor':  # his own voice with a second, older one stitched underneath
        lo = shift(x, -7); hi = shift(x, 5); d = int(.012 * SR); lo = np.pad(lo, (d, 0))[:len(x)]; w = bp(np.random.default_rng(3).normal(0, 1, len(x)), 2500, 8000) * np.abs(signal.hilbert(x)) * .22; y = x * .80 + lo * .48 + hi * .10 + w * .30; return shelf(y, 4200, 3)
    if who == 'ravel': return shelf(shelf(x, 220, 2.5, False), 5200, 3)
    if who == 'joon': return shelf(x, 5000, 3)
    return shelf(x, 3800, 2)


def mouth(x):
    """48 samples per second of (open, width) from loudness and brightness."""
    h = SR // 48; n = len(x) // h; f = x[:n * h].reshape(n, h); rms = np.sqrt((f ** 2).mean(1)); rms = np.convolve(rms, [.25, .5, .25], 'same'); ref = np.percentile(rms, 92) + 1e-6; o = np.clip(rms / ref, 0, 1.15) ** .8
    S = np.abs(np.fft.rfft(np.pad(f, ((0, 0), (0, 1024))) * 1.0, axis=1)); fr = np.fft.rfftfreq(h + 1024, 1 / SR); c = (S * fr).sum(1) / (S.sum(1) + 1e-9); w = np.clip(.74 + (np.convolve(c, np.ones(3) / 3, 'same') - 700) / 3600, .66, 1.16); return [[round(float(a * .85), 3), round(float(b), 3)] for a, b in zip(o, w)]


def one(L):
    i, who, text, o = L; kok = globals().get('KOKORO'); x = kok(who, i, text, o.get('rate', 1), o.get('pitch', 0)) if kok else mac(who, text, o.get('rate', 1), o.get('pitch', 0)); a = np.abs(x) > .012; k = np.where(a)[0]; x = x[max(0, k[0] - 700):k[-1] + 3000]; m = mouth(x); y = treat(who, x); y = y / (np.sqrt((y[np.abs(y) > .02] ** 2).mean()) + 1e-9) * .13 * o.get('gain', 1); y = np.tanh(y * 1.1) / 1.1
    f = int(.006 * SR); y[:f] *= np.linspace(0, 1, f); y[-f * 4:] *= np.linspace(1, 0, f * 4); wavfile.write(f'{OUT}/{i}.wav', SR, (np.clip(y, -1, 1) * 32767).astype('<i2')); return i, dict(who=who, text=text, dur=round(len(y) / SR, 3), mouth=m)


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True); mp = os.path.join(ROOT, 'assets', 'voice', 'model_fp16.onnx')
    if os.path.exists(mp):
        from kokoro_voice import make; KOKORO = make(os.path.dirname(mp))
    with ThreadPoolExecutor(4) as ex: R = dict(ex.map(one, LINES))
    json.dump(R, open(os.path.join(HERE, 'lines.json'), 'w')); print('engine', 'kokoro' if 'KOKORO' in globals() else 'macOS', len(R), 'lines', round(sum(v['dur'] for v in R.values()), 1), 's'); print(' '.join(f"{k}:{v['dur']}" for k, v in R.items()))
