// Kurven und Darstellung der Läufe, wie in pistenplaene/plan.py
export const node = (name, attrs = {}, ...kids) => {
  const n = document.createElementNS('http://www.w3.org/2000/svg', name);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  n.append(...kids);
  return n;
};
export const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Kubischer Spline durch P als Bézierstücke [Anfang, Griff, Griff, Ende]. start und end: Richtung an den Enden, sonst laufen sie frei aus. */
function spline(P, start, end) {
  const k = P.length, h = [], m = P.map(() => [0, 0]), out = [];
  for (let i = 0; i < k - 1; i++) h.push(Math.max(dist(P[i], P[i + 1]), 1e-3));
  for (const c of [0, 1]) {
    const s = h.map((q, i) => (P[i + 1][c] - P[i][c]) / q), u = [], v = [];
    const rows = P.map((_, i) => i === 0 ? (start ? [0, 2 * h[0], h[0], 6 * (s[0] - start[c])] : [0, 1, 0, 0])      // je Punkt: links, Mitte, rechts, Ergebnis
      : i === k - 1 ? (end ? [h[i - 1], 2 * h[i - 1], 0, 6 * (end[c] - s[i - 1])] : [0, 1, 0, 0])
      : [h[i - 1], 2 * (h[i - 1] + h[i]), h[i], 6 * (s[i] - s[i - 1])]);
    rows.forEach(([a, b, r, e], i) => { const d = b - (i ? a * u[i - 1] : 0); v.push((e - (i ? a * v[i - 1] : 0)) / d); u.push(r / d); });
    for (let i = k - 1; i >= 0; i--) m[i][c] = v[i] - (i < k - 1 ? u[i] * m[i + 1][c] : 0);
  }
  for (let i = 0; i < k - 1; i++) {
    const A = P[i], B = P[i + 1], q = h[i] ** 2 / 18;
    out.push([A, [0, 1].map(c => A[c] + (B[c] - A[c]) / 3 - q * (2 * m[i][c] + m[i + 1][c])), [0, 1].map(c => B[c] - (B[c] - A[c]) / 3 - q * (m[i][c] + 2 * m[i + 1][c])), B]);
  }
  return out;
}
const toward = (a, b) => { const d = dist(a, b); return d > 1e-3 ? [(b[0] - a[0]) / d, (b[1] - a[1]) / d] : null; };
/** Ein Bézierstück je Punktpaar, dazu ob es zu einem Bogen gehört (c.bent). Art der Punkte p[2]: 0 Bogen, 1 Knick, 2 Übergang zwischen Gerade und Bogen. */
export function curves(p) {
  const ends = [0], out = [];
  for (let i = 1; i < p.length; i++) if (p[i][2] || i === p.length - 1) ends.push(i);
  const parts = ends.slice(1).map((b, k) => p.slice(ends[k], b + 1));
  let bent = false;
  parts.forEach((P, k) => {
    const joins = k > 0 && p[ends[k]][2] === 2, now = P.length > 2 || (joins && !bent), last = out.at(-1), next = p[ends[k + 1]][2] === 2 && parts[k + 1];
    const made = spline(P, now && joins ? toward(last[2], last[3]) : null, now && next && next.length === 2 ? toward(...next) : null);
    made.forEach(c => { c.bent = now; });
    out.push(...made); bent = now;
  });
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
    corner[X.length - 1] = run.p[i + 1][2] === 1;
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
/** Lässt eine Kugel über die Linie laufen, das Loch liegt dabei über der Linie; liefert eine Funktion zum Abbrechen. shift: Versatz der Linie. */
export function roll(run, svg, done, shift = '') {
  const { X, t } = timing(run), end = X.length - 1, hole = JSON.parse(svg.dataset.hole);
  const r = Math.max(+svg.dataset.w * 1.1, 3.5 / svg.getScreenCTM().a);                      // auch am Handy noch zu erkennen
  const ball = node('circle', { class: 'ball', r, 'stroke-width': r * .25 }), top = node('g', { class: 'rolling' });
  if (hole) top.append(node('circle', { class: 'goal', cx: hole[0], cy: hole[1], r: svg.dataset.bg ? r * 1.4 : 38, 'stroke-width': r * .4 }));
  top.append(node('g', shift ? { transform: shift } : {}, ball));
  const put = q => { ball.setAttribute('cx', q[0]); ball.setAttribute('cy', q[1]); };
  let frame, wait, start = null, i = 0;
  const stop = () => { cancelAnimationFrame(frame); clearTimeout(wait); top.remove(); done(); };
  const step = now => {
    start ??= now;
    const q = (now - start) / 1000;
    if (q >= t[end]) { put(X[end]); wait = setTimeout(stop, 600); return; }
    while (i < end - 1 && t[i + 1] < q) i++;
    const u = Math.min(1, Math.max(0, (q - t[i]) / Math.max(t[i + 1] - t[i], 1e-6)));
    put([0, 1].map(c => X[i][c] + (X[i + 1][c] - X[i][c]) * u));
    frame = requestAnimationFrame(step);
  };
  put(X[0]); svg.append(top);
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { put(X[end]); wait = setTimeout(stop, 1500); }
  else frame = requestAnimationFrame(step);
  return stop;
}
export const draftKey = svg => 'pistenplan:' + svg.dataset.lane;
export function readDraft(key) { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } }
export function dropDraft(key) { try { localStorage.removeItem(key); } catch { /* kein Speicher */ } }
