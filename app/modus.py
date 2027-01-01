"""Betriebsmodus der ganzen App und Freigaben zwischen Konten. Wer was sieht, setzt die Datenbank durch (migrations/015_betriebsmodus.sql, 016_freigaben.sql, db.py)."""
from flask import g, request

from app import db, settings
from app.access import MODULES, can
from app.accounts import Invalid

MODES = {"personal": "Personal Mode", "shared": "Shared Mode"}
# Tabellen mit Besitzer (make_owned) und wie ihre Einträge heißen. Ein neues Modul trägt seine hier ein
OWNED = {"venues": "Anlagen", "courses": "Pistenpläne", "tournaments": "Turniere", "rounds": "Runden", "balls": "Bälle", "ball_finishes": "Lackierungen"}


OWN = "app_sees(owner_id, private) IS TRUE"           # wie editable(), in SQL
# Woran eigene Einträge hängen dürfen. Nur Freigegebenes ist lesbar, aber nicht wählbar: sonst könnte der Besitzer es nicht mehr ändern
USABLE_VENUE = "(app_sees(owner_id, private) OR uses_venue(id))"
USABLE_TOURNAMENT = "(app_sees(owner_id, private) OR uses_tournament(id))"


def shared():
    return settings.get("mode") == "shared"


def editable(row):
    """Einträge anderer sind lesbar, wenn sie freigegeben sind oder eigene daran hängen, aber nicht änderbar."""
    return row["owner_id"] == g.user["id"] or not (shared() or row["private"])


def unassigned():
    """{Tabelle: Zahl} der Einträge ohne Besitzer. Lackierungen ohne Besitzer sind die gemeinsame Auswahl."""
    with db.unscoped():
        found = {t: db.value(f"SELECT count(*) FROM {t} WHERE owner_id IS NULL") for t in OWNED if t != "ball_finishes"}
    return {t: n for t, n in found.items() if n}


def blocks_deletion(uid):
    """Gehören dem Konto Einträge, die ohne es niemand mehr sähe?"""
    with db.unscoped():
        return any(db.value(f"SELECT EXISTS (SELECT 1 FROM {t} WHERE owner_id = %s AND (private OR %s))", (uid, shared())) for t in OWNED)


def switch(to, owners):
    """Modus wechseln. Vor dem Shared Mode braucht jeder Eintrag einen Besitzer: owners = {Tabelle: Konto}."""
    with db.unscoped():
        if to == "shared":
            db.run(f"LOCK TABLE users, {', '.join(OWNED)} IN SHARE ROW EXCLUSIVE MODE")
            for t in unassigned():
                if not db.value("SELECT EXISTS (SELECT 1 FROM users WHERE id::text = %s)", (owners.get(t) or "",)):
                    raise Invalid(f"Bitte wähle, wem die {OWNED[t]} ohne Zuordnung gehören sollen.")
                db.run(f"UPDATE {t} SET owner_id = %s WHERE owner_id IS NULL", (int(owners[t]),))
        settings.save(mode=to)


def private_entries():
    """{Name: Zahl} meiner Einträge, die im Personal Mode nur ich sehe."""
    found = {name: db.value(f"SELECT count(*) FROM {t} WHERE owner_id = %s AND private", (g.user["id"],)) for t, name in OWNED.items()}
    return {} if shared() else {name: n for name, n in found.items() if n}


def release():
    for t in OWNED:
        db.run(f"UPDATE {t} SET private = false WHERE owner_id = %s AND private", (g.user["id"],))


# --- Freigaben: eigene Einträge eines Moduls für ein anderes Konto zum Lesen ---------------

def shareable():
    return {m.key: m.name for m in MODULES.values() if not m.admin and can(m.key)}


def shares(given=True):
    """[(Konto, Name, Module)]: was ich freigebe oder mir freigegeben ist."""
    mine, other = ("owner_id", "user_id") if given else ("user_id", "owner_id")
    found = db.rows(f"""SELECT u.id, u.name, array_agg(s.module) AS modules FROM shares s JOIN users u ON u.id = s.{other} WHERE s.{mine} = %s GROUP BY u.id ORDER BY lower(u.name), u.id""", (g.user["id"],))
    return [(r["id"], r["name"], [m.name for m in MODULES.values() if m.key in r["modules"]]) for r in found]


def share(ident, modules):
    """Freigabe für ein Konto setzen; eine frühere wird ersetzt. Liefert den Namen."""
    ident = (ident or "").strip().lower()
    other = db.row("SELECT id, name FROM users WHERE (username = %(i)s OR email = %(i)s) AND status = 'active'", {"i": ident})
    if not other:
        raise Invalid("Es gibt kein aktives Konto mit diesem Benutzernamen oder dieser E-Mail-Adresse.")
    if other["id"] == g.user["id"]:
        raise Invalid("Das ist dein eigenes Konto.")
    modules = [m for m in shareable() if m in modules]
    if not modules:
        raise Invalid("Bitte wähle aus, was du freigeben möchtest.")
    unshare(other["id"])
    for m in modules:
        db.run("INSERT INTO shares (owner_id, user_id, module) VALUES (%s, %s, %s)", (g.user["id"], other["id"], m))
    return other["name"]


def unshare(uid):
    db.run("DELETE FROM shares WHERE owner_id = %s AND user_id = %s", (g.user["id"], uid))


def from_other(row):
    """„von Ada“ bei freigegebenen Einträgen anderer, sonst leer."""
    if editable(row):
        return ""
    if "sharers" not in g:
        g.sharers = {uid: name for uid, name, _ in shares(False)}
    return f"von {g.sharers[row['owner_id']]}" if row["owner_id"] in g.sharers else ""


# Listen zeigen Geteiltes getrennt vom eigenen Bestand: im Reiter „Geteilt“, in der Adresse ?geteilt=1

def side():
    """Der gewählte Reiter als Teil der Adresse."""
    return {"geteilt": 1} if "geteilt" in request.args else {}


def side_of(row):
    """Der Reiter, in dem dieser Eintrag steht."""
    return {} if editable(row) else {"geteilt": 1}


def on_side(rows):
    return [r for r in rows if side_of(r) == side()]
