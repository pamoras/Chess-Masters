"""Sintesis efek suara papan catur (tanpa numpy/file audio luar). Hasilnya PCM 16-bit mono 44,1 kHz."""
from __future__ import annotations

import math
import random
from array import array

SR = 44100


def _n(sec: float) -> int:
    return max(1, int(SR * sec))


def tone(freq: float, dur: float, decay: float = 12.0, harmonics=((1, 1.0), (2, 0.25)), attack: float = 0.004,
         vol: float = 1.0, sweep_to: float | None = None) -> list[float]:
    """Nada dengan envelope eksponensial; `sweep_to` membuat frekuensi meluncur (efek 'thud')."""
    n = _n(dur)
    out, phase = [], 0.0
    for i in range(n):
        t = i / SR
        f = freq if sweep_to is None else sweep_to + (freq - sweep_to) * math.exp(-t * 35)
        phase += 2 * math.pi * f / SR
        env = math.exp(-t * decay) * min(1.0, t / attack if attack else 1.0)
        s = sum(a * math.sin(phase * h) for h, a in harmonics)
        out.append(vol * env * s)
    return out


def noise_burst(dur: float, decay: float = 120.0, lowpass: float = 0.35, vol: float = 1.0, seed: int = 1) -> list[float]:
    rng = random.Random(seed)
    out, y = [], 0.0
    for i in range(_n(dur)):
        t = i / SR
        y += lowpass * (rng.uniform(-1, 1) - y)          # low-pass satu kutub
        out.append(vol * y * math.exp(-t * decay))
    return out


def mix(*tracks: tuple[list[float], float]) -> list[float]:
    """tracks: (samples, offset_detik). Menjumlahkan semuanya."""
    length = max(int(off * SR) + len(s) for s, off in tracks)
    out = [0.0] * length
    for s, off in tracks:
        start = int(off * SR)
        for i, v in enumerate(s):
            out[start + i] += v
    return out


def to_pcm(samples: list[float], peak: float = 0.8) -> bytes:
    m = max(1e-9, max(abs(v) for v in samples))
    scale = peak * 32767 / m
    # fade-out 3 ms agar tidak ada bunyi 'klik' di ujung
    fade = _n(0.003)
    fade_in = _n(0.001)          # fade-in 1 ms: tidak ada loncatan tiba-tiba dari hening
    arr = array("h")
    n = len(samples)
    for i, v in enumerate(samples):
        g = min(1.0, (n - i) / fade, i / fade_in)
        arr.append(int(max(-32767, min(32767, v * scale * g))))
    return arr.tobytes()


# ------------------------------------------------------------------------------------ definisi suara
def _tock(pitch=170.0, vol=1.0, seed=1) -> list[float]:
    thud = tone(pitch, 0.12, decay=38, harmonics=((1, 1.0), (2, 0.35), (3, 0.12)), vol=0.9 * vol, sweep_to=pitch * 0.45)
    tick = noise_burst(0.05, decay=170, lowpass=0.55, vol=0.55 * vol, seed=seed)
    return mix((thud, 0), (tick, 0))


def _move():
    return _tock(170, 1.0, 1)


def _capture():
    thud = tone(120, 0.18, decay=26, harmonics=((1, 1.0), (2, 0.4), (3, 0.2)), vol=1.0, sweep_to=55)
    crack = noise_burst(0.09, decay=90, lowpass=0.8, vol=0.8, seed=5)
    return mix((thud, 0), (crack, 0), (_tock(200, 0.5, 9), 0.0))


def _castle():
    return mix((_tock(190, 0.9, 2), 0), (_tock(150, 0.9, 3), 0.13))


def _promote():
    notes = [(880, 0.0), (1175, 0.07), (1568, 0.14)]
    return mix(*[(tone(f, 0.32, decay=9, harmonics=((1, 1), (2, 0.2)), vol=0.7), off) for f, off in notes],
               (_tock(170, 0.7, 4), 0))


def _check():
    return mix((tone(740, 0.12, decay=14, harmonics=((1, 1), (3, 0.15)), vol=0.8), 0),
               (tone(988, 0.22, decay=10, harmonics=((1, 1), (3, 0.15)), vol=0.8), 0.11))


def _checkmate():
    return mix((tone(330, 0.7, decay=5, sweep_to=190, vol=0.9), 0), (tone(110, 0.8, decay=4, vol=0.9), 0),
               (noise_burst(0.35, decay=9, lowpass=0.08, vol=0.35, seed=8), 0))


def _click():
    return tone(1900, 0.03, decay=110, harmonics=((1, 1.0), (2, 0.1)), vol=0.8, attack=0.001)


def _victory():
    notes = [(523.25, 0.0), (659.25, 0.12), (783.99, 0.24), (1046.5, 0.36)]
    return mix(*[(tone(f, 0.55 if off < 0.36 else 0.9, decay=4.5 if off < 0.36 else 3, harmonics=((1, 1), (2, 0.3), (3, 0.1)),
                       vol=0.8), off) for f, off in notes])


def _defeat():
    notes = [(440.0, 0.0), (349.2, 0.2), (293.7, 0.4), (220.0, 0.6)]
    return mix(*[(tone(f, 0.45 if off < 0.6 else 0.9, decay=5 if off < 0.6 else 3, harmonics=((1, 1), (2, 0.25)), vol=0.8), off)
                 for f, off in notes])


def _draw():
    return mix((tone(392, 0.4, decay=6, vol=0.8), 0), (tone(330, 0.6, decay=4, vol=0.8), 0.22))


def _illegal():
    return tone(130, 0.11, decay=22, harmonics=((1, 1.0), (2, 0.6), (3, 0.5), (5, 0.3)), vol=0.7)


BUILDERS = {
    "move": _move, "capture": _capture, "castle": _castle, "promote": _promote, "check": _check,
    "checkmate": _checkmate, "click": _click, "victory": _victory, "defeat": _defeat, "draw": _draw,
    "illegal": _illegal,
}
SOUND_NAMES = list(BUILDERS)


def synthesize(name: str) -> bytes:
    return to_pcm(BUILDERS[name]())
