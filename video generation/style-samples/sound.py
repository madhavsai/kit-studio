"""python sound.py <film> ...   the voice, the timing of every word, the music and the effects of a film, from films/<film>/script.json"""
import json, sys, wave
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "kit-studio"))
import sound, voice
for id in sys.argv[1:]:
    d = HERE / "films" / id; s = json.loads((d / "script.json").read_text(encoding="utf-8"))
    v = s.get("voice", "af_heart"); files = voice.speak(s["lines"], "en", HERE / "cache", voice=v, speed=s.get("speed", .97))
    t, lines, gaps = s.get("lead", .5), [], s.get("gaps", {})
    clips = []
    if "target" in s and len(files) > 1:                          # spread the pauses so the film is about this long
        said = sum(len(voice.read(f)) for f in files) / voice.RATE; s["gap"] = min(1.7, max(.35, (s["target"] - t - s.get("tail", 1.6) - said) / (len(files) - 1)))
    for i, (f, text) in enumerate(zip(files, s["lines"])):
        n = len(voice.read(f)) / voice.RATE
        lines.append(dict(s=round(t, 3), e=round(t + n, 3), text=text, words=[[w, round(a + t, 3), round(b + t, 3)] for w, a, b in voice.times(f, text, n)]))
        clips.append((t, f)); t += n + gaps.get(str(i), s.get("gap", .32))
    dur = round(t + s.get("tail", 1.6), 2); w, h = (1080, 1920) if s.get("tall") else (1920, 1080)
    (d / "timing.json").write_text(json.dumps(dict(dur=dur, w=w, h=h, lines=lines)), encoding="utf-8")
    say = np.zeros((int(dur * sound.RATE) + 1, 2), np.float32)
    for a, f in clips:
        x = sound.load(f); i = int(a * sound.RATE); say[i:i + len(x)] += x[: len(say) - i]
    say *= 10 ** ((-16 - sound._lufs(say)) / 20)
    plan = []
    for q in s.get("fx", []):                                   # [line, word, role] or [seconds, role]
        if len(q) == 2: plan.append((q[0], q[1], 1)); continue
        m = [x for x in lines[q[0]]["words"] if x[0].lower().strip(".,!?'\"").startswith(q[1].lower())]
        if not m: sys.exit(f"{id}: line {q[0]} has no word {q[1]}")
        plan.append((m[0][1], q[2], 1))
    buf = sound.place(np.zeros_like(say), sorted(plan))
    if s["mood"] != "none": m = sound.music(s["mood"], dur, HERE / "cache", s.get("volume", "normal")); buf[: len(m)] += m[: len(buf)]
    mix = np.clip(say + buf, -.97, .97)
    with wave.open(str(d / "mix.wav"), "wb") as o: o.setnchannels(2); o.setsampwidth(2); o.setframerate(sound.RATE); o.writeframes((mix * 32767).astype("<i2").tobytes())
    print(id, dur, [l["s"] for l in lines])
