"""PDF einlesen: Cockpit-PDFs tragen ihren Plan als Anhang in sich (pack, unpack), aus allen anderen werden Bilder (heights, render)."""
import io
import json
import threading
from contextlib import contextmanager

import pypdfium2
from werkzeug.datastructures import FileStorage

from app.accounts import Invalid
from app.pistenplaene import plan

PLAN = "pistenplan.json"
VERSION = 1
MAX_PAGES = 60
LANE = ("nr", "name", "notes", "drawing", "runs", "target", "art", "map_x", "map_y")
BUSY = threading.Lock()                 # pdfium verträgt nur einen Aufruf zur Zeit


@contextmanager
def opened(data):
    with BUSY:
        doc = None
        try:
            doc = pypdfium2.PdfDocument(data)
            yield doc
        except pypdfium2.PdfiumError:
            raise Invalid("Dieses PDF lässt sich nicht lesen. Vielleicht ist es beschädigt oder mit einem Passwort geschützt.")
        finally:
            if doc:
                doc.close()


# --- Cockpit-PDF ----------------------------------------------------------------------------------

def pack(course, lanes, images):
    """Anhänge für das PDF: der Plan als JSON, dazu seine Bilder. Nur, was das PDF ohnehin zeigt; keine Konten und keine Fassungen."""
    used = [i for i in dict.fromkeys([course["map_id"], *(b["image_id"] for b in lanes)]) if i]
    name = {i: f"bild-{n}.jpg" for n, i in enumerate(used, 1)}
    data = {"version": VERSION, **{k: course[k] for k in ("name", "system", "notes", "source")}, "map": name.get(course["map_id"]),
            "lanes": [{**{k: b[k] for k in LANE}, "image": name.get(b["image_id"])} for b in lanes]}
    return {PLAN: json.dumps(data, ensure_ascii=False).encode(), **{name[i]: bytes(images(i)) for i in used}}


def unpack(data, systems, max_lanes):
    """Plan aus einem Cockpit-PDF, geprüft wie eine Eingabe im Browser; None bei jedem anderen PDF. Bilder kommen als Dateien für plan.read_photo."""
    with opened(data) as doc:
        found = [doc.get_attachment(i) for i in range(min(doc.count_attachments(), max_lanes + 2))]
        files = {a.get_name(): a for a in found}
        if PLAN not in files:
            return None
        files = {name: bytes(a.get_data()) for name, a in files.items()}
    try:
        raw = json.loads(files[PLAN])
        if raw["version"] != VERSION or raw["system"] not in systems or not 1 <= len(raw["lanes"]) <= max_lanes:
            raise ValueError
        photo = lambda name: FileStorage(io.BytesIO(files[name]), name) if name else None
        place = lambda v: None if v is None else round(plan.number(v, 0, 10000))
        lanes = [{"nr": b["nr"], "name": plan.string(b["name"], 60), "notes": plan.string(b["notes"]), "art": b["art"] if b["art"] in plan.ARTS else None, "image": photo(b["image"]),
                  "map_x": place(b["map_x"]), "map_y": place(b["map_y"]), **{k: json.dumps(b[k]) for k in ("drawing", "runs", "target")}} for b in raw["lanes"]]
        if sorted(b["nr"] for b in lanes) != list(range(1, len(lanes) + 1)):
            raise ValueError
        return {"system": raw["system"], "name": plan.string(raw["name"], 80), **{k: plan.string(raw[k]) for k in ("notes", "source")}, "map": photo(raw["map"]), "lanes": lanes}
    except plan.BROKEN:
        raise Invalid("Dieses PDF stammt aus dem Cockpit, aber die Angaben darin sind beschädigt. Lade es dort noch einmal herunter.")


# --- Andere PDFs --------------------------------------------------------------------------------------

def heights(data):
    """Höhe jeder Seite bei Breite 1000."""
    with opened(data) as doc:
        if not 1 <= len(doc) <= MAX_PAGES:
            raise Invalid(f"Das PDF darf höchstens {MAX_PAGES} Seiten haben.")
        sizes = [doc[i].get_size() for i in range(len(doc))]
    if not all(w > 0 and 1 / 10 <= h / w <= 10 for w, h in sizes):
        raise Invalid("Eine Seite des PDFs ist zu schmal oder zu breit.")
    return [round(1000 * h / w) for w, h in sizes]


def turned(height, turn):
    """Höhe einer Seite bei Breite 1000 nach turn Vierteldrehungen."""
    return round(1_000_000 / height) if turn % 2 else height


def render(data, page, size, area=(0, 0, 1, 1), turn=0):
    """Ausschnitt (x, y, Breite, Höhe als Anteil der Seite) als JPEG, die lange Seite size Bildpunkte. turn dreht die Seite vorher in Vierteln nach rechts."""
    x, y, w, h = area
    with opened(data) as doc:
        p = doc[page]
        W, H = p.get_size()
        if turn % 2:
            W, H = H, W
        img = p.render(scale=size / max(w * W, h * H), rotation=90 * turn, crop=(x * W, max(0, 1 - y - h) * H, max(0, 1 - x - w) * W, y * H)).to_pil().convert("RGB")
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=92)
    return buf.getvalue()
