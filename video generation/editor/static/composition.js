/* The caption + text layer, drawn the same way in the editor preview and in the export.
 * Export (render.py) opens /overlay in headless Chromium and calls renderFrame() for every
 * frame, so whatever the style panel shows is exactly what gets burned into the video.
 *
 * Coordinates are the real canvas in pixels: 1080x1920 for a reel, 1920x1080 for YouTube, 1080x1080 square.
 * The editor scales the stage with CSS. */

var FORMATS = {
  reel:    { label: 'Reel / Short 9:16', width: 1080, height: 1920 },
  youtube: { label: 'YouTube 16:9',      width: 1920, height: 1080 },
  square:  { label: 'Square 1:1',        width: 1080, height: 1080 },
};

/* Where a picture-in-picture B-roll clip sits, for the project's shape (pixels). Mirrored in render.py. */
function pipBox(W, H) {
  if (W > H) { const w = Math.round(W * 0.42), h = Math.round(H * 0.42); return { x: W - w - Math.round(W * 0.035), y: Math.round(H * 0.06), w, h }; }
  if (W === H) { const w = Math.round(W * 0.8), h = Math.round(H * 0.56); return { x: Math.round((W - w) / 2), y: Math.round(H * 0.06), w, h }; }
  const w = Math.round(W * 0.889), h = Math.round(H * 0.573); return { x: Math.round((W - w) / 2), y: Math.round(H * 0.0885), w, h };
}

var FONTS = ['Montserrat', 'Anton', 'Bebas Neue', 'Poppins', 'Inter', 'Playfair Display', 'Oswald', 'Archivo Black'];

var PRESETS = {
  hormozi:   { label: 'Hormozi pop',   font: 'Montserrat', weight: 900, size: 88, color: '#ffffff', highlight: '#ffe600',
               stroke: 9, strokeColor: '#000000', uppercase: true, words: 3, y: 66, box: false, boxColor: '#000000',
               boxOpacity: 0.55, anim: 'pop', shadow: true, italic: false, wordBox: false },
  minimal:   { label: 'Clean minimal', font: 'Inter', weight: 600, size: 62, color: '#ffffff', highlight: '#ffffff',
               stroke: 0, strokeColor: '#000000', uppercase: false, words: 6, y: 78, box: true, boxColor: '#000000',
               boxOpacity: 0.55, anim: 'fade', shadow: false, italic: false, wordBox: false },
  neon:      { label: 'Neon karaoke',  font: 'Poppins', weight: 800, size: 78, color: '#ffffff', highlight: '#39ff14',
               stroke: 6, strokeColor: '#000000', uppercase: true, words: 4, y: 64, box: false, boxColor: '#000000',
               boxOpacity: 0.5, anim: 'karaoke', shadow: true, italic: false, wordBox: false },
  editorial: { label: 'Editorial serif', font: 'Playfair Display', weight: 700, size: 74, color: '#ffffff', highlight: '#f5c26b',
               stroke: 0, strokeColor: '#000000', uppercase: false, words: 5, y: 74, box: false, boxColor: '#000000',
               boxOpacity: 0.5, anim: 'fade', shadow: true, italic: true, wordBox: false },
  boldbox:   { label: 'Bold word box', font: 'Bebas Neue', weight: 400, size: 118, color: '#ffffff', highlight: '#111111',
               stroke: 0, strokeColor: '#000000', uppercase: true, words: 2, y: 60, box: false, boxColor: '#ffe600',
               boxOpacity: 1, anim: 'pop', shadow: true, italic: false, wordBox: true },
  mono:      { label: 'Mono tech',     font: 'Archivo Black', weight: 400, size: 70, color: '#e8e8e8', highlight: '#ff5c39',
               stroke: 5, strokeColor: '#000000', uppercase: true, words: 3, y: 70, box: false, boxColor: '#000000',
               boxOpacity: 0.5, anim: 'pop', shadow: false, italic: false, wordBox: false },
};

/* Every captioned word on the timeline: words from each main-track clip's transcript,
 * moved from source time to timeline time and clipped to the part of the clip that is used. */
function captionWords(project, transcripts) {
  const out = [];
  for (const c of (project.tracks.main || [])) {
    const tr = transcripts[c.media];
    if (!tr) continue;
    for (const w of tr.words) {
      if (w.s < c.in - 0.05 || w.s >= c.out) continue;
      const s = c.start + (w.s - c.in), e = c.start + Math.min(w.e, c.out) - c.in;
      out.push({ w: w.w, s, e: Math.max(e, s + 0.08) });
    }
  }
  return out.sort((a, b) => a.s - b.s);
}

/* Group words into on-screen pages: at most `max` words, and a new page after a pause
 * or at the end of a sentence. */
function captionPages(words, max) {
  const pages = [];
  let cur = [];
  words.forEach((w, i) => {
    const prev = words[i - 1];
    const brk = cur.length >= max || (prev && (w.s - prev.e > 0.6 || /[.!?]$/.test(prev.w)));
    if (brk && cur.length) { pages.push(cur); cur = []; }
    cur.push(w);
  });
  if (cur.length) pages.push(cur);
  return pages.map((ws, i) => ({ i, words: ws, s: ws[0].s, e: Math.max(ws[ws.length - 1].e, ws[0].s + 0.4) }));
}

function _hex(c, a) {
  const m = /^#?([0-9a-f]{6})$/i.exec(c || '');
  if (!m) return c;
  const n = parseInt(m[1], 16);
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
}

function _esc(s) {
  return String(s).replace(/[&<>"]/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]));
}

/* Draw the caption + text layer for time t into root (an element the size of the canvas).
 * Returns a key that changes only when the picture changes, so export can reuse frames. */
function renderFrame(root, project, transcripts, t, cache) {
  const st = Object.assign({}, PRESETS.hormozi, project.style || {});
  let html = '', key = '';

  // text overlays (hooks, titles)
  for (const x of (project.tracks.text || [])) {
    if (t < x.start || t >= x.start + x.dur) continue;
    const a = Math.min(1, (t - x.start) / 0.25, (x.start + x.dur - t) / 0.25);
    const aq = Math.round(a * 10) / 10;
    key += `T${x.id}:${aq};`;
    html += `<div class="ov-text" style="top:${x.y ?? 14}%;opacity:${aq};font-family:'${st.font}';font-weight:${Math.max(st.weight, 700)};
      font-size:${x.size || 76}px;color:${x.color || '#fff'};background:${_hex(x.bg || '#000000', x.bgOpacity ?? 0.6)}">${_esc(x.text)}</div>`;
  }

  // captions
  if (project.captions?.enabled !== false) {
    const words = (cache && cache.words) || captionWords(project, transcripts);
    const pages = (cache && cache.pages) || captionPages(words, st.words || 3);
    const pg = pages.find(p => t >= p.s && t < p.e + 0.15);
    if (pg) {
      const cur = pg.words.findIndex(w => t >= w.s && t < w.e + 0.05);
      const active = cur >= 0 ? cur : pg.words.findIndex(w => w.s > t) - 1;
      let pop = 1;
      if (st.anim === 'pop' && active >= 0) {
        const age = t - pg.words[active].s;
        pop = age < 0.12 ? Math.round((1.18 - age * 1.5) * 100) / 100 : 1;
      }
      key += `P${pg.i}:${active}:${pop};`;
      const shadow = st.shadow ? 'text-shadow:0 6px 18px rgba(0,0,0,.55);' : '';
      const stroke = st.stroke ? `-webkit-text-stroke:${st.stroke}px ${st.strokeColor};paint-order:stroke fill;` : '';
      const spans = pg.words.map((w, i) => {
        let txt = _esc(st.uppercase ? w.w.toUpperCase() : w.w);
        const isOn = i === active;
        let style = `color:${st.color};`;
        if (isOn && !st.wordBox) style = `color:${st.highlight};`;
        if (isOn && st.wordBox) style = `color:${st.highlight};background:${_hex(st.boxColor, st.boxOpacity)};padding:0 .18em;border-radius:.12em;`;
        if (st.anim === 'karaoke' && i < active) style = `color:${st.highlight};`;
        if (st.anim === 'fade' && i > active && active >= 0) style += 'opacity:.55;';
        if (isOn && st.anim === 'pop') style += `display:inline-block;transform:scale(${pop});`;
        return `<span style="${style}">${txt}</span>`;
      }).join(' ');
      const box = st.box ? `background:${_hex(st.boxColor, st.boxOpacity)};padding:.25em .5em;border-radius:.3em;` : '';
      html += `<div class="ov-cap" style="top:${st.y}%;"><div style="display:inline-block;max-width:${Math.round((project.width || 1080) * 0.84)}px;${box}font-family:'${st.font}';
        font-weight:${st.weight};font-size:${st.size}px;line-height:1.12;${st.italic ? 'font-style:italic;' : ''}${shadow}${stroke}">${spans}</div></div>`;
    }
  }
  if (!cache || cache.lastKey !== key) {
    root.innerHTML = html;
    if (cache) cache.lastKey = key;
  }
  return key;
}

/* Shared CSS for the overlay layer. */
var OVERLAY_CSS = `
.ov-root{position:absolute;inset:0;overflow:hidden;pointer-events:none}
.ov-cap{position:absolute;left:0;right:0;text-align:center;transform:translateY(-50%)}
.ov-text{position:absolute;left:5.5%;right:5.5%;text-align:center;padding:.3em .5em;border-radius:.25em;line-height:1.15;transform:translateY(-50%)}
`;

if (typeof module !== 'undefined') module.exports = { FORMATS, pipBox, PRESETS, FONTS, captionWords, captionPages, renderFrame, OVERLAY_CSS };
