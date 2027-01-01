"""Modul Ballverwaltung: alle Bälle im Besitz mit ihren Werten. Die Auswahl der Lackierungen steht in ball_finishes und lässt sich in der App ergänzen."""
import csv
import io
import re
from collections import Counter
from datetime import date, datetime
from decimal import Decimal

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for

from app import BERLIN, db
from app.access import can, requires
from app.accounts import Invalid, clean_name
from app.modus import OWN, editable, side

bp = Blueprint("baelle", __name__, url_prefix="/baelle")

# Feld: Bezeichnung, Einheit, kleinster und größter Wert, Nachkommastellen. Zugelassen sind bis 85 cm und unter 120 g; die Grenzen hier
# sind weiter, damit auch alte Bälle hineinpassen, und fangen nur Tippfehler ab
NUMBERS = {"bounce": ("Sprunghöhe", "cm", 0, 100, 1), "hardness": ("Härte", "Shore", 0, 100, 1), "weight": ("Gewicht", "g", 1, 200, 1),
           "price": ("Kaufpreis", "€", 0, 99999, 2)}
RANGES = ("bounce", "hardness", "weight")              # danach lässt sich filtern und sortieren
SIZES = ("Klein", "Medium", "Groß")
FINISHES = ("Lackiert", "Rohling", "Raulack", "Mattlack", "Rauer Rohling", "Extra rauer Raulack", "Speziallack")       # Startauswahl eines neuen Tenants, sonst aus migrations/008
NO_SERIES = "-"                                         # steht im Filter für Bälle ohne Serie
FIELDS = ("maker", "series", "name", *NUMBERS, "size", "finish_id", "bought")
# CSV: Spalten der Vorlage und weitere Überschriften, die oft vorkommen; es zählt das erste Wort in Kleinbuchstaben ohne Umlaute
COLUMNS = {"maker": "Hersteller", "series": "Serie", "name": "Ballname", "bounce": "Sprunghöhe", "hardness": "Härte", "weight": "Gewicht", "size": "Größe", "finish": "Lackierung", "bought": "Kaufdatum", "price": "Kaufpreis"}
HEADINGS = {"hersteller": "maker", "marke": "maker", "serie": "series", "ballname": "name", "ball": "name", "name": "name", "sprunghoehe": "bounce", "sprung": "bounce", "haerte": "hardness", "shore": "hardness",
            "gewicht": "weight", "groesse": "size", "lackierung": "finish", "lack": "finish", "oberflaeche": "finish", "kaufdatum": "bought", "kaufpreis": "price", "preis": "price"}
SIZE_WORDS = {"klein": "Klein", "k": "Klein", "medium": "Medium", "mittel": "Medium", "m": "Medium", "groß": "Groß", "gross": "Groß", "g": "Groß"}
MAX_ROWS = 5000
SELECT = "SELECT b.*, f.name AS finish FROM balls b LEFT JOIN ball_finishes f ON f.id = b.finish_id"


@bp.app_template_filter("zahl")
def number(v):
    """Zahl aus der Datenbank auf Deutsch: 38, 38,5 oder bei Preisen 12,50."""
    return "" if v is None else str(v).removesuffix(".0").replace(".", ",")


def load(bid):
    return db.row(SELECT + " WHERE b.id = %s", (bid,)) or abort(404)


def lines():
    """Jeder eigene Ball als eine Zeile Text, zum Einfügen in die Pistenpläne."""
    out = []
    for b in db.rows(SELECT + " WHERE app_sees(b.owner_id, b.private) ORDER BY lower(b.maker), lower(b.series), lower(b.name), b.id"):
        facts = [f"{number(b[k])} {NUMBERS[k][1]}" for k in RANGES if b[k] is not None] + [b[k] for k in ("size", "finish") if b[k]]
        out.append(" ".join(filter(None, (b["maker"], b["series"], b["name"]))) + (f" ({', '.join(facts)})" if facts else ""))
    return list(dict.fromkeys(out))


def finishes():
    return db.rows("""SELECT f.*, (SELECT count(*) FROM balls WHERE finish_id = f.id) AS used FROM ball_finishes f
                      WHERE owner_id IS NULL OR app_sees(owner_id, private) OR EXISTS (SELECT 1 FROM balls b WHERE b.finish_id = f.id AND app_sees(b.owner_id, b.private)) ORDER BY lower(f.name)""")


def choices():
    return [(f["id"], f["name"]) for f in finishes()]


def clean_number(text, label, unit, low, high, places):
    text = (text or "").strip()
    if not text:
        return None
    if not re.fullmatch(rf"[0-9]{{1,6}}([.,][0-9]{{1,{places}}})?", text):
        raise Invalid(f"{label}: Bitte nur eine Zahl eingeben, höchstens {places} Stelle{'n' if places > 1 else ''} nach dem Komma.")
    value = Decimal(text.replace(",", "."))
    if not low <= value <= high:
        raise Invalid(f"{label}: Der Wert muss zwischen {low} und {high} {unit} liegen.")
    return value


def clean_date(text):
    if not text:
        return None
    try:
        day = date.fromisoformat(text)
    except ValueError:
        raise Invalid("Das Kaufdatum gibt es nicht.") from None
    if not date(1950, 1, 1) <= day <= datetime.now(BERLIN).date():
        raise Invalid("Das Kaufdatum muss zwischen 1950 und heute liegen.")
    return day


def clean(f):
    series, finish = f.get("series", ""), f.get("finish_id", "")
    if finish and finish not in {str(k) for k, _ in choices()}:
        raise Invalid("Diese Lackierung gibt es nicht mehr. Wähle bitte eine andere.")
    if f.get("size") and f["size"] not in SIZES:
        raise Invalid("Die Größe ist Klein, Medium oder Groß.")
    return {"size": f.get("size") or None, "maker": clean_name(f.get("maker"), "Der Hersteller"), "name": clean_name(f.get("name"), "Der Ballname"),
            "series": clean_name(series, "Die Serie") if series.strip() else "", "finish_id": int(finish) if finish else None,
            "bought": clean_date(f.get("bought")), **{k: clean_number(f.get(k), *rule) for k, rule in NUMBERS.items()}}


def known(column, where=OWN):
    """Bereits benutzte Hersteller oder Serien."""
    return [r[column] for r in db.rows(f"SELECT {column} FROM balls WHERE {where} AND {column} <> '' GROUP BY {column} ORDER BY lower({column}), {column}")]


def ranges(args):
    """Grenzen der Von-bis-Filter; was keine Zahl ist, wird gemeldet und übergangen."""
    out = {}
    for k in RANGES:
        for end in ("min", "max"):
            try:
                out[f"{k}_{end}"] = clean_number(args.get(f"{k}_{end}"), NUMBERS[k][0], NUMBERS[k][1], 0, 999, 1)
            except Invalid as e:
                flash(str(e), "error")
                out[f"{k}_{end}"] = None
    return out


@bp.get("/")
@requires("baelle")
def index():
    """Ohne Suche geht es wie im Katalog hinein: Hersteller, dann Serien, dann Bälle. Sobald q in der Adresse steht, kommen gleich die Bälle."""
    a = {k: request.args.get(k, "").strip() for k in ("q", "maker", "series", "size", "finish", "sort", *(f"{k}_{end}" for k in RANGES for end in ("min", "max")))}
    here = f"NOT {OWN}" if side() else OWN
    page = {"a": a, "total": db.value(f"SELECT count(*) FROM balls WHERE {here}"), "others": db.value(f"SELECT EXISTS (SELECT 1 FROM balls WHERE NOT {OWN})"), "makers": [(x, x) for x in known("maker", here)], "series": [(x, x) for x in known("series", here)],
            "finishes": [(x["id"], x["name"]) for x in db.rows("SELECT id, name FROM ball_finishes ORDER BY lower(name)")] if side() else choices(), "NUMBERS": NUMBERS, "RANGES": RANGES, "SIZES": [(x, x) for x in SIZES],
            "browse": "q" not in request.args, "filtered": any(v for k, v in a.items() if k != "q") and "q" in request.args}
    if page["browse"] and not any(v for k, v in a.items() if k != "maker"):
        level = "series" if a["maker"] else "maker"
        groups = db.rows(f"SELECT {level} AS name, count(*) AS n FROM balls WHERE {here} AND (%(m)s = '' OR maker = %(m)s) GROUP BY {level} ORDER BY n DESC, lower({level}), {level}", {"m": a["maker"]})
        if level == "maker" or len(groups) > 1:
            return render_template("baelle/index.html", groups=groups, level=level, **page)
    like = "%" + a["q"].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    limits = ranges(a)
    where = "".join(f" AND b.{k} {op} %({k}_{end})s" for k in RANGES for end, op in (("min", ">="), ("max", "<=")) if limits[f"{k}_{end}"] is not None)
    order = f"b.{a['sort']}, " if a["sort"] in RANGES else "array_position(%(sizes)s, b.size), " if a["sort"] == "size" else ""
    found = db.rows(SELECT + f""" WHERE b.id IN (SELECT id FROM balls WHERE {here}) AND concat_ws(' ', b.maker, b.series, b.name) ILIKE %(like)s AND (%(maker)s = '' OR b.maker = %(maker)s)
                       AND (%(series)s = '' OR b.series = %(only)s) AND (%(finish)s = '' OR b.finish_id::text = %(finish)s) AND (%(size)s = '' OR b.size = %(size)s){where}
                       ORDER BY {order}lower(b.maker), lower(b.series), lower(b.name), b.id""", {**a, **limits, "sizes": list(SIZES), "like": like, "only": "" if a["series"] == NO_SERIES else a["series"]})
    return render_template("baelle/index.html", balls=found, **page)


@bp.get("/<int:bid>")
@requires("baelle")
def ball(bid):
    return render_template("baelle/ball.html", b=load(bid), NUMBERS=NUMBERS)


@bp.route("/neu", methods=["GET", "POST"], defaults={"bid": None})
@bp.route("/<int:bid>/bearbeiten", methods=["GET", "POST"])
@requires("baelle")
def edit(bid):
    if not can("baelle", "bearbeiten" if bid else "anlegen"):
        abort(403)
    b, f = load(bid) if bid else dict.fromkeys(FIELDS), request.form
    if bid and not editable(b):
        abort(403)
    if request.method == "POST":
        try:
            new = clean(f)
            if bid:
                db.run(f"UPDATE balls SET {', '.join(f'{k} = %({k})s' for k in FIELDS)} WHERE id = %(id)s", {**new, "id": bid})
            else:
                bid = db.value(f"INSERT INTO balls ({', '.join(FIELDS)}) VALUES ({', '.join(f'%({k})s' for k in FIELDS)}) RETURNING id", new)
            flash(f"Ball „{new['name']}“ gespeichert.", "ok")
            return redirect(url_for(".ball", bid=bid))
        except Invalid as e:
            flash(str(e), "error")
    values = f if f else {**b, **{k: number(b[k]) for k in NUMBERS}}
    return render_template("baelle/edit.html", b=b, bid=bid, v=values, finishes=choices(), makers=known("maker"), series=known("series"), NUMBERS=NUMBERS, SIZES=[(x, x) for x in SIZES], today=datetime.now(BERLIN).date())


def decode(raw):
    """Textdatei aus Excel, Numbers, LibreOffice oder einem Editor."""
    try:
        text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")       # UTF-16: „Unicode-Text“ aus Excel
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")                          # Excel unter Windows
    return re.sub(r"\A\s*sep=.\r?\n", "", text)


def plain(text):
    """Kleinbuchstaben ohne Umlaute, zum Vergleichen von Überschriften."""
    return text.strip().lower().translate({ord("ä"): "ae", ord("ö"): "oe", ord("ü"): "ue", ord("ß"): "ss"})


def table(text):
    """CSV mit Semikolon, Komma oder Tabulator: [(Zeilennummer, Zellen)] ohne leere Zeilen."""
    rows = csv.reader(io.StringIO(text, newline=""), delimiter=max("\t;,", key=text.strip().splitlines()[0].count))
    try:
        return [(rows.line_num, cells) for row in rows if any(cells := [v.strip() for v in row])]
    except csv.Error:
        raise Invalid("Die CSV-Datei ist beschädigt und lässt sich nicht lesen.") from None


def read_csv(raw):
    """CSV-Datei: [(Zeilennummer, {Feld: Text})] und die Überschriften, die hier nichts bedeuten."""
    text = decode(raw)
    if not text.strip() or "\0" in text:
        raise Invalid("Das ist keine lesbare CSV-Datei. Speichere die Tabelle als „CSV UTF-8“ und versuche es noch einmal.")
    found, head, unknown = [], None, []
    for line, row in table(text):
        if head is None:
            first = [re.match(r"[a-z]*", plain(h))[0] for h in row]
            head, unknown = [HEADINGS.get(w) for w in first], [h for h, w in zip(row, first) if h and w not in HEADINGS]
            twice = [COLUMNS[k] for k, n in Counter(filter(None, head)).items() if n > 1]
            lost = [COLUMNS[k] for k in ("maker", "name") if k not in head]
            if lost:
                raise Invalid(f"In der ersten Zeile fehlt die Spalte {' und '.join(lost)}.")
            if twice:
                raise Invalid(f"Die Spalte {twice[0]} kommt mehrfach vor.")
        else:
            found.append((line, None if any(row[len(head):]) else {k: v for k, v in zip(head, row) if k}))
    if not found:
        raise Invalid("Unter den Überschriften stehen keine Bälle.")
    if len(found) > MAX_ROWS:
        raise Invalid(f"Höchstens {MAX_ROWS} Bälle auf einmal. Teile die Datei bitte auf.")
    return found, unknown


def clean_row(row):
    """Zeile der CSV-Datei wie eine Eingabe im Formular prüfen; Einheiten, deutsche Daten und Kurzformen der Größe sind erlaubt."""
    if row is None:
        raise Invalid("Mehr Werte als Spalten. Enthält ein Wert das Trennzeichen, gehört er in Anführungszeichen.")
    f = {**row, **{k: re.sub(r"\s*(cm|shore|sh|g|€|eur|euro)$", "", row.get(k, ""), flags=re.IGNORECASE) for k in NUMBERS}}
    f["size"] = SIZE_WORDS.get(row.get("size", "").lower(), row.get("size"))
    day = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", row.get("bought", ""))
    if day:
        f["bought"] = f"{day[3]}-{day[2]:0>2}-{day[1]:0>2}"
    return clean(f)


def import_balls(raw):
    """Alles oder nichts. Liefert (Fehler, neue Bälle, schon vorhandene, neue Lackierungen, unbekannte Spalten)."""
    rows, unknown = read_csv(raw)
    db.run("LOCK TABLE balls, ball_finishes IN SHARE ROW EXCLUSIVE MODE")           # doppelt abgeschickt: der zweite Import sieht die Bälle des ersten
    ids, added, errors, balls = {f["name"].lower(): f["id"] for f in finishes()}, {}, [], []
    for nr, row in rows:
        try:
            ball = clean_row(row)
            finish = clean_name(row["finish"], "Die Lackierung") if row.get("finish") else ""
            if finish and finish.lower() not in ids:
                if not can("baelle", "bearbeiten"):
                    raise Invalid(f"Die Lackierung „{finish}“ gibt es noch nicht.")
                added.setdefault(finish.lower(), finish)
            balls.append((ball, finish.lower()))
        except Invalid as e:
            errors.append(f"Zeile {nr}: {e}")
    if errors:
        return errors, 0, 0, [], unknown
    for key, name in added.items():
        ids[key] = db.value("INSERT INTO ball_finishes (name) VALUES (%s) RETURNING id", (name,))
    key = lambda b: tuple(b[k] for k in FIELDS)
    there, new = Counter(map(key, db.rows("SELECT * FROM balls WHERE app_sees(owner_id, private)"))), 0
    for ball, finish in balls:
        ball["finish_id"] = ids.get(finish)
        if there[key(ball)]:                                            # dieselbe Datei noch einmal verdoppelt nichts, zwei gleiche Bälle in ihr bleiben zwei
            there[key(ball)] -= 1
            continue
        db.run(f"INSERT INTO balls ({', '.join(FIELDS)}) VALUES ({', '.join(f'%({k})s' for k in FIELDS)})", ball)
        new += 1
    return [], new, len(balls) - new, list(added.values()), unknown


@bp.route("/import", methods=["GET", "POST"])
@requires("baelle", "anlegen")
def import_():
    errors = []
    if request.method == "POST":
        try:
            file = request.files.get("file")
            if not file:
                raise Invalid("Bitte wähle eine CSV-Datei aus.")
            errors, new, old, added, unknown = import_balls(file.read())
            if not errors:
                count = lambda n: f"{n} {'Ball' if n == 1 else 'Bälle'}"
                flash(" ".join(filter(None, (f"{count(new)} importiert." if new else "Keine neuen Bälle.", old and f"{count(old)} gab es genau so schon.", added and f"Neue Lackierungen: {', '.join(added)}.",
                                             unknown and f"Nicht übernommene Spalten: {', '.join(unknown)[:300]}."))), "ok")
                return redirect(url_for(".index"))
        except Invalid as e:
            flash(str(e), "error")
    return render_template("baelle/import.html", errors=errors, COLUMNS=COLUMNS)


@bp.get("/vorlage.csv")
@requires("baelle", "anlegen")
def template():
    """Leere Tabelle mit den Überschriften; das BOM sagt Excel, dass es UTF-8 ist."""
    return Response("\ufeff" + ";".join(COLUMNS.values()) + "\r\n", mimetype="text/csv", headers={"Content-Disposition": 'attachment; filename="Baelle-Vorlage.csv"'})


@bp.post("/<int:bid>/loeschen")
@requires("baelle", "loeschen")
def delete(bid):
    b = load(bid)
    if not editable(b):
        abort(403)
    db.run("DELETE FROM balls WHERE id = %s", (bid,))
    flash(f"Ball „{b['name']}“ gelöscht.", "ok")
    return redirect(url_for(".index"))


@bp.route("/lackierungen", methods=["GET", "POST"])
@requires("baelle", "bearbeiten")
def finish_list():
    if request.method == "POST":
        try:
            name = clean_name(request.form.get("name"))
            if name.lower() in {x["name"].lower() for x in finishes()} or not db.value("INSERT INTO ball_finishes (name) VALUES (%s) ON CONFLICT DO NOTHING RETURNING id", (name,)):
                raise Invalid("Diese Lackierung gibt es schon.")
            flash(f"Lackierung „{name}“ hinzugefügt.", "ok")
            return redirect(url_for(".finish_list"))
        except Invalid as e:
            flash(str(e), "error")
    return render_template("baelle/finishes.html", finishes=finishes(), name=request.form.get("name", ""))


@bp.post("/lackierungen/<int:fid>/loeschen")
@requires("baelle", "loeschen")
def finish_delete(fid):
    f = db.row("SELECT * FROM ball_finishes WHERE id = %s", (fid,)) or abort(404)
    if not editable(f):
        abort(403)
    if db.value("SELECT EXISTS (SELECT 1 FROM balls WHERE finish_id = %s)", (fid,)):
        flash("Diese Lackierung ist noch bei Bällen eingetragen. Ändere zuerst diese Bälle.", "error")
    else:
        db.run("DELETE FROM ball_finishes WHERE id = %s", (fid,))
        flash(f"Lackierung „{f['name']}“ gelöscht.", "ok")
    return redirect(url_for(".finish_list") if can("baelle", "bearbeiten") else url_for(".index"))
