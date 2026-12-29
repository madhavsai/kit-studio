"""Turns approved videos into MP4s, one at a time, in the background. Every step is saved, so Resume never repeats work.

videos/<video>/script.json            the English words and diagrams (shared by every language)
videos/<video>/<lang>/status.json     where that language's video has got to
videos/<video>/<lang>/video.mp4 ...   the result, its subtitles and one picture per scene (slides)"""
import base64
import concurrent.futures
import contextlib
import hashlib
import itertools
import json
import os
import queue
import subprocess
import threading
import time
import traceback
import wave

import numpy as np

import core
import diagrams
import options
import script as words
import sound
import voice
from reader import excerpt

LEAD, THINK = 0.45, 3.0                                   # before the first word; to answer a quiz question
TAIL = {"title": 0.7, "points": 1.0, "diagram": 1.6, "quiz": 1.4}

_jobs, _stop, _now, _turn = queue.PriorityQueue(), set(), None, itertools.count()


# ---------------------------------------------------------------- status
def vdir(kid, vid):
    return core.kit_dir(kid) / "videos" / vid


def status(kid, vid, lang):
    return core.load(vdir(kid, vid) / lang / "status.json", {"state": "none"})


def set_status(kid, vid, lang, **kw):
    with core.lock(kid):
        s = status(kid, vid, lang) | kw | {"at": time.time()}
        core.save(vdir(kid, vid) / lang / "status.json", s)
    return s


def add(kid, vid, lang, first=False, **kw):
    """Queue a video (again); `first` goes ahead of new ones. Nothing happens if it's already waiting or being made."""
    with core.lock(kid):
        if status(kid, vid, lang)["state"] in ("queued", "working"):
            return
        _stop.discard((kid, vid, lang))
        set_status(kid, vid, lang, state="queued", step="Waiting its turn", pct=0, error=None, **kw)
    _jobs.put((not first, next(_turn), (kid, vid, lang)))


def stop(kid, vid, lang):
    _stop.add((kid, vid, lang))
    with core.lock(kid):
        if status(kid, vid, lang)["state"] == "queued":
            set_status(kid, vid, lang, state="stopped", step="Stopped")


def busy(kid):
    return any(status(kid, v.name, l.name)["state"] in ("queued", "working")
               for v in (core.kit_dir(kid) / "videos").glob("*") if v.is_dir() for l in v.iterdir() if l.is_dir())


def recover():
    """After a restart nothing is running: say so instead of showing a progress bar that never moves."""
    for f in core.KITS.glob("*/videos/*/*/status.json"):
        s = core.load(f)
        if s.get("state") in ("queued", "working"):
            core.save(f, s | {"state": "stopped", "step": "Kit Studio was closed while this was being made. Press Resume."})


# ---------------------------------------------------------------- the steps
def spec_hash(spec, kit):
    if kit["settings"].get("kind"):                       # the plan decides; changed settings never throw away a script you corrected
        return hashlib.sha1(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:12]
    return hashlib.sha1(json.dumps([spec, kit["settings"].get("audience"), kit["settings"].get("depth")], sort_keys=True).encode()).hexdigest()[:12]


def find_spec(kit, vid):
    cur = kit["approved"]["curriculum"]
    for form in ("long", "short"):
        for v in cur[form]:
            if v["id"] == vid:
                return form, v
    raise RuntimeError("This video is no longer in the approved plan.")


def make_script(kid, vid, say, kit=None):
    """The words, then their diagrams. Reuses whatever is already done."""
    kit, path = kit or core.get_kit(kid), vdir(kid, vid) / "script.json"
    form, spec = find_spec(kit, vid)
    pages = core.load(core.kit_dir(kid) / "pages.json")["pages"]
    source, sh = excerpt(pages, spec["pages"]), spec_hash(spec, kit)
    s = core.load(path)
    if not s or s.get("spec_hash") != sh:
        say("Writing the script", 4)
        def measure(scenes):
            say("Reading it aloud to check the length", 7)
            return timeline(scenes, voice.speak([b["say"] for x in scenes for b in x["beats"]], "en", core.kit_dir(kid) / "voice", **speaker(kit["settings"])), kit["settings"])[1]
        scenes = words.write(spec, form, kit, source, measure)
        s = {"spec_hash": sh, "form": form, "title": spec["title"], "pages": spec["pages"], "scenes": scenes, "checked": False}
        core.save(path, s)
    if not s["checked"]:
        say("Checking the facts against your material", 10)
        s["fixed"], s["outside"] = words.check(s["scenes"], source)
        s["checked"] = True
        core.save(path, s)
    draw(kid, vid, s, source, say)
    return s


def draw(kid, vid, s, source, say):
    path, vertical = vdir(kid, vid) / "script.json", s["form"] == "short"
    todo = [x for x in s["scenes"] if x["kind"] == "diagram" and not x.get("diagram")]
    total = sum(1 for x in s["scenes"] if x["kind"] == "diagram")
    if todo:
        say(f"Drawing the diagrams ({total - len(todo)} of {total})", 15)
        with concurrent.futures.ThreadPoolExecutor(3) as ex:
            def one(x):
                fb = x.pop("picture_feedback", None)
                old = x.pop("old_diagram", None)
                return diagrams.draw_scene(x, s["title"], source, vertical, old if fb else None, ["THE REVIEWER SAID: " + fb] if fb and old else None)
            futs, err = {ex.submit(one, x): x for x in todo}, None
            for k, f in enumerate(concurrent.futures.as_completed(futs)):
                try:
                    futs[f]["diagram"] = f.result()
                    s["reviewed"] = False
                    core.save(path, s)
                    say(f"Drawing the diagrams ({total - len(todo) + k + 1} of {total})", 15 + 25 * (k + 1) / len(todo))
                except Exception as e:
                    err = e
            if err:
                raise err
    if not s.get("reviewed"):
        say("An expert check of every diagram", 42)
        errors = diagrams.review_scenes(s["scenes"], source)
        for i, probs in errors.items():
            say(f'Correcting the diagram for "{s["scenes"][i]["title"]}"', 46)
            s["scenes"][i]["diagram"] = diagrams.draw_scene(s["scenes"][i], s["title"], source, vertical, s["scenes"][i]["diagram"], probs)
        s["corrected"] = {str(i): [p.replace("TECHNICAL ERROR: ", "") for p in ps] for i, ps in errors.items()}
        s["reviewed"] = True
        core.save(path, s)


def speaker(s):
    return {"voice": options.get(s, "voice"), "speed": options.get(s, "speed")}


def timeline(scenes, files, s_):
    """When every scene, beat and word starts, and the whole narration as one track."""
    t, k, out, track = 0.0, 0, [], []
    gap, FPS = options.PAUSES[options.get(s_, "pause")], 30
    for s in scenes:
        at, beats = LEAD, []
        sound = []
        for b in s["beats"]:
            a = voice.read(files[k]); k += 1
            d = len(a) / voice.RATE
            beats.append({"say": b["say"], "t0": round(at, 3), "t1": round(at + d, 3),
                          "words": [[w, round(at + x, 3), round(at + y, 3)] for w, x, y in voice.times(files[k - 1], b["say"], d)]})
            sound.append((at, a))
            at += d + (THINK if s["kind"] == "quiz" and len(beats) == 1 else gap)
        dur = round((at - gap + TAIL[s["kind"]]) * FPS) / FPS
        buf = np.zeros(round(dur * voice.RATE), np.int16)
        for a0, a in sound:
            i = int(a0 * voice.RATE)
            buf[i:i + len(a)] = a[: len(buf) - i]
        track.append(buf)
        out.append({k2: s[k2] for k2 in ("kind", "title", "sub", "points", "answer", "diagram", "fx") if k2 in s} | {"start": round(t, 4), "dur": dur, "beats": beats})
        t += dur
    return out, round(t, 4), np.concatenate(track)


def vtt(scenes):
    stamp = lambda x: f"{int(x // 3600):02}:{int(x // 60) % 60:02}:{x % 60:06.3f}"
    rows = [f"{stamp(s['start'] + b['t0'])} --> {stamp(s['start'] + b['t1'])}\n{b['say']}\n" for s in scenes for b in s["beats"]]
    return "WEBVTT\n\n" + "\n".join(rows)


def settings(kit, kid, vid):
    """The project's settings, with what was changed for this one video on top."""
    return kit["settings"] | core.load(vdir(kid, vid) / "own.json", {})


@contextlib.contextmanager
def stage(w, h, scale=1):
    """The page that draws, ready to be used."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page, errors = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale), []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{core.PORT}/stage.html", wait_until="networkidle")
            yield page
            if errors:
                raise RuntimeError("A scene could not be drawn: " + errors[0][:200])
        finally:
            browser.close()


def _ffmpeg(args, wrong):
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(f"{wrong}: {r.stderr[-300:]}")


def picture(folder, data, say):
    """The silent picture, drawn by a few browsers at once and joined. Kept, so a change of music or effects never draws it again."""
    seen = data | {"scenes": [{k: v for k, v in x.items() if k != "fx"} for x in data["scenes"]]}
    key = hashlib.sha1(json.dumps([seen, DRAWN], sort_keys=True).encode()).hexdigest()
    out, note = folder / "picture.mp4", core.load(folder / "picture.json", {})
    if out.exists() and note.get("key") == key:
        return note["small"]
    fps, size = data["fps"], (1080, 1920) if data["fmt"] == "9x16" else (1920, 1080)
    frames = round(data["total"] * fps)
    n = max(1, min(4, frames // 150))
    cuts, done, stop, info = [round(frames * i / n) for i in range(n + 1)], [0] * n, threading.Event(), {}
    (folder / "slides").mkdir(exist_ok=True)
    for f in (folder / "slides").glob("*.jpg"):
        f.unlink()

    def part(i):
        f = folder / f"part{i}.mp4"
        with stage(*size, options.QUALITY[data["quality"]]) as page:
            got = page.evaluate("d => stage.load(d)", data)
            if not i:
                info["small"] = got["notes"]
            ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264",
                                   "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-video_track_timescale", "15360", str(f)],
                                  stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                last = jpg = None
                for k in range(cuts[i], cuts[i + 1]):
                    if stop.is_set():
                        raise core.Stopped()
                    key = page.evaluate(f"stage.frame({k / fps:.4f})")
                    if key != last:
                        jpg, last = page.screenshot(type="jpeg", quality=93), key
                    ff.stdin.write(jpg)
                    done[i] += 1
                ff.stdin.close()
                msg = ff.stderr.read().decode("utf-8", "replace")
                if ff.wait():
                    raise RuntimeError("The video could not be put together: " + msg[-200:])
                if not i:
                    for k in range(len(data["scenes"])):
                        page.evaluate(f"stage.still({k})")
                        page.screenshot(type="jpeg", quality=90, scale="css", path=str(folder / "slides" / f"{k:02}.jpg"))
            finally:
                if ff.poll() is None:
                    ff.kill()
                    ff.wait()
        return f
    with concurrent.futures.ThreadPoolExecutor(n) as ex:
        jobs = [ex.submit(part, i) for i in range(n)]
        try:
            while not all(j.done() for j in jobs):
                if any(j.done() and j.exception() for j in jobs):
                    break
                say(f"Drawing the video ({int(sum(done) / fps)} of {int(data['total'])} seconds)", 62 + 33 * sum(done) / frames)
                time.sleep(0.5)
            bad = next((j.exception() for j in jobs if j.done() and j.exception()), None)
            if bad:
                raise bad
        except BaseException:
            stop.set()
            raise
        parts = [j.result() for j in jobs]
    listing = folder / "parts.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    tmp = folder / "picture.making.mp4"
    _ffmpeg(["-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", tmp], "The parts could not be joined")
    core_replace(tmp, out)
    for f in [*parts, listing]:
        f.unlink(missing_ok=True)
    core.save(folder / "picture.json", {"key": key, "small": info["small"]})
    return info["small"]


DRAWN = 2                                                # raise this when the drawing code changes, so old pictures are drawn again


def mix(kid, vid, folder, data, track, s):
    """Voice, music and effects under the picture."""
    wav, bed, tmp = folder / "voice.wav", folder / "bed.wav", folder / "making.mp4"
    voice._write(wav, track)
    total, buf = data["total"], np.zeros((round(data["total"] * sound.RATE), 2), np.float32)
    source = options.get(s, "music")
    if source.startswith("file:"):
        source = core.kit_dir(kid) / "files" / source[5:]
        if not source.exists():
            raise RuntimeError(f"The music file {source.name} is gone. Choose other music.")
    if source != "none":
        tune = sound.music(source, total, core.DATA / "music", options.get(s, "music_volume"))[: len(buf)]
        buf[: len(tune)] += tune                             # it can be a sample shorter than the video
    sound.place(buf, sound.cues(data["scenes"], options.get(s, "fx")))
    with wave.open(str(bed), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sound.RATE)
        w.writeframes((np.clip(buf, -1, 1) * 32767).astype("<i2").tobytes())
    _ffmpeg(["-i", folder / "picture.mp4", "-i", wav, "-i", bed, "-filter_complex",
             f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample={sound.RATE},aformat=channel_layouts=stereo[v];[v][2:a]amix=inputs=2:normalize=0:duration=longest,alimiter=limit=0.89:level=0[a]",
             "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", tmp], "The sound could not be added")
    got = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(tmp)],
                               capture_output=True, text=True).stdout.strip() or 0)
    if abs(got - total) > 1:
        raise RuntimeError(f"The finished video is {got:.0f} seconds long but should be {total:.0f}.")
    core_replace(tmp, folder / "video.mp4")
    wav.unlink(missing_ok=True); bed.unlink(missing_ok=True)


def data_uri(f):
    kind = {".png": "png", ".webp": "webp"}.get(f.suffix.lower(), "jpeg")
    return f"data:image/{kind};base64," + base64.b64encode(f.read_bytes()).decode()


def thumbnail(kid, vid):
    """thumb.json (a few words, and a scene's diagram or a picture of yours) -> thumb.jpg."""
    kit, folder = core.get_kit(kid), vdir(kid, vid)
    t, s, o = core.load(folder / "thumb.json"), core.load(folder / "script.json"), settings(kit, kid, vid)
    d = {"fmt": "9x16" if s["form"] == "short" else "16x9", "theme": t.get("theme") or o.get("theme", "light"), "accent": options.get(o, "accent"),
         "marker": t.get("marker") or options.get(o, "marker"), "title": t["title"], "highlight": t.get("highlight", ""), "sub": t.get("sub", "")}
    pic = core.kit_dir(kid) / "files" / str(t.get("image") or "-")
    n = t.get("scene")
    if pic.is_file():
        d["image"] = data_uri(pic)
    elif isinstance(n, int) and 0 <= n < len(s["scenes"]) and s["scenes"][n].get("diagram"):
        d["diagram"] = s["scenes"][n]["diagram"]
    with stage(*((1080, 1920) if s["form"] == "short" else (1920, 1080))) as page:
        page.evaluate("d => stage.thumb(d)", d)
        page.screenshot(type="jpeg", quality=92, path=str(folder / "thumb.new.jpg"))
    core_replace(folder / "thumb.new.jpg", folder / "thumb.jpg")


def core_replace(a, b):
    for _ in range(40):                                   # the old video may be playing in the browser
        try:
            return a.replace(b)
        except PermissionError:
            time.sleep(0.25)
    raise RuntimeError("The old video is open in another program. Close it and press Resume.")


def make(kid, vid, lang):
    def say(step, pct):
        if (kid, vid, lang) in _stop:
            raise core.Stopped()
        set_status(kid, vid, lang, state="working", step=step, pct=round(pct))
    say("Starting", 1)
    kit = core.get_kit(kid)
    o = kit["settings"] = settings(kit, kid, vid)
    s = make_script(kid, vid, say, kit)
    scenes = s["scenes"]
    if lang != "en":
        say(f"Translating to {core.LANGS[lang]}", 50)
        tm = words.translate(kid, lang, [x for sc in scenes for x in words.strings(sc)], kit["settings"].get("keep_english", ""))
        scenes = words.localize(scenes, tm)
    st = status(kid, vid, lang)
    if st.get("check_script") and not st.get("script_ok"):
        return set_status(kid, vid, lang, state="check", step="Read the script, then make the video", pct=55)
    say("Recording the voice", 55)
    files = voice.speak([b["say"] for sc in scenes for b in sc["beats"]], lang, core.kit_dir(kid) / "voice",
                        lambda a, b: say("Recording the voice", 55 + 6 * a / max(1, b)), **speaker(o))
    timed, total, track = timeline(scenes, files, o)
    logo = core.kit_dir(kid) / "files" / "logo.png"
    data = {"fmt": "9x16" if s["form"] == "short" else "16x9", "theme": o.get("theme", "light"), "lang": lang, "total": total, "scenes": timed,
            "fps": options.get(o, "fps"), "quality": options.get(o, "quality"), "captions": options.captions(o, s["form"]),
            "accent": options.get(o, "accent"), "marker": options.get(o, "marker"), "handle": options.get(o, "handle"),
            "logo": data_uri(logo) if options.get(o, "logo") and logo.exists() else ""}
    folder = vdir(kid, vid) / lang
    say("Drawing the video", 62)
    small = picture(folder, data, say)
    say("Adding music and sound effects" if options.get(o, "music") != "none" or options.get(o, "fx") != "off" else "Adding the voice", 96)
    mix(kid, vid, folder, data, track, o)
    (folder / "subtitles.vtt").write_text(vtt(timed), encoding="utf-8")
    core.save(folder / "timeline.json", {"total": total, "captions": data["captions"], "scenes": [
        {"start": x["start"], "dur": x["dur"], "title": x["title"], "words": [[w, round(x["start"] + a, 3), round(x["start"] + b, 3)] for q in x["beats"] for w, a, b in q["words"]]}
        for x in timed]})
    set_status(kid, vid, lang, state="done", step="Ready", pct=100, seconds=round(total), small_text=small, stale=False, made=time.time())


def _work():
    global _now
    while True:
        job = _jobs.get()[2]
        kid, vid, lang = job
        try:
            if job in _stop or status(kid, vid, lang)["state"] != "queued":
                continue
            _now = job
            make(*job)
        except core.Stopped:
            set_status(*job, state="stopped", step="Stopped")
        except core.Quota as e:
            set_status(*job, state="error", step="Paused", error=str(e), quota=True)
        except KeyError:
            pass                                          # the kit was deleted meanwhile
        except Exception as e:
            traceback.print_exc()
            set_status(*job, state="error", step="Something went wrong", error=str(e)[:400])
        finally:
            _now = None
            _stop.discard(job)


def start():
    recover()
    threading.Thread(target=_work, daemon=True).start()
