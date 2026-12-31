// Kit Studio. The page polls for progress, so every redraw is guarded: a part of the page is only rebuilt when its
// own data changed, and anything you are typing is kept.
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const S = { langs: {}, id: null, tab: 'plan', vid: null, lang: 'en', kit: null, video: null, target: null, off: new Set(), on: new Set(), drafts: {}, drawn: {}, form: {}, readIn: 'en', timer: null, seq: 0 };

async function api(path, body, method) {
  const form = body instanceof FormData;
  let r;
  try {
    r = await fetch('/api/' + path, body === undefined && !method ? {} : { method: method || 'POST', headers: form || body === undefined ? {} : { 'Content-Type': 'application/json' }, body: form ? body : body && JSON.stringify(body) });
  } catch (e) { throw new Error('Kit Studio is not running. Start it with start.bat.'); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(typeof d.detail === 'string' ? d.detail : 'That did not work. Try again.'), { status: r.status });
  return d;
}
function toast(t) { $('toast').textContent = t; $('toast').classList.add('on'); clearTimeout(toast.t); toast.t = setTimeout(() => $('toast').classList.remove('on'), 4500); }
/* run an action from a button: no double clicks, errors are shown, then everything refreshes */
async function act(btn, fn) {
  if (btn.disabled) return; btn.disabled = true;
  try { await fn(); } catch (e) { toast(e.message); } finally { btn.disabled = false; await refresh(); }
}
/* rebuild a part of the page only when its data changed */
function put(id, data, html) {
  const key = JSON.stringify(data);
  if (S.drawn[id] === key) return false;
  S.drawn[id] = key; $(id).innerHTML = html(); return true;
}
const clock = s => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;
const chips = (list, picked) => list.map(([k, v]) => `<label><input type="checkbox" value="${k}"${picked.includes(k) ? ' checked' : ''}>${esc(v)}</label>`).join('');
const picked = id => [...$(id).querySelectorAll('input:checked')].map(i => i.value);

/* ---------------------------------------------------------------- where we are */
async function route() {
  const [id, tab, vid, lang] = location.hash.slice(1).split('/');
  const changed = id !== S.id;
  if (changed) Object.assign(S, { kit: null, video: null, target: null, off: new Set(), on: new Set(), drawn: {}, readIn: 'en', lang: 'en', vid: null });
  const styles = id === 'styles';
  S.id = id && id !== 'new' && !styles ? id : null; S.tab = ['videos', 'settings', 'sell'].includes(tab) ? tab : 'plan';
  if (vid !== S.vid || (lang && lang !== S.lang)) { S.video = null; delete S.drawn.vview; }
  S.vid = vid || null; S.lang = lang || S.lang;
  $('new').hidden = !!S.id || styles; $('kit').hidden = !S.id; $('styles').hidden = !styles; $('navStyles').classList.toggle('on', styles);
  if (styles) { const f = $('styles').firstElementChild; if (!f.src) f.src = f.dataset.src; else f.contentWindow.starred?.(); document.title = 'Styles | Kit Studio'; } else if (!S.id) document.title = 'Kit Studio';
  if (changed) { $('kitTitle').textContent = ''; ['doc', 'log', 'vlist', 'vview', 'exports', 'setForm'].forEach(x => $(x).innerHTML = ''); $('approve').hidden = true; $('sayText').value = S.drafts['say-' + S.id] || ''; }
  for (const t of ['plan', 'videos', 'settings', 'sell']) $(t).hidden = t !== S.tab;
  document.querySelectorAll('[data-tab]').forEach(a => { a.href = `#${S.id}/${a.dataset.tab}`; a.classList.toggle('on', a.dataset.tab === S.tab); });
  $('tutorLink').href = `/tutor/${S.id}/`;
  await refresh();
}
async function refresh() {
  clearTimeout(S.timer);
  const seq = ++S.seq, id = S.id; let wait = 8000;
  try {
    const kits = await api('kits');
    if (seq !== S.seq) return;
    put('kits', [kits, id], () => kits.map(k => `<a href="#${k.id}"${k.id === id ? ' class="on"' : ''}>${esc(k.title)}</a>`).join(''));
    if (id) {
      const k = await api('kits/' + id);
      if (seq !== S.seq) return;                                     // you moved on while this was loading
      S.kit = k; kitHead(k);
      if (S.tab === 'plan') await plan(k); else if (S.tab === 'videos') await videos(k, seq); else if (S.tab === 'settings') projectSettings(k); else sell(k);
      if (k.busy || Object.values(k.videos).some(v => Object.values(v).some(s => ['queued', 'working'].includes(s.state)))) wait = 1800;
    }
    if ($('kitErr').dataset.net) { $('kitErr').textContent = ''; delete $('kitErr').dataset.net; }
  } catch (e) {
    if (seq !== S.seq) return;
    if (e.status === 404) { location.hash = 'new'; toast(e.message); return; }
    $('kitErr').textContent = e.message; $('kitErr').dataset.net = 1; wait = 4000;
  }
  if (seq === S.seq) S.timer = setTimeout(refresh, wait);
}
function kitHead(k) {
  $('kitTitle').textContent = k.curriculum ? k.curriculum.title : k.name;
  document.title = $('kitTitle').textContent + ' | Kit Studio';
  $('busy').hidden = !k.busy;
  if (k.busy) $('busy').lastElementChild.textContent = `${k.busy.what} (${clock(Math.max(0, Date.now() / 1000 - k.busy.since))})`;
  $('kitErr').textContent = k.error || '';
}

/* ---------------------------------------------------------------- new project */
const fileList = () => { const f = [...$('files').files]; $('dropText').textContent = f.length ? f.map(x => x.name).join(', ') : 'Drop a PDF, Word or HTML file here, or choose one'; $('dropList').textContent = f.length ? 'Choose again to replace' : ''; };
$('files').onchange = fileList;
for (const ev of ['dragenter', 'dragover']) $('drop').addEventListener(ev, e => { e.preventDefault(); $('drop').classList.add('over'); });
for (const ev of ['dragleave', 'drop']) $('drop').addEventListener(ev, e => { e.preventDefault(); $('drop').classList.remove('over'); });
$('drop').addEventListener('drop', e => { if (e.dataTransfer.files.length) { $('files').files = e.dataTransfer.files; fileList(); } });
/* the form is drawn from the chosen kind's defaults; what you changed yourself is kept when you switch kind */
function drawNew(from) {
  const kind = $('newForm').elements.kind.value, s = { ...O.all.defaults, depth: 'standard', ...O.all.kinds[kind], ...S.form, ...from, kind };
  $('amount').innerHTML = AMOUNT[kind](s); const at = $('newLook').querySelector('.looks2')?.scrollTop || 0; $('newLook').innerHTML = looks(s); sift($('newLook')); $('newLook').querySelector('.looks2').scrollTop = at;
  const open = [...$('newMore').querySelectorAll('details')].map(d => d.open);
  $('newMore').innerHTML = ['content', 'voice', 'captions', 'sound', 'brand'].map((g, i) => group(g, s, open[i])).join('');
  $('total').textContent = total(s);
}
const newSettings = () => ({ ...readSettings($('newForm')), kind: $('newForm').elements.kind.value, languages: picked('newLangs') });
function drawPresets(on = '') { $('preset').innerHTML = '<option value="">Start fresh</option>' + Object.keys(O.all.presets).map(n => `<option${n === on ? ' selected' : ''}>${esc(n)}</option>`).join(''); $('dropPreset').hidden = !on; }
$('newForm').addEventListener('input', e => {
  const k = e.target.dataset.set; if (k) S.form[k] = readSettings($('newForm'))[k];
  if (k) $('total').textContent = total({ ...O.all.defaults, ...newSettings() });
});
$('newForm').addEventListener('change', e => { if (e.target.dataset.set) S.form[e.target.dataset.set] = readSettings($('newForm'))[e.target.dataset.set]; });
$('kind').addEventListener('change', () => { for (const k of ['count', 'seconds', 'each', 'modules', 'per_module', 'promos']) delete S.form[k]; drawNew(); });
$('preset').onchange = () => {
  const p = O.all.presets[$('preset').value]; $('dropPreset').hidden = !p; S.form = {};
  if (!p) return drawNew();
  $('newForm').elements.kind.value = p.kind; S.form = { ...p }; $('newLangs').innerHTML = chips(Object.entries(S.langs), p.languages); drawNew();
};
$('savePreset').onclick = async () => {
  const name = $('presetName').value.trim(); if (!name) return $('presetName').focus();
  try { const r = await api('presets', { name, settings: newSettings() }); O.all.presets = (await api('options')).presets; $('presetName').value = ''; drawPresets(r.name); toast(`Saved “${r.name}”.`); } catch (e) { toast(e.message); }
};
$('dropPreset').onclick = async () => { const n = $('preset').value; try { await api('presets/' + encodeURIComponent(n), undefined, 'DELETE'); delete O.all.presets[n]; drawPresets(); toast(`Deleted “${n}”.`); } catch (e) { toast(e.message); } };
/* called by the style library */
window.kitOptions = () => O.all;
window.useLook = async set => {
  Object.assign(S.form, set); drawNew(); location.hash = 'new'; await new Promise(r => setTimeout(r, 60));
  if (set.theme) { showChosen($('newLook')); window.scrollTo(0, 0); toast(`Style chosen: ${O.all.looks[set.theme].name}`); } else { $('newMore').querySelector('.caps').closest('details').open = true; toast('Captions chosen for your next video.'); }
};
window.kitFavorite = setFavorite;
$('newForm').onsubmit = async e => {
  e.preventDefault(); if ($('newGo').disabled) return;
  const f = new FormData();
  [...$('files').files].forEach(x => f.append('files', x));
  f.append('topic', $('topic').value); f.append('text', $('paste').value); f.append('first', $('first').value); f.append('last', $('last').value);
  f.append('settings', JSON.stringify(newSettings()));
  $('newGo').disabled = true; $('newErr').textContent = '';
  try { const r = await api('kits', f); $('newForm').reset(); S.form = {}; $('preset').value = ''; $('dropPreset').hidden = true; fileList(); drawNew(); location.hash = r.id; }
  catch (err) { $('newErr').textContent = err.message; } finally { $('newGo').disabled = false; }
};

/* ---------------------------------------------------------------- the plan */
const allVideos = c => c ? [...c.long, ...c.short] : [];
async function plan(k) {
  const c = k.curriculum, prev = k.previous;
  put('log', k.log, () => k.log.map(m => `<p class="${m.who === 'you' ? 'you' : 'studio'}">${m.target ? `<small>About ${esc((allVideos(c).find(v => v.id === m.target) || { title: 'a video' }).title)}</small>` : ''}${esc(m.text)}</p>`).join('')) && ($('log').scrollTop = 1e9);
  $('sayGo').disabled = !!k.busy || !c; $('undo').disabled = !!k.busy || !prev;
  if (!c) {
    put('doc', ['none', k.busy, k.error], () => k.busy ? `<p class="sum">Reading ${esc(k.sources.join(', '))}.</p><p class="left">The plan appears here, usually within a minute.</p>` : '<button class="go" data-do="replan">Try again</button>');
    $('approve').hidden = true; return;
  }
  let show = c;
  if (S.readIn !== 'en') {
    const key = S.readIn + JSON.stringify(c);
    if (!S.trans || S.trans.key !== key) {
      const want = S.readIn; $('legend').textContent = `Translating to ${S.langs[want]}…`;
      try { const d = await api(`kits/${k.id}/plan/${want}`); if (S.readIn !== want || S.id !== k.id) return; S.trans = { key, d }; }
      catch (e) { S.readIn = $('readIn').value = 'en'; toast(e.message); return plan(k); }
    }
    show = S.trans.d;
  }
  // highlighter: text that wasn't there before your last change
  const old = new Map(allVideos(prev).map(v => [v.id, new Set([v.title, v.hook, v.pages, v.minutes, v.seconds, ...v.covers.map(x => x.text), ...v.visuals].map(String))]));
  let marks = false, reds = false;
  const same = S.readIn === 'en' && prev;
  const hl = (v, t, raw = t) => { if (same && !(old.get(v.id) || new Set()).has(String(raw))) { marks = true; return `<mark>${esc(t)}</mark>`; } return esc(t); };
  const done = Object.fromEntries(allVideos((k.approved || {}).curriculum).map(v => [v.id, JSON.stringify(v)]));
  const made = v => done[v.id] === JSON.stringify(allVideos(c).find(x => x.id === v.id));
  const ticked = v => S.on.has(v.id) || (!S.off.has(v.id) && !made(v));
  const card = (v, form) => `<div class="vid"><input type="checkbox" data-pick="${v.id}" aria-label="Make ${esc(v.title)}"${ticked(v) ? ' checked' : ''}>
    <div><h3>${hl(v, v.title)}</h3><p class="meta"><label class="len"><input type="number" data-len="${v.id}" value="${form === 'long' ? v.minutes : v.seconds}" min="${form === 'long' ? 1 : 15}" max="${form === 'long' ? 20 : 180}" step="${form === 'long' ? .5 : 5}" aria-label="Length of ${esc(v.title)}"${k.busy ? ' disabled' : ''}> ${form === 'long' ? 'min' : 'seconds'}</label>${v.pages ? `, from ${esc(k.unit)}${/\D/.test(v.pages) ? 's' : ''} ${hl(v, v.pages)}` : ''}${made(v) ? ', approved' : ''}</p>
    ${v.hook ? `<p class="hook">“${hl(v, v.hook)}”</p>` : ''}<ul>${v.covers.map(x => { if (x.outside) reds = true; return `<li${x.outside ? ' class="outside" title="Not in your material"' : ''}>${hl(v, x.text)}</li>`; }).join('')}</ul>
    <div class="draws">On screen<ul>${v.visuals.map(x => `<li>${hl(v, x.replace(/\s*-+>\s*/g, ' → '), x)}</li>`).join('')}</ul></div><button class="quiet" data-about="${v.id}">Change this video</button></div></div>`;
  if ($('doc').contains(document.activeElement) && document.activeElement.dataset.len) return;
  put('doc', [show, prev, done, S.readIn, !!k.busy], () => `<p class="sum">${esc(show.summary)}</p>` +
    (show.long.length ? `<h2>${show.long.length} ${show.long.length > 1 ? 'lessons' : 'lesson'}, about ${Math.round(show.long.reduce((a, v) => a + v.minutes, 0))} minutes</h2>${show.long.map((v, i) => (v.module && v.module !== (show.long[i - 1] || {}).module ? `<h3 class="module">${esc(v.module)}</h3>` : '') + card(v, 'long')).join('')}` : '') +
    (show.short.length ? `<h2>${show.short.length} ${show.short.length > 1 ? 'shorts' : 'short'}</h2>${show.short.map(v => card(v, 'short')).join('')}` : '') +
    (show.left_out.length ? `<div class="left"><b>Left out</b><ul>${show.left_out.map(x => `<li>${esc(x.what)}${x.pages ? ` (${esc(k.unit)}${/\D/.test(x.pages) ? 's' : ''} ${esc(x.pages)})` : ''}: ${esc(x.why)}</li>`).join('')}</ul></div>` : '')) &&
    ($('legend').innerHTML = (marks ? '<mark>Changed by your last feedback</mark> ' : '') + (reds ? '<span class="outside">Not in your material, so check it</span>' : ''));
  put('langs', [k.settings.languages, k.id], () => chips(Object.entries(S.langs), k.settings.languages));
  $('approve').hidden = false; approveLabel();
}
function approveLabel() {
  const n = $('doc').querySelectorAll('[data-pick]:checked').length * picked('langs').length;
  $('approveGo').textContent = n ? `Approve and make ${n} video${n > 1 ? 's' : ''}` : 'Choose a video and a language';
  $('approveGo').disabled = !n || !!(S.kit && S.kit.busy);
}
$('doc').addEventListener('change', async e => {
  if (e.target.dataset.len) { const i = e.target; try { await api(`kits/${S.id}/length`, { id: i.dataset.len, value: i.value }); } catch (x) { toast(x.message); } i.blur(); delete S.drawn.doc; return refresh(); }
  const id = e.target.dataset.pick; if (!id) return; S.on.delete(id); S.off.delete(id); (e.target.checked ? S.on : S.off).add(id); approveLabel(); });
$('langs').addEventListener('change', approveLabel);
$('doc').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.do === 'replan') return act(b, () => api(`kits/${S.id}/plan`, {}));
  if (b.dataset.about) { S.target = b.dataset.about; target(); $('sayText').focus(); }
});
function target() {
  const v = allVideos(S.kit && S.kit.curriculum).find(x => x.id === S.target);
  $('target').hidden = !v; if (v) $('target').firstElementChild.textContent = `About “${v.title}”`; else S.target = null;
}
$('untarget').onclick = () => { S.target = null; target(); };
$('sayText').oninput = () => { S.drafts['say-' + S.id] = $('sayText').value; };
$('say').onsubmit = e => {
  e.preventDefault(); const text = $('sayText').value.trim(), id = S.id; if (!text) return $('sayText').focus();
  act($('sayGo'), async () => {
    await api(`kits/${id}/feedback`, { text, target: S.target });
    if (S.id === id) { $('sayText').value = ''; S.target = null; target(); } S.drafts['say-' + id] = '';
  });
};
$('sayText').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('say').requestSubmit(); } };
$('undo').onclick = () => act($('undo'), () => api(`kits/${S.id}/undo`, {}));
$('readIn').onchange = () => { S.readIn = $('readIn').value; refresh(); };
$('approve').onsubmit = e => {
  e.preventDefault();
  act($('approveGo'), async () => {
    const ids = [...$('doc').querySelectorAll('[data-pick]:checked')].map(i => i.dataset.pick), langs = picked('langs');
    const r = await api(`kits/${S.id}/approve`, { videos: ids, languages: langs, check_script: $('checkScript').checked });
    S.on.clear(); S.off.clear(); if (!r.started) toast('Those videos are already made from this plan.');
    location.hash = `${S.id}/videos/${ids[0]}/${langs[0]}`;
  });
};

/* ---------------------------------------------------------------- videos */
const STATE = s => !s || s.state === 'none' ? 'Not started' : s.stale && s.state === 'done' ? 'Changed, make it again' : { queued: 'Waiting its turn', working: `${s.step}`, check: 'Read the script', done: `Ready, ${clock(s.seconds || 0)}`, stopped: 'Stopped', error: s.quota ? 'Paused until the quota resets' : 'Needs attention' }[s.state];
async function videos(k, seq) {
  const c = (k.approved || {}).curriculum, list = allVideos(c);
  if (!list.length) { put('vlist', 0, () => ''); put('vview', 'none', () => '<p class="lead">No videos yet. Approve the plan and they are made here.</p>'); return; }
  if (!list.some(v => v.id === S.vid)) S.vid = list[0].id;
  const st = k.videos[S.vid] || {};
  if (!st[S.lang]) S.lang = Object.keys(st)[0] || 'en';
  const row = v => Object.entries(k.videos[v.id] || { en: null }).map(([l, s]) => `<a href="#${k.id}/videos/${v.id}/${l}"${v.id === S.vid && l === S.lang ? ' class="on"' : ''}><b>${esc(v.title)}</b><span${s && s.state === 'error' ? ' class="bad"' : ''}>${S.langs[l]}: ${esc(STATE(s))}</span></a>`).join('');
  put('vlist', [list.map(v => [v.id, v.title]), k.videos, S.vid, S.lang].map(x => JSON.parse(JSON.stringify(x, (q, w) => q === 'at' ? undefined : w))), () =>
    (Object.values(k.videos).some(v => Object.values(v).some(s => ['stopped', 'error'].includes(s.state) || (s.state === 'done' && s.stale))) ? '<button class="plain" data-all>Make everything that is waiting</button>' : '') +
    (c.long.length ? `<h2>${k.settings.kind === 'youtube' ? 'Videos' : 'Lessons'}</h2>` + c.long.map(row).join('') : '') + (c.short.length ? '<h2>Reels and shorts</h2>' + c.short.map(row).join('') : ''));
  const vid = S.vid, lang = S.lang, d = await api(`kits/${k.id}/videos/${vid}/${lang}`);
  if (seq !== S.seq || vid !== S.vid || lang !== S.lang) return;
  S.video = d;
  const s = d.status, v = list.find(x => x.id === vid), tall = c.short.some(x => x.id === vid), base = `/media/${k.id}/${vid}/${lang}/`;
  const live = ['queued', 'working'].includes(s.state), ver = s.made || 0;
  const bar = $('vbar');                                            // progress moves without rebuilding the page
  if (bar) { bar.style.width = (s.pct || 0) + '%'; $('vstep').textContent = s.step; }
  const typing = $('vview').contains(document.activeElement) && document.activeElement.matches('textarea,input');
  const data = [vid, lang, s.state, s.stale, ver, s.error, d.scenes, d.slides, !!k.busy, Object.keys(st), d.log, d.undo, d.post, k.files, (k.thumbs || {})[vid]];
  if (typing && S.drawn.vview && JSON.parse(S.drawn.vview)[0] === vid && JSON.parse(S.drawn.vview)[1] === lang) return;   // never pull the page from under your cursor
  const at = $('vview').querySelector('video'), keep = at && at.dataset.v === `${vid}${lang}${ver}` ? [at.currentTime, !at.paused] : null;
  const drew = put('vview', data, () => {
    const b = (a, t, cls = 'go') => `<button class="${cls}" data-act="${a}">${t}</button>`;
    const box = s.state === 'done' && !s.stale ? '' : `<div class="state">${
      live ? `<b id="vstep">${esc(s.step)}</b><div class="bar"><i id="vbar" style="width:${s.pct || 0}%"></i></div>${b('stop', 'Stop', 'quiet')}`
      : s.state === 'check' ? `<b>Read the script below and correct any line. Then make the video.</b>${b('confirm', 'The script is right, make the video')}`
      : s.state === 'error' ? `<p class="err">${esc(s.error)}</p>${b('make', 'Resume')}`
      : s.state === 'stopped' ? `<b>${esc(s.step)}</b>${b('make', 'Resume')}`
      : s.state === 'done' ? `<b>Something changed, so this video is out of date.</b>${b('make', 'Make it again')}` : b('make', 'Make this video')}</div>`;
    const others = Object.entries(S.langs).filter(([l]) => !st[l]);
    const notes = [...d.outside.map(x => `<li>Scene ${x.scene + 1}: ${esc(x.claim)}</li>`)], fixed = d.fixed.map(x => `<li>Scene ${x.scene + 1}: ${esc(x.why)}</li>`),
          pics = Object.entries(d.corrected).flatMap(([i, p]) => p.map(t => `<li>Scene ${+i + 1} diagram: ${esc(t.replace('TECHNICAL ERROR: ', ''))}</li>`)), left = d.scenes.flatMap((x, i) => x.problems.length ? [`<li>Scene ${i + 1}: ${x.problems.some(p => p.startsWith('TECHNICAL ERROR')) ? esc(x.problems.find(p => p.startsWith('TECHNICAL ERROR')).slice(17)) : 'the diagram may be missing something. Look at it, and use “Redo scene” if so.'}</li>`] : []);
    return `<div class="vhead"><h2>${esc(v.title)}</h2>${s.made ? `<a href="${base}video.mp4?v=${ver}" download="${esc(v.title)} (${S.langs[lang]}).mp4">Download</a>` : ''}
      ${others.length && d.scenes.length ? `<select id="alsoIn" aria-label="Make it in another language"><option value="">Make it in another language</option>${others.map(([l, n]) => `<option value="${l}">${n}</option>`).join('')}</select>` : ''}</div>${box}
      ${s.made ? `<video controls preload="metadata" data-v="${vid}${lang}${ver}" class="${tall ? 'tall' : ''}" src="${base}video.mp4?v=${ver}"><track kind="subtitles" src="${base}subtitles.vtt?v=${ver}" srclang="${lang}" label="${S.langs[lang]}"></video>` : ''}
      ${d.scenes.length ? promptBox(k, d, live) : ''}
      ${s.made ? extras(k, d, vid, v, tall) : ''}
      ${notes.length + left.length ? `<details class="checks" open><summary>Check these yourself before you post it</summary><ul>${notes.join('')}${left.join('')}</ul></details>` : ''}
      ${fixed.length + pics.length ? `<details class="checks"><summary>${fixed.length + pics.length} mistake${fixed.length + pics.length > 1 ? 's' : ''} found and corrected</summary><ul>${fixed.join('')}${pics.join('')}</ul></details>` : ''}
      ${d.scenes.length ? `<details class="script" id="script"${S.script || s.state === 'check' ? ' open' : ''}><summary>Script, scene by scene</summary>${live || s.state === 'none' ? '' : '<button class="quiet" data-rewrite>Write a new script from the plan</button>'}` : ''}${d.scenes.map((x, i) => `<div class="scene${tall ? ' tall' : ''}"><div>${i < d.slides ? `<img data-seek="${i}" src="${base}${String(i).padStart(2, '0')}.jpg?v=${ver}" alt="Scene ${i + 1}: play from here">` : ''}</div>
        <div><h3>${esc(x.title)}</h3>${x.beats.map((q, j) => `<div class="line"><textarea rows="1" data-line="${i},${j}" aria-label="Scene ${i + 1}, line ${j + 1}"${live ? ' readonly' : ''}>${esc(q.say)}</textarea>${lang !== 'en' && q.en !== q.say ? `<small>${esc(q.en)}</small>` : ''}</div>`).join('')}
        ${live || s.state === 'none' ? '' : `<form class="fix" data-scene="${i}"><input placeholder="What should change in this scene?" aria-label="What should change in scene ${i + 1}?"><button class="quiet"${k.busy ? ' disabled' : ''}>Redo scene</button></form>`}</div></div>`).join('')}${d.scenes.length ? '</details>' : ''}`;
  });
  if (drew) {
    $('vview').querySelectorAll('.fix').forEach(f => { f.firstElementChild.value = S.drafts[`${k.id}${vid}${f.dataset.scene}`] || ''; });
    $('vview').querySelectorAll('.line textarea').forEach(grow);
    const p = $('ask'); if (p) { p.value = S.drafts[`ask${k.id}${vid}`] || ''; $('chat').scrollTop = 1e9; }
    const sc = $('script'); if (sc) sc.ontoggle = () => { S.script = sc.open; if (sc.open) sc.querySelectorAll('.line textarea').forEach(grow); };
    const n = $('vview').querySelector('video'); if (keep && n) { n.currentTime = keep[0]; if (keep[1]) n.play().catch(() => {}); }
  }
}
function grow(t) { t.style.height = 'auto'; t.style.height = t.scrollHeight + 2 + 'px'; }
const here = () => `kits/${S.id}/videos/${S.vid}/${S.lang}/`;
$('vview').addEventListener('click', e => {
  const b = e.target.closest('[data-act]'), im = e.target.closest('[data-seek]');
  if (b) return act(b, async () => { await saving; await api(here() + b.dataset.act, {}); });
  const idea = e.target.closest('[data-idea]'), un = e.target.closest('[data-unprompt]'), wr = e.target.closest('[data-rewrite]'), po = e.target.closest('[data-post]'), co = e.target.closest('[data-copy]');
  if (idea) { $('ask').value = idea.dataset.idea; $('ask').dispatchEvent(new Event('input', { bubbles: true })); return $('ask').focus(); }
  if (un) return act(un, () => api(here() + 'unprompt', {}));
  if (po) return act(po, () => api(here() + 'post', {}));
  if (co) return navigator.clipboard.writeText($(co.dataset.copy).innerText).then(() => toast('Copied.'), () => toast('Select the text and copy it by hand.'));
  if (wr) { if (!wr.dataset.sure) { wr.dataset.sure = 1; wr.textContent = 'Click again: your edits to this script will be replaced'; setTimeout(() => { delete wr.dataset.sure; wr.textContent = 'Write a new script from the plan'; }, 4000); return; } return act(wr, () => api(here() + 'rewrite', {})); }
  const v = $('vview').querySelector('video');
  if (im && v && S.video.timeline) { v.currentTime = S.video.timeline.scenes[im.dataset.seek].start + .05; v.play(); v.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
});
$('vview').addEventListener('input', e => {
  if (e.target.matches('.line textarea')) grow(e.target);
  if (e.target.id === 'ask') S.drafts[`ask${S.id}${S.vid}`] = e.target.value;
  const f = e.target.closest('.fix'); if (f) S.drafts[`${S.id}${S.vid}${f.dataset.scene}`] = e.target.value;
});
/* a corrected line is saved when you leave it; buttons wait for that save */
let saving = Promise.resolve();
$('vview').addEventListener('change', e => {
  if (e.target.id === 'alsoIn' && e.target.value) { const l = e.target.value; return act(e.target, async () => { await api(`kits/${S.id}/videos/${S.vid}/${l}/make`, {}); location.hash = `${S.id}/videos/${S.vid}/${l}`; }); }
  if (e.target.id === 'attach' && e.target.files[0]) { const i = e.target, f = new FormData(); f.append('file', i.files[0]);
    return act(i, async () => { const r = await api(`kits/${S.id}/files`, f), a = $('ask'), pic = /\.(png|jpe?g|webp)$/i.test(r.name); i.value = '';
      a.value = (a.value ? a.value + ' ' : '') + (pic ? `Use ${r.name} on the thumbnail` : `Use ${r.name} as the music`); a.dispatchEvent(new Event('input', { bubbles: true })); a.focus(); }); }
  if (!e.target.dataset.line) return;
  const [scene, beat] = e.target.dataset.line.split(',').map(Number), say = e.target.value, url = here() + 'words', box = e.target;
  saving = saving.then(() => api(url, { scene, beat, say })).then(() => { toast('Saved.'); }).catch(err => { toast(err.message); box.focus(); }).then(() => { if (!$('vview').contains(document.activeElement) || !document.activeElement.matches('textarea,input')) refresh(); });
});
$('vview').addEventListener('submit', e => {
  e.preventDefault();
  if (e.target.id === 'askForm') {
    const said = $('ask').value.trim(), key2 = `ask${S.id}${S.vid}`; if (!said) return $('ask').focus();
    return act($('askGo'), async () => { await saving; await api(here() + 'prompt', { text: said }); S.drafts[key2] = ''; $('ask').value = ''; $('ask').blur(); });
  }
  const f = e.target, text = f.firstElementChild.value.trim(), scene = Number(f.dataset.scene), key = `${S.id}${S.vid}${scene}`;
  if (!text) return f.firstElementChild.focus();
  act(f.lastElementChild, async () => { await saving; await api(here() + 'scene', { scene, text }); S.drafts[key] = ''; f.firstElementChild.value = ''; f.firstElementChild.blur(); toast('Changing that scene. The video is made again afterwards.'); });
});

$('vview').addEventListener('keydown', e => { if (e.target.id === 'ask' && e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('askForm').requestSubmit(); } });
$('vlist').addEventListener('click', e => { const b = e.target.closest('[data-all]'); if (b) act(b, async () => { const r = await api(`kits/${S.id}/resume`, {}); toast(`${r.started} started.`); }); });

/* editing by prompt */
const IDEAS = [['Change the look', 'Use the Blueprint look'], ['Another voice', 'Use a man\u2019s voice, a little faster'], ['Captions', 'Use bold yellow captions'], ['Music', 'Add calm music, quiet'],
  ['Sound effects', 'Add sound effects like a busy reel'], ['Thumbnail', 'Make a thumbnail with 3 big words'], ['Shorter', 'Cut the least useful scene'], ['New video', 'Make another reel about the most common mistake']];
function promptBox(k, d, live) {
  const off = live || k.busy;
  return `<div class="edit"><div id="chat" aria-live="polite">${d.log.map(m => `<p class="${m.who === 'you' ? 'you' : 'studio'}">${esc(m.text)}</p>`).join('')}</div>
    <form id="askForm"><textarea id="ask" rows="2" placeholder="Say what to change: the look, voice, words, captions, music, sound effects, thumbnail\u2026" aria-label="What should change?"></textarea>
    <div><button class="go small" id="askGo"${off ? ' disabled' : ''}>Change the video</button><label class="plain file">Attach music or a picture<input type="file" id="attach" accept=".png,.jpg,.jpeg,.webp,.mp3,.wav,.m4a,.aac,.ogg,.flac"></label>
      <button type="button" class="quiet" data-unprompt${off || !d.undo ? ' disabled' : ''}>Undo last change</button></div></form>
    <div class="ideas">${IDEAS.map(([n, t]) => `<button type="button" data-idea="${esc(t)}">${n}</button>`).join('')}</div></div>`;
}
function extras(k, d, vid, v, tall) {
  const at = (k.thumbs || {})[vid], p = d.post, u = `/thumb/${k.id}/${vid}?v=${at}`;
  return `<div class="extras">${at ? `<figure${tall ? ' class="tall"' : ''}><img src="${u}" alt="Thumbnail"><figcaption>${tall ? 'Cover' : 'Thumbnail'} <a href="${u}" download="${esc(v.title)} thumbnail.jpg">Download</a></figcaption></figure>` : ''}
    <details class="posting"${p ? ' open' : ''}><summary>Title, description and tags</summary>${p ? `<div id="ptitles">${p.titles.map(t => `<p>${esc(t)}</p>`).join('')}</div><button class="quiet" data-copy="ptitles">Copy titles</button>
      <div id="pdesc">${esc(p.description)}${p.chapters ? '\n\n' + esc(p.chapters) : ''}\n\n${esc(p.hashtags.join(' '))}</div><button class="quiet" data-copy="pdesc">Copy description</button>
      <div id="ptags">${esc(p.tags.join(', '))}</div><button class="quiet" data-copy="ptags">Copy tags</button>${p.made !== d.status.made ? '<p class="err">The video changed after this was written.</p>' : ''}` : ''}
      <button class="plain" data-post${k.busy ? ' disabled' : ''}>${p ? 'Write it again' : 'Write them for me'}</button></details></div>`;
}

/* ---------------------------------------------------------------- settings for the whole project */
function projectSettings(k) {
  if ($('setForm').contains(document.activeElement) && S.drawn.setForm) return;
  const s = { ...O.all.defaults, ...k.settings };
  put('setForm', [k.id, k.settings], () => `<p class="lead">For every video in this project. To change one video only, ask for it under that video.</p>
    <fieldset><legend>Style</legend>${looks(s)}</fieldset>${['voice', 'captions', 'sound', 'brand'].map(g => group(g, s, true)).join('')}
    ${k.settings.kind ? group('content', s, false).replace('Content<', 'Content, for scripts not written yet<') : ''}
    <label class="tick"><input type="checkbox" id="remake" checked> Make the finished videos again with these settings</label><button class="go">Save settings</button>`) && (sift($('setForm')), showChosen($('setForm')));
}
$('setForm').onsubmit = e => {
  e.preventDefault();
  act(e.submitter, async () => {
    const again = $('remake').checked, r = await api(`kits/${S.id}/settings`, { ...readSettings($('setForm')), remake: again }); delete S.drawn.setForm; document.activeElement.blur();
    toast(r.changed && r.videos ? (again ? 'Saved. The videos are being made again.' : 'Saved. The finished videos are marked as out of date.') : 'Saved.');
  });
};

/* ---------------------------------------------------------------- download everything */
function sell(k) {
  const ready = Object.keys(S.langs).filter(l => Object.values(k.videos).some(v => v[l] && v[l].state === 'done'));
  put('sellLang', ready, () => ready.map(l => `<option value="${l}">${S.langs[l]}</option>`).join('') || '<option value="">No finished videos yet</option>');
  $('sellGo').disabled = !ready.length || !!k.busy;
  put('exports', k.exports, () => k.exports.length ? '<h2>Ready to send</h2>' + k.exports.map(x => `<a href="/api/kits/${k.id}/exports/${encodeURIComponent(x)}">${esc(x)}</a>`).join('') : '');
}
$('sellForm').onsubmit = e => {
  e.preventDefault();
  act($('sellGo'), async () => { const f = new FormData(); f.append('lang', $('sellLang').value); f.append('buyer', $('buyer').value); if ($('logo').files[0]) f.append('logo', $('logo').files[0]); await api(`kits/${S.id}/export`, f); });
};
$('deleteKit').onclick = () => {                                     // two clicks instead of a pop-up
  const b = $('deleteKit');
  if (!b.dataset.sure) { b.dataset.sure = 1; b.textContent = 'Click again to delete'; setTimeout(() => { delete b.dataset.sure; b.textContent = 'Delete project'; }, 4000); return; }
  act(b, async () => { await api('kits/' + S.id, undefined, 'DELETE'); location.hash = 'new'; toast('Deleted. Its files are in the data/deleted folder.'); });
};

/* ---------------------------------------------------------------- start */
(async () => {
  try { O.all = await api('options'); S.langs = O.all.languages; } catch (e) { $('newErr').textContent = e.message; return; }
  drawPresets(); drawNew();
  $('newLangs').innerHTML = chips(Object.entries(S.langs), ['en']);
  $('readIn').innerHTML = Object.entries(S.langs).map(([k, v]) => `<option value="${k}">${v}</option>`).join('');
  window.addEventListener('hashchange', route); route();
})();
