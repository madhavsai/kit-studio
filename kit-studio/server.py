"""Kit Studio: material in, approved curriculum, finished teaching videos out. Local only (127.0.0.1).

    python -m uvicorn server:app --host 127.0.0.1 --port 8076      (or double-click start.bat)
"""
import contextlib
import datetime
import importlib.util
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback
from typing import List

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import core
import curriculum
import edit
import export
import maker
import options
import post
import reader
import script as words
import tutor
import voice


@contextlib.asynccontextmanager
async def life(app):
    for f in core.KITS.glob("*/kit.json"):                    # nothing is running after a restart
        k = core.load(f)
        if k.get("busy"):
            k["error"] = "Kit Studio was closed while it was working. Try that again."
            k["busy"] = None
            core.save(f, k)
    maker.start()
    yield


app = FastAPI(title="Kit Studio", lifespan=life)


@app.middleware("http")
async def local_only(request: Request, call_next):
    """Other websites open in the same browser must not be able to use this app."""
    if request.headers.get("host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
        return JSONResponse({"detail": "Local use only."}, 403)
    origin = request.headers.get("origin")
    if request.method != "GET" and origin and not re.fullmatch(r"http://(127\.0\.0\.1|localhost)(:\d+)?", origin):
        return JSONResponse({"detail": "Local use only."}, 403)
    resp = await call_next(request)
    resp.headers.setdefault("Cache-Control", "no-cache")
    return resp


@app.exception_handler(KeyError)
async def missing(request, exc):
    return JSONResponse({"detail": "That kit doesn't exist any more."}, 404)


def background(kid, what, fn):
    """One thinking task per kit at a time; the page shows `busy` until it's finished."""
    def claim(k):
        if k.get("busy"):
            raise HTTPException(409, "Still working on the last change.")
        k["busy"], k["error"] = {"what": what, "since": time.time()}, None
    core.edit_kit(kid, claim)

    def run():
        err = None
        try:
            fn()
        except Exception as e:
            traceback.print_exc()
            err = str(e)[:400]
        with contextlib.suppress(KeyError):
            core.edit_kit(kid, lambda k: k.update(busy=None, error=err))
    threading.Thread(target=run, daemon=True).start()


def used_ids(kid):
    v = core.kit_dir(kid) / "videos"
    return {p.name for p in v.glob("*")} if v.exists() else set()


def plan_now(kid):
    k = core.get_kit(kid)
    pages = core.load(core.kit_dir(kid) / "pages.json")
    cur = curriculum.plan(k["settings"], pages["unit"], pages["pages"])
    taken = used_ids(kid)
    for form in ("long", "short"):                             # never reuse the id of a video that was already made
        for v in cur[form]:
            if v["id"] in taken:
                v["id"] = curriculum._next_id(cur, form, taken)

    def put(k):
        if k.get("curriculum"):
            k["versions"].append({"curriculum": k["curriculum"], "said": "Planned again"})
        k["curriculum"] = cur
        n = len(pages["pages"])
        want = options.wanted(k["settings"])
        short = [f"{len(cur[f])} of the {w} {f if f == 'short' else 'lesson'}s" for f, w in zip(("long", "short"), want) if w and len(cur[f]) < w]
        if k["settings"].get("topic") or short:
            k["log"].append({"who": "studio", "text": (f"There was only enough for {' and '.join(short)} you asked for. Ask me for more here, or add material." if short else
                                                       "I planned this from the topic alone, using general knowledge, so check the facts before you post.")})
            return
        k["log"].append({"who": "studio", "text": f"I read {n} {pages['unit']}{'s' if n > 1 else ''} and planned this. Tell me what to change."})
    core.edit_kit(kid, put)


clean_settings = options.clean


# ---------------------------------------------------------------- kits
@app.get("/api/options")
def all_options():
    return options.for_page() | {"presets": options.presets()}


@app.post("/api/presets")
def save_preset(body: dict):
    try:
        return {"name": options.save_preset(body.get("name"), body.get("settings") or {})}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/favorites")
def set_favorite(body: dict):
    try:
        return {"favorites": options.favorite(body.get("id"), bool(body.get("on")))}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/api/presets/{name}")
def drop_preset(name: str):
    options.delete_preset(name)
    return {"ok": True}


@app.get("/api/voice")
def hear(voice_id: str = "af_heart", speed: float = 0.97):
    s = options.clean({"voice": voice_id, "speed": speed})
    return FileResponse(voice.sample(s["voice"], s["speed"]))


@app.get("/api/languages")
def languages():
    return core.LANGS


@app.get("/api/kits")
def kits():
    out = []
    for f in core.KITS.glob("*/kit.json"):
        k = core.load(f)
        out.append({"id": k["id"], "title": (k.get("curriculum") or {}).get("title") or k["name"], "created": k["created"], "busy": bool(k.get("busy"))})
    return sorted(out, key=lambda k: -k["created"])


@app.post("/api/kits")
async def new_kit(files: List[UploadFile] = File(default=[]), text: str = Form(""), topic: str = Form(""), settings: str = Form("{}"), first: str = Form(""), last: str = Form("")):
    sources, names, raw = [], [], []
    try:
        for f in files:
            if f.filename:
                data = await f.read()
                sources.append(reader.read(f.filename, data)); names.append(f.filename); raw.append((f.filename, data))
        if text.strip():
            sources.append(reader.read("pasted.txt", text.encode("utf-8"))); names.append("Pasted text")
        only_topic = not sources and bool(topic.strip())
        if only_topic:
            said = " ".join(topic.split())[:600]
            sources.append(("section", [f"There is no material for this project, only this topic: {said}. Use well-established general knowledge about it. "
                                        "Never invent numbers, studies, quotes, people or companies, and leave out anything you are not sure of."])); names.append(said[:80])
        if not sources:
            raise reader.CannotRead("Type a topic, add a file or paste some text first.")
        n = lambda s: int(s) if s.strip().isdigit() else None
        unit, pages = reader.number(sources, n(first), n(last))
    except reader.CannotRead as e:
        raise HTTPException(400, str(e))
    base = re.sub(r"\.\w+$", "", names[0])
    kid = f"{core.slug(base, 30)}-{datetime.datetime.now():%m%d%H%M%S}"
    d = core.KITS / kid
    (d / "source").mkdir(parents=True)
    for i, (name, data) in enumerate(raw):
        (d / "source" / f"{i + 1}-{re.sub(r'[^A-Za-z0-9._ -]+', '_', name)[-80:]}").write_bytes(data)
    core.save(d / "pages.json", {"unit": unit, "pages": pages})
    core.save(d / "kit.json", {"id": kid, "name": base, "created": time.time(), "sources": names, "settings": clean_settings(json.loads(settings) | {"topic": only_topic} | ({"notes": (json.loads(settings).get("notes") or "") + "\nFOCUS ON: " + topic.strip()} if topic.strip() and not only_topic else {})),
                               "page_count": len(pages), "unit": unit, "curriculum": None, "log": [], "versions": [], "approved": None, "busy": None, "error": None})
    background(kid, "Reading your material and planning the videos", lambda: plan_now(kid))
    return {"id": kid}


@app.get("/api/kits/{kid}")
def kit(kid: str):
    k = core.get_kit(kid)
    v = k.pop("versions", [])
    k["previous"] = v[-1]["curriculum"] if v else None
    k["videos"], k["files"], k["thumbs"] = {}, edit.files(kid), {p.parent.name: p.stat().st_mtime for p in (core.kit_dir(kid) / "videos").glob("*/thumb.jpg")}
    for p in (core.kit_dir(kid) / "videos").glob("*/*/status.json"):
        k["videos"].setdefault(p.parent.parent.name, {})[p.parent.name] = core.load(p)
    k["exports"] = sorted(f.name for f in (core.kit_dir(kid) / "exports").glob("*.zip") if f.name != "making.zip")
    return k


@app.delete("/api/kits/{kid}")
def delete_kit(kid: str):
    """Moved to data/deleted, not erased."""
    d = core.kit_dir(kid)
    if maker.busy(kid) or core.get_kit(kid).get("busy"):
        raise HTTPException(409, "Something is still being made in this kit. Stop it first.")
    (core.DATA / "deleted").mkdir(exist_ok=True)
    shutil.move(str(d), str(core.DATA / "deleted" / kid))
    return {"ok": True}


@app.post("/api/kits/{kid}/plan")
def replan(kid: str, body: dict):
    """Plan from scratch, with new options if given. The old plan can be brought back with Undo."""
    if core.get_kit(kid).get("busy"):
        raise HTTPException(409, "Still working on the last change.")
    core.edit_kit(kid, lambda k: k.update(settings=clean_settings(k["settings"] | body)))
    background(kid, "Reading your material and planning the videos", lambda: plan_now(kid))
    return {"ok": True}


@app.post("/api/kits/{kid}/feedback")
def feedback(kid: str, body: dict):
    said, target = str(body.get("text") or "").strip()[:3000], body.get("target") or None
    if not said:
        raise HTTPException(400, "Type what you'd like to change.")
    if not core.get_kit(kid).get("curriculum"):
        raise HTTPException(409, "There is no plan to change yet.")

    def run():
        core.edit_kit(kid, lambda k: k["log"].append({"who": "you", "text": said, "target": target}))
        pages = core.load(core.kit_dir(kid) / "pages.json")
        before = core.get_kit(kid)["curriculum"]
        new, reply = curriculum.change(before, said, target, pages["unit"], pages["pages"], used_ids(kid), core.get_kit(kid)["settings"].get("topic"))

        def put(k):
            if new != before:
                k["versions"].append({"curriculum": before, "said": said})
                k["curriculum"] = new
            k["log"].append({"who": "studio", "text": reply})
        core.edit_kit(kid, put)
    background(kid, "Changing the plan", run)
    return {"ok": True}


@app.post("/api/kits/{kid}/undo")
def undo(kid: str):
    def back(k):
        if k.get("busy"):
            raise HTTPException(409, "Still working on the last change.")
        if not k["versions"]:
            raise HTTPException(409, "There is nothing to undo.")
        k["curriculum"] = k["versions"].pop()["curriculum"]
        k["log"].append({"who": "studio", "text": "Undone. The plan is back to how it was before that change."})
    core.edit_kit(kid, back)
    return {"ok": True}


@app.get("/api/kits/{kid}/plan/{lang}")
def plan_in(kid: str, lang: str):
    """The plan translated, for reading only."""
    if lang not in core.LANGS:
        raise HTTPException(400, "Unknown language.")
    cur = core.get_kit(kid)["curriculum"]
    if lang == "en":
        return cur
    vs = cur["long"] + cur["short"]
    items = [cur["title"], cur["summary"]] + [x for v in vs for x in [v["title"], v.get("hook", ""), *[c["text"] for c in v["covers"]], *v["visuals"]]]
    items += [str(x.get(f) or "") for x in cur["left_out"] for f in ("what", "why")]
    try:
        tm = words.translate(kid, lang, [(x, False) for x in items if any(c.isalpha() for c in x)])
    except Exception as e:
        raise HTTPException(502, str(e)[:300])
    t = lambda x: tm.get(x, x)
    for v in vs:
        v.update(title=t(v["title"]), visuals=[t(x) for x in v["visuals"]], covers=[c | {"text": t(c["text"])} for c in v["covers"]])
        if v.get("hook"):
            v["hook"] = t(v["hook"])
    return cur | {"title": t(cur["title"]), "summary": t(cur["summary"]),
                  "left_out": [x | {f: t(str(x.get(f) or "")) for f in ("what", "why")} for x in cur["left_out"]]}


@app.post("/api/kits/{kid}/approve")
def approve(kid: str, body: dict):
    """Lock this version of the plan and start making the chosen videos."""
    ids, langs = [str(x) for x in body.get("videos") or []], [x for x in body.get("languages") or [] if x in core.LANGS]

    def put(k):
        if k.get("busy"):
            raise HTTPException(409, "Still working on the last change.")
        known = [v["id"] for v in (k["curriculum"] or {"long": [], "short": []})["long"] + (k["curriculum"] or {"short": []})["short"]]
        chosen = [i for i in known if i in ids]
        if not langs or not chosen:
            raise HTTPException(400, "Choose at least one video and one language.")
        new, old = json.loads(json.dumps(k["curriculum"])), (k.get("approved") or {}).get("curriculum") or {"long": [], "short": []}
        for form in ("long", "short"):                          # videos approved earlier and not chosen now stay exactly as they were
            was = {v["id"]: v for v in old[form]}
            now = [v if v["id"] in chosen else was.get(v["id"]) for v in new[form]]
            ids_now = {v["id"] for v in new[form]}
            new[form] = [v for v in now if v] + [v for v in old[form] if v["id"] not in ids_now]
        k["approved"] = {"curriculum": new, "at": time.time()}
        k["settings"]["languages"] = langs
        return chosen
    chosen, k = core.edit_kit(kid, put), core.get_kit(kid)
    started = 0
    for vid in chosen:
        want = maker.spec_hash(maker.find_spec(k, vid)[1], k)
        have = (core.load(maker.vdir(kid, vid) / "script.json") or {}).get("spec_hash")
        for lang in langs:
            s = maker.status(kid, vid, lang)
            if s["state"] == "done" and not s.get("stale") and have == want:
                continue                                       # already made from exactly this plan
            maker.add(kid, vid, lang, check_script=bool(body.get("check_script")), script_ok=False)
            started += 1
    return {"started": started}


# ---------------------------------------------------------------- videos
def guard(kid, vid, lang):
    core.kit_dir(kid)
    if not re.fullmatch(r"[ls]\d{1,3}", vid) or lang not in core.LANGS:
        raise HTTPException(404, "No such video.")


@app.get("/api/kits/{kid}/videos/{vid}/{lang}")
def video(kid: str, vid: str, lang: str):
    guard(kid, vid, lang)
    s = core.load(maker.vdir(kid, vid) / "script.json") or {"scenes": []}
    tm = core.load(words.memory(kid, lang), {}) if lang != "en" else {}
    scenes = [{"kind": x["kind"], "title": tm.get(x["title"], x["title"]), "problems": (x.get("diagram") or {}).get("problems") or [],
               "beats": [{"en": b["say"], "say": tm.get(b["say"], b["say"])} for b in x["beats"]]} for x in s["scenes"]]
    folder, book = maker.vdir(kid, vid) / lang, edit.log(kid, vid)
    return {"log": book["log"][-40:], "undo": len(book["undo"]), "post": core.load(folder / "post.json"), "settings": maker.settings(core.get_kit(kid), kid, vid), "status": maker.status(kid, vid, lang), "scenes": scenes, "fixed": s.get("fixed", []), "outside": s.get("outside", []),
            "corrected": s.get("corrected", {}), "timeline": core.load(folder / "timeline.json"), "slides": len(list((folder / "slides").glob("*.jpg")))}


def idle(kid, vid):
    """Every language shares the English script, so nothing may be using it while it changes."""
    if any(maker.status(kid, vid, lang)["state"] in ("queued", "working") for lang in core.LANGS):
        raise HTTPException(409, "This video is being made right now. Wait for it to finish, or stop it first.")


def mark_stale(kid, vid, only=None):
    for lang in core.LANGS:
        if (only is None or lang == only) and maker.status(kid, vid, lang)["state"] != "none":
            maker.set_status(kid, vid, lang, stale=True)


@app.post("/api/kits/{kid}/length")
def length(kid: str, body: dict):
    """One video longer or shorter than the rest."""
    def put(k):
        if k.get("busy") or not k.get("curriculum"):
            raise HTTPException(409, "Still working on the last change.")
        before = json.loads(json.dumps(k["curriculum"]))
        for form, key, low, high in (("long", "minutes", 1, 20), ("short", "seconds", 15, 180)):
            for v in k["curriculum"][form]:
                if v["id"] == body.get("id"):
                    try:
                        n = round(min(high, max(low, float(body.get("value")))), 1)
                    except (TypeError, ValueError):
                        raise HTTPException(400, "Type a number.")
                    v[key] = int(n) if n == int(n) or form == "short" else n
        if k["curriculum"] != before:
            k["versions"].append({"curriculum": before, "said": "Length"})
    core.edit_kit(kid, put)
    return {"ok": True}


@app.post("/api/kits/{kid}/settings")
def change_settings(kid: str, body: dict):
    """Voice, look, sound and output for every video of the project; the finished ones are out of date until they're made again."""
    changed = {}

    def put(k):
        new = clean_settings(k["settings"] | {x: body[x] for x in options.LATER if x in body})
        for x in edit.HOW:
            if options.get(new, x) != options.get(k["settings"], x):
                changed[x] = new[x]
        k["settings"] = new
    core.edit_kit(kid, put)
    made = [(p.parent.parent.name, p.parent.name) for p in (core.kit_dir(kid) / "videos").glob("*/*/video.mp4")]
    if changed:
        for vid, _ in made:
            f = maker.vdir(kid, vid) / "own.json"
            own = core.load(f)
            if own:                                             # a setting changed for all replaces the one a single video had
                core.save(f, {a: b for a, b in own.items() if a not in changed})
        for vid, lang in made:
            maker.set_status(kid, vid, lang, stale=True)
            if body.get("remake"):
                maker.add(kid, vid, lang)
    return {"changed": len(changed), "videos": len(made)}


@app.post("/api/kits/{kid}/resume")
def resume(kid: str):
    """Everything that stopped, failed or went out of date, in one go."""
    n = 0
    order = [v["id"] for f in ("long", "short") for v in ((core.get_kit(kid).get("approved") or {}).get("curriculum") or {"long": [], "short": []})[f]]
    for vid in order:
        for p in sorted(maker.vdir(kid, vid).glob("*/status.json")):
            s = core.load(p)
            if s["state"] in ("stopped", "error") or (s["state"] == "done" and s.get("stale")):
                maker.add(kid, vid, p.parent.name)
                n += 1
    return {"started": n}


@app.post("/api/kits/{kid}/files")
async def attach(kid: str, file: UploadFile = File(...)):
    """Your own music, logo or picture, to be used by prompt."""
    name = re.sub(r"[^\w. -]+", "_", os.path.basename(file.filename or "file"))[-80:].strip(" .")
    if not re.search(r"\.(png|jpe?g|webp|mp3|wav|m4a|aac|ogg|flac)$", name, re.I):
        raise HTTPException(400, "Attach a picture (PNG, JPG, WebP) or music (MP3, WAV, M4A).")
    folder = core.kit_dir(kid) / "files"
    folder.mkdir(exist_ok=True)
    (folder / name).write_bytes(await file.read())
    return {"name": name}


def ready_to_edit(kid, vid):
    if not (maker.vdir(kid, vid) / "script.json").exists():
        raise HTTPException(409, "Make the video first.")
    idle(kid, vid)


def made_in(kid, vid):
    return [p.parent.name for p in maker.vdir(kid, vid).glob("*/video.mp4")]


@app.post("/api/kits/{kid}/videos/{vid}/{lang}/prompt")
def prompt(kid: str, vid: str, lang: str, body: dict):
    """Change a video by saying what you want."""
    guard(kid, vid, lang)
    ready_to_edit(kid, vid)
    said = str(body.get("text") or "").strip()[:2000]
    if not said:
        raise HTTPException(400, "Type what you'd like to change.")
    k = core.get_kit(kid)

    def run():
        say = lambda t: core.edit_kit(kid, lambda k: k["busy"].update(what=t))
        todo = edit.run(kid, vid, lang, said, say)
        for v in sorted(todo["videos"], key=lambda v: v != vid):
            for l in made_in(kid, v) or ([lang] if v == vid else []):
                maker.set_status(kid, v, l, stale=True)
                maker.add(kid, v, l, first=v == vid)
        for l in todo["languages"]:
            maker.add(kid, vid, l)
        if todo["plan"]:
            say("Planning the new videos")
            pages = core.load(core.kit_dir(kid) / "pages.json")
            before = core.get_kit(kid)["curriculum"]
            new, reply = curriculum.change(before, "Add to the plan, and change nothing else: " + todo["plan"], None, pages["unit"], pages["pages"], used_ids(kid), k["settings"].get("topic"))

            def put(k):
                if new != before:
                    k["versions"].append({"curriculum": before, "said": todo["plan"]})
                    k["curriculum"] = new
                k["log"] += [{"who": "you", "text": todo["plan"]}, {"who": "studio", "text": reply}]
            core.edit_kit(kid, put)
            book = edit.log(kid, vid)
            book["log"].append({"who": "studio", "text": reply + " Approve it in the Plan tab and it will be made."})
            core.save(maker.vdir(kid, vid) / "edits.json", book)
    background(kid, "Working out the change", run)
    return {"ok": True}


@app.post("/api/kits/{kid}/videos/{vid}/{lang}/unprompt")
def unprompt(kid: str, vid: str, lang: str):
    guard(kid, vid, lang)
    ready_to_edit(kid, vid)
    if not edit.log(kid, vid)["undo"]:
        raise HTTPException(409, "There is nothing to undo.")

    def run():
        every = edit.undo(kid, vid)
        for v in sorted(used_ids(kid) if every else {vid}, key=lambda v: v != vid):
            for l in made_in(kid, v):
                maker.set_status(kid, v, l, stale=True)
                maker.add(kid, v, l, first=v == vid)
    background(kid, "Undoing the last change", run)
    return {"ok": True}


@app.post("/api/kits/{kid}/videos/{vid}/{lang}/post")
def posting(kid: str, vid: str, lang: str):
    guard(kid, vid, lang)
    background(kid, "Writing the title, description and tags", lambda: post.text(kid, vid, lang))
    return {"ok": True}


@app.post("/api/kits/{kid}/videos/{vid}/{lang}/rewrite")
def rewrite(kid: str, vid: str, lang: str):
    """A new script from the plan. The old one is kept next to it."""
    guard(kid, vid, lang)
    ready_to_edit(kid, vid)
    f = maker.vdir(kid, vid) / "script.json"
    f.replace(f.with_name(f"script-{datetime.datetime.now():%Y%m%d-%H%M%S}.json"))
    (maker.vdir(kid, vid) / "edits.json").unlink(missing_ok=True)
    maker.add(kid, vid, lang)
    return {"ok": True}


@app.get("/thumb/{kid}/{vid}")
def thumb(kid: str, vid: str):
    guard(kid, vid, "en")
    f = maker.vdir(kid, vid) / "thumb.jpg"
    if not f.exists():
        raise HTTPException(404, "No thumbnail yet.")
    return FileResponse(f)


@app.post("/api/kits/{kid}/videos/{vid}/{lang}/words")
def edit_words(kid: str, vid: str, lang: str, body: dict):
    """Correct what is said in one line. Costs nothing until the video is made again."""
    guard(kid, vid, lang)
    idle(kid, vid)
    text = " ".join(str(body.get("say") or "").split())[:600]
    if not text:
        raise HTTPException(400, "A line can't be empty.")
    with core.lock(kid):
        path = maker.vdir(kid, vid) / "script.json"
        s = core.load(path)
        try:
            sc, n = s["scenes"][int(body["scene"])], int(body["beat"])
            b = sc["beats"][n]
        except (KeyError, IndexError, ValueError, TypeError):
            raise HTTPException(409, "The script has changed. Reload the page.")
        if lang == "en":
            if b["say"] != text:
                b["say"] = text
                if sc.get("diagram"):
                    sc["diagram"]["explain"][n]["say"] = text
                core.save(path, s)
                mark_stale(kid, vid)
        else:
            tm = core.load(words.memory(kid, lang), {})
            tm[b["say"]] = text
            core.save(words.memory(kid, lang), tm)
            mark_stale(kid, vid, lang)
    return {"ok": True}


@app.post("/api/kits/{kid}/videos/{vid}/{lang}/scene")
def redo_scene(kid: str, vid: str, lang: str, body: dict):
    """Typed feedback on one scene: only that scene is rewritten or redrawn, then the video is made again."""
    guard(kid, vid, lang)
    idle(kid, vid)
    said = str(body.get("text") or "").strip()[:2000]
    if not said:
        raise HTTPException(400, "Type what you'd like to change.")

    def run():
        path = maker.vdir(kid, vid) / "script.json"
        s = core.load(path)
        i = int(body.get("scene") or 0)
        if not 0 <= i < len(s["scenes"]):
            raise RuntimeError("The script has changed. Reload the page.")
        pages = core.load(core.kit_dir(kid) / "pages.json")["pages"]
        new, redraw = words.redo(s, i, said, reader.excerpt(pages, s["pages"]))
        if redraw:
            new["picture_feedback"], new["old_diagram"] = redraw, s["scenes"][i].get("diagram")
        s["scenes"][i] = new
        core.save(path, s)
        mark_stale(kid, vid)
        maker.add(kid, vid, lang, first=True)
    background(kid, "Changing the scene", run)
    return {"ok": True}


@app.post("/api/kits/{kid}/videos/{vid}/{lang}/{action}")
def act(kid: str, vid: str, lang: str, action: str):
    guard(kid, vid, lang)
    if action == "stop":
        maker.stop(kid, vid, lang)
    elif action == "make":                                      # resume, try again, or make it again with the new words
        maker.add(kid, vid, lang)
    elif action == "confirm":                                   # the script has been read: go on to the voice
        maker.add(kid, vid, lang, script_ok=True)
    else:
        raise HTTPException(404, "Unknown action.")
    return {"ok": True}


@app.get("/media/{kid}/{vid}/{lang}/{name}")
def media(kid: str, vid: str, lang: str, name: str):
    guard(kid, vid, lang)
    folder = maker.vdir(kid, vid) / lang
    f = folder / name if name in ("video.mp4", "subtitles.vtt") else folder / "slides" / name if re.fullmatch(r"\d\d\.jpg", name) else None
    if not f or not f.exists():
        raise HTTPException(404, "Not made yet.")
    return FileResponse(f)


# ---------------------------------------------------------------- kits for buyers
@app.post("/api/kits/{kid}/export")
async def make_export(kid: str, lang: str = Form("en"), buyer: str = Form(""), logo: UploadFile = File(default=None)):
    if lang not in core.LANGS or not core.get_kit(kid).get("approved"):
        raise HTTPException(400, "Make at least one video first.")
    folder, path = core.kit_dir(kid) / "exports", None
    folder.mkdir(exist_ok=True)
    if logo is not None and logo.filename:
        import fitz
        try:
            pix = fitz.Pixmap(await logo.read())
        except Exception:
            raise HTTPException(400, "The logo must be a PNG or JPG picture.")
        path = folder / "logo.png"
        pix.save(path)

    def run():
        export.build(kid, lang, buyer.strip()[:80], path, lambda t: core.edit_kit(kid, lambda k: k["busy"].update(what=t)))
    background(kid, "Packing the kit", run)
    return {"ok": True}


@app.get("/api/kits/{kid}/exports/{name}")
def get_export(kid: str, name: str):
    folder = core.kit_dir(kid) / "exports"
    if name not in {f.name for f in folder.glob("*.zip")}:
        raise HTTPException(404, "No such file.")
    return FileResponse(folder / name, filename=name)


# ---------------------------------------------------------------- the style library and the editor for your own recordings
WORK = core.HERE.parent
LIBRARY, EDITOR = WORK / "video generation" / "style-library", WORK / "video generation" / "editor"
SHOWN = {".html", ".mp4", ".jpg", ".jpeg", ".png", ".webp", ".svg", ".gif", ".css", ".woff2"}


@app.get("/library/{path:path}")
def library(path: str):
    """The library links to pictures and videos all over the workspace: those, and nothing else, can be opened from here."""
    f = (WORK / path).resolve()
    inside = f.is_relative_to(WORK) and not any(p.startswith(".") or p == "imp" for p in f.relative_to(WORK).parts)
    if not inside or not f.exists() or (f.is_file() and f.suffix.lower() not in SHOWN):
        raise HTTPException(404, "Not in the library.")
    if f.is_dir():
        if (f / "index.html").exists() and f == LIBRARY:
            return FileResponse(f / "index.html")
        return JSONResponse({"folder": str(f)})
    return FileResponse(f)


def _editor():
    sys.path.append(str(EDITOR))                                # its own modules are called agent and render
    os.environ.setdefault("EDITOR_URL", f"http://127.0.0.1:{core.PORT}/editor")
    spec = importlib.util.spec_from_file_location("editor_server", EDITOR / "server.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["editor_server"] = m
    spec.loader.exec_module(m)
    return m


app.include_router(tutor.router)
if (EDITOR / "server.py").exists():
    app.mount("/editor", _editor().app, name="editor")
app.mount("/", StaticFiles(directory=core.HERE / "static", html=True), name="static")
