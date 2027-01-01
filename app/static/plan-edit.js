// Plan einer Bahn bearbeiten: Läufe mit Punkten, Skizze, Ablegepunkte. Aufbau der Daten: siehe pistenplaene/plan.py
import { at, curves, dist, draftKey, dropDraft, node, path, readDraft, roll } from './plan-lib.js';

const $ = q => document.querySelector(q), form = $('#plan-form'), svg = $('.stage svg'), layer = svg.querySelector('.ink');
const el = form.elements, H = +svg.dataset.height, W = +svg.dataset.w, FIRST = JSON.parse(svg.dataset.first), HOLE = JSON.parse(svg.dataset.hole), KEY = draftKey(svg);
const FIELDS = ['name', 'text', 'ablegen', 'richtung', 'baelle', 'temperatur', 'quelle'], COLORS = [...document.querySelectorAll('[name=r_farbe]')].map(r => r.value);
const INKS = { r: '#C8201A', b: '#1553C0', s: '#16201B' };

// part: Gezeigt und bearbeitet wird die ganze Bahn (runs) oder der Lochplan (target)
let S = { part: 'runs', runs: JSON.parse(el.runs.value), target: JSON.parse(el.target.value), drawing: JSON.parse(el.drawing.value) };
let cur = 0, point = -1, mode = 'e', fresh = [], kinds = [], base = 0, tail = null, joined = false, hover = null, sketch = null, pen = 1, zoom = 1, mx = 500, my = H / 2, px = 1, stop = null, creating = false;
let past = [], future = [], lastKey = '', lastAt = 0, timer = null;
const BACK = JSON.parse(svg.dataset.back), SPOT = JSON.parse(svg.dataset.spot), END = HOLE || FIRST.at(-1).slice(0, 2);
const all = () => S[S.part], box = () => S.part === 'target' ? BACK : [0, 0, 1000, H], run = () => all()[cur], clamp = (v, a, b) => Math.min(Math.max(v, a), b), round = v => Math.round(v * 10) / 10;

/* ---------- Ändern, Rückgängig, Entwurf ---------- */
function commit(key = '') {                         // vor jeder Änderung; Tippen im selben Feld ist ein Schritt
  stop?.();
  const now = Date.now();
  if (!key || key !== lastKey || now - lastAt > 4000 || future.length) { past.push(JSON.stringify(S)); if (past.length > 150) past.shift(); }
  lastKey = key; lastAt = now; future = [];
}
function step(from, to) {
  if (!from.length) return;
  const { part } = S;
  stop?.(); to.push(JSON.stringify(S)); S = JSON.parse(from.pop()); lastKey = '';
  cur = clamp(cur, 0, Math.max(all().length - 1, 0)); point = -1; changed(); if (part !== S.part) view(); else refresh();
}
function changed() {
  el.runs.value = JSON.stringify(S.runs); el.target.value = JSON.stringify(S.target); el.drawing.value = JSON.stringify(S.drawing);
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
  const r = svg.getBoundingClientRect(), B = box(), s = Math.min(r.width / B[2], r.height / B[3]) * zoom || 1, w = r.width / s, h = r.height / s;
  px = 1 / s;
  mx = w >= B[2] ? B[0] + B[2] / 2 : clamp(mx, B[0] + w / 2, B[0] + B[2] - w / 2); my = h >= B[3] ? B[1] + B[3] / 2 : clamp(my, B[1] + h / 2, B[1] + B[3] - h / 2);
  svg.setAttribute('viewBox', [mx - w / 2, my - h / 2, w, h].map(v => v.toFixed(2)).join(' '));
}
const where = e => { const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse()); return [p.x, p.y]; };
/** Hier darf die Linie eines Laufs beginnen: an seinen Ablegepunkten, ohne solche am Abschlag (wie starts() in plan.py). null: überall, im Lochplan und auf Fotos. */
function starts(r = run()) {
  if (S.part === 'target' || !SPOT) return null;
  const [x, y, dx, dy, k] = SPOT;
  return r.abl.length ? r.abl.map(inField).map(([u, v]) => [round(x + k * (v * dx - u * dy)), round(y + k * (v * dy + u * dx))]) : [FIRST[0].slice(0, 2)];
}
const nearest = (list, q) => list.reduce((a, b) => dist(b, q) < dist(a, q) ? b : a);
function settle(r) { const s = starts(r); if (s) [r.p[0][0], r.p[0][1]] = nearest(s, r.p[0]); }      // Linie an ihren Ablegepunkt
function place(q, last, first) {                    // innerhalb der Fläche; der Anfang rastet am Ablegepunkt ein, das Ende im Loch
  const s = first && starts(), B = box();
  if (s) return [...nearest(s, q)];
  if (last && HOLE && dist(q, HOLE) < Math.max(14 * px, 12)) return [...HOLE];
  return [round(clamp(q[0], B[0], B[0] + B[2])), round(clamp(q[1], B[1], B[1] + B[3]))];
}
function draw() {
  fit();
  const w = W * Math.max(1 / zoom, .4) * Math.max(.4, box()[2] / 1000), out = [];
  const line = (d, color, width, cls = '') => node('g', { class: cls }, node('path', { class: 'halo', d, 'stroke-width': width * 1.6 }), node('path', { class: 'line', d, stroke: color, 'stroke-width': width }));
  const area = (r, cls = '') => { if (r.zone?.length) out.push(node('path', { class: 'zone ' + cls, d: 'M' + r.zone.map(q => q.join(' ')).join('L') + 'Z', fill: r.farbe, stroke: r.farbe, 'stroke-width': w * .5 })); };
  for (const e of sketch && mode === 's' ? [...S.drawing, sketch] : S.drawing)
    out.push(e.t === 'p' ? node('circle', { cx: e.p[0][0], cy: e.p[0][1], r: 24, fill: INKS[e.c] }) : node('path', { class: 'sketch', d: 'M' + e.p.map(q => q.join(' ')).join('L'), stroke: INKS[e.c], 'stroke-width': W }));
  all().forEach((r, i) => { if (i !== cur) area(r, 'run dim'), out.push(line(path(r.p), r.farbe, w * .8, 'run dim')); });
  const r = run();
  if (r) area(r);
  if (sketch && mode === 'z') area({ zone: sketch.p, farbe: creating ? free() : r.farbe });
  if (r && r.abl.length && 'en'.includes(mode)) starts()?.forEach(q => out.push(node('circle', { class: 'start', cx: q[0], cy: q[1], r: 5 * px, 'stroke-width': 1.5 * px })));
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
  document.querySelectorAll('.stage [data-part], .panel [data-part]').forEach(n => { n.hidden = n.dataset.part !== S.part; }); document.querySelectorAll('[name=part]').forEach(n => { n.checked = n.value === S.part; });
  const r = run(), inner = r && point > 0 && point < r.p.length - 1;
  $('[data-do=undo]').disabled = mode === 'n' ? fresh.length <= base : 'tz'.includes(mode) || !past.length; $('[data-do=redo]').disabled = 'ntz'.includes(mode) || !future.length;
  $('[data-do=out]').disabled = $('[data-do=whole]').disabled = zoom === 1; $('[data-do=in]').disabled = zoom >= 10 || mode === 'r';
  document.querySelectorAll('[data-for]').forEach(n => { n.hidden = !n.dataset.for.split(' ').includes(mode) || (!r && mode === 'e'); });
  $('[data-do=back]').disabled = fresh.length <= base; $('[data-for=n] [data-do=done]').disabled = fresh.length <= Math.max(base, 1); $('[name=corner][value="2"]').parentNode.hidden = !inner; $('[data-do=roll]').disabled = !r || 'ntz'.includes(mode);
  for (const k of ['sketch', 'add', 'spot', 'area']) $(`[data-do=${k}]`).disabled = 'nstz'.includes(mode);
  $('[data-do=nozone]').disabled = !r?.zone?.length; $('[data-do=zone]').textContent = r?.zone?.length ? 'Bereich neu zeichnen' : 'Bereich zeichnen';
  $('[data-do=forth]').disabled = cur < 1; $('[data-do=behind]').disabled = cur >= all().length - 1; $('[data-do=empty]').disabled = !S.drawing.length;
  $('.where').textContent = r ? (point < 0 ? `${r.p.length} Punkte` : `Punkt ${point + 1} von ${r.p.length}`) : '';
  $('[data-do=remove]').hidden = $('[data-do=onward]').hidden = !inner; $('[data-do=straight]').disabled = !r || r.p.length < 3;
  document.querySelectorAll('[name=corner]').forEach(q => { q.checked = +q.value === (inner ? r.p[point][2] : pen); });      // ohne Punkt: gilt für den nächsten
  $('.help').textContent = !r && mode === 'e' && S.part === 'target' ? 'Lege mit „+ Punkt“ fest, wo der Ball liegt, oder umrande mit „+ Bereich“ eine Fläche. Dann ziehst du die Linie ins Loch zurecht.' : !r && mode === 'e' ? 'Lege mit „Neuer Lauf“ den ersten Lauf an. Seine Linie ziehst du dann zurecht.' : {
    e: inner ? ['Bogen: Der Ball läuft rund durch den Punkt.', 'Gerade: Der Ball läuft gerade bis zum Punkt und prallt dort ab.', 'Übergang: Der Ball kommt gerade an und läuft ohne Knick als Bogen weiter, oder umgekehrt.'][r.p[point][2]]
      : point === 0 && starts() ? 'Die Linie beginnt nur an einem Ablegepunkt. Neue Punkte setzt du unten bei „Ablegen“.'
      : pen ? 'Zieh an der Linie: Sie knickt dort wie an einer Bande und bleibt dazwischen gerade.' : 'Zieh an der Linie: Sie läuft als Bogen durch den neuen Punkt.',
    n: (fresh.length ? `Tippe, wohin die Linie als Nächstes ${pen ? 'gerade' : 'im Bogen'} läuft. ` : 'Tippe zuerst auf einen Ablegepunkt. ') + 'So oft du willst. ' + (tail ? 'Bei „Fertig“ geht es von dort ins Loch.' : HOLE ? 'Am Loch ist sie fertig.' : 'Zum Schluss „Fertig“.'),
    t: 'Tippe auf die Stelle, an der der Ball liegt.', z: 'Umrande den Bereich mit Finger oder Maus in einem Zug.',
    s: 'Zeichne frei mit Finger oder Maus, zum Beispiel Hindernisse auf einem Foto.' }[mode] ?? '';
}
const field = $('.spots').dataset, inField = q => [clamp(q[0], -field.x, +field.x), clamp(q[1], -field.y, +field.y)];      // Abschlagfeld, siehe FIELDS in plan.py
function panel() {
  const r = run();
  $('#run-list').replaceChildren(...all().map((q, i) => {
    const label = document.createElement('label'), input = Object.assign(document.createElement('input'), { type: 'radio', name: 'run', value: i, checked: i === cur }), span = document.createElement('span');
    span.append(node('svg', { class: 'dot line-dot', viewBox: '0 0 26 10', 'aria-hidden': 'true' }, node('rect', { width: 26, height: 10, rx: 5, fill: q.farbe })), q.name || 'Ohne Namen'); label.append(input, span);
    return label;
  }));
  $('.panel').hidden = !r; $('.panel h2').textContent = S.part === 'runs' ? 'Dieser Lauf' : r?.zone?.length ? 'Dieser Bereich' : 'Dieser Punkt';
  if (!r) return;
  FIELDS.forEach(k => { const v = r[k] ?? ''; if (el['r_' + k].value !== v) el['r_' + k].value = v; });
  el.r_dauer.value = r.dauer; el.r_zeigen.checked = r.zeigen; el.r_mehr.value = more(r);
  document.querySelectorAll('[name=r_farbe]').forEach(q => { q.checked = q.value === r.farbe; q.disabled = all().length <= COLORS.length && all().some(o => o !== r && o.farbe === q.value); });
  $('.spots g').replaceChildren(...r.abl.map(inField).map(q => node('circle', { cx: q[0] * 24, cy: -q[1] * 24, r: 7.5 })));
}
function refresh() { panel(); draw(); buttons(); }
function setMode(m) {
  sketch = null;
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
  if (mode === 'z') { sketch = { p: [place(q)] }; drag.kind = 'sketch'; }
  else if (mode === 's') { sketch = { t: 'f', c: 's', p: [place(q).map(Math.round)] }; drag.kind = 'sketch'; }
  else if (mode === 'e' && t.point !== undefined) { point = +t.point; const p = run().p[point]; Object.assign(drag, { kind: 'point', dx: p[0] - q[0], dy: p[1] - q[1] }); draw(); buttons(); }
  else if (mode === 'e' && t.track !== undefined && drag.touch) drag.track = [+t.track, q];     // Finger: Tippen setzt einen Punkt, vergrößert verschiebt Wischen den Ausschnitt
  else if (mode === 'e' && t.track !== undefined) pull(+t.track, q);
});
svg.addEventListener('pointermove', e => {
  if (mode === 'n' && !fingers.size && e.pointerType === 'mouse') { hover = place(where(e), fresh.length > 0, !fresh.length); draw(); return; }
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
  if (drag.kind === 'sketch') { const p = mode === 'z' ? place(q) : place(q).map(Math.round); if (dist(sketch.p.at(-1), p) >= (mode === 'z' ? 4 : 8) && sketch.p.length < 300) sketch.p.push(p); draw(); }
  else if (drag.kind === 'point') {
    if (!drag.moved && !drag.added) commit();
    const p = run().p, n = place([q[0] + drag.dx, q[1] + drag.dy], point === p.length - 1, point === 0);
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
  if (d.kind === 'sketch' && mode === 'z') { const p = sketch?.p ?? []; sketch = null; if (e.type === 'pointerup') return enclose(p); }
  else if (d.kind === 'sketch') { if (sketch?.p.length > 1 && e.type === 'pointerup') { commit(); S.drawing = [...S.drawing, sketch]; changed(); } sketch = null; }
  else if (d.kind === 'area' && (!d.moved || (mode === 'n' && zoom === 1)) && e.type === 'pointerup') {
    if (mode === 't') return create(place(where(e)));
    if (mode === 'n') {
      const q = place(where(e), fresh.length > 0, !fresh.length);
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
  if (e.key === 'Escape') { if ('ntz'.includes(mode)) return actions.cancel(); point = -1; }
  else if (p && move && point === 0 && starts()) {                     // von Ablegepunkt zu Ablegepunkt
    const s = starts(), i = s.findIndex(q => dist(q, p) < .2), n = s[(i + (move[0] + move[1] > 0 ? 1 : s.length - 1)) % s.length];
    if (s.length > 1) { commit(); p[0] = n[0]; p[1] = n[1]; changed(); }
  } else if (p && move) { commit('move' + cur + point); const n = place([p[0] + move[0] * (e.shiftKey ? 10 : 1), p[1] + move[1] * (e.shiftKey ? 10 : 1)]); p[0] = n[0]; p[1] = n[1]; changed(); }
  else if (mode === 't' && e.key === 'Enter') create(place([mx, my]));                       // ohne Maus: in die Mitte, dann mit den Pfeiltasten weiter
  else if (p && (e.key === 'Delete' || e.key === 'Backspace')) removePoint();
  else return;
  e.preventDefault(); draw(); buttons();
});
document.addEventListener('keydown', e => {
  if (!(e.ctrlKey || e.metaKey) || e.target.closest('input:not([type=radio],[type=checkbox]), textarea')) return;
  const k = e.key.toLowerCase();
  if (k === 'z' || k === 'y') { e.preventDefault(); k === 'y' || e.shiftKey ? actions.redo() : actions.undo(); }
});

/* ---------- Lochplan ---------- */
function create(q, zone = []) {                     // neuer Punkt oder Bereich, von dort gerade ins Loch
  const count = all().filter(r => !!r.zone.length === !!zone.length).length + 1;
  commit();
  all().push({ ...blank(), name: (zone.length ? 'Bereich ' : 'Punkt ') + count, dauer: 2, p: [[...q, 1], [...END, 1]], zone });
  cur = all().length - 1; changed(); setMode('e'); panel();
}
function enclose(p) {                               // Umriss fertig; die Linie beginnt in seiner Mitte
  const x = p.map(q => q[0]), y = p.map(q => q[1]), size = Math.max(Math.max(...x) - Math.min(...x), Math.max(...y) - Math.min(...y));
  if (p.length < 4 || size < 12) { draw(); return; }
  let a = 0, cx = 0, cy = 0;
  p.forEach((q, i) => { const n = p[(i + 1) % p.length], f = q[0] * n[1] - n[0] * q[1]; a += f; cx += (q[0] + n[0]) * f; cy += (q[1] + n[1]) * f; });
  const mid = place(Math.abs(a) > 1 ? [cx / a / 3, cy / a / 3] : p[0]);
  if (creating) return create(mid, p);
  commit(); run().zone = p; [run().p[0][0], run().p[0][1]] = mid; changed(); setMode('e'); panel();
}
function show(part) {
  if (mode !== 'e') setMode('e');
  stop?.(); S.part = part; cur = 0; point = -1; view();
  history.replaceState(null, '', location.pathname + location.search + (part === 'target' ? '#lochplan' : ''));
}
function view() { const B = box(); zoom = 1; svg.style.aspectRatio = `${B[2]} / ${B[3]}`; refresh(); }

/* ---------- Bedienung ---------- */
const blank = () => ({ name: '', farbe: free(), zeigen: true, text: '', ablegen: '', abl: [], richtung: '', baelle: '', temperatur: '', mehr: [], quelle: '', dauer: 5 });
const free = () => COLORS.find(c => !all().some(r => r.farbe === c)) || COLORS[0];
const swap = d => { commit(); [all()[cur], all()[cur + d]] = [all()[cur + d], all()[cur]]; cur += d; changed(); refresh(); };
const actions = {
  undo: () => { if (mode !== 'n') step(past, future); else if (fresh.length > base) actions.back(); }, redo: () => { if (mode !== 'n') step(future, past); },
  in: () => zoomTo(zoom * 1.6), out: () => zoomTo(zoom / 1.6), whole: () => zoomTo(1),
  prev: () => { const n = run().p.length; point = (Math.max(point, 0) + n - 1) % n; draw(); buttons(); }, next: () => { point = (point + 1) % run().p.length; draw(); buttons(); },
  remove: removePoint, straight: () => { commit(); const p = run().p; run().p = [p[0], p.at(-1)]; point = -1; changed(); draw(); buttons(); },
  fresh: () => {                                    // steht der Anfang schon fest, geht es dort gleich los
    const s = S.part === 'target' ? [run().p[0]] : starts();
    setMode('n');
    if (s?.length === 1) { fresh = [[s[0][0], s[0][1], 1]]; kinds = [1]; base = 1; draw(); buttons(); }
  },
  spot: () => setMode('t'), area: () => { creating = true; setMode('z'); }, zone: () => { creating = false; setMode('z'); }, nozone: () => { commit(); run().zone = []; changed(); refresh(); },
  sketch: () => setMode('s'), done: () => setMode('e'), append, onward: () => onward(point), cancel: () => { fresh = []; setMode('e'); }, back: () => { fresh.pop(); kinds.pop(); if (fresh.length > 1) fresh.at(-1)[2] = 1; draw(); buttons(); },
  copy: () => { commit(); all().splice(cur + 1, 0, { ...structuredClone(run()), name: (run().name + ' (Kopie)').slice(0, 80), farbe: free() }); cur++; point = -1; changed(); refresh(); },
  forth: () => swap(-1), behind: () => swap(1),
  empty: () => { commit(); S.drawing = []; changed(); draw(); buttons(); },
  add: () => {
    commit();
    all().push({ ...blank(), name: 'Lauf ' + (all().length + 1), p: structuredClone(FIRST) });
    cur = all().length - 1; fresh = []; mode = 'e'; point = -1; changed(); refresh();
  },
  drop: () => { commit(); all().splice(cur, 1); cur = Math.max(0, cur - 1); fresh = []; sketch = null; if ('ntz'.includes(mode)) mode = 'e'; point = -1; changed(); refresh(); },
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
  if (name === 'part') show(value);
  else if (name === 'run') { if ('ntz'.includes(mode)) setMode('e'); stop?.(); cur = +value; point = -1; refresh(); $(`[name=run][value="${cur}"]`).focus(); }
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
  if (key === 'ball' && r && [...e.target.list.options].some(o => o.value === e.target.value)) {       // aus der Vorschlagsliste gewählt
    commit(); r.baelle = [r.baelle.trimEnd(), e.target.value].filter(Boolean).join('\n'); e.target.value = ''; changed(); refresh();
    return;
  }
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
  settle(r);
  changed(); refresh();
});
form.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches('input')) e.preventDefault(); });   // Enter im Feld soll nicht speichern
form.addEventListener('submit', () => { if (mode === 'n') setMode('e'); el.runs.value = JSON.stringify(S.runs); el.target.value = JSON.stringify(S.target); keep(true); });
addEventListener('resize', draw);

/* ---------- Start ---------- */
const draft = readDraft(KEY);
if ('dirty' in form.dataset) { dirty(); keep(); }
else if (draft && draft.bg === svg.dataset.bg && JSON.stringify([draft.runs, draft.target ?? S.target, draft.drawing, draft.notes, draft.name]) !== JSON.stringify([S.runs, S.target, S.drawing, el.notes.value, el.lane_name.value])) {
  const box = $('.draft'); box.hidden = false;
  box.querySelector('span').textContent = `Vom ${new Date(draft.at).toLocaleString('de-DE', { dateStyle: 'medium', timeStyle: 'short' })} liegt auf diesem Gerät ein Entwurf, der nicht gespeichert wurde.` + (draft.version < +el.version.value ? ' Seitdem hat jemand die Bahn geändert.' : '');
  actions.load = () => { commit(); S = { part: S.part, runs: draft.runs, target: draft.target ?? S.target, drawing: draft.drawing }; el.notes.value = draft.notes; el.lane_name.value = draft.name; cur = 0; box.hidden = true; changed(); refresh(); };
  actions.discard = () => { dropDraft(KEY); box.hidden = true; };
}
S.runs.forEach(settle);                             // ältere Linien, die noch frei begonnen haben
if (location.hash === '#lochplan') S.part = 'target';
document.querySelectorAll('.needs-js').forEach(n => { n.hidden = false; });
view();
