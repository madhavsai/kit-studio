# Style samples

Our own short films, one per famous look. Each has its own topic and a script written to fit that look. They show in the style library (and in Kit Studio, **Styles**) under **Our styles, Sample films**.

| File | What it does |
|---|---|
| `scripts.py` | All scripts. Run it to write `films/<id>/script.json` |
| `sound.py` | Voice (Kokoro), word timings, music and effects: `python sound.py <id>` |
| `films/<id>/index.html` | The film, drawn in code as a function of time. Uses `kit.js` |
| `render.mjs` | `node render.mjs <id>` makes `out/<id>.mp4`; `--stills 1,5,9` saves test pictures |
| `real_footage.py` | Cuts the San Francisco film from two public-domain films (`films/real-footage/CREDITS.txt`) |
| `comfy.py`, `real_ai.py` | The realistic AI film: photos with Z-Image, motion with Wan 2.2 5B, then the edit. Needs ComfyUI on port 8199 |
| `looks.json` | Title, one-line look and thumbnail second for the library |

New sample: add a script, run `scripts.py` and `sound.py`, draw the film, render, add it to `looks.json`, then run `../style-library/build_library.py`.

## Numbered films (one per style, always under one minute)

1. Write `batches/<n>.json` (lines, mood, sound cues) and `films/<style id>/film.js`, which exports `fonts`, `draw(t)` and, if needed, `init()`.
2. `python batch.py setup 01`, then `python batch.py render 01 --stills` and look at `stills/<id>.png`.
3. `python batch.py render 01` renders three at a time and checks that every file plays. Then rebuild the library.

`pictures.py` makes realistic pictures for a film (ComfyUI on port 8199). These films need no `looks.json` entry. Batch 01 is numbers 1-10.

- "In the style of" is a brief, not a claim. No channel's name, logo or characters appear in a film.
- The people and places in `real-ai` are made by AI, and the film says so on screen. Keep that line when posting.
- Facts in the scripts were written from general knowledge. Check them before posting any of these.
