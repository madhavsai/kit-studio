"""Export a project to MP4 (the project's size: 1080x1920 reel, 1920x1080 YouTube or 1080x1080; 30 fps, H.264 + AAC).

Two layers, composited by ffmpeg:
  1. video and audio: main-track clips, then B-roll on top (full frame or picture-in-picture),
     plus the audio track (music / voice-over), all cut and placed with one ffmpeg filter graph;
  2. captions and text: headless Chromium opens /overlay, the same composition.js the preview
     uses, and screenshots each frame with a transparent background. Frames whose picture didn't
     change (same caption page, same highlighted word) are reused, so this is fast.
"""
import os
import shutil
import subprocess
import json
import subprocess as _sp
import tempfile
import time
from urllib.parse import quote
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("EDITOR_DATA", HERE / "data"))
MEDIA = DATA / "media"
EXPORTS = DATA / "exports"
BASE_URL = os.environ.get("EDITOR_URL", "http://127.0.0.1:8070")
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
FPS = 30


def pip_box(W, H):
    """Picture-in-picture placement; mirrors pipBox() in static/composition.js."""
    if W > H:
        w, h = round(W * 0.42), round(H * 0.42)
        return W - w - round(W * 0.035), round(H * 0.06), w, h
    if W == H:
        w, h = round(W * 0.8), round(H * 0.56)
        return round((W - w) / 2), round(H * 0.06), w, h
    w, h = round(W * 0.889), round(H * 0.573)
    return round((W - w) / 2), round(H * 0.0885), w, h


def _end(c):
    return c["start"] + (c["out"] - c["in"])


def duration(proj):
    t = proj["tracks"]
    ends = [_end(c) for k in ("main", "broll", "audio") for c in t.get(k, [])]
    ends += [x["start"] + x["dur"] for x in t.get("text", [])]
    return max(ends or [0])


def has_audio(path: Path) -> bool:
    try:
        out = _sp.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                       "-of", "json", str(path)], capture_output=True, text=True, timeout=30).stdout
        return bool(json.loads(out or '{}').get("streams"))
    except Exception:
        return False


def overlay_frames(proj, name, total, folder: Path, progress):
    W, H = int(proj.get("width", 1080)), int(proj.get("height", 1920))
    """PNG per frame from the shared composition. Returns False if there is nothing to draw."""
    has_caps = proj.get("captions", {}).get("enabled", True) and proj["tracks"].get("main")
    if not has_caps and not proj["tracks"].get("text"):
        return False
    from playwright.sync_api import sync_playwright
    n = int(round(total * FPS))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H})
        page.goto(f"{BASE_URL}/overlay?project={quote(name)}")
        page.evaluate("window.ready")
        last_key, last_file = None, None
        for i in range(n):
            key = page.evaluate(f"window.renderAt({i / FPS})")
            out = folder / f"{i:06d}.png"
            if key == last_key and last_file:
                try:
                    os.link(last_file, out)
                except OSError:
                    shutil.copy(last_file, out)
            else:
                page.screenshot(path=str(out), omit_background=True)
                last_key, last_file = key, out
            if i % 60 == 0:
                progress(10 + int(50 * i / max(n, 1)), f"drawing captions {i}/{n} frames")
        browser.close()
    return True


def export(proj: dict, name: str, progress=lambda p, m: None) -> Path:
    total = duration(proj)
    W, H = int(proj.get("width", 1080)), int(proj.get("height", 1920))
    px, py, pw, ph = pip_box(W, H)
    if total <= 0:
        raise ValueError("The timeline is empty: drag a clip onto the Main track first.")
    t = proj["tracks"]
    progress(5, "preparing")
    tmp = Path(tempfile.mkdtemp(prefix="reel-export-"))
    try:
        has_overlay = overlay_frames(proj, name, total, tmp, progress)
        args, filters = ["ffmpeg", "-y", "-loglevel", "error"], []
        inputs = 0

        def add_input(path, image=False, dur=None, sequence=False):
            nonlocal inputs
            if image:
                args.extend(["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}"])
            if sequence:
                args.extend(["-framerate", str(FPS)])
            args.extend(["-i", str(path)])
            inputs += 1
            return inputs - 1

        filters.append(f"color=c=black:s={W}x{H}:r={FPS}:d={total:.3f}[v0]")
        cur, vn, audio_labels = "v0", 0, []
        main_vol = float(proj.get("mainVolume", 1.0))
        for track in ("main", "broll"):
            for c in t.get(track, []):
                src = MEDIA / c["media"]
                if not src.exists():
                    raise FileNotFoundError(f"missing media: {c['media']}")
                dur = c["out"] - c["in"]
                is_img = src.suffix.lower() in IMAGE_EXT
                idx = add_input(src, image=is_img, dur=dur)
                pip = track == "broll" and c.get("fit") == "pip"
                trim = "" if is_img else f"trim=start={c['in']:.3f}:end={c['out']:.3f},"
                size = (f"scale={pw}:{ph}:force_original_aspect_ratio=decrease" if pip
                        else f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}")
                filters.append(f"[{idx}:v]{trim}setpts=PTS-STARTPTS+{c['start']:.3f}/TB,fps={FPS},{size},setsar=1[c{vn}]")
                pos = f"x={px}+({pw}-w)/2:y={py}+({ph}-h)/2" if pip else "x=0:y=0"
                end = c["start"] + dur
                filters.append(f"[{cur}][c{vn}]overlay={pos}:enable='between(t,{c['start']:.3f},{end:.3f})':eof_action=pass[v{vn + 1}]")
                cur, vn = f"v{vn + 1}", vn + 1
                if track == "main" and not is_img and has_audio(src):
                    vol = main_vol * float(c.get("volume", 1.0))
                    ms = int(c["start"] * 1000)
                    filters.append(f"[{idx}:a]atrim=start={c['in']:.3f}:end={c['out']:.3f},asetpts=PTS-STARTPTS,"
                                   f"volume={vol:.2f},adelay={ms}|{ms}[a{len(audio_labels)}]")
                    audio_labels.append(f"a{len(audio_labels)}")
        for c in t.get("audio", []):
            if not has_audio(MEDIA / c["media"]):
                continue                      # a silent file on the Audio track adds nothing
            idx = add_input(MEDIA / c["media"])
            ms = int(c["start"] * 1000)
            filters.append(f"[{idx}:a]atrim=start={c['in']:.3f}:end={c['out']:.3f},asetpts=PTS-STARTPTS,"
                           f"volume={float(c.get('volume', 0.6)):.2f},adelay={ms}|{ms}[a{len(audio_labels)}]")
            audio_labels.append(f"a{len(audio_labels)}")
        if has_overlay:
            idx = add_input(tmp / "%06d.png", sequence=True)
            filters.append(f"[{cur}][{idx}:v]overlay=0:0:eof_action=pass[vov]")
            cur = "vov"
        filters.append(f"[{cur}]format=yuv420p[vout]")
        if audio_labels:
            filters.append("".join(f"[{a}]" for a in audio_labels) +
                           f"amix=inputs={len(audio_labels)}:normalize=0:duration=longest,alimiter=limit=0.89,apad[aout]")
        else:
            filters.append("anullsrc=r=48000:cl=stereo[aout]")
        out = EXPORTS / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
        args += ["-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", str(FPS),
                 "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]
        progress(65, "encoding video")
        r = subprocess.run(args, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("ffmpeg failed: " + r.stderr[-1500:])
        progress(100, "done")
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
