// Plan einer Bahn bearbeiten: Läufe mit Punkten, Skizze, Ablegepunkte. Aufbau der Daten: siehe pistenplaene/plan.py
import { at, curves, dist, draftKey, dropDraft, node, path, readDraft, roll } from './plan-lib.js';

const $ = q => document.querySelector(q), form = $('#plan-form'), svg = $('.stage svg'), layer = svg.querySelector('.ink');
const el = form.elements, H = +svg.dataset.height, W = +svg.dataset.w, FIRST = JSON.parse(svg.dataset.first), HOLE = JSON.parse(svg.dataset.hole), KEY = draftKey(svg);
const FIELDS = ['name', 'text', 'ablegen', 'richtung', 'baelle', 'quelle'], COLORS = [...document.querySelectorAll('[name=r_farbe]')].map(r => r.value);
const INKS = { r: '#C8201A', b: '#1553C0', s: '#16201B' };

let S = { runs: JSON.parse(el.runs.value), drawing: JSON.parse(el.drawing.value) };
let cur = 0, point = -1, mode = 'e', fresh = [], kinds = [], base = 0, tail = null, joined = false, hover = null, sketch = null, pen = 1, zoom = 1, mx = 500, my = H / 2, px = 1, stop = null;
let past = [], future = [], lastKey = '', lastAt = 0, timer = null;
const run = () => S.runs[cur], clamp = (v, a, b) => Math.min(Math.max(v, a), b), round = v => Math.round(v * 10) / 10;

/* ---------- Ändern, Rückgängig, Entwurf ---------- */
function commit(key = '') {                         // vor jeder Änderung; Tippen im selben Feld ist ein Schritt
  stop?.();
  const now = Date.now();
  if (!key || key !== lastKey || now - lastAt > 4000 || future.length) { past.push(JSON.stringify(S)); if (past.length > 150) past.shift(); }
  lastKey = key; lastAt = now; future = [];
}
function step(from, to) {
  if (!from.length) return;
  stop?.(); to.push(JSON.stringify(S)); S = JSON.parse(from.pop()); lastKey = '';
  cur = clamp(cur, 0, Math.max(S.runs.length - 1, 0)); point = -1; changed(); refresh();
}
function changed() {
  el.runs.value = JSON.stringify(S.runs); el.drawing.value = JSON.stringify(S.drawing);
  dirty();
  clearTimeout(timer); timer = setTimeout(keep, 400);
}
function dirty() {                                  // ein neues Bild passt nur zum gespeicherten Stand
  $('.state').textContent = 'Noch nicht gespeichert';
  $('.when-dirty').hidden = false;
  document.querySelectorAll('#background button').forEach(b => { b.disabled = true; });
}
function keep(sent = false) {
  clearTimeout(timer);
  try { localStorage.setItem(KEY, JSON.stringify({ ...S, notes: el.notes.value, name: el.lane_name.value, bg: svg.dataset.bg, version: +el.version.value, at: Date.now(), sent })); } catch { /* Speicher voll oder gesperrt */ }
}

/* ---------- Zeichenfläche ---------- */
function fit() {
  const r = svg.getBoundingClientRect(), s = Math.min(r.width / 1000, r.height / H) * zoom || 1, w = r.width / s, h = r.height / s;
  px = 1 / s;
  mx = w >= 1000 ? 500 : clamp(mx, w / 2, 1000 - w / 2); my = h >= H ? H / 2 : clamp(my, h / 2, H - h / 2);
  svg.setAttribute('viewBox', [mx - w / 2, my - h / 2, w, h].map(v => v.toFixed(2)).join(' '));
}
const where = e => { const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse()); return [p.x, p.y]; };
function place(q, last) {                           // innerhalb der Fläche; das Ende rastet im Loch ein
  if (last && HOLE && dist(q, HOLE) < Math.max(14 * px, 12)) return [...HOLE];
  return [round(clamp(q[0], 0, 1000)), round(clamp(q[1], 0, H))];
}
function draw() {
  fit();
  const w = W * Math.max(1 / zoom, .4), out = [];
  const line = (d, color, width, cls = '') => node('g', { class: cls }, node('path', { class: 'halo', d, 'stroke-width': width * 1.6 }), node('path', { class: 'line', d, stroke: color, 'stroke-width': width }));
  for (const e of sketch ? [...S.drawing, sketch] : S.drawing)
    out.push(e.t === 'p' ? node('circle', { cx: e.p[0][0], cy: e.p[0][1], r: 24, fill: INKS[e.c] }) : node('path', { class: 'sketch', d: 'M' + e.p.map(q => q.join(' ')).join('L'), stroke: INKS[e.c], 'stroke-width': W }));
  S.runs.forEach((r, i) => { if (i !== cur) out.push(line(path(r.p), r.farbe, w * .8, 'run dim')); });
  const r = run();
  if (r && mode === 'n') {
    out.push(line(path(r.p), r.farbe, w * .8, 'run dim'));
    const way = hover && fresh.length ? extended(hover)[0] : fresh;
    if (way.length > 1) out.push(line(path(way), r.farbe, w, 'run'));
    fresh.forEach(q => out.push(node('circle', { class: 'knob', cx: q[0], cy: q[1], r: 7 * px, fill: r.farbe, stroke: '#fff', 'stroke-width': 2 * px })));
  } else if (r) {
    out.push(line(path(r.p), r.farbe, w, 'run now'));
    if (mode === 'e') {
      const f = q => q[0] + ' ' + q[1];
      curves(r.p).forEach((c, i) => out.push(node('path', { class: 'hit track', 'data-track': i, d: `M${f(c[0])}C${c.slice(1).map(f).join(' ')}`, 'stroke-width': 24 * px })));
      r.p.forEach((q, i) => {
        if (i === point) out.push(node('circle', { class: 'chosen', cx: q[0], cy: q[1], r: 13 * px }));
        out.push(node('circle', { class: 'knob', cx: q[0], cy: q[1], r: 8 * px, fill: q[2] ? r.farbe : '#fff', stroke: q[2] ? '#fff' : r.farbe, 'stroke-width': 2.5 * px }), node('circle', { class: 'hit', 'data-point': i, cx: q[0], cy: q[1], r: 17 * px }));
      });
    }
  }
  layer.replaceChildren(...out);
}
function zoomTo(z, q) {                             // q bleibt an seinem Platz
  if (mode === 'r') return;
  z = clamp(z, 1, 10);
  const c = q || run()?.p[point] || [mx, my];
  mx = q ? c[0] + (mx - c[0]) * zoom / z : c[0]; my = q ? c[1] + (my - c[1]) * zoom / z : c[1]; zoom = z < 1.03 ? 1 : z;
  draw(); buttons();
}

/* ---------- Knöpfe und Felder ---------- */
const more = r => r.mehr.map(m => m.k ? m.k + ': ' + m.v : m.v).join('\n');
function buttons() {
  const r = run(), inner = r && point > 0 && point < r.p.length - 1;
  $('[data-do=undo]').disabled = mode === 'n' ? fresh.length <= base : !past.length; $('[data-do=redo]').disabled = mode === 'n' || !future.length;
  $('[data-do=out]').disabled = $('[data-do=whole]').disabled = zoom === 1; $('[data-do=in]').disabled = zoom >= 10 || mode === 'r';
  document.querySelectorAll('[data-for]').forEach(n => { n.hidden = !n.dataset.for.split(' ').includes(mode) || (!r && mode === 'e'); });
  $('[data-do=back]').disabled = fresh.length <= base; $('[data-for=n] [data-do=done]').disabled = fresh.length <= Math.max(base, 1); $('[name=corner][value="2"]').parentNode.hidden = !inner; $('[data-do=roll]').disabled = !r || mode === 'n'; $('[data-do=sketch]').disabled = $('[data-do=add]').disabled = mode === 'n' || mode === 's';
  $('[data-do=forth]').disabled = cur < 1; $('[data-do=behind]').disabled = cur >= S.runs.length - 1; $('[data-do=empty]').disabled = !S.drawing.length;
  $('.where').textContent = r ? (point < 0 ? `${r.p.length} Punkte` : `Punkt ${point + 1} von ${r.p.length}`) : '';
  $('[data-do=remove]').hidden = $('[data-do=onward]').hidden = !inner; $('[data-do=straight]').disabled = !r || r.p.length < 3;
  document.querySelectorAll('[name=corner]').forEach(q => { q.checked = +q.value === (inner ? r.p[point][2] : pen); });      // ohne Punkt: gilt für den nächsten
  $('.help').textContent = !r && mode !== 's' ? 'Lege mit „Neuer Lauf“ den ersten Lauf an. Seine Linie ziehst du dann zurecht.' : {
    e: inner ? ['Bogen: Der Ball läuft rund durch den Punkt.', 'Gerade: Der Ball läuft gerade bis zum Punkt und prallt dort ab.', 'Übergang: Der Ball kommt gerade an und läuft ohne Knick als Bogen weiter, oder umgekehrt.'][r.p[point][2]]
      : pen ? 'Zieh an der Linie: Sie knickt dort wie an einer Bande und bleibt dazwischen gerade.' : 'Zieh an der Linie: Sie läuft als Bogen durch den neuen Punkt.',
    n: (fresh.length ? `Tippe, wohin die Linie als Nächstes ${pen ? 'gerade' : 'im Bogen'} läuft. ` : 'Tippe zuerst auf den Abschlag. ') + 'So oft du willst. ' + (tail ? 'Bei „Fertig“ geht es von dort ins Loch.' : HOLE ? 'Am Loch ist sie fertig.' : 'Zum Schluss „Fertig“.'),
    s: 'Zeichne frei mit Finger oder Maus, zum Beispiel Hindernisse auf einem Foto.' }[mode] ?? '';
}
const field = $('.spots').dataset, inField = q => [clamp(q[0], -field.x, +field.x), clamp(q[1], -field.y, +field.y)];      // Abschlagfeld, siehe FIELDS in plan.py
function panel() {
  const r = run();
  $('#run-list').replaceChildren(...S.runs.map((q, i) => {
    const label = document.createElement('label'), input = Object.assign(document.createElement('input'), { type: 'radio', name: 'run', value: i, checked: i === cur }), span = document.createElement('span');
    span.append(node('svg', { class: 'dot line-dot', viewBox: '0 0 26 10', 'aria-hidden': 'true' }, node('rect', { width: 26, height: 10, rx: 5, fill: q.farbe })), q.name || 'Ohne Namen'); label.append(input, span);
    return label;
  }));
  $('.panel').hidden = !r;
  if (!r) return;
  FIELDS.forEach(k => { if (el['r_' + k].value !== r[k]) el['r_' + k].value = r[k]; });
  el.r_dauer.value = r.dauer; el.r_zeigen.checked = r.zeigen; el.r_mehr.value = more(r);
  document.querySelectorAll('[name=r_farbe]').forEach(q => { q.checked = q.value === r.farbe; q.disabled = S.runs.length <= COLORS.length && S.runs.some(o => o !== r && o.farbe === q.value); });
  $('.spots g').replaceChildren(...r.abl.map(inField).map(q => node('circle', { cx: q[0] * 24, cy: -q[1] * 24, r: 7.5 })));
}
function refresh() { panel(); draw(); buttons(); }
function setMode(m) {
  if (mode === 'n' && fresh.length > Math.max(base, 1)) {
    if (tail && dist(fresh.at(-1), HOLE) >= .1) { const now = pen; pen = tail[1]; [fresh] = extended(tail[0]); pen = now; }
    commit(); run().p = fresh; changed(); }
  fresh = []; kinds = []; base = 0; tail = null; hover = null; mode = m; point = -1; stop?.(); draw(); buttons();
}
/** Die neue Linie samt q. kinds merkt je Stück, ob es gerade (1) oder ein Bogen (0) ist; daraus folgt die Art des Punkts dazwischen. */
function extended(q) {
  const way = fresh.map(o => [...o]), i = way.length - 1;
  if (i > 0) way[i][2] = kinds[i] === pen ? pen : i === 1 && pen ? 1 : 2;
  return [[...way, [...q, 1]], [...kinds, pen]];
}
/** Weiterzeichnen ab Punkt i. */
function onward(i, last = null) {
  const p = run().p, bent = curves(p).map(c => +!c.bent);
  setMode('n');
  fresh = structuredClone(p.slice(0, i + 1)); kinds = [1, ...bent.slice(0, i)]; base = i + 1; fresh[i][2] = 1; tail = last && [last.slice(0, 2), bent.at(-1)];
  if (i > 0 && !joined) { pen = 0; joined = true; }                  // beim ersten Mal Bogen, danach gilt die eigene Wahl
  draw(); buttons();
}
function append() {                                 // immer am Ende der Linie, nichts geht verloren: Das Stück ins Loch kommt danach wieder daran
  const p = run().p, n = p.length - 1, holed = HOLE && dist(p[n], HOLE) < .1;
  onward(holed ? n - 1 : n, holed ? p[n] : null);
}
function insert(i, q) {
  const c = curves(run().p)[i];
  let best = at(c, .5);
  for (let t = .004; t < 1; t += .004) { const o = at(c, t); if (dist(o, q) < dist(best, q)) best = o; }
  commit(); run().p.splice(i + 1, 0, [...best.map(round), pen]); point = i + 1; changed();
}
function pull(i, q) {                               // neuer Punkt auf der Linie, der gleich am Finger hängt
  insert(i, q);
  const p = run().p[point];
  Object.assign(drag, { kind: 'point', dx: p[0] - q[0], dy: p[1] - q[1], added: true, track: null }); draw(); buttons();
}
function removePoint() {
  const p = run()?.p;
  if (!p || point < 1 || point > p.length - 2) return;
  commit(); p.splice(point, 1); point = point < p.length - 1 ? point : -1; changed(); draw(); buttons();
}

/* ---------- Finger und Maus ---------- */
const fingers = new Map();
let drag = null;
const pinch = () => { const [a, b] = [...fingers.values()]; return { d: Math.max(dist(a, b), 1), x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2 }; };
svg.addEventListener('pointerdown', e => {
  if (e.pointerType === 'mouse' && e.button) return;
  fingers.set(e.pointerId, [e.clientX, e.clientY]);
  try { svg.setPointerCapture(e.pointerId); } catch { /* ohne Fang weiter */ }
  if (fingers.size === 2) { sketch = null; drag = { kind: 'pinch', ...pinch() }; draw(); return; }
  if (fingers.size > 2) return;
  const q = where(e), t = e.target.dataset ?? {};
  drag = { kind: 'area', x: e.clientX, y: e.clientY, mx, my, moved: false, touch: e.pointerType !== 'mouse' };
  if (mode === 's') { sketch = { t: 'f', c: 's', p: [place(q).map(Math.round)] }; drag.kind = 'sketch'; }
  else if (mode === 'e' && t.point !== undefined) { point = +t.point; const p = run().p[point]; Object.assign(drag, { kind: 'point', dx: p[0] - q[0], dy: p[1] - q[1] }); draw(); buttons(); }
  else if (mode === 'e' && t.track !== undefined && drag.touch) drag.track = [+t.track, q];     // Finger: Tippen setzt einen Punkt, vergrößert verschiebt Wischen den Ausschnitt
  else if (mode === 'e' && t.track !== undefined) pull(+t.track, q);
});
svg.addEventListener('pointermove', e => {
  if (mode === 'n' && !fingers.size && e.pointerType === 'mouse') { hover = place(where(e), fresh.length > 0); draw(); return; }
  if (!fingers.has(e.pointerId) || !drag) return;
  fingers.set(e.pointerId, [e.clientX, e.clientY]);
  if (drag.kind === 'pinch') {
    if (fingers.size < 2) return;
    const n = pinch(); mx -= (n.x - drag.x) * px; my -= (n.y - drag.y) * px; fit();
    zoomTo(zoom * n.d / drag.d, where({ clientX: n.x, clientY: n.y })); Object.assign(drag, n); return;
  }
  if (!drag.moved && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < (drag.touch ? 5 : 2) * (mode === 'n' ? 2 : 1)) return;
  const q = where(e);
  if (drag.track && zoom === 1) pull(...drag.track);       // die Linie selbst ziehen
  if (drag.kind === 'sketch') { const p = place(q).map(Math.round); if (dist(sketch.p.at(-1), p) >= 8) sketch.p.push(p); draw(); }
  else if (drag.kind === 'point') {
    if (!drag.moved && !drag.added) commit();
    const p = run().p, n = place([q[0] + drag.dx, q[1] + drag.dy], point === p.length - 1);
    p[point][0] = n[0]; p[point][1] = n[1]; changed(); draw();
  } else if (mode === 'n' && zoom === 1) { hover = place(q, fresh.length > 0); draw(); }      // ziehen zeigt das Stück, loslassen setzt es
  else if (zoom > 1) { mx = drag.mx - (e.clientX - drag.x) * px; my = drag.my - (e.clientY - drag.y) * px; draw(); }
  drag.moved = true;
});
function release(e) {
  if (!fingers.delete(e.pointerId) || !drag) return;
  const d = drag;
  if (d.kind === 'pinch') { if (!fingers.size) drag = null; return; }
  drag = null;
  if (d.kind === 'sketch') { if (sketch?.p.length > 1 && e.type === 'pointerup') { commit(); S.drawing = [...S.drawing, sketch]; changed(); } sketch = null; }
  else if (d.kind === 'area' && (!d.moved || (mode === 'n' && zoom === 1)) && e.type === 'pointerup') {
    if (mode === 'n') {
      const q = place(where(e), fresh.length > 0);
      hover = null;
      if (!fresh.length || dist(fresh.at(-1), q) > 3) [fresh, kinds] = extended(q);
      if (fresh.length > Math.max(base, 1) && HOLE && dist(q, HOLE) < .1) return setMode('e');
    } else if (d.track) insert(...d.track);
    else point = -1;
  }
  draw(); buttons();
}
svg.addEventListener('pointerup', release);
svg.addEventListener('pointercancel', release);
svg.addEventListener('pointerleave', () => { if (hover) { hover = null; draw(); } });
svg.addEventListener('wheel', e => { if (e.ctrlKey || e.metaKey) { e.preventDefault(); zoomTo(zoom * Math.exp(-e.deltaY * .004), where(e)); } }, { passive: false });
svg.addEventListener('keydown', e => {
  const p = mode === 'e' && run()?.p[point], move = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (e.key === 'Escape') { if (mode === 'n') return actions.cancel(); point = -1; }
  else if (p && move) { commit('move' + cur + point); const n = place([p[0] + move[0] * (e.shiftKey ? 10 : 1), p[1] + move[1] * (e.shiftKey ? 10 : 1)]); p[0] = n[0]; p[1] = n[1]; changed(); }
  else if (p && (e.key === 'Delete' || e.key === 'Backspace')) removePoint();
  else return;
  e.preventDefault(); draw(); buttons();
});
document.addEventListener('keydown', e => {
  if (!(e.ctrlKey || e.metaKey) || e.target.closest('input:not([type=radio],[type=checkbox]), textarea')) return;
  const k = e.key.toLowerCase();
  if (k === 'z' || k === 'y') { e.preventDefault(); k === 'y' || e.shiftKey ? actions.redo() : actions.undo(); }
});

/* ---------- Bedienung ---------- */
const free = () => COLORS.find(c => !S.runs.some(r => r.farbe === c)) || COLORS[0];
const swap = d => { commit(); [S.runs[cur], S.runs[cur + d]] = [S.runs[cur + d], S.runs[cur]]; cur += d; changed(); refresh(); };
const actions = {
  undo: () => { if (mode !== 'n') step(past, future); else if (fresh.length > base) actions.back(); }, redo: () => { if (mode !== 'n') step(future, past); },
  in: () => zoomTo(zoom * 1.6), out: () => zoomTo(zoom / 1.6), whole: () => zoomTo(1),
  prev: () => { const n = run().p.length; point = (Math.max(point, 0) + n - 1) % n; draw(); buttons(); }, next: () => { point = (point + 1) % run().p.length; draw(); buttons(); },
  remove: removePoint, straight: () => { commit(); const p = run().p; run().p = [p[0], p.at(-1)]; point = -1; changed(); draw(); buttons(); },
  fresh: () => setMode('n'), sketch: () => setMode('s'), done: () => setMode('e'), append, onward: () => onward(point), cancel: () => { fresh = []; setMode('e'); }, back: () => { fresh.pop(); kinds.pop(); if (fresh.length > 1) fresh.at(-1)[2] = 1; draw(); buttons(); },
  copy: () => { commit(); S.runs.splice(cur + 1, 0, { ...structuredClone(run()), name: (run().name + ' (Kopie)').slice(0, 80), farbe: free() }); cur++; point = -1; changed(); refresh(); },
  forth: () => swap(-1), behind: () => swap(1),
  empty: () => { commit(); S.drawing = []; changed(); draw(); buttons(); },
  add: () => {
    commit();
    S.runs.push({ name: 'Lauf ' + (S.runs.length + 1), farbe: free(), zeigen: true, text: '', ablegen: '', abl: [], richtung: '', baelle: '', mehr: [], quelle: '', dauer: 5, p: structuredClone(FIRST) });
    cur = S.runs.length - 1; fresh = []; mode = 'e'; point = -1; changed(); refresh();
  },
  drop: () => { commit(); S.runs.splice(cur, 1); cur = Math.max(0, cur - 1); fresh = []; if (mode === 'n') mode = 'e'; point = -1; changed(); refresh(); },
  roll: e => {
    if (stop) return stop();
    if (mode !== 'e') setMode('e');
    const b = e.target, view = [zoom, mx, my]; b.textContent = 'Anhalten'; mode = 'r'; zoom = 1; draw(); buttons();      // ganze Bahn, damit das Loch zu sehen ist
    stop = roll(run(), svg, () => { stop = null; mode = 'e'; [zoom, mx, my] = view; b.textContent = 'Ball rollen'; draw(); buttons(); });
  },
};
document.addEventListener('click', e => { const b = e.target.closest('[data-do]'); if (b) actions[b.dataset.do]?.(e); });
form.addEventListener('change', e => {
  const { name, value } = e.target;
  if (name === 'run') { if (mode === 'n') setMode('e'); stop?.(); cur = +value; point = -1; refresh(); $(`[name=run][value="${cur}"]`).focus(); }
  else if (name === 'corner') {
    if (value !== '2') pen = +value;
    if (point > 0 && point < run().p.length - 1) { commit(); run().p[point][2] = +value; changed(); }
    draw(); buttons();
  }
  else if (name === 'r_farbe') { commit(); run().farbe = value; changed(); refresh(); }
  else if (name === 'r_zeigen') { commit(); run().zeigen = e.target.checked; changed(); buttons(); }
});
form.addEventListener('input', e => {
  const key = e.target.name.replace(/^r_/, ''), r = run();
  if (['notes', 'lane_name'].includes(e.target.name)) return changed();
  if (!r || !e.target.name.startsWith('r_') || ['farbe', 'zeigen'].includes(key)) return;
  if (key === 'dauer') { const v = parseFloat(e.target.value); if (!(v >= .5 && v <= 60)) return; commit('f' + key + cur); r.dauer = v; }
  else {
    commit('f' + key + cur);
    if (key === 'mehr') r.mehr = e.target.value.split('\n').filter(l => l.trim()).slice(0, 30).map(l => { const i = l.indexOf(':'); return i > 0 && i <= 80 ? { k: l.slice(0, i).trim(), v: l.slice(i + 1).trim() } : { k: '', v: l.trim() }; });
    else r[key] = e.target.value;
  }
  changed(); buttons();
  if (key === 'name') $(`[name=run][value="${cur}"]`).nextSibling.lastChild.textContent = r.name || 'Ohne Namen';
});
$('.spots').addEventListener('click', e => {
  const o = new DOMPoint(e.clientX, e.clientY).matrixTransform(e.currentTarget.getScreenCTM().inverse());
  let q = [o.x / 24, -o.y / 24];
  const r = run(), near = r.abl.findIndex(o => dist(inField(o), q) < .4), l = Math.hypot(...q), round = ['kreis', 'ring'].includes(field.field);
  if (!round) q = inField(q);
  else if (l > field.x) q = q.map(v => v * field.x / l);
  q = q.map(v => Math.abs(v) < .18 ? 0 : Math.round(v * 100) / 100);
  if (near < 0 && r.abl.length >= 20) return;
  commit(); if (near >= 0) r.abl.splice(near, 1); else r.abl.push(q);
  changed(); panel(); buttons();
});
form.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches('input')) e.preventDefault(); });   // Enter im Feld soll nicht speichern
form.addEventListener('submit', () => { if (mode === 'n') setMode('e'); el.runs.value = JSON.stringify(S.runs); keep(true); });
addEventListener('resize', draw);

/* ---------- Start ---------- */
const draft = readDraft(KEY);
if ('dirty' in form.dataset) { dirty(); keep(); }
else if (draft && draft.bg === svg.dataset.bg && JSON.stringify([draft.runs, draft.drawing, draft.notes, draft.name]) !== JSON.stringify([S.runs, S.drawing, el.notes.value, el.lane_name.value])) {
  const box = $('.draft'); box.hidden = false;
  box.querySelector('span').textContent = `Vom ${new Date(draft.at).toLocaleString('de-DE', { dateStyle: 'medium', timeStyle: 'short' })} liegt auf diesem Gerät ein Entwurf, der nicht gespeichert wurde.` + (draft.version < +el.version.value ? ' Seitdem hat jemand die Bahn geändert.' : '');
  actions.load = () => { commit(); S = { runs: draft.runs, drawing: draft.drawing }; el.notes.value = draft.notes; el.lane_name.value = draft.name; cur = 0; box.hidden = true; changed(); refresh(); };
  actions.discard = () => { dropDraft(KEY); box.hidden = true; };
}
svg.style.aspectRatio = `1000 / ${H}`;
document.querySelectorAll('.needs-js').forEach(n => { n.hidden = false; });
refresh();
