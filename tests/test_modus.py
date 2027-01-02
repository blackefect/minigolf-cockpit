"""Betriebsmodus: Personal Mode wie bisher, Shared Mode mit getrennten Beständen, Wechsel in beide Richtungen."""
import io

import pytest

from app import modus
from conftest import ORIGIN
from test_app import group
from test_ergebnisse import BA, TODAY, play, page, post, sheet, site  # noqa: F401
from test_pistenplaene import course, image, run, save, upload

MODE = "/verwaltung/betriebsmodus"
MODULES = dict.fromkeys(("anlagen", "pistenplaene", "ergebnisse", "baelle"), "Verwalten")


@pytest.fixture
def two(admin, make, sql):
    """Bob und Eva dürfen in allen Modulen alles."""
    (b, bid), (e, eid) = make("bob"), make("eva")
    group(admin, sql, "Alle", [bid, eid], **MODULES)
    return b, bid, e, eid


def switch(admin, to, **owners):
    return admin.post(MODE, to=to, **owners)


def counts(sql):
    return {t: sql(f"SELECT count(*) AS n FROM {t}")[0]["n"] for t in (*modus.OWNED, "lanes", "lane_versions", "plan_images", "tournament_players")}


def fill(b, name):
    """Von allem etwas; liefert nichts, die IDs zählen hoch."""
    course(b, name)
    b.post("/baelle/neu", maker="Marke " + name, name="Ball " + name)
    vid = b.get("/ergebnisse/neu?go=0").split(f">{name}, Bonn</option>")[0].rsplit('value="', 1)[1].split('"')[0]
    play(b, [1, 2, 3], vid=vid, note="Notiz " + name)
    play(b, [2, 2, 3], vid=vid, kind="neu", tournament_name="Cup " + name)


def test_every_owned_table_is_listed(sql):
    """Ein neues Modul ruft make_owned auf und trägt seine Tabelle in modus.OWNED ein."""
    assert {r["t"] for r in sql("SELECT table_name AS t FROM information_schema.columns WHERE column_name = 'private' AND table_schema = 'public'")} == set(modus.OWNED)


def test_only_admins_switch(admin, two, sql):
    b = two[0]
    b.get(MODE, 403)
    b.post(MODE, 403, to="shared")
    t = admin.get(MODE)
    assert "Ein gemeinsamer Bestand" in t and "Jeder hat seinen eigenen Bestand" in t and "Jetzt zum Shared Mode wechseln" in t
    assert "inzwischen geändert" in switch(admin, "personal") and "inzwischen geändert" in switch(admin, "x")
    assert "läuft jetzt im Shared Mode" in switch(admin, "shared") and "Jetzt zum Personal Mode wechseln" in admin.get(MODE)
    assert "steht im jeweiligen Modul unter" in b.get("/")


def test_personal_mode_shares_everything(two, sql):
    b, bid, e, _ = two
    fill(b, "Bodendorf")
    for path, text in (("/anlagen/", "Bodendorf"), ("/pistenplaene/", "Bodendorf"), ("/baelle/?q=", "Ball Bodendorf"), ("/ergebnisse/", "Cup Bodendorf"), ("/ergebnisse/1", "Notiz Bodendorf"), ("/ergebnisse/turniere/1", "Bob"), ("/ergebnisse/statistik", "Bob")):
        assert text in e.get(path), path
    assert "gespeichert" in e.post("/baelle/1/bearbeiten", maker="Neu", name="Von Eva") and "gespeichert" in e.post("/anlagen/1/bearbeiten", name="Bodendorf", place="Bonn")
    assert "gespeichert" in save(e, 1, runs=[run()]) and "gelöscht" in e.post("/baelle/1/loeschen")
    for t in ("venues", "courses", "rounds", "tournaments"):
        assert [(r["owner_id"], r["private"]) for r in sql(f"SELECT DISTINCT owner_id, private FROM {t}")] == [(bid, False)], t


def test_shared_mode_isolates(admin, two, sql):
    b, bid, e, eid = two
    switch(admin, "shared")
    fill(b, "Bodendorf")
    save(b, 1, runs=[run()], notes="Geheim")
    upload(b, image((400, 400)), nr=2)
    b.post("/baelle/lackierungen", name="Boblack")
    iid, fid = sql("SELECT id FROM plan_images")[0]["id"], sql("SELECT id FROM ball_finishes WHERE name = 'Boblack'")[0]["id"]
    before = {t: sql(f"SELECT * FROM {t} ORDER BY 1, 2") for t in counts(sql)}
    for other in (e, admin):                                                                  # auch Administratoren sehen nichts Fremdes
        for path in ("/anlagen/", "/pistenplaene/", "/baelle/", "/baelle/?q=", "/baelle/?q=Bodendorf", "/baelle/lackierungen", "/baelle/neu", "/ergebnisse/", f"/ergebnisse/?player={bid}", "/ergebnisse/turniere/", "/ergebnisse/statistik", "/ergebnisse/statistik?venue=1",
                     "/ergebnisse/neu", "/pistenplaene/neu", "/ergebnisse/turniere/neu"):
            t = other.get(path)
            assert "Bodendorf" not in t and "Boblack" not in t and "Bob<" not in t, path
        for path in ("/anlagen/1", "/anlagen/1/bearbeiten", "/pistenplaene/1", "/pistenplaene/1/pdf", "/pistenplaene/1/bearbeiten", "/pistenplaene/1/bahn/1", "/pistenplaene/1/bahn/1/bearbeiten", "/pistenplaene/1/bahn/1/fassungen", "/pistenplaene/1/lageplan", "/pistenplaene/1/grafiken",
                     f"/pistenplaene/bild/{iid}", f"/pistenplaene/bild/{iid}?klein=1", "/baelle/1", "/baelle/1/bearbeiten", "/ergebnisse/1", "/ergebnisse/1/bearbeiten", "/ergebnisse/turniere/1", "/ergebnisse/turniere/1/bearbeiten", "/ergebnisse/neu?tournament=1&round=1"):
            other.get(path, 404)
        for path in ("/anlagen/1/bearbeiten", "/anlagen/1/loeschen", "/pistenplaene/1/bearbeiten", "/pistenplaene/1/loeschen", "/pistenplaene/1/duplizieren", "/pistenplaene/1/lageplan", "/pistenplaene/1/lageplan/bild", "/pistenplaene/1/bahn/1/bearbeiten", "/pistenplaene/1/bahn/1/foto",
                     "/pistenplaene/1/bahn/1/grafik", "/pistenplaene/1/bahn/1/fassungen/1", "/baelle/1/bearbeiten", "/baelle/1/loeschen", f"/baelle/lackierungen/{fid}/loeschen", "/ergebnisse/1/bearbeiten", "/ergebnisse/1/loeschen", "/ergebnisse/turniere/1/bearbeiten", "/ergebnisse/turniere/1/loeschen",
                     "/ergebnisse/neu?tournament=1&round=1"):
            other.post(path, 404, name="Übernahme", maker="x")
        assert 'class="note error"' in other.get("/ergebnisse/neu?go=1&venue_id=1&system=beton&lanes=3")                    # fremde IDs in Formularen
        assert "wähle die Anlage" in other.post("/pistenplaene/neu", venue="1", system="beton", count="18")
        assert "Lackierung gibt es nicht" in other.post("/baelle/neu", maker="x", name="y", finish_id=str(fid))
    assert {t: sql(f"SELECT * FROM {t} ORDER BY 1, 2") for t in before} == before
    # Eva arbeitet unabhängig, auch mit denselben Namen; eine mitgeschickte Benutzer-ID zählt nicht
    fill(e, "Bodendorf")
    e.post("/baelle/neu", maker="Eva", name="Ball", owner_id=str(bid), player_id=str(bid))
    assert "hinzugefügt" in e.post("/baelle/lackierungen", name="Boblack")
    assert {t: [r["owner_id"] for r in sql(f"SELECT owner_id FROM {t} ORDER BY id")] for t in ("venues", "courses", "tournaments", "rounds", "balls")} \
        == {"venues": [bid, eid], "courses": [bid, eid], "tournaments": [bid, eid], "rounds": [bid, bid, eid, eid], "balls": [bid, eid, eid]}
    t = e.get("/ergebnisse/3")
    assert "Platz 1 von 1" in t and "Bob" not in t
    assert "1 Ball" in b.get("/baelle/?q=") and "gelöscht" in e.post("/baelle/2/loeschen") and "gelöscht" in e.post("/pistenplaene/2/loeschen") and len(sql("SELECT * FROM plan_images")) == 1


def test_switching_keeps_data(admin, two, sql):
    """Gemeinsame Einträge: Zuordnung vor dem Wechsel, danach nur der Besitzer, zurück wieder alle. Privates bleibt privat."""
    b, bid, e, eid = two
    fill(b, "Bodendorf")
    sql("UPDATE balls SET owner_id = NULL")                                                   # wie vor der Migration angelegt
    sql("UPDATE venues SET owner_id = NULL")
    t = admin.get(MODE)
    assert "Anlagen (1)" in t and "Bälle (1)" in t and "Turniere (" not in t
    for bad in ({}, {"venues": str(bid)}, {"venues": str(bid), "balls": "99"}, {"venues": str(bid), "balls": "x"}):
        assert "gehören sollen" in switch(admin, "shared", **bad)
        assert sql("SELECT owner_id FROM venues")[0]["owner_id"] is None and "Ein gemeinsamer Bestand" in admin.get(MODE) and "Ball" in e.get("/baelle/?q=")
    before = counts(sql)
    assert "läuft jetzt im Shared Mode" in switch(admin, "shared", venues=str(eid), balls=str(bid)) and counts(sql) == before
    assert "Ball Bodendorf" in b.get("/baelle/?q=") and "Ball Bodendorf" not in e.get("/baelle/?q=")
    # Die Anlage gehört Eva, Bobs Pläne und Runden hängen daran: für ihn lesbar, für beide nicht änderbar
    t = b.get("/anlagen/1")
    assert "Bodendorf" in t and "Anlage bearbeiten" not in t and "Notiz Bodendorf" in b.get("/ergebnisse/1")
    b.post("/anlagen/1/bearbeiten", 403, name="x")
    b.post("/anlagen/1/loeschen", 403)
    for path in ("bearbeiten", "loeschen"):
        assert "Einträge anderer Benutzer" in e.post(f"/anlagen/1/{path}", name="Umbenannt")
    assert sql("SELECT name FROM venues")[0]["name"] == "Bodendorf" and "Noch kein Pistenplan" in e.get("/anlagen/")
    # Im Shared Mode: Bob ändert seinen Plan und legt einen Ball an
    save(b, 1, runs=[run()], notes="Geheim")
    b.post("/baelle/neu", maker="Bob", name="Privatball")
    before = counts(sql)
    assert "läuft jetzt im Personal Mode" in switch(admin, "personal") and counts(sql) == before
    t = e.get("/baelle/?q=")
    assert "Ball Bodendorf" in t and "Privatball" not in t and "Privatball" in b.get("/baelle/?q=")
    for other in (e, admin):
        other.get("/baelle/2", 404)
        other.get("/pistenplaene/1", 404)
        assert "Geheim" not in other.get("/pistenplaene/") and "Cup Bodendorf" in other.get("/ergebnisse/")
        assert "Private Einträge" not in other.get("/konto")
    assert "Einträge anderer Benutzer" in e.post("/anlagen/1/loeschen") or "Runden" in e.post("/anlagen/1/loeschen")
    assert "Einträge, die sonst niemand sieht" in admin.post(f"/verwaltung/benutzer/{bid}/loeschen")
    t = b.get("/konto")
    assert "Pistenpläne: 1, Bälle: 1" in t
    assert "für alle mit Zugriff sichtbar" in b.post("/konto/freigeben")
    assert "Privatball" in e.get("/baelle/?q=") and "Geheim" in e.get("/pistenplaene/1/bahn/1") and "Private Einträge" not in b.get("/konto")
    assert "läuft jetzt im Shared Mode" in switch(admin, "shared") and "Privatball" not in e.get("/baelle/?q=")
    b.post("/konto/freigeben")                                                                # wirkt im Shared Mode nicht
    assert counts(sql) == before


def test_common_tournament_through_the_switch(admin, two, sql):
    """Gemeinsames Turnier: Im Shared Mode sieht jeder nur sich darin, danach ist die Rangliste wieder vollständig."""
    b, bid, e, eid = two
    course(b)
    play(b, [1, 2, 3], kind="neu", tournament_name="Cup")
    play(e, [2, 2, 3], kind="1")
    switch(admin, "shared")
    for who, name, other in ((b, "Bob", "Eva"), (e, "Eva", "Bob")):
        t = who.get("/ergebnisse/turniere/1")
        assert f"<b>{name}</b>" in t and f"<b>{other}</b>" not in t
        assert f"<b>{other}</b>" not in who.get("/ergebnisse/") and "Mitspieler" not in who.get(f"/ergebnisse/{1 if who is b else 2}")
    e.get("/ergebnisse/1", 404)
    assert "Turnier bearbeiten" not in e.get("/ergebnisse/turniere/1") and "jemand anderes mit 1 Runden" in play(e, [1, 1, 1], kind="1")
    e.post("/ergebnisse/turniere/1/loeschen", 403)
    assert "Einträge anderer Benutzer" in b.post("/ergebnisse/turniere/1/loeschen")
    assert [r["tournament_id"] for r in sql("SELECT tournament_id FROM rounds")] == [1, 1]
    assert "Als Runde 2 gespeichert" in play(b, [1, 1, 1], kind="1")
    switch(admin, "personal")
    t = admin.get("/ergebnisse/turniere/1")
    assert "<b>Bob</b>" in t and "<b>Eva</b>" in t and sql("SELECT private FROM rounds ORDER BY id") == [{"private": False}, {"private": False}, {"private": True}]
    assert "1 Runde<" in admin.get(f"/ergebnisse/?player={bid}") and "2 Runden" in b.get(f"/ergebnisse/?player={bid}")


def test_same_link_in_shared_mode(admin, two, sql, site):  # noqa: F811
    b, bid, e, eid = two
    switch(admin, "shared")
    for who, nr, name in ((b, 116, "Bob"), (e, 117, "Eva")):
        who.post("/anlagen/neu", name="Helle")
        site[f"{BA}{nr}.htm"] = page(("E", "Halver Helle Miniaturgolf", [[1, 2, 1]]), player=name)
        assert "1 neuer Runde" in post(who, f"{BA}{nr}.htm") and "sind schon erfasst" in post(who, f"{BA}{nr}.htm")
    assert [(t["owner_id"], t["venue_id"]) for t in sql("SELECT * FROM tournaments ORDER BY id")] == [(bid, 1), (eid, 2)]


def test_copied_images_survive(admin, two, sql):
    """Kopien teilen sich Bilder über Besitzer hinweg: Löschen entfernt nie das Bild des anderen."""
    b, bid, e, eid = two
    course(b)
    upload(b, image((400, 400)))
    e.post("/pistenplaene/1/duplizieren")
    iid = sql("SELECT id FROM plan_images")[0]["id"]
    switch(admin, "shared")
    assert e.c.get(f"/pistenplaene/bild/{iid}").status_code == 200
    b.post("/pistenplaene/1/loeschen")
    assert e.c.get(f"/pistenplaene/bild/{iid}").status_code == 200 and len(sql("SELECT * FROM plan_images")) == 1


def test_roles_still_apply(admin, make, sql):
    b, uid = make("bob")
    switch(admin, "shared")
    b.get("/baelle/", 403)
    group(admin, sql, "Leser", [uid], baelle="Lesen")
    b.get("/baelle/")
    b.post("/baelle/neu", 403, maker="x", name="y")
    assert "sonst niemand" not in admin.post(f"/verwaltung/benutzer/{uid}/loeschen")           # ohne eigene Einträge wie bisher löschbar


def test_database_is_closed_without_scope(app, two, sql):
    """Vergisst Code Nutzer und Modus, zeigt die Datenbank nichts; Verbindungen gehen ohne beides zurück."""
    from app import db
    fill(two[0], "Bodendorf")
    with app.test_request_context():
        assert {db.value(f"SELECT count(*) FROM {t}") for t in (*modus.OWNED, "lanes", "lane_versions", "tournament_players") if t != "ball_finishes"} == {0}
        db.scope(two[1], "personal")
        assert db.value("SELECT count(*) FROM rounds") == 2
        db.conn().commit()
    assert sql("SELECT current_user AS u, current_setting('app.user', true) AS id")[0] in ({"u": "cockpit", "id": None}, {"u": "cockpit", "id": ""})


# --- Freigaben -------------------------------------------------------------------------------

def give(b, ident, *modules):
    return b.post("/konto/freigaben", ident=ident, module=list(modules))


def test_share_is_read_only(admin, two, sql):
    b, bid, e, eid = two
    switch(admin, "shared")
    fill(b, "Bodendorf")
    save(b, 1, runs=[run()], notes="Hinweis")
    upload(b, image((400, 400)), nr=2)
    b.post("/baelle/lackierungen", name="Boblack")
    iid, fid = sql("SELECT id FROM plan_images")[0]["id"], sql("SELECT id FROM ball_finishes WHERE name = 'Boblack'")[0]["id"]
    b.post("/baelle/1/bearbeiten", maker="Marke", name="Ball Bodendorf", finish_id=str(fid))
    assert "Freigegeben für Eva." in give(b, " EVA ", "anlagen", "pistenplaene", "ergebnisse", "baelle") and "Für dich freigegeben: Bob (Anlagen, Pistenpläne, Ergebnismanagement, Ballverwaltung)" in e.get("/konto")
    reads = {"/anlagen/?geteilt=1": "von Bob", "/anlagen/1": "von Bob", "/pistenplaene/?geteilt=1": "von Bob", "/pistenplaene/1": "von Bob", "/pistenplaene/1/bahn/1": "Hinweis", "/baelle/?q=&geteilt=1": "von Bob", "/baelle/1": "Boblack", "/ergebnisse/?geteilt=1": "Cup Bodendorf", "/ergebnisse/1": "Notiz Bodendorf",
             "/ergebnisse/turniere/1": "<b>Bob</b>", "/ergebnisse/statistik?geteilt=1": "Bob"}
    for path, text in reads.items():
        t = e.get(path)
        assert text in t and "earbeiten" not in t and "Duplizieren" not in t and "öschen" not in t and "Meine Runde" not in t, path
        assert "Bodendorf" not in admin.get(path, 200 if "geteilt" in path else 404), path                      # nur für Eva
    for path in ("/anlagen/", "/pistenplaene/", "/baelle/", "/baelle/?q=", "/ergebnisse/", "/ergebnisse/turniere/", "/ergebnisse/statistik"):       # der eigene Bestand bleibt frei davon
        t = e.get(path)
        assert "Bodendorf" not in t and "Bob" not in t and ">Mit dir Geteilt</a>" in t and ">Mit dir Geteilt</a>" not in b.get(path), path
    for path, back in (("/anlagen/1", "/anlagen/"), ("/pistenplaene/1", "/pistenplaene/"), ("/baelle/1", "/baelle/"), ("/ergebnisse/1", "/ergebnisse/"), ("/ergebnisse/turniere/1", "/ergebnisse/")):
        assert f'href="{back}?geteilt=1"' in e.get(path), path
    assert "<b>Marke</b>" in e.get("/baelle/?geteilt=1") and "Ball Bodendorf" in e.get("/baelle/?maker=Marke&geteilt=1") and "Boblack" in e.get("/baelle/?q=&geteilt=1")
    assert e.c.get("/pistenplaene/1/pdf").data.startswith(b"%PDF") and e.c.get(f"/pistenplaene/bild/{iid}").status_code == 200
    before = {t: sql(f"SELECT * FROM {t} ORDER BY 1, 2") for t in counts(sql)}
    for path in ("/anlagen/1/bearbeiten", "/anlagen/1/loeschen", "/pistenplaene/1/bearbeiten", "/pistenplaene/1/loeschen", "/pistenplaene/1/duplizieren", "/pistenplaene/1/lageplan", "/pistenplaene/1/lageplan/bild", "/pistenplaene/1/grafiken", "/pistenplaene/1/bahn/1/bearbeiten", "/pistenplaene/1/bahn/1/foto",
                 "/pistenplaene/1/bahn/1/grafik", "/baelle/1/bearbeiten", "/baelle/1/loeschen", "/ergebnisse/1/bearbeiten", "/ergebnisse/1/loeschen", "/ergebnisse/turniere/1/bearbeiten", "/ergebnisse/turniere/1/loeschen"):
        e.post(path, 403, name="Übernahme", maker="x")
    vid = sql("SELECT max(id) AS id FROM lane_versions")[0]["id"]
    e.post(f"/pistenplaene/1/bahn/1/fassungen/{vid}", 404)
    e.get("/pistenplaene/1/bahn/1/fassungen", 403)
    # Eigenes darf nicht an Freigegebenem hängen, sonst könnte Bob es nicht mehr ändern
    e.post("/ergebnisse/neu?tournament=1&round=1", 404)
    for path in ("/ergebnisse/neu", "/pistenplaene/neu", "/ergebnisse/turniere/neu", "/baelle/neu", "/baelle/lackierungen"):
        t = e.get(path)
        assert "Bodendorf" not in t and "Boblack" not in t, path
    assert 'class="note error"' in e.get("/ergebnisse/neu?go=1&venue_id=1&system=beton&lanes=3") and "wähle die Anlage" in e.post("/pistenplaene/neu", venue="1", system="beton", count="18")
    assert "Lackierung gibt es nicht" in e.post("/baelle/neu", maker="x", name="y", finish_id=str(fid))
    assert {t: sql(f"SELECT * FROM {t} ORDER BY 1, 2") for t in before} == before
    data = {"file": (io.BytesIO(b"Hersteller;Ballname\nMarke Bodendorf;Ball Bodendorf"), "b.csv")}                      # Bobs gleicher Ball zählt beim Import nicht
    assert "1 Ball importiert" in e.c.post("/baelle/import", data=data, headers=ORIGIN, follow_redirects=True).text
    fill(e, "Bodendorf")                                                                      # Gleichnamiges wird ein eigener Eintrag
    assert [r["owner_id"] for r in sql("SELECT owner_id FROM venues ORDER BY id")] == [bid, eid]
    assert "gespeichert" in b.post("/anlagen/1/bearbeiten", name="Neuer Name") and "Neuer Name" in e.get("/anlagen/?geteilt=1")
    # Beenden wirkt sofort
    assert "Freigabe beendet" in b.post(f"/konto/freigaben/{eid}/beenden")
    for path in ("/anlagen/1", "/pistenplaene/1", "/baelle/1", "/ergebnisse/1", "/ergebnisse/turniere/1", f"/pistenplaene/bild/{iid}"):
        e.get(path, 404)
    assert "Neuer Name" not in e.get("/anlagen/?geteilt=1") and "teilt gerade niemand" in e.get("/anlagen/?geteilt=1") and "Für dich freigegeben" not in e.get("/konto")


def test_share_only_the_chosen_module(admin, two, sql):
    b, bid, e, eid = two
    switch(admin, "shared")
    fill(b, "Bodendorf")
    for bad, error in (({"ident": "eva"}, "was du freigeben"), ({"ident": "eva", "module": "benutzer"}, "was du freigeben"), ({"ident": "bob", "module": "baelle"}, "eigenes Konto"), ({"ident": "niemand", "module": "baelle"}, "kein aktives Konto"), ({"module": "baelle"}, "kein aktives Konto")):
        assert error in b.post("/konto/freigaben", **bad), bad
    assert sql("SELECT * FROM shares") == []
    give(b, "eva", "baelle")
    assert "Ball Bodendorf" in e.get("/baelle/?q=&geteilt=1") and "Bodendorf" not in e.get("/anlagen/?geteilt=1") + e.get("/pistenplaene/?geteilt=1") + e.get("/ergebnisse/?geteilt=1")
    give(b, "eva", "ergebnisse")                                                              # ersetzt die frühere Freigabe
    assert "Ball Bodendorf" not in e.get("/baelle/?q=&geteilt=1") and "Bodendorf" in e.get("/ergebnisse/?geteilt=1") and "Bodendorf" in e.get("/anlagen/1")      # die Anlage der Runden ist mit lesbar
    e.get("/pistenplaene/1", 404)
    e.post(f"/konto/freigaben/{bid}/beenden")                                                 # nur der Besitzer beendet
    e.post(f"/konto/freigaben/{eid}/beenden")
    assert [(r["owner_id"], r["user_id"], r["module"]) for r in sql("SELECT * FROM shares")] == [(bid, eid, "ergebnisse")]
    fill(e, "Evaheim")
    assert "Evaheim" not in "".join(b.get(p + s) for p in ("/baelle/?q=", "/ergebnisse/?", "/anlagen/?") for s in ("", "&geteilt=1"))         # gilt nicht umgekehrt


def test_share_after_switching_back_and_roles(admin, two, make, sql):
    b, _, e, _ = two
    c, cid = make("cem")
    switch(admin, "shared")
    b.post("/baelle/neu", maker="Bob", name="Privatball")
    give(b, "eva", "baelle")
    give(b, "cem", "baelle")
    c.get("/baelle/", 403)                                                                    # ohne Recht im Modul hilft die Freigabe nicht
    switch(admin, "personal")
    assert "Privatball" in e.get("/baelle/?q=&geteilt=1") and ">Gemeinsam</a>" in e.get("/baelle/") and "Privatball" not in e.get("/baelle/?q=") + admin.get("/baelle/?q=") + admin.get("/baelle/?q=&geteilt=1")
    e.post("/baelle/1/bearbeiten", 403, maker="x", name="y")
    assert "gelöscht" in admin.post(f"/verwaltung/benutzer/{cid}/loeschen") and len(sql("SELECT * FROM shares")) == 1


def test_share_mixed_on_one_venue(admin, two, sql):
    """Eigenes und Geteiltes an derselben Anlage und im selben Turnier steht getrennt."""
    b, _, e, _ = two
    course(b)
    play(b, [1, 1, 1], kind="neu", tournament_name="Cup")
    e.post("/pistenplaene/1/duplizieren")
    play(e, [2, 2, 2], kind="1")
    sql("UPDATE courses SET name = CASE id WHEN 1 THEN 'Bobplan' ELSE 'Evaplan' END")
    switch(admin, "shared")
    give(b, "eva", "anlagen", "pistenplaene", "ergebnisse")
    t = e.get("/anlagen/1")
    assert t.index("Evaplan") < t.index("Geteilte Pistenpläne") < t.index("Bobplan") and "Geteilte" not in b.get("/anlagen/1")
    own, shared = e.get("/pistenplaene/"), e.get("/pistenplaene/?geteilt=1")
    assert "Evaplan" in own and "Bobplan" not in own and "Bobplan" in shared and "Evaplan" not in shared
    own, shared = e.get("/ergebnisse/"), e.get("/ergebnisse/?geteilt=1")
    assert "<b>Eva</b>" in own and "<b>Bob</b>" not in own and "<b>Bob</b>" in shared and "<b>Eva</b>" not in shared
    t = e.get("/ergebnisse/turniere/1")                                                       # mein Turnier mit voller Rangliste, Bobs Runden sind geteilt
    assert "Cup" in e.get("/ergebnisse/turniere/") and "<b>Bob</b>" in t and "<b>Eva</b>" in t and "tournament=1&amp;player=" in t and t.count("geteilt=1") == 1
    assert "<dt>Rekord</dt><dd>6" in e.get("/ergebnisse/2") and "<b>Bob</b>" in e.get("/ergebnisse/2")


def test_share_single_items(admin, two, make, sql):
    """Ein Plan und eine Runde: nur diese, nur für dieses Konto, nur lesend."""
    b, bid, e, eid = two
    switch(admin, "shared")
    fill(b, "Bodendorf")                                                                      # Runde 1 Training, Runde 2 im Cup
    b.post("/pistenplaene/1/duplizieren")
    sql("UPDATE courses SET name = CASE id WHEN 1 THEN 'Erster' ELSE 'Zweiter' END")
    upload(b, image((400, 400)))
    iid = sql("SELECT id FROM plan_images")[0]["id"]
    assert "<summary>Teilen" in b.get("/pistenplaene/1") and "<summary>Teilen" in b.get("/ergebnisse/2")
    for bad, error in (("bob", "eigenes Konto"), ("niemand", "kein aktives Konto"), ("", "kein aktives Konto")):
        assert error in b.post("/konto/freigaben/plan/1", ident=bad)
    for path in ("plan/1", "runde/2", "ball/1", "plan/99", "plan/1/%d/beenden" % eid):        # Fremdes und Unbekanntes gibt es nicht
        e.post("/konto/freigaben/" + path, 404, ident="eva")
    assert sql("SELECT * FROM item_shares") == []
    assert "Freigegeben für Eva." in b.post("/konto/freigaben/plan/1", ident="eva") and "Freigegeben für Eva." in b.post("/konto/freigaben/plan/1", ident="eva")
    b.post("/konto/freigaben/runde/2", ident="eva")
    assert len(sql("SELECT * FROM item_shares")) == 2
    own, t = e.get("/pistenplaene/"), e.get("/pistenplaene/?geteilt=1")
    assert "Bodendorf" not in own and ">Mit dir Geteilt</a>" in own and "Erster" in t and "von Bob" in t and "Zweiter" not in t
    t = e.get("/pistenplaene/1")
    assert "<summary>Teilen" not in t and "bearbeiten" not in t and e.c.get(f"/pistenplaene/bild/{iid}").status_code == 200
    assert "Zweiter" not in e.get("/anlagen/1") and "Cup Bodendorf" in e.get("/ergebnisse/?geteilt=1") and "Notiz" not in e.get("/ergebnisse/2")
    t = e.get("/ergebnisse/turniere/1")
    assert "<b>Bob</b>" in t and "Meine Runde" not in t and "Ball Bodendorf" not in e.get("/baelle/?q=&geteilt=1")
    e.get("/pistenplaene/2", 404)
    e.get("/ergebnisse/1", 404)
    for path in ("/pistenplaene/1/bearbeiten", "/pistenplaene/1/loeschen", "/pistenplaene/1/duplizieren", "/pistenplaene/1/bahn/1/bearbeiten", "/ergebnisse/2/bearbeiten", "/ergebnisse/2/loeschen"):
        e.post(path, 403, name="x")
    e.post("/konto/freigaben/plan/1", 404, ident="ada")                                       # nicht weiterreichen
    for path in ("/pistenplaene/1", "/ergebnisse/2", "/ergebnisse/turniere/1", "/anlagen/1"):
        admin.get(path, 404)                                                                  # Dritte sehen nichts
    t = b.get("/konto")
    assert "Pistenplan Bodendorf · Erster" in t and "Runde vom" in t and "für Eva" in t and "Bob (einzelne Einträge)" in e.get("/konto")
    # Ganzes Modul und Einzelnes sind unabhängig; zurück im Personal Mode bleibt es bei dem einen Konto
    give(b, "eva", "pistenplaene")
    b.post(f"/konto/freigaben/{eid}/beenden")
    e.get("/pistenplaene/2", 404)
    switch(admin, "personal")
    assert "Erster" in e.get("/pistenplaene/1") and "<summary>Teilen" in b.get("/pistenplaene/1")
    admin.get("/pistenplaene/1", 404)
    assert "<h1>Mein Konto" in b.post(f"/konto/freigaben/plan/1/{eid}/beenden", konto="1")
    e.get("/pistenplaene/1", 404)
    b.post("/ergebnisse/2/loeschen")
    assert sql("SELECT * FROM item_shares") == []


def test_share_item_needs_ownership_in_the_database(app, two, sql):
    """Auch ohne die Prüfung im Code lässt die Datenbank nur Eigenes freigeben."""
    import psycopg
    from app import db
    b, bid, e, eid = two
    course(b)
    with app.test_request_context(), pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.scope(eid, "personal")
        db.run("INSERT INTO item_shares (user_id, course_id) VALUES (%s, 1)", (bid,))
