"""The text curriculum: planned from the material, changed by typed feedback, approved before anything is made."""
import json

import options
from core import ask
from reader import as_text

SHAPE = """A long-form video: {"id", "title", "minutes": number, "pages": "1-4", "covers": [{"text", "outside": true or false}],
  "visuals": ["what the learner sees drawn, in plain words"], "module": "name of the course module it belongs to, only in a course with modules"}
A short-form video: {"id", "title", "seconds": 15-180, "pages", "hook": "the opening line that makes someone stop scrolling",
  "covers": [1-3 items, same format], "visuals": [1-2 items]}
"outside" is true when that point is NOT in the material and comes from general knowledge."""

PLAN = """You are planning a set of teaching videos from the material below. Teachers and coaches will teach with them.
Write the plan in clear English, even if the material is in another language. It will be read and corrected by a person
before any video is made, so be specific: say what each video teaches, not "introduction to X".

AUDIENCE: {audience}
DEPTH: {depth}
WHAT TO PLAN: {forms}
{extra}
Rules:
- Base everything on the material. Order the videos so each one builds on the one before.
- Page numbers are the numbers in [square brackets].
- Each long video teaches 2 to 5 connected points. Visuals are diagrams drawn step by step (flows, structures, comparisons,
  timelines, cycles, formulas, matrices), never film footage or photographs.
- Short videos stand alone: one surprising or useful idea each, not a slice of a long video.
- List the parts of the material you left out and why.

{shape}

Return ONLY JSON: {{"title": "name of the kit, max 8 words", "summary": "1-2 sentences: what someone can do after watching",
"long": [...], "short": [...], "left_out": [{{"pages": "10-12", "what": "...", "why": "..."}}]}}
Use an empty list for a form that wasn't asked for.

MATERIAL (each part starts with its {unit} number):
{text}"""

CHANGE = """A person reviewing this plan for teaching videos has asked for a change. Make exactly that change and nothing else.

THE PLAN NOW:
{plan}

WHAT THEY SAID{about}:
{feedback}

{shape}

Return ONLY JSON with just the parts that change:
{{"reply": "one or two plain sentences: what you changed, or why you couldn't. Name videos by title, never by id",
 "remove": ["ids of videos to take out"],
 "long": [complete new version of every long video that changes; a brand-new video has "id": "new"],
 "short": [the same for short videos],
 "long_order": ["ids in the new order, only if the order changes; use the titles of new videos"],
 "short_order": [...],
 "title": only if it changes, "summary": only if it changes, "left_out": only if it changes}}
To merge two videos, return the first one rewritten and remove the second. Mark points that are not in the material "outside": true.
If they ask for something general knowledge can't safely answer (their own prices, their own students), say so in "reply".

MATERIAL (each part starts with its {unit} number):
{text}"""

DEPTHS = {"overview": "Overview: the main ideas, no details", "standard": "Standard: how it works, with examples",
          "deep": "Deep: mechanisms, numbers, trade-offs and common mistakes"}


def _forms(s):
    out = []
    if s.get("kind"):
        n, k = options.wanted(s)
        lots = lambda x, few: f"exactly {x}" if x else few
        if s["kind"] == "reel":
            return f"{lots(k, 'as many as the material needs, up to 8,')} SHORT-FORM vertical videos, {s['seconds']} seconds each"
        if s["kind"] == "youtube":
            return (f"{lots(n, 'as many as the material needs, up to 8,')} LONG-FORM YouTube videos, {s['each']} minutes each. Someone finds each one on its own, "
                    "so each has a clear promise in its title and makes sense without the others")
        out.append(f"a COURSE of LONG-FORM lessons, {s['each']} minutes each: exactly {s['modules']} module{'s' if s['modules'] > 1 else ''} with "
                   f"{lots(s['per_module'], 'as many as the material needs, up to 8,')} lesson{'' if s['per_module'] == 1 else 's'} in each"
                   + (f", so {n} lessons in total. List them in order and give each one its \"module\" name" if n else '. Give each lesson its "module" name'))
        if k:
            out.append(f"exactly {k} SHORT-FORM vertical videos, {s['seconds']} seconds each, that make people want the course")
        return "; and ".join(out)
    if s["form"] in ("long", "both"):
        m = s.get("minutes")
        out.append("LONG-FORM lessons (3-15 minutes each)" + (f", about {m} minutes in total" if m else ", as many as the material needs"))
    if s["form"] in ("short", "both"):
        out.append(f"{s.get('shorts') or '3 to 6'} SHORT-FORM vertical videos (30-90 seconds each)")
    return " and ".join(out)


def _tidy(v, form):
    """Make one video safe to show and to build from, whatever the model returned."""
    num = lambda x, d: float(x) if str(x).replace(".", "", 1).isdigit() else d
    cov = [c if isinstance(c, dict) else {"text": str(c)} for c in v.get("covers") or []]
    out = {"id": str(v.get("id") or "new"), "title": str(v.get("title") or "Untitled").strip(), "pages": str(v.get("pages") or ""),
           "covers": [{"text": str(c.get("text") or "").strip(), "outside": bool(c.get("outside"))} for c in cov if c.get("text")],
           "visuals": [str(x) for x in v.get("visuals") or []]}
    if form == "long":
        out["minutes"] = max(1, min(20, num(v.get("minutes"), 3)))
        out["minutes"] = int(out["minutes"]) if out["minutes"] == int(out["minutes"]) else out["minutes"]
        if str(v.get("module") or "").strip():
            out["module"] = str(v["module"]).strip()
    else:
        out["seconds"] = int(max(15, min(180, num(v.get("seconds"), 45))))
        out["hook"] = str(v.get("hook") or "").strip()
    return out


def _next_id(cur, form, used):
    n = 1
    taken = used | {v["id"] for v in cur["long"] + cur["short"]}
    while f"{form[0]}{n}" in taken:
        n += 1
    return f"{form[0]}{n}"


TOPIC = """There is NO material, only the topic below. Plan from well-established knowledge, leave "pages" empty, "left_out" empty and every "outside" false.
"""


def _known(cur):
    """Nothing can be missing from the material when there is none."""
    for v in cur["long"] + cur["short"]:
        v["pages"] = ""
        for c in v["covers"]:
            c["outside"] = False
    return cur


def plan(settings, unit, pages):
    """The plan, with exactly the number and length of videos that were asked for."""
    want, extra = options.wanted(settings), ""
    for _ in range(2):
        cur = _plan(settings, unit, pages, extra)
        off = [f"{len(cur[f])} {f} videos instead of {n}" for f, n in zip(("long", "short"), want) if n and len(cur[f]) != n]
        if not off:
            break
        extra = f"Your last answer had {' and '.join(off)}. Return exactly the number asked for.\n"
    for form, n in zip(("long", "short"), want):
        if n:
            cur[form] = cur[form][:n]
        for v in cur[form] if settings.get("kind") else []:
            v["minutes" if form == "long" else "seconds"] = settings["each" if form == "long" else "seconds"]
    return cur


def _plan(settings, unit, pages, more):
    extra = more + (TOPIC if settings.get("topic") else "") + (options.writer_notes(settings | {"notes": ""}) + "\n" if settings.get("kind") else "")
    extra += f"THE PERSON MAKING THIS ALSO SAID: {settings['notes']}\n" if settings.get("notes") else ""
    r = ask(PLAN.format(audience=settings.get("audience") or "beginners", depth=DEPTHS.get(settings.get("depth"), DEPTHS["standard"]),
                        forms=_forms(settings), extra=extra, shape=SHAPE, unit=unit, text=as_text(pages)))
    if isinstance(r, list):
        r = r[0] if r and isinstance(r[0], dict) else {}
    cur = {"title": str(r.get("title") or "Untitled kit"), "summary": str(r.get("summary") or ""), "long": [], "short": [],
           "left_out": [x for x in r.get("left_out") or [] if isinstance(x, dict)]}
    for form in ("long", "short"):
        if settings["form"] in (form, "both"):
            for v in r.get(form) or []:
                if isinstance(v, dict):
                    v = _tidy(v, form)
                    v["id"] = _next_id(cur, form, set())
                    cur[form].append(v)
    if not cur["long"] + cur["short"]:
        raise RuntimeError("The plan came back empty. Press Try again.")
    return _known(cur) if settings.get("topic") else cur


def change(cur, feedback, target, unit, pages, used=frozenset(), topic=False):
    """(new curriculum, reply). Only the videos the model returned are touched; the rest stay word for word."""
    about = ""
    if target:
        v = next((v for v in cur["long"] + cur["short"] if v["id"] == target), None)
        about = f' (about video {target}, "{v["title"]}", only)' if v else ""
    r = ask((TOPIC if topic else "") + CHANGE.format(plan=json.dumps(cur, ensure_ascii=False, indent=1), about=about, feedback=feedback, shape=SHAPE,
                          unit=unit, text=as_text(pages)))
    if not isinstance(r, dict):
        raise RuntimeError("The change came back in the wrong format. Try again.")
    new = json.loads(json.dumps(cur))
    gone = {str(x) for x in r.get("remove") or []}
    ids = {}
    for form in ("long", "short"):
        new[form] = [v for v in new[form] if v["id"] not in gone]
        for v in r.get(form) or []:
            if not isinstance(v, dict):
                continue
            v = _tidy(v, form)
            at = next((i for i, o in enumerate(new[form]) if o["id"] == v["id"]), None)
            if at is None:
                v["id"] = _next_id(new, form, set(used) | gone | {o["id"] for o in cur["long"] + cur["short"]})
                new[form].append(v)
            else:
                new[form][at] = v
            ids[v["title"]] = v["id"]
        order = [ids.get(str(x), str(x)) for x in r.get(f"{form}_order") or []]
        if order:
            new[form].sort(key=lambda v: order.index(v["id"]) if v["id"] in order else 999)
    for k in ("title", "summary"):
        if isinstance(r.get(k), str) and r[k].strip():
            new[k] = r[k].strip()
    if isinstance(r.get("left_out"), list):
        new["left_out"] = [x for x in r["left_out"] if isinstance(x, dict)]
    if not new["long"] + new["short"]:
        return cur, "That would remove every video, so I left the plan as it was."
    return _known(new) if topic else new, str(r.get("reply") or "Done.")
