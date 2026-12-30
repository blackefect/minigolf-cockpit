// Abgeschickt: Der Knopf zeigt, dass etwas läuft, und nimmt keinen zweiten Klick an
document.addEventListener('submit', e => {
  if (e.defaultPrevented || !e.submitter) return;
  if (e.submitter.hasAttribute('aria-busy')) return e.preventDefault();
  e.submitter.setAttribute('aria-busy', 'true');
});
addEventListener('pageshow', () => document.querySelectorAll('.btn[aria-busy]').forEach(b => b.removeAttribute('aria-busy')));
