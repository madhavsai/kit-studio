// Hands-free voice tutor over Gemini Live, the same way genaiapplied's Interview Room works
// (tron-landing-prototype/voice.js): the mic streams all the time, you just talk, and talking over
// the tutor interrupts it. The tutor drives the board with three tools: find_diagram, show_diagram, point.
// Uses index.html's globals: S, open, applyState, showDetail, search, stop, esc, $, LIB.

const GENAI_SDK = 'https://cdn.jsdelivr.net/npm/@google/genai@2.28.0/+esm';
const live = { session: null, ctx: null, stream: null, micNode: null, out: null, sources: [], playHead: 0,
               thinking: false, barge: false, loud: 0, preroll: [], closing: false, name: 'Nova', guideOpen: false };
const BARGE_LEVEL = 0.04, BARGE_CHUNKS = 4, PREROLL_CHUNKS = 10;

const MIC_WORKLET = `
class MicPCM extends AudioWorkletProcessor {
  constructor() { super(); this.step = sampleRate / 16000; this.t = 0; this.acc = 0; this.cnt = 0; this.out = new Int16Array(640); this.n = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) for (let i = 0; i < ch.length; i++) {
      this.acc += ch[i]; this.cnt++; this.t += 1;
      if (this.t >= this.step) {
        this.t -= this.step;
        const s = Math.max(-1, Math.min(1, this.acc / this.cnt)); this.acc = 0; this.cnt = 0;
        this.out[this.n++] = s < 0 ? s * 0x8000 : s * 0x7fff;
        if (this.n === this.out.length) { this.port.postMessage(this.out.buffer.slice(0)); this.n = 0; }
      }
    }
    return true;
  }
}
registerProcessor('mic-pcm', MicPCM);`;

const toB64 = buf => { const b = new Uint8Array(buf); let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); };
const fromB64 = str => { const s = atob(str), b = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i); return b.buffer; };

/* ---------------- status + transcript ---------------- */
function lState(state, text) {
  $('liveBtn').dataset.state = state;
  $('liveBtn').textContent = state === 'idle' ? '🎙 Talk to the tutor' : 'End conversation';
  $('liveStatus').textContent = text || '';
  $('liveStatus').dataset.state = state;
}
function addLine(who, text) {
  if (!text) return;
  const box = $('convo'), last = box.lastElementChild;
  const cls = who === 'you' ? 'you' : 'tut';
  if (last && last.classList.contains(cls) && (who === 'you' || live.guideOpen)) last.textContent = (last.textContent + text).replace(/\s+/g, ' ');
  else { const d = document.createElement('div'); d.className = cls; d.textContent = text.trimStart(); box.appendChild(d); }
  if (who !== 'you') live.guideOpen = true;
  box.scrollTop = 1e9;
}

/* ---------------- the board tools ---------------- */
const SHAPE_TYPES = new Set(['node', 'layer', 'tensor', 'op', 'neurons', 'matrix', 'sequence', 'group']);
function partsOf(d) {
  return d.elements.filter(e => SHAPE_TYPES.has(e.type)).map(n => ({ id: n.id, type: n.type, label: n.label || n.symbol, kind: n.kind || n.op, sub: n.sub || '',
    shape: n.shape, repeat: n.repeat, count: n.count, dims: n.dims, items: n.items, members: n.members,
    what: n.detail?.what, how: n.detail?.how, numbers: n.detail?.numbers, pitfalls: n.detail?.pitfalls,
    has_low_level_view: !!(S.view === 'overview' && S.topic.dives[n.id]) }));
}
function toolFind({ query }) {
  return { matches: search(query || '').slice(0, 3).map(({ x, s }) => ({ topic: x.topic, view: x.view, title: x.title, score: +s.toFixed(1) })) };
}
async function toolShow({ topic, view = 'overview', build = true }) {
  let t = LIB.find(x => x.id === topic);
  if (t && t.draft && view !== 'overview' && !t.dives[view]) {      // a zoom view still being drawn in the background?
    for (let i = 0; i < 12 && !t.dives[view] && (t.zoom_pending || i === 0); i++) {
      if (i) await new Promise(r => setTimeout(r, 2500));
      const r = await Promise.resolve(null).catch(() => null);
      if (r && r.ok) { addToLibrary(await r.json()); t = LIB.find(x => x.id === topic); }
    }
  }
  if (!t) return { error: `No topic "${topic}". Use an id from the catalogue or call find_diagram.` };
  if (view !== 'overview' && !t.dives[view]) return { error: `Topic ${topic} has no low-level view "${view}". Views: overview, ${Object.keys(t.dives).join(', ')}` };
  stop();
  open(topic, view);
  const d = S.diagram;
  const state = S.live = { revealed: new Set(build ? [] : d.elements.map(e => e.id)), hl: new Set() };
  applyState();
  // safety net: if the tutor talks without pointing, never leave the learner staring at an empty board
  if (build) setTimeout(() => {
    if (S.live === state && state.revealed.size === 0) { d.elements.forEach(e => state.revealed.add(e.id)); applyState(); }
  }, 3000);
  return { title: d.title, summary: d.summary, board: build ? 'empty: reveal parts with point() as you explain' : 'everything shown',
           parts: partsOf(d), notes: d.elements.filter(e => ['note', 'table', 'formula'].includes(e.type)).map(e => ({ id: e.id, type: e.type, text: e.text, columns: e.columns, rows: e.rows })),
           low_level_views: view === 'overview' ? Object.keys(t.dives) : [],
           zoom_view_coming: view === 'overview' && t.zoom_pending ? `a zoomed-in view of "${t.zoom_pending}" is being drawn` : undefined };
}
function toolPoint({ ids = [] }) {
  if (!S.diagram) return { error: 'Open a diagram with show_diagram first.' };
  if (!S.live) S.live = { revealed: new Set(S.diagram.elements.map(e => e.id)), hl: new Set() };
  const by = Object.fromEntries(S.diagram.elements.map(e => [e.id, e]));
  const known = ids.filter(id => by[id]), unknown = ids.filter(id => !by[id]);
  known.forEach(id => S.live.revealed.add(id));
  // connections and groups follow the parts they join
  for (const e of S.diagram.elements) {
    if (e.type === 'edge' && S.live.revealed.has(e.from) && S.live.revealed.has(e.to)) S.live.revealed.add(e.id);
    if (e.type === 'group' && e.members.some(m => S.live.revealed.has(m))) S.live.revealed.add(e.id);
  }
  S.live.hl = new Set(known);
  const firstNode = known.find(id => by[id].type === 'node');
  if (firstNode) { S.sel = null; showDetail(firstNode); }
  applyState();
  return unknown.length ? { shown: known, unknown_ids: unknown } : { shown: known };
}
function addToLibrary(entry) {
  const i = LIB.findIndex(t => t.id === entry.id);
  if (i >= 0) LIB[i] = entry; else LIB.push(entry);
  buildIndex(); renderTopics();
}
async function toolDraw({ title, question }) {
  stop();
  $('caption').textContent = `✏️ Sketching a new diagram: ${title || question}…`;
  $('summary').textContent = '';
  const res = await fetch('draw', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, question }) });
  const entry = await res.json().catch(() => ({}));
  if (!res.ok) { $('caption').textContent = 'Could not sketch that one.'; return { error: entry.detail || 'Drawing failed; explain it in words instead.' }; }
  addToLibrary(entry);
  return await toolShow({ topic: entry.id, view: 'overview', build: true });
}
async function runTool(fc) {
  const slow = fc.name === 'draw_diagram';
  live.thinking = !slow;                         // while it sketches you can still talk to it
  let response;
  try {
    response = fc.name === 'find_diagram' ? toolFind(fc.args || {})
      : fc.name === 'show_diagram' ? await toolShow(fc.args || {})
      : fc.name === 'draw_diagram' ? await toolDraw(fc.args || {})
      : fc.name === 'point' ? toolPoint(fc.args || {})
      : { error: 'Unknown tool.' };
  } catch (e) { response = { error: e.message || 'Tool failed.' }; }
  live.thinking = false;
  if (live.session) live.session.sendToolResponse({ functionResponses: [{ id: fc.id, name: fc.name, response }] });
}

/* ---------------- audio (as in the Interview Room) ---------------- */
const tutorSpeaking = () => live.ctx && live.playHead + 0.3 > live.ctx.currentTime;
function playChunk(b64) {
  const ctx = live.ctx; if (!ctx) return;
  const pcm = new Int16Array(fromB64(b64)), f = new Float32Array(pcm.length);
  for (let i = 0; i < pcm.length; i++) f[i] = pcm[i] / 32768;
  const buf = ctx.createBuffer(1, f.length, 24000); buf.copyToChannel(f, 0);
  const src = ctx.createBufferSource(); src.buffer = buf; src.connect(live.out);
  const at = Math.max(ctx.currentTime + 0.04, live.playHead); src.start(at); live.playHead = at + buf.duration;
  live.sources.push(src); src.onended = () => { live.sources = live.sources.filter(s => s !== src); };
}
function stopPlayback() {
  live.sources.forEach(s => { try { s.stop(); } catch (e) {} }); live.sources = [];
  if (live.ctx) live.playHead = live.ctx.currentTime - 1;
  endBarge();
}
function duck(on) { if (live.out && live.ctx) live.out.gain.setTargetAtTime(on ? 0.15 : 1, live.ctx.currentTime, 0.03); }
function endBarge() { live.barge = false; live.loud = 0; live.preroll = []; duck(false); }
function level(buf) { const s = new Int16Array(buf); let x = 0; for (let i = 0; i < s.length; i++) x += s[i] * s[i]; return Math.sqrt(x / s.length) / 32768; }
const pushMic = buf => live.session.sendRealtimeInput({ audio: { data: toB64(buf), mimeType: 'audio/pcm;rate=16000' } });
function sendMic(buf) {
  if (!live.session || live.thinking) return;
  if (tutorSpeaking() && !live.barge) {           // hold the mic back while it talks, until you clearly speak
    live.preroll.push(buf); if (live.preroll.length > PREROLL_CHUNKS) live.preroll.shift();
    live.loud = level(buf) > BARGE_LEVEL ? live.loud + 1 : 0;
    if (live.loud < BARGE_CHUNKS) return;
    live.barge = true; duck(true); lState('live', 'Listening…');
    live.preroll.forEach(pushMic); live.preroll = []; return;
  }
  pushMic(buf);
}
async function startAudio() {
  live.ctx = new AudioContext(); await live.ctx.resume();
  live.out = live.ctx.createGain(); live.out.connect(live.ctx.destination);
  live.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  const url = URL.createObjectURL(new Blob([MIC_WORKLET], { type: 'application/javascript' }));
  await live.ctx.audioWorklet.addModule(url); URL.revokeObjectURL(url);
  const src = live.ctx.createMediaStreamSource(live.stream);
  live.micNode = new AudioWorkletNode(live.ctx, 'mic-pcm'); live.micNode.port.onmessage = e => sendMic(e.data);
  const silent = live.ctx.createGain(); silent.gain.value = 0;
  src.connect(live.micNode); live.micNode.connect(silent); silent.connect(live.ctx.destination);
}

/* ---------------- session ---------------- */
function onMessage(msg) {
  if (msg.toolCall) (msg.toolCall.functionCalls || []).forEach(runTool);
  const sc = msg.serverContent; if (!sc) return;
  if (sc.interrupted) { stopPlayback(); live.guideOpen = false; lState('live', 'Listening…'); }
  let spoke = false;
  for (const p of (sc.modelTurn && sc.modelTurn.parts) || []) if (p.inlineData && p.inlineData.data) { playChunk(p.inlineData.data); spoke = true; }
  if (sc.outputTranscription) addLine('tut', sc.outputTranscription.text);
  if (sc.inputTranscription) { live.guideOpen = false; addLine('you', sc.inputTranscription.text); }
  if (spoke && !live.barge) lState('live', `${live.name} is talking. Just speak to interrupt.`);
  if (sc.turnComplete) { live.guideOpen = false; setTimeout(() => { if (live.session && !tutorSpeaking()) { endBarge(); lState('live', 'Listening…'); } }, 600); }
}
async function startLive() {
  stop();                                            // silence the recorded explainer
  lState('connecting', 'Connecting…');
  try {
    await startAudio();
    const [sdk, res] = await Promise.all([import(GENAI_SDK), fetch('token', { method: 'POST' })]);
    const tok = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(tok.detail || 'The voice service is unavailable.');
    live.name = tok.name || 'Nova';
    const ai = new sdk.GoogleGenAI({ apiKey: tok.token, httpOptions: { apiVersion: 'v1alpha' } });
    live.session = await ai.live.connect({ model: tok.model, config: {},
      callbacks: { onmessage: onMessage, onclose: e => { if (!live.closing) { endLive(); lState('idle', `Connection ended${e && e.reason ? ': ' + e.reason : ''}. Press to reconnect.`); } }, onerror: () => {} } });
    lState('live', `${live.name} is joining…`);
    const here = S.topic ? ` I'm looking at "${S.topic.title}"${S.view !== 'overview' ? ' (low-level view ' + S.view + ')' : ''}.` : '';
    live.session.sendRealtimeInput({ text: `Hi, I'm ready.${here}` });
  } catch (e) {
    await endLive();
    const denied = e && (e.name === 'NotAllowedError' || e.name === 'SecurityError');
    lState('idle', denied ? 'Microphone blocked: allow it in the address bar and try again.' : (e && e.message) || 'Could not start the voice tutor.');
  }
}
async function endLive() {
  live.closing = true;
  const s = live.session; live.session = null; try { if (s) s.close(); } catch (e) {}
  stopPlayback();
  if (live.stream) live.stream.getTracks().forEach(t => t.stop());
  if (live.micNode) live.micNode.port.onmessage = null;
  if (live.ctx) { try { await live.ctx.close(); } catch (e) {} }
  Object.assign(live, { ctx: null, stream: null, micNode: null, out: null, playHead: 0, thinking: false, guideOpen: false });
  live.closing = false;
}

$('liveBtn').addEventListener('click', async () => {
  if (live.session || $('liveBtn').dataset.state === 'connecting') { await endLive(); lState('idle', 'Conversation ended.'); }
  else startLive();
});
// typing still works: during a voice session the text goes to the tutor like speech
window.sendToLive = text => { if (!live.session) return false; stopPlayback(); addLine('you', text); live.session.sendRealtimeInput({ text }); return true; };
lState('idle', '');
