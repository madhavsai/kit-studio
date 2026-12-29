"""Uploaded material -> numbered pages of text."""
import io
import re

MAX_CHARS = 450_000           # about 110k tokens: what fits comfortably in one free-tier request


class CannotRead(ValueError):
    """Shown to the user as it is."""


def _clean(t):
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", t or "")).strip()


def _chunks(paras, size=2800):
    """Text without real pages is numbered in sections of about a page."""
    out, cur = [], ""
    for p in paras:
        if cur and len(cur) + len(p) > size:
            out.append(cur.strip()); cur = ""
        cur += p + "\n\n"
    return out + ([cur.strip()] if cur.strip() else [])


def _html(data):
    """The readable text of a web page: no menus, scripts or buttons; headings, list items and table rows kept apart."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(data, "lxml")
    for t in soup(["head", "script", "style", "noscript", "template", "svg", "nav", "footer", "button", "select", "iframe"]):
        t.decompose()
    for s in soup.find_all(string=True):
        if not s.find_parent("pre"):
            s.replace_with(type(s)(re.sub(r"\s+", " ", s)))
    for t in soup.find_all(["br", "tr"]):
        t.insert_after("\n")
    for t in soup.find_all(["td", "th"]):
        if t.find_next_sibling(["td", "th"]):
            t.append(" | ")
    for t in soup.find_all("li"):
        t.insert(0, "\n- ")
    for t in soup.find_all(["p", "div", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "pre", "blockquote", "summary"]):
        t.insert_before("\n\n")
        t.insert_after("\n\n")
    return re.sub(r" *\n *", "\n", soup.get_text())


def read(name, data):
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if ext == "pdf":
        import fitz
        try:
            doc = fitz.open(stream=data, filetype="pdf")
        except Exception:
            raise CannotRead(f"{name} could not be opened. It may be damaged.")
        if doc.needs_pass:
            raise CannotRead(f"{name} is password protected. Remove the password and upload it again.")
        pages = [_clean(p.get_text("text", sort=True)) for p in doc]
        if sum(map(len, pages)) < 40 * max(1, len(pages)):
            raise CannotRead(f"{name} has almost no text in it: it looks like scanned pictures. Upload a version with selectable text, or paste the text.")
        return "page", pages
    if ext == "docx":
        import docx
        from docx.table import Table
        try:
            d = docx.Document(io.BytesIO(data))
        except Exception:
            raise CannotRead(f"{name} could not be opened as a Word file.")
        paras = []
        for b in d.iter_inner_content():
            paras.append("\n".join(" | ".join(c.text.strip() for c in r.cells) for r in b.rows) if isinstance(b, Table) else b.text)
        return "section", _chunks([p for p in map(_clean, paras) if p])
    if ext in ("txt", "md", "markdown"):
        return "section", _chunks(_clean(data.decode("utf-8", "replace")).split("\n\n"))
    if ext in ("html", "htm"):
        text = _clean(_html(data))
        if len(text) < 200:
            raise CannotRead(f"{name} has almost no text in it: the page probably loads its text from the internet. Open it in the browser, copy the text and paste it here.")
        return "section", _chunks(text.split("\n\n"))
    raise CannotRead(f"{name}: only PDF, Word (.docx), HTML, text and Markdown files can be read.")


def number(sources, first=None, last=None):
    """[(unit, pages)] -> (unit, [{n, text}]), numbered straight through."""
    unit = sources[0][0] if len({u for u, _ in sources}) == 1 else "section"
    pages = [{"n": i + 1, "text": t} for i, t in enumerate(p for _, ps in sources for p in ps)]
    total = len(pages)
    pages = [p for p in pages if (first or 1) <= p["n"] <= (last or total) and p["text"]]
    size = sum(len(p["text"]) for p in pages)
    if size < 200:
        raise CannotRead("There isn't enough text to make a lesson from. Add more material.")
    if size > MAX_CHARS:
        raise CannotRead(f"This is too long to read in one go ({total} {unit}s). Choose a smaller range, about {max(1, int(total * MAX_CHARS / size))} {unit}s at a time.")
    return unit, pages


def excerpt(pages, spec, limit=60_000):
    """The text of "1-4, 7" (or everything when the range can't be read)."""
    want = set()
    for a, b in re.findall(r"(\d+)\s*(?:[-–—]|to)?\s*(\d+)?", str(spec or "")):
        want |= set(range(int(a), min(int(b or a), int(a) + 400) + 1))
    use = [p for p in pages if p["n"] in want] or pages
    return as_text(use)[:limit]


def as_text(pages):
    return "\n\n".join(f"[{p['n']}]\n{p['text']}" for p in pages)
