// Zeichnen auf dem Plan einer Bahn. Ohne JavaScript bleibt die Seite benutzbar (Hinweise, Foto), nur das Zeichnen fehlt.
// Aufbau der Zeichnung und Darstellung: siehe pistenplaene.py
const form = document.querySelector('#plan-form'), svg = document.querySelector('.plan-edit svg'), layer = svg.querySelector('.ink');
const height = svg.viewBox.baseVal.height, undo = document.querySelector('[data-do=undo]'), clear = document.querySelector('[data-do=clear]');
let items = JSON.parse(form.elements.drawing.value || '[]'), history = [], tool = 'l', color = 'r', pointer = null, draft = null, dirty = false, sending = false;

const node = (name, attrs) => { const n = document.createElementNS('http://www.w3.org/2000/svg', name); for (const k in attrs) n.setAttribute(k, attrs[k]); return n; };
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

function path(e) {
  let d = 'M' + e.p.map(p => p.join(' ')).join('L');
  if (e.t === 'l') {
    const [[x0, y0], [x, y]] = e.p.slice(-2), a = Math.atan2(y - y0, x - x0);
    const [m, n] = [.5, -.5].map(s => Math.round(x - 55 * Math.cos(a + s)) + ' ' + Math.round(y - 55 * Math.sin(a + s)));
    d += `M${m}L${x} ${y}L${n}`;
  }
  return d;
}
function render() {
  layer.replaceChildren(...(draft ? [...items, draft] : items).flatMap(e => e.t === 'p'
    ? [node('circle', { class: 'dot ink-' + e.c, cx: e.p[0][0], cy: e.p[0][1], r: 24 })]
    : [node('path', { class: 'halo', d: path(e) }), node('path', { class: 'line ink-' + e.c, d: path(e) })]));
  form.elements.drawing.value = JSON.stringify(items);
  undo.disabled = !history.length; clear.disabled = !items.length;
}
function change(next) { history.push(items); items = next; dirty = true; }
function at(ev) {
  const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(svg.getScreenCTM().inverse());
  return [Math.min(Math.max(Math.round(p.x), 0), 1000), Math.min(Math.max(Math.round(p.y), 0), height)];
}

let base = null;      // Linie, an deren Ende weitergezeichnet wird
svg.addEventListener('pointerdown', ev => {
  if (pointer !== null || ev.button) return;
  ev.preventDefault(); pointer = ev.pointerId; svg.setPointerCapture(pointer);
  const p = at(ev);
  if (tool === 'p') { change([...items, { t: 'p', c: color, p: [p] }]); }
  else if (tool === 'l') {
    base = items.findLast(e => e.t === 'l' && e.c === color && dist(e.p.at(-1), p) < 60) || null;
    draft = { t: 'l', c: color, p: base ? [...base.p, p] : [p, p] };
  } else draft = { t: 'f', c: color, p: [p, p] };
  if (tool === 'p') render();
});
svg.addEventListener('pointermove', ev => {
  if (ev.pointerId !== pointer || !draft) return;
  const p = at(ev);
  if (draft.t === 'l') draft.p[draft.p.length - 1] = p;
  else if (dist(draft.p.at(-1), p) >= 8) draft.p.push(p);
  render();
});
function finish(ev, keep) {
  if (ev.pointerId !== pointer) return;
  if (draft && keep) {
    const p = draft.p, long = draft.t === 'l' ? dist(p.at(-2), p.at(-1)) >= 30 : p.length > 2;
    if (long) change([...items.filter(e => e !== base), draft]);      // ein bloßes Tippen zeichnet nichts
  }
  pointer = draft = base = null; render();
}
svg.addEventListener('pointerup', ev => finish(ev, true));
svg.addEventListener('pointercancel', ev => finish(ev, false));

undo.addEventListener('click', () => { items = history.pop(); render(); });
clear.addEventListener('click', () => { change([]); render(); });
document.querySelectorAll('[name=tool]').forEach(r => { r.addEventListener('change', () => { tool = r.value; }); if (r.checked) tool = r.value; });
document.querySelectorAll('[name=color]').forEach(r => { r.addEventListener('change', () => { color = r.value; }); if (r.checked) color = r.value; });

form.addEventListener('input', ev => { if (ev.target.name === 'notes') dirty = true; });
form.addEventListener('submit', () => { sending = true; });
addEventListener('beforeunload', ev => { if (dirty && !sending) ev.preventDefault(); });
document.querySelector('.tools').hidden = false;
render();
