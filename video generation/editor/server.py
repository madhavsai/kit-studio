"""Reel Editor - local web video editor (phase 1).

    cd "video generation/editor"
    python -m uvicorn server:app --port 8070
    open http://localhost:8070

Media you drop on the page is copied into data/media/. Projects are JSON in data/projects/.
Captions come from faster-whisper word timings (data/transcripts/). Export renders with ffmpeg,
and the caption layer is drawn by the same composition.js the preview uses (see render.py).
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

os.environ.pop("SSL_CERT_FILE", None)   # broken by this machine's conda activation scripts

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("EDITOR_DATA", HERE / "data"))      # a copy, for testing
MEDIA, PROJECTS, TRANSCRIPTS, EXPORTS, THUMBS = (DATA / d for d in ("media", "projects", "transcripts", "exports", "thumbs"))
for d in (MEDIA, PROJECTS, TRANSCRIPTS, EXPORTS, THUMBS):
    d.mkdir(parents=True, exist_ok=True)

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
SAFE = re.compile(r"^[\w.\- ]+$")

app = FastAPI(title="Reel Factory")
JOBS: dict = {}


@app.middleware("http")
async def no_stale_code(request, call_next):
    """The editor's own HTML/JS/CSS must never come from the browser cache: an old cached
    stylesheet once hid the chat agent. Media files keep normal caching."""
    resp = await call_next(request)
    if not re.search(r"^(/editor)?/(media|exports|thumbs)/", request.url.path):
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
    return resp


def _safe_name(name: str) -> str:
    name = Path(name).name
    if not SAFE.match(name) or name.startswith("."):
        raise HTTPException(400, "bad file name")
    return name


def probe(path: Path) -> dict:
    ext = path.suffix.lower()
    kind = "video" if ext in VIDEO_EXT else "image" if ext in IMAGE_EXT else "audio" if ext in AUDIO_EXT else "other"
    meta = {"name": path.name, "kind": kind, "size": path.stat().st_size}
    if kind == "image":
        meta.update(duration=None, has_audio=False)
        return meta
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                             capture_output=True, text=True, timeout=60).stdout
        info = json.loads(out or "{}")
    except Exception:
        info = {}
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    meta["duration"] = round(float(info.get("format", {}).get("duration", 0) or 0), 3)
    meta["has_audio"] = any(s.get("codec_type") == "audio" for s in streams)
    if v:
        meta["width"], meta["height"] = v.get("width"), v.get("height")
    return meta


def thumbnail(path: Path, meta: dict):
    if meta["kind"] != "video":
        return
    out = THUMBS / (path.name + ".jpg")
    if not out.exists():
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(min(1.0, (meta.get("duration") or 0) / 3)),
                        "-i", str(path), "-frames:v", "1", "-vf", "scale=240:-2", str(out)], timeout=60)


# ------------------------------------------------------------------ media

@app.get("/api/media")
def list_media():
    out = []
    for p in sorted(MEDIA.iterdir(), key=lambda p: -p.stat().st_mtime):
        if p.is_file():
            cache = p.with_name(p.name + ".meta.json")
            if p.name.endswith(".meta.json"):
                continue
            meta = json.loads(cache.read_text()) if cache.exists() else probe(p)
            if not cache.exists():
                cache.write_text(json.dumps(meta))
            meta["thumb"] = f"thumbs/{p.name}.jpg" if (THUMBS / (p.name + ".jpg")).exists() else None
            meta["transcribed"] = (TRANSCRIPTS / (p.name + ".json")).exists()
            out.append(meta)
    return out


@app.post("/api/media")
async def upload(file: UploadFile = File(...)):
    name = re.sub(r"[^\w.\- ]", "_", Path(file.filename or "clip").name)[:120] or "clip"
    dest = MEDIA / name
    stem, ext, i = dest.stem, dest.suffix, 1
    while dest.exists():
        dest = MEDIA / f"{stem}-{i}{ext}"
        i += 1
    if dest.suffix.lower() not in VIDEO_EXT | IMAGE_EXT | AUDIO_EXT:
        raise HTTPException(400, "unsupported file type " + dest.suffix)
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    meta = probe(dest)
    dest.with_name(dest.name + ".meta.json").write_text(json.dumps(meta))
    thumbnail(dest, meta)
    return meta


def _ranged(path: Path, request: Request, media_type: str):
    size = path.stat().st_size
    rng = request.headers.get("range")
    if not rng:
        return FileResponse(path, media_type=media_type, headers={"Accept-Ranges": "bytes"})
    m = re.match(r"bytes=(\d*)-(\d*)", rng)
    start = int(m.group(1)) if m and m.group(1) else 0
    end = int(m.group(2)) if m and m.group(2) else size - 1
    end = min(end, size - 1)
    if start > end:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})

    def chunks():
        with path.open("rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                data = f.read(min(1 << 20, left))
                if not data:
                    break
                left -= len(data)
                yield data

    return StreamingResponse(chunks(), status_code=206, media_type=media_type, headers={
        "Content-Range": f"bytes {start}-{end}/{size}", "Accept-Ranges": "bytes",
        "Content-Length": str(end - start + 1)})


TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
         ".mkv": "video/x-matroska", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4",
         ".aac": "audio/aac", ".ogg": "audio/ogg", ".flac": "audio/flac", ".png": "image/png",
         ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}


@app.get("/media/{name}")
def media_file(name: str, request: Request):
    p = MEDIA / _safe_name(name)
    if not p.is_file():
        raise HTTPException(404)
    return _ranged(p, request, TYPES.get(p.suffix.lower(), "application/octet-stream"))


@app.get("/exports/{name}")
def export_file(name: str, request: Request):
    p = EXPORTS / _safe_name(name)
    if not p.is_file():
        raise HTTPException(404)
    return _ranged(p, request, TYPES.get(p.suffix.lower(), "video/mp4"))


# ------------------------------------------------------------------ captions

_whisper = {}
_whisper_lock = threading.Lock()


@app.post("/api/transcribe/{name}")
def transcribe(name: str, model: str = "small", language: str = ""):
    p = MEDIA / _safe_name(name)
    if not p.is_file():
        raise HTTPException(404)
    cache = TRANSCRIPTS / (p.name + ".json")
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    from faster_whisper import WhisperModel
    with _whisper_lock:
        if model not in _whisper:
            _whisper[model] = WhisperModel(model, device="cuda", compute_type="float16")
        # faster-whisper's own decoder (PyAV) is broken on this machine, so decode with ffmpeg
        import numpy as np
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(p), "-ac", "1", "-ar", "16000",
                              "-f", "s16le", "-"], capture_output=True, timeout=600).stdout
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
        segs, info = _whisper[model].transcribe(audio, word_timestamps=True, language=language or None,
                                                vad_filter=True)
        words = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)}
                 for seg in segs for w in (seg.words or []) if w.word.strip()]
    out = {"media": p.name, "language": info.language, "words": words}
    cache.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


@app.get("/api/transcript/{name}")
def get_transcript(name: str):
    cache = TRANSCRIPTS / (_safe_name(name) + ".json")
    if not cache.exists():
        raise HTTPException(404)
    return json.loads(cache.read_text(encoding="utf-8"))


@app.put("/api/transcript/{name}")
async def put_transcript(name: str, request: Request):
    """Save caption text edits (fixed words) back to the transcript."""
    body = await request.json()
    cache = TRANSCRIPTS / (_safe_name(name) + ".json")
    if not cache.exists():
        raise HTTPException(404)
    data = json.loads(cache.read_text(encoding="utf-8"))
    data["words"] = [{"w": str(w["w"])[:60], "s": float(w["s"]), "e": float(w["e"])} for w in body.get("words", [])]
    cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


# ------------------------------------------------------------------ projects

@app.get("/api/projects")
def list_projects():
    return sorted(p.stem for p in PROJECTS.glob("*.json"))


@app.get("/api/project/{name}")
def get_project(name: str):
    p = PROJECTS / (_safe_name(name) + ".json")
    if not p.exists():
        raise HTTPException(404)
    return json.loads(p.read_text(encoding="utf-8"))


@app.put("/api/project/{name}")
async def save_project(name: str, request: Request):
    body = await request.json()
    p = PROJECTS / (_safe_name(name) + ".json")
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return {"ok": True, "saved": time.strftime("%H:%M:%S")}


# ------------------------------------------------------------------ export

@app.post("/api/export/{name}")
def start_export(name: str):
    import render
    proj = get_project(name)
    job = uuid.uuid4().hex[:10]
    JOBS[job] = {"state": "queued", "progress": 0, "message": "", "file": None}

    def run():
        try:
            JOBS[job]["state"] = "running"
            out = render.export(proj, name, lambda pct, msg: JOBS[job].update(progress=pct, message=msg))
            JOBS[job].update(state="done", progress=100, file=out.name, message="done")
        except Exception as e:  # report, don't crash the server
            JOBS[job].update(state="error", message=str(e)[-800:])

    threading.Thread(target=run, daemon=True).start()
    return {"job": job}


@app.get("/api/export-status/{job}")
def export_status(job: str):
    if job not in JOBS:
        raise HTTPException(404)
    return JOBS[job]


TRIBE_SCRIPT = HERE.parent / "tools" / "tribe_score.py"
SCORES = DATA / "scores"
SCORES.mkdir(exist_ok=True)


@app.post("/api/score/{name}")
def start_score(name: str):
    """Run TRIBE v2 (conda env "tribev2") on an exported video. Takes about a minute."""
    video = EXPORTS / _safe_name(name)
    if not video.is_file():
        raise HTTPException(404, "export not found")
    job = uuid.uuid4().hex[:10]
    JOBS[job] = {"state": "running", "progress": 10, "message": "loading TRIBE v2 on the GPU", "file": None}

    def run():
        env = {k: v for k, v in os.environ.items() if k != "SSL_CERT_FILE"}
        env.update(PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        r = subprocess.run(["conda", "run", "--no-capture-output", "-n", "tribev2", "python", str(TRIBE_SCRIPT),
                            str(video), "--out", str(SCORES)], capture_output=True, text=True, env=env,
                           cwd=str(Path.home()), shell=os.name == "nt")
        out = SCORES / (video.stem + ".tribe.json")
        if r.returncode == 0 and out.exists():
            JOBS[job].update(state="done", progress=100, file=out.name, message="done",
                             result=json.loads(out.read_text()))
        else:
            JOBS[job].update(state="error", message=(r.stderr or r.stdout)[-800:])

    threading.Thread(target=run, daemon=True).start()
    return {"job": job}


@app.get("/api/exports")
def list_exports():
    return [{"name": p.name, "score": (SCORES / (p.stem + ".tribe.json")).exists()}
            for p in sorted(EXPORTS.glob("*.mp4"), key=lambda p: -p.stat().st_mtime)]


@app.get("/api/score-result/{name}")
def score_result(name: str):
    p = SCORES / (Path(_safe_name(name)).stem + ".tribe.json")
    if not p.exists():
        raise HTTPException(404)
    return json.loads(p.read_text())


@app.post("/api/agent")
async def agent_chat(request: Request):
    """Chat editing agent. Returns a proposed project; the editor applies it only when the owner says so."""
    import agent
    body = await request.json()
    project, message = body.get("project"), str(body.get("message", "")).strip()[:2000]
    if not project or not message:
        raise HTTPException(400, "project and message are required")
    transcripts = {}
    for c in project.get("tracks", {}).get("main", []):
        f = TRANSCRIPTS / (Path(c["media"]).name + ".json")
        if f.exists():
            transcripts[c["media"]] = json.loads(f.read_text(encoding="utf-8"))
    try:
        return await run_in_threadpool(agent.run, project, message, body.get("history", []), transcripts,
                                       list_media(), body.get("fonts", []), body.get("presets", []))
    except Exception as e:
        raise HTTPException(502, str(e)[-600:])


@app.get("/api/factory")
def factory():
    return json.loads((HERE / "static" / "factory.json").read_text(encoding="utf-8"))


@app.get("/overlay")
def overlay_page():
    return FileResponse(HERE / "static" / "overlay.html")


@app.get("/")
def index():
    return FileResponse(HERE / "static" / "index.html")


app.mount("/thumbs", StaticFiles(directory=THUMBS), name="thumbs")
app.mount("/", StaticFiles(directory=HERE / "static"), name="static")
