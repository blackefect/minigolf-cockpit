// Bahnnummern auf den eigenen Lageplan setzen
import { node } from './plan-lib.js';
const svg = document.querySelector('.map'), form = document.querySelector('#map-form'), select = form.elements.nr, places = JSON.parse(form.elements.places.value);
function draw() {
  svg.querySelector('.signs').replaceChildren(...Object.entries(places).map(([nr, [x, y]]) =>
    node('g', { class: 'sign' + (nr === select.value ? ' now' : '') }, node('rect', { x: x - 28, y: y - 28, width: 56, height: 56 }), Object.assign(node('text', { x, y: y + 14 }), { textContent: nr }))));
  form.elements.places.value = JSON.stringify(places);
}
svg.addEventListener('click', e => {
  const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
  places[select.value] = [Math.round(p.x), Math.round(p.y)];
  if (select.selectedIndex < select.options.length - 1) select.selectedIndex++;
  draw();
});
select.addEventListener('change', draw);
document.querySelector('[data-do=clear]').addEventListener('click', () => { delete places[select.value]; draw(); });
draw();
