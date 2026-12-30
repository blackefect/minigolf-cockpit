"""Plan einer Bahn: Läufe, Skizze, Hintergrund, Lageplan. Ohne Datenbank und Web, damit Seite und PDF dasselbe zeichnen.

Zeichenfläche: immer 1000 breit, die Höhe folgt dem Hintergrund.
Lauf:   {name, farbe, zeigen, text, ablegen, abl, richtung, baelle, mehr: [{k, v}], quelle, dauer, p: [[x, y, Bande 0/1], ...]}
        Zwischen zwei Banden läuft die Linie als glatte Kurve durch alle Punkte, an der Bande knickt sie.
        abl sind Ablegepunkte im Abschlagkreis: 1 ist der Rand, x nach rechts, y in Spielrichtung.
Skizze: Liste von {t: "f" Strich | "p" Punkt, c: Farbe, p: [[x, y], ...]}
Dieselben Kurven rechnet static/plan-lib.js im Browser.
"""
import io
import json
import math
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

from app.accounts import Invalid

COLORS = {"#1C9412": "Grün", "#007FD0": "Blau", "#D8000F": "Rot", "#D6006E": "Pink", "#C96A00": "Orange", "#7A3FC2": "Violett", "#161D22": "Schwarz"}
INKS = {"r": "#C8201A", "b": "#1553C0", "s": "#16201B"}
TEXTS = ("text", "ablegen", "richtung", "baelle", "quelle")
MAX_PIXELS = 60_000_000
SHAPE = {"height": 2000, "tee": [500, 1770], "hole": [500, 480], "ring": False}

VOGELHEIM = json.loads((Path(__file__).parent / "vogelheim.json").read_text(encoding="utf-8"))
MAP_SCALE = 1325 / 350.57       # Lageplan Vogelheim: Bildpunkte je Millimeter im Modell
MAP_MARKS = """<g transform="translate(222 1570)"><g transform="translate(140 66) rotate(21.5)"><path d="M0 -58L20 40L0 28Z" fill="#001738"/>\
<path d="M0 -58L-20 40L0 28Z" fill="#FFFFFF" stroke="#001738" stroke-width="2"/></g><path d="M31.4 190H248.6" stroke="#001738" stroke-width="12"/>\
<path d="M75 190H118.3M161.7 190H205.2" stroke="#FFFFFF" stroke-width="7"/></g>"""      # Nordpfeil und Maßstab


# --- Prüfen --------------------------------------------------------------------------------

def number(v, low, high):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError
    return round(min(max(v, low), high), 2)


def string(v, limit=4000):
    if not isinstance(v, str) or len(v) > limit or "\0" in v:
        raise ValueError
    return v.strip()


def clean_run(r, height):
    p = [[number(q[0], 0, 1000), number(q[1], 0, height), 1 if q[2] else 0] for q in r["p"]]
    if not 2 <= len(p) <= 300 or len(r["abl"]) > 20 or len(r["mehr"]) > 30:
        raise ValueError
    p[0][2] = p[-1][2] = 1
    color = r["farbe"].upper()
    return {"name": string(r["name"], 80), "farbe": color if color in COLORS else "", "zeigen": r["zeigen"] is not False, **{k: string(r[k]) for k in TEXTS},
            "abl": [[number(x, -1.5, 1.5), number(y, -1.5, 1.5)] for x, y in r["abl"]],
            "mehr": [m for m in ({"k": string(m["k"], 80), "v": string(m["v"])} for m in r["mehr"]) if m["k"] or m["v"]],
            "dauer": number(r["dauer"], .5, 60), "p": p}


def own_colors(runs):
    """Jeder Lauf bekommt eine eigene Farbe, solange die Farben reichen."""
    used = set()
    for r in runs:
        if not r["farbe"] or r["farbe"] in used:
            r["farbe"] = next((c for c in COLORS if c not in used and all(c != q["farbe"] for q in runs)), r["farbe"] or next(iter(COLORS)))
        used.add(r["farbe"])
    return runs


BROKEN = (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError)


def clean_runs(text, height):
    try:
        raw = json.loads(text or "[]")
        if not isinstance(raw, list) or len(raw) > 30:
            raise ValueError
        return own_colors([clean_run(r, height) for r in raw])
    except BROKEN:
        raise Invalid("Die Läufe konnten nicht gelesen werden. Bitte prüfe sehr lange Texte und versuche es noch einmal.")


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

def spline(P):
    """Natürlicher kubischer Spline durch P, als Bézierstücke (Anfang, Griff, Griff, Ende)."""
    k = len(P)
    h = [max(math.dist(P[i], P[i + 1]), 1e-3) for i in range(k - 1)]
    m = [[0, 0] for _ in P]
    for c in (0, 1):
        d, r = [], []
        for i in range(1, k - 1):
            a = 2 * (h[i - 1] + h[i])
            b = 6 * ((P[i + 1][c] - P[i][c]) / h[i] - (P[i][c] - P[i - 1][c]) / h[i - 1])
            if i > 1:
                w = h[i - 1] / d[-1]
                a, b = a - w * h[i - 1], b - w * r[-1]
            d.append(a)
            r.append(b)
        for i in range(k - 2, 0, -1):
            m[i][c] = (r[i - 1] - (h[i] * m[i + 1][c] if i < k - 2 else 0)) / d[i - 1]
    out = []
    for i in range(k - 1):
        A, B, q = P[i], P[i + 1], h[i] ** 2 / 18
        out.append((A, [A[c] + (B[c] - A[c]) / 3 - q * (2 * m[i][c] + m[i + 1][c]) for c in (0, 1)],
                    [B[c] - (B[c] - A[c]) / 3 - q * (m[i][c] + 2 * m[i + 1][c]) for c in (0, 1)], B))
    return out


def curves(p):
    """Bézierstücke eines Laufs, eins je Punktpaar."""
    out, a = [], 0
    for i in range(1, len(p)):
        if p[i][2] or i == len(p) - 1:
            out += spline([q[:2] for q in p[a:i + 1]])
            a = i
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
    return [{"i": i, "d": run_path(r["p"]), "color": r["farbe"], "x": round(o[0], 1), "y": round(o[1], 1), "start": r["p"][0]} for (i, r), o in zip(shown, off)]


# --- Hintergrund ---------------------------------------------------------------------------------

def art(template, nr):
    """Mitgeliefertes Bild der Bahn samt Abschlag und Loch, in Einheiten der Zeichenfläche."""
    s = VOGELHEIM["stamm"]["bahnen"].get(str(nr)) if template == "vogelheim" else None
    if not s:
        return None
    x, y, w, h = s["vb"]
    k = 1000 / w
    at = lambda q: [round((q[0] - x) * k, 2), round((q[1] - y) * k, 2)]
    return {"height": round(h * k), "tee": at(s["tee"]), "hole": at(s["loch"]), "ring": bool(s["ring"]), "file": f"vogelheim/bahn_{nr:02}.svg", "side": f"vogelheim/schraeg_{nr:02}.webp"}


def background(template, nr, image_height):
    """height, tee, hole, ring und file des Hintergrunds: Foto vor mitgeliefertem Bild vor einfacher Bahnform."""
    a = art(template, nr)
    side = {"side": a and a["side"], "file": None}
    if image_height:
        return {**side, "height": image_height, "tee": [500, round(image_height * .9)], "hole": None, "ring": False}
    return {**side, **(a or SHAPE)}


def stroke(height):
    """Strichbreite: Auf flachen Bildern ist die Bahn größer zu sehen, da genügt ein dünnerer Strich."""
    return 7 if height < 800 else 12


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
    if course["map_id"]:
        return {"w": 1000, "h": course["map_height"], "file": None, "image": course["map_id"], "lines": [], "texts": [], "own": False, "marks": "",
                "signs": [{"nr": b["nr"], "name": b["name"], "x": b["map_x"] - 28, "y": b["map_y"] - 28, "size": 56, "label": None, "field": None} for b in lanes if b["map_x"] is not None]}
    if course["template"] != "vogelheim":
        return None
    k, lin, signs = VOGELHEIM["stamm"]["karte"], [], []
    for b in lanes:
        n = str(b["nr"])
        s = VOGELHEIM["stamm"]["bahnen"].get(n)
        if not s:
            continue
        if b["file"]:                               # Linien auf eigenen Fotos passen nicht auf die Karte
            x, y, a = s["pose"]
            t = f"scale({MAP_SCALE:.5f}) translate({x} {y}) rotate({a}) translate({s['vb'][0]} {s['vb'][1]}) scale({s['vb'][2] / 1000:.6f})"
            lin.append({"transform": t, "lines": lines(b["runs"], 7)})
        (sx, sy), (nx, ny, up), f = k["schilder"][n], k["namen"][n], s["feld"]
        signs.append({"nr": b["nr"], "name": b["name"], "x": sx, "y": sy, "size": 52, "label": {"x": nx + 10 if up else nx, "y": ny if up else ny + 26, "up": bool(up)}, "field": f})
    return {"w": 1325, "h": 2245, "file": "vogelheim/karte.svg", "image": None, "lines": lin, "signs": signs, "texts": k["texte"], "own": True, "marks": MAP_MARKS}


# --- Übernahme aus dem Projekt „cobigolf-pistenplan“ ---------------------------------------------------

def from_original(data):
    """[(Nr., Name, Hinweise, Läufe)] und (Titel, Notizen) aus Plandaten im Format von cobigolf-pistenplan (mm im Maßstab 1:87)."""
    try:
        out = []
        for nr in range(1, 19):
            b, (x0, y0, w, _), k = data["bahnen"][str(nr)], VOGELHEIM["stamm"]["bahnen"][str(nr)]["vb"], None
            k, height = 1000 / w, art("vogelheim", nr)["height"]
            runs = [clean_run({**{t: r.get(t, "") for t in (*TEXTS, "name")}, "farbe": r["farbe"], "zeigen": r.get("zeigen", True), "abl": r.get("abl", []), "mehr": r.get("mehr", []),
                               "dauer": r["dauer"], "p": [[(q[0] - x0) * k, (q[1] - y0) * k, q[2]] for q in r["p"]]}, height) for r in b["laeufe"][:30]]
            out.append((nr, string(b["name"], 500)[:60], string(b.get("notiz", "")), own_colors(runs)))
        return out, (" ".join(string(data["titel"], 500).split())[:80] or "Cobigolf Essen-Vogelheim", string(data.get("notiz", "")))
    except BROKEN:
        raise Invalid("Die Datei enthält keinen Pistenplan, den die App lesen kann.")


def read_original(file):
    """Plandaten aus einer gespeicherten HTML-Seite des alten Pistenplans oder aus JSON; ohne Datei der mitgelieferte Stand."""
    if not file or not file.filename:
        return VOGELHEIM["stand"]
    text = file.stream.read(8 * 1024 * 1024).decode("utf-8", "replace")
    m = re.search(r'<script[^>]*\bid="daten"[^>]*>(.*?)</script>', text, re.S)
    try:
        return json.loads(m[1] if m else text)
    except BROKEN:
        raise Invalid("Die Datei enthält keinen Pistenplan, den die App lesen kann.")
