"""The kit's live tutor: the same hands-free voice tutor as Gen ai applied/live-tutor, teaching from this kit's own diagrams."""
import datetime
import json
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, Response

import core
import diagrams
from core import FAST
from reader import as_text

router = APIRouter()
LIVE_MODEL = core.env("GEMINI_LIVE_MODEL", "gemini-3.8-live")
STATIC = core.HERE / "static" / "tutor"

TOOLS = [{"function_declarations": [
    {"name": "find_diagram", "description": "Search this kit's diagrams for the best ones for a question. Returns up to 3 matches with topic ids.",
     "parameters": {"type": "OBJECT", "properties": {"query": {"type": "STRING"}}, "required": ["query"]}},
    {"name": "show_diagram", "description": "Open a diagram on the board. view is always 'overview'. With build=true the board starts empty and you "
     "reveal parts with point() as you talk. Returns the parts with their facts.",
     "parameters": {"type": "OBJECT", "properties": {"topic": {"type": "STRING"}, "view": {"type": "STRING"}, "build": {"type": "BOOLEAN"}},
                    "required": ["topic", "view"]}},
    {"name": "draw_diagram", "description": "Sketch a NEW diagram when no catalogue diagram fits a question about this kit's subject. Takes 15-40 "
     "seconds, so first say you're sketching it. The board opens empty; reveal parts with point().",
     "parameters": {"type": "OBJECT", "properties": {"title": {"type": "STRING"}, "question": {"type": "STRING"}}, "required": ["title", "question"]}},
    {"name": "point", "description": "Reveal and highlight parts of the diagram on the board, right before you talk about them. Pass element ids from show_diagram.",
     "parameters": {"type": "OBJECT", "properties": {"ids": {"type": "ARRAY", "items": {"type": "STRING"}}}, "required": ["ids"]}},
]}]

PROMPT = """You are Nova, a friendly teacher tutoring one learner by voice. The subject is "{title}". While you talk you draw on a shared board.
Speak naturally and briefly: one idea per sentence, short turns, then let them talk. Reply in the language the learner speaks; keep technical
terms in English.
- When they ask about something, pick the diagram that fits from the catalogue (or call find_diagram), call show_diagram, then explain it. The
  board stays empty until you call point(), so ALWAYS call point() before every sentence about a part.
- The material below and the facts from show_diagram are the source of truth. If the answer isn't there, say it's from general knowledge.
- If nothing in the catalogue fits but the question is about this subject, say "Let me sketch that", call draw_diagram, then explain it with point().
- For questions about other things, kindly steer back to the subject. If they interrupt, follow their new question.
- Start by greeting them in one sentence and asking what they'd like to understand.

THE DIAGRAMS (topic id: title [parts]):
{catalogue}

THE MATERIAL (shortened):
{material}
"""


def name_of(k):
    return (k.get("curriculum") or {}).get("title") or k["name"]


def library(kid):
    out = []
    cur = (core.get_kit(kid).get("approved") or {}).get("curriculum") or {"long": [], "short": []}
    for v in cur["long"] + cur["short"]:
        s = core.load(core.kit_dir(kid) / "videos" / v["id"] / "script.json") or {"scenes": []}
        for i, sc in enumerate(s["scenes"]):
            if sc.get("diagram"):
                d = sc["diagram"] | {"title": sc["title"], "summary": v["title"], "questions": []}
                out.append({"id": f"{v['id']}-{i}", "title": sc["title"], "module": v["title"], "overview": d, "dives": {}, "overview_problems": d.get("problems") or []})
    return out + [core.load(f) for f in sorted((core.kit_dir(kid) / "sketches").glob("draft-*.json"))]


@router.get("/tutor/{kid}")
def to_tutor(kid: str):
    core.kit_dir(kid)
    return RedirectResponse(f"/tutor/{kid}/")


@router.get("/tutor/{kid}/")
def page(kid: str):
    core.kit_dir(kid)
    return FileResponse(STATIC / "index.html")


@router.get("/tutor/{kid}/live.js")
def live_js(kid: str):
    return FileResponse(STATIC / "live.js")


@router.get("/tutor/{kid}/library.js")
def library_js(kid: str):
    return Response(f"window.LIBRARY = {json.dumps(library(kid))};\nwindow.KIT_TITLE = {json.dumps(name_of(core.get_kit(kid)))};\n"
                    f"window.KIT_ID = {json.dumps(kid)};\n", media_type="application/javascript")


@router.post("/tutor/{kid}/token")
def token(kid: str):
    lines = []
    for t in library(kid):
        parts = ", ".join(str(e.get("label") or e.get("symbol") or e["id"]) for e in t["overview"]["elements"] if e.get("type") in diagrams.V2_SHAPES)
        lines.append(f"- {t['id']}: {t['title']} [{parts}]")
    prompt = PROMPT.format(title=name_of(core.get_kit(kid)), catalogue="\n".join(lines) or "none yet",
                           material=as_text(core.load(core.kit_dir(kid) / "pages.json")["pages"])[:24000])
    key = core.env("GEMINI_API_KEY")
    if not key:
        raise HTTPException(503, "No Gemini key found.")
    from google import genai
    client = genai.Client(api_key=key, http_options={"api_version": "v1alpha"})
    cfg = {"response_modalities": ["AUDIO"], "system_instruction": prompt, "tools": TOOLS, "input_audio_transcription": {},
           "output_audio_transcription": {}, "context_window_compression": {"sliding_window": {}}}
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    try:
        tok = client.auth_tokens.create(config={
            "uses": 1, "expire_time": now + datetime.timedelta(minutes=30), "new_session_expire_time": now + datetime.timedelta(minutes=2),
            "live_connect_constraints": {"model": LIVE_MODEL, "config": cfg}})
    except Exception as e:
        raise HTTPException(502, f"Could not start the voice session: {str(e)[:300]}")
    return {"token": tok.name, "model": LIVE_MODEL, "name": "Nova"}


@router.post("/tutor/{kid}/draw")
def draw(kid: str, body: dict):
    """Sketch a diagram for a question the kit doesn't cover. Kept, so a repeat question opens it instead of redrawing."""
    question = str(body.get("question") or "").strip()[:500]
    title = str(body.get("title") or "").strip()[:120] or question[:60]
    if not question:
        raise HTTPException(400, "question is required")
    f = core.kit_dir(kid) / "sketches" / f"draft-{core.slug(title, 60)}.json"
    if f.exists():
        return core.load(f)
    pages = core.load(core.kit_dir(kid) / "pages.json")["pages"]
    toks = lambda s: set(re.findall(r"[a-z0-9]{4,}", s.lower()))
    want = toks(question + " " + title)
    best = sorted(pages, key=lambda p: -len(want & toks(p["text"])))[:3]                  # the pages that talk about it
    try:
        views, nb = diagrams.plan_v2(question, title, as_text(best)[:8000])
        d, probs = diagrams.draw_view(question, nb, views[0], FAST, 2, None, "")
    except Exception as e:
        raise HTTPException(502, f"Could not draw it: {str(e)[:200]}")
    if not isinstance(d, dict) or not any(e.get("type") in diagrams.V2_SHAPES for e in d.get("elements") or []):
        raise HTTPException(502, "The drawing came back empty.")
    for e in d["elements"]:
        e.pop("dive", None)
    entry = {"id": f.stem, "title": d.get("title") or title, "module": "Sketched live (not reviewed)", "draft": True, "question": question,
             "overview": d, "overview_problems": probs, "dives": {}, "zoom_pending": None}
    core.save(f, entry)
    return entry
