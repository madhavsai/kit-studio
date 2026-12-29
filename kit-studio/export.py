"""A ready-to-teach kit for one buyer: videos with their logo, slides, teacher notes and a quiz, zipped."""
import json
import re
import shutil
import subprocess
import zipfile

import core
import script as words
from core import ask
from maker import status, vdir
from reader import excerpt

NOTES = """Write the teaching material that goes with this video lesson. A teacher will use it in class.
Base it only on the script and the source material.

SCRIPT: {script}

Return ONLY JSON: {{"aim": "what students can do after the lesson, one sentence",
"before": "one question to open the class with", "steps": ["4-6 things to do or say while teaching, in order"],
"mistakes": ["2-3 common misunderstandings and how to correct them"], "activity": "one 10-minute exercise with clear steps",
"quiz": [5 of {{"q": "...", "options": ["four options"], "answer": 0-3, "why": "one sentence"}}]}}

SOURCE MATERIAL:
{source}"""


def notes(kid, vid, lang):
    s = core.load(vdir(kid, vid) / "script.json")
    f = vdir(kid, vid) / "notes.json"
    n = core.load(f)
    text = json.dumps([[b["say"] for b in x["beats"]] for x in s["scenes"]], ensure_ascii=False)
    if not n or n.get("for") != text:
        src = excerpt(core.load(core.kit_dir(kid) / "pages.json")["pages"], s["pages"], 30000)
        r = ask(NOTES.format(script=text, source=src))
        r = r if isinstance(r, dict) else {}
        n = {k: str(r.get(k) or "") for k in ("aim", "before", "activity")} | {k: [str(x) for x in r.get(k) or []] for k in ("steps", "mistakes")}
        n["quiz"] = [{"q": str(q["q"]), "options": [str(o) for o in q["options"]], "answer": int(q["answer"]), "why": str(q.get("why") or "")}
                     for q in r.get("quiz") or [] if isinstance(q, dict) and q.get("q") and len(q.get("options") or []) == 4 and str(q.get("answer")) in ("0", "1", "2", "3")]
        if not n["steps"] or not n["quiz"]:
            raise RuntimeError("The notes came back incomplete. Try again.")
        n["for"] = text
        core.save(f, n)
    if lang == "en":
        return n
    flat = [n["aim"], n["before"], n["activity"], *n["steps"], *n["mistakes"]] + [x for q in n["quiz"] for x in (q["q"], q["why"], *q["options"])]
    tm = words.translate(kid, lang, [(x, False) for x in flat if any(c.isalpha() for c in x)])
    t = lambda x: tm.get(x, x)
    return {k: t(n[k]) for k in ("aim", "before", "activity")} | {k: [t(x) for x in n[k]] for k in ("steps", "mistakes")} | {
        "quiz": [{"q": t(q["q"]), "options": [t(o) for o in q["options"]], "answer": q["answer"], "why": t(q["why"])} for q in n["quiz"]]}


def document(path, title, buyer, logo, lessons, quiz):
    import docx
    from docx.shared import Inches
    d = docx.Document()
    if logo:
        d.add_picture(str(logo), height=Inches(0.6))
    d.add_heading(title, 0)
    if buyer:
        d.add_paragraph(buyer)
    for name, n in lessons:
        d.add_heading(name, 1)
        if quiz:
            for i, q in enumerate(n["quiz"], 1):
                d.add_paragraph(f"{i}. {q['q']}")
                for k, o in enumerate(q["options"]):
                    d.add_paragraph(f"{'ABCD'[k]}. {o}", style="List 2")
            continue
        for head, body in (("Aim", n["aim"]), ("Open with", n["before"]), ("Teach", n["steps"]), ("Common mistakes", n["mistakes"]), ("Activity", n["activity"])):
            d.add_heading(head, 2)
            if isinstance(body, str):
                d.add_paragraph(body)
            else:
                for i, x in enumerate(body, 1):
                    d.add_paragraph(f"{i}. {x}" if head == "Teach" else x, style="List 2" if head == "Teach" else "List Bullet")
    if quiz:
        d.add_page_break()
        d.add_heading("Answers", 1)
        for name, n in lessons:
            d.add_heading(name, 2)
            for i, q in enumerate(n["quiz"], 1):
                d.add_paragraph(f"{i}. {'ABCD'[q['answer']]}. {q['why']}")
    d.save(path)


def brand(src, dst, logo):
    """The buyer's logo in the bottom-right corner (top-right on vertical videos, clear of the phone app's buttons)."""
    if not logo:
        return shutil.copy(src, dst)
    tall = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=height", "-of", "csv=p=0", str(src)],
                          capture_output=True, text=True).stdout.strip().startswith("1920")
    pos = "W-w-60:90" if tall else "W-w-36:H-h-28"
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-i", str(logo), "-filter_complex",
                        f"[1]scale=w='min(260,iw*64/ih)':h=-1[l];[0][l]overlay={pos}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(dst)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("The logo could not be added to a video: " + r.stderr[-200:])


def build(kid, lang, buyer, logo, say):
    import fitz
    cur = core.get_kit(kid)["approved"]["curriculum"]
    ready = [(form, v) for form in ("long", "short") for v in cur[form] if status(kid, v["id"], lang)["state"] == "done"]
    if not ready:
        raise RuntimeError(f"No {core.LANGS[lang]} videos are finished yet.")
    safe = lambda s: re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "", s).strip(" .")[:70] or "video"
    out = core.kit_dir(kid) / "exports"
    folder = out / "making"
    shutil.rmtree(folder, ignore_errors=True)
    lessons, num = [], {"long": 0, "short": 0}
    for i, (form, v) in enumerate(ready):
        num[form] += 1
        name = f"{num[form]:02} {safe(v['title'])}"
        say(f"Packing {i + 1} of {len(ready)}: {v['title']}")
        d = folder / ("Lessons" if form == "long" else "Shorts")
        d.mkdir(parents=True, exist_ok=True)
        src = vdir(kid, v["id"]) / lang
        brand(src / "video.mp4", d / f"{name}.mp4", logo)
        shutil.copy(src / "subtitles.vtt", d / f"{name}.vtt")
        if (src.parent / "thumb.jpg").exists():
            shutil.copy(src.parent / "thumb.jpg", d / f"{name} - thumbnail.jpg")
        p = core.load(src / "post.json")
        if p:
            (d / f"{name} - post.txt").write_text("\n\n".join(x for x in ["\n".join(p["titles"]), p["description"], p["chapters"], " ".join(p["hashtags"]), "Tags: " + ", ".join(p["tags"])] if x), encoding="utf-8")
        if form == "long":
            pdf = fitz.open()
            for img in sorted((src / "slides").glob("*.jpg")):
                p = pdf.new_page(width=960, height=540)
                p.insert_image(p.rect, filename=str(img))
                if logo:
                    p.insert_image(fitz.Rect(810, 492, 945, 528), filename=str(logo))
            (folder / "Slides").mkdir(exist_ok=True)
            pdf.save(folder / "Slides" / f"{name}.pdf", deflate=True)
            say(f"Writing the notes and quiz: {v['title']}")
            lessons.append((v["title"], notes(kid, v["id"], lang)))
    if lessons:
        document(folder / "Teacher notes.docx", cur["title"], buyer, logo, lessons, False)
        document(folder / "Quiz.docx", cur["title"], buyer, logo, lessons, True)
    name = f"{safe(cur['title'])} - {core.LANGS[lang]}" + (f" - {safe(buyer)}" if buyer else "") + ".zip"
    say("Making the zip file")
    with zipfile.ZipFile(out / "making.zip", "w", zipfile.ZIP_STORED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(folder))
    (out / "making.zip").replace(out / name)
    shutil.rmtree(folder, ignore_errors=True)
    return name
