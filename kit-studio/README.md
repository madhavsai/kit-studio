# Kit Studio

The one place to make videos in this workspace: reels, YouTube videos and whole courses, from a topic or your own material, then changed by
typing what you want. Runs only on this PC, for the owner's own use.

**Start:** double-click `start.bat` (opens http://127.0.0.1:8076). Keep its black window open.

## How it works
1. **New video**: choose Reel, YouTube video or Course. Type a topic, or add a PDF, Word, HTML or text file. Set how many and how long
   (a course: modules, lessons in each, length of each, reels to promote it). Look, voice, captions, music, effects, size and more are below. Save them as a preset.
2. **Plan**: read it, type what to change, approve. Nothing is made before that.
3. **Videos**: each one is written, checked, drawn and voiced. Under the video, type any change: look, voice, words, scenes, captions, music,
   sound effects, thumbnail, language, or an extra video. Every change can be undone. There is no timeline.
4. **Settings**: change something for every video in the project.
5. **Download all**: a zip with videos, subtitles, thumbnails, post text, slides, notes and quiz.
6. **Styles**: the style library (`../video generation/style-library`), with "Use this look" and "Use these captions".
7. **Edit my recording**: the editor for your own camera footage (`../video generation/editor`), also by prompt.
8. **Live tutor**: a voice tutor that explains the project's own diagrams.

## Good to know
- A look is colours, type and background on Kit Studio's own diagrams. It does **not** copy the original style's motion or drawings.
- Length is measured with the real voice and the script is adjusted up to four times. Tested: 30 s gave 31 s, 1 min gave 61-65 s, 8 min gave 8:07. Other languages
  are translated from the English, so they run longer (the 32 s test reel was 44 s in Hindi).
- A topic with no material uses general knowledge: check the facts before posting.

## Free limits
- English voice (Kokoro), drawing, music and effects run on this PC with no limits.
- Planning, scripts, diagrams and prompts use Gemini's free tier, with the key in `../Gen ai applied/ai-advisor-back-end/.env`. The better models allow only
  about 20 requests a day each. After that the lighter ones take over: it still works, with plainer scripts and more mistakes. It resets around 1:30 pm India time.
- Other languages: about 10 recordings a day (a reel needs 1). When it runs out, press Resume the next day.

## Files
`options` every setting, its limits and presets; `reader` material to pages; `curriculum` plan and feedback; `script` words, length, fact check, translation;
`diagrams` pictures and expert check; `voice`; `sound` music and effects (`music_bed`, `sounds/`); `maker` queue and rendering; `edit` changes by prompt; `post` titles and
descriptions; `export` the zip; `tutor`; `server` the API; `static/` the pages (`stage.*` and `render2.js` draw the video, `looks.json` holds the looks).

Projects are in `data/kits`; deleted ones go to `data/deleted`. A video's own changes are in `own.json` and `edits.json` next to its script. Raise `DRAWN` in `maker.py`
when the drawing code changes. `_backup-2026-12-29/` holds the code from before the three tools were joined.

For testing, use a copy: set `KIT_DATA`, `KIT_PORT` and `EDITOR_DATA`, then run uvicorn on that port.

## Shared copy on GitHub
`python share.py` writes `../kit-studio-share` (private repo github.com/madhavsai/kit-studio); then commit and push from there. It leaves out projects, recordings, keys, the Hop
styles and other makers' folders, and stops if it finds a key or email. Its front page is `SHARE_README.md`; extra files are in `share-extra/`.

## Styles on the make page (2026-12-31)

The make page and Settings show every library style (`static/style-looks.json`, written by `python style_looks.py`; run it after rebuilding the library). A style gives its colours, type and background to Kit Studio's own diagrams; it doesn't copy the film's drawings. Clicking a style in **Styles** chooses it. Favorites are kept in `data/favorites.json`.
