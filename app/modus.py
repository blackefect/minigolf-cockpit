"""Betriebsmodus der ganzen App. Wer was sieht, setzt die Datenbank durch (migrations/015_betriebsmodus.sql, db.py); hier stehen Umschalten und Zuordnen."""
from flask import g

from app import db, settings
from app.accounts import Invalid

MODES = {"personal": "Personal Mode", "shared": "Shared Mode"}
# Tabellen mit Besitzer (make_owned) und wie ihre Einträge heißen. Ein neues Modul trägt seine hier ein
OWNED = {"venues": "Anlagen", "courses": "Pistenpläne", "tournaments": "Turniere", "rounds": "Runden", "balls": "Bälle", "ball_finishes": "Lackierungen"}


def shared():
    return settings.get("mode") == "shared"


def editable(row):
    """Anlagen, Turniere und Lackierungen anderer sind lesbar, wenn eigene Einträge daran hängen, aber nicht änderbar."""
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
