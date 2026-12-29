"""Narration, one clip per sentence group (beat). English: Kokoro on this PC's GPU (free, no limits).
Other languages: Gemini's voice, which allows only a few requests a day on the free tier, so a whole stretch of
narration is spoken in one request and cut at its pauses."""
import hashlib
import json
import threading
import wave

import numpy as np

from core import DATA, LANGS, TTS_MODEL, Quota, call

RATE = 24000
KOKORO_VOICE, GEMINI_VOICE = "af_heart", "Kore"
_pipes, _lock = {}, threading.Lock()


def _file(folder, lang, text, voice=KOKORO_VOICE, speed=0.97):
    name = GEMINI_VOICE if lang != "en" else voice if speed == 0.97 else f"{voice}@{speed}"
    return folder / (hashlib.sha1(f"{lang}|{name}|{text}".encode("utf-8")).hexdigest()[:16] + ".wav")


def _write(path, a):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(a.astype("<i2").tobytes())


def read(path):
    with wave.open(str(path), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2")


def _trim(a, pad=0.06):
    return _cut(a, pad)[0]


def _cut(a, pad=0.06):
    """Cut the silence at both ends, so the pauses between sentences are ours. Also how much came off the start, in seconds."""
    loud = np.flatnonzero(np.abs(a.astype(np.int32)) > 350)
    if not len(loud):
        return a, 0.0
    p = int(pad * RATE)
    i = max(0, loud[0] - p)
    return a[i: loud[-1] + p], i / RATE


def _kokoro(text, voice=KOKORO_VOICE, speed=0.97):
    """(sound, [[word, start, end]]): Kokoro says when each word is spoken."""
    with _lock:
        code = voice[0]                                    # a = American, b = British
        if code not in _pipes:
            from kokoro import KPipeline
            share = next(iter(_pipes.values())).model if _pipes else True
            _pipes[code] = KPipeline(lang_code=code, repo_id="hexgrad/Kokoro-82M", model=share)
        parts, heard, at = [], [], 0.0
        for r in _pipes[code](text, voice=voice, speed=speed):
            a = np.asarray(r.audio)
            glue = False
            for k in r.tokens or []:
                if k.start_ts is not None and k.end_ts is not None:
                    if glue and heard:
                        heard[-1][0] += k.text; heard[-1][2] = at + k.end_ts
                    else:
                        heard.append([k.text, at + k.start_ts, at + k.end_ts])
                elif heard and k.text.strip():
                    heard[-1][0] += k.text                 # punctuation has no time of its own
                glue = not k.whitespace
            parts.append(a)
            at += len(a) / RATE
    if not parts:
        raise RuntimeError(f'The voice produced no sound for: "{text[:60]}"')
    return (np.clip(np.concatenate(parts), -1, 1) * 32767).astype(np.int16), heard


def times(path, text, length):
    """[[word, start, end]] for one clip, in the words of the script. Spread by length when the voice gave no times."""
    said = text.split()
    try:
        heard = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        heard = []
    where = [(s + (e - s) * i / len(w), s + (e - s) * (i + 1) / len(w)) for w, s, e in heard for i in range(len(w))]
    if "".join(h[0] for h in heard) == "".join(said) and where:      # same letters, so every word can be found by its letters
        out, i = [], 0
        for w in said:
            out.append([w, round(min(where[i][0], length), 3), round(min(where[i + len(w) - 1][1], length), 3)])
            i += len(w)
        return out
    total, at, out = sum(len(w) + 1 for w in said) or 1, 0, []
    for w in said:
        out.append([w, round(length * at / total, 3), round(length * (at + len(w)) / total, 3)])
        at += len(w) + 1
    return out


def sample(voice, speed):
    """A short clip to hear a voice before choosing it."""
    text = "Before anyone asks a question, we prepare the documents. Think of it as the index at the back of a book."
    f = _file(DATA / "samples", "en", text, voice, speed)
    if not f.exists():
        _write(f, _trim(_kokoro(text, voice, speed)[0]))
    return f


def _gemini(text, lang):
    from google.genai import types
    cfg = types.GenerateContentConfig(response_modalities=["AUDIO"], speech_config=types.SpeechConfig(
        voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=GEMINI_VOICE))))
    try:
        r = call([TTS_MODEL], f"{ASIDE}:\n\n{text}", cfg)
    except Quota:
        raise Quota(f"Today's free {LANGS[lang]} voice quota is used up. Press Resume tomorrow; everything finished so far is saved.")
    data = b"".join(p.inline_data.data for c in r.candidates or [] for p in (c.content.parts if c.content else None) or []
                    if p.inline_data and p.inline_data.data)
    if len(data) < RATE:
        raise RuntimeError("The voice service returned no sound. Press Resume to try again.")
    return _no_aside(np.frombuffer(data[: len(data) // 2 * 2], "<i2"))


ASIDE = "Read aloud like a calm, friendly teacher, with a one-second pause between paragraphs"


def _whisper():
    from faster_whisper import WhisperModel
    return WhisperModel("large-v3", device="cuda", compute_type="int8_float16", local_files_only=True)


def _no_aside(a):
    """The voice service sometimes speaks the instruction before the text. Whisper listens to the start, and it is cut off."""
    try:
        sound = np.interp(np.arange(0, min(len(a), 14 * RATE), RATE / 16000), np.arange(len(a)), a).astype(np.float32) / 32768
        said = [w for s in _whisper().transcribe(sound, language="en", word_timestamps=True, condition_on_previous_text=False)[0] for w in s.words]
    except Exception as e:                                 # without Whisper the recording is used as it is
        print("The start of the recording could not be checked:", str(e)[:120])
        return a
    plain = lambda x: "".join(c for c in x.lower() if c.isalpha())
    ours, end, hits = [plain(w) for w in ASIDE.split()], 0.0, 0
    for w in said:
        if plain(w.word) in ours:
            ours = ours[ours.index(plain(w.word)) + 1:]
            end, hits = w.end, hits + 1
    if hits < 6:
        return a
    hop, i = RATE // 100, int(end * RATE)
    while i + hop < len(a) and np.abs(a[i: i + hop].astype(np.int32)).max() >= 500:
        i += hop                                           # the end of the last word
    return a[i:]


def _heard(a, texts, lang, pauses):
    """Where each part after the first really starts, in hundredths of a second: Whisper (on this PC) writes down what it
    hears with times, and that is lined up with the script, consonant by consonant. None if Whisper isn't available."""
    try:
        sound = np.interp(np.arange(0, len(a), RATE / 16000), np.arange(len(a)), a).astype(np.float32) / 32768
        model = _whisper()
        edges, end = [0.0], len(a) / RATE              # pieces of 4-9 seconds: Whisper drops Indian-language text in longer ones
        while end - edges[-1] > 9:
            near = [(length, at / 100) for at, length in pauses if 4 < at / 100 - edges[-1] < 9]
            edges.append(max(near)[1] if near else edges[-1] + 8)
        heard = []
        for x, y in zip(edges, edges[1:] + [end]):
            part = sound[int(x * 16000): int(y * 16000)]
            for seg in model.transcribe(part, language=lang, word_timestamps=True, condition_on_previous_text=False, temperature=0)[0]:
                heard += [(c, x + w.start + (w.end - w.start) * i / len(w.word)) for w in seg.words or []
                          for i, c in enumerate(w.word.lower()) if c.isalnum()]
    except Exception as e:
        print("Whisper isn't available, cutting at pauses instead:", str(e)[:200])
        return None
    said, starts = [], []
    for t in texts:
        starts.append(len(said))
        said += [c for c in t.lower() if c.isalnum()]
    n, m = len(said), len(heard)
    if m < n * 0.4:
        return None
    score, back, row = list(range(0, -m - 1, -1)), [], None
    for i in range(1, n + 1):
        row, steps, c = [-i], bytearray(m + 1), said[i - 1]
        for j in range(1, m + 1):
            d, up, left = score[j - 1] + (2 if heard[j - 1][0] == c else -1), score[j] - 1, row[j - 1] - 1
            top = max(d, up, left)
            row.append(top)
            steps[j] = 0 if top == d else 1 if top == up else 2
        score = row
        back.append(steps)
    at, i, j = {}, n, m
    while i and j:
        step = back[i - 1][j]
        if step != 2:
            at[i - 1] = heard[j - 1][1]
        i, j = i - (step != 2), j - (step != 1)
    return [100 * at.get(s, next((at[k] for k in range(s, n) if k in at), len(a) / RATE)) for s in starts[1:]]


def _split(a, texts, lang):
    """Cut one recording into its parts: at the pause just before each part starts."""
    if len(texts) < 2:
        return [a]
    hop = RATE // 100
    n = len(a) // hop
    quiet = np.abs(a[: n * hop].astype(np.int32)).reshape(n, hop).max(axis=1) < 500
    pauses, i = [], 0
    while i < n:
        j = i
        while j < n and quiet[j]:
            j += 1
        if j - i >= 12:
            pauses.append(((i + j) / 2, j - i))
        i = max(j, i + 1)
    starts = _heard(a, texts, lang, pauses)
    total, done, cuts = sum(len(t) for t in texts), 0, [0.0]
    for k, t in enumerate(texts[:-1]):
        done += len(t)
        want, reach = n * done / total, max(120, n * 0.5 * min(len(t), len(texts[k + 1])) / total)
        if starts:
            want, reach = starts[k] - 15, 90
        near = [(length - abs(at - want) * 60 / reach, at) for at, length in pauses if abs(at - want) < reach and at > cuts[-1] + 20]
        cuts.append(max(near)[1] if near else max(want, cuts[-1] + 20))
    cuts.append(n)
    return [a[int(x * hop): int(y * hop)] for x, y in zip(cuts, cuts[1:])]


def speak(texts, lang, folder, tick=lambda done, total: None, voice=KOKORO_VOICE, speed=0.97):
    """A wav path for every text, in order. Finished clips are reused."""
    files = [_file(folder, lang, t, voice, speed) for t in texts]
    todo = [i for i, f in enumerate(files) if not f.exists()]
    if lang == "en":
        for k, i in enumerate(todo):
            tick(k, len(todo))
            if not files[i].exists():
                a, heard = _kokoro(texts[i], voice, speed)
                a, off = _cut(a)
                files[i].parent.mkdir(parents=True, exist_ok=True)
                files[i].with_suffix(".json").write_text(json.dumps([[w, max(0, s - off), max(0, e - off)] for w, s, e in heard], ensure_ascii=False), encoding="utf-8")
                _write(files[i], a)
        return files
    while todo:                                    # neighbours are spoken together, up to about two minutes
        tick(len(files) - len(todo), len(files))
        group = [todo.pop(0)]
        while todo and todo[0] == group[-1] + 1 and sum(len(texts[i]) for i in group) + len(texts[todo[0]]) < 1500:
            group.append(todo.pop(0))
        audio = _gemini("\n\n".join(texts[i] for i in group), lang)
        for i, part in zip(group, _split(audio, [texts[i] for i in group], lang)):
            _write(files[i], _trim(part))
    return files
