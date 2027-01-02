// Spielzettel: schnelle Eingabe, Einfügen einer ganzen Runde, Summe und ein Entwurf, der Neuladen übersteht
const form = document.querySelector('#sheet'), key = form.dataset.draft, table = form.querySelector('.team'), hint = form.querySelector('#sheet-hint');
// Die Felder in der Reihenfolge der Eingabe. Bei mehreren Spielern (Tabelle, Spalte je Spieler) ist sie wählbar
const rows = [...(table?.tBodies[0].rows || [])].map(r => [...r.querySelectorAll('input')]), names = [...form.querySelectorAll('.team thead [title]')].map(h => h.title), sums = [...form.querySelectorAll('.team output')];
const column = names.map((_, k) => rows.map(r => r[k]));
let cells = [...form.querySelectorAll('.sheet input')];
const lane = c => table ? rows.findIndex(r => r.includes(c)) : cells.indexOf(c);
const sort = () => { if (table) cells = form.elements.order.value === 'player' ? column.flat() : rows.flat(); };
// Handy und kleines Tablet: eigenes Tastenfeld statt der Bildschirmtastatur, die den halben Zettel verdeckt
const pad = form.querySelector('.keypad'), tap = matchMedia('(pointer: coarse) and (max-width: 960px)').matches;
let at;
const mark = c => {
  at = c;
  for (const x of cells) x.closest('li, td').classList.toggle('now', x === c);
  pad.querySelector('output').textContent = `Bahn ${lane(c) + 1}${table ? ` · ${names[rows[lane(c)].indexOf(c)]}` : ''}`;
};
const changed = () => {
  if (tap) for (const c of cells) c.closest('li, td').classList.toggle('ace', c.value === '1');
  const played = cells.filter(c => c.value);
  form.querySelector('[data-sum]').textContent = !played.length ? '' : table ? `${played.length} von ${cells.length} eingetragen` : `${played.reduce((n, c) => n + +c.value, 0)} auf ${played.length} von ${cells.length} Bahnen`;
  sums.forEach((o, k) => { o.textContent = column[k].reduce((n, c) => n + +c.value, 0) || ''; });
  try { if (key) localStorage.setItem(key, JSON.stringify(Object.fromEntries(new FormData(form)))); } catch { /* Speicher voll oder gesperrt */ }
};
const go = c => {
  if (tap && cells.includes(c) && !cells.includes(document.activeElement)) { mark(c); c.closest('label').scrollIntoView({ block: 'nearest' }); }       // Tastenfeld: ohne Fokus, sonst blendet das Handy Markierung und Menü ein
  else { c?.focus(); c?.select?.(); }
};
/** Zahl löschen; ist die Bahn leer, die davor. */
const back = c => { const x = c.value ? c : cells[cells.indexOf(c) - 1]; if (x) { x.value = ''; go(x); changed(); } };
/** Weiter zur nächsten leeren Bahn; sind alle gefüllt, zum Speichern. */
const onward = c => go(cells.slice(cells.indexOf(c) + 1).find(x => !x.value) || cells.find(x => !x.value) || form.querySelector('.btn.primary'));

if (key) {
  try { for (const [name, value] of Object.entries(JSON.parse(localStorage.getItem(key)) || {})) if (form.elements[name]) form.elements[name].value = value; } catch { /* Speicher gesperrt */ }
}
sort();
form.addEventListener('input', e => {
  if (e.target.name === 'order') { sort(); if (tap) mark(cells.find(c => !c.value) || cells[0]); }
  if (cells.includes(e.target)) {
    const digit = e.target.value.slice(-1);
    e.target.value = /[1-7]/.test(digit) ? digit : '';
    if (e.target.value) onward(e.target);
  }
  changed();
});
form.addEventListener('focusin', e => { if (!cells.includes(e.target)) return; if (tap) mark(e.target); else e.target.select(); });
form.addEventListener('keydown', e => {
  const i = cells.indexOf(e.target), up = { ArrowDown: 1, ArrowUp: -1 }[e.key], step = { ArrowRight: 1, ArrowDown: 1, Enter: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
  if (i < 0 || e.ctrlKey || e.metaKey || e.altKey) return;
  if (table && e.key.startsWith('Arrow')) { e.preventDefault(); const y = lane(e.target), x = rows[y].indexOf(e.target); go(up ? rows[y + up]?.[x] : rows[y][x + step]); }
  else if (step) { e.preventDefault(); if (e.key === 'Enter' && i === cells.length - 1) onward(e.target); else go(cells[i + step]); }
  else if (e.key === 'Backspace' && !e.target.value && i) { e.preventDefault(); back(e.target); }
});
form.addEventListener('paste', e => {
  const all = column.find(k => k.includes(e.target)) || cells, i = all.indexOf(e.target), text = e.clipboardData.getData('text');
  if (i < 0) return;
  e.preventDefault();
  const found = text.match(/\d/g) || [], digits = found.slice(0, all.length - i);
  if (!digits.length || /\p{L}/u.test(text) || digits.some(d => !/[1-7]/.test(d))) { hint.textContent = 'Nicht eingefügt: Erlaubt sind nur Zahlen von 1 bis 7, eine je Bahn.'; return; }
  digits.forEach((d, k) => { all[i + k].value = d; });
  hint.textContent = `${digits.length} ${digits.length === 1 ? 'Bahn' : 'Bahnen'} eingefügt${found.length > digits.length ? `, ${found.length - digits.length} überzählige Zahlen weggelassen` : ''}.`;
  onward(all[i + digits.length - 1]);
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
