"""Diagrams, adapted 2026-12-04 from the live tutor (Gen ai applied/live-tutor/generate.py).

Two users: the video maker (draw_scene / review_scenes, at the bottom) draws a diagram to fit a scene's approved words;
the kit's live tutor (plan_v2 / draw_view) sketches one for a question the kit doesn't cover. The model only says what
exists and what connects to what; static/render2.js lays it out."""
import json
import re

from core import FAST, SMART, ask

KINDS = ["actor", "process", "model", "store", "data", "external", "decision", "guard"]

FIX_PROMPT = """Your diagram JSON failed these checks:
{problems}
Return the COMPLETE corrected JSON (same format), fixing every problem and changing nothing else.
YOUR PREVIOUS JSON:
{previous}"""


PICTURE_TYPES = {
    "system_flow": "components of a software / ML system and how requests or data flow between them (RAG, serving, K8s, voice bot)",
    "nn_architecture": "a neural network's layers or stages and the tensors flowing through them (CNN, ResNet, U-Net, transformer stack)",
    "nn_cell": "the inside of one cell / block built from operations (LSTM cell, attention head, transformer sublayer, residual block)",
    "neurons": "individual neurons and their connections (MLP, perceptron, forward pass and backprop)",
    "matrix_math": "matrices / vectors and how they combine (attention scores, LoRA B·A, embeddings, convolution kernel)",
    "sequence": "steps over tokens or time (decoding, KV cache growth, RNN unrolled, diffusion timesteps, tokenization)",
    "process_loop": "an iterative process or loop with a feedback path (training loop, agent loop, RLHF)",
    "comparison": "a side-by-side comparison of options",
    "concept": "any other idea, in any subject: things, people, stages or causes and how they relate",
    "timeline": "events or stages in order",
}

VOCAB2 = """THE DRAWING VOCABULARY v2. You never give positions: a layout engine places everything and routes the arrows,
so only say WHAT exists and WHAT connects to WHAT. Pick the shapes an expert would draw on a whiteboard for this idea.

Shapes (every element has "id" and "type"):
- layer:    {"type":"layer","label" (as in papers: "3×3 conv, 64" / "Multi-Head Attention" / "Linear 512→2048"),
             "op": conv|pool|norm|act|linear|attention|embed|dropout|other, "sub" (optional, e.g. "stride 2"), "repeat": N (optional), "detail": {...}}
             A neural-network LAYER (a learned or fixed transformation). Drawn as a coloured bar, like the boxes in a paper's figure.
- tensor:   {"type":"tensor","label","shape":[H,W,C] or [tokens,dim] (real numbers),"repeat": N (optional),"sub" (optional),"detail": {...}}
             DATA flowing through a network (input image, feature map, activations, embeddings), drawn as a 3D slab sized by its shape.
- op:       {"type":"op","symbol": one of "+","×","⊙","σ","tanh","softmax","ReLU","concat","norm","scale","mask","sum","route","copy",
             "label" (optional, max 3 words), "detail": {...}}   ONE elementwise / math operation (residual add, gate multiply, activation).
- neurons:  {"type":"neurons","label","count": units (real; only 6 are drawn),"role": input|hidden|output,"detail": {...}}
             A column of individual neurons; an edge between two neurons columns is drawn as all dense connections.
- matrix:   {"type":"matrix","label","rows": r,"cols": c (real sizes or symbols like "d"),"dims" (text, e.g. "d × r"),
             "frozen": true if not trained (optional),"values": [[small numbers]] (optional, max 4x4),"detail": {...}}
- sequence: {"type":"sequence","label","items": [2-8 short tokens / steps, e.g. ["The","cat","sat"] or ["x0","x1","…","xT"]],"detail": {...}}
- node:     {"type":"node","kind": actor|process|model|store|data|external|decision|guard,"label" (max 4 words),"sub" (max 6 words),"detail": {...}}
             A SYSTEM component (service, database, user, GPU, scheduler). Never use a node for a neural-network layer, tensor or operation.
             Outside software, a node is any thing, person, stage or idea (kind then only sets its colour).
- group:    {"type":"group","label","members":[ids],"repeat": N (optional: the block is stacked N times, e.g. 6 encoder layers)}
             A dashed region around the elements of one block. Groups may contain groups; each element is in at most one group.
- edge:     {"type":"edge","from","to","label" (max 4 words, optional),"style": flow|skip|grad|async|control}
             skip = residual / shortcut; grad = backward pass / gradient; async = background; control = signal / config.
             Edges may connect any shapes and groups.
- note:     {"type":"note","text" (max 22 words),"tone": info|warn}
- formula:  {"type":"formula","text": ONE line of plain text, no LaTeX, e.g. "Attention(Q,K,V) = softmax(Q·Kᵀ/√d_k)·V"}
- table:    {"type":"table","columns":[2-4 headers],"rows":[[cells]...] (2-5 rows, short cells)}
Notes, formulas and tables are shown beside the drawing (max 3 in total).
"detail" = {"what": 1 sentence, "how": 1-3 sentences of real mechanism, "numbers": [real typical values], "pitfalls": [1-2]};
every shape (layer, tensor, op, neurons, matrix, sequence, node) needs one.
Show the key numbers ON the drawing (shapes, kernel sizes, counts, ×N), not only in the details.

Top level: "direction": "right" (left to right, default) or "down" (top to bottom; best for tall stacks like a transformer).

"explain": 4-8 beats the voice tutor speaks while building the drawing: {"say": 1-2 sentences, "reveal": [ids that appear now],
"highlight": [ids being talked about]}. Every element except groups must be revealed by some beat; an edge only after both ends.
"questions": 6-10 natural questions a learner might ask that this diagram answers.
"""

PLAN_PROMPT = """You are a senior AI engineer about to explain something on a whiteboard, accurately. Before drawing, plan the picture.

QUESTION: {question}
WHAT IT'S ABOUT: {title}
{notes}
PICTURE TYPES:
{types}

View 1 must answer the question's core mechanism directly (for "how does X work", draw X working, with its real data
structures); don't drift into side topics, comparisons or optimisations unless the question asks for them.
Inputs that feed several parts must be planned as connections to EACH of those parts.

Decide the VIEWS. Use ONE view when one picture answers the question. Use TWO views when the answer has two levels of detail
(a whole network + the block it repeats; a pipeline + the inside of one step): view 1 is the big picture, where the repeated
block is ONE element (a layer / tensor / group with "repeat"), and view 2 zooms into that block. Never cram both levels into one picture.

Return ONLY JSON:
{{"views": [
  {{"title": "...", "picture_type": one of the type names,
    "scope": "exactly what this picture shows and what it leaves out",
    "facts": ["6-12 precise, checkable facts it must SHOW: real names, real counts, real shapes and sizes, what connects to what,
              which way data and gradients flow"],
    "parts": ["each thing to draw as 'shape: name', shapes = layer/tensor/op/neurons/matrix/sequence/node/group"],
    "connections": ["'a -> b (what flows)', including skip / residual / feedback / backward paths"]}},
  {{"zoom_into": "the part of view 1 that this view opens up", "title": "...", "picture_type": "...", "scope": "...",
    "facts": [...], "parts": [...], "connections": [...]}}   <- only when two levels are needed
]}}
"""

DRAW2_PROMPT = """You are a senior AI engineer at a whiteboard, tutoring by voice. Draw ONE diagram, following the plan exactly.
Be technically exact: real names, real counts, real shapes. Never simplify away the core mechanism (the shortcut in a
residual block, the gates of an LSTM, Q/K/V in attention, the backward pass in backprop).
Rules that experts follow and drafts often break:
- Draw an arrow from every input to EVERY part that consumes it (if x and h feed four gates, that is eight arrows, or one
  arrow into a group that holds all four). A missing arrow means "this doesn't use it".
- A layer's settings (kernel size, stride, padding, units, activation) go in its label or sub, never as a separate layer.
- Use the standard notation, names and dimension conventions of the original paper or the most common textbook, and keep
  every dimension consistent along the arrows (a product A·B needs matching inner sizes).
- Order operations exactly as the real implementation does (e.g. where normalisation, masking, scaling, activation happen).

THE LEARNER'S QUESTION: {question}
{notes}
{context}
THE PLAN FOR THIS PICTURE (same picture type; every fact visible; every part drawn):
{plan}

{vocab}
Return ONLY JSON: {{"v": 2, "title": "...", "picture_type": "...", "direction": "right" or "down", "summary": "2 sentences",
"elements": [...], "explain": [...], "questions": [...]}}
"""

V2_TYPES = {"layer", "node", "tensor", "op", "neurons", "matrix", "sequence", "group", "edge", "note", "formula", "table", "row"}
V2_SHAPES = {"layer", "node", "tensor", "op", "neurons", "matrix", "sequence"}
LAYER_OPS = {"conv", "pool", "norm", "act", "linear", "attention", "embed", "dropout", "other"}
OPS = {"+", "×", "⊙", "σ", "tanh", "softmax", "ReLU", "concat", "norm", "scale", "mask", "sum", "route", "copy"}
DL_WORDS = re.compile(r"\b(neural|network|cnn|conv|resnet|residual|lstm|rnn|gru|transformer|attention|layer|neuron|mlp|backprop|"
                      r"lora|diffusion|u-?net|autoencoder|vae|gan|embedding|kv.?cache|moe|mixture of experts|softmax|weights?)\b", re.I)


def check2(d: dict, plan: dict | None = None, question: str = "", beats_n=(4, 8), shapes_n=(3, 18), questions=True) -> list[str]:
    p = []
    if not isinstance(d, dict):
        return ["the answer must be one JSON object"]
    raw = d.get("elements") or []
    els = [e for e in raw if isinstance(e, dict) and e.get("id")]
    if len(els) != len(raw):
        p.append("every element must be a JSON object with an id")
    ids = [e["id"] for e in els]
    if len(ids) != len(set(ids)):
        p.append("element ids must be unique")
    by = {e["id"]: e for e in els}
    shapes = [e for e in els if e.get("type") in V2_SHAPES]
    if not shapes_n[0] <= len(shapes) <= shapes_n[1]:
        p.append(f"need {shapes_n[0]}-{shapes_n[1]} drawn shapes (node/tensor/op/neurons/matrix/sequence), got {len(shapes)}")
    count = {t: sum(1 for e in els if e.get("type") == t) for t in V2_TYPES}
    owner = {}
    for e in els:
        t = e.get("type")
        if t not in V2_TYPES:
            p.append(f"{e['id']}: unknown type {t}")
            continue
        if t in V2_SHAPES and not isinstance(e.get("detail"), dict):
            p.append(f"{e['id']}: needs a detail object (what, how, numbers, pitfalls)")
        if t == "node":
            if e.get("kind") not in KINDS:
                p.append(f"{e['id']}: kind must be one of {KINDS}")
            if len(str(e.get("label", "")).split()) > 4:
                p.append(f"{e['id']}: label over 4 words")
        if t == "layer" and e.get("op") not in LAYER_OPS:
            p.append(f"{e['id']}: layer op must be one of {sorted(LAYER_OPS)}")
        if t == "op" and e.get("symbol") not in OPS:
            p.append(f"{e['id']}: op symbol must be one of {sorted(OPS)}")
        if t == "tensor":
            s = e.get("shape")
            if not (isinstance(s, list) and 1 <= len(s) <= 4):
                p.append(f"{e['id']}: tensor needs a shape list like [56, 56, 256]")
        if t == "neurons" and not isinstance(e.get("count"), (int, float)):
            p.append(f"{e['id']}: neurons needs a numeric count")
        if t == "matrix" and not (e.get("rows") and e.get("cols")):
            p.append(f"{e['id']}: matrix needs rows and cols")
        if t == "sequence" and not (isinstance(e.get("items"), list) and 2 <= len(e["items"]) <= 8):
            p.append(f"{e['id']}: sequence needs 2-8 items")
        if t == "edge":
            for end in ("from", "to"):
                if by.get(e.get(end), {}).get("type") not in V2_SHAPES | {"group"}:
                    p.append(f"{e['id']}: {end} '{e.get(end)}' is not a shape or group id")
            if e.get("from") == e.get("to"):
                p.append(f"{e['id']}: an edge can't connect an element to itself")
        if t == "group":
            mem = e.get("members") or []
            bad = [m for m in mem if by.get(m, {}).get("type") not in V2_SHAPES | {"group"}]
            if bad or not mem:
                p.append(f"{e['id']}: members must be existing shape or group ids (bad: {bad})")
            for m in mem:
                if m in owner:
                    p.append(f"{m} is in two groups ({owner[m]} and {e['id']}); each element may be in one group only")
                owner[m] = e["id"]
        if t == "table":
            cols = e.get("columns") or []
            if not 2 <= len(cols) <= 4 or any(len(r) != len(cols) for r in e.get("rows", [])):
                p.append(f"{e['id']}: table needs 2-4 columns and every row the same length")
        if t == "formula" and "\\" in str(e.get("text", "")):
            p.append(f"{e['id']}: formula must be plain text, not LaTeX")
    # group nesting must be a tree (no cycles)
    for g in [e for e in els if e.get("type") == "group"]:
        seen, cur = set(), g["id"]
        while cur in owner:
            cur = owner[cur]
            if cur in seen or cur == g["id"]:
                p.append(f"group {g['id']} contains itself")
                break
            seen.add(cur)
    if count["note"] + count["formula"] + count["table"] > 3:
        p.append("at most 3 note/formula/table elements in total")
    # the picture must fit the idea, not boxes for everything
    pt = (plan or {}).get("picture_type") or d.get("picture_type")
    need = {"nn_architecture": (("layer", "tensor", "op", "neurons"), 2), "nn_cell": (("op",), 3), "neurons": (("neurons",), 2),
            "matrix_math": (("matrix",), 2), "sequence": (("sequence", "tensor"), 1), "comparison": (("table",), 1)}
    if pt in need:
        kinds, n = need[pt]
        have = sum(count[k] for k in kinds)
        if have < n:
            p.append(f"picture type {pt} must be drawn with {' / '.join(kinds)} shapes (need at least {n}, got {have}); "
                     f"don't draw it as plain boxes")
    if question and DL_WORDS.search(question + " " + str(d.get("title", ""))) and pt != "system_flow" and pt != "comparison":
        rich = sum(count[k] for k in ("layer", "tensor", "op", "neurons", "matrix", "sequence"))
        if rich == 0:
            p.append("this is a deep-learning question but the drawing has only boxes: use layer / tensor / op / neurons / matrix / sequence")
    if pt == "process_loop":
        adj = {}
        for e in els:
            if e.get("type") == "edge":
                adj.setdefault(e.get("from"), []).append(e.get("to"))
        def cyc(n, stack):
            if n in stack:
                return True
            return any(cyc(m, stack | {n}) for m in adj.get(n, []))
        if not any(cyc(n, frozenset()) for n in adj):
            p.append("a process_loop needs a feedback edge that closes the loop")
    # every shape must connect to something (directly or through the group it sits in)
    touched = {x for e in els if e.get("type") == "edge" for x in (e.get("from"), e.get("to"))}
    for e in shapes:
        cur, ok = e["id"], False
        while cur:
            if cur in touched:
                ok = True
                break
            cur = owner.get(cur)
        if not ok and len(shapes) > 1:
            p.append(f"{e['id']} is not connected to anything: connect it with an edge or remove it")
    beats = [b for b in (d.get("explain") or []) if isinstance(b, dict)]
    if not beats_n[0] <= len(beats) <= beats_n[1]:
        p.append(f"explain needs {beats_n[0]}-{beats_n[1]} beats, got {len(beats)}")
    shown = set()
    for i, b in enumerate(beats):
        for k in ("reveal", "highlight"):
            for x in b.get(k) or []:
                if x not in by:
                    p.append(f"explain beat {i + 1}: {k} '{x}' is not an element id")
        for x in b.get("reveal") or []:
            shown.add(x)
        for x in b.get("reveal") or []:
            e = by.get(x)
            if e and e.get("type") == "edge" and not ({e.get("from"), e.get("to")} <= shown):
                p.append(f"explain beat {i + 1}: edge {x} revealed before both its ends")
    never = [i for i in ids if i not in shown and by[i].get("type") != "group"]
    if never:
        p.append(f"these elements are never revealed in explain: {never}")
    if questions and len(d.get("questions") or []) < 5:
        p.append("need at least 6 questions")
    return p


def _match(d, name):
    """The element of d whose label best matches a part name (for the zoom link)."""
    words = lambda x: set(re.findall(r"[a-z0-9]+", str(x).lower()))
    want, best, top = words(name), None, 0
    for e in d.get("elements") or []:
        if isinstance(e, dict) and e.get("type") in V2_SHAPES | {"group"}:
            sc = len(want & words(e.get("label", "") + " " + e.get("id", "")))
            if sc > top:
                best, top = e, sc
    return best


REVIEW_PROMPT = """You are a strict expert reviewer (think: the paper's author) checking a whiteboard diagram for TECHNICAL ERRORS
before a learner sees it. The diagram is JSON: elements (shapes, edges = arrows from -> to, groups) and the tutor's explain script.

QUESTION IT ANSWERS: {question}
WHAT THIS PICTURE SHOWS: {scope}
FACTS IT IS MEANT TO SHOW: {facts}
{notes}
DIAGRAM:
{diagram}

Go through it the way an expert re-derives it: follow every arrow, check each input reaches every part that uses it, check
the order of operations, check every dimension against its neighbours and the paper's conventions (which matrix is d×r vs
r×k, what Kᵀ's shape is), check each label and explain sentence is true.
List only DEFINITE errors an expert would object to: a wrong order of operations or layers, an arrow that connects the wrong
things or points the wrong way, a missing arrow that breaks the mechanism, a wrong number / shape / count, a wrong formula, a
false statement in a label or the explain script, a core mechanism of this picture's scope left out. Do not list style
preferences, simplifications the scope allows, or missing detail.
Return ONLY JSON: {{"errors": ["specific error and how to fix it", ...]}}  (an empty list if it is correct)
"""


def review(question, vplan, d, models, nb=""):
    slim = {"title": d.get("title"), "explain": d.get("explain"),
            "elements": [{k: v for k, v in e.items() if k != "detail"} for e in d.get("elements") or [] if isinstance(e, dict)]}
    r = ask(REVIEW_PROMPT.format(question=question, scope=vplan.get("scope", ""), facts=json.dumps(vplan.get("facts", []), ensure_ascii=False),
                                 notes=nb[:4000], diagram=json.dumps(slim, ensure_ascii=False)), models)
    errs = r.get("errors") if isinstance(r, dict) else None
    return [str(x) for x in errs or []][:8]


def normalize(d):
    """Fix bookkeeping in code instead of spending a model round on it: explain beats that reveal an arrow before its
    ends, elements never revealed, missing ids in beats, shapes without a detail card, duplicate group membership."""
    if not isinstance(d, dict) or not isinstance(d.get("elements"), list):
        return d
    els = [e for e in d["elements"] if isinstance(e, dict) and e.get("id")]
    d["elements"] = els
    by = {e["id"]: e for e in els}
    owner = {}
    for e in els:                                     # small vocabulary slips, converted instead of re-asked
        if e.get("type") == "op" and e.get("symbol") not in OPS:
            e.update(type="layer", op="other", label=e.get("label") or str(e.get("symbol") or e["id"]))
            e.pop("symbol", None)
        if e.get("type") == "layer" and e.get("op") not in LAYER_OPS:
            e["op"] = "other"
        if e.get("type") == "node" and e.get("kind") not in KINDS:
            e["kind"] = "process"
    for gr in [e for e in els if e.get("type") == "group"]:
        gr["members"] = [m for m in gr.get("members") or [] if m in by and m not in owner and m != gr["id"]
                         and by[m].get("type") in V2_SHAPES | {"group"}]
        for m in gr["members"]:
            owner[m] = gr["id"]
    d["elements"] = els = [e for e in els if e.get("type") != "group" or e.get("members")]
    by = {e["id"]: e for e in els}
    for e in els:
        if e.get("type") in V2_SHAPES and not isinstance(e.get("detail"), dict):
            e["detail"] = {"what": str(e.get("label") or e.get("symbol") or e["id"])}
    beats = [b for b in d.get("explain") or [] if isinstance(b, dict) and b.get("say")]
    shown, pending = set(), []
    for b in beats:
        rev = [x for x in b.get("reveal") or [] if x in by]
        b["highlight"] = [x for x in b.get("highlight") or [] if x in by]
        keep = []
        for x in rev:
            if by[x].get("type") != "edge":
                keep.append(x); shown.add(x)
        for x in rev + pending:                       # arrows appear once both ends exist
            if by[x].get("type") == "edge" and x not in keep:
                keep.append(x)
        b["reveal"] = keep
        ready = [x for x in keep if by[x].get("type") != "edge" or {by[x].get("from"), by[x].get("to")} <= shown]
        pending = [x for x in keep if x not in ready]
        b["reveal"] = ready
        shown |= set(ready)
    if beats:
        rest = [e["id"] for e in els if e["id"] not in shown and e.get("type") not in ("edge", "group")]
        beats[-1]["reveal"] += rest
        shown |= set(rest)
        beats[-1]["reveal"] += [e["id"] for e in els if e["id"] not in shown and e.get("type") == "edge"]
    d["explain"] = beats
    return d


# Roles: plan and review need judgement, drawing needs speed. Separate models also spread the free-tier rate limits.
SMART_MODELS = SMART


def draw_view(question, nb, vplan, models, rounds, log, context="", reviews=1, review_models=None):
    d = ask(DRAW2_PROMPT.format(question=question, notes=nb, context=context,
                                plan=json.dumps(vplan, ensure_ascii=False, indent=1), vocab=VOCAB2), models)
    reviewed = 0
    for _ in range(rounds + reviews):
        d = normalize(d)
        probs = check2(d, vplan, question)
        if log:
            log("check", probs)
        if not probs and reviewed < reviews:              # structure is fine: now an expert review of the content
            reviewed += 1
            probs = ["TECHNICAL ERROR: " + x for x in review(question, vplan, d, review_models or SMART_MODELS, nb)]
            if log:
                log("review", probs)
        if not probs:
            break
        d = ask(FIX_PROMPT.format(problems="\n".join("- " + x for x in probs), previous=json.dumps(d, ensure_ascii=False))
                + "\n\nREMEMBER THE VOCABULARY:\n" + VOCAB2, models)
    d = normalize(d)
    probs = check2(d, vplan, question)
    if isinstance(d, dict):
        d["v"] = 2
        d.setdefault("picture_type", vplan.get("picture_type"))
        d["problems"] = probs
    return d, probs


def plan_v2(question, title="", notes=None, models=None):
    nb = f"COURSE NOTES (source of truth where relevant; add standard well-established detail):\n{notes}\n" if notes else ""
    types = "\n".join(f"- {k}: {v}" for k, v in PICTURE_TYPES.items())
    plan = ask(PLAN_PROMPT.format(question=question, title=title or question, notes=nb, types=types), models or SMART_MODELS)
    raw = plan if isinstance(plan, list) else (plan.get("views") or [plan]) if isinstance(plan, dict) else []
    views = [v for v in raw if isinstance(v, dict) and (v.get("parts") or v.get("facts"))][:2]
    if not views:
        raise RuntimeError("empty plan")
    return views, nb


def draw_v2(question, title="", notes=None, models=None, rounds=2, log=None, zoom=True):
    """Plan, then draw the main view (and the zoom view if planned). Returns (entry, problems, views).
    entry = {"overview": d, "dives": {element_id: d}} like the pre-drawn library."""
    views, nb = plan_v2(question, title, notes)            # planning uses the smarter model
    if log:
        log("plan", views)
    main = views[0]
    ctx = ""
    if len(views) > 1:
        ctx = f'There is a second, zoomed-in picture of "{views[1].get("zoom_into")}". Draw it here as ONE element (with repeat if it repeats).'
    d, probs = draw_view(question, nb, main, models, rounds, log, ctx)
    entry = {"overview": d, "dives": {}}
    if zoom and len(views) > 1:
        draw_zoom(entry, question, nb, views, models, rounds, log)
    return entry, probs, views


def draw_zoom(entry, question, nb, views, models, rounds=2, log=None):
    d, zv = entry["overview"], views[1]
    anchor = _match(d, zv.get("zoom_into", "")) if isinstance(d, dict) else None
    ctx = (f'This picture ZOOMS INTO "{zv.get("zoom_into")}" from the big picture "{d.get("title", "")}" '
           f'(summary: {d.get("summary", "")}). Show its inside only.')
    z, zp = draw_view(question, nb, zv, models, rounds, log, ctx)
    if anchor is not None:
        anchor["dive"] = True
        entry["dives"][anchor["id"]] = z
    else:
        entry["dives"]["zoom"] = z
    return z, zp


# ================================================================ scenes of a video
SCENE_PROMPT = """You are drawing ONE diagram for a scene of a narrated teaching video. The words are fixed; the diagram must build up
in step with them, so the viewer always sees the thing being talked about.

VIDEO: {video}
SCENE: {title}
KIND OF PICTURE: {ptype} ({pwhat})
WHAT TO DRAW: {draw}

THE NARRATION, one beat at a time:
{beats}

SOURCE MATERIAL (be consistent with it):
{source}

{vocab}

FOR THIS VIDEO:
- {size}
{compare}- "beats": EXACTLY {n} entries, one for each narration beat, in order: {{"reveal": [ids that appear now], "highlight": [ids being talked about]}}.
  Reveal something in the first beat. Show a thing when it is first mentioned, not before.
- Short labels: they must be readable on a phone. Draw only what the words mention. No notes that repeat the narration.
- List elements in the order they should appear: first = top or left.
- Show exact numbers only when they come from the narration or the source.
- Leave out "explain", "questions" and "dive". Keep each detail to "what" (one sentence).

Return ONLY JSON: {{"title": "...", "direction": "right" or "down", "elements": [...], "beats": [...]}}
"""

SCENE_REVIEW = """You are a strict subject expert checking the diagrams of a teaching video before teachers use it. For every scene,
follow each arrow and read each label together with the narration and the source material.

SOURCE MATERIAL:
{source}

SCENES (narration beats, and the diagram: elements, with edges = arrows from -> to):
{scenes}

List only DEFINITE errors an expert would object to: an arrow that points the wrong way or joins the wrong things, a wrong order,
a wrong number or label, a false statement, a thing the narration explains that is missing from the picture. Not style, not
simplifications, not missing detail.
Return ONLY JSON: {{"errors": [{{"scene": scene number, "error": "what is wrong and how to fix it"}}]}}  (empty list if all correct)
"""


COMPARE = """- This is a comparison, drawn as one large table and NOTHING else. Elements: one {"type":"table","id":"t","columns":[2-3 headers, max 3 words each]}
  without rows, and 2-5 elements {"type":"row","id":"r1","cells":[one per column, 1-5 words each]}. Cells in a row must answer the same question,
  so they can be compared. Reveal the table in the first beat and each row when the narration reaches it.
"""


def _rows(d):
    """A table that arrived with its rows inside gets them as separate elements, so each can appear when it's spoken about."""
    els = [e for e in d.get("elements") or [] if isinstance(e, dict)]
    t = next((e for e in els if e.get("type") == "table"), None)
    if t and t.get("rows") and not any(e.get("type") == "row" for e in els):
        els += [{"type": "row", "id": f"{t['id']}-{i + 1}", "cells": r} for i, r in enumerate(t["rows"])]
    if t:
        t.pop("rows", None)
    d["elements"] = [e for e in els if e is t or e.get("type") == "row"]


def _finish(d, scene):
    """Put the fixed words back on the diagram and tidy its bookkeeping."""
    if not isinstance(d, dict):
        return d
    if scene.get("picture_type") == "comparison":
        _rows(d)
    got = [b if isinstance(b, dict) else {} for b in d.get("beats") or d.get("explain") or []]
    says = [b["say"] for b in scene["beats"]]
    d["explain"] = [{"say": s, "reveal": (got[i].get("reveal") if i < len(got) else []) or [],
                     "highlight": (got[i].get("highlight") if i < len(got) else []) or []} for i, s in enumerate(says)]
    row = next((e.get("id") for e in d.get("elements") or [] if isinstance(e, dict) and e.get("type") == "row"), None)
    if row:                                           # a table header alone is a dull screen: the first row comes in with it
        for b in d["explain"]:
            b["reveal"] = [x for x in b["reveal"] if x != row]
        d["explain"][0]["reveal"].append(row)
    d.pop("beats", None)
    d["v"], d["picture_type"] = 2, scene.get("picture_type")
    d = normalize(d)
    for e in d.get("elements") or []:
        e.pop("dive", None)
    return d


def _scene_problems(d, scene, vertical):
    compare = scene.get("picture_type") == "comparison"
    p = check2(d, {"picture_type": scene.get("picture_type")}, "", beats_n=(1, 12), shapes_n=(0, 0) if compare else (2, 7 if vertical else 12), questions=False)
    if compare and isinstance(d, dict):
        cols = next((len(e.get("columns") or []) for e in d.get("elements") or [] if e.get("type") == "table"), 0)
        rows = [e for e in d.get("elements") or [] if e.get("type") == "row"]
        if not 2 <= len(rows) <= 5 or any(len(e.get("cells") or []) != cols for e in rows):
            p.append("a comparison needs 2-5 row elements, each with exactly one cell per column")
        for c in zip(*[e.get("cells") or [] for e in rows]):
            if len(set(map(str, c))) < len(c):
                p.append(f"the same cell is repeated in one column ({c[0]}): say what is different in each row")
    if isinstance(d, dict) and scene.get("picture_type") not in ("nn_architecture", "nn_cell", "neurons", "matrix_math"):
        for e in d.get("elements") or []:
            if e.get("type") == "tensor":
                p.append(f"{e['id']}: don't use a tensor here, it forces a made-up size on the picture. Use a node or a sequence")
    if isinstance(d, dict) and d.get("explain") and not d["explain"][0].get("reveal"):
        p.append("the first beat reveals nothing: the screen would be empty")
    return p


def _safe(d):
    """Drop what the renderer can't draw, so one bad arrow never costs a scene."""
    els = d.get("elements") or []
    ok = {e["id"] for e in els if e.get("type") in V2_SHAPES | {"group"}}
    d["elements"] = [e for e in els if e.get("type") in V2_TYPES and (e.get("type") != "edge" or (e.get("from") in ok and e.get("to") in ok))]
    return normalize(d)


def draw_scene(scene, video, source, vertical, previous=None, problems=None, rounds=3):
    """A checked diagram for one scene. With previous + problems it repairs that diagram instead of starting again."""
    ptype = scene.get("picture_type") if scene.get("picture_type") in PICTURE_TYPES else "concept"
    scene["picture_type"] = ptype
    size = ("Vertical phone screen: 2 to 6 shapes, \"direction\": \"down\", labels of 1-3 words, at most 1 note/formula/table." if vertical else
            "Widescreen: 3 to 10 shapes. Prefer a compact picture over a long chain.")
    prompt = SCENE_PROMPT.format(video=video, title=scene["title"], ptype=ptype, pwhat=PICTURE_TYPES[ptype], draw=scene.get("draw", ""),
                                 beats="\n".join(f"{i + 1}. {b['say']}" for i, b in enumerate(scene["beats"])), n=len(scene["beats"]),
                                 source=source[:12000], vocab=VOCAB2, size=size, compare=COMPARE if ptype == "comparison" else "")
    d, best = previous, None
    for r in range(rounds):
        if problems:
            slim = {k: v for k, v in d.items() if k != "explain"} | {"beats": [{k: b[k] for k in ("reveal", "highlight")} for b in d["explain"]]} \
                if isinstance(d, dict) and d.get("explain") else d
            d = ask(prompt + "\n\nYOUR PREVIOUS DRAWING HAS THESE PROBLEMS. Return the complete corrected JSON, changing nothing else:\n"
                    + "\n".join("- " + x for x in problems) + "\n\nPREVIOUS:\n" + json.dumps(slim, ensure_ascii=False), FAST if r < 2 else SMART)
        else:
            d = ask(prompt, FAST)
        d = _finish(d, scene)
        problems = _scene_problems(d, scene, vertical)
        if isinstance(d, dict) and d.get("elements") and (best is None or len(problems) < len(best[1])):
            best = (d, problems)
        if not problems:
            break
    if best is None:
        raise RuntimeError(f'The diagram for "{scene["title"]}" came back empty.')
    d = _safe(best[0])
    d["problems"] = best[1]
    return d


def review_scenes(scenes, source):
    """{scene index: [errors]} from one expert pass over every diagram in the video."""
    slim = [{"scene": i, "narration": [b["say"] for b in s["beats"]],
             "diagram": [{k: v for k, v in e.items() if k != "detail"} for e in s["diagram"]["elements"]]}
            for i, s in enumerate(scenes) if s.get("diagram")]
    if not slim:
        return {}
    r = ask(SCENE_REVIEW.format(source=source[:30000], scenes=json.dumps(slim, ensure_ascii=False)), SMART)
    out = {}
    for e in (r.get("errors") if isinstance(r, dict) else None) or []:
        if isinstance(e, dict) and str(e.get("scene", "")).isdigit() and int(e["scene"]) < len(scenes) and scenes[int(e["scene"])].get("diagram"):
            out.setdefault(int(e["scene"]), []).append("TECHNICAL ERROR: " + str(e.get("error")))
    return out
