"""Einzelne Einträge als unabhängige Kopie in einen Tenant legen. Was der Eintrag braucht (Anlage, Lackierung, Turnier), findet sich dort am Namen wieder
oder kommt mit, ohne seine Notizen. copy() läuft in modus.inside(): Neue Zeilen gehören damit von selbst mir und dem Ziel, gelesen wird ohne Zugriffsregeln."""
from flask import abort, g, url_for

from app import anlagen, baelle, db, ergebnisse, modus, pistenplaene
from app.access import can
from app.accounts import Invalid

THERE = "Das gibt es in diesem Tenant schon."


def venue_there(vid, tid):
    return db.value("SELECT t.id FROM venues t JOIN venues v ON lower(t.name) = lower(v.name) AND lower(t.place) = lower(v.place) WHERE v.id = %s AND t.tenant_id = %s ORDER BY t.id LIMIT 1", (vid, tid))


def need_venue(vid, tid):
    return venue_there(vid, tid) or db.clone("venues", vid, notes="")


def copy_venue(v, tid):
    if venue_there(v["id"], tid):
        raise Invalid(THERE)
    db.clone("venues", v["id"])


def copy_plan(c, tid):
    new = pistenplaene.duplicate(c["id"], venue_id=need_venue(c["venue_id"], tid))
    pistenplaene.own_images(new)


def copy_ball(b, tid):
    fid = b["finish_id"] and (db.value("SELECT id FROM ball_finishes WHERE tenant_id = %s AND lower(name) = lower(%s) ORDER BY id LIMIT 1", (tid, b["finish"])) or db.clone("ball_finishes", b["finish_id"]))
    db.clone("balls", b["id"], finish_id=fid)


def tournament_there(t, vid, tid):
    return db.value("""SELECT id FROM tournaments WHERE tenant_id = %(to)s AND (source <> '' AND source = %(source)s AND source_place = %(source_place)s
                       OR lower(name) = lower(%(name)s) AND venue_id = %(venue)s AND system = %(system)s AND lanes = %(lanes)s AND start_on = %(start_on)s) ORDER BY id LIMIT 1""", {**t, "to": tid, "venue": vid})


def copy_tournament(t, tid):
    """Mit meinen eigenen Runden, ohne die der anderen."""
    vid = need_venue(t["venue_id"], tid)
    if tournament_there(t, vid, tid):
        raise Invalid(THERE)
    new = db.clone("tournaments", t["id"], venue_id=vid)
    ergebnisse.join(new, g.user["id"])
    for r in t["results"]:
        if ergebnisse.own(r):
            db.clone("rounds", r["id"], venue_id=vid, tournament_id=new)


def copy_round(r, tid):
    vid, new = need_venue(r["venue_id"], tid), None
    if r["tournament_id"]:
        t = db.row("SELECT * FROM tournaments WHERE id = %s", (r["tournament_id"],))
        new = tournament_there(t, vid, tid) or db.clone("tournaments", t["id"], venue_id=vid, note="")
        ergebnisse.join(new, r["player_id"])
        db.run("UPDATE tournaments SET rounds = greatest(rounds, %s), end_on = greatest(end_on, %s) WHERE id = %s", (r["tournament_round"], r["played_on"], new))
    if db.value("""SELECT EXISTS (SELECT 1 FROM rounds WHERE tenant_id = %(to)s AND player_id = %(player_id)s AND CASE WHEN %(new)s::int IS NULL
                   THEN venue_id = %(venue)s AND system = %(system)s AND played_on = %(played_on)s AND kind = %(kind)s AND strokes = %(strokes)s::smallint[] AND tournament_id IS NULL
                   ELSE tournament_id = %(new)s AND tournament_round = %(tournament_round)s END)""", {**r, "to": tid, "new": new, "venue": vid}):
        raise Invalid(THERE)
    db.clone("rounds", r["id"], venue_id=vid, tournament_id=new)


# Art in der Adresse: (Modul, laden, kopieren, Seite, deren Parameter, was mitkommt). Ein neues Modul trägt seine hier ein
KINDS = {"anlage": ("anlagen", anlagen.load, copy_venue, "anlagen.venue", "vid", "Nur die Anlage mit ihren Angaben und Notizen, ohne Pistenpläne und Ergebnisse."),
         "plan": ("pistenplaene", pistenplaene.load_course, copy_plan, "pistenplaene.course", "cid", "Der Pistenplan mit allen Bahnen, Läufen, Hinweisen und Bildern. Fehlt die Anlage dort, kommt sie ohne ihre Notizen mit."),
         "ball": ("baelle", baelle.load, copy_ball, "baelle.ball", "bid", "Der Ball mit allen Angaben, auch Kaufdatum und Kaufpreis."),
         "turnier": ("ergebnisse", ergebnisse.load_tournament, copy_tournament, "ergebnisse.tournament", "tid", "Das Turnier mit deinen eigenen Runden, ohne die der anderen. Fehlt die Anlage dort, kommt sie ohne ihre Notizen mit."),
         "runde": ("ergebnisse", ergebnisse.load_round, copy_round, "ergebnisse.round_", "rid", "Die Runde mit ihrer Notiz. Fehlen Anlage oder Turnier dort, kommen sie ohne ihre Notizen mit.")}

NAMES = {"anlage": "eine Anlage", "plan": "einen Pistenplan", "ball": "einen Ball", "turnier": "ein Turnier", "runde": "eine Runde"}


def allowed(kind, row):
    return modus.editable(row) and (kind != "runde" or ergebnisse.own(row))


def load(kind, iid):
    """Eintrag, den ich im jetzigen Arbeitsbereich sehe und kopieren darf, und seine Seite."""
    module, get, _, page, key, _ = KINDS.get(kind) or abort(404)
    if not can(module):
        abort(403)
    row = get(iid)
    if not allowed(kind, row):
        abort(403)
    return row, url_for(page, **{key: iid})


def copy(kind, row, tid):
    KINDS[kind][2](row, tid)
