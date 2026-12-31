# Kit Studio

Make finished, narrated videos on your own PC: type a topic, approve a plan, get the video. Then change it by typing what you want. There is no timeline to learn.

It makes **reels**, **YouTube videos** and **whole courses**, and comes with a numbered library of **341 video styles**.

![Pictures from our sample films](overview.jpg)

## What you can make with it

### 1. Reels and Shorts
- Vertical videos from 15 seconds to 3 minutes, up to 30 in one go.
- Word-by-word captions in 6 designs, or captions that match the look.
- Choose how it opens: a question, a common mistake, a surprising fact, the result first, a short story or a bold claim.
- **Good for:** Instagram, YouTube Shorts, LinkedIn, a small business explaining what it does, a series on one subject.

### 2. YouTube videos
- Widescreen explainers from 1 to 20 minutes, with voice, drawn diagrams, music and sound effects.
- Title, description, subtitles and thumbnail are made too.
- **Good for:** teaching a subject, explaining a product, history, science, money and technology topics.

### 3. A whole course
- Up to 12 modules, with as many as 15 lessons each, plus short reels to promote it.
- Each lesson can come with slides, teacher notes and a quiz.
- Everything downloads as one zip, with your name and logo on the files.
- **Good for:** teachers, coaches, tuition centres, staff training.

### 4. Videos from material you already have
- Add a PDF, Word, HTML or text file (or paste text), and pick the pages to use.
- The script is written from that material and its facts are checked against it.
- **Good for:** turning notes, a book chapter, a report, a manual or a blog post into videos.

### 5. The same video in nine languages
English, Hindi, Telugu, Tamil, Kannada, Malayalam, Marathi, Bengali and Gujarati. Both the voice and the words on screen are translated. You can keep chosen words in English.

### 6. Edit your own recording
Drop in a video of yourself talking, then type things like:
- "cut the pauses and the ums"
- "bigger captions, yellow on the spoken word"
- "add the title *3 mistakes* for the first 3 seconds"
- "quiet background music, and a voice-over at 0:20 that says ..."
- "make a thumbnail from second 12"

Every change can be undone.

### 7. A live voice tutor
Talk to a tutor that explains your course using the course's own diagrams.

### 8. Pick a look by its number
Open **Styles**. Every style has a number, a picture, a short description and a script idea that suits it. Click a style to choose it for your next video, and press its star to keep it in Favorites. The same list, with search, is on the **What do you want to make?** page. Your video gets the style's colours, lettering and background on Kit Studio's own diagrams.

| Numbers | What they are |
|---|---|
| 1-90 | Looks that feel like famous YouTube channels |
| 91-152 | Reel looks |
| 153-251 | Art and film looks |
| 252-284 | Creator and launch looks |
| 285-322 | Product launch films |
| 323-337 | Shorts styles |
| 338-341 | Madhubani, Warli, Indian miniature, realistic 3D driving |

**Two different things, so you know what to expect:**
- **Inside Kit Studio** there are 25 looks (whiteboard, chalkboard, blueprint, magazine, metro map and more). These change colours, type and background with one click.
- **The numbered styles** are a guide to pick from. A film in one of those styles, with its own drawings and movement, is written in code by an AI coding tool such as Claude Code. Every one of the 341 styles has our own finished film of about a minute, each with its own script: open a style and press "Watch our film".

## What you can change on every video
Length, tone, depth, audience, voice (8 English voices), speed, pauses, look, colours, captions, music (5 moods, or your own song), sound effects, size (720p, 1080p, 4K), 30 or 60 frames a second, closing message, your name and logo. Save your choices as a preset.

## What it costs
- **Free and without limits, on your PC:** English voice, drawing, music, sound effects, rendering.
- **Free with a daily limit:** writing plans and scripts, and following your typed changes, use Google's Gemini free tier (about 20 requests a day on the better models, then lighter ones). Other languages: about 10 recordings a day.
- Your topic, your material and the words spoken in your recordings are sent to Google for this. Don't use private documents.

## Set it up (Windows)

You need: Windows 10 or 11, Python 3.12, Chrome, about 10 GB of free disk. An NVIDIA graphics card is strongly recommended. It was built and tested on one PC with an RTX 4090 and has **not been tested on any other**.

1. Install the tools: `winget install Gyan.FFmpeg OpenJS.NodeJS Python.Python.3.12`
2. Install PyTorch for your card: https://pytorch.org/get-started/locally/
3. In this folder: `pip install -r requirements.txt` and then `playwright install chromium`
4. Get a free Gemini key at https://aistudio.google.com/apikey and save it in a new file `kit-studio/.env`:
   ```
   GEMINI_API_KEY=your-key-here
   ```
   Never share or upload this file.
5. Double-click `kit-studio/start.bat`. It opens http://127.0.0.1:8076. The first video takes longer, because the voice is downloaded.

**First try:** choose *Reel*, type "Why does bread rise?", press *Plan the videos*, read the plan, then *Make these videos*.

### To render the sample films yourself (optional)
```
cd "video generation/style-samples"
npm install
python sound.py x-kento-bento-blueprint
node render.mjs x-kento-bento-blueprint
```
Each film has its own folder, `films/<style>/`. Most are made by one of two shared drawing engines (`paint.js` moves pictures, `draw.js` draws scenes from a list in the script); `style-samples/README.md` explains both. Change the words in `script.json`, or give the folder to Claude Code and ask for your own topic. The two films built from real footage and AI video need source clips that are too large to include here.

## What is in this folder

| Folder | What |
|---|---|
| `kit-studio/` | The app |
| `video generation/editor/` | Editing your own recordings (opens inside the app) |
| `video generation/style-library/` | The numbered styles, with their pictures. `catalogue.html` opens on its own |
| `video generation/style-samples/out/` | Our finished sample films (smaller copies) |
| `video generation/style-samples/films/` | The code and pictures behind each film |
| `video generation/style-samples/stills/` | Twelve pictures from each film on one sheet |

## Before you post a video
- **Check the facts.** A video made from only a topic uses the AI's general knowledge. The sample films' facts have not been checked either.
- Say so when pictures were made with AI. Our films that use them show a line on screen.
- Don't use a channel's name, logo or characters. The numbered styles are only a starting point for a look.
- Some style guides are for non-commercial use only. See [CREDITS.md](CREDITS.md).
