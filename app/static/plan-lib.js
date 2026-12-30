// Kurven und Darstellung der Läufe, wie in pistenplaene/plan.py
export const node = (name, attrs = {}, ...kids) => {
  const n = document.createElementNS('http://www.w3.org/2000/svg', name);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  n.append(...kids);
  return n;
};
export const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Natürlicher kubischer Spline durch P als Bézierstücke [Anfang, Griff, Griff, Ende]. */
function spline(P) {
  const k = P.length, h = [], m = P.map(() => [0, 0]), out = [];
  for (let i = 0; i < k - 1; i++) h.push(Math.max(dist(P[i], P[i + 1]), 1e-3));
  for (const c of [0, 1]) {
    const d = [], r = [];
    for (let i = 1; i < k - 1; i++) {
      let a = 2 * (h[i - 1] + h[i]), b = 6 * ((P[i + 1][c] - P[i][c]) / h[i] - (P[i][c] - P[i - 1][c]) / h[i - 1]);
      if (i > 1) { const w = h[i - 1] / d.at(-1); a -= w * h[i - 1]; b -= w * r.at(-1); }
      d.push(a); r.push(b);
    }
    for (let i = k - 2; i > 0; i--) m[i][c] = (r[i - 1] - (i < k - 2 ? h[i] * m[i + 1][c] : 0)) / d[i - 1];
  }
  for (let i = 0; i < k - 1; i++) {
    const A = P[i], B = P[i + 1], q = h[i] ** 2 / 18;
    out.push([A, [0, 1].map(c => A[c] + (B[c] - A[c]) / 3 - q * (2 * m[i][c] + m[i + 1][c])), [0, 1].map(c => B[c] - (B[c] - A[c]) / 3 - q * (m[i][c] + 2 * m[i + 1][c])), B]);
  }
  return out;
}
/** Ein Bézierstück je Punktpaar; an Banden (p[2]) knickt die Linie. */
export function curves(p) {
  const out = [];
  for (let i = 1, a = 0; i < p.length; i++) if (p[i][2] || i === p.length - 1) { out.push(...spline(p.slice(a, i + 1))); a = i; }
  return out;
}
export const at = (s, t) => [0, 1].map(c => (1 - t) ** 3 * s[0][c] + 3 * (1 - t) ** 2 * t * s[1][c] + 3 * (1 - t) * t * t * s[2][c] + t ** 3 * s[3][c]);
export function path(p) {
  const c = curves(p), f = q => q[0].toFixed(1) + ' ' + q[1].toFixed(1);
  return 'M' + f(c[0][0]) + c.map(s => 'C' + s.slice(1).map(f).join(' ')).join('');
}

/** Ort des Balls über die Zeit: gleichmäßig langsamer, an jeder Bande ein Verlust, insgesamt so lang wie angegeben. */
function timing(run) {
  const X = [run.p[0]], corner = [], s = [0];
  curves(run.p).forEach((c, i) => {
    for (let j = 1; j <= 24; j++) { X.push(at(c, j / 24)); s.push(s.at(-1) + dist(X.at(-1), X.at(-2)) * .65); }
    corner[X.length - 1] = !!run.p[i + 1][2];
  });
  const t = X.map(() => 0);
  let v = 45;
  for (let i = X.length - 2; i >= 0; i--) {
    const d = s[i + 1] - s[i], w = Math.sqrt(v * v + 52 * d);
    t[i] = t[i + 1] - 2 * d / (v + w);
    v = corner[i] ? w / .8 : w;
  }
  const all = -t[0] || 1;
  return { X, t: t.map(q => (q + all) / all * run.dauer) };
}
/** Lässt eine Kugel über die Linie laufen; liefert eine Funktion zum Abbrechen. */
export function roll(run, group, r, done) {
  const { X, t } = timing(run), ball = node('circle', { class: 'ball', r }), end = X.length - 1;
  const put = q => { ball.setAttribute('cx', q[0]); ball.setAttribute('cy', q[1]); };
  let frame, wait, start = null, i = 0;
  const stop = () => { cancelAnimationFrame(frame); clearTimeout(wait); ball.remove(); done(); };
  const step = now => {
    start ??= now;
    const q = (now - start) / 1000;
    if (q >= t[end]) { put(X[end]); wait = setTimeout(stop, 600); return; }
    while (i < end - 1 && t[i + 1] < q) i++;
    const u = Math.min(1, Math.max(0, (q - t[i]) / Math.max(t[i + 1] - t[i], 1e-6)));
    put([0, 1].map(c => X[i][c] + (X[i + 1][c] - X[i][c]) * u));
    frame = requestAnimationFrame(step);
  };
  put(X[0]); group.append(ball);
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { put(X[end]); wait = setTimeout(stop, 1500); }
  else frame = requestAnimationFrame(step);
  return stop;
}
export const draftKey = svg => 'pistenplan:' + svg.dataset.lane;
export function readDraft(key) { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } }
export function dropDraft(key) { try { localStorage.removeItem(key); } catch { /* kein Speicher */ } }
