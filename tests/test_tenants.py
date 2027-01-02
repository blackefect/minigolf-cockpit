"""Tenants: Mitglieder, Einladungen, getrennte Bestände, Kopien und automatische Bereinigung."""
import io
import re
import threading
from datetime import datetime, timedelta, timezone

import pytest

from app import modus, tenants
from conftest import ORIGIN, PW
from test_ergebnisse import TODAY, play
from test_modus import counts, fill, switch
from test_pistenplaene import course, image, run, save


class In:
    """Derselbe Browser in einem Tenant: Die Helfer der Module rufen dort dieselben Seiten auf."""
    def __init__(self, b, tid):
        self.b, self.c, self.path = b, b.c, f"/tenant/{tid}"

    def get(self, path, *args):
        return self.b.get(self.path + path, *args)

    def post(self, path, *args, **data):
        return self.b.post(self.path + path, *args, **data)


def found(b, name="Team"):
    """Tenant anlegen; die IDs zählen hoch."""
    assert "Tenant angelegt" in b.post("/tenants/neu", name=name, description="Für " + name)


def links(b):
    return re.findall(r'href="(/(?:tenant/\d+/)?tenants/einladung/[^"]+)"', b.get("/tenants/"))


def join(admin_, b, ident, tid=1):
    assert "eingeladen" in admin_.post(f"/tenants/{tid}/einladen", ident=ident)
    return b.post(links(b)[-1], answer="annehmen")


@pytest.fixture
def team(make, sql):
    """Bob leitet Tenant 1, Eva ist Mitglied, Kai gehört nicht dazu. Keiner hat Rechte über Gruppen."""
    (b, bid), (e, eid), (k, kid) = make("bob"), make("eva"), make("kai")
    found(b)
    join(b, e, "eva")
    return b, bid, e, eid, k, kid


def members(sql, tid=1):
    return {r["user_id"]: r["is_admin"] for r in sql("SELECT user_id, is_admin FROM tenant_members WHERE tenant_id = %s", tid)}


# --- Verwaltung, Einladungen, Rollen ------------------------------------------------------------

def test_every_table_with_tenant_is_deleted(sql):
    have = {r["t"] for r in sql("SELECT table_name AS t FROM information_schema.columns WHERE column_name = 'tenant_id' AND table_schema = 'public'")}
    assert have == {*modus.OWNED, "plan_images", "tenant_members", "tenant_invites", "events", "notices"}


def test_manage(admin, make, sql):
    (b, bid), (e, eid) = make("bob"), make("eva")
    assert "Noch kein Tenant" in b.get("/tenants/") and "fehlt" in b.post("/tenants/neu", name=" ")
    found(b)
    found(b, "Zweite")
    found(e)                                                                                  # gleicher Name stört nicht
    t = b.get("/tenants/")
    assert "Team" in t and "Zweite" in t and t.count("Admin · 1 Mitglied") == 2 and members(sql) == {bid: True}
    assert "Tenant gespeichert" in b.post("/tenants/1", name="Mannschaft", description="Liga") and "Liga" in b.get("/tenants/1")
    for other in (e, admin):                                                                  # auch Administratoren der App kommen nicht hinein
        other.get("/tenants/1", 404)
        other.get("/tenants/1/loeschen", 404)
        for path in ("1", "1/einladen", "1/verlassen", "1/loeschen", "1/behalten", f"1/mitglieder/{bid}/rolle", f"1/mitglieder/{bid}/entfernen"):
            other.post("/tenants/" + path, 404, name="Mannschaft", ident="eva")
        assert "Diesen Tenant gibt es nicht" in other.get("/tenant/1/") and "Diesen Tenant gibt es nicht" in other.get("/tenant/99/baelle/")
    assert members(sql) == {bid: True}


def test_invitations(make, sql, browser):
    (b, bid), (e, eid), (k, kid) = make("bob"), make("eva"), make("kai")
    found(b)
    for ident, error in (("bob", "eigenes Konto"), ("niemand", "kein aktives Konto")):
        assert error in b.post("/tenants/1/einladen", ident=ident)
    b.post("/tenants/1/einladen", ident="eva")
    b.post("/tenants/1/einladen", ident="eva")                                                # erneuert nur die Frist
    assert len(sql("SELECT * FROM tenant_invites")) == 1 and "Offene Einladungen" in b.get("/tenants/1")
    token = links(e)[0]
    assert "Einladung in „Team“" in e.get("/") and "Bob lädt dich in diesen Tenant ein" in e.get(token) and links(k) == []
    assert "gehört zu einem anderen Konto" in k.get(token) and "gehört zu einem anderen Konto" in k.post(token, answer="annehmen")
    assert "Anmelden" in browser().get(token)
    e.get(token + "x", 404)
    e.get("/tenants/einladung/1", 404)
    assert members(sql) == {bid: True}                                                        # Einladungen zählen nicht
    assert "abgelehnt" in e.post(token, answer="ablehnen") and "gilt nicht mehr" in e.post(token, answer="annehmen")
    b.post("/tenants/1/einladen", ident="eva")
    old = links(e)[0]
    assert "zurückgezogen" in b.post(f"/tenants/1/einladungen/{sql('SELECT id FROM tenant_invites')[0]['id']}/zurueckziehen")
    b.post("/tenants/1/einladen", ident="eva")
    assert "gilt nicht mehr" in e.post(old, answer="annehmen")                                # auch nach einer neuen Einladung
    new = links(e)[0]
    sql("UPDATE tenant_invites SET expires = now() - interval '1 second'")
    assert "gilt nicht mehr" in e.post(new, answer="annehmen") and links(e) == [] and members(sql) == {bid: True}
    b.post("/tenants/1/einladen", ident="eva")
    t = e.post(links(e)[0], answer="annehmen")
    assert "Du bist jetzt Mitglied in „Team“" in t and "<title>Übersicht · Team" in t and members(sql) == {bid: True, eid: False}
    assert "schon dabei" in b.post("/tenants/1/einladen", ident="eva")


def test_invitation_by_mail(admin, inbox, make, sql):
    b, _ = make("bob")
    e, eid = make("eva", email="eva@example.org")
    found(b)
    b.post("/tenants/1/einladen", ident="eva@example.org")
    m = inbox.wait()
    path = re.search(r"http://localhost(/tenants/einladung/\S+)", m["text"])[1]
    assert m["to"] == "eva@example.org" and "Mitglied in „Team“" in e.post(path, answer="annehmen") and eid in members(sql)


def test_roles(team, sql):
    b, bid, e, eid, k, kid = team
    t = e.get("/tenants/1")
    assert "Einladen" not in t and "Entfernen" not in t and "Tenant löschen" not in t and "Jetzt verlassen" in t
    for path in ("1", "1/einladen", "1/loeschen", "1/behalten", f"1/mitglieder/{bid}/rolle", f"1/mitglieder/{bid}/entfernen", f"1/mitglieder/{eid}/rolle", "1/einladungen/1/zurueckziehen"):
        e.post("/tenants/" + path, 403, name="Team", admin="1")
    e.get("/tenants/1/loeschen", 403)
    assert "einzige Admin" in b.post(f"/tenants/1/mitglieder/{bid}/rolle", admin="0") and "einzige Admin" in b.post("/tenants/1/verlassen")
    b.post(f"/tenants/1/mitglieder/{bid}/entfernen", 400)
    b.post(f"/tenants/1/mitglieder/{kid}/rolle", 404, admin="1")
    b.post(f"/tenants/1/mitglieder/{kid}/entfernen", 404)
    assert "Eva ist jetzt Admin" in b.post(f"/tenants/1/mitglieder/{eid}/rolle", admin="1") and "Bob ist jetzt Mitglied" in e.post(f"/tenants/1/mitglieder/{bid}/rolle", admin="0")
    assert members(sql) == {bid: False, eid: True}
    assert "Mitglied entfernt" in e.post(f"/tenants/1/mitglieder/{bid}/entfernen")
    b.get("/tenants/1", 404)
    assert "Diesen Tenant gibt es nicht" in b.get("/tenant/1/baelle/") and sql("SELECT creator_id FROM tenants")[0]["creator_id"] == eid
    assert "verlassen" in e.post("/tenants/1/verlassen") and members(sql) == {} and len(sql("SELECT * FROM tenants")) == 1


def test_deleting_an_account_keeps_an_admin(admin, team, sql):
    b, bid, e, eid, *_ = team
    assert "gelöscht" in admin.post(f"/verwaltung/benutzer/{bid}/loeschen")
    assert members(sql) == {eid: True} and sql("SELECT creator_id, idle_since IS NOT NULL AS idle FROM tenants") == [{"creator_id": None, "idle": True}]


# --- Arbeitsbereiche ------------------------------------------------------------------------------------

def test_switch_and_remember(team, sql, browser):
    b, bid, *_ = team
    found(b, "Zweite")
    In(b, 1).post("/baelle/neu", maker="Eins", name="Ball Eins")
    In(b, 2).post("/baelle/neu", maker="Zwei", name="Ball Zwei")
    for tid, mine, other in ((1, "Ball Eins", "Ball Zwei"), (2, "Ball Zwei", "Ball Eins")):
        t = In(b, tid).get("/baelle/?q=")
        assert mine in t and other not in t and f'href="/tenant/{tid}/baelle/' in t and 'href="/baelle/' not in t
    assert "Team · Minigolf-Cockpit" in In(b, 1).get("/") and "<title>Übersicht · Team" in b.get("/")          # zuletzt gewählt
    b.post("/abmelden")
    assert "<title>Übersicht · Team" in b.login("bob", PW)
    r = b.c.get("/", headers={"Referer": "http://localhost/tenant/1/"})                       # Wechsel zurück über die Navigation
    assert r.status_code == 200 and "Team · Minigolf" not in r.text and sql("SELECT workspace FROM users WHERE id = %s", bid)[0]["workspace"] is None
    assert "Team · Minigolf" not in b.get("/")
    t = browser().get("/tenant/1/baelle/")
    assert "Anmelden" in t and "Ball Eins" not in t
    assert b.c.get("/tenant/1x/baelle/").status_code == 404 and b.c.get("/tenant/0/").status_code == 404


@pytest.mark.parametrize("mode", ["personal", "shared"])
def test_isolation(admin, team, sql, mode):
    """Gleiche Namen in zwei Tenants und im bisherigen Bestand: Jeder Bereich zeigt nur seins, auch über IDs und Formulare."""
    b, bid, e, eid, k, kid = team
    from test_app import group
    group(admin, sql, "Alle", [bid, eid, kid], **dict.fromkeys(("anlagen", "pistenplaene", "ergebnisse", "baelle"), "Verwalten"))
    if mode == "shared":
        switch(admin, "shared")
    one = In(b, 1)
    fill(one, "Bodendorf")
    save(one, 1, runs=[run()], notes="Geheim")
    one.b.c.post("/tenant/1/pistenplaene/1/bahn/2/foto", data={"photo": (io.BytesIO(image((400, 400))), "f.jpg")}, headers=ORIGIN)
    one.post("/baelle/lackierungen", name="Teamlack")
    iid, fid = sql("SELECT id FROM plan_images")[0]["id"], sql("SELECT id FROM ball_finishes WHERE name = 'Teamlack'")[0]["id"]
    assert {r["tenant_id"] for t in (*modus.OWNED, "plan_images") for r in sql(f"SELECT tenant_id FROM {t} WHERE {'owner_id IS NOT NULL' if t == 'ball_finishes' else 'true'}")} == {1}
    assert not any(r["private"] for t in modus.OWNED for r in sql(f"SELECT private FROM {t}"))
    found(k, "Andere")
    before = {t: sql(f"SELECT * FROM {t} ORDER BY 1, 2") for t in counts(sql)}
    for other in (b, e, admin, In(k, 2)):                                                     # Bob und Eva außerhalb des Tenants, ein Administrator, ein anderer Tenant
        for path in ("/anlagen/", "/pistenplaene/", "/pistenplaene/?geteilt=1", "/baelle/", "/baelle/?q=", "/baelle/lackierungen", "/ergebnisse/", f"/ergebnisse/?player={bid}", "/ergebnisse/turniere/", "/ergebnisse/statistik", "/ergebnisse/neu", "/pistenplaene/neu"):
            t = other.get(path)
            assert "Bodendorf" not in t and "Teamlack" not in t, path
        for path in ("/anlagen/1", "/pistenplaene/1", "/pistenplaene/1/pdf", "/pistenplaene/1/bahn/1", "/pistenplaene/1/bahn/1/fassungen", f"/pistenplaene/bild/{iid}", "/baelle/1", "/ergebnisse/1", "/ergebnisse/turniere/1", "/ergebnisse/neu?tournament=1&round=1"):
            other.get(path, 404)
        for path in ("/anlagen/1/bearbeiten", "/anlagen/1/loeschen", "/pistenplaene/1/bearbeiten", "/pistenplaene/1/loeschen", "/pistenplaene/1/duplizieren", "/pistenplaene/1/bahn/1/bearbeiten", "/pistenplaene/1/bahn/1/fassungen/1", "/baelle/1/loeschen",
                     f"/baelle/lackierungen/{fid}/loeschen", "/ergebnisse/1/bearbeiten", "/ergebnisse/1/loeschen", "/ergebnisse/turniere/1/loeschen", "/tenants/kopieren/plan/1", "/tenants/kopieren/ball/1", "/tenants/kopieren/runde/1"):
            other.post(path, 404, name="x", maker="x", tenant="1")
        assert "wähle die Anlage" in other.post("/pistenplaene/neu", venue="1", system="beton", count="18") and "Lackierung gibt es nicht" in other.post("/baelle/neu", maker="x", name="y", finish_id=str(fid))
    assert "Diesen Tenant gibt es nicht" in k.get("/tenant/1/pistenplaene/1/pdf") and "Diesen Tenant gibt es nicht" in k.post("/tenant/1/baelle/1/loeschen")
    assert {t: sql(f"SELECT * FROM {t} ORDER BY 1, 2") for t in before} == before
    fill(b, "Bodendorf")                                                                      # dieselben Namen außerhalb
    t = one.get("/baelle/?q=")
    assert "1 Ball" in t and "Platz 1 von 1" in one.get("/ergebnisse/1") and "Platz 1 von 1" in b.get("/ergebnisse/3") and sql("SELECT tenant_id FROM rounds ORDER BY id") == [{"tenant_id": x} for x in (1, 1, None, None)]


def test_members_share_everything(team, sql):
    """Ein Mitglied ohne Rechte aus Gruppen darf im Tenant alles, auch an Einträgen der anderen; draußen bleibt alles zu."""
    b, bid, e, eid, *_ = team
    one, two = In(b, 1), In(e, 1)
    fill(one, "Bodendorf")
    e.get("/baelle/", 403)
    assert "Mit dir Geteilt</a>" not in two.get("/baelle/") and "<summary>Teilen" not in one.get("/pistenplaene/1")
    b.post("/tenant/1/konto/freigaben/plan/1", 404, ident="kai")
    assert "gespeichert" in two.post("/baelle/1/bearbeiten", maker="Neu", name="Von Eva") and "gespeichert" in two.post("/anlagen/1/bearbeiten", name="Bodendorf", place="Bonn")
    assert "gespeichert" in save(two, 1, runs=[run()]) and "dupliziert" in two.post("/pistenplaene/1/duplizieren") and two.b.c.get("/tenant/1/pistenplaene/1/pdf").data[:4] == b"%PDF"
    play(two, [1, 1, 1], kind="1")                                                            # Evas Runde in Bobs Turnier
    assert "gespeichert" in two.post("/ergebnisse/2/bearbeiten", played_on=str(TODAY), note="korrigiert", s_1="3", s_2="3", s_3="3")
    # Bobs Training wird zur Turnierrunde: Es bleibt seine, auch wenn Eva speichert
    assert "gespeichert" in two.post("/ergebnisse/1/bearbeiten", played_on=str(TODAY), kind="1", s_1="1", s_2="2", s_3="3")
    assert sql("SELECT player_id, tournament_round FROM rounds ORDER BY id") == [{"player_id": bid, "tournament_round": 2}, {"player_id": bid, "tournament_round": 1}, {"player_id": eid, "tournament_round": 1}]
    assert "gelöscht" in two.post("/ergebnisse/1/loeschen") and "gelöscht" in two.post("/ergebnisse/turniere/1/loeschen") and "gelöscht" in two.post("/baelle/1/loeschen") and "gelöscht" in two.post("/pistenplaene/1/loeschen")
    assert "verlassen" in e.post("/tenants/1/verlassen") and [r["player_id"] for r in sql("SELECT player_id FROM rounds ORDER BY id")] == [bid, eid]
    assert "Diesen Tenant gibt es nicht" in two.get("/ergebnisse/3")


def test_mode_switch_ignores_tenants(admin, team, sql):
    b, bid, e, eid, *_ = team
    fill(In(b, 1), "Bodendorf")
    sql("UPDATE balls SET owner_id = NULL")
    before = counts(sql)
    assert "noch keinen Besitzer" not in admin.get("/verwaltung/betriebsmodus") and "Shared Mode" in switch(admin, "shared")
    assert "Ball Bodendorf" in In(e, 1).get("/baelle/?q=") and sql("SELECT owner_id, private FROM balls") == [{"owner_id": None, "private": False}]
    save(In(e, 1), 1, runs=[run()])
    assert "Personal Mode" in switch(admin, "personal") and "Ball Bodendorf" in In(e, 1).get("/baelle/?q=") and sql("SELECT private FROM courses") == [{"private": False}]
    assert {**counts(sql), "lane_versions": 0} == {**before, "lane_versions": 0}


def test_database_isolates_without_the_app(app, team, sql):
    """Auch eine Abfrage ohne jeden Filter liefert nur den eigenen Bereich, und fremde Zeilen lassen sich nicht hineinschreiben."""
    import psycopg
    from app import db
    b, bid, *_ = team
    fill(In(b, 1), "Bodendorf")
    fill_tables = (*modus.OWNED, "lanes", "tournament_players")
    with app.test_request_context():
        db.scope(bid, "personal", 1)
        assert all(db.value(f"SELECT count(*) FROM {t}") for t in fill_tables)
        for args in ((bid, "personal"), (bid, "shared"), (bid, "personal", 2)):
            db.scope(*args)
            assert [db.value(f"SELECT count(*) FROM {t} WHERE {'owner_id IS NOT NULL' if t == 'ball_finishes' else 'true'}") for t in fill_tables] == [0] * len(fill_tables), args
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.run("INSERT INTO balls (maker, name, tenant_id) VALUES ('x', 'y', 1)")


# --- Kopien ----------------------------------------------------------------------------------------------------

def test_copies_are_independent(admin, sql, make):
    fill(admin, "Bodendorf")                                                                  # Runde 1 Training, Runde 2 im Cup
    save(admin, 1, runs=[run()], notes="Hinweis")
    admin.c.post("/pistenplaene/1/bahn/2/foto", data={"photo": (io.BytesIO(image((400, 400))), "f.jpg")}, headers=ORIGIN)
    admin.c.post("/pistenplaene/1/lageplan/bild", data={"photo": (io.BytesIO(image((500, 400))), "f.jpg")}, headers=ORIGIN)
    admin.post("/baelle/lackierungen", name="Sonderlack")
    admin.post("/baelle/1/bearbeiten", maker="Marke", name="Roter", price="12,50", finish_id=str(sql("SELECT id FROM ball_finishes WHERE name = 'Sonderlack'")[0]["id"]))
    sql("UPDATE venues SET notes = 'Schlüssel unter der Matte'")
    admin.post("/baelle/neu", maker="Marke", name="Bleibt privat")
    assert "In Tenant kopieren" not in admin.get("/baelle/1")
    b, _ = make("bob")
    found(b, "Fremd")
    found(admin)                                                                              # Tenant 2
    original = {t: sql(f"SELECT * FROM {t} WHERE {'tenant_id IS NULL' if t not in ('lanes', 'lane_versions', 'tournament_players') else 'true'} ORDER BY 1, 2") for t in counts(sql)}
    t = admin.get("/baelle/1")
    assert "In Tenant kopieren" in t and "Team</option>" in t and "Fremd" not in t
    for to in ("1", "", "99", "x"):                                                           # nur eigene Tenants
        assert "wähle den Tenant" in admin.post("/tenants/kopieren/ball/1", tenant=to)
    admin.post("/tenants/kopieren/quatsch/1", 404, tenant="2")
    for kind, iid in (("ball", 1), ("plan", 1), ("turnier", 1), ("runde", 1)):
        assert "„Team“ kopiert" in admin.post(f"/tenants/kopieren/{kind}/{iid}", tenant="2"), kind
    for kind, iid in (("anlage", 1), ("turnier", 1), ("runde", 1), ("runde", 2)):
        assert "gibt es in diesem Tenant schon" in admin.post(f"/tenants/kopieren/{kind}/{iid}", tenant="2"), kind
    rows = lambda t: sql(f"SELECT * FROM {t} WHERE tenant_id = 2 ORDER BY id")
    (v,), (c,), (ball,), (cup,), runs = rows("venues"), rows("courses"), rows("balls"), rows("tournaments"), rows("rounds")
    assert v["name"] == "Bodendorf" and v["notes"] == "" and c["venue_id"] == cup["venue_id"] == v["id"] and {r["venue_id"] for r in runs} == {v["id"]}
    assert ball["name"] == "Roter" and str(ball["price"]) == "12.50" and sql("SELECT name, tenant_id FROM ball_finishes WHERE id = %s", ball["finish_id"]) == [{"name": "Sonderlack", "tenant_id": 2}]
    assert sorted((r["tournament_id"] or 0, r["tournament_round"] or 0) for r in runs) == [(0, 0), (cup["id"], 1)]
    images = {r["id"] for r in rows("plan_images")}
    assert len(images) == 2 and c["map_id"] in images and {r["image_id"] for r in sql("SELECT image_id FROM lanes WHERE course_id = %s AND image_id IS NOT NULL", c["id"])} | {c["map_id"]} == images
    me = In(admin, 2)
    t = me.get(f"/pistenplaene/{c['id']}/bahn/1")
    assert "Hinweis" in t and "Vorlauf" in t and all(admin.c.get(f"/tenant/2/pistenplaene/bild/{i}").status_code == 200 for i in images)
    assert "Bleibt privat" not in me.get("/baelle/?q=") and "Cup Bodendorf" in me.get("/ergebnisse/turniere/")
    # Original unverändert; Ändern und Löschen der einen Seite lässt die andere in Ruhe
    unchanged = lambda: {t: sql(f"SELECT * FROM {t} WHERE {'tenant_id IS NULL' if t not in ('lanes', 'lane_versions') else 'course_id = 1' if t != 'tournament_players' else 'true'} ORDER BY 1, 2") for t in original if t != "tournament_players"}
    assert unchanged() == {t: r for t, r in original.items() if t != "tournament_players"}
    me.post(f"/baelle/{ball['id']}/bearbeiten", maker="Marke", name="Grüner")
    me.post(f"/pistenplaene/{c['id']}/loeschen")
    me.post(f"/ergebnisse/turniere/{cup['id']}/loeschen")
    assert unchanged() == {t: r for t, r in original.items() if t != "tournament_players"}
    admin.post("/baelle/1/loeschen")
    assert "Grüner" in me.get(f"/baelle/{ball['id']}")


def test_copy_rules(admin, make, sql):
    """Runden anderer und nur Freigegebenes lassen sich nicht kopieren; eine Turnierrunde bringt ihr Turnier ohne die Runden der anderen mit."""
    from test_app import group
    (b, bid), (e, eid) = make("bob"), make("eva")
    group(admin, sql, "Alle", [bid, eid], **dict.fromkeys(("anlagen", "pistenplaene", "ergebnisse", "baelle"), "Verwalten"))
    fill(b, "Bodendorf")
    play(e, [1, 1, 1], kind="1")
    found(e)
    assert "In Tenant kopieren" not in e.get("/ergebnisse/2") and "In Tenant kopieren" in e.get("/ergebnisse/3")
    e.post("/tenants/kopieren/runde/2", 403, tenant="1")
    assert "kopiert" in e.post("/tenants/kopieren/runde/3", tenant="1")
    assert [(r["player_id"], r["strokes"]) for r in sql("SELECT * FROM rounds WHERE tenant_id = 1")] == [(eid, [1, 1, 1])] and "<b>Bob</b>" not in In(e, 1).get("/ergebnisse/turniere/2")
    switch(admin, "shared")
    b.post("/konto/freigaben", ident="eva", module=["pistenplaene", "baelle", "ergebnisse", "anlagen"])
    assert "Ball Bodendorf" in e.get("/baelle/1") and "In Tenant kopieren" not in e.get("/baelle/1") and "In Tenant kopieren" not in e.get("/pistenplaene/1")
    for path in ("ball/1", "plan/1", "turnier/1", "anlage/1", "runde/1"):
        e.post("/tenants/kopieren/" + path, 403, tenant="1")
    found(b, "Bobs")
    assert "kopiert" in b.post("/tenants/kopieren/turnier/1", tenant="2") and [r["player_id"] for r in sql("SELECT player_id FROM rounds WHERE tenant_id = 2")] == [bid]
    join(b, e, "eva", 2)
    cup = sql("SELECT id FROM tournaments WHERE tenant_id = 2")[0]["id"]
    assert "gibt es in diesem Tenant schon" in In(e, 2).post(f"/tenants/kopieren/turnier/{cup}", tenant="1")
    In(e, 1).post("/ergebnisse/turniere/2/loeschen")
    assert "kopiert" in In(e, 2).post(f"/tenants/kopieren/turnier/{cup}", tenant="1")        # aus einem Tenant in den nächsten, ohne Bobs Runde
    assert [r["player_id"] for r in sql("SELECT player_id FROM rounds WHERE tenant_id = 1")] == [eid]


# --- Löschen und Bereinigung ----------------------------------------------------------------------------------------

def test_delete(admin, team, sql):
    b, bid, e, eid, *_ = team
    fill(admin, "Bodendorf")
    outside = {t: sql(f"SELECT * FROM {t} ORDER BY 1, 2") for t in ("venues", "courses", "rounds", "tournaments", "balls", "lanes", "tournament_players")}
    finishes = len(sql("SELECT * FROM ball_finishes WHERE tenant_id IS NULL"))
    fill(In(b, 1), "Bodendorf")
    b.c.post("/tenant/1/pistenplaene/2/bahn/2/foto", data={"photo": (io.BytesIO(image((400, 400))), "f.jpg")}, headers=ORIGIN)
    play(In(e, 1), [1, 1, 1], vid=2, kind="2")
    t = b.get("/tenants/1/loeschen")
    assert "Anlagen (1)" in t and "Runden (3)" in t and "Alle 2 Mitglieder" in t
    assert "Gelöscht wurde nichts" in b.post("/tenants/1/loeschen", name="Falsch") and "Gelöscht wurde nichts" in b.post("/tenants/1/loeschen") and len(sql("SELECT * FROM rounds")) == 5
    switch(admin, "shared")                                                                   # auch dann, mit Teilnehmern aus anderen Konten
    In(b, 1).get("/")
    assert "sind gelöscht" in b.post("/tenant/1/tenants/1/loeschen", name=" team ")
    assert sql("SELECT * FROM tenants") == [] == sql("SELECT * FROM plan_images") and {t: sql(f"SELECT * FROM {t} ORDER BY 1, 2") for t in outside} == outside and len(sql("SELECT * FROM ball_finishes")) == finishes
    assert "<h1>Übersicht" in b.get("/") and "<h1>Übersicht" in e.get("/")


@pytest.fixture
def sweep(app, sql):
    """Bereinigung mit simulierter Zeit: Tage seit jetzt."""
    now = datetime.now(timezone.utc)

    def run(days, seconds=5):
        with app.app_context():
            tenants.sweep(now + timedelta(days=days, seconds=seconds))
        return [r["id"] for r in sql("SELECT id FROM tenants ORDER BY id")]
    return run


def asked(sql, tid=1):
    return sql("SELECT asked_at IS NOT NULL AS a FROM tenants WHERE id = %s", tid)[0]["a"]


def test_cleanup_asks_then_deletes(admin, inbox, make, sql, sweep):
    b, bid = make("bob", email="bob@example.org")
    found(b)
    fill(In(b, 1), "Bodendorf")
    fill(admin, "Draußen")
    b.post("/tenants/1/einladen", ident="ada")                                                # eine offene Einladung zählt nicht
    assert sweep(29) == [1] and not asked(sql) and "noch benötigt" not in b.get("/")
    assert sweep(30) == [1] and asked(sql)
    m = inbox.wait()
    due = (datetime.now(timezone.utc) + timedelta(days=60)).strftime("%m.%Y")
    assert m["to"] == "bob@example.org" and "noch benötigt" in m["text"] and "Behalten" in m["text"] and due in m["text"]
    for path in ("/", "/tenants/", "/tenants/1", "/tenant/1/"):
        t = b.get(path)
        assert "Wird dieser Arbeitsbereich noch benötigt?" in t and due in t and "Behalten" in t, path
    assert "noch benötigt" not in admin.get("/")
    sweep(31), sweep(59)
    assert len(inbox.mails) == 1 and len(sql("SELECT * FROM tenants")) == 1                     # fragt nur einmal, löscht nicht zu früh
    assert sweep(60) == [] and sweep(61) == []
    assert [r["n"] for r in (sql(f"SELECT count(*) AS n FROM {t} WHERE tenant_id IS NOT NULL")[0] for t in modus.OWNED)] == [0] * len(modus.OWNED)
    assert "Draußen" in admin.get("/anlagen/") and len(sql("SELECT * FROM rounds")) == 2 and len(inbox.mails) == 1


def test_cleanup_after_a_long_break_still_asks_first(make, sql, sweep):
    b, _ = make("bob")
    found(b)
    assert sweep(400) == [1] and sweep(429) == [1] and sweep(430) == []


def test_keep(make, sql, sweep):
    b, _ = make("bob")
    found(b)
    for _ in range(2):                                                                        # immer wieder, solange jemand allein ist
        sweep(30)
        assert asked(sql)
        assert "fragen wir in 30 Tagen wieder" in b.post("/tenants/1/behalten") and not asked(sql)
        assert sweep(29) == [1] and not asked(sql)
    sweep(30)
    assert "Gelöscht wurde nichts" in b.post("/tenants/1/loeschen") and "sind gelöscht" in b.post("/tenants/1/loeschen", name="Team") and sweep(90) == []


def test_members_stop_the_deadline(make, sql, sweep):
    (b, bid), (e, eid) = make("bob"), make("eva")
    found(b)
    sweep(30)
    join(b, e, "eva")
    assert not asked(sql) and "noch benötigt" not in b.get("/") and sweep(500) == [1] and not asked(sql)
    sql("UPDATE tenants SET created = now() - interval '1 year'")
    b.post(f"/tenants/1/mitglieder/{eid}/entfernen")                                          # wieder allein: neue Frist ab jetzt
    assert sweep(29) == [1] and not asked(sql)
    sweep(30)
    assert asked(sql)
    # Ein veralteter Stand reicht nicht zum Löschen: Die Mitglieder zählen in dem Moment
    sql("ALTER TABLE tenant_members DISABLE TRIGGER changed")
    sql("INSERT INTO tenant_members (tenant_id, user_id) VALUES (1, %s)", eid)
    assert sweep(90) == [1]


def test_orphans_ask_the_creator(admin, inbox, make, sql, sweep):
    b, bid = make("bob", email="bob@example.org")
    found(b)
    found(b, "Zweite")
    for tid in (1, 2):
        assert "letzte Mitglied" in b.get(f"/tenants/{tid}") and "verlassen" in b.post(f"/tenants/{tid}/verlassen")
    b.get("/tenants/1", 404)
    b.get("/tenants/1/loeschen")
    sweep(30)
    inbox.wait(2)
    assert {m["to"] for m in inbox.mails} == {"bob@example.org"} and b.get("/").count("noch benötigt") == 2
    for path in ("behalten", "loeschen"):
        admin.post("/tenants/1/" + path, 404, name="Team")
    assert "bleibt" in b.post("/tenants/1/behalten") and members(sql) == {bid: True}
    assert sweep(60) == [1]                                                                   # der zweite ohne Antwort, der erste fragt erst wieder


def test_cleanup_runs_once(app, make, sql, monkeypatch):
    """Zwei Prozesse zugleich: eine Frage, eine Löschung."""
    b, _ = make("bob", email="bob@example.org")
    found(b)
    sent, now = [], datetime.now(timezone.utc) + timedelta(days=31)
    monkeypatch.setattr(tenants.settings, "mail_ready", lambda: True)
    monkeypatch.setattr(tenants.mail, "send_later", lambda *a: sent.append(a))
    errors = []

    def work(at):
        try:
            with app.app_context():
                tenants.sweep(at)
        except Exception as e:
            errors.append(e)
    for at in (now, now + timedelta(days=30)):
        jobs = [threading.Thread(target=work, args=(at,)) for _ in range(4)]
        [j.start() for j in jobs]
        [j.join() for j in jobs]
    assert not errors and len(sent) == 1 and sql("SELECT * FROM tenants") == []


def test_pdf_import_stays_in_its_workspace(team, sql):
    from test_pistenplaene import book, course, send_pdf
    b, bid, e, eid, *_ = team
    one = In(b, 1)
    course(one)
    assert "Bahnen markieren" in send_pdf(b, book("red"), path="/tenant/1/pistenplaene/import")
    found(b, "Zweite")
    for other in (b, In(b, 2), In(e, 1)):                                                     # anderer Arbeitsbereich, anderes Mitglied
        status = 403 if other is b else 404                                                   # außerhalb hat Bob kein Recht am Modul
        other.get("/pistenplaene/import/1", status)
        other.get("/pistenplaene/import/1/seite/1", status)
        other.post("/pistenplaene/import/1", status, system="beton", areas="[[0,1,0,0,500,500]]")
    assert "wähle die Anlage" in send_pdf(b, book("red"), path="/tenant/2/pistenplaene/import")
    assert "importiert" in one.post("/pistenplaene/import/1", system="beton", areas="[[0,1,0,0,500,500]]")
    assert sql("SELECT DISTINCT tenant_id FROM courses") == sql("SELECT DISTINCT tenant_id FROM plan_images") == [{"tenant_id": 1}]
    send_pdf(b, book("red"), path="/tenant/1/pistenplaene/import")
    assert "sind gelöscht" in b.post("/tenants/1/loeschen", name="Team") and not sql("SELECT * FROM plan_imports")


# --- Runden für mehrere Spieler -----------------------------------------------------------------

def sheets(**strokes):
    """p7=[1, 2] → Felder des Spielzettels für Konto 7."""
    return {f"s_{p[1:]}_{nr}": s for p, found in strokes.items() for nr, s in enumerate(found, 1)}


def test_rounds_for_several_players(admin, team, sql):
    b, bid, e, eid, k, kid = team
    one = In(b, 1)
    one.post("/anlagen/neu", name="Bodendorf", place="Bonn")
    vid = sql("SELECT max(id) AS id FROM venues")[0]["id"]
    at = f"/ergebnisse/neu?venue_id={vid}&system=beton&lanes=3"
    both, data = at + f"&player={bid}&player={eid}", {"played_on": str(TODAY), "kind": "training"}
    t = one.get(at)
    assert "Spieler: Bob" in t and "Eva" in t and "Kai" not in t and 'name="s_1"' in t and "<table" not in t                                    # ohne Auswahl wie bisher
    t = one.get(both)
    assert "Runden erfassen" in t and t.count('name="s_') == 6 and f'name="s_{eid}_3"' in t and "Runden speichern" in t and "Bahn für Bahn" in t
    me, mate = f"p{bid}", f"p{eid}"
    t = one.post(both, **data, **sheets(**{me: [1, 2, 3], mate: [2, 2, ""]}))
    assert "Eva, Bahn 3: Bitte 1 bis 7" in t and not sql("SELECT * FROM rounds") and 'value="1"' in t                                            # alle oder keine, die Eingaben bleiben
    assert "2 Runden gespeichert" in one.post(both, **data, **sheets(**{me: [1, 2, 3], mate: [2, 2, 2]}))
    assert sql("SELECT player_id, strokes, tenant_id FROM rounds ORDER BY player_id") == [{"player_id": bid, "strokes": [1, 2, 3], "tenant_id": 1}, {"player_id": eid, "strokes": [2, 2, 2], "tenant_id": 1}]
    assert "Bob hat eine Runde für dich erfasst: Bodendorf · Beton · 3 Bahnen, 6 Schläge." in e.get("/inbox/aenderungen") and "für dich erfasst" not in b.get("/inbox/aenderungen")
    t = one.post(both, **data, **sheets(**{me: [1, 1, 1], mate: [2, 2, 2]}))
    assert "gleichem Ergebnis von Eva" in t and len(sql("SELECT * FROM rounds")) == 2
    assert "2 Runden gespeichert" in one.post(both, again="1", **data, **sheets(**{me: [1, 1, 1], mate: [2, 2, 2]}))
    assert "Runde gespeichert" in one.post(at + f"&player={eid}", **data, **sheets(**{mate: [3, 3, 3]}))                # auch nur für Eva
    # Turnier: neu angelegt, danach jeder seine nächste freie Runde
    cup = {"played_on": str(TODAY), "kind": "neu", "tournament_name": "Cup"}
    one.post(both, **cup, **sheets(**{me: [1, 1, 2], mate: [1, 2, 2]}))
    tid = sql("SELECT id FROM tournaments")[0]["id"]
    sql("UPDATE tournaments SET rounds = 2")
    assert "Für mehrere Spieler erfassen" in one.get(f"/ergebnisse/turniere/{tid}")
    one.post(f"/ergebnisse/neu?tournament={tid}&player={eid}", played_on=str(TODAY), **sheets(**{mate: [5, 5, 5]}))
    assert sql("SELECT player_id, tournament_round FROM rounds WHERE tournament_id = %s ORDER BY id", tid) == [{"player_id": p, "tournament_round": n} for p, n in ((bid, 1), (eid, 1), (eid, 2))]
    assert "schon erfasst für Eva" in one.get(f"/ergebnisse/neu?tournament={tid}&player={bid}&player={eid}") and sql("SELECT rounds FROM tournaments") == [{"rounds": 2}]
    assert "Runde 2 erfassen" in one.get(f"/ergebnisse/neu?tournament={tid}&player={bid}")                                                        # nur ich: der gewohnte Zettel


def test_rounds_for_others_only_in_the_tenant(admin, team, sql):
    from test_app import group
    b, bid, e, eid, k, kid = team
    group(admin, sql, "Alle", [bid, eid, kid], anlagen="Verwalten", ergebnisse="Verwalten")
    for who in (b, In(b, 1)):
        who.post("/anlagen/neu", name="Platz")
    out, inside = [r["id"] for r in sql("SELECT id FROM venues ORDER BY tenant_id NULLS FIRST")]
    data = {"played_on": str(TODAY), "kind": "training"}
    at = lambda vid: f"/ergebnisse/neu?venue_id={vid}&system=beton&lanes=1"
    for who in (b, admin):                                                                     # außerhalb: niemand, auch kein Administrator
        assert "Spieler:" not in who.get(at(out))
        who.get(at(out) + f"&player={eid}", 403)
        who.post(at(out) + f"&player={bid}&player={eid}", 403, **data, **sheets(**{f"p{bid}": [1], f"p{eid}": [1]}))
    b.post(at(out), **data, s_1="2", player=str(eid), **sheets(**{f"p{eid}": [1]}))              # untergeschobene Felder zählen nicht
    assert sql("SELECT player_id, strokes FROM rounds") == [{"player_id": bid, "strokes": [2]}]
    for bad in (kid, 999, "x"):                                                                # kein Mitglied
        In(b, 1).post(at(inside) + f"&player={bid}&player={bad}", 404, **data, **sheets(**{f"p{bid}": [1], f"p{bad}": [1]}))
    In(k, 1).post(at(inside) + f"&player={eid}", **data, **sheets(**{f"p{eid}": [1]}))           # Kai gehört nicht dazu
    sql("UPDATE users SET status = 'locked' WHERE id = %s", eid)
    In(b, 1).get(at(inside) + f"&player={eid}", 404)
    assert len(sql("SELECT * FROM rounds")) == 1
