"""Modul Ergebnismanagement: Runden Bahn für Bahn, Turniere mit Rangliste und Statistik. Gespielt wird auf einer Anlage in einer Art, Spieler sind die Konten."""
from datetime import date, datetime
from itertools import groupby

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app import BERLIN, db
from app.access import can, requires
from app.accounts import Invalid, clean_name
from app.pistenplaene import MAX_LANES, SYSTEMS, named

bp = Blueprint("ergebnisse", __name__, url_prefix="/ergebnisse")

KINDS = {"training": "Training", "turnier": "Turnier"}
MAX_ROUNDS = 10
MONTHS = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
ROUNDS = """SELECT r.*, u.name AS player, cardinality(r.strokes) AS lanes, v.name AS venue, v.place, t.name AS tournament, x.total, x.aces
            FROM rounds r JOIN users u ON u.id = r.player_id JOIN venues v ON v.id = r.venue_id LEFT JOIN tournaments t ON t.id = r.tournament_id
            CROSS JOIN LATERAL (SELECT sum(s)::int AS total, count(*) FILTER (WHERE s = 1) AS aces FROM unnest(r.strokes) s) x"""

bp.add_app_template_filter(lambda d: d.strftime("%d.%m.%Y"), "tag")
bp.add_app_template_filter(lambda v: f"{v:.2f}".replace(".", ","), "schnitt")


# --- Laden und Prüfen ----------------------------------------------------------------------

def today():
    return datetime.now(BERLIN).date()


def titled(r):
    """Titel „Anlage · Art“, bei ungewöhnlicher Bahnzahl mit dieser."""
    title = named({**r, "name": ""})["title"]
    return {**r, "title": title if r["lanes"] == 18 else f"{title} · {r['lanes']} {'Bahn' if r['lanes'] == 1 else 'Bahnen'}"}


def find_rounds(where="", args=()):
    return [titled(r) for r in db.rows(f"{ROUNDS} {where} ORDER BY r.played_on DESC, r.id DESC", args)]


def load_round(rid):
    return (find_rounds("WHERE r.id = %s", (rid,)) or abort(404))[0]


def players(also=()):
    """Wer spielen kann: freigeschaltete Konten, dazu die in also."""
    return [(p["id"], p["name"]) for p in db.rows("SELECT id, name FROM users WHERE status = 'active' OR id = ANY(%s) ORDER BY lower(name), id", (list(also),))]


def venues():
    return [(v["id"], ", ".join(t for t in (v["name"], v["place"]) if t)) for v in db.rows("SELECT id, name, place FROM venues ORDER BY lower(name), lower(place)")]


def clean_place(f):
    """Wo gespielt wird: (Anlage, Art, Zahl der Bahnen)."""
    count = f.get("lanes", "").strip()
    if f.get("venue_id") not in {str(v) for v, _ in venues()}:
        raise Invalid("Bitte wähle die Anlage aus.")
    if f.get("system") not in SYSTEMS:
        raise Invalid("Bitte wähle die Art der Anlage.")
    if count not in {str(n) for n in range(1, MAX_LANES + 1)}:
        raise Invalid(f"Eine Runde hat 1 bis {MAX_LANES} Bahnen.")
    return int(f["venue_id"]), f["system"], int(count)


def clean_day(text, label="Das Datum"):
    try:
        day = date.fromisoformat(text or "")
    except ValueError:
        raise Invalid(f"{label} fehlt oder ist ungültig.") from None
    if day.year < 1950:
        raise Invalid(f"{label} liegt vor 1950.")
    return day


def clean_note(text):
    return (text or "").replace("\r\n", "\n").strip()[:500]


def clean_strokes(f, pid, name, count):
    out = []
    for nr in range(1, count + 1):
        value = f.get(f"s_{pid}_{nr}", "").strip()
        if value not in tuple("1234567"):
            raise Invalid(f"{name}, Bahn {nr}: Bitte 1 bis 7 Schläge eintragen.")
        out.append(int(value))
    return out


def clean_played(f, t):
    """Spieltag: nicht in der Zukunft und im Turnier nur an seinen Tagen."""
    day = clean_day(f.get("played_on"))
    if day > today():
        raise Invalid("Das Datum liegt in der Zukunft.")
    if t and not t["start_on"] <= day <= t["end_on"]:
        raise Invalid("An diesem Tag findet das Turnier nicht statt. Ändere das Datum hier oder den Zeitraum beim Turnier.")
    return day


def filtered():
    """Runden nach den Filtern in der Adresse; Unbrauchbares wird gemeldet und übergangen. Liefert (Filter, Runden)."""
    a = {k: request.args.get(k, type=int) or "" for k in ("player", "venue", "tournament")}
    a["system"] = request.args.get("system") if request.args.get("system") in SYSTEMS else ""
    a["kind"] = request.args.get("kind") if request.args.get("kind") in KINDS else ""
    for k, label in (("from", "„Von“"), ("to", "„Bis“")):
        try:
            a[k] = clean_day(request.args[k], label) if request.args.get(k) else ""
        except Invalid as e:
            flash(str(e), "error")
            a[k] = ""
    cond = [f"{sql} %({k})s" for k, sql in (("player", "r.player_id ="), ("venue", "r.venue_id ="), ("system", "r.system ="), ("tournament", "r.tournament_id ="), ("kind", "r.kind ="),
                                            ("from", "r.played_on >="), ("to", "r.played_on <=")) if a[k]]
    return a, find_rounds("WHERE " + " AND ".join(cond) if cond else "", a)


def filter_options():
    return {"players": [(p["id"], p["name"]) for p in db.rows("SELECT id, name FROM users u WHERE EXISTS (SELECT 1 FROM rounds WHERE player_id = u.id) ORDER BY lower(name), id")],
            "venues": venues(), "SYSTEMS": SYSTEMS, "tournaments": [(t["id"], t["name"]) for t in db.rows("SELECT id, name FROM tournaments ORDER BY start_on DESC, id DESC")], "KINDS": KINDS}


# --- Runden ---------------------------------------------------------------------------------

@bp.get("/")
@requires("ergebnisse")
def index():
    a, found = filtered()
    return render_template("ergebnisse/index.html", rounds=found, a=a, **filter_options())


@bp.get("/<int:rid>")
@requires("ergebnisse")
def round_(rid):
    """Eine Runde, eingeordnet unter den vergleichbaren Runden: gleiche Anlage, Art, Bahnzahl und Training oder Turnier."""
    r = load_round(rid)
    same = find_rounds("WHERE r.venue_id = %s AND r.system = %s AND cardinality(r.strokes) = %s AND r.kind = %s", (r["venue_id"], r["system"], r["lanes"], r["kind"]))
    own = [x for x in same if x["player_id"] == r["player_id"]]
    mates = [x for x in same if x["player_id"] != r["player_id"] and all(x[k] == r[k] for k in ("played_on", "tournament_id", "tournament_round"))]
    lanes = [{"nr": i + 1, "strokes": s, "average": sum(x["strokes"][i] for x in own) / len(own)} for i, s in enumerate(r["strokes"])]
    return render_template("ergebnisse/round.html", r=r, lanes=lanes, mates=sorted(mates, key=lambda x: (x["total"], x["player"].lower())), runs=len(own),
                           place=1 + sum(x["total"] < r["total"] for x in own), best=min(x["total"] for x in own), record=min(x["total"] for x in same), KINDS=KINDS)


@bp.route("/neu", methods=["GET", "POST"])
@requires("ergebnisse", "anlegen")
def entry():
    """Erst Anlage, Art und Spieler wählen, dann den Spielzettel ausfüllen. Die Wahl steht in der Adresse, im Turnier zusätzlich Turnier und Runde."""
    if request.method == "POST":
        db.run("SELECT pg_advisory_xact_lock(4712)")                    # doppelt abgeschickt: die zweite Anfrage sieht die Runden der ersten
    tid, turn, chosen = request.args.get("tournament", type=int), request.args.get("round", type=int), request.args.getlist("player", type=int)
    t = load_tournament(tid) if tid else None
    if t:
        if not turn or not 1 <= turn <= t["rounds"]:
            abort(404)
        done = {r["player_id"] for r in t["results"] if r["tournament_round"] == turn}
        if done & set(chosen):
            flash(f"Runde {turn} ist für mindestens einen dieser Spieler schon erfasst.", "error")
            return redirect(url_for(".tournament", tid=tid))
        choice = [(p, name) for p, name in t["players"] if p not in done]
    else:
        choice = players()
    place, error = (t["venue_id"], t["system"], t["lanes"]) if t else None, "Bitte wähle mindestens einen Spieler."
    if not t:
        try:
            place = clean_place(request.args)
        except Invalid as e:
            error = str(e)
    chosen = [(p, name) for p, name in choice if p in chosen]
    if not place or not chosen:
        if "go" in request.args:
            flash(error, "error")
        return render_template("ergebnisse/choose.html", t=t, turn=turn, choice=choice, picked=[p for p, _ in chosen] or [g.user["id"]], venues=venues(), SYSTEMS=SYSTEMS, MAX_LANES=MAX_LANES)
    vid, system, lanes = place
    title = titled(db.row("SELECT name AS venue, place, %s AS system, %s::int AS lanes FROM venues WHERE id = %s", (system, lanes, vid)))["title"]
    f, repeated = request.form, []
    if request.method == "POST":
        try:
            day, note = clean_played(f, t), clean_note(f.get("note"))
            kind = "turnier" if t else f.get("kind")
            if kind not in KINDS:
                raise Invalid("Bitte wähle Training oder Turnier.")
            scores = [(p, name, clean_strokes(f, p, name, lanes)) for p, name in chosen]
            for p, name, strokes in scores:                             # im Turnier enden Runden oft gleich, dort zählt erst Bahn für Bahn dasselbe
                before = find_rounds("WHERE r.player_id = %s AND r.venue_id = %s AND r.system = %s AND r.played_on = %s", (p, vid, system, day))
                if any(x["strokes"] == strokes or x["total"] == sum(strokes) and not (t and x["tournament_id"] == tid) for x in before):
                    repeated.append(name)
            if not repeated or f.get("again"):
                for p, _, strokes in scores:
                    rid = db.value("""INSERT INTO rounds (player_id, venue_id, system, played_on, kind, strokes, note, tournament_id, tournament_round)
                                      VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""", (p, vid, system, day, kind, strokes, note, tid, turn if t else None))
                flash("Runde gespeichert." if len(scores) == 1 else f"{len(scores)} Runden gespeichert.", "ok")
                return redirect(url_for(".tournament", tid=tid) if t else url_for(".round_", rid=rid))
        except Invalid as e:
            flash(str(e), "error")
    # Der Entwurf im Browser gilt, bis für diese Spieler hier eine neue Runde gespeichert ist
    last = db.value("SELECT max(id) FROM rounds WHERE player_id = ANY(%s) AND venue_id = %s", ([p for p, _ in chosen], vid))
    day = min(max(today(), t["start_on"]), t["end_on"]) if t else today()
    return render_template("ergebnisse/sheet.html", title=title, lanes=lanes, t=t, turn=turn, chosen=chosen, f=f, repeated=repeated, old={"played_on": day, "kind": "training"}, r=None,
                           today=today(), KINDS=KINDS, draft=f"runde-{g.user['id']}-{last}-{request.query_string.decode()}")


@bp.route("/<int:rid>/bearbeiten", methods=["GET", "POST"])
@requires("ergebnisse", "bearbeiten")
def edit(rid):
    r, f = load_round(rid), request.form
    t = load_tournament(r["tournament_id"]) if r["tournament_id"] else None
    if request.method == "POST":
        try:
            kind = "turnier" if t else f.get("kind")
            if kind not in KINDS:
                raise Invalid("Bitte wähle Training oder Turnier.")
            db.run("UPDATE rounds SET played_on = %s, kind = %s, strokes = %s, note = %s WHERE id = %s",
                   (clean_played(f, t), kind, clean_strokes(f, r["player_id"], r["player"], len(r["strokes"])), clean_note(f.get("note")), rid))
            flash("Runde gespeichert.", "ok")
            return redirect(url_for(".round_", rid=rid))
        except Invalid as e:
            flash(str(e), "error")
    old = {**r, **{f"s_{r['player_id']}_{nr}": s for nr, s in enumerate(r["strokes"], 1)}}
    return render_template("ergebnisse/sheet.html", title=r["title"], lanes=r["lanes"], t=t, turn=r["tournament_round"], chosen=[(r["player_id"], r["player"])], f=f, old=old, r=r,
                           today=today(), KINDS=KINDS)


@bp.post("/<int:rid>/loeschen")
@requires("ergebnisse", "loeschen")
def delete(rid):
    r = load_round(rid)
    db.run("DELETE FROM rounds WHERE id = %s", (rid,))
    flash(f"Runde von {r['player']} gelöscht.", "ok")
    return redirect(url_for(".tournament", tid=r["tournament_id"]) if r["tournament_id"] else url_for(".index"))


# --- Turniere -------------------------------------------------------------------------------

def load_tournament(tid):
    """Turnier mit Teilnehmern (players), Runden (results) und Rangliste (standings)."""
    t = db.row("SELECT t.*, v.name AS venue, v.place FROM tournaments t JOIN venues v ON v.id = t.venue_id WHERE t.id = %s", (tid,)) or abort(404)
    t = {**titled(t), "results": find_rounds("WHERE r.tournament_id = %s", (tid,)),
         "players": [(p["id"], p["name"]) for p in db.rows("""SELECT u.id, u.name FROM tournament_players tp JOIN users u ON u.id = tp.player_id
                                                              WHERE tp.tournament_id = %s ORDER BY lower(u.name), u.id""", (tid,))]}
    return {**t, "standings": standings(t)}


def standings(t):
    """Rangfolge: mehr gespielte Runden vor weniger (nach einem Cut), dann weniger Schläge, dann mehr Asse. Gleichstand teilt sich den Platz."""
    table = []
    for p, name in t["players"]:
        mine = sorted((r for r in t["results"] if r["player_id"] == p), key=lambda r: r["tournament_round"])
        table.append({"player_id": p, "player": name, "rounds": mine, "played": {r["tournament_round"]: r["total"] for r in mine}, "total": sum(r["total"] for r in mine), "aces": sum(r["aces"] for r in mine)})
    order = lambda x: (-len(x["rounds"]), x["total"], -x["aces"])
    table.sort(key=order)
    for i, x in enumerate(table):
        x["place"] = None if not x["rounds"] else table[i - 1]["place"] if i and order(x) == order(table[i - 1]) else i + 1
    return table


@bp.get("/turniere/")
@requires("ergebnisse")
def tournaments():
    found = [load_tournament(t["id"]) for t in db.rows("SELECT id FROM tournaments ORDER BY start_on DESC, id DESC")]
    return render_template("ergebnisse/tournaments.html", tournaments=found, venues=venues())


@bp.get("/turniere/<int:tid>")
@requires("ergebnisse")
def tournament(tid):
    t = load_tournament(tid)
    counts = [sum(r["tournament_round"] == n for r in t["results"]) for n in range(1, t["rounds"] + 1)]
    return render_template("ergebnisse/tournament.html", t=t, open=[n for n, c in enumerate(counts, 1) if c < len(t["players"])])


@bp.route("/turniere/neu", methods=["GET", "POST"], defaults={"tid": None})
@bp.route("/turniere/<int:tid>/bearbeiten", methods=["GET", "POST"])
@requires("ergebnisse")
def tournament_edit(tid):
    if not can("ergebnisse", "bearbeiten" if tid else "anlegen"):
        abort(403)
    t = load_tournament(tid) if tid else {"name": "", "venue_id": "", "system": "", "lanes": 18, "start_on": today(), "end_on": "", "rounds": 3, "note": "", "players": [], "results": []}
    choice, f = players(p for p, _ in t["players"]), request.form
    picked = {p for p in f.getlist("player", type=int) if p in dict(choice)} if f else {p for p, _ in t["players"]}
    if request.method == "POST":
        try:
            start = clean_day(f.get("start_on"), "Der erste Tag")
            end = clean_day(f["end_on"], "Der letzte Tag") if f.get("end_on") else start
            count = f.get("rounds", "")
            vid, system, lanes = clean_place(f)
            if end < start:
                raise Invalid("Der letzte Tag liegt vor dem ersten.")
            if count not in {str(n) for n in range(1, MAX_ROUNDS + 1)}:
                raise Invalid(f"Ein Turnier hat 1 bis {MAX_ROUNDS} Runden.")
            if not picked:
                raise Invalid("Bitte wähle mindestens einen Teilnehmer.")
            new = {"name": clean_name(f.get("name")), "venue": vid, "system": system, "lanes": lanes, "start": start, "end": end, "rounds": int(count), "note": clean_note(f.get("note")), "id": tid}
            if t["results"]:
                check_results(t, new, picked)
            if tid:
                if t["start_on"] == t["end_on"] and start == end:        # eintägig bleibt eintägig: die Runden ziehen mit um
                    db.run("UPDATE rounds SET played_on = %s WHERE tournament_id = %s", (start, tid))
                db.run("UPDATE tournaments SET name = %(name)s, venue_id = %(venue)s, system = %(system)s, lanes = %(lanes)s, start_on = %(start)s, end_on = %(end)s, rounds = %(rounds)s, note = %(note)s WHERE id = %(id)s", new)
                db.run("DELETE FROM tournament_players WHERE tournament_id = %s", (tid,))
            else:
                tid = db.value("INSERT INTO tournaments (name, venue_id, system, lanes, start_on, end_on, rounds, note) VALUES (%(name)s, %(venue)s, %(system)s, %(lanes)s, %(start)s, %(end)s, %(rounds)s, %(note)s) RETURNING id", new)
            db.run("INSERT INTO tournament_players (tournament_id, player_id) SELECT %s, unnest(%s::int[])", (tid, list(picked)))
            flash(f"Turnier „{new['name']}“ gespeichert.", "ok")
            return redirect(url_for(".tournament", tid=tid))
        except Invalid as e:
            flash(str(e), "error")
    return render_template("ergebnisse/tournament_edit.html", t=t, tid=tid, f=f, choice=choice, picked=picked, venues=venues(), SYSTEMS=SYSTEMS, MAX_LANES=MAX_LANES, MAX_ROUNDS=MAX_ROUNDS)


def check_results(t, new, picked):
    """Was sich nicht mehr ändern lässt, sobald es Ergebnisse gibt."""
    if (new["venue"], new["system"], new["lanes"]) != (t["venue_id"], t["system"], t["lanes"]):
        raise Invalid("Es gibt schon Ergebnisse, deshalb bleiben Anlage, Art und Zahl der Bahnen.")
    if new["rounds"] < max(r["tournament_round"] for r in t["results"]):
        raise Invalid("Für spätere Runden gibt es schon Ergebnisse.")
    if {r["player_id"] for r in t["results"]} - picked:
        raise Invalid("Teilnehmer mit Ergebnissen lassen sich nicht entfernen. Lösche zuerst ihre Runden.")
    one_day = t["start_on"] == t["end_on"] and new["start"] == new["end"]
    if one_day and new["start"] > today():
        raise Invalid("Es gibt schon Ergebnisse, deshalb kann das Turnier nicht in der Zukunft liegen.")
    if not one_day and any(not new["start"] <= r["played_on"] <= new["end"] for r in t["results"]):
        raise Invalid("Es gibt schon Runden außerhalb des neuen Zeitraums.")


@bp.post("/turniere/<int:tid>/loeschen")
@requires("ergebnisse", "loeschen")
def tournament_delete(tid):
    """Die Runden bleiben als Turnierrunden ohne Turnier erhalten."""
    t = load_tournament(tid)
    db.run("UPDATE rounds SET tournament_id = NULL, tournament_round = NULL WHERE tournament_id = %s", (tid,))
    db.run("DELETE FROM tournaments WHERE id = %s", (tid,))
    flash(f"Turnier „{t['name']}“ gelöscht.", "ok")
    return redirect(url_for(".tournaments"))


# --- Statistik ------------------------------------------------------------------------------

def figures(rounds):
    holes, aces = sum(len(r["strokes"]) for r in rounds), sum(r["aces"] for r in rounds)
    return {"rounds": len(rounds), "average": sum(r["total"] for r in rounds) / holes, "aces": aces, "rate": round(100 * aces / holes), "best": min(r["total"] for r in rounds)}


def grouped(rounds, *keys):
    """[(erste Runde, Kennzahlen)] je Gruppe."""
    key = lambda r: tuple(r[k] for k in keys)
    groups = [list(rs) for _, rs in groupby(sorted(rounds, key=key), key)]
    return [(rs[0], figures(rs)) for rs in groups]


@bp.get("/statistik")
@requires("ergebnisse")
def stats():
    # shortcut: rechnet über alle geladenen Runden; ab einigen zehntausend Runden besser in SQL zusammenfassen
    a, found = filtered()
    found = [{**r, "month": r["played_on"].replace(day=1)} for r in found]
    records = []
    where = ("venue_id", "system", "lanes")
    for first, numbers in grouped(found, *where, "kind"):
        best = [r for r in reversed(found) if all(r[k] == first[k] for k in (*where, "kind")) and r["total"] == numbers["best"]]
        records.append({**best[0], "holders": list(dict.fromkeys(r["player"] for r in best))})         # die älteste Rekordrunde zuerst
    lanes = []
    if a["venue"] and a["system"]:
        for i in range(max((r["lanes"] for r in found), default=0)):
            strokes = [r["strokes"][i] for r in found if r["lanes"] > i]
            lanes.append({"nr": i + 1, "average": sum(strokes) / len(strokes), "aces": strokes.count(1), "rate": round(100 * strokes.count(1) / len(strokes)), "worst": max(strokes)})
    return render_template("ergebnisse/stats.html", a=a, found=found, lanes=lanes, records=sorted(records, key=lambda r: (r["title"].lower(), r["kind"])), MONTHS=MONTHS,
                           totals=[(n, figures(rs)) for n, rs in (("Alle Runden", found), *((n, [r for r in found if r["kind"] == k]) for k, n in KINDS.items())) if rs],
                           by_player=sorted(grouped(found, "player_id"), key=lambda x: x[1]["average"]), by_place=sorted(grouped(found, *where), key=lambda x: -x[1]["rounds"]),
                           by_month=grouped(found, "month")[::-1], **filter_options())
