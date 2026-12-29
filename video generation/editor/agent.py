"""Chat editing agent: plain-English request -> a list of edit operations on the project.

Gemini (free tier, the key from Gen ai applied/ai-advisor-back-end/.env or GEMINI_API_KEY) only
*chooses* operations. Applying them is ordinary code below, so timings are exact and the result is
always a valid project. Cutting silences and filler words is done by code from the Whisper word
timings, never by the model guessing timestamps.

The editor shows the proposed change; nothing is saved until the owner presses Apply.
"""
import copy
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND_ENV = next((p for p in (HERE.parents[1] / "kit-studio" / ".env", HERE.parents[1] / "Gen ai applied" / "ai-advisor-back-end" / ".env") if p.exists()), HERE / ".env")
MODELS = [os.environ.get("EDITOR_AGENT_MODEL", "gemini-3.5-flash"), "gemini-3-flash-preview", "gemini-3.1-flash-lite"]
FILLERS = ["um", "uh", "umm", "uhh", "erm", "hmm", "like", "basically", "actually", "you know", "i mean", "sort of", "kind of", "so"]
STYLE_KEYS = {"font", "size", "weight", "color", "highlight", "stroke", "strokeColor", "uppercase", "words", "y",
              "box", "boxColor", "boxOpacity", "anim", "shadow", "italic", "wordBox", "preset"}

PROMPT = """You are the editing agent inside a video editor for both short vertical reels and
long-form YouTube videos. This project is {fmt}. The owner records face-to-camera videos about AI engineering.
Turn their request into edit operations. For long YouTube videos, think in chapters and sections, not single words.

Return ONLY JSON: {{"reply": "<one or two plain sentences: what you'll change, or your answer>", "ops": [ ... ]}}
Use "ops": [] when the request is a question or needs no edit (e.g. asking for hook ideas: give them in reply).

OPERATIONS (all times in seconds on the timeline unless marked "source"):
- {{"op":"cut_silences","min_gap":0.6}}   remove pauses longer than min_gap from the Main track (ripples everything after)
- {{"op":"cut_fillers","words":["um","uh",...]}}   remove these spoken filler words (omit "words" for the default list)
- {{"op":"cut_phrase","text":"exact words spoken"}}   remove the first place these consecutive words are spoken
- {{"op":"cut_range","start":S,"end":E}}   remove this timeline range from every track and close the gap
- {{"op":"add_text","text":"...","start":S,"dur":D,"y":14,"size":76,"color":"#ffffff","bg":"#000000"}}   hook/title overlay (y = % from top)
- {{"op":"add_clip","track":"main|broll|audio","media":"<exact media name>","start":S,"in":0,"out":D,"fit":"cover|pip","volume":0.6}}
- {{"op":"update_clip","id":"<clip id>", ...fields to change: start, in, out, dur, volume, fit, text, y, size, color}}
- {{"op":"delete_clip","id":"<clip id>"}}
- {{"op":"set_style", ...caption style fields}}   fields: font ({fonts}), size 36-160, weight, color, highlight, stroke 0-16,
      strokeColor, uppercase, words 1-8 (words per line), y 8-92 (% from top), box, boxColor, boxOpacity, anim (pop|karaoke|fade|none),
      shadow, italic, wordBox, or preset ({presets}) to switch to a preset
- {{"op":"captions","enabled":true|false}}
- {{"op":"main_volume","value":0-2}}
- {{"op":"music","mood":"{moods}","volume":"quiet|normal|loud"}}   music under the whole video; replaces the music there is. mood "none" removes it
- {{"op":"sound","role":"{sounds}","start":S}}   one sound effect, landing exactly at S. Use a few, on cuts, new text and key words
- {{"op":"voiceover","text":"words to speak","start":S,"voice":"{voices}","speed":0.97}}   a computer voice added on the Audio track
- {{"op":"thumbnail","time":S,"title":"2-6 big words","highlight":"1-2 of those words","look":"{looks}"}}   a thumbnail from the picture at S

Rules: use only media names and clip ids that exist below. If a text overlay already covers that time, change it with
update_clip (its id is listed) instead of stacking a second one, unless the owner asks for another. Keep the reply short. If the request is ambiguous, do the most
likely thing and say what you assumed. Colours are hex. Never invent transcript words.

PROJECT (tracks, clip ids, timing):
{project}

MEDIA AVAILABLE:
{media}

TRANSCRIPT OF THE MAIN TRACK (timeline seconds: word):
{words}

CONVERSATION SO FAR:
{history}

OWNER'S REQUEST: {message}
"""


def _client():
    if os.environ.get("SSL_CERT_FILE") and not Path(os.environ["SSL_CERT_FILE"]).exists():
        os.environ.pop("SSL_CERT_FILE")
    from google import genai
    key = os.environ.get("GEMINI_API_KEY")
    if not key and BACKEND_ENV.exists():
        m = re.search(r"^GEMINI_API_KEY=(.+)$", BACKEND_ENV.read_text(encoding="utf-8"), re.M)
        key = m.group(1).strip().strip('"') if m else None
    if not key:
        raise RuntimeError("No Gemini key: set GEMINI_API_KEY or keep it in ai-advisor-back-end/.env")
    return genai.Client(api_key=key)


def _ask(prompt: str) -> dict:
    from google.genai import types
    client, last = _client(), None
    for model in MODELS:
        try:
            r = client.models.generate_content(model=model, contents=prompt, config=types.GenerateContentConfig(
                temperature=0.2, response_mime_type="application/json", max_output_tokens=4000))
            return json.loads(r.text)
        except Exception as e:  # try the next model (quota, unknown model, bad JSON)
            last = e
    raise RuntimeError(f"Gemini failed: {last}")


# ---------------------------------------------------------------- timeline helpers

def _end(c):
    return c["start"] + (c["out"] - c["in"])


def timeline_words(project, transcripts):
    """Spoken words of the Main track on timeline time (mirrors composition.js captionWords)."""
    out = []
    for c in project["tracks"]["main"]:
        tr = transcripts.get(c["media"])
        if not tr:
            continue
        for w in tr["words"]:
            if w["s"] < c["in"] - 0.05 or w["s"] >= c["out"]:
                continue
            s = c["start"] + (w["s"] - c["in"])
            e = c["start"] + min(w["e"], c["out"]) - c["in"]
            out.append({"w": w["w"], "s": s, "e": max(e, s + 0.05)})
    return sorted(out, key=lambda w: w["s"])


def cut_range(p, a, b):
    """Remove timeline [a, b) from every track and pull everything after it left."""
    if b - a < 0.02:
        return
    d = b - a
    for track in ("main", "broll", "audio"):
        new = []
        for c in p["tracks"][track]:
            s, e = c["start"], _end(c)
            if e <= a:
                new.append(c)
            elif s >= b:
                c["start"] = s - d
                new.append(c)
            elif s >= a and e <= b:
                continue                                   # fully inside the cut
            elif s < a and e > b:                          # cut out of the middle: split in two
                right = copy.deepcopy(c)
                right["id"] = uuid.uuid4().hex[:7]
                c["out"] = c["in"] + (a - s)
                right["in"] = c["out"] + d
                right["start"] = a
                new += [c, right]
            elif s < a:                                    # tail is cut
                c["out"] = c["in"] + (a - s)
                new.append(c)
            else:                                          # head is cut
                c["in"] += b - s
                c["start"] = a
                new.append(c)
        p["tracks"][track] = [c for c in new if c["out"] - c["in"] > 0.04]
    texts = []
    for x in p["tracks"]["text"]:
        s, e = x["start"], x["start"] + x["dur"]
        if e <= a:
            texts.append(x)
        elif s >= b:
            x["start"] = s - d
            texts.append(x)
        else:                                              # overlaps: keep what's outside the cut
            keep = max(0, a - s) + max(0, e - b)
            if keep > 0.2:
                x["start"], x["dur"] = min(s, a), keep
                texts.append(x)
    p["tracks"]["text"] = texts


def _cut_many(p, ranges):
    merged = []
    for a, b in sorted(ranges):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    for a, b in reversed(merged):                          # from the end, so earlier times stay valid
        cut_range(p, a, b)
    return sum(b - a for a, b in merged), len(merged)


def _norm(w):
    return re.sub(r"[^\w']", "", w.lower())


# ---------------------------------------------------------------- things Kit Studio makes: music, effects, voices, thumbnails

def studio():
    """Kit Studio's own modules. They live next door and are shared, not copied."""
    kit = str(HERE.parents[1] / "kit-studio")
    if kit not in sys.path:
        sys.path.append(kit)
    import maker
    import options
    import sound
    import voice
    return maker, options, sound, voice


def _wav(path, a, rate):
    import wave
    import numpy as np
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())


def _audio(p, name, start, length, skip=0.0):
    p["tracks"]["audio"].append({"id": uuid.uuid4().hex[:7], "media": name, "start": max(0.0, start), "in": skip, "out": length, "volume": 1.0, "hasAudio": True})


def make(op, p, made, files):
    """One generated thing, put on the timeline (or, for a thumbnail, into the exports). Returns what to tell the owner."""
    import render
    maker, options, sound, voice = studio()
    kind, media = op["op"], render.MEDIA
    if kind == "music":
        p["tracks"]["audio"] = [c for c in p["tracks"]["audio"] if not c["media"].startswith("music-")]
        mood = op.get("mood") if op.get("mood") in sound.MOODS else "calm"
        if mood == "none":
            return "removed the music"
        total, vol = render.duration(p), op.get("volume") if op.get("volume") in sound.VOLUME else "normal"
        if total <= 0:
            raise ValueError("add a recording first")
        name = f"music-{mood}-{vol}-{total:.0f}s.wav"
        if not (media / name).exists():
            _wav(media / name, sound.music(mood, total, render.DATA / "music", vol), sound.RATE)
        made.append(name)
        _audio(p, name, 0, total)
        return f"added {sound.MOODS[mood][0].lower()} music, {vol}"
    if kind == "sound":
        role = op.get("role")
        if role not in sound.ROLES:
            raise ValueError(f"no sound called {role}")
        n = sum(c["media"].startswith(f"fx-{role}-") for c in p["tracks"]["audio"]) % len(sound.ROLES[role]["takes"])
        name, (a, lands) = f"fx-{role}-{n + 1}.wav", sound.effect(role, n, 1)
        if not (media / name).exists():
            _wav(media / name, a, sound.RATE)
        made.append(name)
        t = float(op.get("start", 0)) - lands
        _audio(p, name, t, len(a) / sound.RATE, max(0.0, -t))
        return f"added a {sound.SAID[role]} at {float(op.get('start', 0)):.1f}s"
    if kind == "voiceover":
        text = " ".join(str(op.get("text") or "").split())[:1500]
        s = options.clean({"voice": op.get("voice"), "speed": op.get("speed")})
        if not text:
            raise ValueError("there is nothing to say")
        src = voice.speak([text], "en", render.DATA / "voice", voice=s["voice"], speed=s["speed"])[0]
        name = f"voice-{src.stem}.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "48000", str(media / name)], check=True)
        made.append(name)
        length = len(voice.read(src)) / voice.RATE
        _audio(p, name, float(op.get("start", 0)), length)
        return f"added a voice-over of {length:.1f}s"
    t = float(op.get("time") or 0)
    c = next((c for c in p["tracks"]["main"] if c["start"] <= t < _end(c)), (p["tracks"]["main"] or [None])[0])
    if not c:
        raise ValueError("add a recording first")
    tall, out = p.get("height", 1920) >= p.get("width", 1080), render.EXPORTS / f"{p['name']}-thumbnail-{uuid.uuid4().hex[:4]}.jpg"
    frame = out.with_suffix(".frame.jpg")
    at = [] if c.get("image") else ["-ss", f"{c['in'] + max(0.0, t - c['start']):.2f}"]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *at, "-i", str(media / c["media"]), "-frames:v", "1", "-q:v", "2", str(frame)], check=True)
    try:
        with maker.stage(*((1080, 1920) if tall else (1920, 1080))) as page:
            page.evaluate("d => stage.thumb(d)", {"fmt": "9x16" if tall else "16x9", "theme": op.get("look") if op.get("look") in options.THEMES else "live",
                                                  "title": str(op.get("title") or "")[:70], "highlight": str(op.get("highlight") or ""), "image": maker.data_uri(frame)})
            page.screenshot(type="jpeg", quality=92, path=str(out))
    finally:
        frame.unlink(missing_ok=True)
    files.append(out.name)
    return "made a thumbnail"


# ---------------------------------------------------------------- apply ops

def apply_ops(project, ops, transcripts, media_names, made=None, files=None):
    made, files = [] if made is None else made, [] if files is None else files
    p = copy.deepcopy(project)
    log = []
    for op in ops or []:
        kind = op.get("op")
        try:
            if kind in ("music", "sound", "voiceover", "thumbnail"):
                log.append(make(op, p, made, files))
            elif kind == "cut_silences":
                gap = max(0.25, float(op.get("min_gap", 0.6)))
                words = timeline_words(p, transcripts)
                ranges = [(w1["e"] + 0.12, w2["s"] - 0.12) for w1, w2 in zip(words, words[1:])
                          if w2["s"] - w1["e"] > gap]
                cut, n = _cut_many(p, [(a, b) for a, b in ranges if b > a])
                log.append(f"cut {n} pauses longer than {gap:.1f}s ({cut:.1f}s removed)")
            elif kind == "cut_fillers":
                wanted = [w.lower() for w in (op.get("words") or FILLERS)]
                single = {w for w in wanted if " " not in w}
                multi = [w.split() for w in wanted if " " in w]
                words = timeline_words(p, transcripts)
                norm = [_norm(w["w"]) for w in words]
                ranges = []
                for i, nw in enumerate(norm):
                    if nw in single:
                        ranges.append((words[i]["s"] - 0.03, words[i]["e"] + 0.03))
                    for m in multi:
                        if norm[i:i + len(m)] == m:
                            ranges.append((words[i]["s"] - 0.03, words[i + len(m) - 1]["e"] + 0.03))
                cut, n = _cut_many(p, ranges)
                log.append(f"cut {n} filler words ({cut:.1f}s)")
            elif kind == "cut_phrase":
                target = [_norm(x) for x in str(op.get("text", "")).split() if _norm(x)]
                words = timeline_words(p, transcripts)
                norm = [_norm(w["w"]) for w in words]
                hit = next((i for i in range(len(norm)) if target and norm[i:i + len(target)] == target), None)
                if hit is None:
                    log.append(f"couldn't find the words “{op.get('text')}” in the transcript")
                else:
                    a, b = words[hit]["s"] - 0.03, words[hit + len(target) - 1]["e"] + 0.05
                    cut_range(p, a, b)
                    log.append(f"cut “{op.get('text')}” ({b - a:.1f}s at {a:.1f}s)")
            elif kind == "cut_range":
                a, b = float(op["start"]), float(op["end"])
                cut_range(p, a, b)
                log.append(f"cut {a:.1f}s–{b:.1f}s")
            elif kind == "add_text":
                x = {"id": uuid.uuid4().hex[:7], "text": str(op.get("text", "Your hook"))[:140],
                     "start": float(op.get("start", 0)), "dur": float(op.get("dur", 2.5)), "y": float(op.get("y", 14)),
                     "size": float(op.get("size", 76)), "color": op.get("color", "#ffffff"),
                     "bg": op.get("bg", "#000000"), "bgOpacity": float(op.get("bgOpacity", 0.6))}
                p["tracks"]["text"].append(x)
                log.append(f"added text “{x['text']}” at {x['start']:.1f}s")
            elif kind == "add_clip":
                track, media = op.get("track"), op.get("media")
                if track not in ("main", "broll", "audio") or media not in media_names:
                    log.append(f"skipped add_clip: unknown track or media “{media}”")
                    continue
                c = {"id": uuid.uuid4().hex[:7], "media": media, "start": float(op.get("start", 0)),
                     "in": float(op.get("in", 0)), "out": float(op.get("out", op.get("in", 0) + 3)), "hasAudio": True}
                if re.search(r"\.(png|jpe?g|webp|gif)$", media, re.I):
                    c["image"] = True
                if track == "broll":
                    c["fit"] = op.get("fit", "cover")
                if track == "audio":
                    c["volume"] = float(op.get("volume", 0.6))
                p["tracks"][track].append(c)
                log.append(f"added {media} to {track} at {c['start']:.1f}s")
            elif kind in ("update_clip", "delete_clip"):
                cid = op.get("id")
                if not any(c["id"] == cid for t in ("main", "broll", "audio", "text") for c in p["tracks"][t]):
                    log.append(f"skipped {kind}: no clip with id {cid}")
                    continue
                for track in ("main", "broll", "audio", "text"):
                    for c in p["tracks"][track]:
                        if c["id"] != cid:
                            continue
                        if kind == "delete_clip":
                            p["tracks"][track].remove(c)
                            log.append(f"deleted {track} clip {cid}")
                        else:
                            for k in ("start", "in", "out", "dur", "volume", "y", "size"):
                                if k in op:
                                    c[k] = float(op[k])
                            for k in ("fit", "text", "color", "bg"):
                                if k in op:
                                    c[k] = op[k]
                            log.append(f"updated {track} clip {cid}")
                        break
            elif kind == "set_style":
                from_preset = op.get("preset")
                if from_preset:
                    p["style"] = {"preset": from_preset, "_preset": True}
                for k, v in op.items():
                    if k in STYLE_KEYS and k != "preset":
                        p["style"][k] = v
                log.append("changed caption style: " + ", ".join(f"{k}={v}" for k, v in op.items() if k != "op"))
            elif kind == "captions":
                p["captions"] = {"enabled": bool(op.get("enabled", True))}
                log.append("captions " + ("on" if p["captions"]["enabled"] else "off"))
            elif kind == "main_volume":
                p["mainVolume"] = max(0.0, min(2.0, float(op.get("value", 1))))
                log.append(f"main volume {p['mainVolume']:.2f}")
            else:
                log.append(f"skipped unknown operation “{kind}”")
        except (KeyError, ValueError, TypeError, RuntimeError, OSError, ImportError, subprocess.SubprocessError) as e:
            log.append(f"skipped {kind}: {e}")
    return p, log


def _summary(project):
    lines = []
    for track in ("main", "broll", "audio"):
        for c in sorted(project["tracks"][track], key=lambda c: c["start"]):
            extra = f" fit={c.get('fit')}" if track == "broll" else f" vol={c.get('volume', 1)}" if track == "audio" else ""
            lines.append(f"{track} id={c['id']} media={c['media']} timeline {c['start']:.2f}-{_end(c):.2f}s "
                         f"(source {c['in']:.2f}-{c['out']:.2f}){extra}")
    for x in project["tracks"]["text"]:
        lines.append(f"text id={x['id']} “{x['text']}” {x['start']:.2f}-{x['start'] + x['dur']:.2f}s y={x.get('y', 14)}%")
    style = {k: v for k, v in project.get("style", {}).items() if k in STYLE_KEYS}
    lines.append("caption style: " + json.dumps(style))
    lines.append(f"captions enabled: {project.get('captions', {}).get('enabled', True)}; main volume {project.get('mainVolume', 1)}")
    return "\n".join(lines) or "(empty timeline)"


def run(project, message, history, transcripts, media, fonts, presets):
    words = timeline_words(project, transcripts)
    wtext = " ".join(f"[{w['s']:.1f}] {w['w']}" for w in words)[:400000] or "(no captions yet: press Captions on the video)"
    mtext = "\n".join(f"- {m['name']} ({m['kind']}{', %.1fs' % m['duration'] if m.get('duration') else ''})" for m in media) or "(none)"
    htext = "\n".join(f"{h['role']}: {h['text']}" for h in history[-8:]) or "(start)"
    W, H = project.get("width", 1080), project.get("height", 1920)
    fmt = f"{'YouTube 16:9' if W > H else 'square 1:1' if W == H else 'a vertical 9:16 reel'} ({W}x{H})"
    _, options, sound, _ = studio()
    prompt = PROMPT.format(moods="|".join(sound.MOODS), sounds="|".join(sound.ROLES), voices="|".join(options.VOICES), looks="|".join(options.THEMES), fmt=fmt, project=_summary(project), media=mtext, words=wtext, history=htext, message=message,
                           fonts=", ".join(fonts), presets=", ".join(presets))
    out = _ask(prompt)
    ops = out.get("ops") or []
    made, files = [], []
    new, log = apply_ops(project, ops, transcripts, {m["name"] for m in media}, made, files)
    return {"reply": out.get("reply", ""), "ops": ops, "log": log, "project": new, "changed": new != project, "made": made, "files": files}
