"""What goes next to a video when it's posted: titles, description, tags, caption and chapters."""
import re

import core
import maker
from core import ask

POST = """Write the text to post with this {what}. Audience: {audience}.
Plain, specific and true to the script: promise only what the video delivers. No emojis, no clickbait, no invented numbers.{cta}

SCRIPT:
{script}

Return ONLY JSON: {{"titles": [3 different titles, each under {n} characters], "description": "{desc}",
"tags": [8-12 search phrases people would type], "hashtags": [3-5 hashtags]}}"""


def chapters(line):
    """YouTube's rules: the first starts at 0:00, at least three, each 10 seconds or longer."""
    out = []
    for s in line["scenes"]:
        if s.get("title") and (not out or s["start"] - out[-1][0] >= 10):
            out.append((s["start"] if out else 0, s["title"]))
    if out and line["total"] - out[-1][0] < 10:
        out.pop()
    return "\n".join(f"{int(t // 60)}:{int(t % 60):02} {name}" for t, name in out) if len(out) >= 3 else ""


def text(kid, vid, lang):
    k, folder = core.get_kit(kid), maker.vdir(kid, vid)
    s, line = core.load(folder / "script.json"), core.load(folder / lang / "timeline.json")
    if not s or not line:
        raise RuntimeError("Make the video first.")
    short, cta = s["form"] == "short", k["settings"].get("cta")
    r = ask(POST.format(what="vertical short (Reels, Shorts)" if short else "YouTube video", audience=k["settings"].get("audience") or "beginners",
                        cta=f"\nWork this in: {cta}" if cta else "", script="\n".join(b["say"] for x in s["scenes"] for b in x["beats"]), n=60 if short else 70,
                        desc="a caption: a first line that makes people stop, then 2-3 short lines" if short else
                        "two short paragraphs: the first says what the viewer will be able to do, the second what the video covers"))
    r = r if isinstance(r, dict) else {}
    words = lambda key: [str(x).strip() for x in r.get(key) or [] if str(x).strip()]
    out = {"titles": words("titles")[:3], "description": str(r.get("description") or "").strip(), "tags": words("tags"),
           "hashtags": ["#" + re.sub(r"\W+", "", x) for x in words("hashtags")], "chapters": "" if short else chapters(line), "made": maker.status(kid, vid, lang).get("made")}
    if not out["titles"] or not out["description"]:
        raise RuntimeError("The text came back incomplete. Try again.")
    core.save(folder / lang / "post.json", out)
    return out
