/* Reel Factory editor. Vanilla JS, no build step.
 * The project is one JSON document (tracks of clips + caption style), autosaved to the server.
 * Preview = <video>/<img> layers + the shared composition.js caption layer; export renders the same. */

document.head.insertAdjacentHTML('beforeend', '<style>' + OVERLAY_CSS + '</style>');
const $ = id => document.getElementById(id);
const S = {
  project: null, media: [], transcripts: {}, t: 0, playing: false, sel: null, zoom: 60,
  capCache: null, clock: null, els: {}, saveTimer: null,
};
const TRACKS = ['text', 'broll', 'main', 'audio'];
const uid = () => Math.random().toString(36).slice(2, 9);
const fmt = s => { s = Math.max(0, s); return `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`; };
const mediaOf = name => S.media.find(m => m.name === name);
const clipEnd = c => c.start + (c.out - c.in);
const totalDur = () => {
  const p = S.project, ends = [];
  for (const k of ['main', 'broll', 'audio']) p.tracks[k].forEach(c => ends.push(clipEnd(c)));
  p.tracks.text.forEach(x => ends.push(x.start + x.dur));
  return Math.max(0, ...ends);
};

function newProject(name, format = 'reel') {
  const f = FORMATS[format] || FORMATS.reel;
  return { name, format, width: f.width, height: f.height, fps: 30, mainVolume: 1,
           // long-form YouTube reads better with subtitle-style captions: smaller, lower, more words per line
           style: Object.assign({ preset: 'hormozi' }, PRESETS.hormozi, format === 'youtube' ? { size: 60, y: 86, words: 7, stroke: 6 } : {}),
           captions: { enabled: true },
           tracks: { main: [], broll: [], text: [], audio: [] } };
}

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}

/* ------------------------------------------------------------ project load / save */

async function loadProjects(select) {
  const names = await api('api/projects');
  if (!names.length) {
    await saveNow(newProject('my-first-reel'));
    names.push('my-first-reel');
  }
  $('projSel').innerHTML = names.map(n => `<option>${n}</option>`).join('');
  const want = select || localStorage.getItem('rf-project') || names[0];
  $('projSel').value = names.includes(want) ? want : names[0];
  await openProject($('projSel').value);
}

async function openProject(name) {
  if (S.proposal) discardProposal();
  const p = await api('api/project/' + encodeURIComponent(name));
  for (const k of TRACKS) p.tracks[k] = p.tracks[k] || [];
  p.style = Object.assign({}, PRESETS.hormozi, p.style || {});
  p.captions = p.captions || { enabled: true };
  p.width = p.width || 1080; p.height = p.height || 1920;
  S.project = p; S.sel = null; S.t = 0;
  localStorage.setItem('rf-project', name);
  Object.values(S.els).forEach(e => e.remove()); S.els = {};
  await loadTranscripts();
  renderAll();
}

function saveSoon() {
  $('saveState').textContent = 'unsaved…';
  clearTimeout(S.saveTimer);
  S.saveTimer = setTimeout(() => saveNow(), 700);
}

async function saveNow(p = S.project) {
  const r = await api('api/project/' + encodeURIComponent(p.name), {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(p) });
  $('saveState').textContent = 'saved ' + r.saved;
}

function changed() {                    // anything in the project changed
  S.capCache = null; fitStage();
  renderTimeline(); renderInspector(); drawFrame(); saveSoon();
}

/* ------------------------------------------------------------ media bin */

async function loadMedia() {
  S.media = await api('api/media');
  renderMedia();
}

function renderMedia() {
  $('mediaList').innerHTML = S.media.map(m => `
    <div class="mitem" draggable="true" data-media="${m.name}">
      <div class="th" style="${m.thumb ? `background-image:url('${m.thumb}')` : m.kind === 'image' ? `background-image:url('media/${encodeURIComponent(m.name)}')` : ''}">${m.thumb || m.kind === 'image' ? '' : m.kind}</div>
      <div><div class="nm">${m.name}</div>
        <div class="meta">${m.kind}${m.duration ? ' · ' + fmt(m.duration) : ''}${m.width ? ` · ${m.width}×${m.height}` : ''}
          ${m.kind === 'video' && m.has_audio ? (m.transcribed || S.transcripts[m.name]
            ? '<span title="Captions ready">✓ captions</span>'
            : `<button data-tr="${m.name}" title="Make word-timed captions with Whisper (GPU)">Captions</button>`) : ''}
        </div></div>
    </div>`).join('') || '<p class="muted small">No media yet.</p>';
}

async function upload(files) {
  for (const f of files) {
    $('saveState').textContent = 'uploading ' + f.name + '…';
    const fd = new FormData(); fd.append('file', f);
    try { await api('api/media', { method: 'POST', body: fd }); }
    catch (e) { alertBar('Upload failed: ' + e.message); }
  }
  $('saveState').textContent = '';
  const had = new Set(S.media.map(m => m.name));
  await loadMedia();
  const first = S.media.find(m => !had.has(m.name) && m.kind === 'video');     // the first recording goes straight in, with captions
  if (first && !S.project.tracks.main.length) await startWith(first);
  else if (first) chatAdd('bot', `${esc(first.name)} is added. <div class="acts"><button class="primary" data-fresh="${esc(first.name)}">Start a new video with it</button><span class="muted small">or say where to put it in this one</span></div>`);
}

async function freshVideo(name) {
  const m = S.media.find(x => x.name === name); if (!m) return;
  if (S.proposal) discardProposal();
  const base = name.replace(/\.\w+$/, '').replace(/[^\w.\- ]/g, '-').slice(0, 50) || 'video', taken = [...$('projSel').options].map(o => o.value.toLowerCase());
  let n = base; for (let i = 2; taken.includes(n.toLowerCase()); i++) n = `${base} ${i}`;
  await saveNow(); await saveNow(newProject(n, 'reel')); await loadProjects(n); await startWith(m);
}

async function startWith(m) {
  if (m.width) setFormat(m.width > m.height ? 'youtube' : m.width === m.height ? 'square' : 'reel');
  addClip('main', m.name, 0); renderPresets();
  if (m.has_audio) { alertBar('Writing the captions…'); await transcribe(m.name); alertBar('Captions are ready.'); }
}

async function transcribe(name, btn) {
  if (btn) { btn.disabled = true; btn.textContent = 'transcribing…'; }
  try {
    S.transcripts[name] = await api('api/transcribe/' + encodeURIComponent(name), { method: 'POST' });
    S.capCache = null; drawFrame();
  } catch (e) { alertBar('Captions failed: ' + e.message); }
  await loadMedia();
}

async function loadTranscripts() {
  for (const c of S.project.tracks.main) {
    if (S.transcripts[c.media]) continue;
    try { S.transcripts[c.media] = await api('api/transcript/' + encodeURIComponent(c.media)); } catch (_) {}
  }
  S.capCache = null;
}

function alertBar(msg) {               // notices get their own spot, so autosave can't overwrite them
  const n = $('notice'); n.textContent = msg; n.title = msg;
  clearTimeout(alertBar.t); alertBar.t = setTimeout(() => { if (n.textContent === msg) n.textContent = ''; }, 7000);
}

/* ------------------------------------------------------------ style panel */

const SAMPLE = ['THIS', 'IS', 'YOUR', 'STYLE'];
function sampleHtml(st, scale) {
  const sz = Math.round(st.size * scale);
  return SAMPLE.slice(0, Math.max(2, Math.min(4, st.words))).map((w, i) => {
    const on = i === 1;
    const word = st.uppercase ? w : w.charAt(0) + w.slice(1).toLowerCase();
    let css = `font-family:'${st.font}';font-weight:${st.weight};font-size:${sz}px;${st.italic ? 'font-style:italic;' : ''}color:${on ? st.highlight : st.color};`;
    if (st.stroke) css += `-webkit-text-stroke:${Math.max(1, st.stroke * scale)}px ${st.strokeColor};paint-order:stroke fill;`;
    if (on && st.wordBox) css += `background:${st.boxColor};padding:0 .15em;border-radius:.1em;`;
    if (st.shadow) css += 'text-shadow:0 2px 6px rgba(0,0,0,.6);';
    return `<span style="${css}">${word}</span>`;
  }).join('');
}

function renderPresets() {
  const cur = S.project.style.preset;
  $('presets').innerHTML = Object.entries(PRESETS).map(([k, p]) =>
    `<div class="preset${k === cur ? ' on' : ''}" data-preset="${k}"><div class="sample">${sampleHtml(p, 0.26)}</div>
      <div class="name">${p.label}</div></div>`).join('');
  $('capOn').checked = S.project.captions.enabled !== false;
  $('formatSel').value = S.project.format || (S.project.width > S.project.height ? 'youtube' : S.project.width === S.project.height ? 'square' : 'reel');
}

const CONTROLS = [
  ['font', 'Font', 'select', FONTS], ['size', 'Size', 'range', [36, 160, 1]], ['weight', 'Weight', 'range', [400, 900, 100]],
  ['color', 'Text colour', 'color'], ['highlight', 'Highlight', 'color'], ['stroke', 'Outline', 'range', [0, 16, 1]],
  ['strokeColor', 'Outline colour', 'color'], ['words', 'Words / line', 'range', [1, 8, 1]], ['y', 'Position ↕', 'range', [8, 92, 1]],
  ['uppercase', 'UPPERCASE', 'check'], ['italic', 'Italic', 'check'], ['shadow', 'Shadow', 'check'],
  ['anim', 'Animation', 'select', ['pop', 'karaoke', 'fade', 'none']], ['box', 'Background box', 'check'],
  ['wordBox', 'Box on active word', 'check'], ['boxColor', 'Box colour', 'color'], ['boxOpacity', 'Box opacity', 'range', [0, 1, 0.05]],
];

function renderControls() {
  const st = S.project.style;
  $('controls').innerHTML = CONTROLS.map(([k, label, type, opt]) => {
    let input;
    if (type === 'select') input = `<select data-k="${k}">${opt.map(o => `<option${o === st[k] ? ' selected' : ''}>${o}</option>`).join('')}</select>`;
    else if (type === 'range') input = `<span class="val"><input type="range" data-k="${k}" min="${opt[0]}" max="${opt[1]}" step="${opt[2]}" value="${st[k]}"><span class="num">${st[k]}</span></span>`;
    else if (type === 'color') input = `<input type="color" data-k="${k}" value="${st[k]}">`;
    else input = `<input type="checkbox" data-k="${k}"${st[k] ? ' checked' : ''}>`;
    return `<label>${label}</label>${input}`;
  }).join('') + `<label>Main volume</label><span class="val"><input type="range" id="mainVol" min="0" max="2" step="0.05" value="${S.project.mainVolume ?? 1}"><span class="num">${S.project.mainVolume ?? 1}</span></span>`;
}

function onControl(e) {
  const el = e.target;
  if (el.id === 'mainVol') { S.project.mainVolume = +el.value; el.nextElementSibling.textContent = el.value; saveSoon(); return; }
  const k = el.dataset.k; if (!k) return;
  const v = el.type === 'checkbox' ? el.checked : el.type === 'range' ? +el.value : el.value;
  S.project.style[k] = v;
  if (el.type === 'range') el.nextElementSibling.textContent = v;
  S.capCache = null; drawFrame(); saveSoon();
  document.querySelector('.preset.on .sample')?.replaceChildren();
  renderPresetCurrent();
}

function renderPresetCurrent() {         // the selected preset card mirrors your tweaks
  const card = document.querySelector(`.preset[data-preset="${S.project.style.preset}"] .sample`);
  if (card) card.innerHTML = sampleHtml(S.project.style, 0.26);
}

/* ------------------------------------------------------------ factory + exports panes */

async function renderFactory() {
  const f = await api('api/factory');
  $('factory').innerHTML = f.stages.map(s => `<div class="stage-group">${s.title}</div>` + s.tools.map(t => `
    <div class="tool"><div class="tn">${t.name} <span class="badge ${t.status}">${t.status}</span>
      ${t.license ? `<span class="lic">${t.license}</span>` : ''}</div>
      <div class="what">${t.what}${t.from ? ` <span class="lic">· from ${t.from}</span>` : ''}</div>
      ${t.use ? `<div class="what"><b>How:</b> ${t.use}</div>` : ''}
      <div class="acts">${t.repo ? `<a href="${t.repo}" target="_blank" rel="noopener">repo ↗</a>` : ''}
        ${t.install ? `<button data-copy="${t.install.replace(/"/g, '&quot;')}" title="${t.install.replace(/"/g, '&quot;')}">copy install</button>` : ''}</div>
    </div>`).join('')).join('');
}

async function renderExports() {
  const list = await api('api/exports');
  $('exports').innerHTML = list.length ? list.map(x => `
    <div class="exp-item"><div class="small">${x.name}</div>
      <video src="exports/${encodeURIComponent(x.name)}" controls preload="metadata"></video>
      <div class="acts"><a href="exports/${encodeURIComponent(x.name)}" download>download</a>
        <button data-score="${x.name}">${x.score ? 'Show brain curve' : 'Score with TRIBE v2'}</button>
        <span class="muted small" data-scorestate="${x.name}"></span></div></div>`).join('')
    : '<p class="muted small">No exports yet. Press Export MP4.</p>';
}

/* ------------------------------------------------------------ preview engine */

function fitStage() {
  const W = S.project?.width || 1080, H = S.project?.height || 1920, st = $('stage');
  st.style.width = W + 'px'; st.style.height = H + 'px';
  const wrap = $('stageWrap'), k = Math.min(wrap.clientWidth / W, wrap.clientHeight / H) * 0.98;
  st.style.transform = `scale(${k})`;
}

function elFor(c, track) {
  if (S.els[c.id]) return S.els[c.id];
  const m = mediaOf(c.media) || { kind: /\.(png|jpe?g|webp|gif)$/i.test(c.media) ? 'image' : /\.(mp3|wav|m4a|aac|ogg|flac)$/i.test(c.media) ? 'audio' : 'video' };
  // anything on the Audio track is played as sound only, even when the file is a video
  const tag = m.kind === 'image' ? 'img' : (m.kind === 'audio' || track === 'audio') ? 'audio' : 'video';
  const el = document.createElement(tag);
  el.src = 'media/' + encodeURIComponent(c.media);
  if (tag !== 'img') { el.preload = 'auto'; el.playsInline = true; }
  if (track === 'broll' && tag === 'video') el.muted = true;
  el.className = track === 'broll' && c.fit === 'pip' ? 'pip' : 'cover';
  if (tag === 'audio') el.style.display = 'none';
  (track === 'audio' ? $('audioPool') : $(track === 'main' ? 'mainLayer' : 'brollLayer')).appendChild(el);
  S.els[c.id] = el;
  return el;
}

function syncMedia() {
  const t = S.t, live = new Set();
  for (const track of ['main', 'broll', 'audio']) {
    for (const c of S.project.tracks[track]) {
      const on = t >= c.start && t < clipEnd(c);
      if (!on && !S.els[c.id]) continue;
      const el = elFor(c, track);
      live.add(c.id);
      if (track !== 'audio') placeVisual(el, track === 'broll' && c.fit === 'pip');
      if (track !== 'audio') el.style.display = on ? 'block' : 'none';
      if (el.tagName === 'IMG') continue;
      if (track === 'main') el.volume = Math.min(1, (S.project.mainVolume ?? 1) * (c.volume ?? 1));
      if (track === 'audio') el.volume = Math.min(1, c.volume ?? 0.6);
      if (!on) { if (!el.paused) el.pause(); continue; }
      const want = c.in + (t - c.start);
      if (!S.playing || Math.abs(el.currentTime - want) > 0.3) { try { el.currentTime = want; } catch (_) {} }
      if (S.playing && el.paused) el.play().catch(() => {});
      if (!S.playing && !el.paused) el.pause();
    }
  }
  for (const [id, el] of Object.entries(S.els)) if (!live.has(id)) { el.pause?.(); el.remove(); delete S.els[id]; }
}

const DEMO = { words: ['Here', 'is', 'how', 'your', 'captions', 'will', 'look', 'in', 'this', 'style'] };
function drawFrame() {
  const p = S.project;
  if (!S.capCache) {
    const words = captionWords(p, S.transcripts);
    const st = Object.assign({}, PRESETS.hormozi, p.style);
    S.capCache = { words, pages: captionPages(words, st.words || 3), lastKey: null, demo: !words.length };
    if (!words.length) {           // nothing transcribed yet: loop a sample so the style is visible
      const dw = DEMO.words.map((w, i) => ({ w, s: i * 0.35, e: i * 0.35 + 0.33 }));
      S.capCache.words = dw; S.capCache.pages = captionPages(dw, st.words || 3);
    }
  }
  const t = S.capCache.demo ? (performance.now() / 1000) % 3.6 : S.t;
  renderFrame($('ovRoot'), p, S.transcripts, t, S.capCache);
  $('emptyHint').style.display = p.tracks.main.length ? 'none' : 'block';
  $('tc').textContent = `${fmt(S.t)} / ${fmt(totalDur())}`;
  $('playhead').style.left = (64 + S.t * S.zoom) + 'px';
}

function tick() {
  if (S.playing) {
    S.t = S.clock.t0 + (performance.now() - S.clock.start) / 1000;
    if (S.t >= totalDur()) { S.t = totalDur(); setPlaying(false); }
    syncMedia();
  }
  drawFrame();
  if (S.playing) {           // keep the playhead visible
    const sc = $('tlScroll'), x = 64 + S.t * S.zoom;
    if (x > sc.scrollLeft + sc.clientWidth - 40) sc.scrollLeft = x - 120;
  }
  requestAnimationFrame(tick);
}

function setPlaying(on) {
  if (on && S.t >= totalDur() - 0.05) S.t = 0;
  S.playing = on;
  S.clock = { t0: S.t, start: performance.now() };
  $('playBtn').innerHTML = on ? '&#10073;&#10073;' : '&#9654;';
  syncMedia();
}

function seek(t) { S.t = Math.max(0, Math.min(t, Math.max(totalDur(), 0))); S.clock = { t0: S.t, start: performance.now() }; syncMedia(); drawFrame(); }

/* ------------------------------------------------------------ timeline */

function renderTimeline() {
  const dur = Math.max(totalDur() + 10, 30), w = 64 + dur * S.zoom;
  $('tlInner').style.width = w + 'px';
  const step = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600].find(s => s * S.zoom >= 70) || 600;
  let r = '';
  for (let s = 0; s <= dur; s += step) r += `<i style="left:${64 + s * S.zoom}px">${fmt(s).replace(/\.0$/, '')}</i>`;
  $('ruler').innerHTML = r;
  for (const tr of TRACKS) {
    const row = document.querySelector(`.track[data-track="${tr}"]`);
    row.querySelectorAll('.clip').forEach(n => n.remove());
    for (const c of S.project.tracks[tr]) {
      const d = tr === 'text' ? c.dur : c.out - c.in, start = c.start;
      const el = document.createElement('div');
      el.className = 'clip' + (S.sel?.id === c.id ? ' sel' : '');
      el.dataset.id = c.id; el.dataset.track = tr;
      el.style.left = (64 + start * S.zoom) + 'px'; el.style.width = Math.max(6, d * S.zoom) + 'px';
      el.title = tr === 'text' ? c.text : c.media;
      el.innerHTML = `<span class="h l"></span>${tr === 'text' ? '“' + c.text + '”' : c.media}<span class="h r"></span>`;
      row.appendChild(el);
    }
  }
  drawScore();
}

function findClip(id) {
  for (const tr of TRACKS) { const c = S.project.tracks[tr].find(x => x.id === id); if (c) return [c, tr]; }
  return [null, null];
}

function xToTime(clientX) {
  const sc = $('tlScroll'), rect = sc.getBoundingClientRect();
  return Math.max(0, (clientX - rect.left + sc.scrollLeft - 64) / S.zoom);
}

function snap(t, ignoreId) {
  const pts = [0, S.t];
  for (const tr of TRACKS) for (const c of S.project.tracks[tr]) {
    if (c.id === ignoreId) continue;
    pts.push(c.start, tr === 'text' ? c.start + c.dur : clipEnd(c));
  }
  const tol = 8 / S.zoom;
  for (const p of pts) if (Math.abs(p - t) < tol) return p;
  return t;
}

function noOverlap(track, c) {           // main track: clips never overlap
  if (track !== 'main') return;
  const others = S.project.tracks.main.filter(x => x.id !== c.id).sort((a, b) => a.start - b.start);
  for (const o of others) if (c.start < clipEnd(o) && clipEnd(c) > o.start) c.start = clipEnd(o);
}

function addClip(track, mediaName, t) {
  const m = mediaOf(mediaName); if (!m) return;
  pushUndo();
  const kindOk = { main: ['video', 'image'], broll: ['video', 'image'], audio: ['audio', 'video'], text: [] }[track];
  if (!kindOk.includes(m.kind)) { alertBar(`${m.kind} can't go on the ${track} track`); return; }
  const len = m.kind === 'image' ? 3 : m.duration || 3;
  const c = { id: uid(), media: m.name, in: 0, out: len, start: snap(t), hasAudio: !!m.has_audio };
  if (m.kind === 'image') c.image = true;
  if (track === 'broll') c.fit = 'cover';
  if (track === 'audio') c.volume = 0.6;
  S.project.tracks[track].push(c);
  noOverlap(track, c);
  S.sel = { id: c.id };
  if (track === 'main' && m.kind === 'video' && m.has_audio && !S.transcripts[m.name]) loadTranscripts().then(() => { S.capCache = null; drawFrame(); });
  changed(); syncMedia();
}

function addText() {
  pushUndo();
  const x = { id: uid(), text: 'Your hook here', start: S.t, dur: 2.5, y: 14, size: 76, color: '#ffffff', bg: '#000000', bgOpacity: 0.6 };
  S.project.tracks.text.push(x); S.sel = { id: x.id }; changed();
}

function splitSel() {
  const [c, tr] = S.sel ? findClip(S.sel.id) : [null];
  if (!c) return;
  pushUndo();
  if (tr === 'text') {
    if (S.t <= c.start || S.t >= c.start + c.dur) return;
    const d2 = c.start + c.dur - S.t; c.dur = S.t - c.start;
    S.project.tracks.text.push(Object.assign({}, c, { id: uid(), start: S.t, dur: d2 }));
  } else {
    if (S.t <= c.start || S.t >= clipEnd(c)) return;
    const cut = c.in + (S.t - c.start), b = Object.assign({}, c, { id: uid(), in: cut, start: S.t });
    c.out = cut; S.project.tracks[tr].push(b);
  }
  changed();
}

function deleteSel() {
  if (!S.sel) return;
  pushUndo();
  for (const tr of TRACKS) S.project.tracks[tr] = S.project.tracks[tr].filter(c => c.id !== S.sel.id);
  if (S.els[S.sel.id]) { S.els[S.sel.id].remove(); delete S.els[S.sel.id]; }
  S.sel = null; changed();
}

/* drag / trim with the pointer */
let drag = null;
function onTimelineDown(e) {
  const clipEl = e.target.closest('.clip');
  if (e.target.closest('.ruler')) { seek(xToTime(e.clientX)); drag = { seek: true }; return; }
  if (!clipEl) { S.sel = null; renderTimeline(); renderInspector(); return; }
  const [c, tr] = findClip(clipEl.dataset.id);
  S.sel = { id: c.id };
  const mode = e.target.classList.contains('l') ? 'l' : e.target.classList.contains('r') ? 'r' : 'move';
  drag = { c, tr, mode, x0: e.clientX, orig: JSON.parse(JSON.stringify(c)), before: JSON.stringify(S.project) };
  renderTimeline(); renderInspector();
  e.preventDefault();
}
function onTimelineMove(e) {
  if (!drag) return;
  if (drag.seek) { seek(xToTime(e.clientX)); return; }
  const { c, tr, mode, orig } = drag, dt = (e.clientX - drag.x0) / S.zoom;
  const m = mediaOf(c.media), maxOut = tr === 'text' || !m || m.kind === 'image' ? Infinity : m.duration;
  if (mode === 'move') c.start = Math.max(0, snap(orig.start + dt, c.id));
  else if (tr === 'text') {
    if (mode === 'l') { const s = Math.min(orig.start + orig.dur - 0.2, Math.max(0, orig.start + dt)); c.dur = orig.dur - (s - orig.start); c.start = s; }
    else c.dur = Math.max(0.2, orig.dur + dt);
  } else if (mode === 'l') {
    const d = Math.max(-orig.in, Math.min(dt, orig.out - orig.in - 0.1));
    c.in = orig.in + d; c.start = Math.max(0, orig.start + d);
  } else c.out = Math.min(maxOut, Math.max(orig.in + 0.1, orig.out + dt));
  renderTimeline(); seekQuiet();
}
function onTimelineUp() {
  if (drag && !drag.seek) {
    noOverlap(drag.tr, drag.c);
    if (JSON.stringify(drag.c) !== JSON.stringify(drag.orig)) {   // moved or trimmed: one undo step
      S.undo.push(drag.before); if (S.undo.length > 40) S.undo.shift(); $('undoBtn').disabled = false;
      changed(); syncMedia();
    }
  }
  drag = null;
}
function seekQuiet() { syncMedia(); drawFrame(); }

/* ------------------------------------------------------------ inspector */

function renderInspector() {
  const box = $('inspector');
  const [c, tr] = S.sel ? findClip(S.sel.id) : [null];
  if (!c) { box.innerHTML = '<p class="muted small full">Click a clip on the timeline. Space plays, S splits, Delete removes.</p>'; return; }
  const num = (k, v, step = 0.1) => `<label>${k}</label><input type="number" step="${step}" data-f="${k}" value="${(+v).toFixed(2)}">`;
  let h = `<div class="full small"><b>${tr}</b> · ${tr === 'text' ? 'text overlay' : c.media}</div>`;
  if (tr === 'text') {
    h += `<label>Text</label><input data-f="text" value="${c.text.replace(/"/g, '&quot;')}">` + num('start', c.start) + num('dur', c.dur)
       + num('y', c.y ?? 14, 1) + num('size', c.size ?? 76, 2)
       + `<label>Colour</label><input type="color" data-f="color" value="${c.color || '#ffffff'}">`
       + `<label>Box</label><input type="color" data-f="bg" value="${c.bg || '#000000'}">`;
  } else {
    h += num('start', c.start) + num('in', c.in) + num('out', c.out);
    if (tr === 'main' || tr === 'audio') h += num('volume', c.volume ?? (tr === 'audio' ? 0.6 : 1), 0.05);
    if (tr === 'broll') h += `<label>Fit</label><select data-f="fit"><option value="cover"${c.fit !== 'pip' ? ' selected' : ''}>full frame</option><option value="pip"${c.fit === 'pip' ? ' selected' : ''}>picture-in-picture</option></select>`;
    if (tr === 'main' && S.transcripts[c.media]) {
      const ws = S.transcripts[c.media].words.map((w, i) => [w, i]).filter(([w]) => w.s >= c.in && w.s < c.out);
      h += `<div class="full small muted" style="margin-top:8px">Fix caption words (in this clip):</div>
        <div class="full words">${ws.map(([w, i]) => `<input data-word="${i}" value="${w.w.replace(/"/g, '&quot;')}" size="${Math.max(2, w.w.length)}">`).join('')}</div>`;
    }
  }
  box.innerHTML = h;
}

async function onInspector(e) {
  const el = e.target, [c, tr] = S.sel ? findClip(S.sel.id) : [null];
  if (!c) return;
  if (el.dataset.word !== undefined) {
    const tr2 = S.transcripts[c.media]; tr2.words[+el.dataset.word].w = el.value;
    await api('api/transcript/' + encodeURIComponent(c.media), { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(tr2) });
    S.capCache = null; drawFrame(); return;
  }
  const f = el.dataset.f; if (!f) return;
  c[f] = el.type === 'number' ? +el.value : el.value;
  if (el.type === 'number') {                // keep clips valid whatever is typed
    for (const k of ['start', 'in', 'dur', 'volume', 'size']) if (k in c && (isNaN(c[k]) || c[k] < 0)) c[k] = 0;
    if ('out' in c) {
      const m = mediaOf(c.media), max = m && m.kind !== 'image' && m.duration ? m.duration : Infinity;
      if (isNaN(c.out)) c.out = c.in + 1;
      c.out = Math.min(max, Math.max(c.in + 0.1, c.out)); c.in = Math.min(c.in, c.out - 0.1);
    }
    if ('dur' in c) c.dur = Math.max(0.2, c.dur);
    renderInspector();
  }
  if (f === 'fit' && S.els[c.id]) S.els[c.id].className = c.fit === 'pip' ? 'pip' : 'cover';
  S.capCache = null; renderTimeline(); drawFrame(); syncMedia(); saveSoon();
}

/* ------------------------------------------------------------ export + score */

async function poll(job, onTick) {
  for (;;) {
    const s = await api('api/export-status/' + job);
    onTick(s);
    if (s.state === 'done' || s.state === 'error') return s;
    await new Promise(r => setTimeout(r, 1200));
  }
}

async function exportNow() {
  await saveNow();
  $('exportBtn').disabled = true;
  try {
    const { job } = await api('api/export/' + encodeURIComponent(S.project.name), { method: 'POST' });
    const s = await poll(job, s => { $('expState').textContent = `${s.progress}% ${s.message || ''}`; });
    $('expState').textContent = s.state === 'done' ? 'Exported' : 'export failed: ' + s.message;
    if (s.state === 'done') { showTab('exports'); renderExports(); const u = 'exports/' + encodeURIComponent(s.file); chatAdd('bot', `Your video is ready.<video src="${u}" controls style="display:block;max-height:240px;max-width:100%;margin:6px 0"></video><a href="${u}" download>Download</a>`); }
  } catch (e) { $('expState').textContent = 'export failed: ' + e.message; }
  $('exportBtn').disabled = false;
}

S.score = null;
async function scoreExport(name, btn) {
  const st = document.querySelector(`[data-scorestate="${name}"]`);
  try {
    S.score = await api('api/score-result/' + encodeURIComponent(name));
  } catch (_) {
    btn.disabled = true; st.textContent = 'scoring on the GPU, ~1–2 min…';
    const { job } = await api('api/score/' + encodeURIComponent(name), { method: 'POST' });
    const s = await poll(job, s => { st.textContent = s.message; });
    btn.disabled = false;
    if (s.state !== 'done') { st.textContent = 'failed: ' + s.message.slice(-200); return; }
    S.score = s.result;
  }
  const weak = S.score.weakest_seconds.filter(x => x < S.score.seconds - 2);
  st.textContent = `strongest at ${S.score.strongest_seconds.join(', ')}s · weakest at ${weak.join(', ') || '—'}s (curve on the timeline)`;
  btn.textContent = 'Show brain curve';
  drawScore();
}

function drawScore() {
  const cv = $('scoreCanvas'); if (!cv) return;
  const w = Math.max(200, $('tlInner').clientWidth - 64);
  cv.width = w; cv.style.left = '64px';
  const g = cv.getContext('2d'); g.clearRect(0, 0, cv.width, cv.height);
  if (!S.score) { g.fillStyle = '#6c6f75'; g.font = '11px JetBrains Mono'; g.fillText('Export, then "Score with TRIBE v2" to see the predicted brain-response curve here (non-commercial model).', 8, 26); return; }
  const v = S.score.series_relative.overall;
  g.strokeStyle = '#ffd23f'; g.lineWidth = 2; g.beginPath();
  v.forEach((y, i) => { const x = i * S.zoom, yy = 42 - y * 0.38; i ? g.lineTo(x, yy) : g.moveTo(x, yy); });
  g.stroke();
}

/* ------------------------------------------------------------ wiring */

function showTab(name) {
  document.querySelectorAll('.tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === name));
  document.querySelectorAll('.pane').forEach(p => p.hidden = p.dataset.pane !== name);
}

function placeVisual(el, pip) {
  el.className = pip ? 'pip' : 'cover';
  if (pip) {
    const b = pipBox(S.project.width || 1080, S.project.height || 1920);
    Object.assign(el.style, { left: b.x + 'px', top: b.y + 'px', width: b.w + 'px', height: b.h + 'px' });
  } else Object.assign(el.style, { left: '0', top: '0', width: '100%', height: '100%' });
}

function setFormat(key) {
  const f = FORMATS[key]; if (!f || S.project.format === key) return;
  pushUndo();
  Object.assign(S.project, { format: key, width: f.width, height: f.height });
  fitStage(); changed(); syncMedia();
}

function renderAll() { fitStage(); renderPresets(); renderControls(); renderTimeline(); renderInspector(); syncMedia(); drawFrame(); }

function wire() {
  window.addEventListener('resize', fitStage);
  new ResizeObserver(fitStage).observe($('stageWrap'));   // the chat log growing shrinks the preview area
  document.querySelector('.tabs').onclick = e => {
    const b = e.target.closest('[data-tab]'); if (!b) return;
    showTab(b.dataset.tab);
    if (b.dataset.tab === 'factory') renderFactory();
    if (b.dataset.tab === 'exports') renderExports();
  };
  $('presets').onclick = e => {
    const p = e.target.closest('[data-preset]'); if (!p) return;
    pushUndo();
    S.project.style = Object.assign({ preset: p.dataset.preset }, PRESETS[p.dataset.preset]);
    renderPresets(); renderControls(); S.capCache = null; drawFrame(); saveSoon();
  };
  $('controls').addEventListener('input', onControl);
  $('formatSel').onchange = e => setFormat(e.target.value);
  $('capOn').onchange = e => { S.project.captions.enabled = e.target.checked; S.capCache = null; drawFrame(); saveSoon(); };
  $('factory').onclick = e => { const b = e.target.closest('[data-copy]'); if (b) { navigator.clipboard?.writeText(b.dataset.copy); b.textContent = 'copied'; } };
  $('exports').onclick = e => { const b = e.target.closest('[data-score]'); if (b) scoreExport(b.dataset.score, b); };
  $('projSel').onchange = e => openProject(e.target.value);
  $('newBtn').onclick = async () => {
    const n = $('newName').value.trim().replace(/[^\w.\- ]/g, '-');
    if (!n) { $('newName').focus(); return; }
    if ([...$('projSel').options].some(o => o.value.toLowerCase() === n.toLowerCase())) {
      alertBar(`A project called “${n}” already exists — pick another name`); $('newName').focus(); return;
    }
    await saveNow(newProject(n, $('newFormat').value)); $('newName').value = ''; await loadProjects(n);
  };
  $('exportBtn').onclick = exportNow;
  $('playBtn').onclick = () => setPlaying(!S.playing);
  $('splitBtn').onclick = splitSel; $('delBtn').onclick = deleteSel; $('addText').onclick = addText;
  $('zoom').oninput = e => { S.zoom = +e.target.value; renderTimeline(); drawFrame(); };
  $('fileIn').onchange = e => upload(e.target.files);
  $('mediaList').onclick = e => { const b = e.target.closest('[data-tr]'); if (b) transcribe(b.dataset.tr, b); };
  $('mediaList').addEventListener('dragstart', e => { const m = e.target.closest('[data-media]'); if (m) e.dataTransfer.setData('text/x-media', m.dataset.media); });
  document.querySelectorAll('.track[data-track]').forEach(row => {
    row.addEventListener('dragover', e => { if (e.dataTransfer.types.includes('text/x-media')) { e.preventDefault(); row.classList.add('drag-over'); } });
    row.addEventListener('dragleave', () => row.classList.remove('drag-over'));
    row.addEventListener('drop', e => {
      row.classList.remove('drag-over');
      const name = e.dataTransfer.getData('text/x-media'); if (!name) return;
      e.preventDefault(); addClip(row.dataset.track, name, xToTime(e.clientX));
    });
  });
  // files from the computer, dropped anywhere
  let dzCount = 0;
  window.addEventListener('dragenter', e => { if (e.dataTransfer.types.includes('Files')) { dzCount++; document.body.classList.add('dz'); } });
  window.addEventListener('dragleave', e => { if (e.dataTransfer.types.includes('Files') && --dzCount <= 0) { dzCount = 0; document.body.classList.remove('dz'); } });
  window.addEventListener('dragover', e => { if (e.dataTransfer.types.includes('Files')) e.preventDefault(); });
  window.addEventListener('drop', e => {
    if (!e.dataTransfer.files.length) return;
    e.preventDefault(); dzCount = 0; document.body.classList.remove('dz'); upload(e.dataTransfer.files);
  });
  $('tlScroll').addEventListener('pointerdown', onTimelineDown);
  window.addEventListener('pointermove', onTimelineMove);
  window.addEventListener('pointerup', onTimelineUp);
  $('inspector').addEventListener('change', onInspector);
  window.addEventListener('keydown', e => {
    if (e.target.matches('input,textarea,select')) return;
    if (e.code === 'Space') { e.preventDefault(); if (e.repeat) return; document.activeElement?.blur?.(); setPlaying(!S.playing); }
    else if (e.key === 's' || e.key === 'S') splitSel();
    else if (e.key === 'Delete' || e.key === 'Backspace') deleteSel();
    else if (e.key === 'ArrowLeft') seek(S.t - (e.shiftKey ? 1 : 1 / 30));
    else if (e.key === 'ArrowRight') seek(S.t + (e.shiftKey ? 1 : 1 / 30));
  });
}

(async function main() {
  wire(); fitStage();
  await loadMedia();
  await loadProjects();
  fitStage();
  requestAnimationFrame(tick);
})();

/* ------------------------------------------------------------ undo */

S.undo = [];
function pushUndo() {
  S.undo.push(JSON.stringify(S.project));
  if (S.undo.length > 40) S.undo.shift();
  $('undoBtn').disabled = false;
}
function undo() {
  if (S.proposal) discardProposal();
  const prev = S.undo.pop();
  if (!prev) return;
  S.project = JSON.parse(prev);
  $('undoBtn').disabled = !S.undo.length;
  S.sel = null; renderPresets(); renderControls(); changed(); syncMedia();
}

/* ------------------------------------------------------------ chat editing agent */

S.chat = []; S.proposal = null;

function chatAdd(role, html, cls = '') {
  const d = document.createElement('div');
  d.className = `msg ${role} ${cls}`; d.innerHTML = html;
  $('agentLog').appendChild(d); $('agentLog').scrollTop = 1e9;
  return d;
}

function normaliseStyle(p) {             // the agent can switch preset by name; expand it here
  if (p.style && p.style._preset && PRESETS[p.style.preset]) {
    const { _preset, preset, ...over } = p.style;
    p.style = Object.assign({ preset }, PRESETS[preset], over);
  }
  p.style = Object.assign({}, PRESETS.hormozi, p.style || {});
  return p;
}

async function sendToAgent(e) {
  e.preventDefault();
  const text = $('agentIn').value.trim();
  if (!text) return;
  if (S.proposal) discardProposal();
  $('agentIn').value = ''; $('agentSend').disabled = true;
  chatAdd('you', esc(text));
  const wait = chatAdd('bot', '<span class="muted">thinking…</span>');
  try {
    const r = await api('api/agent', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project: S.project, message: text, history: S.chat, fonts: FONTS, presets: Object.keys(PRESETS) }) });
    if (r.made && r.made.length) await loadMedia();
    S.chat.push({ role: 'owner', text }, { role: 'agent', text: r.reply });
    let html = esc(r.reply || 'Done.');
    if (r.log && r.log.length) html += '<ul>' + r.log.map(l => `<li>${esc(l)}</li>`).join('') + '</ul>';
    for (const f of r.files || []) html += `<div><a href="exports/${encodeURIComponent(f)}" target="_blank"><img src="exports/${encodeURIComponent(f)}" alt="Thumbnail" style="width:220px;border-radius:6px;display:block;margin-top:6px"></a><a href="exports/${encodeURIComponent(f)}" download>Download</a></div>`;
    if (r.changed) {
      html += `<div class="acts"><button class="primary" data-apply="1">Apply</button><button class="ghost" data-discard="1">Discard</button>
               <span class="muted small">previewing the change ↑</span></div>`;
      S.proposal = { before: JSON.stringify(S.project), node: wait };
      S.project = normaliseStyle(r.project);
      $('stage').classList.add('proposal');
      S.capCache = null; fitStage(); renderPresets(); renderControls(); renderTimeline(); syncMedia(); drawFrame();
    }
    wait.innerHTML = html;
  } catch (err) {
    wait.classList.add('err'); wait.textContent = 'Agent error: ' + err.message;
  }
  $('agentSend').disabled = false; $('agentIn').focus();
}

function applyProposal() {
  if (!S.proposal) return;
  S.undo.push(S.proposal.before); $('undoBtn').disabled = false;
  S.proposal.node.querySelector('.acts').innerHTML = '<span class="muted small">applied ✓</span>';
  S.proposal = null; $('stage').classList.remove('proposal');
  changed();
}

function discardProposal() {
  if (!S.proposal) return;
  S.project = JSON.parse(S.proposal.before);
  const acts = S.proposal.node.querySelector('.acts');
  if (acts) acts.innerHTML = '<span class="muted small">discarded</span>';
  S.proposal = null; $('stage').classList.remove('proposal');
  S.capCache = null; fitStage(); renderPresets(); renderControls(); renderTimeline(); renderInspector(); syncMedia(); drawFrame();
}

function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }

$('agentForm').addEventListener('submit', sendToAgent);
$('agentLog').addEventListener('click', e => {
  if (e.target.closest('[data-apply]')) applyProposal();
  if (e.target.closest('[data-discard]')) discardProposal();
  const f = e.target.closest('[data-fresh]'); if (f) freshVideo(f.dataset.fresh);
});
$('undoBtn').onclick = undo;
$('ideas').onclick = e => { const b = e.target.closest('[data-idea]'); if (b) { $('agentIn').value = b.dataset.idea; $('agentIn').focus(); } };
$('modeBtn').onclick = () => { const on = document.body.classList.toggle('simple'); $('modeBtn').textContent = on ? 'Show timeline' : 'Hide timeline'; fitStage(); renderTimeline(); };
if (!location.pathname.startsWith('/editor')) $('back').hidden = true;      // opened on its own, without Kit Studio
window.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'z' && !e.target.matches('input,textarea')) { e.preventDefault(); undo(); }
});
