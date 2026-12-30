// Grafiken der Bahnen: Vorschau zeigt sofort, was gewählt ist. Ohne JavaScript funktioniert die Seite auch, dann ohne Vorschau.
const form = document.getElementById('arts'), heights = JSON.parse(form.dataset.heights);
const shape = document.getElementById('shape').content.querySelector('svg');

for (const select of form.querySelectorAll('select')) {
  const saved = [...select.options].find(o => o.defaultSelected)?.value ?? '';
  let shown = select.closest('li').querySelector('.plan');
  const before = shown;
  const show = () => {
    let next = before;                                  // unverändert: samt Linien
    if (select.value !== saved) {
      next = shape.cloneNode(true);
      if (select.value) {
        const h = heights[select.value], image = document.createElementNS('http://www.w3.org/2000/svg', 'image');
        for (const [k, v] of Object.entries({ href: `${form.dataset.files}${select.value}.svg`, width: 1000, height: h })) image.setAttribute(k, v);
        next.setAttribute('viewBox', `0 0 1000 ${h}`);
        next.replaceChildren(image);
      }
    }
    shown.replaceWith(next);
    shown = next;
  };
  select.addEventListener('change', show);
  if (select.value !== saved) show();                   // Zurück im Browser stellt die Auswahl wieder her
}
