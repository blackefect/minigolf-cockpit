// PDF-Import: Bahnen auf den Seiten markieren. areas: [Seite, Bahn, x, y, Breite, Höhe], in Tausendsteln der Seitenbreite
import { node } from './plan-lib.js';
const form = document.querySelector('#import-form'), pages = [...form.querySelectorAll('.pages > li')], max = +form.dataset.max, row = document.querySelector('#area').content.firstElementChild;
const areas = JSON.parse(form.elements.areas.value), turns = JSON.parse(form.elements.turns.value);    // turns: Vierteldrehungen je Seite
let last = Math.max(0, ...areas.map(a => a[1])), start = null;          // start: [Seite, x, y] der ersten Ecke

const frame = (x1, y1, x2, y2) => [Math.min(x1, x2), Math.min(y1, y2), Math.abs(x1 - x2), Math.abs(y1 - y2)].map(Math.round);
const whole = page => [0, 0, 1000, +pages[page].dataset.height];
const box = ([x, y, width, height], cls) => node('rect', { x, y, width, height, class: cls });

function nextNumber() {
  const used = new Set(areas.map(a => a[1]));
  for (let n = last + 1; n <= max; n++) if (!used.has(n)) return n;
  for (let n = 1; n < last; n++) if (!used.has(n)) return n;
}
function add(page, rect) {
  const nr = nextNumber();
  if (nr) areas.push([page, last = nr, ...rect]);
}
function turn(page) {                                                    // eine Vierteldrehung nach rechts, die Rahmen drehen sich mit
  const li = pages[page], img = li.querySelector('img'), high = +li.dataset.height, k = 1000 / high, now = Math.round(1000 * k);
  for (const a of areas) if (a[0] === page) a.splice(2, 4, ...[high - a[3] - a[5], a[2], a[5], a[4]].map(v => Math.round(v * k)));
  turns[page] = (turns[page] + 1) % 4;
  const src = new URL(img.src);
  src.searchParams.set('gedreht', turns[page]);
  img.src = src;
  img.height = li.dataset.height = now;
  li.querySelector('svg').setAttribute('viewBox', `0 0 1000 ${now}`);
  start = null;
}
function store() {
  form.elements.areas.value = JSON.stringify(areas);
  form.elements.turns.value = JSON.stringify(turns);
  document.querySelector('#marked').value = areas.length === 1 ? '1 Bahn markiert' : areas.length + ' Bahnen markiert';
}
function marks() {
  pages.forEach((li, page) => {
    const mine = areas.filter(a => a[0] === page);
    li.querySelector('svg').replaceChildren(...mine.flatMap(a => [box(a.slice(2), 'area'), Object.assign(node('text', { x: a[2] + 14, y: a[3] + 50 }), { textContent: a[1] || '' })]),
      ...(start?.[0] === page ? [node('circle', { cx: start[1], cy: start[2], r: 10 })] : []));
  });
  store();
}
function draw() {
  pages.forEach((li, page) => {
    li.querySelector('ul').replaceChildren(...areas.filter(a => a[0] === page).map(a => {
      const r = row.cloneNode(true), input = r.querySelector('input'), remove = r.querySelector('button'), label = () => remove.setAttribute('aria-label', `Bahn ${a[1]} entfernen`);
      input.value = a[1];
      input.addEventListener('change', () => { a[1] = last = Math.round(+input.value); label(); marks(); });
      label();
      remove.addEventListener('click', () => { areas.splice(areas.indexOf(a), 1); last = a[1] - 1; draw(); li.querySelector('[data-do=page]').focus(); });
      return r;
    }));
  });
  marks();
}
pages.forEach((li, page) => {
  const svg = li.querySelector('svg');
  const at = e => {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    return [Math.min(Math.max(p.x, 0), 1000), Math.min(Math.max(p.y, 0), +li.dataset.height)];
  };
  const begin = e => { start = [page, ...at(e)]; draw(); };
  svg.addEventListener('pointerdown', e => { if (e.pointerType === 'mouse' && !e.button && start?.[0] !== page) begin(e); });
  svg.addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse' || start?.[0] !== page) return;
    svg.querySelector('.now')?.remove();
    svg.append(box(frame(start[1], start[2], ...at(e)), 'now'));
  });
  svg.addEventListener('click', e => {
    if (start?.[0] !== page) return begin(e);
    const rect = frame(start[1], start[2], ...at(e));
    if (rect[2] < 20 || rect[3] < 20) return;                            // noch dieselbe Ecke
    start = null;
    add(page, rect);
    draw();
  });
  li.querySelector('[data-do=turn]').addEventListener('click', () => { turn(page); draw(); });
  li.querySelector('[data-do=page]').addEventListener('click', () => { start = null; add(page, whole(page)); draw(); });
});
document.querySelector('[data-do=all]')?.addEventListener('click', () => {
  areas.length = last = 0;
  start = null;
  pages.forEach((_, page) => add(page, whole(page)));
  draw();
});
document.querySelector('[data-do=turn-all]')?.addEventListener('click', () => { pages.forEach((_, page) => turn(page)); draw(); });
addEventListener('keydown', e => { if (e.key === 'Escape' && start) { start = null; draw(); } });
draw();
