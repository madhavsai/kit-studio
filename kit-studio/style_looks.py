"""Turns every style in the style library into a look Kit Studio can draw with: python style_looks.py   (writes static/style-looks.json)
Colours, type and background come from the film we made in that style; when a film is painted pictures, the colours are read from a frame of it.
Run it again after the library is rebuilt."""
import base64, colorsys, io, json, re
from pathlib import Path
from urllib.parse import quote, unquote

from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
VG = HERE.parent / "video generation"
LIB = VG / "style-library"
KIT = json.loads((HERE / "static/looks.json").read_text(encoding="utf-8"))
# styles that already are a Kit Studio look
SAME = {"v-kit-whiteboard": "light", "k-chalk": "chalk", "k-dark": "dark", "v-article-live": "live", "v-clay-lesson": "clay", "v-bold-flat": "boldflat",
        "v-marker-board": "marker", "v-lesson-dark": "lessondark", "v-manim-dark": "manim", "t-whiteboard": "marker", "t-chalkboard": "chalk"}
SAME |= {"v-article-story": "live", "v-clay-reel": "clay", "v-promo-reels": "clay"}        # other videos in a look that is already there
# type that stays readable in small labels; every other family is used for headings only
READS = set("""Quicksand|Jost|Outfit|Figtree|Sora|Nunito|Comfortaa|Raleway|EB Garamond|Mulish|Exo 2|Josefin Sans|Andika|Urbanist|Albert Sans|Red Hat Display|Instrument Sans|Saira|
Hanken Grotesk|Roboto Flex|Plus Jakarta Sans|IBM Plex Mono|Courier Prime|Eczar|Alegreya|Space Grotesk|Archivo|Inter|Montserrat|Barlow|Libre Franklin|Patrick Hand|Poppins|Cardo|
Fira Sans|PT Sans|Manrope|Varela Round|Source Sans 3|Overpass|Work Sans|Nunito Sans|Titillium Web|Encode Sans|Hind|Mali|Libre Baskerville|Space Mono|JetBrains Mono|Karla|Lexend|
Fraunces|Be Vietnam Pro|Crimson Pro|Fira Code|Cabin|Gabarito|Bitter|Tenor Sans|Inter Tight|Source Serif 4|Bricolage Grotesque|Rethink Sans|Schibsted Grotesk|Arimo|Asap|
Wix Madefor Display|Familjen Grotesk|Atkinson Hyperlegible|Geologica|Kumbh Sans|Spline Sans|Lexend Deca|Afacad|Red Hat Mono|DM Sans|Geist|Alegreya Sans|Reddit Sans|Newsreader|
Signika|Libre Caslon Text|Onest|Questrial|Host Grotesk|Hubot Sans|Exo|Source Code Pro|Sofia Sans|Domine|Barlow Semi Condensed|B612 Mono|Spectral|Tinos|Rubik|Baloo 2|Fredoka|
Playfair Display|Chakra Petch|Kanit|Share Tech Mono|Funnel Display|Oxanium|Short Stack|Itim""".replace("\n", "").split("|"))


def rgb(c):
    c = str(c).strip()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", c): c = "#" + "".join(x * 2 for x in c[1:])
    if re.fullmatch(r"#[0-9a-fA-F]{6,8}", c): return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
    return None


def hx(c): return "#%02x%02x%02x" % tuple(max(0, min(255, round(x))) for x in c)
def mix(a, b, k): return tuple(x + (y - x) * k for x, y in zip(a, b))
def lum(c): return sum(w * ((x / 255 / 12.92) if x / 255 <= .04045 else ((x / 255 + .055) / 1.055) ** 2.4) for w, x in zip((.2126, .7152, .0722), c))
def con(a, b): x, y = sorted((lum(a), lum(b)), reverse=True); return (x + .05) / (y + .05)
def sat(c): return colorsys.rgb_to_hsv(*(x / 255 for x in c))[1]


def reads(c, on, least):
    """The same colour, moved towards black or white only as far as needed to be seen on every one of `on`."""
    to = max(((0, 0, 0), (255, 255, 255)), key=lambda e: min(con(e, o) for o in on))
    for i in range(41):
        d = mix(c, to, i / 40)
        if min(con(d, o) for o in on) >= least: return d
    return to


def over(c, bg):
    """rgba(...) laid on the background."""
    m = re.fullmatch(r"rgba?\(([^)]+)\)", str(c).replace(" ", ""))
    if not m: return rgb(c)
    v = [float(x) for x in m[1].split(",")]
    return mix(bg, v[:3], v[3] if len(v) > 3 else 1)


def frame(p):
    """Colours of a picture: background, words, accents."""
    im = Image.open(p).convert("RGB").resize((160, 90))
    q = im.quantize(24, kmeans=2); pal = q.getpalette(); cs = sorted(((n, tuple(pal[i * 3:i * 3 + 3])) for n, i in q.getcolors()), reverse=True)
    top = cs[0][1]
    mean = sum(n * lum(c) for n, c in cs) / sum(n for n, _ in cs)
    bg = mix(top if (lum(top) < .2) == (mean < .2) else (20, 22, 28) if mean < .2 else (246, 242, 234), (12, 13, 18) if mean < .2 else (252, 249, 243), .55 if mean < .2 else .72)
    acc = []
    for n, c in sorted(cs, key=lambda x: -(sat(x[1]) * (max(x[1]) / 255) * (x[0] ** .25))):
        if all(sum(abs(a - b) for a, b in zip(c, d)) > 90 for d in acc): acc.append(c)
    return bg, acc[:4]


def wash(p, bg):
    """A picture film's own colours, blurred away to a soft backdrop (a few hundred bytes)."""
    im = Image.open(p).convert("RGB").resize((192, 108)).filter(ImageFilter.GaussianBlur(20)).resize((32, 18))
    im = Image.blend(im, Image.new("RGB", im.size, tuple(round(x) for x in bg)), .74); b = io.BytesIO(); im.save(b, "JPEG", quality=85)
    return im, "url(data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode() + ") center/cover"


def backdrop(kind, cs, bg, line, ac):
    a, b = (hx(cs[0]), hx(cs[-1])) if len(cs) > 1 else (hx(bg), hx(bg)); l = hx(mix(bg, line, .4)); base = f"linear-gradient({a},{b})"
    out = []
    for k in kind:
        if k in ("grid", "blue", "circuit", "topo", "matrix"): out += [f"linear-gradient({l} 1px,transparent 1px) 0 0/60px 60px", f"linear-gradient(90deg,{l} 1px,transparent 1px) 0 0/60px 60px"]
        if k in ("dots", "half"): out.append(f"radial-gradient(circle,{l} {3 if k == 'half' else 2}px,transparent {4 if k == 'half' else 3}px) 0 0/36px 36px")
        if k == "stars": out += [f"radial-gradient(circle at {x}% {y}%,{hx(mix(bg, line, .9))} {r}px,transparent {r + 1}px) 0 0/{w}px {w}px" for x, y, r, w in ((20, 30, 1.5, 310), (70, 65, 1, 230), (45, 85, 2, 470))]
        if k == "rays": out.append(f"repeating-conic-gradient(from 0deg at 50% 50%,{hx(mix(bg, ac, .10))}55 0 9deg,transparent 9deg 18deg)")
        if k in ("spot", "aurora", "mesh", "stars", "paper", "parch", "desk", "cork"): base = f"radial-gradient(circle at 50% 42%,{a},{b} 85%)"
    return ",".join(out + [base])


def make(bg, ac, ink=None, pan=None, font="Inter", body=None, back=None, on=None):
    on = [bg] + (on or [])
    ink = reads(ink or (mix(bg, (255, 255, 255), .93) if lum(bg) < .2 else mix(bg, (10, 12, 20), .9)), on, 8 if len(on) == 1 else 7)
    p = pan and over(pan, bg)
    if not p or con(p, ink) < 6: p = mix(bg, (255, 255, 255), .09 if lum(bg) < .2 else .6)
    if con(p, ink) < 6: p = bg
    al = on + [p]
    ac = [c for c in ac if c and con(c, bg) > 1.15] or [mix(ink, (47, 107, 232), .6)]
    base = list(ac)
    while len(ac) < 6:                                      # more colours in the same mood: the same ones, turned on the colour wheel
        h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in base[len(ac) % len(base)]))
        ac.append(tuple(x * 255 for x in colorsys.hsv_to_rgb((h + .09 * (len(ac) - len(base) + 1)) % 1, s, v)))
    see = [reads(c, al, 3.2) for c in ac]
    red = min(ac, key=lambda c: abs(c[0] - 215) + abs(c[1] - 60) + abs(c[2] - 50))
    warn = red if red[0] > 170 and red[1] < 140 and red[2] < 140 else (214, 64, 48)
    soft = reads(mix(ink, bg, .34), al, 4.6)
    kinds = dict(zip(("process", "actor", "store", "data", "decision", "model"), see)) | {"external": soft, "guard": reads(warn, al, 3.2)}
    mark = next((c for c in ac if con(c, bg) >= 1.8), see[0])
    return {"bg": hx(bg), "ink": hx(ink), "soft": hx(soft), "panel": hx(p), "line": hx(mix(ink, p, .72)), "accent": hx(see[0]), "marker": hx(mark), "warn": hx(reads(warn, al, 4.5)),
            "k": {k: hx(c) for k, c in kinds.items()}, "font": body if body in READS else font if font in READS else "Inter", "head": font, "texture": "", "fit": True} | ({"back": back} if back else {})


def film(d, thumb):
    """From the film's own drawing data."""
    k = d.get("look") or {}
    font = k.get("font") or "Inter"
    if not k.get("bgk"):
        bg, ac = frame(thumb); im, back = wash(thumb, bg)
        if rgb(k.get("col")) and sat(rgb(k["col"])) > .35: ac.insert(0, rgb(k["col"]))
        return make(bg, ac, font=font, body=k.get("f2"), back=back, on=[c for _, c in im.getcolors(9999)][::7])
    bg, cs = rgb(k["bgk"]), [c for c in map(rgb, k.get("bgc") or []) if c]
    ink = rgb(k["ink"]) or (20, 20, 20)
    if any(con(c, ink) < 4.5 for c in cs): cs = [mix(bg, c, .3) for c in cs]
    if any(con(c, ink) < 4.5 for c in cs): cs = []
    kind = [k.get("bg") or "flat"]; kind = kind[0] if isinstance(kind[0], list) else kind
    back = backdrop(kind, cs or [bg], bg, ink, rgb(k["ac"][0]) or ink) if cs or kind != ["flat"] else None
    return make(bg, [rgb(c) for c in k["ac"]], ink, k.get("pan"), font, k.get("f2"), back, cs)


def sample(i):
    """From a style's small drawing: its first big shape is the background, its words are the ink."""
    svg, p = i["svg"], i["prompt"]
    fills = [m for m in re.findall(r'(?:fill|stroke|stop-color)="(#[0-9a-fA-F]{3,6})"', svg)]
    first = re.search(r'<rect[^>]*width="320"[^>]*fill="(#[0-9a-fA-F]{3,6})"', svg); named = re.findall(r"#[0-9a-fA-F]{6}", p)
    bg = rgb(first[1]) if first else rgb((named or fills or ["#f7f7f4"])[0])
    text = re.search(r'<text[^>]*fill="(#[0-9a-fA-F]{3,6})"', svg)
    ac = []
    for c in map(rgb, named + sorted(set(fills), key=lambda c: -fills.count(c))):
        if c and sat(c) > .3 and con(c, bg) > 1.3 and all(sum(abs(a - b) for a, b in zip(c, d)) > 70 for d in ac): ac.append(c)
    f = re.search(r"font-family=\"'?([A-Z][\w ]+?)'?[,\"]", svg)
    return make(bg, ac[:6], rgb(text[1]) if text else None, font=f[1] if f and f[1] not in ("Georgia", "Consolas", "Arial", "Courier New", "Comic Sans MS", "Times New Roman") else "Inter")


def main():
    films = {}
    for f in sorted((VG / "style-samples/batches").glob("[0-9][0-9].json")): films |= json.loads(f.read_text(encoding="utf-8"))
    items = [i for i in json.loads((LIB / "library.json").read_text(encoding="utf-8")) if i["origin"] != "Hop (free)" and i["kind"] != "Our caption presets"]
    out, same, left = {}, {}, []
    small = HERE / "static/style-thumbs"; small.mkdir(exist_ok=True)
    for i in items:
        pic = next((p for p in (LIB / unquote(u) for u in (i.get("thumb"), i.get("poster"), *(i.get("images") or [])[:1]) if u) if p.is_file()), None)
        key = i["id"][2:] if i["id"].startswith("t-") and i["id"][2:] in KIT else SAME.get(i["id"])
        if key: same[i["id"]] = key; continue
        if i["id"] in films and pic: look = film(films[i["id"]], pic)
        elif i.get("svg"): look = sample(i)
        elif pic:
            bg, ac = frame(pic); im, back = wash(pic, bg); look = make(bg, ac, back=back, on=[c for _, c in im.getcolors(9999)][::7])
        else: left.append(i["id"]); continue
        name = f"{i['num']}. {i['name']}" if i.get("num") else i["name"]
        if not pic and i.get("svg"): (small / f"{i['id']}.svg").write_text(i["svg"], encoding="utf-8")
        out[i["id"]] = look | {"name": name, "kind": i["kind"], "num": i.get("num"), "note": i.get("note") or "", "thumb": "/library/" + quote(pic.resolve().relative_to(HERE.parent).as_posix()) if pic else f"/style-thumbs/{i['id']}.svg",
                               "film": i.get("own") and "/library/" + quote((LIB / unquote(i["own"])).resolve().relative_to(HERE.parent).as_posix())}
    nums = {v["num"] for v in out.values()} - {None}
    assert nums == set(range(1, max(nums) + 1)), "a numbered style is missing"
    (HERE / "static/style-looks.json").write_text(json.dumps({"styles": out, "same": same}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(out), "styles,", len(nums), "numbered,", len(same), "already looks; left out:", left)


if __name__ == "__main__":
    main()
