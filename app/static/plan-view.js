// Bahn ansehen: ganze Bahn oder Lochplan, Lauf hervorheben, Ball rollen
import { draftKey, dropDraft, readDraft, roll } from './plan-lib.js';
const parts = [...document.querySelectorAll('.part')], first = parts[0].querySelector('.stage svg'), choices = document.querySelectorAll('[name=part]');

// Ein gespeicherter Entwurf hat seinen Zweck erfüllt
const draft = readDraft(draftKey(first));
if (draft?.sent && draft.version < +first.dataset.version) dropDraft(draftKey(first));

const halts = parts.map(part => {
  const svg = part.querySelector('.stage svg'), runs = JSON.parse(svg.dataset.runs), button = part.querySelector('[data-do=roll]'), picks = [...part.querySelectorAll('.tools input')];
  let stop = null;
  const current = () => +(picks.find(p => p.checked)?.value ?? 0);
  function show() {
    svg.querySelectorAll('.run').forEach(g => g.classList.toggle('dim', picks.length > 1 && +g.dataset.run !== current()));
    const g = svg.querySelector(`.run[data-run="${current()}"]`);
    if (g) g.parentNode.append(g);
  }
  if (button) {
    part.querySelector('.tools').hidden = false;
    picks.forEach(p => p.addEventListener('change', () => { stop?.(); show(); }));
    button.addEventListener('click', () => {
      if (stop) return stop();
      show();
      const shift = svg.querySelector(`.run[data-run="${current()}"]`)?.getAttribute('transform');
      button.textContent = 'Anhalten';
      stop = roll(runs[current()], svg, () => { stop = null; button.textContent = 'Ball rollen'; }, shift);
    });
  }
  return () => stop?.();
});

function change(name) {
  halts.forEach(halt => halt());
  parts.forEach(p => { p.hidden = p.dataset.part !== name; });
  choices.forEach(c => { c.checked = c.value === name; });
  const hash = name === 'target' ? '#lochplan' : '';
  if (location.hash !== hash) history.replaceState(null, '', location.pathname + location.search + hash);
  document.querySelectorAll('a[href]').forEach(a => { if (/\/bahn\/\d+(\/bearbeiten)?$/.test(a.pathname)) a.hash = hash; });      // Blättern und Bearbeiten bleiben in der Ansicht
}
document.querySelector('.parts').hidden = false;
choices.forEach(c => c.addEventListener('change', () => change(c.value)));
change(location.hash === '#lochplan' ? 'target' : 'runs');
