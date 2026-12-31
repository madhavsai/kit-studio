// Draws the video: load(data) lays every scene out once, frame(t) shows exact time t and returns a key that only
// changes when the picture does (so still moments cost one screenshot), still(i) shows a whole scene for the slides.
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const ease = t => (t = clamp(t), t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const OUT = 1.15;                                    // after the last words the camera pulls back to the whole picture
let D = null, SC = [], CAP = null, FIT = false;
const google = f => 'https://fonts.googleapis.com/css2?' + f.map(n => 'family=' + n.replace(/ /g, '+')).join('&') + '&display=block';

/* the look: colours, type and background. Shared by the video and the thumbnail */
async function look(d) {
  const all = { ...(await (await fetch('/style-looks.json')).json()).styles, ...await (await fetch('/looks.json')).json() }, th = structuredClone(all[d.theme] || all.light), root = document.documentElement.style;
  if (d.accent) th.accent = d.accent;
  if (d.marker) th.marker = d.marker;
  for (const k of ['bg', 'ink', 'soft', 'marker', 'panel', 'line', 'accent']) root.setProperty('--' + k, th[k]);
  const rest = "'Anek Latin','Anek Devanagari','Anek Telugu','Anek Tamil','Anek Kannada','Anek Malayalam','Anek Bangla','Anek Gujarati',sans-serif";
  root.setProperty('--type', `'${th.font}',${rest}`); root.setProperty('--head', `'${th.head}',${rest}`);
  root.setProperty('--on-marker', parseInt(th.marker.slice(1, 3), 16) * .3 + parseInt(th.marker.slice(3, 5), 16) * .59 + parseInt(th.marker.slice(5, 7), 16) * .11 > 140 ? '#111111' : '#ffffff');
  document.documentElement.dataset.texture = th.texture || ''; document.body.style.background = th.back || ''; FIT = !!th.fit;
  const own = [...new Set([th.font, th.head])].filter(f => f !== 'Anek Latin');
  for (const f of own) {                              // each family on its own: not every one has every weight
    for (const w of ['400;600;700;800', '400;500;600;700', '400;700', '400', '700', '300;700', '500', '800', '900']) if (await css(google([`${f}:wght@${w}`]))) break;
    await Promise.all(['400', '600', '700', '800'].map(w => document.fonts.load(`${w} 40px '${f}'`, 'Aa')));
    if (!document.fonts.check(`400 40px '${f}'`)) throw new Error(`The font ${f} could not be loaded. Is the internet on?`);
  }
  window.diagramFont(th.font);
  return th;
}
function css(href) { return new Promise(ok => { const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = href; l.onload = () => ok(true); l.onerror = () => { l.remove(); ok(false); }; document.head.appendChild(l); }); }
/* the captions of the video editor: same styles, same code. White words without an outline get the ink colour on a light look */
const hook = (d, s, i) => !i && d.fmt === '9x16' && s.kind === 'title' && s.beats[0].say.length < 90;   // a short opens with its hook, in words, on screen
async function captions(d, th) {
  const p = PRESETS[d.captions]; if (!p) return null;
  const tall = d.fmt === '9x16', st = { ...p, y: tall ? 78 : 91, size: tall ? p.size : Math.round(p.size * .62), words: tall ? p.words : Math.max(6, p.words + 2), stroke: tall ? p.stroke : Math.round(p.stroke * .7) };
  const light = parseInt(th.bg.slice(1, 3), 16) * .3 + parseInt(th.bg.slice(3, 5), 16) * .59 + parseInt(th.bg.slice(5, 7), 16) * .11 > 128;
  if (light && !st.stroke && !st.box) { st.color = th.ink; st.shadow = false; if (!st.wordBox) st.highlight = th.warn; }
  if (!(await css(google([st.font === 'Playfair Display' ? 'Playfair Display:ital,wght@1,700' : `${st.font}:wght@${st.weight}`])))) throw new Error('The caption font could not be loaded. Is the internet on?');
  await document.fonts.load(`${st.italic ? 'italic ' : ''}${st.weight} 80px "${st.font}"`, 'Aa');
  const words = d.scenes.flatMap((s, i) => s.beats.filter((b, j) => !(hook(d, s, i) && !j)).flatMap(b => b.words.map(([w, a, z]) => ({ w, s: s.start + a, e: s.start + z }))));
  return { project: { width: tall ? 1080 : 1920, style: st, captions: { enabled: true }, tracks: { main: [], text: [] } }, cache: { words, pages: captionPages(words, st.words), lastKey: null } };
}

async function load(data) {
  D = data;
  const th = await look(D);
  document.body.className = (D.fmt === '9x16' ? 't' : 'w') + (D.captions && D.captions !== 'off' ? ' capped' : '');
  CAP = await captions(D, th);
  document.getElementById('logo').innerHTML = D.logo ? '<img alt="">' : ''; if (D.logo) { const i = document.querySelector('#logo img'); i.src = D.logo; await i.decode(); }
  document.getElementById('handle').textContent = D.handle || '';
  const all = JSON.stringify(D);                     // fonts must be in before anything is measured
  await Promise.all(['400', '600', '700', '800'].map(w => document.fonts.load(`${w} 20px 'Anek Latin'`, 'Aa')));
  for (const [f, re] of [['Devanagari', /[ऀ-ॿ]/g], ['Telugu', /[ఀ-౿]/g], ['Tamil', /[஀-௿]/g], ['Kannada', /[ಀ-೿]/g],
                         ['Malayalam', /[ഀ-ൿ]/g], ['Bangla', /[ঀ-৿]/g], ['Gujarati', /[઀-૿]/g]]) {
    const m = all.match(re); if (m) document.body.classList.add('in'); if (m) await Promise.all(['400', '600', '700'].map(w => document.fonts.load(`${w} 20px 'Anek ${f}'`, m.slice(0, 50).join(''))));
  }
  const host = document.getElementById('scenes'); host.innerHTML = ''; SC = [];
  for (const s of D.scenes) {
    const el = document.createElement('section'); el.className = 'scene'; host.appendChild(el);
    const o = { s, el, parts: [] };
    if (s.kind === 'diagram') {
      el.innerHTML = '<h1></h1><svg xmlns="http://www.w3.org/2000/svg"></svg>'; el.firstChild.textContent = s.title;
      await diagram(o, th);
    } else if (s.kind === 'points' || s.kind === 'quiz') {
      el.innerHTML = `<h1></h1><div class="pts${s.kind === 'quiz' ? ' quiz' : ''}"></div>`; el.firstChild.textContent = s.title;
      s.points.forEach(p => { const d = document.createElement('div'), sp = document.createElement('span'); sp.textContent = p; d.appendChild(sp); el.lastChild.appendChild(d); });
      o.pts = [...el.lastChild.children]; shrink(el.lastChild);
    } else {
      if (hook(D, s, SC.length)) [s.title, s.sub] = [s.beats[0].say, s.title];
      el.innerHTML = '<div class="big"><b></b><u></u><i></i></div>';
      el.querySelector('b').textContent = s.title; el.querySelector('i').textContent = s.sub || ''; shrink(el.firstChild, 0.55);
    }
    if (FIT) heading(el.querySelector('h1'));
    SC.push(o);
  }
  return { total: D.total, notes: SC.map((o, i) => o.font && o.font < (D.fmt === '9x16' ? 20 : 15) ? i : -1).filter(i => i >= 0) };
}
/* a style can bring very wide or tall type: its headings get smaller until they stay clear of the drawing */
function heading(h) {
  if (!h) return; const most = D.fmt === '9x16' ? 162 : 84;
  for (let f = parseFloat(getComputedStyle(h).fontSize); f > 24 && (h.scrollHeight > most || h.scrollWidth > h.clientWidth + 2); f -= 2) h.style.fontSize = f + 'px';
}
function shrink(box, least = 0.6) {                  // long text gets smaller instead of running off the screen
  const kids = [...box.querySelectorAll('b,i,div')], base = kids.map(k => parseFloat(getComputedStyle(k).fontSize));
  for (let f = 1; f >= least && (box.scrollHeight > box.clientHeight + 2 || box.scrollWidth > box.clientWidth + 2); f -= .06) kids.forEach((k, i) => k.style.fontSize = base[i] * f + 'px');
}
async function diagram(o, th) {
  const d = o.s.diagram, svg = o.el.querySelector('svg'), bw = svg.clientWidth, bh = svg.clientHeight;
  const c = { ...th, bw: bw / 1.5, bh: bh / 1.5, kind: e => th.k[e.kind || { tensor: 'model', op: 'process', neurons: 'actor', matrix: 'data', sequence: 'store' }[e.type]] || th.accent };
  svg.innerHTML = await window.draw2(d, c);
  const b = svg.getBBox(), pad = 26, r = bw / bh;
  let w = Math.max(b.width + pad * 2, bw / 2.5), h = Math.max(b.height + pad * 2, bh / 2.5);
  if (w / h > r) h = w / r; else w = h * r;
  o.full = [b.x + b.width / 2 - w / 2, b.y + b.height / 2 - h / 2, w, h];
  o.font = 13 * bw / w;
  const by = Object.fromEntries(d.elements.map(e => [e.id, e])), gs = [...svg.querySelectorAll('.el')], boxes = {};
  gs.forEach(g => { try { boxes[g.dataset.id] = g.getBBox(); } catch (e) {} });
  const when = {};                                   // when each part appears, in seconds from the start of the scene
  o.s.beats.forEach((bt, i) => {
    const rev = d.explain[i].reveal.filter(id => by[id] && when[id] == null);
    const step = Math.min(.45, Math.max(0, bt.t1 - bt.t0 - .8) / Math.max(1, rev.length));
    rev.sort((a, z) => (by[a].type === 'edge') - (by[z].type === 'edge')).forEach((id, k) => { when[id] = bt.t0 + k * step; });
  });
  let grew = true;                                   // a block's outline comes in with its first part
  while (grew) { grew = false; d.elements.forEach(e => { if (e.type === 'group' && when[e.id] == null) { const t = e.members.map(m => when[m]).filter(x => x != null); if (t.length) { when[e.id] = Math.min(...t); grew = true; } } }); }
  o.beats = o.s.beats.map((bt, i) => {
    const x = d.explain[i], f = x.highlight.length ? x.highlight : x.reveal.filter(id => (by[id] || {}).type !== 'edge');
    const lit = new Set(f.filter(id => by[id])); let more = true;
    while (more) { more = false; d.elements.forEach(e => { if (e.type === 'group' && lit.has(e.id)) e.members.forEach(m => { if (!lit.has(m)) { lit.add(m); more = true; } }); }); }
    d.elements.forEach(e => { if (e.type === 'edge' && lit.has(e.from) && lit.has(e.to)) lit.add(e.id); });
    const table = d.elements.find(e => e.type === 'table' && d.elements.some(x => x.type === 'row'));
    if (table && lit.size) lit.add(table.id);
    return { lit, cam: table ? o.full : view(o, [...lit].map(id => boxes[id]).filter(q => q && q.width + q.height), r, d.elements.filter(e => e.type !== 'edge' && e.type !== 'group').map(e => boxes[e.id]).filter(Boolean)), focus: lit.size > 0 };
  });
  o.parts = gs.map(g => ({ g, id: g.dataset.id, group: (by[g.dataset.id] || {}).type === 'group', at: when[g.dataset.id] ?? 0,
                           box: g.querySelector('.box'), sw: g.querySelector('.box')?.getAttribute('stroke-width') || 2, st: g.querySelector('.box')?.getAttribute('stroke') }));
}
function view(o, bs, r, all) {
  const F = o.full; if (!bs.length) return F;
  const cut = v => all.filter(b => { const x = Math.min(b.x + b.width, v[0] + v[2]) - Math.max(b.x, v[0]), y = Math.min(b.y + b.height, v[1] + v[3]) - Math.max(b.y, v[1]); return x > 2 && y > 2 && (x < b.width - 1 || y < b.height - 1); });
  let v = around(o, bs, r), near = v;                 // no part sliced by the edge: take it in whole, or show everything when that is readable
  for (let n = 0; n < 6 && v !== F; n++) { const c = cut(v); if (!c.length) return v; bs = [...bs, ...c]; v = around(o, bs, r); }
  return o.font >= (D.fmt === '9x16' ? 26 : 18) || v !== F ? v : near;
}
function around(o, bs, r) {
  const F = o.full;
  const x0 = Math.min(...bs.map(b => b.x)), y0 = Math.min(...bs.map(b => b.y)), x1 = Math.max(...bs.map(b => b.x + b.width)), y1 = Math.max(...bs.map(b => b.y + b.height));
  // never closer than half the picture, and never so close that labels get huge
  let w = Math.max(x1 - x0 + 120, F[2] * .5, o.el.querySelector('svg').clientWidth / 3), h = Math.max(y1 - y0 + 110, F[3] * .5);
  if (w / h > r) h = w / r; else w = h * r;
  if (w >= F[2] * .92) return F;
  const cx = clamp((x0 + x1) / 2, F[0] + w / 2, F[0] + F[2] - w / 2), cy = clamp((y0 + y1) / 2, F[1] + h / 2, F[1] + F[3] - h / 2);
  return [cx - w / 2, cy - h / 2, w, h];
}
const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);

function paint(o, t, key, whole) {
  const s = o.s, bt = s.beats, n = bt.length;
  if (s.kind === 'diagram') {
    const svg = o.el.querySelector('svg');
    let i = 0; while (i + 1 < n && t >= bt[i + 1].t0 - .15) i++;
    const start = bt[i].t0 - .15, end = bt[n - 1].t1 + .15, back = whole ? 1 : ease((t - end) / OUT);
    const k = ease((t - start) / .9), prev = i ? o.beats[i - 1] : { cam: o.full, lit: new Set(), focus: false }, cur = o.beats[i];
    const cam = whole ? o.full : mix(mix(prev.cam, cur.cam, k), o.full, back);
    svg.setAttribute('viewBox', cam.map(v => v.toFixed(2)).join(' ')); key.push(svg.getAttribute('viewBox'));
    for (const p of o.parts) {
      const show = whole ? 1 : ease((t - p.at) / .5);
      const lv = b => (!b.focus || p.group || b.lit.has(p.id) ? 1 : .3), light = lv(prev) + (lv(cur) - lv(prev)) * k;
      const op = (show * (light + (1 - light) * back)).toFixed(3);
      p.g.style.opacity = op;
      const hot = !whole && back < .5 && cur.lit.has(p.id) && k > .5 && cur.lit.size < o.parts.length;
      if (p.box && p.hot !== hot) { p.hot = hot; p.box.setAttribute('stroke-width', hot && !p.group ? Number(p.sw) + 1.6 : p.sw); }
      key.push(op, hot ? 1 : 0);
    }
  } else if (s.kind === 'quiz') {
    const right = whole || t >= bt[1].t0 - .1, k = whole ? 1 : ease((t - bt[1].t0 + .1) / .4);
    o.pts.forEach((p, i) => { p.classList.toggle('right', right && i === s.answer); p.style.opacity = (i === s.answer ? 1 : 1 - .65 * (right ? k : 0)).toFixed(3); key.push(p.style.opacity, right); });
  } else if (s.kind === 'points') {
    o.pts.forEach((p, i) => {
      const at = bt[Math.min(i, n - 1)].t0, k = whole ? 1 : ease((t - at + .1) / .45), next = bt[i + 1], past = !whole && next && i < n - 1 && t > next.t0 && t < bt[n - 1].t1 ? .5 : 1;
      p.style.opacity = (k * past).toFixed(3); p.style.transform = `translateX(${((1 - k) * -24).toFixed(1)}px)`; key.push(p.style.opacity, p.style.transform);
    });
  } else {
    const k = whole ? 1 : ease(t / .6), u = o.el.querySelector('u');
    u.style.width = (2.2 * k).toFixed(3) + 'em'; key.push(u.style.width);
  }
}
function frame(t) {
  const key = []; let cap = '';
  SC.forEach((o, i) => {
    const a = t - o.s.start, b = o.s.start + o.s.dur - t, on = a >= 0 && b > 0;
    const op = on ? Math.min(i ? ease(a / .3) : 1, i < SC.length - 1 ? ease(b / .25) : 1) : 0;
    o.el.style.opacity = op.toFixed(3); o.el.style.visibility = on ? 'visible' : 'hidden';
    if (!on) return;
    key.push(i, op.toFixed(3)); paint(o, a, key, false);
    if (D.captions === 'plain') {                          // captions: a few words at a time, in step with the voice
      const bt = o.s.beats.find(x => a >= x.t0 && a < x.t1 + .05);
      if (bt && !(hook(D, o.s, i) && bt === o.s.beats[0]) && !(o.s.kind === 'points' && D.fmt === '9x16')) {
        const ch = chunks(bt.say), total = ch.reduce((n, c) => n + c.length, 0); let acc = 0;
        const at = (a - bt.t0) / (bt.t1 - bt.t0) * total; cap = ch.find(c => (acc += c.length) > at) || ch[ch.length - 1];
      }
    }
  });
  const c = document.querySelector('#cap span'); if (c.textContent !== cap) c.textContent = cap; c.style.display = cap ? '' : 'none';
  if (CAP) key.push(renderFrame(document.getElementById('caps'), CAP.project, {}, t, CAP.cache));
  key.push(cap); return key.join('|');
}
function chunks(text) {
  const out = []; let cur = '';
  for (const w of text.split(/\s+/)) { if (cur && (cur + ' ' + w).length > 30) { out.push(cur); cur = w; } else cur = (cur + ' ' + w).trim(); }
  if (cur) out.push(cur);
  if (out.length > 1 && out[out.length - 1].length < 8) { const z = out.pop(); out[out.length - 1] += ' ' + z; }
  return out;
}
function still(i) {
  SC.forEach((o, j) => { o.el.style.opacity = j === i ? 1 : 0; o.el.style.visibility = j === i ? 'visible' : 'hidden'; });
  document.querySelector('#cap span').style.display = 'none'; document.getElementById('caps').innerHTML = ''; if (CAP) CAP.cache.lastKey = null; paint(SC[i], 0, [], true);
}
/* a thumbnail or cover: a few big words, and either a diagram from the video or your own picture */
async function thumb(d) {
  const th = await look(d), box = document.getElementById('scenes'), tall = d.fmt === '9x16';
  document.body.className = (tall ? 't' : 'w') + ' thumb'; D = { ...d, scenes: [] };
  await Promise.all(['700', '800'].map(w => document.fonts.load(`${w} 40px 'Anek Latin'`, 'Aa')));
  const pic = d.image ? 'image' : d.diagram ? 'diagram' : 'plain';
  box.innerHTML = `<div class="tb ${pic}"><div class="art"></div><div class="tx"><b></b><i></i></div></div>`;
  const b = box.querySelector('b'), mark = String(d.highlight || '').toLowerCase().split(/\s+/).map(w => w.replace(/\W/g, ''));
  String(d.title).split(/\s+/).forEach((w, i) => { if (i) b.append(' '); const s = document.createElement(mark.includes(w.toLowerCase().replace(/\W/g, '')) ? 'mark' : 'span'); s.textContent = w; b.append(s); });
  box.querySelector('i').textContent = d.sub || '';
  const art = box.querySelector('.art');
  if (d.image) { const i = document.createElement('img'); art.append(i); i.src = d.image; await i.decode(); }
  else if (d.diagram) {
    art.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg"></svg>'; const svg = art.firstChild, w = svg.clientWidth, h = svg.clientHeight;
    svg.innerHTML = await window.draw2(d.diagram, { ...th, bw: w / 2, bh: tall ? w * .6 : h / 2, kind: e => th.k[e.kind || { tensor: 'model', op: 'process', neurons: 'actor', matrix: 'data', sequence: 'store' }[e.type]] || th.accent });
    svg.querySelectorAll('.el').forEach(g => g.style.opacity = 1); const q = svg.getBBox(); svg.setAttribute('viewBox', `${q.x - 16} ${q.y - 16} ${q.width + 32} ${q.height + 32}`);
  }
  const tx = box.querySelector('.tx'); let f = parseFloat(getComputedStyle(b).fontSize);
  while (f > 50 && (tx.scrollHeight > tx.clientHeight + 2 || b.scrollWidth > tx.clientWidth + 2)) b.style.fontSize = (f -= 5) + 'px';
}
window.stage = { load, frame, still, thumb };
