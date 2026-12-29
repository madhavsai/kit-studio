"""The words of a video: written from the approved plan, fact-checked against the material, translated, and changed by feedback."""
import difflib
import json

import core
import options
from core import FAST, LANGS, SMART, ask
from diagrams import PICTURE_TYPES

TYPES = "\n".join(f"  {k}: {v}" for k, v in PICTURE_TYPES.items())

FORMAT = """SCENES
- {{"kind": "title", "title": "...", "sub": "max 8 words", "beats": [...]}}: big words on screen.
- {{"kind": "diagram", "title": "max 6 words", "picture_type": one of the types below, "draw": "exactly what to draw: every part, what
   connects to what and in which direction, real names and numbers", "beats": [...]}}: a diagram built up step by step as it is explained.
- {{"kind": "points", "title": "...", "points": ["max 9 words each"], "beats": [one beat for each point, in order]}}: short lines of text.
PICTURE TYPES
{types}
A beat is {{"say": "1-2 spoken sentences, 8-32 words"}}. Beats are read aloud by one voice, so write the way a good teacher talks:
plain words, short sentences, "you", a concrete everyday example before the technical term. Write out symbols as words.
Sentences average 12 words and never pass 20; a beat holds two or three short ones. Use verbs, not stacked adjectives.
  BAD: "The offline indexing phase prepares your unstructured documents before any user asks a question, transforming raw text into searchable records."
  GOOD: "Before anyone asks a question, we prepare the documents. Think of it as building the index at the back of a book."
Name the thing you're talking about; never say where it is ("the top row", "on the left"), because the picture isn't drawn yet.
Say the everyday comparison once, early, and come back to it at the end.
Every beat of a diagram must talk about something that can be pointed at on the screen. No filler ("in this video we will", "let's dive in")."""

LONG = """Write the script for one {what}. Read aloud it must last {length}: about {words} words of narration in total (count them).
Start with one title scene (1-2 beats: {opening}). Then {scenes} diagram scenes of 4-7 beats each.{quiz}{end}"""
QUIZ = """
Then one quiz scene that checks the main idea: {"kind": "quiz", "title": "the question, max 12 words", "points": [3 possible answers, max 6 words each],
"answer": 0-2, "beats": [the question and "take a moment" in one beat, then the right answer and why in the second beat]}."""
SHORT = """Write the script for one vertical short video. Read aloud it must last {length}: about {words} words of narration in total (count them).
Scene 1 is a title scene whose only beat is the hook, spoken in under 4 seconds. Then {scenes} of 2-4 beats with simple pictures
(2-6 parts). {end}"""


def _task(spec, form, s):
    """What to write, with its length, opening and ending."""
    secs, cta = options.seconds(spec, form), options.get(s, "cta")
    ask_for = f'say this to the viewer in natural words: "{cta}"' if cta else ""
    count = round(secs * RATE[options.get(s, "pause")] * options.get(s, "speed") / 0.97)
    if form == "short":
        return SHORT.format(length=f"{secs:.0f} seconds", words=count, scenes="1 diagram scene" if secs <= 25 else "1 or 2 diagram scenes" if secs <= 60 else
                            f"{round(secs / 32)} to {round(secs / 25)} diagram scenes",
                            end="End with a title scene of one beat: " + (f"the one thing to remember, then {ask_for}" if cta else "the one thing to remember") + ".")
    m = secs / 60
    kind = s.get("kind")
    end = ("\nEnd with one points scene that recaps the 3-4 things to remember." if options.get(s, "recap") else
           "" if cta else "\nEnd with one title scene of one beat: the one thing to remember.")
    if cta:
        end += f"\nThe very last scene is a title scene of one beat: {ask_for}."
    return LONG.format(what={"youtube": "YouTube video", "course": "lesson of a course"}.get(kind, "lesson video"), words=count,
                       length=f"{m:g} minute{'' if m == 1 else 's'}", scenes=f"{max(1, round(m * 0.9))} to {max(2, round(m * 1.3))}",
                       opening="the first sentence makes a stranger want to stay, then say what they will be able to do" if kind == "youtube" else
                       "the problem this solves, stated so the viewer cares", quiz=QUIZ if options.get(s, "quiz") else "", end=end)


RATE = {"short": 2.7, "normal": 2.6, "long": 2.35}        # words a second, pauses included, measured on finished videos

FIT = """

YOUR SCRIPT SO FAR:
{script}

Read aloud by the real voice it lasts {have:.0f} seconds, but it must last {want:.0f}. {how} Keep what is good, keep the same structure and rules,
and return the complete script."""

WRITE = """{task}

THE APPROVED PLAN FOR THIS VIDEO (cover every point, add no others):
{spec}

AUDIENCE: {audience}
DEPTH: {depth}
THE KIT IT BELONGS TO: {kit}
OTHER VIDEOS IN IT (don't repeat them): {others}

{fmt}
{style}

Use the material as the source of truth. Points marked "outside": true come from well-established general knowledge.
Never invent numbers, quotes, studies, people or companies.
Return ONLY JSON: {{"scenes": [...]}}

MATERIAL:
{source}"""

CHECK = """You are checking the script of a teaching video before it is recorded. Compare every beat with the material and with what is
well established.

SCRIPT:
{script}

MATERIAL:
{source}

Return ONLY JSON: {{"fixes": [{{"scene": n, "beat": n, "say": "the corrected beat, same length and tone", "why": "what was wrong"}}],
"outside": [{{"scene": n, "beat": n, "claim": "a specific claim (number, name, cause) that the material does not support, so a person should check it"}}]}}
A quiz scene asks in beat 0 and gives the answer (numbered from 0 in "answer") in beat 1.
"fixes" for definite errors: false statements, invented facts, anything the material says differently (units and numbers too: characters are not tokens). Empty lists if there are none."""

REDO = """A person reviewing a teaching video asked for a change to ONE scene. Make that change and keep everything else in the scene as it is.

THE VIDEO: {video}
SCENE BEFORE: {before}
THIS SCENE: {scene}
SCENE AFTER: {after}
WHAT THEY SAID: {feedback}

{fmt}

Return ONLY JSON: {{"scene": the complete new scene, "redraw": true if the diagram must change, "picture_feedback": "what to change in the picture, if anything"}}

MATERIAL:
{source}"""

TRANSLATE = """Translate the text of a teaching video from English to {lang}, the way a good {lang}-speaking teacher would say it in class:
natural and spoken, not literary. Keep technical terms, product names and abbreviations in English letters ({keep}).
Lines starting with "L" are labels on a diagram: keep them as short as the English. Keep numbers and symbols.
Return ONLY a JSON object with exactly the same keys, each value translated.

{items}"""


def words(scenes):
    return sum(len(b["say"].split()) for s in scenes for b in s["beats"])


def _scene(s):
    if not isinstance(s, dict):
        return None
    beats = [{"say": " ".join(str(b.get("say") if isinstance(b, dict) else b).split())} for b in s.get("beats") or []]
    beats = [b for b in beats if b["say"] and b["say"] != "None"]
    if not beats:
        return None
    kind = s.get("kind") if s.get("kind") in ("title", "diagram", "points", "quiz") else "diagram"
    out = {"kind": kind, "title": str(s.get("title") or ""), "beats": beats}
    if kind == "title":
        out["sub"] = str(s.get("sub") or "")
    if kind == "quiz":
        out["points"] = [str(p) for p in s.get("points") or []][:4]
        ok = len(beats) >= 2 and len(out["points"]) >= 2 and str(s.get("answer")) in [str(i) for i in range(len(out["points"]))]
        if not ok:
            return None                                    # a question without its answer is worse than none
        out["answer"], out["beats"] = int(s["answer"]), [beats[0], {"say": " ".join(b["say"] for b in beats[1:])}]
    if kind == "points":
        out["points"] = [str(p) for p in s.get("points") or []][:6]
        if not out["points"]:
            out["kind"], out["sub"] = "title", ""
    if kind == "diagram":
        out["picture_type"] = s.get("picture_type") if s.get("picture_type") in PICTURE_TYPES else "concept"
        out["draw"] = str(s.get("draw") or s.get("title") or "")
    return out


def write(spec, form, kit, source, measure):
    """Written, read aloud by `measure` (seconds), and lengthened or cut until it lasts as long as was asked for."""
    s, want = kit["settings"], options.seconds(spec, form)
    cur = kit["approved"]["curriculum"]
    prompt = WRITE.format(task=_task(spec, form, s), spec=json.dumps(spec, ensure_ascii=False, indent=1), audience=s.get("audience") or "beginners",
                          depth=s.get("depth", "standard"), kit=cur["title"], style=options.writer_notes(s),
                          others="; ".join(v["title"] for v in cur["long"] + cur["short"] if v["id"] != spec["id"]) or "none",
                          fmt=FORMAT.format(types=TYPES), source=source)
    extra, best, have = "", None, 0
    for _ in range(4):
        r = ask(prompt + extra, SMART, temperature=0.5)
        scenes = [x for x in map(_scene, (r.get("scenes") if isinstance(r, dict) else r) or []) if x]
        if not any(x["kind"] == "diagram" for x in scenes):
            extra = extra or "\n\nYour last answer had no diagram scene. Include them."
            continue
        n = measure(scenes)
        if best is None or abs(n - want) < abs(have - want):
            best, have = scenes, n
        if abs(have - want) <= max(3, 0.08 * want):
            break
        gap = round(abs(have - want) * words(best) / have)
        how = (f"Add about {gap} words: explain more with a concrete example, and add beats or a diagram scene where it is thin. No padding."
               if have < want else f"Cut about {gap} words: drop the least useful beats.")
        extra = FIT.format(script=json.dumps({"scenes": best}, ensure_ascii=False), have=have, want=want, how=how)
    if best is None:
        raise RuntimeError("The script came back without any diagrams. Press Resume to try again.")
    return best


def _same_line(new, beat, beats):
    """A correction has to be a corrected version of that line, not another line of the scene put in its place."""
    like = lambda x: difflib.SequenceMatcher(None, new.lower().split(), x.lower().split()).ratio()
    n = len(new.split()) / max(1, len(beat["say"].split()))
    return 0.4 < n < 2.5 and all(like(b["say"]) <= like(beat["say"]) for b in beats if b is not beat)


def check(scenes, source):
    """Fix definite errors in place; return (what was fixed, claims a person should check)."""
    slim = [{"scene": i, "title": s["title"], "points": s.get("points"), "answer": s.get("answer"), "beats": [b["say"] for b in s["beats"]]} for i, s in enumerate(scenes)]
    r = ask(CHECK.format(script=json.dumps(slim, ensure_ascii=False), source=source), SMART)
    fixed, outside = [], []

    def at(x):
        try:
            return scenes[int(x["scene"])]["beats"][int(x["beat"])]
        except (KeyError, ValueError, IndexError, TypeError):
            return None
    for f in (r.get("fixes") if isinstance(r, dict) else None) or []:
        b = at(f)
        if b and f.get("say") and _same_line(str(f["say"]), b, scenes[int(f["scene"])]["beats"]):
            fixed.append({"scene": int(f["scene"]), "was": b["say"], "now": str(f["say"]), "why": str(f.get("why") or "")})
            b["say"] = " ".join(str(f["say"]).split())
    for f in (r.get("outside") if isinstance(r, dict) else None) or []:
        if at(f) and f.get("claim"):
            outside.append({"scene": int(f["scene"]), "beat": int(f["beat"]), "claim": str(f["claim"])})
    return fixed, outside


def redo(script, i, feedback, source):
    """(new scene, what to change in its picture or None). The old diagram is kept when only the words change."""
    slim = lambda s: json.dumps({k: v for k, v in s.items() if k != "diagram"}, ensure_ascii=False) if s else "none"
    sc = script["scenes"]
    r = ask(REDO.format(video=script["title"], before=slim(sc[i - 1] if i else None), scene=slim(sc[i]),
                        after=slim(sc[i + 1] if i + 1 < len(sc) else None), feedback=feedback, fmt=FORMAT.format(types=TYPES), source=source), SMART)
    new = _scene(r.get("scene") if isinstance(r, dict) else None)
    if not new:
        raise RuntimeError("The new scene came back empty. Try saying it another way.")
    redraw = None
    if new["kind"] == "diagram":
        old = sc[i].get("diagram")
        if old and not r.get("redraw") and len(new["beats"]) == len(sc[i]["beats"]):
            for e, b in zip(old["explain"], new["beats"]):
                e["say"] = b["say"]
            new["diagram"] = old
        else:
            redraw = str(r.get("picture_feedback") or feedback)
    return new, redraw


# ---------------------------------------------------------------- languages
def strings(scene):
    """Every piece of text in a scene that is shown or spoken: (text, is it a diagram label?)."""
    out = [(b["say"], False) for b in scene["beats"]] + [(scene["title"], False), (scene.get("sub") or "", False)] + [(p, False) for p in scene.get("points") or []]
    for e in (scene.get("diagram") or {}).get("elements") or []:
        out += [(e.get(k), True) for k in ("label", "sub", "text") if isinstance(e.get(k), str) and e.get("type") != "formula"]
        if e.get("type") == "table":
            out += [(str(c), True) for c in e.get("columns") or []] + [(str(c), True) for r in e.get("rows") or [] for c in r]
        if e.get("type") == "row":
            out += [(str(c), True) for c in e.get("cells") or []]
        if e.get("type") == "sequence":
            out += [(str(c), True) for c in e.get("items") or []]
    return [(t, lab) for t, lab in out if t and any(c.isalpha() for c in t)]


def memory(kid, lang):
    return core.kit_dir(kid) / "languages" / f"{lang}.json"


def translate(kid, lang, items, keep=""):
    """Fill the kit's translation memory. Text translated (or corrected by you) before is never sent again."""
    tm = core.load(memory(kid, lang), {})
    todo = list(dict.fromkeys((t, lab) for t, lab in items if t not in tm))
    for start in range(0, len(todo), 60):
        part = todo[start:start + 60]
        left = {f"{'L' if lab else 'S'}{i}": t for i, (t, lab) in enumerate(part)}
        got = {}
        for _ in range(3):
            r = ask(TRANSLATE.format(lang=LANGS[lang], keep=keep or "e.g. API, vector database, embedding", items=json.dumps(left, ensure_ascii=False, indent=0)),
                    SMART if any(not lab for _, lab in part) else FAST)
            for k, t in list(left.items()):
                if isinstance(r, dict) and str(r.get(k) or "").strip():
                    got[t] = str(r[k]).strip()
                    left.pop(k)
            if not left:
                break
        if left:
            raise RuntimeError(f"Part of the {LANGS[lang]} translation didn't come back. Press Resume to try again.")
        with core.lock(kid):
            tm = core.load(memory(kid, lang), {}) | got
            core.save(memory(kid, lang), tm)
    return tm


def localize(scenes, tm):
    """A copy of the scenes in another language; the English stays next to each beat for checking."""
    t = lambda s: tm.get(s, s)
    out = json.loads(json.dumps(scenes))
    for s in out:
        s["title"] = t(s["title"])
        if s.get("sub"):
            s["sub"] = t(s["sub"])
        if s.get("points"):
            s["points"] = [t(p) for p in s["points"]]
        for b in s["beats"]:
            b["en"], b["say"] = b["say"], t(b["say"])
        for e in (s.get("diagram") or {}).get("elements") or []:
            for k in ("label", "sub", "text"):
                if isinstance(e.get(k), str) and e.get("type") != "formula":
                    e[k] = t(e[k])
            if e.get("type") == "table":
                e["columns"] = [t(str(c)) for c in e.get("columns") or []]
                e["rows"] = [[t(str(c)) for c in r] for r in e.get("rows") or []]
            if e.get("type") == "row":
                e["cells"] = [t(str(c)) for c in e.get("cells") or []]
            if e.get("type") == "sequence":
                e["items"] = [t(str(c)) for c in e.get("items") or []]
    return out
