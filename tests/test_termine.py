"""Termine mit Rückmeldungen, Inbox, Module je Tenant und die Navigation dazu."""
import re
from datetime import timedelta

import pytest

from test_app import group
from app.ergebnisse import today
from test_modus import fill, switch
from test_pistenplaene import run, save
from test_tenants import In, found, links, team  # noqa: F401

TODAY = today()
PLAYED = TODAY - timedelta(days=1)
SOON = TODAY + timedelta(days=10)
ALL = ["anlagen", "pistenplaene", "ergebnisse", "baelle", "termine"]


def plan(b, path="/termine/neu", **data):
    return b.post(path, **{"kind": "training", "title": "Training", "day": str(SOON), **data})


def texts(sql, uid, unread=True):
    return [r["text"] for r in sql(f"SELECT text FROM notices WHERE user_id = %s {'AND read_at IS NULL' if unread else ''} ORDER BY id", uid)]


def badge(b, tab=None):
    """Zahl an der Inbox in der Navigation oder an einem Reiter."""
    t = b.get("/konto" if tab is None else "/inbox/" + tab)
    m = re.search(r'<span>Inbox</span><span class="count" title="Offen">(\d+)', t) if tab is None else re.search(r'aria-current="page">\w+ +<span class="badge warn">(\d+)', t)
    return int(m[1]) if m else 0


# --- Navigation und Module --------------------------------------------------------------------

def test_navigation(admin, team, sql):
    b, bid, e, eid, *_ = team
    t = admin.get("/")
    side, me = t.split('class="tabbar"')[1].split("</nav>")[0], t.split('class="me"')[1].split("</nav>")[0]
    assert "Administration" in me and "Administration" not in side and me.index("Administration") < me.index("Mein Konto") and "<h1>Administration" in admin.get("/verwaltung/")
    assert "Administration" not in b.get("/") and "Tenant-Verwaltung" not in b.get("/")
    t = In(b, 1).get("/")
    assert 'href="/tenant/1/tenants/1"' in t and "Tenant-Verwaltung" in t and "Tenant-Verwaltung" not in In(e, 1).get("/")
    t = b.get("/tenants/1")
    assert all(s in t for s in ("Mitglieder", "Jemanden einladen", "Angaben", "Module", "Tenant löschen"))


def test_modules_per_tenant(admin, team, sql):
    b, bid, e, eid, *_ = team
    found(b, "Zweite")
    fill(In(b, 1), "Bodendorf")
    plan(In(b, 1))
    e.post("/tenants/1/module", 403, module=ALL)
    admin.post("/tenants/1/module", 404, module=ALL)
    assert "Module gespeichert" in b.post("/tenants/1/module", module=["anlagen", "pistenplaene", "ergebnisse", "quatsch"])
    assert sql("SELECT modules_off FROM tenants ORDER BY id") == [{"modules_off": ["baelle", "termine"]}, {"modules_off": []}]
    for who in (b, e):                                                                        # auch für Admins
        t = In(who, 1).get("/")
        assert "Pistenpläne" in t and "Ballverwaltung" not in t and "Trainingstage" not in t
        for path in ("/baelle/", "/baelle/1", "/termine/", "/termine/1"):
            In(who, 1).get(path, 403)
        In(who, 1).post("/baelle/1/loeschen", 403)
        In(who, 1).post("/termine/neu", 403)
    assert badge(e, "termine") == 0 and "<b>Training</b>" not in e.get("/inbox/termine")              # auch in der Inbox fragt niemand mehr
    e.post("/inbox/termine/1", 404, answer="ja")
    In(b, 2).get("/baelle/")                                                                  # der andere Tenant behält alles
    In(b, 2).post("/baelle/neu", maker="M", name="Kopierer")
    iid = sql("SELECT id FROM balls WHERE name = 'Kopierer'")[0]["id"]
    assert "In Tenant kopieren" not in In(b, 2).get(f"/baelle/{iid}") and "wähle den Tenant" in In(b, 2).post(f"/tenants/kopieren/ball/{iid}", tenant="1")
    assert "Bob hat Module umgestellt: Ballverwaltung ausgeschaltet, Termine ausgeschaltet." in e.get("/inbox/aenderungen")
    b.post("/tenants/1/module", module=ALL)
    assert "Ball Bodendorf" in In(e, 1).get("/baelle/?q=") and badge(e, "termine") == 1 and "eingeschaltet" in texts(sql, eid)[-1]
    before = len(texts(sql, eid, False))
    b.post("/tenants/1/module", module=ALL)                                                   # nichts geändert, nichts gemeldet
    assert len(texts(sql, eid, False)) == before
    b.post("/tenants/1/module")
    assert "Keine Module aktiv" in In(b, 1).get("/") and "Module" in In(b, 1).get("/tenants/1")


def test_events_only_in_tenants(admin, make, sql):
    b, uid = make("bob")
    for who in (admin, b):
        who.get("/termine/", 403)
        who.get("/termine/neu", 403)
        who.post("/termine/neu", 403)
        assert "Trainingstage" not in who.get("/")
    assert "Trainingstage" not in admin.get("/verwaltung/gruppen/neu") and "Termine" not in admin.get("/konto").split("Deine Rechte")[1]
    group(admin, sql, "G", [uid], termine="Verwalten")
    assert not sql("SELECT * FROM group_roles WHERE module = 'termine'")
    b.get("/termine/", 403)


# --- Termine ----------------------------------------------------------------------------------------

def test_plan_and_reply(team, sql):
    b, bid, e, eid, k, kid = team
    sql("DELETE FROM notices")
    one, two = In(b, 1), In(e, 1)
    assert "Kein Termin geplant" in one.get("/termine/")
    t = plan(two, title="<b>Cup", kind="turnier", last_day=str(SOON + timedelta(days=1)), starts="09:30", place="Bonn", notes="Helm\nmitbringen", reply_by=str(SOON))
    assert "Alle Mitglieder sehen" in t and "&lt;b&gt;Cup" in t and "09:30 Uhr" in t and " bis " in t and "Helm\nmitbringen" in t and "Noch keine Antwort (2)" in t and "Geplant von" in t
    assert badge(b) == badge(b, "termine") == 1 and badge(k) == 0
    assert "Antwort offen" in one.get("/termine/")
    t = b.post("/inbox/termine/1", answer="ja")                                               # außerhalb des Tenants, direkt in der Inbox
    assert "Zugesagt: „&lt;b&gt;Cup“" in t and "<h1>Inbox" in t and 'href="/tenant/1/termine/1"' in t and badge(b) == 0
    assert "1 dabei" in one.get("/termine/")
    t = one.post("/termine/1/antwort", answer="nein", note="Urlaub")
    assert "Nicht dabei (1)" in t and "Urlaub" in t and "Urlaub" in two.get("/termine/1")
    b.post("/inbox/termine/1", answer="vielleicht")                                           # die Bemerkung bleibt
    assert sql("SELECT user_id, answer, note FROM event_replies") == [{"user_id": bid, "answer": "vielleicht", "note": "Urlaub"}]
    for bad in ("", "x"):
        one.post("/termine/1/antwort", 400, answer=bad)
    one.post("/termine/1/antwort", answer="ja", user_id=str(eid))
    assert [r["user_id"] for r in sql("SELECT user_id FROM event_replies")] == [bid]
    for bad, error in (({"title": " "}, "fehlt"), ({"day": ""}, "Der Tag fehlt"), ({"day": "31.12."}, "Der Tag fehlt"), ({"kind": "x"}, "wähle die Art"), ({"starts": "25:00"}, "Uhrzeit"), ({"last_day": str(TODAY)}, "vor dem ersten"),
                       ({"reply_by": str(SOON + timedelta(days=1))}, "nach dem Termin"), ({"day": str(TODAY - timedelta(days=1))}, "schon vorbei")):
        t = plan(one, **bad)
        assert error in t and "<h1>Termin anlegen" in t, bad
    assert len(sql("SELECT * FROM events")) == 1


def test_change_move_cancel_delete(team, sql):
    b, bid, e, eid, *_ = team
    one, two = In(b, 1), In(e, 1)
    plan(one)
    e.post("/inbox/termine/1", answer="ja")
    plan(two, "/termine/1/bearbeiten", notes="Neu")                                           # jedes Mitglied darf, die Antworten bleiben
    assert texts(sql, bid)[-1] == "Eva hat den Termin „Training“ geändert." and len(sql("SELECT * FROM event_replies")) == 1
    assert "neu gefragt" in plan(one, "/termine/1/bearbeiten", starts="18:00") and not sql("SELECT * FROM event_replies")
    assert "verschoben" in texts(sql, eid)[-1] and "18:00 Uhr" in texts(sql, eid)[-1] and badge(e, "termine") == 1
    e.post("/inbox/termine/1", answer="ja")
    assert "findet nicht statt" in one.post("/termine/1/absagen", cancelled="1") and "keine Rückmeldung mehr" in two.post("/termine/1/antwort", answer="nein")
    assert "abgesagt" in texts(sql, eid)[-1] and "<b>Training</b>" not in e.get("/inbox/termine") and badge(b, "termine") == 0
    one.post("/termine/1/absagen", cancelled="0")
    assert "findet statt" in texts(sql, eid)[-1] and sql("SELECT answer FROM event_replies") == [{"answer": "ja"}]
    assert "gelöscht" in two.post("/termine/1/loeschen") and not sql("SELECT * FROM event_replies") and "gelöscht" in texts(sql, bid)[-1]


def test_deadlines(team, sql):
    b, _, e, *_ = team
    one = In(b, 1)
    plan(one, reply_by=str(TODAY))
    assert badge(e, "termine") == 1                                                           # der letzte Tag zählt noch
    sql("UPDATE events SET reply_by = reply_by - 1")
    assert badge(e, "termine") == 0 and "<b>Training</b>" in e.get("/inbox/termine") and "keine Rückmeldung mehr" in e.post("/inbox/termine/1", answer="ja")
    sql("UPDATE events SET reply_by = NULL, day = %s, last_day = %s", TODAY - timedelta(days=1), TODAY)
    assert badge(e, "termine") == 1 and "Vergangene" not in one.get("/termine/")              # läuft noch
    assert "gespeichert" in plan(one, "/termine/1/bearbeiten", day=str(TODAY - timedelta(days=1)), last_day=str(TODAY), notes="x")
    sql("UPDATE events SET last_day = day")
    assert badge(e, "termine") == 0 and "<b>Training</b>" not in e.get("/inbox/termine") and "Vergangene" in one.get("/termine/") and "keine Rückmeldung mehr" in one.post("/termine/1/antwort", answer="ja")


def test_events_are_isolated(app, admin, team, sql):
    b, bid, e, eid, k, kid = team
    plan(In(b, 1), title="Geheim")
    found(k, "Andere")
    found(b, "Zweite")
    for who in (k, admin):
        assert "<b>Geheim</b>" not in who.get("/inbox/termine")
        who.post("/inbox/termine/1", 404, answer="ja")
    for other in (In(k, 2), In(b, 3)):                                                        # auch Bob erreicht ihn nur im richtigen Tenant
        assert "Geheim" not in other.get("/termine/")
        for path in ("/termine/1", "/termine/1/bearbeiten"):
            other.get(path, 404)
        for path in ("bearbeiten", "absagen", "loeschen", "antwort"):
            other.post("/termine/1/" + path, 404, answer="ja")
    import psycopg
    from app import db
    with app.test_request_context():
        db.scope(kid, "personal", 1)                                                          # die Datenbank selbst zählt die Mitgliedschaft
        assert db.value("SELECT count(*) FROM events") == 0 and db.run("DELETE FROM events").rowcount == 0
        db.scope(eid, "personal", 1)
        assert db.value("SELECT count(*) FROM events") == 1
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.run("INSERT INTO event_replies (event_id, user_id, answer) VALUES (1, %s, 'ja')", (bid,))
    e.post("/inbox/termine/1", answer="ja")
    assert "Dabei (1)" in In(b, 1).get("/termine/1")
    b.post(f"/tenants/1/mitglieder/{eid}/entfernen")                                          # wer geht, zählt nicht mehr und sieht nichts mehr
    assert "Dabei" not in In(b, 1).get("/termine/1") and "0 dabei" in In(b, 1).get("/termine/") and "<b>Geheim</b>" not in e.get("/inbox/termine")
    assert "Termine (1)" in b.get("/tenants/1/loeschen") and "sind gelöscht" in b.post("/tenants/1/loeschen", name="Team") and not sql("SELECT * FROM events")


# --- Inbox ----------------------------------------------------------------------------------------------

def test_invitations_in_inbox(make, sql):
    (b, bid), (e, eid), (k, kid) = make("bob"), make("eva"), make("kai")
    found(b)
    for ident in ("eva", "kai"):
        assert "in der Inbox" in b.post("/tenants/1/einladen", ident=ident)
    t = e.get("/inbox/")                                                                      # ohne Reiter der erste mit etwas Offenem
    assert "<title>Einladungen · Inbox" in t and "Einladung in „Team“" in t and badge(e) == badge(e, "einladungen") == 1 and badge(b) == 0
    k.post(links(k)[0], answer="ablehnen")
    e.post(links(e)[0], answer="annehmen")
    assert texts(sql, bid) == ["Kai hat die Einladung abgelehnt.", "Eva ist jetzt Mitglied."] and badge(e, "einladungen") == 0
    assert badge(b) == 2 and "<title>Änderungen · Inbox" in b.get("/inbox/") and badge(b) == 0 and "Keine Einladungen" in b.get("/inbox/einladungen")
    b.get("/inbox/quatsch", 404)


def test_changes(admin, team, sql):
    b, bid, e, eid, k, kid = team
    sql("DELETE FROM notices")
    one, two = In(b, 1), In(e, 1)
    fill(one, "Bodendorf")
    assert texts(sql, eid) == ["Bob hat die Anlage „Bodendorf“ angelegt.", "Bob hat den Pistenplan „Bodendorf · Beton“ angelegt.", "Bob hat das Turnier „Cup Bodendorf“ angelegt."] and texts(sql, bid) == texts(sql, kid) == []
    for v, nr in ((1, 1), (2, 1), (1, 2)):
        save(one, nr, v, runs=[run()])
    assert [x for x in texts(sql, eid) if "geändert" in x] == ["Bob hat den Pistenplan „Bodendorf · Beton“ geändert."]        # gebündelt, solange ungelesen
    t = e.get("/inbox/aenderungen")
    assert t.count('<span class="badge warn">Neu') == 4 and 'href="/tenant/1/pistenplaene/1"' in t and "Team · " in t and badge(e) == 0
    assert '<span class="badge warn">Neu' not in e.get("/inbox/aenderungen") and "Bodendorf · Beton" in e.get("/inbox/aenderungen")
    save(one, 1, 3, runs=[run()])
    assert badge(e) == 1
    two.post("/ergebnisse/1/bearbeiten", played_on=str(PLAYED), kind="training", s_1="1", s_2="2", s_3="3")
    two.post("/ergebnisse/1/loeschen")
    two.post("/pistenplaene/1/loeschen")
    two.post("/ergebnisse/turniere/1/loeschen")
    day = f"{PLAYED:%d.%m.%Y}"
    assert texts(sql, bid) == [f"Eva hat deine Runde vom {day} geändert.", f"Eva hat deine Runde vom {day} gelöscht.", "Eva hat den Pistenplan „Bodendorf · Beton“ gelöscht.", "Eva hat das Turnier „Cup Bodendorf“ gelöscht."]
    b.post(f"/tenants/1/mitglieder/{eid}/rolle", admin="1")
    assert texts(sql, eid)[-1] == "Bob hat dich zum Admin gemacht."
    b.post(f"/tenants/1/mitglieder/{eid}/entfernen")
    t = e.get("/inbox/aenderungen")                                                           # nur die Nachricht über das Ende bleibt sichtbar
    assert "Bob hat dich aus dem Tenant „Team“ entfernt." in t and "Bodendorf" not in t and badge(e) == 0


def test_nothing_reported_outside(admin, make, sql):
    b, bid = make("bob")
    group(admin, sql, "Alle", [bid], **dict.fromkeys(ALL[:4], "Verwalten"))
    fill(admin, "Bodendorf")
    save(admin, 1, runs=[run()])
    assert not sql("SELECT * FROM notices") and "Keine Änderungen" in b.get("/inbox/aenderungen")


def test_sharing_and_copies_are_reported(admin, team, sql):
    b, bid, e, eid, *_ = team
    group(admin, sql, "Alle", [bid, eid], **dict.fromkeys(ALL[:4], "Verwalten"))
    switch(admin, "shared")
    fill(b, "Bodendorf")
    sql("DELETE FROM notices")
    b.post("/konto/freigaben", ident="eva", module=["baelle"])
    b.post("/konto/freigaben/plan/1", ident="eva")
    b.post("/konto/freigaben/runde/1", ident="eva")
    assert texts(sql, eid) == ["Bob teilt mit dir: Ballverwaltung.", "Bob teilt einen Pistenplan mit dir.", "Bob teilt eine Runde mit dir."]
    for path in re.findall(r'<li><a href="([^"]+)"', e.get("/inbox/aenderungen")):
        assert "Bodendorf" in e.get(path) or "Marke" in e.get(path), path
    b.post("/tenants/kopieren/plan/1", tenant="1")
    assert texts(sql, eid) == ["Bob hat etwas in den Tenant kopiert: einen Pistenplan."]


def test_notices_are_private(app, team, sql):
    b, bid, e, eid, *_ = team
    from app import db
    fill(In(b, 1), "Bodendorf")
    with app.test_request_context():
        db.scope(bid, "personal", 1)
        assert db.value("SELECT count(*) FROM notices WHERE user_id = %s", (eid,)) == 0
        db.scope(eid, "personal")
        assert db.value("SELECT count(*) FROM notices") > 0
    sql("UPDATE notices SET created = now() - interval '91 days', text = 'Uralt'")
    assert "Uralt" not in e.get("/inbox/aenderungen") and not sql("SELECT * FROM notices WHERE user_id = %s", eid)
    b.post("/tenants/1/loeschen", name="Team")
    assert "Bob hat den Tenant „Team“ mit allen Daten gelöscht." in e.get("/inbox/aenderungen")


def test_cleanup_question_in_inbox(make, sql):
    b, _ = make("bob")
    found(b)
    sql("UPDATE tenants SET asked_at = now()")
    t = b.get("/inbox/")
    assert "noch benötigt" in t and badge(b) == 1 and "noch benötigt" not in b.get("/inbox/einladungen")
    b.post("/tenants/1/behalten")
    assert badge(b) == 0
