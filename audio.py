import math
import wave
from pathlib import Path

import numpy as np

SR = 44100

MOODS = {
    "aucune": {"label": "Aucune"},
    "calme": {
        "label": "Calme",
        "root": 220.0,
        "chords": [[1.0, 1.25, 1.5], [1.0, 1.25, 1.5, 1.782], [0.75, 0.9375, 1.125], [1.125, 1.406, 1.6875]],
        "chord_len": 4.0,
        "bells": True,
        "bell_count": 0.5,
        "arp": False,
        "kick": False,
        "pad_amp": 0.30,
        "bell_amp": 0.10,
    },
    "reve": {
        "label": "Rêveur",
        "root": 196.0,
        "chords": [[1.0, 1.26, 1.5], [1.335, 1.68, 2.0], [0.89, 1.125, 1.335], [1.19, 1.5, 1.782]],
        "chord_len": 3.5,
        "bells": True,
        "bell_count": 0.8,
        "arp": False,
        "kick": False,
        "pad_amp": 0.28,
        "bell_amp": 0.12,
        "lfo": 0.15,
    },
    "mystique": {
        "label": "Mystique",
        "root": 110.0,
        "chords": [[1.0, 1.2, 1.5, 2.0], [1.0, 1.2, 1.414, 2.0], [0.667, 0.8, 1.0, 1.333], [0.75, 0.9, 1.125, 1.5]],
        "chord_len": 5.0,
        "bells": True,
        "bell_count": 0.35,
        "arp": False,
        "kick": False,
        "pad_amp": 0.34,
        "bell_amp": 0.14,
    },
    "energie": {
        "label": "Énergique",
        "root": 220.0,
        "chords": [[1.0, 1.2, 1.5], [1.125, 1.35, 1.6875], [0.833, 1.0, 1.25], [0.75, 0.9, 1.125]],
        "chord_len": 3.0,
        "bells": False,
        "arp": True,
        "arp_step": 0.25,
        "kick": True,
        "kick_step": 0.5,
        "pad_amp": 0.20,
        "arp_amp": 0.12,
        "kick_amp": 0.45,
    },
}


def _smoothstep(x):
    return 0.5 - 0.5 * np.cos(np.clip(x, 0, 1) * math.pi)


def _envelope(n, attack, release):
    env = np.ones(n, dtype=np.float64)
    a = min(n, int(attack * SR))
    r = min(n, int(release * SR))
    if a > 0:
        env[:a] *= _smoothstep(np.arange(a) / a)
    if r > 0:
        env[n - r:] *= _smoothstep(np.arange(r, 0, -1) / r)
    return env


def _pad(freqs, t, rng, lfo=None):
    sig = np.zeros_like(t)
    for f in freqs:
        for mult, mamp in ((1, 1.0), (2, 0.45), (3, 0.16), (4, 0.07)):
            phase = rng.uniform(0, 2 * math.pi)
            sig += mamp * np.sin(2 * math.pi * f * mult * t + phase)
            sig += 0.7 * mamp * np.sin(2 * math.pi * f * mult * (1 + 0.0016) * t + phase * 0.6)
    if lfo:
        sig *= 0.85 + 0.15 * np.sin(2 * math.pi * lfo * t)
    return sig


def _bell(freq, dur, rng):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.sin(2 * math.pi * freq * t) + 0.4 * np.sin(2 * math.pi * freq * 2.76 * t)
    sig *= np.exp(-2.8 * t) * (1 + 0.3 * rng.uniform(-1, 1))
    return sig


def _pluck(freq, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.sin(2 * math.pi * freq * t) + 0.35 * np.sin(2 * math.pi * freq * 2 * t)
    sig *= np.exp(-7 * t)
    return sig


def _kick():
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    f = 110 * np.exp(-t * 9) + 42
    return np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-t * 12)


def _add_at(buffer, chunk, index):
    end = min(buffer.shape[0], index + chunk.shape[0])
    if end > index:
        buffer[index:end] += chunk[: end - index]


def synthesize_music(mood_key, duration, seed=42):
    mood = MOODS[mood_key]
    rng = np.random.default_rng(seed + 101)
    total = int(duration * SR)
    mix = np.zeros(total, dtype=np.float64)
    t_all = np.arange(total) / SR

    chord_len = mood.get("chord_len", 4.0)
    chords = mood["chords"]
    n_chords = math.ceil(duration / chord_len)
    for i in range(n_chords):
        start = i * chord_len
        end = min(duration, start + chord_len + 0.8)
        i0, i1 = int(start * SR), int(end * SR)
        seg = t_all[i0:i1] - start
        freqs = [mood["root"] * r for r in chords[i % len(chords)]]
        freqs.append(mood["root"] * chords[i % len(chords)][0] * 0.5)
        pad = _pad(freqs, seg, rng, lfo=mood.get("lfo"))
        mix[i0:i1] += pad * mood["pad_amp"] * _envelope(i1 - i0, 0.9, 0.9)

    if mood.get("bells"):
        count = max(1, int(duration * mood["bell_count"]))
        for _ in range(count):
            at = rng.uniform(0, max(0.1, duration - 2.5))
            ratios = [2.0, 2.378, 2.52, 3.0, 3.78, 4.0]
            freq = mood["root"] * ratios[rng.integers(0, len(ratios))]
            _add_at(mix, _bell(freq, 2.5, rng) * mood["bell_amp"], int(at * SR))

    if mood.get("arp"):
        step = mood.get("arp_step", 0.25)
        k = 0
        at = 0.0
        while at < duration - 0.4:
            chord = chords[int(at / chord_len) % len(chords)]
            ratios = chord + [r * 2 for r in chord]
            freq = mood["root"] * ratios[k % len(ratios)]
            _add_at(mix, _pluck(freq, 0.4) * mood["arp_amp"], int(at * SR))
            k += 1
            at += step

    if mood.get("kick"):
        step = mood.get("kick_step", 0.5)
        at = 0.0
        while at < duration - 0.3:
            _add_at(mix, _kick() * mood["kick_amp"], int(at * SR))
            at += step

    peak = np.max(np.abs(mix))
    if peak > 0:
        mix = mix / peak * 0.82
    fade = min(int(1.2 * SR), total // 3)
    mix[:fade] *= _smoothstep(np.arange(fade) / fade)
    mix[total - fade:] *= _smoothstep(np.arange(fade, 0, -1) / fade)

    delay = int(0.012 * SR)
    left = mix
    right = np.concatenate([np.zeros(delay), mix])[:total] * 0.96 + mix * 0.04
    stereo = np.stack([left, right], axis=1)
    return (stereo * 32767).astype(np.int16)


def write_wav(path, samples, sr=SR):
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())


def make_music_wav(mood_key, duration, path, seed=42):
    write_wav(path, synthesize_music(mood_key, duration, seed))
    return Path(path)
