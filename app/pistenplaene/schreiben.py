"""Pistenplan aus einer Tabelle (CSV, Zellen aus Excel) oder aus Text lesen. Ohne Datenbank und Web.

read() liefert {"notes": Notizen zum Plan, "lanes": {Nummer: {name, notes, runs: [{Feld: Text, mehr: [{k, v}]}]}}}.
Was keine bekannte Bedeutung hat, geht nicht verloren: unbekannte Spalten und Wörter werden eigene Angaben des Laufs, freier Text seine Beschreibung."""
import re

from app.accounts import Invalid
from app.baelle import decode, plain, table
from app.pistenplaene import plan

MAX_LINES = 5000
COLUMNS = ("Bahn", "Bahnname", "Hinweise", "Lauf", "Beschreibung", "Bälle", "Balltemperatur", "Richtung", "Ablegen", "Farbe", "Quelle")       # Spalten der Vorlage
# Überschrift einer Spalte oder Wort vor dem Doppelpunkt, siehe key() → Feld
WORDS = {"bahn": "nr", "bahnnr": "nr", "bahnnummer": "nr", "loch": "nr", "piste": "nr", "nr": "nr", "nummer": "nr", "bahnname": "title", "hindernis": "title", "name": "title",
         "hinweis": "notes", "hinweise": "notes", "notiz": "notes", "notizen": "notes", "bemerkung": "notes", "bemerkungen": "notes", "anmerkung": "notes", "anmerkungen": "notes",
         "lauf": "name", "laufname": "name", "variante": "name", "beschreibung": "text", "spielweise": "text", "text": "text", "ball": "baelle", "baelle": "baelle",
         "balltemperatur": "temperatur", "temperatur": "temperatur", "temp": "temperatur", "richtung": "richtung", "ablegen": "ablegen", "ablage": "ablegen", "ablagepunkt": "ablegen", "ablegepunkt": "ablegen",
         "farbe": "farbe", "quelle": "quelle"}
COLOR_WORDS = {plain(name): code for code, name in plan.COLORS.items()}
LANE = re.compile(r"\W*(?:bahn|loch|piste)\s*(?:nr\.?|nummer)?\s*(\d{1,3})\b(.*)", re.IGNORECASE)
SEVERAL = re.compile(r"\s*(?:-|–|bis|/|,|und|\+)\s*\d{1,3}\s*(?::.*)?$", re.IGNORECASE)       # „Bahn 1 bis 3“
NUMBERED = re.compile(r"\s*(\d{1,2})\s*(?:[.):]\s+(.*)|[.):]?\s*$)")                          # „1. Pyramide“, „1)“, „1“
PAIR = re.compile(r"([^\W\d_][^:]{0,40}?)\s*:(?!//)\s*(.*)")
RUN = re.compile(r"(?:lauf|variante)\s*\d*", re.IGNORECASE)


def key(text):
    return WORDS.get(re.sub("[^a-z]", "", plain(text)))


def read(raw, last):
    """raw: Datei oder eingefügter Text, last: höchste erlaubte Bahnnummer."""
    text = raw if isinstance(raw, str) else decode(raw)
    if "\0" in text:
        raise Invalid("Das ist keine lesbare Datei. Möglich sind CSV und einfacher Text, aber keine Excel- oder Word-Datei.")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.count("\n") > MAX_LINES:
        raise Invalid(f"Das sind mehr als {MAX_LINES} Zeilen. Teile den Import bitte auf.")
    head = re.split("[;,\t]", next((line for line in text.split("\n") if line.strip()), ""))
    book = Book(last)
    (read_table if len(head) > 1 and any(key(h) == "nr" and not re.search(r"\d", h) for h in head) else read_text)(text, book)
    if not book.lanes:
        raise Invalid("Darin ist keine Bahn zu erkennen. In einer Tabelle braucht es oben eine Spalte „Bahn“, in einem Text vor jeder Bahn eine Zeile wie „Bahn 1“.")
    return {"notes": book.notes, "lanes": book.lanes}


class Book:
    def __init__(self, last):
        self.notes, self.lanes, self.last = "", {}, last

    def lane(self, nr):
        if not 1 <= int(nr) <= self.last:
            raise Invalid(f"Bahn {nr} gibt es nicht. Ein Pistenplan hat höchstens {self.last} Bahnen.")
        return self.lanes.setdefault(int(nr), {"name": "", "notes": "", "runs": []})


def join(target, field, text):
    target[field] = f"{target[field]}\n{text}" if target.get(field) else text


def put(lane, run, field, label, value):
    """Einen Wert an seine Stelle: zur Bahn oder zum Lauf."""
    if field == "title":
        lane["name"] = lane["name"] or value
    elif field == "notes":
        if f"\n{value}\n" not in f"\n{lane['notes']}\n":              # steht in Tabellen oft in jeder Zeile der Bahn
            join(lane, "notes", value)
    elif field == "farbe" and plain(value) in COLOR_WORDS:
        run["farbe"] = COLOR_WORDS[plain(value)]
    elif field and field != "farbe":
        join(run, field, value)
    else:
        run["mehr"].append({"k": label[:80], "v": value})


def read_table(text, book):
    (_, head), *rows = table(text)
    fields = [key(h) for h in head]
    nr_at = next((i for i, h in enumerate(head) if key(h) == "nr" and not re.search(r"\d", h)), None)
    if nr_at is None:
        raise Invalid("In der ersten Zeile ist die Spalte „Bahn“ nicht zu erkennen. Enthält eine Überschrift Komma oder Semikolon, lass es bitte weg.")
    lane = None
    for line, cells in rows:
        nr = re.fullmatch(r"\D*?(\d{1,3})\.?", cells[nr_at]) if len(cells) > nr_at else None
        if nr:
            lane = book.lane(nr[1])
        elif len(cells) > nr_at and cells[nr_at] or lane is None:        # leer: noch ein Lauf derselben Bahn
            raise Invalid(f"Zeile {line}: In der Spalte „{head[nr_at]}“ fehlt die Nummer der Bahn.")
        if any(cells[len(head):]):
            raise Invalid(f"Zeile {line}: Mehr Werte als Spalten. Enthält ein Wert das Trennzeichen, gehört er in Anführungszeichen.")
        run = {"mehr": []}
        for i, value in enumerate(cells[:len(head)]):
            if value and i != nr_at:
                put(lane, run, fields[i] if fields[i] != "nr" else None, head[i], value)
        if run != {"mehr": []}:
            lane["runs"].append(run)


def read_text(text, book):
    lines = [line.strip() for line in text.split("\n")]
    named = any(LANE.match(line) for line in lines)                     # sonst dürfen die Bahnen auch nur „1.“, „2.“ heißen
    lane = run = None
    rest, into, nr = "", None, 0                                        # rest: was hinter der Bahnnummer steht; into: Feld, dessen Wert erst in den nächsten Zeilen folgt

    def close():
        """Hinter der Nummer steht der Name der Bahn, wenn darunter noch etwas folgt, sonst alles, was es zu ihr gibt."""
        if rest and (lane["runs"] or lane["notes"]) and not lane["name"] and len(rest) <= 60:
            lane["name"] = rest
        elif rest:
            first = lane["runs"][0] if lane["runs"] else current()
            first["text"] = "\n".join(filter(None, (rest, first.get("text"))))

    def current():
        nonlocal run
        if run is None:
            run = {"mehr": []}
            lane["runs"].append(run)
        return run

    for line in lines:
        m = LANE.match(line) if named else NUMBERED.fullmatch(line)
        if m and (named or int(m[1]) > nr):
            if lane:
                close()
            if named and SEVERAL.match(m[2]):
                raise Invalid(f"„{line[:60]}“ nennt mehrere Bahnen auf einmal. Schreibe bitte jede Bahn einzeln.")
            nr, run, rest, into = int(m[1]), None, "", None
            lane = book.lane(nr)
            line = (m[2] or "").lstrip(" \t.:)*_#–—-").rstrip(" \t*_#")
            if not (pair := PAIR.fullmatch(line)) or not key(pair[1]):
                rest = line
                continue
        if lane is None:
            book.notes = f"{book.notes}\n{line}".strip()
            continue
        line = re.sub(r"^(?:[*•–—-]\s+)+", "", line)
        if not line:
            into = None
            continue
        pair = PAIR.fullmatch(line)
        field = key(pair[1]) if pair else None
        if RUN.fullmatch(line) or field == "name":                      # ein weiterer Lauf
            name = (pair[2] if pair else "") or line.rstrip(" :")
            if run is None or set(run) != {"mehr"} or run["mehr"]:
                run = None
            current()["name"] = name
            into = None
        elif pair and field and field != "nr":
            into = None if pair[2] else field
            if pair[2]:
                put(lane, {} if field in ("title", "notes") else current(), field, pair[1], pair[2])
        elif pair and pair[2] and len(pair[1].split()) < 4:
            current()["mehr"].append({"k": pair[1], "v": pair[2]})
            into = None
        else:
            put(lane, {} if into in ("title", "notes") else current(), into or "text", "Farbe", line)
            into = None if into == "title" else into                    # ein Name ist nur eine Zeile lang
    if lane:
        close()


def runs_for(nr, lane, back, field):
    """Läufe einer Bahn fertig zum Speichern; ihre Linien beginnen wie neue im Editor."""
    if len(lane["name"]) > 60 or len(lane["notes"]) > 4000:
        raise Invalid(f"Bahn {nr}: {'Der Bahnname' if len(lane['name']) > 60 else 'Der Hinweis'} ist zu lang.")
    if len(lane["runs"]) > 30:
        raise Invalid(f"Bahn {nr} hat mehr als 30 Läufe.")
    out = []
    for i, r in enumerate(lane["runs"], 1):
        try:
            out.append(plan.clean_run({**{k: r.get(k, "") for k in plan.TEXTS}, "name": r.get("name") or f"Lauf {i}", "farbe": r.get("farbe", ""), "temperatur": r.get("temperatur", ""),
                                       "zeigen": True, "abl": [], "mehr": r["mehr"], "dauer": 5, "p": plan.first_line(back, field)}, back["height"]))
        except plan.BROKEN:
            raise Invalid(f"Bahn {nr}, Lauf {i}: Ein Name darf höchstens 80 Zeichen lang sein, jeder andere Text 4000, und es gibt höchstens 30 eigene Angaben.") from None
    return plan.own_colors(out)
