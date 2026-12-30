// Spielzettel: Summe je Spieler und ein Entwurf, der Neuladen übersteht
const form = document.querySelector('#sheet'), key = form.dataset.draft;
const sum = () => form.querySelectorAll('[data-sum]').forEach(o => {
  o.textContent = [...form.querySelectorAll(`[data-player="${o.dataset.sum}"]`)].reduce((n, i) => n + (+i.value || 0), 0) || '–';
});
if (key) {
  try { for (const [name, value] of Object.entries(JSON.parse(localStorage.getItem(key)) || {})) if (form.elements[name]) form.elements[name].value = value; } catch { /* Speicher gesperrt */ }
}
form.addEventListener('input', () => {
  sum();
  try { if (key) localStorage.setItem(key, JSON.stringify(Object.fromEntries(new FormData(form)))); } catch { /* Speicher voll oder gesperrt */ }
});
sum();
