// The settings forms: one description of every setting, drawn wherever it's needed (new project, project settings).
const O = { all: null };
const opt = (list, v) => Object.entries(list).map(([k, n]) => `<option value="${esc(k)}"${String(k) === String(v) ? ' selected' : ''}>${esc(n)}</option>`).join('');
const num = (key, v, name, min, max, step = 1, unit = '', none = '') => `<label class="field">${name}<span class="unit"><input type="number" data-set="${key}" min="${min}" max="${max}" step="${step}" value="${v ?? ''}" placeholder="${none}">${unit}</span></label>`;
const pickOne = (key, v, name, list) => `<label class="field">${name}<select data-set="${key}">${opt(list, v)}</select></label>`;
const words = (key, v, name, hint, max) => `<label class="field">${name}<input data-set="${key}" value="${esc(v || '')}" placeholder="${esc(hint)}" maxlength="${max}"></label>`;
const tick = (key, v, name) => `<label class="tick"><input type="checkbox" data-set="${key}"${v ? ' checked' : ''}> ${name}</label>`;
const colour = (key, v, name, look) => `<label class="field">${name}<span class="unit"><input type="color" data-set="${key}" data-own="${v ? 1 : ''}" value="${v || O.all.looks[look][key]}"><button type="button" class="quiet" data-reset="${key}"${v ? '' : ' hidden'}>Use the look's own</button></span></label>`;

const GROUPS = {
  content: ['Content', s => `<div class="pair">${words('audience', s.audience, 'Who is it for?', 'Beginners', 200)}${pickOne('depth', s.depth, 'Depth', O.all.depths)}</div>
    <div class="pair">${pickOne('tone', s.tone, 'Teaching style', O.all.tones)}${pickOne('hook', s.hook, 'Open with', O.all.hooks)}</div>
    ${words('notes', s.notes, 'Examples to use, or anything else it should know', 'For example: use hospital examples', 2000)}
    ${words('cta', s.cta, 'What should viewers do at the end?', 'For example: follow for more', 200)}
    <div class="ticks">${tick('recap', s.recap, 'Recap at the end of long videos')}${tick('quiz', s.quiz, 'One quiz question in long videos')}</div>`],
  voice: ['Voice', s => `<div class="pair">${pickOne('voice', s.voice, 'Voice (English)', O.all.voices)}<label class="field">Speed <output>${s.speed}</output><input type="range" data-set="speed" min="0.75" max="1.3" step="0.01" value="${s.speed}"></label></div>
    <div class="pair">${pickOne('pause', s.pause, 'Pauses between sentences', { short: 'Short', normal: 'Normal', long: 'Long' })}<div class="field">Listen<button type="button" class="plain" data-hear>Play this voice</button></div></div>`],
  captions: ['Captions', s => `<div class="caps">${Object.entries(O.all.captions).map(([k, n]) => `<label><input type="radio" name="captions" data-set="captions" value="${k}"${k === s.captions ? ' checked' : ''}><i class="cs ${k}">${k === 'off' ? 'None' : 'Say <u>this</u>'}</i><span>${esc(n)}</span></label>`).join('')}</div>
    <div class="ticks">${tick('captions_wide', s.captions_wide, 'Also on widescreen videos')}</div>`],
  sound: ['Music and sound effects', s => `<div class="trio">${pickOne('music', s.music, 'Music', String(s.music).startsWith('file:') ? { ...O.all.music, [s.music]: s.music.slice(5) } : O.all.music)}
    ${pickOne('music_volume', s.music_volume, 'Music volume', { quiet: 'Quiet', normal: 'Normal', loud: 'Loud' })}${pickOne('fx', s.fx, 'Sound effects', O.all.fx)}</div>`],
  brand: ['Brand and file', s => `<div class="trio">${colour('accent', s.accent, 'Main colour', s.theme)}${colour('marker', s.marker, 'Highlight colour', s.theme)}${words('handle', s.handle, 'Name on the video', '@yourname', 40)}</div>
    <div class="pair">${pickOne('quality', s.quality, 'Size', { 720: '720p (fast draft)', 1080: '1080p', 2160: '4K (slow)' })}${pickOne('fps', s.fps, 'Frames a second', { 30: '30', 60: '60 (slow)' })}</div>`],
};
const looks = s => `<div class="looks2">${Object.entries(O.all.looks).map(([k, l]) => `<label title="${esc(l.name)}"><input type="radio" name="theme" data-set="theme" value="${k}"${k === s.theme ? ' checked' : ''}>
  <i style="background:${l.bg};border-color:${l.line}"><b style="background:${l.ink}"></b><u style="background:${l.marker}"></u><s style="background:${l.panel};border-color:${l.k.process}"></s><s style="background:${l.panel};border-color:${l.k.store}"></s></i><span>${esc(l.name)}</span></label>`).join('')}</div>`;
const group = (k, s, open) => `<details class="group"${open ? ' open' : ''}><summary>${GROUPS[k][0]}</summary><div class="in">${GROUPS[k][1](s)}</div></details>`;
const AMOUNT = {
  reel: s => `<div class="pair">${num('count', s.count, 'How many reels', 1, 30, 1, '', 'You decide')}${num('seconds', s.seconds, 'Length of each', 15, 180, 5, 'seconds')}</div>`,
  youtube: s => `<div class="pair">${num('count', s.count, 'How many videos', 1, 30, 1, '', 'You decide')}${num('each', s.each, 'Length of each', 1, 20, .5, 'minutes')}</div>`,
  course: s => `<div class="trio">${num('modules', s.modules, 'Modules', 1, 12)}${num('per_module', s.per_module, 'Lessons in each', 1, 15, 1, '', 'You decide')}${num('each', s.each, 'Length of each lesson', 1, 20, .5, 'minutes')}</div>
    <div class="pair">${num('promos', s.promos, 'Reels to promote it', 0, 20)}${num('seconds', s.seconds, 'Length of each reel', 15, 180, 5, 'seconds')}</div>`,
};
function readSettings(root) {
  const s = {};
  root.querySelectorAll('[data-set]').forEach(i => {
    const k = i.dataset.set;
    if (i.type === 'radio') { if (i.checked) s[k] = i.value; }
    else if (i.type === 'checkbox') s[k] = i.checked;
    else if (i.type === 'color') s[k] = i.dataset.own ? i.value : '';
    else if (i.type === 'number') s[k] = i.value === '' ? null : Number(i.value);
    else s[k] = i.value;
  });
  return s;
}
function total(s) {
  const len = sec => sec < 60 ? `${sec} seconds` : sec % 60 ? `${Math.floor(sec / 60)} min ${Math.round(sec % 60)} s` : `${sec / 60} min`;
  if (s.kind === 'reel') return s.count ? `${s.count} × ${s.seconds} s = ${len(s.count * s.seconds)} of video` : `As many as the material needs, ${s.seconds} s each`;
  if (s.kind === 'youtube') return s.count ? `${s.count} × ${s.each} min = ${len(s.count * s.each * 60)} of video` : `As many as the material needs, ${s.each} min each`;
  const promo = s.promos ? `, plus ${s.promos} reel${s.promos > 1 ? 's' : ''} of ${s.seconds} s` : '';
  return s.per_module ? `${s.modules * s.per_module} lessons × ${s.each} min = ${len(s.modules * s.per_module * s.each * 60)} of lessons${promo}` : `${s.modules} modules, as many lessons as the material needs, ${s.each} min each${promo}`;
}
/* things every settings form does: hear the voice, own colours, speed readout */
document.addEventListener('input', e => {
  if (e.target.matches('[type=range][data-set]')) e.target.parentElement.querySelector('output').textContent = e.target.value;
  if (e.target.matches('[type=color][data-set]')) { e.target.dataset.own = 1; e.target.nextElementSibling.hidden = false; }
});
document.addEventListener('change', e => {                 // colours that were never changed follow the look
  if (!e.target.matches('[data-set=theme]')) return;
  e.target.closest('form').querySelectorAll('[type=color][data-set]').forEach(i => { if (!i.dataset.own) i.value = O.all.looks[e.target.value][i.dataset.set]; });
});
let heard = null;
document.addEventListener('click', async e => {
  const r = e.target.closest('[data-reset]'), h = e.target.closest('[data-hear]');
  if (r) { const i = r.previousElementSibling; i.dataset.own = ''; r.hidden = true; const f = r.closest('form'); i.value = O.all.looks[(readSettings(f).theme) || 'light'][i.dataset.set]; i.dispatchEvent(new Event('change', { bubbles: true })); }
  if (h) {
    if (heard) { heard.pause(); heard = null; if (h.dataset.on) { delete h.dataset.on; h.textContent = 'Play this voice'; return; } }
    const s = readSettings(h.closest('form')), back = () => { delete h.dataset.on; h.textContent = 'Play this voice'; };
    h.dataset.on = 1; h.textContent = 'Getting it ready. Click to stop';
    heard = new Audio(`/api/voice?voice_id=${s.voice}&speed=${s.speed}`); heard.onplaying = () => { h.textContent = 'Playing. Click to stop'; }; heard.onended = back;
    heard.play().catch(() => { if (h.dataset.on) { back(); toast('That voice could not be played.'); } });
  }
});
