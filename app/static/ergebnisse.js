// Spielzettel: schnelle Eingabe, Einfügen einer ganzen Runde, Summe und ein Entwurf, der Neuladen übersteht
const form = document.querySelector('#sheet'), key = form.dataset.draft, cells = [...form.querySelectorAll('.sheet input')], hint = form.querySelector('#sheet-hint');
// Handy und kleines Tablet: eigenes Tastenfeld statt der Bildschirmtastatur, die den halben Zettel verdeckt
const pad = form.querySelector('.keypad'), tap = matchMedia('(pointer: coarse) and (max-width: 960px)').matches;
let at;
const mark = c => {
  at = c;
  for (const x of cells) x.closest('li').classList.toggle('now', x === c);
  pad.querySelector('output').textContent = `Bahn ${cells.indexOf(c) + 1}`;
};
const changed = () => {
  if (tap) for (const c of cells) c.closest('li').classList.toggle('ace', c.value === '1');
  const played = cells.filter(c => c.value);
  form.querySelector('[data-sum]').textContent = played.length ? `${played.reduce((n, c) => n + +c.value, 0)} auf ${played.length} von ${cells.length} Bahnen` : '';
  try { if (key) localStorage.setItem(key, JSON.stringify(Object.fromEntries(new FormData(form)))); } catch { /* Speicher voll oder gesperrt */ }
};
const go = c => {
  if (tap && cells.includes(c) && !cells.includes(document.activeElement)) { mark(c); c.closest('li').scrollIntoView({ block: 'nearest' }); }       // Tastenfeld: ohne Fokus, sonst blendet das Handy Markierung und Menü ein
  else { c?.focus(); c?.select?.(); }
};
/** Zahl löschen; ist die Bahn leer, die davor. */
const back = c => { const x = c.value ? c : cells[cells.indexOf(c) - 1]; if (x) { x.value = ''; go(x); changed(); } };
/** Weiter zur nächsten leeren Bahn; sind alle gefüllt, zum Speichern. */
const onward = c => go(cells.slice(cells.indexOf(c) + 1).find(x => !x.value) || cells.find(x => !x.value) || form.querySelector('.btn.primary'));

if (key) {
  try { for (const [name, value] of Object.entries(JSON.parse(localStorage.getItem(key)) || {})) if (form.elements[name]) form.elements[name].value = value; } catch { /* Speicher gesperrt */ }
}
form.addEventListener('input', e => {
  if (cells.includes(e.target)) {
    const digit = e.target.value.slice(-1);
    e.target.value = /[1-7]/.test(digit) ? digit : '';
    if (e.target.value) onward(e.target);
  }
  changed();
});
form.addEventListener('focusin', e => { if (!cells.includes(e.target)) return; if (tap) mark(e.target); else e.target.select(); });
form.addEventListener('keydown', e => {
  const i = cells.indexOf(e.target), step = { ArrowRight: 1, ArrowDown: 1, Enter: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
  if (i < 0 || e.ctrlKey || e.metaKey || e.altKey) return;
  if (step) { e.preventDefault(); if (e.key === 'Enter' && i === cells.length - 1) onward(e.target); else go(cells[i + step]); }
  else if (e.key === 'Backspace' && !e.target.value && i) { e.preventDefault(); back(e.target); }
});
form.addEventListener('paste', e => {
  const i = cells.indexOf(e.target), text = e.clipboardData.getData('text');
  if (i < 0) return;
  e.preventDefault();
  const all = text.match(/\d/g) || [], digits = all.slice(0, cells.length - i);
  if (!digits.length || /\p{L}/u.test(text) || digits.some(d => !/[1-7]/.test(d))) { hint.textContent = 'Nicht eingefügt: Erlaubt sind nur Zahlen von 1 bis 7, eine je Bahn.'; return; }
  digits.forEach((d, k) => { cells[i + k].value = d; });
  hint.textContent = `${digits.length} ${digits.length === 1 ? 'Bahn' : 'Bahnen'} eingefügt${all.length > digits.length ? `, ${all.length - digits.length} überzählige Zahlen weggelassen` : ''}.`;
  onward(cells[i + digits.length - 1]);
  changed();
});
if (tap) {
  form.classList.add('tap');
  pad.hidden = false;
  for (const c of cells) c.inputMode = 'none';
  mark(cells.find(c => !c.value) || cells[0]);
  pad.addEventListener('click', e => {
    const key = e.target.closest('button')?.value;
    if (key === undefined) return;
    if (cells.includes(document.activeElement)) document.activeElement.blur();
    if (key) { at.value = key; onward(at); changed(); } else back(at);
  });
}
changed();
if (matchMedia('(pointer: fine)').matches) go(cells.find(c => !c.value));
