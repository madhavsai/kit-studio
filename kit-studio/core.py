"""Shared pieces: paths, the Gemini client, and one folder of JSON per kit (data/kits/<id>/)."""
import json
import os
import queue
import re
import threading
import time
from pathlib import Path

os.environ.pop("SSL_CERT_FILE", None)          # broken by this machine's conda activation scripts

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("KIT_DATA", HERE / "data"))
KITS = DATA / "kits"
KITS.mkdir(parents=True, exist_ok=True)
PORT = int(os.environ.get("KIT_PORT", 8076))
KEY_FILE = HERE / ".env"                         # GEMINI_API_KEY=...  Without this file, the key of the AI Advisor project next door is read, never copied
if not KEY_FILE.exists():
    KEY_FILE = HERE.parent / "Gen ai applied" / "ai-advisor-back-end" / ".env"

# Judgement (curriculum, scripts, reviews) vs speed (drawing, translating labels). Each model has its own free quota,
# so when one runs out the next is tried.
SMART = ["gemini-3-flash-preview", "gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.1-flash-lite"]
FAST = ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-3.5-flash"]
TTS_MODEL = os.environ.get("KIT_TTS_MODEL", "gemini-3.8-flash-tts")

LANGS = {"en": "English", "hi": "Hindi", "te": "Telugu", "ta": "Tamil", "kn": "Kannada", "ml": "Malayalam",
         "mr": "Marathi", "bn": "Bengali", "gu": "Gujarati"}


class Quota(RuntimeError):
    """Every model's free daily quota is used up."""


class Stopped(RuntimeError):
    """The user pressed Stop."""


def env(name, default=None):
    if os.environ.get(name):
        return os.environ[name]
    if KEY_FILE.exists():
        m = re.search(rf"^{name}=(.+)$", KEY_FILE.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1).strip().strip('"')
    return default


_client, _client_lock = None, threading.Lock()


def gemini():
    global _client
    with _client_lock:
        if _client is None:
            from google import genai
            key = env("GEMINI_API_KEY")
            if not key:
                raise RuntimeError("No Gemini key found (put GEMINI_API_KEY=... in kit-studio/.env).")
            _client = genai.Client(api_key=key, http_options={"timeout": 180_000})
        return _client


_busy = {}                                        # model -> until when it is left alone because it was overloaded
_spent = {}                                       # model -> when its daily quota was seen to be used up


def call(models, contents, config, patience=25):
    """generate_content on the first model that answers. One that is slow gets company: after `patience` seconds the next is
    asked as well, and whichever answers first is used. Waits out per-minute limits and busy servers."""
    last = None
    for attempt in range(5):
        live = [m for m in models if time.time() - _spent.get(m, 0) > 3600]
        if not live:
            raise Quota("Today's free Gemini quota is used up. Press Resume tomorrow; everything finished so far is saved.")
        todo = [m for m in live if time.time() > _busy.get(m, 0)] or list(live)
        got, asked = queue.Queue(), {}                       # model -> when it was asked

        def one(m):
            try:
                got.put((m, gemini().models.generate_content(model=m, contents=contents, config=config), None))
            except Exception as e:
                got.put((m, None, e))
        while todo or asked:
            if todo:
                m = todo.pop(0)
                asked[m] = time.time()
                threading.Thread(target=one, args=(m,), daemon=True).start()
            try:
                m, answer, e = got.get(timeout=patience if todo else 200)
            except queue.Empty:
                if todo:
                    continue
                break
            asked.pop(m)
            if e is None:
                for slow, at in asked.items():
                    if time.time() - at >= patience:
                        _busy[slow] = time.time() + 300      # so the next calls don't wait for it again
                return answer
            last, text = e, str(e)
            if "PerDay" in text or "NOT_FOUND" in text:
                _spent[m] = time.time()
            elif not any(x in text for x in ("429", "RESOURCE_EXHAUSTED", "500", "502", "503", "504", "timed out", "timeout", "disconnected")):
                raise e
            elif not any(x in text for x in ("429", "RESOURCE_EXHAUSTED")):
                _busy[m] = time.time() + 300
        time.sleep(6 + 12 * attempt)
    raise RuntimeError(f"Gemini is not answering right now: {str(last)[:200]}")


def ask(prompt, models=None, temperature=0.3, max_tokens=30000):
    """A JSON answer. A cut-off or malformed answer is asked for again."""
    from google.genai import types
    cfg = types.GenerateContentConfig(temperature=temperature, response_mime_type="application/json", max_output_tokens=max_tokens)
    err = None
    for _ in range(3):
        text = (call(models or SMART, prompt, cfg).text or "").strip()
        try:
            return json.loads(re.sub(r"^```(?:json)?|```$", "", text).strip())
        except ValueError as e:
            err = e
    raise RuntimeError(f"Gemini returned a broken answer three times ({err}).")


# ---------------------------------------------------------------- storage
_locks, _locks_guard = {}, threading.Lock()


def lock(kid):
    with _locks_guard:
        return _locks.setdefault(kid, threading.RLock())


def load(path, default=None):
    for i in range(20):
        try:
            return json.loads(Path(path).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except PermissionError:                        # Windows: it's being replaced by another thread right now
            time.sleep(0.05)
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for i in range(20):                            # Windows: the file may be open for a moment in another thread
        try:
            return tmp.replace(path)
        except PermissionError:
            time.sleep(0.05)
    tmp.replace(path)


def kit_dir(kid):
    if not re.fullmatch(r"[a-z0-9-]{3,80}", kid or ""):
        raise KeyError(kid)
    d = KITS / kid
    if not (d / "kit.json").exists():
        raise KeyError(kid)
    return d


def get_kit(kid):
    return load(kit_dir(kid) / "kit.json")


def edit_kit(kid, fn):
    """Read, change and save kit.json without another thread getting in between."""
    with lock(kid):
        k = get_kit(kid)
        out = fn(k)
        save(kit_dir(kid) / "kit.json", k)
        return out if out is not None else k


def slug(s, n=40):
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")[:n].strip("-") or "kit"
