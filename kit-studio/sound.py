"""Music and sound effects, all made on this PC: a code-made music bed (music_bed.py) and the earshot effects of the approved reel (sounds/)."""
import json
import re
import subprocess
import threading
from pathlib import Path

import numpy as np

import music_bed

HERE = Path(__file__).resolve().parent
RATE = 48000
ROLES = json.loads((HERE / "sounds" / "roles.json").read_text(encoding="utf-8"))
SAID = {"tick": "airy tick", "tock": "wooden knock", "hit": "punchy hit", "land": "soft thump", "land.light": "finger tap", "pop": "soft pop",
        "whoosh.short": "quick whoosh", "whoosh.long": "big whoosh", "riser": "rising tension", "swell": "reverse swell", "drop": "deep kick",
        "click": "small click", "click.confirm": "success chime", "snap": "camera shutter", "bell": "bell", "stamp": "stamp", "coin": "coins",
        "marker": "marker stroke", "title": "big title hit", "logo": "logo hit", "key": "typing key"}
FX = {"off": "None", "light": "Light: scene changes only", "normal": "Normal", "full": "Full, like a busy reel"}
#             beats a minute, chords (notes, bass), how full it gets (0 keys only ... 3 everything)
WARM = music_bed.CHORDS
MINOR = [([50, 57, 60, 64, 65], 38), ([53, 57, 60, 64], 41), ([55, 58, 62, 65], 43), ([57, 60, 64, 67], 45)]
MOODS = {"none": ("No music", None), "warm": ("Warm", (96, WARM, 2)), "upbeat": ("Upbeat", (112, WARM, 3)), "calm": ("Calm", (76, WARM, 0)),
         "focus": ("Focused, a little dark", (100, MINOR, 1)), "driving": ("Driving, serious", (116, MINOR, 3))}
VOLUME = {"quiet": -35.0, "normal": -30.0, "loud": -25.0}             # loudness of the bed; the voice is at -16
_lock = threading.Lock()


def load(path, rate=RATE):
    """Any sound file as stereo float32."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "2", "-ar", str(rate), "-f", "f32le", "-"], capture_output=True)
    if r.returncode or not r.stdout:
        raise RuntimeError(f"{Path(path).name} could not be read as sound.")
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).copy()


def loudness(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-vn", "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else -23.0


def bed(mood, seconds, folder):
    """A finished music bed in this mood, at least `seconds` long. Long ones repeat a two-minute stretch without a gap."""
    bpm, chords, full = MOODS[mood][1]
    bar = 240 / bpm
    long = seconds > 130
    length = round(bar * 8 * max(1, round(120 / (bar * 8))) + bar * 2, 3) if long else round(seconds, 1)
    f = Path(folder) / f"{mood}-{length:g}.wav"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        with _lock:                                             # its tempo and chords are module settings
            m = music_bed
            m.BPM, m.BEAT, m.BAR, m.CHORDS, m.rng = bpm, 60 / bpm, bar, chords, np.random.default_rng(7)
            never = length + 60
            steps = {0: (0, never, never, never, 5, 5), 1: (0, never, never, never, never, never), 2: (0, bar * 2, never, never, never, never),
                     3: (0, bar * 2, bar * 4, bar * 4, never, never)}[full]
            tmp = f.with_suffix(".tmp.wav")
            m.main(str(tmp), length, steps)
            tmp.replace(f)
    if not long:
        return f
    whole = Path(folder) / f"{mood}-{length:g}-{seconds:.0f}s.npy"
    if not whole.exists():
        a = load(f)
        body, fade = a[int(bar * 2 * RATE): int((length - bar * 2) * RATE)], int(bar * RATE)      # without its own fade in and out
        body = body[: len(body) - fade] * 1.0
        ramp = np.linspace(0, 1, fade, dtype=np.float32)[:, None]
        step, n = len(body) - fade, int(seconds * RATE)
        out, at = np.zeros((n + len(body), 2), np.float32), 0
        while at < n:
            piece = body.copy()
            if at:
                piece[:fade] *= ramp
            piece[-fade:] *= 1 - ramp
            out[at:at + len(piece)] += piece
            at += step
        np.save(whole, out[:n])
    return whole


def music(source, seconds, folder, volume="normal"):
    """The bed at its level, faded in and out. `source` is a mood or the path of your own music file."""
    f = bed(source, seconds, folder) if source in MOODS else Path(source)
    a = np.load(f) if f.suffix == ".npy" else load(f)
    n = int(seconds * RATE)
    while len(a) < n:                                            # a short song of yours starts again
        a = np.concatenate([a, a])
    a = a[:n]
    probe = a[: 60 * RATE]
    a = a * 10 ** ((VOLUME.get(volume, -30.0) - _lufs(probe)) / 20)
    fi, fo = min(n, RATE // 2), min(n, int(2.5 * RATE))
    a[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)[:, None]
    a[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)[:, None] ** 1.5
    return a


def _lufs(a):
    tmp = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-af", "ebur128", "-f", "null", "-"],
                         input=a.astype(np.float32).tobytes(), capture_output=True)
    m = re.findall(rb"I:\s+(-?[\d.]+) LUFS", tmp.stderr)
    return float(m[-1]) if m else -23.0


def cues(scenes, level):
    """Where the effects go: [(second, role, decibels louder)]. Each one belongs to something that happens on screen."""
    out, tall = [], level == "full"
    if level != "off":
        for i, s in enumerate(scenes):
            t, last = s["start"], i == len(scenes) - 1
            out.append((t + .12, "title", -3) if not i else (t, "swell" if last and tall else "whoosh.long" if last else "whoosh.short", -2 if last else 0))
            if level == "light":
                continue
            b = s["beats"]
            if s["kind"] == "diagram":
                seen = set()
                for q, x in zip(b, s["diagram"]["explain"]):
                    new = [e for e in x["reveal"] if e not in seen]
                    seen |= set(new)
                    step = min(.45, max(0, q["t1"] - q["t0"] - .8) / max(1, len(new)))
                    for k in range(len(new) if tall else min(1, len(new))):
                        out.append((t + q["t0"] + k * step + .1, "land.light" if k % 2 else "pop", 0 if not k else -4))
            elif s["kind"] == "points":
                out += [(t + q["t0"], "tick" if not tall else "pop", 0) for q in b]
            elif s["kind"] == "quiz":
                out += [(t + b[0]["t1"] + 1.0 * k + .4, "tock", -4) for k in range(3)] + [(t + b[1]["t0"], "click.confirm", 0)]
    for s, c in ((s, c) for s in scenes for c in s.get("fx") or ()):    # the ones you asked for by prompt
        try:
            q = s["beats"][min(int(c.get("beat") or 0), len(s["beats"]) - 1)]
            say, at = str(c.get("word") or "").lower().strip(".,!?\"' "), q["t0"]
            at = next((w[1] for w in q["words"] if say and w[0].lower().strip(".,!?\"' ") == say), at)
            if c.get("role") in ROLES:
                out.append((s["start"] + at, c["role"], 3))
        except (KeyError, IndexError, ValueError, TypeError):
            continue
    return sorted(out)


def effect(role, n=0, more=0):
    """One take at its level, and how many seconds after its start it lands."""
    r = ROLES[role]
    take = r["takes"][n % len(r["takes"])]
    a = load(HERE / "sounds" / take["file"])
    return a * 10 ** ((-24 + (r["bed"] - 6) * .5 + more - take["lufs"]) / 20), take["at"] - r["lead"]


def place(buf, plan, near=.12):
    """Mix the effects in: each starts so that its own peak lands on the moment, about 8 dB under the voice, never the same take twice running."""
    turn, last = {}, -9
    for t, role, more in plan:
        if t - last < near and more <= 0:                        # two things at once make one sound
            continue
        a, lands = effect(role, turn.get(role, 0), more)
        turn[role] = turn.get(role, 0) + 1
        i = int((t - lands) * RATE)
        if i < 0:
            a, i = a[-i:], 0
        n = min(len(a), len(buf) - i)
        if n > 0:
            buf[i:i + n] += a[:n]
            last = t
    return buf
