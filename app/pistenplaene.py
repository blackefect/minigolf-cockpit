"""Modul Pistenpläne: Anlagen, ihre Bahnen und zu jeder Bahn der Plan.

Eine Zeichnung ist eine Liste von Elementen {"t": Art, "c": Farbe, "p": [[x, y], ...]}.
Die Zeichenfläche ist immer 1000 breit; ihre Höhe folgt dem Foto. Dieselben Regeln fürs Darstellen stehen in static/plan.js.
"""
import io
import json
import math

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for
from PIL import Image, ImageOps
from psycopg.types.json import Jsonb

from app import db
from app.access import can, requires
from app.accounts import Invalid, clean_name

bp = Blueprint("pistenplaene", __name__, url_prefix="/pistenplaene")

SYSTEMS = {"beton": "Beton", "miniaturgolf": "Miniaturgolf (Eternit)", "filz": "Filz", "cobigolf": "Cobigolf", "andere": "Andere"}
MAX_LANES = 36
SHAPE_HEIGHT = 2000             # Zeichenfläche der einfachen Bahnform
KINDS = {"l": "Spiellinie", "f": "Freihand", "p": "Punkt"}
COLORS = {"r": "Rot", "b": "Blau", "s": "Schwarz"}
MAX_UPLOAD = 20 * 1024 * 1024
MAX_PIXELS = 60_000_000
LANE = "l.course_id, l.nr, l.name, l.notes, l.drawing, l.height, l.version, l.changed, l.photo IS NOT NULL AS has_photo"


# --- Zeichnung ---------------------------------------------------------------------------

def clean_drawing(text, height):
    """Zeichnung aus dem Formular prüfen: nur bekannte Arten und Farben, ganze Zahlen innerhalb der Fläche."""
    bad = Invalid("Die Zeichnung konnte nicht gelesen werden. Bitte lade die Seite neu.")
    try:
        raw = json.loads(text or "[]")
        out = [{"t": e["t"], "c": e["c"], "p": [[min(max(round(x), 0), 1000), min(max(round(y), 0), height)] for x, y in e["p"]]} for e in raw]
        ok = isinstance(raw, list) and all(e["t"] in KINDS and e["c"] in COLORS and (len(e["p"]) == 1 if e["t"] == "p" else len(e["p"]) > 1) for e in out)
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
        raise bad
    if not ok:
        raise bad
    if len(out) > 300 or sum(len(e["p"]) for e in out) > 6000:
        raise Invalid("Die Zeichnung ist zu umfangreich. Bitte entferne ein paar Striche.")
    return out


def path(e):
    """SVG-Pfad eines Elements; die Spiellinie endet mit einer Pfeilspitze."""
    p = e["p"]
    d = "M" + "L".join(f"{x} {y}" for x, y in p)
    if e["t"] == "l":
        (x0, y0), (x, y) = p[-2:]
        a = math.atan2(y - y0, x - x0)
        side = [f"{x - 55 * math.cos(a + s):.0f} {y - 55 * math.sin(a + s):.0f}" for s in (.5, -.5)]
        d += f"M{side[0]}L{x} {y}L{side[1]}"
    return d


bp.add_app_template_global(path, "plan_path")


# --- Foto ----------------------------------------------------------------------------------

def read_photo(file):
    """(Foto, Vorschau, Höhe): gedreht wie aufgenommen, verkleinert, ohne Metadaten wie den Aufnahmeort."""
    if not file or not file.filename:
        raise Invalid("Bitte wähle zuerst ein Foto aus.")
    try:
        img = Image.open(file.stream, formats=("JPEG", "PNG", "WEBP"))
        if img.width * img.height > MAX_PIXELS:
            raise Invalid("Das Foto hat zu viele Bildpunkte (höchstens 60 Megapixel).")
        if not 1 / 4 <= img.width / img.height <= 4:
            raise Invalid("Das Foto ist zu schmal oder zu breit. Erlaubt ist höchstens 4:1.")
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
        raise Invalid("Das ist kein lesbares Foto. Möglich sind JPEG, PNG und WebP.")


# --- Anlagen ---------------------------------------------------------------------------------

def load_course(cid):
    return db.row("SELECT * FROM courses WHERE id = %s", (cid,)) or abort(404)


def load_lane(cid, nr):
    return db.row(f"SELECT {LANE}, u.name AS changed_by FROM lanes l LEFT JOIN users u ON u.id = l.changed_by WHERE l.course_id = %s AND l.nr = %s", (cid, nr)) or abort(404)


@bp.get("/")
@requires("pistenplaene")
def index():
    found = db.rows("""SELECT c.*, count(l.nr) AS lanes, count(l.nr) FILTER (WHERE l.photo IS NOT NULL OR l.drawing <> '[]' OR l.notes <> '') AS filled
                       FROM courses c LEFT JOIN lanes l ON l.course_id = c.id GROUP BY c.id ORDER BY lower(c.name), c.id""")
    return render_template("pistenplaene/index.html", courses=found, SYSTEMS=SYSTEMS)


@bp.get("/<int:cid>")
@requires("pistenplaene")
def course(cid):
    c = load_course(cid)
    return render_template("pistenplaene/course.html", c=c, SYSTEMS=SYSTEMS, lanes=db.rows(f"SELECT {LANE} FROM lanes l WHERE l.course_id = %s ORDER BY l.nr", (cid,)))


@bp.route("/neu", methods=["GET", "POST"], defaults={"cid": None})
@bp.route("/<int:cid>/bearbeiten", methods=["GET", "POST"])
@requires("pistenplaene")
def course_edit(cid):
    if not can("pistenplaene", "bearbeiten" if cid else "anlegen"):
        abort(403)
    c = load_course(cid) if cid else {"name": "", "place": "", "system": "beton"}
    lanes = db.rows("SELECT nr, name FROM lanes WHERE course_id = %s ORDER BY nr", (cid,))
    f = request.form
    if request.method == "POST":
        try:
            name, place, system, count = clean_name(f.get("name")), " ".join(f.get("place", "").split())[:80], f.get("system"), f.get("count", "").strip()
            if system not in SYSTEMS:
                raise Invalid("Bitte wähle die Art der Anlage.")
            if not (count.isdecimal() and len(count) < 3 and 1 <= int(count) <= MAX_LANES):
                raise Invalid(f"Eine Anlage hat 1 bis {MAX_LANES} Bahnen.")
            count = int(count)
            if cid:
                full = db.value("""SELECT max(nr) FROM lanes WHERE course_id = %s AND nr > %s AND (photo IS NOT NULL OR drawing <> '[]' OR notes <> '')""", (cid, count))
                if full:
                    raise Invalid(f"Bahn {full} hat schon einen Plan und würde wegfallen. Leere sie zuerst.")
                db.run("UPDATE courses SET name = %s, place = %s, system = %s WHERE id = %s", (name, place, system, cid))
                db.run("DELETE FROM lanes WHERE course_id = %s AND nr > %s", (cid, count))
            else:
                cid = db.value("INSERT INTO courses (name, place, system) VALUES (%s, %s, %s) RETURNING id", (name, place, system))
            db.run("INSERT INTO lanes (course_id, nr) SELECT %s, generate_series(1, %s) ON CONFLICT DO NOTHING", (cid, count))
            for nr in range(1, count + 1):
                if f"lane_{nr}" in f:
                    db.run("UPDATE lanes SET name = %s WHERE course_id = %s AND nr = %s", (" ".join(f[f"lane_{nr}"].split())[:60], cid, nr))
            flash(f"Anlage „{name}“ gespeichert.", "ok")
            return redirect(url_for(".course", cid=cid))
        except Invalid as e:
            flash(str(e), "error")
    return render_template("pistenplaene/course_edit.html", c=c, cid=cid, f=f, lanes=lanes, SYSTEMS=SYSTEMS, MAX_LANES=MAX_LANES)


@bp.post("/<int:cid>/loeschen")
@requires("pistenplaene", "loeschen")
def course_delete(cid):
    r = db.row("DELETE FROM courses WHERE id = %s RETURNING name", (cid,)) or abort(404)
    flash(f"Anlage „{r['name']}“ gelöscht.", "ok")
    return redirect(url_for(".index"))


# --- Bahnen ------------------------------------------------------------------------------------

@bp.get("/<int:cid>/bahn/<int:nr>")
@requires("pistenplaene")
def lane(cid, nr):
    c, b = load_course(cid), load_lane(cid, nr)
    return render_template("pistenplaene/lane.html", c=c, b=b, last=db.value("SELECT max(nr) FROM lanes WHERE course_id = %s", (cid,)))


@bp.route("/<int:cid>/bahn/<int:nr>/bearbeiten", methods=["GET", "POST"])
@requires("pistenplaene", "bearbeiten")
def lane_edit(cid, nr):
    c, b = load_course(cid), load_lane(cid, nr)
    f = request.form
    if request.method == "POST":
        try:
            b["notes"] = f.get("notes", "").replace("\r\n", "\n").strip()
            if len(b["notes"]) > 4000:
                raise Invalid("Die Hinweise sind zu lang (höchstens 4000 Zeichen).")
            b["drawing"] = clean_drawing(f.get("drawing"), b["height"])
            done = db.run("""UPDATE lanes SET notes = %s, drawing = %s, version = version + 1, changed = now(), changed_by = %s
                             WHERE course_id = %s AND nr = %s AND version::text = %s""", (b["notes"], Jsonb(b["drawing"]), g.user["id"], cid, nr, f.get("version", ""))).rowcount
            if not done:                    # Eigener Stand bleibt im Formular; erneutes Speichern überschreibt bewusst
                raise Invalid("Jemand anderes hat diese Bahn inzwischen geändert. Wenn du noch einmal speicherst, gilt dein Stand.")
            flash(f"Bahn {nr} gespeichert.", "ok")
            return redirect(url_for(".lane", cid=cid, nr=nr))
        except Invalid as e:
            flash(str(e), "error")
    return render_template("pistenplaene/lane_edit.html", c=c, b=b, KINDS=KINDS, COLORS=COLORS)


@bp.get("/<int:cid>/bahn/<int:nr>/foto")
@requires("pistenplaene")
def photo(cid, nr):
    data = db.value(f"SELECT {'thumb' if request.args.get('klein') else 'photo'} FROM lanes WHERE course_id = %s AND nr = %s", (cid, nr)) or abort(404)
    return Response(data, mimetype="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})      # Adresse enthält die Version


def set_background(cid, nr, photo, thumb, height):
    """Neuer Hintergrund. Die Zeichnung passt nur zum alten und wird deshalb geleert."""
    db.run("""UPDATE lanes SET photo = %s, thumb = %s, height = %s, drawing = '[]', version = version + 1, changed = now(), changed_by = %s
              WHERE course_id = %s AND nr = %s""", (photo, thumb, height, g.user["id"], cid, nr))


@bp.post("/<int:cid>/bahn/<int:nr>/foto")
@requires("pistenplaene", "bearbeiten")
def photo_upload(cid, nr):
    load_lane(cid, nr)
    request.max_content_length = MAX_UPLOAD
    try:
        set_background(cid, nr, *read_photo(request.files.get("photo")))
        flash("Foto gespeichert. Jetzt kannst du darauf zeichnen.", "ok")
    except Invalid as e:
        flash(str(e), "error")
    return redirect(url_for(".lane_edit", cid=cid, nr=nr))


@bp.post("/<int:cid>/bahn/<int:nr>/foto/entfernen")
@requires("pistenplaene", "bearbeiten")
def photo_remove(cid, nr):
    load_lane(cid, nr)
    set_background(cid, nr, None, None, SHAPE_HEIGHT)
    flash("Foto entfernt.", "ok")
    return redirect(url_for(".lane_edit", cid=cid, nr=nr))
