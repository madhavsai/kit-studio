"""Editing by prompt: what you type becomes a few exact changes to one video (or the whole project), each one undoable."""
import json
import re

import core
import maker
import options
import script as words
import sound
from core import SMART, ask
from reader import excerpt

EDIT = """You edit a finished teaching video for its owner. They type what they want in plain words; you answer with exact changes.
There is no timeline: the video is made again from its script and settings, so every change below is possible at any time.

Return ONLY JSON: {{"reply": "one or two plain sentences: what you changed, or the answer to their question. No jargon, no op names", "ops": [...]}}
Empty "ops" when they only ask something, or when nothing below can do it (then say so plainly and say what you can do instead).

OPS
- {{"op": "set", "for": "this" or "all", "settings": {{...}}}}   "all" only if they say all videos, the course, the project or "always". Settings:
{settings}
- {{"op": "say", "scene": n, "beat": n, "text": "the new spoken line"}}   change exact words
- {{"op": "redo", "scene": n, "request": "what to change in this scene: words, diagram, or both"}}
- {{"op": "remove", "scene": n}}      - {{"op": "move", "scene": n, "to": n}}
- {{"op": "add", "after": n, "request": "what the new scene explains"}}   after -1 puts it first
- {{"op": "effect", "scene": n, "beat": n, "word": "the spoken word it lands on, optional", "role": one of {roles}}}
- {{"op": "clear_effects"}}   removes effects that were added one by one; for all effects use the setting "fx": "off"
- {{"op": "thumbnail", "title": "2-6 big words, not the video's title repeated", "highlight": "1-2 of those words", "sub": "optional, max 6 words",
   "scene": number of a scene with a diagram or null, "image": exact file name from FILES or null, "theme": a look or null, "marker": "#rrggbb or null"}}
- {{"op": "use_file", "file": exact file name from FILES, "as": "music" or "logo"}}
- {{"op": "language", "code": one of {langs}}}   also make it in that language
- Their own face, camera footage or recorded voice can't go into this video: tell them to open "Edit my recording" in the menu, where they drop a recording and edit it by prompt.
- {{"op": "new_videos", "request": "the videos to add to the plan, with length and form"}}   for a new or extra video
Rules: do only what they ask. Count scenes and beats from 0 in the JSON, but say "scene 1" for scene 0 in the reply. Make it longer or shorter with
redo, add or remove. Never invent facts. "Style" or "look" means the setting theme; captions are separate.

THIS VIDEO: {title} ({form}, {seconds} seconds)
SETTINGS NOW: {now}
THUMBNAIL NOW: {thumb}
FILES they attached: {files}
SCRIPT:
{script}

BEFORE THIS:
{history}

THEY SAY: {said}"""

NEW_SCENE = """Write ONE new scene for a teaching video.

THE VIDEO: {video}
SCENE BEFORE: {before}
SCENE AFTER: {after}
WHAT THE NEW SCENE IS FOR: {request}

{fmt}

Return ONLY JSON: {{"scene": the complete scene}}

MATERIAL:
{source}"""


def _settings_help(said):
    rows = {"theme": options.themes_for(said), "captions": options.CAPTIONS, "voice": options.VOICES, "pause": list(options.PAUSES), "music": {k: v[0] for k, v in sound.MOODS.items()},
            "music_volume": list(sound.VOLUME), "fx": sound.FX}
    out = [f'  "{k}": ' + (", ".join(f"{a} ({b})" for a, b in v.items()) if isinstance(v, dict) else ", ".join(v)) for k, v in rows.items()]
    out[0] += ", or the number of any style in the library, such as \"57\""
    return "\n".join(out + ['  "speed": 0.75-1.3 (0.97 is normal)', '  "captions_wide": true or false (captions on widescreen videos too)', '  "accent", "marker": "#rrggbb" or "" for the look\'s own',
                            '  "handle": short text such as @name shown on the video, or ""', '  "logo": true or false', '  "quality": 720, 1080 or 2160', '  "fps": 30 or 60'])


HOW = ("theme", "captions", "captions_wide", "voice", "speed", "pause", "music", "music_volume", "fx", "accent", "marker", "handle", "logo", "quality", "fps")


def files(kid):
    d = core.kit_dir(kid) / "files"
    return sorted(f.name for f in d.glob("*") if f.is_file()) if d.exists() else []


def _state(kid, vid):
    f = maker.vdir(kid, vid)
    return {"script": core.load(f / "script.json"), "own": core.load(f / "own.json"), "thumb": core.load(f / "thumb.json"), "project": core.get_kit(kid)["settings"]}


def _put(kid, vid, st):
    f = maker.vdir(kid, vid)
    core.save(f / "script.json", st["script"])
    for k in ("own", "thumb"):
        if st[k] is None:
            (f / f"{k}.json").unlink(missing_ok=True)
        else:
            core.save(f / f"{k}.json", st[k])


def log(kid, vid):
    return core.load(maker.vdir(kid, vid) / "edits.json", {"log": [], "undo": []})


def _merge(own, change):
    """Settings after a change, made safe; what didn't come out valid stays as it was."""
    if "theme" in change and not options.find_theme(change["theme"]):
        change = {k: v for k, v in change.items() if k != "theme"}
    ok = options.clean({k: options.get(own, k) for k in HOW} | change | {"kind": "youtube"})
    return {k: ok[k] for k in change if k in HOW}


def run(kid, vid, lang, said, say):
    """Understand the prompt and apply it. Returns what has to be made again: {"videos": [...], "languages": [...], "plan": text or None}."""
    kit, st = core.get_kit(kid), _state(kid, vid)
    before, s, own = json.loads(json.dumps(st)), st["script"], st["own"] or {}
    pages = core.load(core.kit_dir(kid) / "pages.json")["pages"]
    book, have = log(kid, vid), files(kid)
    slim = [{"scene": i, "kind": x["kind"], "title": x["title"], **({"shows": x["draw"][:200]} if x.get("draw") else {}), "beats": [b["say"] for b in x["beats"]]} for i, x in enumerate(s["scenes"])]
    now = kit["settings"] | own
    r = ask(EDIT.format(settings=_settings_help(said), roles=", ".join(f"{k} ({v})" for k, v in sound.SAID.items()), langs=", ".join(f"{k} {v}" for k, v in core.LANGS.items()),
                        title=s["title"], form="vertical short" if s["form"] == "short" else "widescreen", seconds=maker.status(kid, vid, lang).get("seconds") or "?",
                        now=json.dumps({k: options.get(now, k) for k in HOW}), thumb=json.dumps(st["thumb"], ensure_ascii=False), files=", ".join(have) or "none",
                        script=json.dumps(slim, ensure_ascii=False), history="\n".join(f'{m["who"]}: {m["text"]}' for m in book["log"][-8:]) or "nothing yet", said=said), SMART, 0.2)
    r = r if isinstance(r, dict) else {}
    out, all_set, failed, drew = {"videos": set(), "languages": set(), "plan": None}, {}, [], False
    source, fmt = excerpt(pages, s["pages"]), words.FORMAT.format(types=words.TYPES)
    keep = list(s["scenes"])                                 # the scenes by their numbers before anything moved
    line = lambda x: json.dumps({k: v for k, v in x.items() if k != "diagram"}, ensure_ascii=False) if x else "none"
    for op in r.get("ops") or []:
        kind = op.get("op") if isinstance(op, dict) else None
        try:
            if kind in ("say", "redo", "remove", "move", "effect"):
                n = int(op["scene"])
                if not 0 <= n < len(keep):
                    raise ValueError("no such scene")
                sc = keep[n]
                at = next(i for i, x in enumerate(s["scenes"]) if x is sc)
            if kind == "set":
                good = _merge(now, op.get("settings") or {})
                if not good:
                    raise ValueError("unknown setting")
                if op.get("for") == "all":
                    all_set |= good
                    own = {k: v for k, v in own.items() if k not in good}
                else:
                    own |= good
                out["videos"].add(vid)
            elif kind == "say":
                b, text = int(op["beat"]), " ".join(str(op["text"]).split())[:600]
                if not text:
                    raise ValueError("empty line")
                sc["beats"][b]["say"] = text
                if sc.get("diagram"):
                    sc["diagram"]["explain"][b]["say"] = text
                out["videos"].add(vid)
            elif kind == "redo":
                say(f'Changing "{sc["title"]}"')
                new, redraw = words.redo(s, at, str(op["request"]), source)
                if redraw:
                    new["picture_feedback"], new["old_diagram"] = redraw, sc.get("diagram")
                if sc.get("fx"):
                    new["fx"] = sc["fx"]
                s["scenes"][at] = keep[n] = new
                out["videos"].add(vid)
            elif kind == "remove":
                if len(s["scenes"]) < 2:
                    raise ValueError("it is the only scene")
                s["scenes"].pop(at)
                out["videos"].add(vid)
            elif kind == "move":
                s["scenes"].insert(max(0, int(op["to"])), s["scenes"].pop(at))
                out["videos"].add(vid)
            elif kind == "add":
                n = int(op.get("after", len(keep) - 1))
                at = next((i for i, x in enumerate(s["scenes"]) if 0 <= n < len(keep) and x is keep[n]), -1) + 1
                say("Writing the new scene")
                q = ask(NEW_SCENE.format(video=s["title"], before=line(s["scenes"][at - 1] if at else None), after=line(s["scenes"][at] if at < len(s["scenes"]) else None),
                                         request=op["request"], fmt=fmt, source=source), SMART)
                new = words._scene(q.get("scene") if isinstance(q, dict) else None)
                if not new:
                    raise ValueError("the new scene came back empty")
                s["scenes"].insert(at, new)
                out["videos"].add(vid)
            elif kind == "effect":
                if op.get("role") not in sound.ROLES:
                    raise ValueError("unknown sound")
                sc.setdefault("fx", []).append({"beat": int(op.get("beat") or 0), "word": str(op.get("word") or "")[:40], "role": op["role"]})
                out["videos"].add(vid)
            elif kind == "clear_effects":
                for x in s["scenes"]:
                    x.pop("fx", None)
                out["videos"].add(vid)
            elif kind == "thumbnail":
                was, t = st["thumb"] or {}, {}
                t["title"] = " ".join(str(op.get("title") or was.get("title") or s["title"]).split())[:70]
                t["highlight"], t["sub"] = str(op.get("highlight") or "")[:40], " ".join(str(op.get("sub") or "").split())[:60]
                n = op.get("scene")
                t["scene"] = next((i for i, x in enumerate(s["scenes"]) if isinstance(n, int) and 0 <= n < len(keep) and x is keep[n]), None)
                t["image"] = op["image"] if op.get("image") in have else None
                t["theme"] = options.find_theme(op.get("theme"))
                t["marker"] = op["marker"] if re.fullmatch(r"#[0-9a-fA-F]{6}", str(op.get("marker") or "")) else None
                st["thumb"], drew = t, True
            elif kind == "use_file":
                f = core.kit_dir(kid) / "files" / str(op.get("file") if op.get("file") in have else "")
                if not f.is_file():
                    raise ValueError("that file isn't attached")
                if op.get("as") == "music":
                    sound.load(f)
                    own["music"] = "file:" + f.name
                else:
                    import fitz
                    logo = f.with_name("logo.png")
                    if f != logo:
                        fitz.Pixmap(str(f)).save(str(logo))
                    own["logo"] = True
                out["videos"].add(vid)
            elif kind == "language" and op.get("code") in core.LANGS:
                out["languages"].add(op["code"])
            elif kind == "new_videos":
                out["plan"] = str(op["request"])[:2000]
            else:
                raise ValueError("I don't know how to do that")
        except (KeyError, IndexError, ValueError, TypeError, StopIteration, RuntimeError) as e:
            if isinstance(e, core.Quota):
                raise
            failed.append(str(e) or kind)
    st["own"] = own or None
    changed = {k: st[k] for k in ("script", "own", "thumb")} != {k: before[k] for k in ("script", "own", "thumb")} or bool(all_set)
    if changed:
        s["reviewed"] = s.get("reviewed", False) and all(x["kind"] != "diagram" or x.get("diagram") for x in s["scenes"])
        _put(kid, vid, st)
        if all_set:
            core.edit_kit(kid, lambda k: k["settings"].update(all_set))
            out["videos"] |= {p.parent.name for p in (core.kit_dir(kid) / "videos").glob("*/script.json")}
        if drew:
            say("Making the thumbnail")
            maker.thumbnail(kid, vid)
    reply = str(r.get("reply") or "Done.") + (f" One part didn't work: {'; '.join(failed)}." if failed else "")
    book["log"] += [{"who": "you", "text": said}, {"who": "studio", "text": reply}]
    if changed:
        book["undo"] = (book["undo"] + [{"said": said, "was": before, "all": sorted(all_set)}])[-15:]
    core.save(maker.vdir(kid, vid) / "edits.json", book)
    return out


def undo(kid, vid):
    """Back to before the last prompt. True if the whole project's settings went back too."""
    book = log(kid, vid)
    if not book["undo"]:
        raise ValueError("There is nothing to undo.")
    u = book["undo"].pop()
    _put(kid, vid, u["was"])
    if u["all"]:
        core.edit_kit(kid, lambda k: [k["settings"].__setitem__(x, u["was"]["project"][x]) if x in u["was"]["project"] else k["settings"].pop(x, None) for x in u["all"]] and None)
    if u["was"]["thumb"]:
        maker.thumbnail(kid, vid)
    else:
        (maker.vdir(kid, vid) / "thumb.jpg").unlink(missing_ok=True)
    book["log"].append({"who": "studio", "text": f"Undone: “{u['said']}”"})
    core.save(maker.vdir(kid, vid) / "edits.json", book)
    return bool(u["all"])
