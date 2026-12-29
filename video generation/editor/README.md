# Reel Factory

A local video editor and "video factory" for the owner's face-to-camera reels **and long-form YouTube videos**, built 2026-11-30 on the RTX 4090.
It brings together every video tool from the reels and repos saved in `websites to investigate/instagram-finds.md`.

**Since 2026-12-29 it opens inside Kit Studio** ("Edit my recording", http://127.0.0.1:8076/editor/), and editing is by prompt: drop a recording, captions are written
by themselves, then type what to change. The timeline is hidden behind "Show timeline". Prompts can now also add music, sound effects, a computer voice-over and a
thumbnail; those use Kit Studio's `sound.py`, `voice.py` and `stage.html`, so they need the `kit-studio/` folder. Set `EDITOR_DATA` to test on a copy.

## Run on its own

```
cd "video generation\editor"
python -m uvicorn server:app --port 8070
```
Open http://localhost:8070. (Use `python -m uvicorn`; bare `uvicorn` isn't on PATH on this machine.)

## What it does (phase 1, built and tested)

- **Formats:** each project is a Reel / Short (9:16, 1080×1920), YouTube long-form (16:9, 1920×1080) or Square (1:1).
  Pick it when creating a project, or switch it in the Style tab (undoable). Preview, captions, picture-in-picture
  (big box near the top for reels, top-right inset for YouTube), export and the agent all follow it. New YouTube
  projects start with subtitle-style captions (smaller, lower, 7 words a line). The timeline zooms out to 1 px/s
  for 20+ minute videos.
- **Chat editing agent:** the box under the preview. Plain requests like "cut the pauses", "remove um and uh",
  "cut the part where I say …", "add hook '…' for 3 seconds", "captions bigger and green", "put chart.png as B-roll
  at 0:10", or questions like "give me 3 hook ideas". Gemini (free tier, key from
  `Gen ai applied/ai-advisor-back-end/.env`) picks edit operations; `agent.py` applies them in code, so silence and
  filler cuts use the exact Whisper word timings and every track stays in sync. The change previews on the stage
  (yellow outline) until you press **Apply** or **Discard**. **Undo** (Ctrl+Z) covers agent changes and manual edits.
  Your transcript text is sent to Google when you use the agent.

- **Media bin:** drag video, image or audio files anywhere on the page. They're copied to `data/media/`.
- **Captions:** the "Captions" button on a video makes word-timed captions with faster-whisper on the GPU
  (`data/transcripts/`). Fix wrong words in the Selected panel after clicking a Main clip.
- **Caption styles:** six presets (Hormozi pop, Clean minimal, Neon karaoke, Editorial serif, Bold word box, Mono tech).
  Each preset card shows the style; every setting (font, size, weight, colours, outline, words per line, position,
  animation, boxes) updates the 9:16 preview live. Before anything is transcribed, a sample caption loops so you can
  still see the style.
- **Timeline:** four tracks: Text (hooks/titles), B-roll (full frame or picture-in-picture), Main (your talking head),
  Audio (music / voice-over). Drag from the media bin onto a track; drag clips to move them, drag their edges to trim.
  Clips snap to each other and to the playhead. Keys: Space play/pause, S split, Delete remove, arrows step a frame
  (Shift = 1 s).
- **Export MP4:** 1080×1920, 30 fps, H.264 + AAC, into `data/exports/`. Video and audio are cut by ffmpeg. Captions
  and text are drawn by the same `static/composition.js` the preview uses, screenshotted per frame in headless
  Chromium, so the export matches the preview. A limiter stops the voice + music mix from clipping.
- **Brain curve (TRIBE v2):** in the Exports tab, "Score with TRIBE v2" runs `../tools/tribe_score.py` in the
  `tribev2` conda env and draws the predicted brain-response curve under the timeline. Non-commercial model; it
  predicts brain activity, not views. The first run takes several minutes while it loads ~12 GB of models.
- **Factory tab:** every tool from the saved reels, grouped by stage (idea → record → visuals → edit → sound →
  check → publish), each marked built-in / local / skill / paid / idea, with repo links and a copy-install button.
  The list lives in `static/factory.json`.

## Not built yet (planned phases)

- **Phase 2, cutaway generators:** one-click runs of the Claude skills (Anatomy, Diagram Design, HyperFrames,
  Motion Educator, lesson studio) whose output lands straight in the media bin.
- **Phase 3, voice clone:** record ~1 minute of your own voice, then generate voice-overs in it locally
  (Chatterbox, MIT). Your own voice only.
- **Phase 4:** silence/filler cutting (Ghost Editor idea), sound-effect placement (earshot), 3-hook trial-reel
  variants exported in one go.

## Files

| File | What |
|---|---|
| `server.py` | FastAPI: media upload + range streaming, transcription, projects, export and score jobs |
| `render.py` | Export: ffmpeg filter graph + Playwright caption frames |
| `static/composition.js` | Caption/text renderer and style presets, shared by preview and export |
| `static/editor.js` | The editor UI (vanilla JS, no build step) |
| `static/overlay.html` | The page export screenshots |
| `static/factory.json` | The tool catalogue |
| `data/` | Your media, transcripts, projects, exports, scores (not code) |

## Known limits

- Preview playback swaps `<video>` elements at cuts, so a cut can stutter for a frame in the preview; the export is exact.
- Fonts load from Google Fonts, so the first export needs internet.
- Whisper stays loaded in the server after the first transcription (~1 GB of GPU memory), which slows TRIBE scoring.
  Restart the server before scoring if the GPU is busy.
