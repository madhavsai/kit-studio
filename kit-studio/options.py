"""Every setting a project can have: the three kinds of video, their defaults, safe limits, and how a setting is said to the writer.
Projects made before these settings existed have none of them, and `get` gives them the values they were made with."""
import json
import re

import core
import sound

LOOKS = json.loads((core.HERE / "static" / "looks.json").read_text(encoding="utf-8"))
_LIB = core.load(core.HERE / "static" / "style-looks.json", {"styles": {}, "same": {}})      # every style of the library, made by style_looks.py
OWN = set(LOOKS)                                                   # Kit Studio's own looks; the rest come from the library
LOOKS = _LIB["styles"] | LOOKS
THEMES = {k: v["name"] for k, v in LOOKS.items()}
CAPTIONS = {"off": "No captions", "plain": "Match the look", "hormozi": "Hormozi pop", "minimal": "Clean minimal", "neon": "Neon karaoke",
            "editorial": "Editorial serif", "boldbox": "Bold word box", "mono": "Mono tech"}
VOICES = {"af_heart": "Heart (woman, American, warm)", "af_bella": "Bella (woman, American, lively)", "af_sarah": "Sarah (woman, American, clear)",
          "am_michael": "Michael (man, American, calm)", "am_fenrir": "Fenrir (man, American, strong)", "am_puck": "Puck (man, American, upbeat)",
          "bf_emma": "Emma (woman, British)", "bm_george": "George (man, British)"}
PAUSES = {"short": 0.14, "normal": 0.28, "long": 0.5}                # seconds between spoken parts
DEPTHS = {"overview": "Overview", "standard": "Standard", "deep": "Deep"}
TONES = {"friendly": ("Friendly teacher", ""),
         "energetic": ("Energetic", "Lively and quick: short punchy sentences, strong verbs."),
         "calm": ("Calm expert", "Calm and precise: no hype, no exclamation marks."),
         "story": ("Story-led", "Tell it through one person with a real problem, and follow them from the problem to the solution."),
         "direct": ("Straight to the point", "Say the answer first, then the reason. No warm-up.")}
HOOKS = {"auto": ("Best for the topic", ""), "question": ("A question", "a question the viewer can't answer yet"),
         "mistake": ("A common mistake", "a mistake the viewer is probably making"), "surprise": ("A surprising fact", "a surprising fact that is true and in the material"),
         "result": ("The result first", "the end result, before how to get there"), "story": ("A short story", "one moment in a person's day where this goes wrong"),
         "claim": ("A bold claim", "a bold claim the video then proves")}
QUALITY = {720: 720 / 1080, 1080: 1, 2160: 2}

DEFAULTS = {"kind": None, "count": None, "seconds": 45, "each": 5, "modules": 1, "per_module": None, "promos": 0,
            "tone": "friendly", "hook": "auto", "cta": "", "recap": True, "quiz": False,
            "voice": "af_heart", "speed": 0.97, "pause": "normal", "theme": "light", "accent": "", "marker": "", "handle": "", "logo": False,
            "captions": "plain", "captions_wide": False, "music": "none", "music_volume": "normal", "fx": "off", "quality": 1080, "fps": 30, "topic": False}
KINDS = {"reel": {"count": 1, "seconds": 30, "pause": "short", "captions": "hormozi", "music": "upbeat", "fx": "normal", "recap": False, "depth": "overview"},
         "youtube": {"count": 1, "each": 8, "music": "warm", "music_volume": "quiet", "fx": "light", "recap": True, "depth": "standard"},
         "course": {"modules": 2, "per_module": 5, "each": 5, "promos": 0, "seconds": 30, "recap": True, "quiz": True, "depth": "standard"}}
LATER = ("audience", "depth", "tone", "hook", "cta", "recap", "quiz", "notes", "voice", "speed", "pause", "theme", "accent", "marker", "handle",
         "captions", "captions_wide", "music", "music_volume", "fx", "quality", "fps", "keep_english")   # what can still be changed once a project exists


def find_theme(v):
    """A look by its key, its number in the style library ("57" or "style 57") or its name."""
    if v in LOOKS:
        return v
    v = str(v or "").strip().lower()
    n = re.fullmatch(r"(?:style|number|no\.?|#)?\s*(\d{1,4})", v)
    if n:
        return next((k for k, x in LOOKS.items() if x.get("num") == int(n[1])), None)
    plain = lambda t: re.sub(r"^\d+\.\s*", "", t.lower())
    return next((k for k, x in sorted(LOOKS.items(), key=lambda i: i[0] not in OWN) if v and plain(x["name"]) == plain(v)), None)


def themes_for(said):
    """The looks to offer when a video is changed by prompt: our own, and the styles whose number or name was mentioned."""
    nums = {int(n) for n in re.findall(r"(?:styles?|looks?|number|no\.?|#)\s*#?(\d{1,4})", said.lower())}
    said = " " + re.sub(r"[^a-z0-9]+", " ", said.lower()) + " "
    common = {"style", "look", "video", "with", "from", "that", "this", "make", "more", "like", "into", "motion", "explainer", "reel", "change", "text", "word", "words", "the", "and"}
    hit = lambda x: x.get("num") in nums or any(f" {w} " in said for w in re.findall(r"[a-z0-9]{4,}", x["name"].lower()) if w not in common)
    return {k: x["name"] for k, x in LOOKS.items() if k in OWN or hit(x)}


def get(s, k):
    v = s.get(k)
    return DEFAULTS.get(k) if v is None else v


def clean(s):
    """Whatever the page sent, made safe."""
    def num(k, a, b, whole=True, d=None):
        try:
            v = min(b, max(a, float(s.get(k))))
        except (TypeError, ValueError):
            return d
        return round(v) if whole or v == int(v) else round(v, 2)
    pick = lambda k, among, d: s.get(k) if s.get(k) in among else d
    text = lambda k, n: " ".join(str(s.get(k) or "").split())[:n]
    colour = lambda k: s[k].lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", str(s.get(k) or "")) else ""
    kind = pick("kind", KINDS, None)
    out = {"audience": text("audience", 200), "depth": pick("depth", DEPTHS, "standard"), "theme": find_theme(s.get("theme")) or "light",
           "languages": [x for x in s.get("languages") or [] if x in core.LANGS] or ["en"], "notes": str(s.get("notes") or "").strip()[:2000],
           "keep_english": text("keep_english", 500), "minutes": num("minutes", 1, 180), "shorts": num("shorts", 1, 20)}
    if kind is None and s.get("form"):                       # a project from before the three kinds
        out["form"] = pick("form", ("long", "short", "both"), "long")
    else:
        kind = kind or "youtube"
        out |= {"kind": kind, "count": num("count", 1, 30), "seconds": num("seconds", 15, 180, d=KINDS[kind].get("seconds", 45)),
                "each": num("each", 1, 20, False, KINDS[kind].get("each", 5)), "modules": num("modules", 1, 12, d=1),
                "per_module": num("per_module", 1, 15), "promos": num("promos", 0, 20, d=0)}
        out["form"] = {"reel": "short", "youtube": "long", "course": "both" if out["promos"] else "long"}[kind]
    q = num("quality", 720, 2160, d=1080)
    return out | {"tone": pick("tone", TONES, "friendly"), "hook": pick("hook", HOOKS, "auto"), "cta": text("cta", 200), "handle": text("handle", 40),
                  "recap": s.get("recap") is not False, "quiz": bool(s.get("quiz")), "voice": pick("voice", VOICES, "af_heart"),
                  "speed": num("speed", 0.75, 1.3, False, 0.97), "pause": pick("pause", PAUSES, "normal"), "accent": colour("accent"), "marker": colour("marker"),
                  "captions": pick("captions", CAPTIONS, "plain"), "captions_wide": bool(s.get("captions_wide")),
                  "music": s["music"] if s.get("music") in sound.MOODS or re.fullmatch(r"file:[\w. -]+", str(s.get("music") or "")) else "none",
                  "music_volume": pick("music_volume", sound.VOLUME, "normal"), "fx": pick("fx", sound.FX, "off"), "logo": bool(s.get("logo")),
                  "quality": q if q in QUALITY else 1080, "fps": 60 if num("fps", 30, 60) == 60 else 30, "topic": bool(s.get("topic"))}


def wanted(s):
    """How many (long, short) videos were asked for. None: as many as the material needs."""
    k = s.get("kind")
    if k == "reel":
        return 0, s["count"]
    if k == "youtube":
        return s["count"], 0
    if k == "course":
        return (s["modules"] * s["per_module"] if s["per_module"] else None), s["promos"]
    return None, None


def seconds(spec, form):
    return float(spec["minutes"]) * 60 if form == "long" else float(spec["seconds"])


def captions(s, form):
    return get(s, "captions") if form == "short" or get(s, "captions_wide") else "off"


def writer_notes(s):
    """The content settings, in words the script writer follows."""
    out = []
    if TONES[get(s, "tone")][1]:
        out.append("TONE: " + TONES[get(s, "tone")][1])
    if HOOKS[get(s, "hook")][1]:
        out.append("OPEN WITH: " + HOOKS[get(s, "hook")][1] + ".")
    style = LOOKS.get(get(s, "theme"), {})
    if style.get("note"):
        out.append(f"THE PICTURES ARE IN THIS STYLE: {re.sub(r'^[0-9]+[.] |[(].*?[)]', '', style['name']).strip()}. {style['note']} Let the wording and mood suit it, but stay on the topic. Never mention the style, its sample film or any channel.")
    if s.get("kind") and s.get("notes"):
        out.append("THE PERSON MAKING THIS ALSO SAID: " + s["notes"])
    return "\n".join(out)


def for_page():
    """What the settings forms need to draw themselves."""
    names = lambda d: {k: v[0] if isinstance(v, tuple) else v for k, v in d.items()}
    return {"defaults": DEFAULTS, "kinds": KINDS, "themes": THEMES, "captions": CAPTIONS, "voices": VOICES, "tones": names(TONES), "hooks": names(HOOKS),
            "depths": DEPTHS, "looks": LOOKS, "own_looks": [k for k in LOOKS if k in OWN], "same": _LIB["same"], "favorites": favorites(), "music": names(sound.MOODS), "fx": sound.FX, "later": LATER, "languages": core.LANGS}


# ---------------------------------------------------------------- favourite styles, by their id in the style library
FAVORITES = core.DATA / "favorites.json"


def favorites():
    return core.load(FAVORITES, [])


def favorite(key, on):
    """Newest first. A library style that is one of our own looks is kept under the look's key, so both places show the same star."""
    key = _LIB["same"].get(key, key)
    if on and not (key in LOOKS or re.fullmatch(r"[\w.-]{1,80}", str(key or ""))):
        raise ValueError("That style isn't in the library.")
    with core.lock("favorites"):
        core.save(FAVORITES, ([key] if on else []) + [k for k in favorites() if k != key])
    return favorites()


# ---------------------------------------------------------------- saved sets of settings
PRESETS = core.DATA / "presets.json"


def presets():
    return core.load(PRESETS, {})


def save_preset(name, s):
    name = " ".join(str(name or "").split())[:40]
    if not name:
        raise ValueError("Give the preset a name.")
    with core.lock("presets"):
        core.save(PRESETS, presets() | {name: clean(s) | {"logo": False, "topic": False}})
    return name


def delete_preset(name):
    with core.lock("presets"):
        core.save(PRESETS, {k: v for k, v in presets().items() if k != name})
