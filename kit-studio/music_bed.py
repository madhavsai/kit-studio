"""Synthesise a quiet music bed in code (no model, no download, no licence questions).

  python tools/make_music.py out.wav [length_s] [sections]

sections: comma list of start times (s) for the six scenes, used to shape the arrangement.
Default fits module 1: 0,23.1,48.1,73.9,109.9,131.0 and length 146.9.
Warm electric piano + pad + sub bass + soft kick/rim/hats + a plucked arpeggio, 96 BPM, D major.
"""
import os
import sys
import wave

import numpy as np

SR = 44100
BPM = float(os.environ.get("MUSIC_BPM", 96))   # MUSIC_BPM=112 for the faster reels; lessons keep 96
BEAT = 60 / BPM
BAR = 4 * BEAT
rng = np.random.default_rng(7)

# chord voicings (MIDI) and bass roots; each chord lasts two bars
CHORDS = [
    ([50, 57, 61, 64, 66], 38),  # Dmaj9
    ([54, 57, 61, 64], 42),      # F#m7
    ([55, 59, 62, 66], 43),      # Gmaj7
    ([57, 62, 64, 67], 45),      # A7sus4
]


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def env(n, a, d):
    t = np.arange(n) / SR
    e = np.exp(-t / d)
    na = max(1, int(a * SR))
    e[:na] *= np.linspace(0, 1, na)
    return e


def add(buf, start, sig, gain=1.0, pan=0.0):
    i = int(start * SR)
    if i >= buf.shape[1]:
        return
    sig = sig[: buf.shape[1] - i]
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    buf[0, i:i + len(sig)] += sig * gain * l
    buf[1, i:i + len(sig)] += sig * gain * r


def ep(m, dur, vel):
    n = int((dur + 1.2) * SR)
    t = np.arange(n) / SR
    f = hz(m)
    idx = 1.8 * np.exp(-t * 7) + 0.25
    tone = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t))
    tine = 0.18 * np.sin(2 * np.pi * f * 4.0 * t) * np.exp(-t * 18)
    e = env(n, 0.004, 0.9)
    rel = np.ones(n)
    k = int(dur * SR)
    rel[k:] = np.exp(-np.arange(n - k) / SR / 0.18)
    return (tone + tine) * e * rel * vel


def pad(m, dur):
    n = int((dur + 1.0) * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for det in (-0.003, 0.0, 0.003):
        f = hz(m) * (1 + det)
        for h in range(1, 7):
            s += np.sin(2 * np.pi * f * h * t + h * det * 50) / (h ** 1.4)
    a = np.clip(t / 0.9, 0, 1)
    r = np.clip((dur + 1.0 - t) / 1.0, 0, 1)
    return s * a * r / 6


def bass(m, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = hz(m)
    s = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)
    e = env(n, 0.01, 0.7) * np.clip((dur - t) / 0.05, 0, 1)
    return s * e


def kick():
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 50 + 70 * np.exp(-t * 30)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t * 9)


def rim():
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    noise = noise - np.concatenate([[0], noise[:-1]])
    return (0.6 * np.sin(2 * np.pi * 820 * t) + 0.4 * noise) * np.exp(-t * 45)


def hat():
    n = int(0.06 * SR)
    noise = rng.standard_normal(n)
    hp = noise - np.concatenate([[0], noise[:-1]])
    hp = hp - np.concatenate([[0], hp[:-1]])
    return hp * np.exp(-np.arange(n) / SR * 70) * 0.5


def pluck(m, dur):
    f = hz(m)
    p = int(SR / f)
    n = int(dur * SR)
    buf = rng.uniform(-1, 1, p)
    out = np.zeros(n)
    for i in range(n):
        out[i] = buf[i % p]
        buf[i % p] = 0.5 * (buf[i % p] + buf[(i + 1) % p]) * 0.996
    return out


def reverb(x, secs=1.9, mix=0.22):
    n = int(secs * SR)
    out = np.zeros_like(x)
    size = 1 << int(np.ceil(np.log2(x.shape[1] + n)))
    for c in range(2):
        ir = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 3.2)
        ir[: int(0.012 * SR)] = 0
        wet = np.fft.irfft(np.fft.rfft(x[c], size) * np.fft.rfft(ir, size), size)[: x.shape[1]]
        wet /= np.max(np.abs(wet)) + 1e-9
        out[c] = x[c] + mix * wet * np.max(np.abs(x[c]))
    return out


def main(out, length=146.9, sections=(0, 23.1, 48.1, 73.9, 109.9, 131.0)):
    s1, s2, s3, s4, s5, s6 = sections
    end_card = s6 + 10.5
    buf = np.zeros((2, int((length + 2) * SR)))
    pluck_cache = {}

    def level(t):
        # energy per section: 0 = keys only, 1 = + bass/hats, 2 = full, 3 = full + arp
        if t < 5.0:
            return 0
        if t < s2:
            return 1
        if t < s3:
            return 2
        if t < s5:
            return 3
        if t < s6:
            return 1
        return 0

    t = 0.0
    bar = 0
    while t < length:
        chord, root = CHORDS[(bar // 2) % 4]
        lv = level(t)
        last = t >= end_card
        if last:
            chord, root = CHORDS[0]
        # pad on each chord change
        if bar % 2 == 0 or last:
            for m in chord:
                add(buf, t, pad(m, 2 * BAR if not last else length - t), 0.05)
        # electric piano rhythm
        hits = [(0, 1.4, 1.0), (1.5, 0.9, 0.65), (3.0, 0.9, 0.55)] if bar % 2 == 0 else [(0.5, 1.2, 0.8), (2.0, 1.4, 0.7)]
        if last:
            hits = [(0, 5.0, 0.9)]
        for b, d, v in hits:
            for k, m in enumerate(chord):
                add(buf, t + b * BEAT + k * 0.006, ep(m, d * BEAT, v), 0.06, pan=-0.25 + 0.12 * k)
        if lv >= 1 and not last:
            add(buf, t, bass(root, 1.8 * BEAT), 0.28)
            add(buf, t + 2 * BEAT, bass(root, 1.4 * BEAT), 0.24)
            add(buf, t + 3.5 * BEAT, bass(root + 7, 0.45 * BEAT), 0.16)
            for e8 in range(8):
                sw = 0.035 if e8 % 2 else 0.0
                add(buf, t + e8 * BEAT / 2 + sw, hat(), 0.10 if e8 % 2 else 0.06, pan=0.35)
        if lv >= 2 and not last:
            add(buf, t, kick(), 0.42)
            add(buf, t + 2 * BEAT, kick(), 0.36)
            if bar % 4 == 3:
                add(buf, t + 3.5 * BEAT, kick(), 0.22)
            add(buf, t + BEAT, rim(), 0.10, pan=-0.1)
            add(buf, t + 3 * BEAT, rim(), 0.10, pan=-0.1)
        if lv >= 3 and not last:
            tones = sorted(chord)[1:] + [sorted(chord)[1] + 12]
            for e8 in range(8):
                m = tones[(e8 + bar) % len(tones)] + 12
                if m not in pluck_cache:
                    pluck_cache[m] = pluck(m, 0.9)
                add(buf, t + e8 * BEAT / 2, pluck_cache[m], 0.05, pan=0.4 if e8 % 2 else -0.4)
        t += BAR
        bar += 1
        if last:
            break

    buf = reverb(buf)
    n = int(length * SR)
    buf = buf[:, :n]
    fade_in = int(1.5 * SR)
    buf[:, :fade_in] *= np.linspace(0, 1, fade_in)
    fade_out = int(4.0 * SR)
    buf[:, -fade_out:] *= np.linspace(1, 0, fade_out) ** 1.5
    buf /= np.max(np.abs(buf)) / 0.89
    pcm = (buf.T * 32767).astype(np.int16)
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(out, f"{length:.1f} s")


if __name__ == "__main__":
    args = sys.argv[1:]
    length = float(args[1]) if len(args) > 1 else 146.9
    secs = tuple(float(x) for x in args[2].split(",")) if len(args) > 2 else (0, 23.1, 48.1, 73.9, 109.9, 131.0)
    main(args[0], length, secs)
