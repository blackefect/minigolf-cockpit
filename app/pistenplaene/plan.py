"""Plan einer Bahn: Läufe, Skizze, Hintergrund, Lageplan. Ohne Datenbank und Web, damit Seite und PDF dasselbe zeichnen.

Zeichenfläche: immer 1000 breit, die Höhe folgt dem Hintergrund.
Lauf:   {name, farbe, zeigen, text, ablegen, abl, richtung, baelle, temperatur, mehr: [{k, v}], quelle, dauer, p: [[x, y, Art], ...]}
        Art 0 Bogen: glatte Kurve durch den Punkt, 1 Gerade: Knick wie an der Bande, 2 Übergang: von der Geraden ohne Knick in den Bogen (oder umgekehrt).
        abl sind Ablegepunkte im Abschlagfeld (siehe FIELDS): x nach rechts, y in Spielrichtung, beim Kreis ist 1 der Rand.
        temperatur (der Bälle) fehlt bei Läufen, die vor dieser Angabe gespeichert wurden.
        zone nur im Lochplan: Umriss des Bereichs [[x, y], ...], leer bei einem Punkt.
Lochplan: Liste wie die Läufe; die Linie beginnt, wo der Ball liegt. Gezeichnet wird er auf dem hinteren Teil der Bahn (back).
Skizze: Liste von {t: "f" Strich | "p" Punkt, c: Farbe, p: [[x, y], ...]}
Dieselben Kurven rechnet static/plan-lib.js im Browser.
"""
import io
import json
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

from app.accounts import Invalid

COLORS = {"#1C9412": "Grün", "#007FD0": "Blau", "#D8000F": "Rot", "#D6006E": "Pink", "#C96A00": "Orange", "#7A3FC2": "Violett", "#161D22": "Schwarz"}
INKS = {"r": "#C8201A", "b": "#1553C0", "s": "#16201B"}
TEXTS = ("text", "ablegen", "richtung", "baelle", "quelle")
MAX_PIXELS = 60_000_000
# Abschlagfeld je Art: Kreis (ring: mit äußerem Ring), Rechteck 50 × 40 cm oder Blech. x, y: wie weit Ablegepunkte reichen; front: so weit läuft das Blech nach vorn weiter
FIELDS = {"kreis": {"x": 1, "y": 1, "where": "in den Kreis"}, "ring": {"x": 1.42, "y": 1.42, "where": "in den Kreis"},
          "rechteck": {"x": 1.25, "y": 1, "where": "in das Rechteck"}, "blech": {"x": .6, "y": 1, "front": 1.9, "where": "auf den hinteren Teil des Blechs"}}
SHAPE = {"name": "Einfache Bahnform", "height": 2000, "tee": [500, 1770], "hole": [500, 480], "way": [], "ring": False, "spot": [500, 1770, 0, -1, 60], "back": [100, 60, 800, 1100]}

# Mitgelieferte Bahngrafiken: Schlüssel → {name, height, tee, hole, way, ring, spot, back}, siehe background(). Alle außer Kleincobigolf (cobigolf) zeichnet tools/bahnen.py nach der Norm.
ARTS = json.loads((Path(__file__).parent / "bahnen.json").read_text(encoding="utf-8"))


# --- Prüfen --------------------------------------------------------------------------------

def number(v, low, high):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError
    return round(min(max(v, low), high), 2)


def string(v, limit=4000):
    if not isinstance(v, str) or len(v) > limit or "\0" in v:
        raise ValueError
    return v.strip()


def clean_run(r, height, target=False):
    zone = [[number(x, 0, 1000), number(y, 0, height)] for x, y in r.get("zone") or []] if target else []
    if zone and not 3 <= len(zone) <= 300:
        raise ValueError
    p = [[number(q[0], 0, 1000), number(q[1], 0, height), 2 if q[2] == 2 else 1 if q[2] else 0] for q in r["p"]]
    if not 2 <= len(p) <= 300 or len(r["abl"]) > 20 or len(r["mehr"]) > 30:
        raise ValueError
    p[0][2] = p[-1][2] = 1
    color = r["farbe"].upper()
    return {"name": string(r["name"], 80), "farbe": color if color in COLORS else "", "zeigen": r["zeigen"] is not False, **{k: string(r[k]) for k in TEXTS}, "temperatur": string(r.get("temperatur", "")),
            "abl": [[number(x, -1.5, 1.5), number(y, -1.5, 1.5)] for x, y in r["abl"]],
            "mehr": [m for m in ({"k": string(m["k"], 80), "v": string(m["v"])} for m in r["mehr"]) if m["k"] or m["v"]],
            "dauer": number(r["dauer"], .5, 60), "p": p, **({"zone": zone} if target else {})}


def own_colors(runs):
    """Jeder Lauf bekommt eine eigene Farbe, solange die Farben reichen."""
    used = set()
    for r in runs:
        if not r["farbe"] or r["farbe"] in used:
            r["farbe"] = next((c for c in COLORS if c not in used and all(c != q["farbe"] for q in runs)), r["farbe"] or next(iter(COLORS)))
        used.add(r["farbe"])
    return runs


BROKEN = (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError)


def clean_runs(text, height, target=False):
    try:
        raw = json.loads(text or "[]")
        if not isinstance(raw, list) or len(raw) > 30:
            raise ValueError
        return own_colors([clean_run(r, height, target) for r in raw])
    except BROKEN:
        raise Invalid(f"{'Der Lochplan konnte' if target else 'Die Läufe konnten'} nicht gelesen werden. Bitte prüfe sehr lange Texte und versuche es noch einmal.")


def clean_drawing(text, height):
    try:
        raw = json.loads(text or "[]")
        out = [{"t": e["t"], "c": e["c"], "p": [[round(number(x, 0, 1000)), round(number(y, 0, height))] for x, y in e["p"]]} for e in raw]
        ok = isinstance(raw, list) and all(e["t"] in ("f", "p") and e["c"] in INKS and (len(e["p"]) == 1 if e["t"] == "p" else len(e["p"]) > 1) for e in out)
    except BROKEN:
        ok = False
    if not ok:
        raise Invalid("Die Skizze konnte nicht gelesen werden. Bitte lade die Seite neu.")
    if len(out) > 300 or sum(len(e["p"]) for e in out) > 6000:
        raise Invalid("Die Skizze ist zu umfangreich. Bitte entferne ein paar Striche.")
    return out


# --- Linien ----------------------------------------------------------------------------------

def spline(P, start=None, end=None):
    """Kubischer Spline durch P, als Bézierstücke (Anfang, Griff, Griff, Ende). start und end: Richtung an den Enden, sonst laufen sie frei aus."""
    k = len(P)
    h = [max(math.dist(P[i], P[i + 1]), 1e-3) for i in range(k - 1)]
    m = [[0, 0] for _ in P]
    for c in (0, 1):
        s = [(P[i + 1][c] - P[i][c]) / h[i] for i in range(k - 1)]
        rows = [(0, 2 * h[0], h[0], 6 * (s[0] - start[c])) if start else (0, 1, 0, 0)]                # je Punkt: links, Mitte, rechts, Ergebnis
        rows += [(h[i - 1], 2 * (h[i - 1] + h[i]), h[i], 6 * (s[i] - s[i - 1])) for i in range(1, k - 1)]
        rows.append((h[-1], 2 * h[-1], 0, 6 * (end[c] - s[-1])) if end else (0, 1, 0, 0))
        u, v = [], []
        for i, (a, b, r, e) in enumerate(rows):
            d = b - (a * u[i - 1] if i else 0)
            u.append(r / d)
            v.append((e - (a * v[i - 1] if i else 0)) / d)
        for i in range(k - 1, -1, -1):
            m[i][c] = v[i] - (u[i] * m[i + 1][c] if i < k - 1 else 0)
    out = []
    for i in range(k - 1):
        A, B, q = P[i], P[i + 1], h[i] ** 2 / 18
        out.append((A, [A[c] + (B[c] - A[c]) / 3 - q * (2 * m[i][c] + m[i + 1][c]) for c in (0, 1)],
                    [B[c] - (B[c] - A[c]) / 3 - q * (m[i][c] + 2 * m[i + 1][c]) for c in (0, 1)], B))
    return out


def toward(a, b):
    d = math.dist(a, b)
    return [(b[0] - a[0]) / d, (b[1] - a[1]) / d] if d > 1e-3 else None


def curves(p):
    """Bézierstücke eines Laufs, eins je Punktpaar. An einem Übergang (2) geht eine Gerade ohne Knick in einen Bogen über oder umgekehrt."""
    ends = [0] + [i for i in range(1, len(p)) if p[i][2] or i == len(p) - 1]
    parts = [[q[:2] for q in p[a:b + 1]] for a, b in zip(ends, ends[1:])]
    out, bent = [], False                                   # bent: Ist das Stück davor ein Bogen?
    for k, P in enumerate(parts):
        joins = k > 0 and p[ends[k]][2] == 2
        now = len(P) > 2 or (joins and not bent)
        start = toward(out[-1][2], out[-1][3]) if now and joins else None
        after = parts[k + 1] if k + 1 < len(parts) and p[ends[k + 1]][2] == 2 else None
        out += spline(P, start, toward(*after) if now and after and len(after) == 2 else None)
        bent = now
    return out


def run_path(p):
    c = curves(p)
    return f"M{c[0][0][0]:.1f} {c[0][0][1]:.1f}" + "".join("C" + " ".join(f"{q[0]:.1f} {q[1]:.1f}" for q in s[1:]) for s in c)


def stroke_path(p):
    return "M" + "L".join(f"{x} {y}" for x, y in p)


@lru_cache(maxsize=500)
def offsets(lines, width):
    """Laufen Linien ein Stück aufeinander, liegen sie dort nebeneinander, damit keine die andere verdeckt. Liefert je Linie (dx, dy)."""
    n, none = len(lines), tuple((0, 0) for _ in lines)
    if not 1 < n < 8:
        return none
    grid = []
    for p in lines:
        dots, last = [], None
        for A, B, C, E in curves(p):
            for i in range(9):
                t = i / 8
                q = tuple((1 - t) ** 3 * A[c] + 3 * (1 - t) ** 2 * t * B[c] + 3 * (1 - t) * t * t * C[c] + t ** 3 * E[c] for c in (0, 1))
                if last:                    # gleichmäßig alle 20 Einheiten
                    k = max(1, int(math.dist(last, q) / 20))
                    dots += [(last[0] + (q[0] - last[0]) * j / k, last[1] + (q[1] - last[1]) * j / k) for j in range(k)]
                last = q
        grid.append(dots[:400])

    def hidden(v):
        return sum(any((x + v[i][0] - v[j][0] - a) ** 2 + (y + v[i][1] - v[j][1] - b) ** 2 < (width * .9) ** 2 for a, b in grid[j])
                   for i in range(n) for j in range(i) for x, y in grid[i])
    best, cost = none, hidden(none)
    if cost > 4:
        order = range(n)
        for x, y in ((0, 1), (1, 0), (.71, .71), (.71, -.71)):
            for turn in (order, reversed(order)):
                v = tuple((x * (k - (n - 1) / 2) * width * 1.25, y * (k - (n - 1) / 2) * width * 1.25) for k in turn)
                z = hidden(v) + 1
                if z < cost:
                    best, cost = v, z
    return best


def lines(runs, width):
    """Sichtbare Läufe fertig zum Zeichnen."""
    shown = [(i, r) for i, r in enumerate(runs) if r["zeigen"]]
    off = offsets(tuple(tuple(tuple(q) for q in r["p"]) for _, r in shown), width)
    return [{"i": i, "d": run_path(r["p"]), "color": r["farbe"], "x": round(o[0], 1), "y": round(o[1], 1), "start": r["p"][0], "zone": stroke_path(r["zone"]) + "Z" if r.get("zone") else ""} for (i, r), o in zip(shown, off)]


# --- Hintergrund ---------------------------------------------------------------------------------

def arts_of(system):
    return [k for k in ARTS if k.startswith(system + "/")]


def standard_art(system, nr):
    """Grafik, mit der eine Bahn beginnt. Nur Betonbahnen haben eine feste Reihenfolge, sonst wählt man sie je Bahn aus."""
    key = f"{system}/{nr:02}"
    return key if system == "beton" and key in ARTS else None


def mirrored(art):
    """Schlüssel der spiegelbildlichen Grafik oder None."""
    other = art and (art[:-1] if art.endswith("m") else art + "m")
    return other if other in ARTS else None


def mirror(runs, drawing, height):
    """Läufe und Skizze oben und unten vertauscht, passend zur spiegelbildlichen Grafik."""
    flip = lambda p: [[q[0], round(height - q[1], 2), *q[2:]] for q in p]
    return [{**r, "p": flip(r["p"]), "abl": [[-x, y] for x, y in r["abl"]], **({"zone": flip(r["zone"])} if r.get("zone") else {})} for r in runs], [{**e, "p": flip(e["p"])} for e in drawing]


def background(art, image_height):
    """Maße und file des Hintergrunds: Foto vor Bahngrafik vor einfacher Bahnform. way sind Punkte zwischen Abschlag und Loch,
    spot ist die Lage des Abschlagfelds [Mitte x, y, Spielrichtung x, y, Länge einer Einheit] (None: unbekannt), back der hintere Teil der Bahn [x, y, Breite, Höhe]."""
    if image_height:
        return {"height": image_height, "tee": [500, round(image_height * .9)], "hole": None, "way": [], "ring": False, "file": None, "spot": None, "back": [0, 0, 1000, image_height]}
    a = {"way": [], **ARTS.get(art, SHAPE), "file": f"bahnen/{art}.svg" if art in ARTS else None}
    return {k: a[k] for k in ("height", "tee", "hole", "way", "ring", "file", "spot", "back")}


def tee_field(system, art, ring=False):
    """Schlüssel in FIELDS; die Grafik der Bahn geht vor der Art der Anlage."""
    kind = art.split("/")[0] if art else system
    return {"miniaturgolf": "rechteck", "filz": "blech"}.get(kind, "ring" if ring else "kreis")


def spots(abl, field):
    """Ablegepunkte, die auch nach einem Wechsel der Grafik im Feld liegen."""
    f = FIELDS[field]
    return [(min(max(x, -f["x"]), f["x"]), min(max(y, -f["y"]), f["y"])) for x, y in abl]


def starts(back, field, abl):
    """Hier darf die Linie eines Laufs beginnen: an seinen Ablegepunkten, ohne solche am Abschlag. Genauso rechnet plan-edit.js."""
    if not abl or not back["spot"]:
        return [back["tee"]]
    x, y, dx, dy, k = back["spot"]
    return [[round(x + k * (v * dx - u * dy), 1), round(y + k * (v * dy + u * dx), 1)] for u, v in spots(abl, field)]


def first_line(back, field="kreis", abl=()):
    """Linie, mit der ein Lauf beginnt: vom Ablegepunkt oder Abschlag der Bahn entlang ins Loch."""
    return [[*starts(back, field, abl)[0], 1], *back["way"], [*(back["hole"] or [500, round(back["height"] * .2)]), 1]]


def stroke(height):
    """Strichbreite: Auf flachen Bildern ist die Bahn größer zu sehen, da genügt ein dünnerer Strich."""
    return 5 if height < 800 else 9


def back_stroke(b):
    """Strichbreite im Lochplan, der nur einen Teil der Bahn zeigt."""
    return round(stroke(b["height"]) * max(.4, b["back"][2] / 1000), 1)


def read_photo(file):
    """(Foto, Vorschau, Höhe): gedreht wie aufgenommen, verkleinert, ohne Metadaten wie den Aufnahmeort."""
    if not file or not file.filename:
        raise Invalid("Bitte wähle zuerst ein Bild aus.")
    try:
        img = Image.open(file.stream, formats=("JPEG", "PNG", "WEBP"))
        if img.width * img.height > MAX_PIXELS:
            raise Invalid("Das Bild hat zu viele Bildpunkte (höchstens 60 Megapixel).")
        if not 1 / 4 <= img.width / img.height <= 4:
            raise Invalid("Das Bild ist zu schmal oder zu breit. Erlaubt ist höchstens 4:1.")
        img.draft("RGB", (1600, 1600))
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":                               # Durchsichtiges wird weiß
            rgba = img.convert("RGBA")
            img = Image.new("RGB", img.size, "white")
            img.paste(rgba, mask=rgba.getchannel("A"))
        out = []
        for size in (1600, 480):
            img.thumbnail((size, size))
            buf = io.BytesIO()
            Image.frombytes("RGB", img.size, img.tobytes()).save(buf, "JPEG", quality=82, optimize=True)
            out.append(buf.getvalue())
            if size == 1600:
                height = round(1000 * img.height / img.width)
        return *out, height
    except Invalid:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise Invalid("Das ist kein lesbares Bild. Möglich sind JPEG, PNG und WebP.")


# --- Lageplan --------------------------------------------------------------------------------------

def course_map(course, lanes):
    """Lageplan fertig zum Zeichnen, für Seite und PDF; None, wenn es keinen gibt."""
    return {"h": course["map_height"], "image": course["map_id"], "signs": [{"nr": b["nr"], "name": b["name"], "x": b["map_x"], "y": b["map_y"]} for b in lanes if b["map_x"] is not None]} if course["map_id"] else None
