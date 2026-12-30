// Bahn ansehen: Lauf hervorheben, Ball rollen
import { draftKey, dropDraft, readDraft, roll } from './plan-lib.js';
const svg = document.querySelector('.stage svg'), runs = JSON.parse(svg.dataset.runs), button = document.querySelector('[data-do=roll]');
const picks = [...document.querySelectorAll('[name=run]')];
let stop = null;

// Ein gespeicherter Entwurf hat seinen Zweck erfüllt
const draft = readDraft(draftKey(svg));
if (draft?.sent && draft.version < +svg.dataset.version) dropDraft(draftKey(svg));

const current = () => +(picks.find(p => p.checked)?.value ?? 0);
function show() {
  svg.querySelectorAll('.run').forEach(g => g.classList.toggle('dim', picks.length > 1 && +g.dataset.run !== current()));
  const g = svg.querySelector(`.run[data-run="${current()}"]`);
  if (g) g.parentNode.append(g);
}
if (button) {
  document.querySelector('.tools').hidden = false;
  picks.forEach(p => p.addEventListener('change', () => { stop?.(); show(); }));
  button.addEventListener('click', () => {
    if (stop) return stop();
    show();
    const group = svg.querySelector(`.run[data-run="${current()}"]`) || svg.querySelector('.ink');
    button.textContent = 'Anhalten';
    stop = roll(runs[current()], group, +svg.dataset.w * 2, () => { stop = null; button.textContent = 'Ball rollen'; });
  });
}
