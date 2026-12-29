// v2 renderer: diagrams that say WHAT connects to WHAT (no positions). Each element is sized by its shape,
// ELK (layered, orthogonal routing, nested groups) places everything, then we draw SVG.
// Shapes: node (system component), tensor (3D slab sized by shape), op (operation circle / pill),
// neurons (column of units, dense edges), matrix (cell grid), sequence (token row), group (block, may repeat ×N).
// Notes, formulas and tables go in a row under the drawing.
(function () {
  let draws = 0;
  let FAM = "'Anek Latin','Anek Devanagari','Anek Telugu','Anek Tamil','Anek Kannada','Anek Malayalam','Anek Bangla','Anek Gujarati',sans-serif";      // one type family across every language
  const ctx = document.createElement('canvas').getContext('2d');
  const tw = (s, font) => { ctx.font = font; return ctx.measureText(String(s ?? '')).width; };
  const fonts = () => ({ label: `700 13px ${FAM}`, sub: `11px ${FAM}`, mono: `11px ${FAM}`,
              cell: `12px ${FAM}`, op: `700 15px ${FAM}`, group: `600 12px ${FAM}` });
  let F = fonts();
  const EVERY = FAM;
  window.diagramFont = name => { FAM = `'${name}',${EVERY}`; F = fonts(); };   // a look can bring its own type; Indian scripts keep Anek
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const lg = v => Math.log2(Math.max(1, Number(v) || 1));
  const WORD_OPS = new Set(['softmax', 'ReLU', 'concat', 'norm', 'scale', 'mask', 'sum', 'route', 'copy', 'tanh']);
  const LAYER_COL = { conv: '#2563eb', pool: '#0891b2', norm: '#d97706', act: '#059669', linear: '#7c3aed', attention: '#db2777',
                      embed: '#64748b', dropout: '#94a3b8', other: '#2c5be0' };
  const shapeText = s => (Array.isArray(s) ? s.join(' × ') : String(s ?? ''));
  function wrap(text, maxW, font) {
    const out = []; let line = '';
    for (const w of String(text ?? '').split(/\s+/).filter(Boolean)) {
      const t = line ? line + ' ' + w : w;
      if (tw(t, font) > maxW && line) { out.push(line); line = w; } else line = t;
    }
    if (line) out.push(line); return out;
  }

  /* ---------- sizes (what ELK needs) ---------- */
  function geom(e) {
    const g = { lines: [] };
    if (e.type === 'node') {
      g.lab = wrap(e.label, 170, F.label); g.sub = e.sub ? wrap(e.sub, 190, F.sub).slice(0, 2) : [];
      g.w = clamp(Math.max(...g.lab.map(l => tw(l, F.label)), ...g.sub.map(l => tw(l, F.sub))) + 32, 130, 230);
      g.h = 30 + g.lab.length * 16 + g.sub.length * 14 + (e.kind === 'store' ? 12 : 0);
    } else if (e.type === 'layer') {
      g.lab = wrap(e.label, 200, F.label); g.sub = e.sub ? wrap(e.sub, 200, F.sub).slice(0, 2) : [];
      g.w = clamp(Math.max(...g.lab.map(l => tw(l, F.label)), ...g.sub.map(l => tw(l, F.sub))) + 30, 110, 240) + (Number(e.repeat) > 1 ? 18 : 0);
      g.h = 18 + g.lab.length * 16 + g.sub.length * 13;
    } else if (e.type === 'op') {
      const sym = String(e.symbol ?? '+'); g.word = WORD_OPS.has(sym) || sym.length > 2;
      g.bw = g.word ? tw(sym, F.op) + 22 : 40; g.bh = g.word ? 32 : 40;
      g.lab = e.label ? wrap(e.label, 110, F.sub) : [];
      g.w = Math.max(g.bw, ...g.lab.map(l => tw(l, F.sub) + 6)); g.h = g.bh + g.lab.length * 14 + (g.lab.length ? 4 : 0);
    } else if (e.type === 'tensor') {
      const s = Array.isArray(e.shape) ? e.shape.map(Number) : [];
      const H = s.length >= 3 ? s[0] : s.length === 2 ? s[0] : s[0] || 1, C = s.length >= 2 ? s[s.length - 1] : 1;
      g.sh = clamp(30 + 11 * lg(H), 40, 140); g.st = clamp(8 + 5 * lg(C), 10, 64); g.so = clamp(g.sh * 0.28, 10, 30);
      g.lab = wrap(e.label, 150, F.label); g.cap = [shapeText(e.shape)].concat(e.sub ? wrap(e.sub, 160, F.sub) : []);
      g.w = Math.max(g.st + g.so + 24, ...g.lab.map(l => tw(l, F.label)), ...g.cap.map(l => tw(l, F.mono))) + 10;
      g.h = g.sh + g.so + 10 + g.lab.length * 15 + g.cap.length * 13 + 6;
    } else if (e.type === 'neurons') {
      const n = Math.round(Number(e.count) || 3); g.n = n; g.k = n > 6 ? 6 : n;
      g.colH = g.k * 30; g.lab = wrap(e.label, 120, F.label);
      g.w = Math.max(48, ...g.lab.map(l => tw(l, F.label)), tw(`${n} units`, F.mono)) + 10;
      g.h = g.colH + 12 + g.lab.length * 15 + 14;
    } else if (e.type === 'matrix') {
      const vals = Array.isArray(e.values) && e.values.length ? e.values : null;
      const disp = v => (Number(v) ? clamp(Math.round(2 + lg(v) / 1.6), 2, 9) : 5);
      g.vals = vals; g.r = vals ? vals.length : disp(e.rows); g.c = vals ? Math.max(...vals.map(r => r.length)) : disp(e.cols);
      g.cs = vals ? 30 : 15; g.lab = wrap(e.label, 160, F.label);
      g.dims = e.dims || `${e.rows} × ${e.cols}`;
      g.gw = g.c * g.cs; g.gh = g.r * g.cs;
      g.w = Math.max(g.gw, ...g.lab.map(l => tw(l, F.label)), tw(g.dims + (e.frozen ? '  ❄ frozen' : ''), F.mono)) + 12;
      g.h = g.lab.length * 15 + 6 + g.gh + 20;
    } else if (e.type === 'sequence') {
      g.items = (e.items || []).slice(0, 8).map(String); g.iw = g.items.map(t => Math.max(30, tw(t, F.cell) + 16));
      g.lab = wrap(e.label, 300, F.label);
      g.w = Math.max(g.iw.reduce((a, b) => a + b + 4, -4), ...g.lab.map(l => tw(l, F.label))) + 8;
      g.h = g.lab.length * 15 + 6 + 30 + 4;
    }
    return g;
  }

  /* ---------- draw one shape at its ELK box ---------- */
  function shape(e, g, x, y, c) {
    const col = c.kind(e);
    const cx = x + g.w / 2;
    let h = '';
    if (e.type === 'node') {
      const r = e.kind === 'actor' ? 26 : e.kind === 'model' ? 16 : 9;
      h += e.kind === 'store'
        ? `<path class="box" d="M${x},${y + 9} a${g.w / 2},9 0 0 0 ${g.w},0 v${g.h - 16} a${g.w / 2},9 0 0 1 -${g.w},0 z M${x},${y + 9} a${g.w / 2},9 0 0 1 ${g.w},0" fill="${c.panel}" stroke="${col}" stroke-width="2.2"/>`
        : `<rect class="box" x="${x}" y="${y}" width="${g.w}" height="${g.h}" rx="${r}" fill="${c.panel}" stroke="${col}" stroke-width="2.2"/>`;
      const ty = y + g.h / 2 - (g.lab.length * 16 + g.sub.length * 14) / 2 + 12 + (e.kind === 'store' ? 7 : 0);
      h += g.lab.map((l, i) => `<text x="${cx}" y="${ty + i * 16}" text-anchor="middle" fill="${c.ink}" font-family="${FAM}" font-size="13" font-weight="700">${esc(l)}</text>`).join('');
      h += g.sub.map((l, i) => `<text x="${cx}" y="${ty + g.lab.length * 16 + i * 14}" text-anchor="middle" fill="${c.soft}" font-family="${FAM}" font-size="11">${esc(l)}</text>`).join('');
    } else if (e.type === 'layer') {
      const lc = LAYER_COL[e.op] || col, reps = Number(e.repeat) > 1;
      if (reps) h += `<rect x="${x + 5}" y="${y - 5}" width="${g.w - (reps ? 18 : 0)}" height="${g.h}" rx="8" fill="${c.panel}" stroke="${lc}" stroke-opacity=".5" stroke-width="1.5"/>`;
      h += `<rect class="box" x="${x}" y="${y}" width="${g.w - (reps ? 18 : 0)}" height="${g.h}" rx="8" fill="${lc}" fill-opacity=".16" stroke="${lc}" stroke-width="2"/>`;
      const lx = x + (g.w - (reps ? 18 : 0)) / 2, ty = y + 13 + 9;
      h += g.lab.map((l, i) => `<text x="${lx}" y="${ty + i * 16 - 3}" text-anchor="middle" fill="${c.ink}" font-family="${FAM}" font-size="13" font-weight="700">${esc(l)}</text>`).join('');
      h += g.sub.map((l, i) => `<text x="${lx}" y="${ty + g.lab.length * 16 + i * 13 - 4}" text-anchor="middle" fill="${c.soft}" font-family="${FAM}" font-size="11">${esc(l)}</text>`).join('');
      if (reps) h += `<rect x="${x + g.w - 30}" y="${y - 10}" width="${tw('×' + e.repeat, F.mono) + 12}" height="18" rx="9" fill="${lc}"/><text x="${x + g.w - 24}" y="${y + 3}" fill="#fff" font-family="${FAM}" font-size="11" font-weight="600">×${esc(e.repeat)}</text>`;
    } else if (e.type === 'op') {
      const bx = cx - g.bw / 2;
      h += g.word
        ? `<rect class="box" x="${bx}" y="${y}" width="${g.bw}" height="${g.bh}" rx="${g.bh / 2}" fill="${c.panel}" stroke="${col}" stroke-width="2.2"/>`
        : `<circle class="box" cx="${cx}" cy="${y + g.bh / 2}" r="${g.bh / 2 - 1}" fill="${c.panel}" stroke="${col}" stroke-width="2.2"/>`;
      h += `<text x="${cx}" y="${y + g.bh / 2 + 5}" text-anchor="middle" fill="${c.ink}" font-family="${FAM}" font-size="15" font-weight="700">${esc(e.symbol)}</text>`;
      h += g.lab.map((l, i) => `<text x="${cx}" y="${y + g.bh + 14 + i * 14}" text-anchor="middle" fill="${c.soft}" font-family="${FAM}" font-size="11">${esc(l)}</text>`).join('');
    } else if (e.type === 'tensor') {
      const sx = cx - (g.st + g.so) / 2, sy = y + 4 + g.so;          // front face top-left
      const front = `M${sx},${sy} h${g.st} v${g.sh} h${-g.st} z`;
      const top = `M${sx},${sy} l${g.so},${-g.so} h${g.st} l${-g.so},${g.so} z`;
      const side = `M${sx + g.st},${sy} l${g.so},${-g.so} v${g.sh} l${-g.so},${g.so} z`;
      const reps = Number(e.repeat) > 1 ? Math.min(3, Number(e.repeat)) : 1;
      for (let k = reps - 1; k >= 1; k--) {                          // ghost copies behind for a repeated block
        h += `<path d="M${sx + k * 5},${sy - k * 5} h${g.st} v${g.sh} h${-g.st} z" fill="${c.panel}" stroke="${col}" stroke-opacity=".45" stroke-width="1.5"/>`;
      }
      h += `<path class="box" d="${front} ${top} ${side}" fill="${col}" fill-opacity=".16" stroke="${col}" stroke-width="2"/>`;
      h += `<path d="${top}" fill="${col}" fill-opacity=".30"/><path d="${side}" fill="${col}" fill-opacity=".42"/>`;
      if (reps > 1) h += `<g><rect x="${sx + g.st + g.so - 4}" y="${sy - g.so - 12}" width="${tw('×' + e.repeat, F.mono) + 12}" height="18" rx="9" fill="${col}"/><text x="${sx + g.st + g.so + 2}" y="${sy - g.so + 1}" fill="#fff" font-family="${FAM}" font-size="11" font-weight="600">×${esc(e.repeat)}</text></g>`;
      let ty = sy + g.sh + 18;
      h += g.lab.map(l => { const s = `<text x="${cx}" y="${ty}" text-anchor="middle" fill="${c.ink}" font-family="${FAM}" font-size="13" font-weight="700">${esc(l)}</text>`; ty += 15; return s; }).join('');
      h += g.cap.map((l, i) => { const s = `<text x="${cx}" y="${ty}" text-anchor="middle" fill="${c.soft}" font-family="${FAM}" font-size="11">${esc(l)}</text>`; ty += 13; return s; }).join('');
    } else if (e.type === 'neurons') {
      const pts = c.neuronPts(e.id, x, y, g);
      h += `<rect class="box" x="${cx - 20}" y="${y}" width="40" height="${g.colH + 4}" rx="20" fill="none" stroke="${col}" stroke-width="1.6" stroke-dasharray="3 4"/>`;
      pts.forEach((p, i) => {
        if (g.n > 6 && i === 4) h += `<text x="${p[0]}" y="${p[1] + 5}" text-anchor="middle" fill="${c.soft}" font-size="16" font-weight="700">⋮</text>`;
        else h += `<circle cx="${p[0]}" cy="${p[1]}" r="10" fill="${c.panel}" stroke="${col}" stroke-width="2"/>`;
      });
      let ty = y + g.colH + 18;
      h += g.lab.map(l => { const s = `<text x="${cx}" y="${ty}" text-anchor="middle" fill="${c.ink}" font-family="${FAM}" font-size="13" font-weight="700">${esc(l)}</text>`; ty += 15; return s; }).join('');
      h += `<text x="${cx}" y="${ty}" text-anchor="middle" fill="${c.soft}" font-family="${FAM}" font-size="11">${esc(e.count)} units</text>`;
    } else if (e.type === 'matrix') {
      let ty = y + 13;
      h += g.lab.map(l => { const s = `<text x="${cx}" y="${ty}" text-anchor="middle" fill="${c.ink}" font-family="${FAM}" font-size="13" font-weight="700">${esc(l)}</text>`; ty += 15; return s; }).join('');
      const gx = cx - g.gw / 2, gy = ty - 6, fill = e.frozen ? c.soft : col;
      h += `<rect class="box" x="${gx}" y="${gy}" width="${g.gw}" height="${g.gh}" fill="${fill}" fill-opacity="${e.frozen ? .12 : .1}" stroke="${fill}" stroke-width="2"/>`;
      for (let i = 1; i < g.r; i++) h += `<line x1="${gx}" y1="${gy + i * g.cs}" x2="${gx + g.gw}" y2="${gy + i * g.cs}" stroke="${fill}" stroke-opacity=".35"/>`;
      for (let j = 1; j < g.c; j++) h += `<line x1="${gx + j * g.cs}" y1="${gy}" x2="${gx + j * g.cs}" y2="${gy + g.gh}" stroke="${fill}" stroke-opacity=".35"/>`;
      if (g.vals) g.vals.forEach((row, i) => row.forEach((v, j) => {
        h += `<text x="${gx + j * g.cs + g.cs / 2}" y="${gy + i * g.cs + g.cs / 2 + 4}" text-anchor="middle" fill="${c.ink}" font-family="${FAM}" font-size="10">${esc(String(v).slice(0, 4))}</text>`;
      }));
      h += `<text x="${cx}" y="${gy + g.gh + 15}" text-anchor="middle" fill="${c.soft}" font-family="${FAM}" font-size="11">${esc(g.dims)}${e.frozen ? '  ❄ frozen' : ''}</text>`;
    } else if (e.type === 'sequence') {
      let ty = y + 13;
      h += g.lab.map(l => { const s = `<text x="${cx}" y="${ty}" text-anchor="middle" fill="${c.ink}" font-family="${FAM}" font-size="13" font-weight="700">${esc(l)}</text>`; ty += 15; return s; }).join('');
      const total = g.iw.reduce((a, b) => a + b + 4, -4); let ix = cx - total / 2; const iy = ty - 6;
      h += `<rect class="box" x="${ix - 4}" y="${iy - 4}" width="${total + 8}" height="38" rx="8" fill="none" stroke="${col}" stroke-width="1.4" stroke-opacity=".5"/>`;
      g.items.forEach((t, i) => {
        h += `<rect x="${ix}" y="${iy}" width="${g.iw[i]}" height="30" rx="6" fill="${col}" fill-opacity=".12" stroke="${col}" stroke-width="1.6"/>
              <text x="${ix + g.iw[i] / 2}" y="${iy + 19}" text-anchor="middle" fill="${c.ink}" font-family="${FAM}" font-size="12">${esc(t)}</text>`;
        ix += g.iw[i] + 4;
      });
    }
    return h;
  }

  /* ---------- notes / formulas / tables under the drawing ---------- */
  function asideSize(e) {
    if (e.type === 'formula') { const w = Math.min(520, tw(e.text, `12.5px ${FAM}`) + 28); return { w, h: 34 }; }
    if (e.type === 'note') { const ls = wrap(e.text, 250, `12.5px ${FAM}`); return { w: 274, h: ls.length * 16 + 18, ls }; }
    const cols = e.columns || [], rows = e.rows || [];
    const cws = cols.map((cc, ci) => Math.min(190, Math.max(...[cc, ...rows.map(r => r[ci] ?? '')].map(x => tw(String(x), `11.5px ${FAM}`))) + 18));
    return { w: cws.reduce((a, b) => a + b, 0), h: (rows.length + 1) * 24, cws };
  }
  function aside(e, s, x, y, c) {
    if (e.type === 'formula') return `<rect class="box" x="${x}" y="${y}" width="${s.w}" height="${s.h}" rx="6" fill="${c.panel}" stroke="${c.accent}" stroke-width="1.5"/>
      <text x="${x + s.w / 2}" y="${y + 22}" text-anchor="middle" fill="${c.ink}" font-family="${FAM}" font-size="12.5">${esc(e.text)}</text>`;
    if (e.type === 'note') return `<rect class="box" x="${x}" y="${y}" width="${s.w}" height="${s.h}" rx="8" fill="${c.panel}" stroke="${e.tone === 'warn' ? c.warn : c.marker}" stroke-width="2"/>
      ${s.ls.map((l, i) => `<text x="${x + 12}" y="${y + 22 + i * 16}" fill="${c.ink}" font-size="12.5" font-family="${FAM}">${esc(l)}</text>`).join('')}`;
    let t = `<rect class="box" x="${x}" y="${y}" width="${s.w}" height="${s.h}" rx="6" fill="${c.panel}" stroke="${c.line}" stroke-width="1.5"/>`;
    [e.columns, ...(e.rows || [])].forEach((r, ri) => r.forEach((cell, ci) => {
      const cxp = x + 9 + s.cws.slice(0, ci).reduce((a, b) => a + b, 0);
      t += `<text x="${cxp}" y="${y + 17 + ri * 24}" fill="${ri ? c.ink : c.soft}" font-size="${ri ? 11.5 : 10.5}" font-weight="${ri ? 400 : 700}" font-family="${FAM}">${esc(String(cell))}</text>`;
    }));
    return t;
  }

  /* ---------- edges ---------- */
  function roundedPath(pts) {
    let d = `M${pts[0].x},${pts[0].y}`;
    for (let i = 1; i < pts.length - 1; i++) {
      const p = pts[i], a = pts[i - 1], b = pts[i + 1];
      const r = Math.min(10, Math.hypot(p.x - a.x, p.y - a.y) / 2, Math.hypot(b.x - p.x, b.y - p.y) / 2);
      const ux = Math.sign(p.x - a.x), uy = Math.sign(p.y - a.y), vx = Math.sign(b.x - p.x), vy = Math.sign(b.y - p.y);
      d += ` L${p.x - ux * r},${p.y - uy * r} Q${p.x},${p.y} ${p.x + vx * r},${p.y + vy * r}`;
    }
    const z = pts[pts.length - 1]; return d + ` L${z.x},${z.y}`;
  }

  /* ---------- a comparison: one big table, its rows separate so each can appear in turn ---------- */
  function compare(head, rows, c) {
    const W = c.bw && c.bw < c.bh * 1.3 ? 440 : 820, n = head.columns.length, cw = W / n, fs = 17;
    const line = (id, cells, y, top) => {
      const font = `${top ? 700 : 600} ${fs}px ${FAM}`, ls = cells.map(t => wrap(t, cw - 28, font)), h = Math.max(...ls.map(l => l.length)) * 22 + (top ? 18 : 26);
      const txt = ls.map((l, i) => l.map((t, k) => `<text x="${i * cw + 16}" y="${y + h / 2 - l.length * 11 + 17 + k * 22}" fill="${top ? c.panel : i || n < 3 ? c.ink : c.soft}" font-family="${FAM}" font-size="${fs}" font-weight="${top ? 700 : 600}">${esc(t)}</text>`).join('')).join('');
      const rule = top ? '' : ls.slice(1).map((_, i) => `<line x1="${(i + 1) * cw}" y1="${y + 8}" x2="${(i + 1) * cw}" y2="${y + h - 8}" stroke="${c.line}" stroke-width="1.5"/>`).join('');
      return [`<g class="el" data-id="${id}"><rect class="box" x="0" y="${y}" width="${W}" height="${h}" rx="9" fill="${top ? c.accent : c.panel}" stroke="${top ? c.accent : c.line}" stroke-width="1.6"/>${rule}${txt}</g>`, h];
    };
    let out = '', y = 0;
    for (const [id, cells, top] of [[head.id, head.columns, true], ...rows.map(r => [r.id, r.cells || [], false])]) { const [s, h] = line(id, cells.map(String), y, top); out += s; y += h + 9; }
    return out;
  }

  window.draw2 = async function (d, c) {
    const head = (d.elements || []).find(e => e.type === 'table'), rows = (d.elements || []).filter(e => e.type === 'row');
    if (head && rows.length) return compare(head, rows, c);
    const uid = ++draws;                             // arrowheads are shared by id across the page, so every drawing needs its own
    const els = (d.elements || []).filter(e => e && e.id), by = Object.fromEntries(els.map(e => [e.id, e]));
    const owner = {};
    els.filter(e => e.type === 'group').forEach(g => (g.members || []).forEach(m => { if (by[m] && !owner[m]) owner[m] = g.id; }));
    const G = {};
    const SHAPES = ['layer', 'node', 'tensor', 'op', 'neurons', 'matrix', 'sequence'];
    els.filter(e => SHAPES.includes(e.type)).forEach(e => { G[e.id] = geom(e); });
    const groupLabel = g => (g.label || '') + (g.repeat ? `   ×${String(g.repeat).replace(/^×/, '')}` : '');
    const elkNode = id => {
      const e = by[id];
      if (e.type === 'group') {
        const kids = els.filter(x => owner[x.id] === id && (SHAPES.includes(x.type) || x.type === 'group')).map(x => elkNode(x.id));
        return { id, children: kids, layoutOptions: { 'elk.padding': '[top=38,left=18,bottom=18,right=18]' },
                 labels: [{ text: groupLabel(e), width: tw(groupLabel(e), F.group), height: 14 }] };
      }
      return { id, width: G[id].w, height: G[id].h };
    };
    const top = els.filter(e => !owner[e.id] && (SHAPES.includes(e.type) || e.type === 'group')).map(e => elkNode(e.id));
    const edges = els.filter(e => e.type === 'edge' && by[e.from] && by[e.to] && e.from !== e.to && by[e.from].type !== 'edge')
      .map(e => ({ id: e.id, sources: [e.from], targets: [e.to],
                   labels: e.label ? [{ text: e.label, width: tw(e.label, `11px ${FAM}`) + 14, height: 18 }] : [] }));
    const dir = d.direction === 'down' ? 'DOWN' : 'RIGHT';
    const base = {
      'elk.algorithm': 'layered', 'elk.edgeRouting': 'ORTHOGONAL', 'elk.hierarchyHandling': 'INCLUDE_CHILDREN',
      'elk.layered.spacing.nodeNodeBetweenLayers': c.bw && c.bw < c.bh * 1.3 ? '36' : '64', 'elk.spacing.nodeNode': '34', 'elk.spacing.edgeNode': '20',
      'elk.spacing.edgeEdge': '14', 'elk.spacing.edgeLabel': '6', 'elk.layered.spacing.edgeNodeBetweenLayers': '22',
      'elk.layered.nodePlacement.strategy': 'NETWORK_SIMPLEX', 'elk.layered.considerModelOrder.strategy': 'NODES_AND_EDGES', 'elk.padding': '[top=24,left=24,bottom=24,right=24]',
      'elk.nodeLabels.placement': 'INSIDE V_TOP H_LEFT', 'elk.edgeLabels.placement': 'CENTER' };
    // Try the drawing's own direction, the other direction, and (last resort) a folded long chain; keep the one whose
    // text comes out largest once fitted to the board. Notes / formulas / tables sit under the drawing, so count them.
    const extraH = els.filter(e => ['note', 'formula', 'table'].includes(e.type)).reduce((a, e) => Math.max(a, asideSize(e).h), 0);
    const extraW = els.filter(e => ['note', 'formula', 'table'].includes(e.type)).reduce((a, e) => a + asideSize(e).w + 20, 0);
    const other = dir === 'DOWN' ? 'RIGHT' : 'DOWN';
    // "separate" mode: each group is laid out on its own and treated as one block at the level above, so a long
    // pipeline of groups (stages, layers) can be folded into rows; arrows are lifted to the blocks they connect.
    const chainOf = id => { const a = [id]; let cur = id; while (owner[cur]) { cur = owner[cur]; a.unshift(cur); } return a; };
    function separateGraph(opts) {
      const nodes = {};
      const mk = id => {
        const e = by[id];
        if (e.type !== 'group') return { id, width: G[id].w, height: G[id].h };
        const n = { id, edges: [], labels: [{ text: groupLabel(e), width: tw(groupLabel(e), F.group), height: 14 }],
                    layoutOptions: Object.assign({}, base, { 'elk.hierarchyHandling': 'SEPARATE_CHILDREN', 'elk.direction': 'RIGHT',
                                                             'elk.padding': '[top=38,left=18,bottom=18,right=18]' }) };
        nodes[id] = n;
        n.children = els.filter(x => owner[x.id] === id && (SHAPES.includes(x.type) || x.type === 'group')).map(x => mk(x.id));
        return n;
      };
      const root = { id: 'root', edges: [], layoutOptions: opts,
                     children: els.filter(e => !owner[e.id] && (SHAPES.includes(e.type) || e.type === 'group')).map(e => mk(e.id)) };
      for (const ed of edges) {
        const ca = chainOf(ed.sources[0]), cb = chainOf(ed.targets[0]);
        let k = 0; while (k < ca.length && k < cb.length && ca[k] === cb[k]) k++;
        if (k >= ca.length || k >= cb.length) continue;                      // an arrow from a group into itself
        const host = k ? nodes[ca[k - 1]] : root;
        host.edges.push(Object.assign(JSON.parse(JSON.stringify(ed)), { sources: [ca[k]], targets: [cb[k]] }));
      }
      return root;
    }
    const wrapOpts = { 'elk.layered.wrapping.strategy': 'MULTI_EDGE', 'elk.aspectRatio': '1.6', 'elk.layered.wrapping.additionalEdgeSpacing': '18' };
    const variants = [[dir, false, 1.08, false], [other, false, 1, false], [dir, true, 0.8, false]];
    if (els.some(e => e.type === 'group')) variants.push([dir, true, 0.85, true]);
    let best = null;
    for (const [dv, wrapIt, bias, sep] of variants) {
      const opts = Object.assign({}, base, { 'elk.direction': dv }, wrapIt ? wrapOpts : {},
                                 sep ? { 'elk.hierarchyHandling': 'SEPARATE_CHILDREN' } : {});
      const g = sep ? separateGraph(opts)
        : { id: 'root', children: JSON.parse(JSON.stringify(top)), edges: JSON.parse(JSON.stringify(edges)), layoutOptions: opts };
      let o; try { o = await new ELK().layout(g); } catch (err) { continue; }
      const W = Math.max(o.width, Math.min(extraW, 1000)) + 80, H = o.height + (extraH ? extraH + 30 : 0) + 80;
      const sc = Math.min((c.bw || 880) / Math.max(W, (c.bw || 880) * 0.6), (c.bh || 560) / Math.max(H, (c.bh || 560) * 0.6)) * bias;
      if (!best || sc > best.sc) best = { sc, o };
    }
    if (!best) throw new Error('layout failed');
    const out = best.o;
    // this ELK build reports child positions relative to their parent group and edge points relative to the
    // edge's container: convert everything to absolute coordinates
    const box = {};
    (function walk(n, ox, oy) {
      (n.children || []).forEach(k => { box[k.id] = { x: k.x + ox, y: k.y + oy, width: k.width, height: k.height }; walk(k, k.x + ox, k.y + oy); });
    })(out, 0, 0);
    // ELK shuffles shapes that have no arrows of their own; put each group's back in the order they were listed
    const wired = new Set(edges.flatMap(e => [...e.sources, ...e.targets]));
    els.filter(e => e.type === 'group').forEach(g => {
      const free = (g.members || []).filter(m => G[m] && box[m] && owner[m] === g.id && !wired.has(m)).map(m => box[m]);
      if (free.length < 2 || free.length < g.members.length) return;
      for (const [at, size, across, width] of [['y', 'height', 'x', 'width'], ['x', 'width', 'y', 'height']]) {
        const mid = free.map(b => b[across] + b[width] / 2);
        if (Math.max(...mid) - Math.min(...mid) > 30) continue;
        const old = [...free].sort((a, b) => a[at] - b[at]), gap = old[1][at] - old[0][at] - old[0][size];
        let pos = old[0][at]; free.forEach(b => { b[at] = pos; pos += b[size] + gap; }); return;
      }
    });
    const allEdges = [];
    (function gather(n) {
      (n.edges || []).forEach(oe => allEdges.push([oe, n.id]));
      (n.children || []).forEach(gather);
    })(out);
    for (const [oe, host] of allEdges) {
      const cont = oe.container || host;
      const off = cont && cont !== 'root' && box[cont] ? box[cont] : { x: 0, y: 0 };
      const mv = pt => { if (pt) { pt.x += off.x; pt.y += off.y; } };
      (oe.sections || []).forEach(sec => { mv(sec.startPoint); mv(sec.endPoint); (sec.bendPoints || []).forEach(mv); });
      (oe.labels || []).forEach(mv);
    }

    // neuron centres (needed for dense edges)
    const npts = {};
    c.neuronPts = (id, x, y, g) => {
      if (!npts[id]) npts[id] = Array.from({ length: g.k }, (_, i) => [x + g.w / 2, y + 17 + i * 30]);
      return npts[id];
    };
    Object.keys(G).forEach(id => { if (by[id].type === 'neurons' && box[id]) c.neuronPts(id, box[id].x, box[id].y, G[id]); });

    let h = '';
    const mk = (id, col) => `<marker id="${id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="13" markerHeight="13" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${col}"/></marker>`;
    h += `<defs>${mk('ah' + uid, c.soft)}${mk('ah-skip' + uid, c.accent)}${mk('ah-grad' + uid, c.warn)}</defs>`;
    // groups (outer first so inner sit on top)
    const depth = id => { let k = 0, cur = id; while (owner[cur]) { cur = owner[cur]; k++; } return k; };
    els.filter(e => e.type === 'group' && box[e.id]).sort((a, b) => depth(a.id) - depth(b.id)).forEach(g => {
      const b = box[g.id], col = g.repeat ? c.accent : c.line;
      h += `<g class="el" data-id="${g.id}"><rect class="box" x="${b.x}" y="${b.y}" width="${b.width}" height="${b.height}" rx="14" fill="${c.panel}" fill-opacity=".35" stroke="${col}" stroke-width="2" stroke-dasharray="6 5"/>
        <text x="${b.x + 14}" y="${b.y + 22}" fill="${g.repeat ? c.accent : c.soft}" font-family="${FAM}" font-size="12" font-weight="600">${esc(groupLabel(g))}</text>
        ${g.dive && c.overview ? `<g class="dive" data-dive="${g.id}" role="button" aria-label="Open the zoomed-in view" style="cursor:pointer"><circle cx="${b.x + b.width - 4}" cy="${b.y + 4}" r="11" fill="${c.accent}"/><text x="${b.x + b.width - 4}" y="${b.y + 9}" text-anchor="middle" fill="${c.panel}" font-size="14" font-weight="700">+</text></g>` : ''}</g>`;
    });
    // edges
    for (const [oe] of allEdges) {
      const e = by[oe.id], st = e.style || 'flow';
      const col = st === 'skip' ? c.accent : st === 'grad' ? c.warn : c.soft;
      const dash = st === 'grad' ? 'stroke-dasharray="7 5"' : st === 'async' ? 'stroke-dasharray="7 6"' : st === 'control' ? 'stroke-dasharray="2 5"' : '';
      const marker = `marker-end="url(#${st === 'skip' ? 'ah-skip' : st === 'grad' ? 'ah-grad' : 'ah'}${uid})"`;
      const sw = st === 'skip' ? 2.6 : 2;
      let path = '';
      if (by[e.from].type === 'neurons' && by[e.to].type === 'neurons' && npts[e.from] && npts[e.to]) {
        const A = npts[e.from].filter((_, i) => !(G[e.from].n > 6 && i === 4)), B = npts[e.to].filter((_, i) => !(G[e.to].n > 6 && i === 4));
        const fwd = A[0][0] < B[0][0] || A[0][1] < B[0][1];
        for (const a of A) for (const b of B) path += `<line x1="${a[0] + (fwd ? 10 : -10)}" y1="${a[1]}" x2="${b[0] + (fwd ? -10 : 10)}" y2="${b[1]}" stroke="${col}" stroke-opacity=".45" stroke-width="1.1" ${dash}/>`;
        path = `<path class="box" d="M0,0" stroke="${col}" stroke-width="${sw}" fill="none"/>` + path;
      } else {
        const s = (oe.sections || [])[0]; if (!s) continue;
        const pts = [s.startPoint, ...(s.bendPoints || []), s.endPoint];
        path = `<path class="box" d="${roundedPath(pts)}" fill="none" stroke="${col}" stroke-width="${sw}" ${dash} ${marker}/>`;
      }
      const lab = (oe.labels || [])[0];
      const labH = lab && lab.x != null ? `<rect x="${lab.x}" y="${lab.y}" width="${lab.width}" height="${lab.height}" rx="9" fill="${c.panel}" stroke="${c.line}"/>
        <text x="${lab.x + lab.width / 2}" y="${lab.y + 13}" text-anchor="middle" fill="${st === 'grad' ? c.warn : c.soft}" font-size="11" font-family="${FAM}">${esc(lab.text)}</text>` : '';
      h += `<g class="el" data-id="${e.id}">${path}${labH}</g>`;
    }
    // shapes
    for (const id of Object.keys(G)) {
      const b = box[id]; if (!b) continue;
      const e = by[id], g = G[id];
      const tag = `<g class="el n" data-id="${id}" tabindex="0" role="button" aria-label="${esc(e.label || e.symbol || id)}">`;
      const sx = b.x + (b.width - g.w) / 2, sy = b.y + (b.height - g.h) / 2;
      const plus = e.dive && c.overview ? `<g class="dive" data-dive="${id}" role="button" aria-label="Open the zoomed-in view" style="cursor:pointer"><circle cx="${sx + g.w - 2}" cy="${sy + 2}" r="11" fill="${c.accent}"/><text x="${sx + g.w - 2}" y="${sy + 7}" text-anchor="middle" fill="${c.panel}" font-size="14" font-weight="700">+</text></g>` : '';
      h += tag + shape(e, g, sx, sy, c) + plus + '</g>';
    }
    // notes / formulas / tables in rows under the drawing
    const extra = els.filter(e => ['note', 'formula', 'table'].includes(e.type));
    if (extra.length) {
      const W = Math.max(out.width || 600, 600);
      let x = 24, y = (out.height || 0) + 8, rowH = 0;
      for (const e of extra) {
        const s = asideSize(e);
        if (x > 24 && x + s.w > W) { x = 24; y += rowH + 16; rowH = 0; }
        h += `<g class="el" data-id="${e.id}">${aside(e, s, x, y, c)}</g>`;
        x += s.w + 20; rowH = Math.max(rowH, s.h);
      }
    }
    return h;
  };
})();
