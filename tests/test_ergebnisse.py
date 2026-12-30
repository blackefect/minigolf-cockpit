import re
from datetime import date, timedelta

from test_app import group
from test_pistenplaene import venue

E = "/ergebnisse"
TODAY = date.today() - timedelta(days=1)          # der Testrechner läuft in UTC, die App in deutscher Zeit


def sheet(pid, strokes):
    return {f"s_{pid}_{nr}": s for nr, s in enumerate(strokes, 1)}


def play(b, *scores, vid=1, lanes=3, query="", status=200, **extra):
    """Runde erfassen; scores: (Spieler, Schläge)."""
    q = "&".join([f"venue_id={vid}&system=beton&lanes={lanes}", *(f"player={p}" for p, _ in scores)]) + query
    data = {"played_on": str(TODAY), "kind": "training", **extra}
    for p, strokes in scores:
        data.update(sheet(p, strokes))
    return b.post(f"{E}/neu?{q}", status, **data)


def ranking(t):
    return re.findall(r'<td class="place">(.*?)</td><th[^>]*>.*?<b>(.*?)</b>', t)


def tournament(b, *members, **extra):
    return b.post(E + "/turniere/neu", **{"name": "Pokal", "venue_id": "1", "system": "beton", "lanes": "3", "start_on": str(TODAY), "rounds": "2", "player": list(members), **extra})


def test_round(admin, make, sql):
    assert "Noch keine Anlage" in admin.get(E + "/") and "Noch keine Anlage" in admin.get(E + "/neu")
    venue(admin)
    _, bob = make("bob")
    t = admin.get(E + "/neu")
    assert "Noch keine Runde" in admin.get(E + "/") and "Godesberg, Bonn" in t and "Pistenplan" not in t and f'value="{bob}"' in t
    assert "Bitte wähle mindestens einen Spieler" in admin.get(E + "/neu?venue_id=1&system=beton&lanes=3&go=1")
    for bad in ("", "&venue_id=9&system=beton&lanes=3", "&venue_id=1&system=x&lanes=3", "&venue_id=1&system=beton&lanes=37", "&venue_id=1&system=beton&lanes=0"):
        assert 'class="note error"' in admin.get(E + "/neu?player=1&go=1" + bad), bad
    assert "2 Runden gespeichert" in play(admin, (1, [1, 2, 3]), (bob, [2, 2, 1]), note="<Wind>\r\nstark")
    rows = sql("SELECT * FROM rounds ORDER BY id")
    assert [(r["player_id"], r["strokes"], r["kind"], r["played_on"], r["note"]) for r in rows] == [(1, [1, 2, 3], "training", TODAY, "<Wind>\nstark"), (bob, [2, 2, 1], "training", TODAY, "<Wind>\nstark")]
    play(admin, (1, [1, 1, 1]))
    t = admin.get(E + "/1")
    assert "<h1>Ada Admin: 6</h1>" in t and "Platz 2 von 2, beste 3" in t and "<dt>Rekord</dt><dd>3</dd>" in t and "&lt;Wind&gt;" in t and "Ø 1,50" in t and "<b>Bob</b>" in t
    t = admin.post(E + "/1/bearbeiten", played_on=str(TODAY), kind="turnier", **sheet(1, [7, 7, 7]))
    assert "<h1>Ada Admin: 21</h1>" in t and "Turnier" in t and "Mitspieler" not in t
    t = admin.get(E + "/1/bearbeiten")
    assert t.count('value="7"') == 3 and "data-draft" not in t
    assert "Runde von Ada Admin gelöscht" in admin.post(E + "/1/loeschen")
    for p in ("/1", "/1/bearbeiten", "/99999999999999999999"):
        admin.get(E + p, 404)


def test_validation(admin, sql):
    venue(admin)
    good = [1, 2, 3]
    for bad in ([1, 2, ""], [1, 2, 0], [1, 2, 8], [1, 2, "x"], [1, 2, "1.5"], [1, 2, "²"]):
        t = play(admin, (1, bad))
        assert "Bahn 3: Bitte 1 bis 7" in t and 'value="2"' in t, bad                       # Eingaben bleiben stehen
    for bad in ({"played_on": ""}, {"played_on": "2026-02-30"}, {"played_on": str(date.today() + timedelta(days=3))}, {"played_on": "1890-01-01"}, {"kind": "x"}):
        assert 'class="note error"' in play(admin, (1, good), **bad), bad
    assert sql("SELECT * FROM rounds") == []
    assert "Bitte wähle mindestens einen Spieler" in play(admin, (77, good), query="&go=1")
    t = play(admin, (1, good))
    assert "Runde gespeichert" in t
    t = play(admin, (1, [3, 2, 1]))                                                           # gleiche Summe am selben Tag
    assert "gibt es schon eine Runde mit gleichem Ergebnis" in t and len(sql("SELECT * FROM rounds")) == 1
    play(admin, (1, [3, 2, 1]), again="1")
    play(admin, (1, [3, 3, 3]))
    play(admin, (1, good), played_on=str(TODAY - timedelta(days=1)))
    assert len(sql("SELECT * FROM rounds")) == 4


def test_filter_and_stats(admin, make):
    venue(admin)
    venue(admin, "Bodendorf")
    _, bob = make("bob")
    assert "Sobald Runden erfasst sind" in admin.get(E + "/statistik")
    play(admin, (1, [1, 1, 4]), (bob, [2, 2, 2]), played_on="2026-03-05")
    play(admin, (1, [3, 3, 3]), kind="turnier", played_on="2026-04-05")
    play(admin, (bob, [1, 2]), vid=2, lanes=2, played_on="2026-04-06")
    for query, n in (("", "4 Runden"), ("player=1", "2 Runden"), ("venue=2", "1 Runde<"), ("system=beton", "4 Runden"), ("system=filz", "0 Runden"), ("kind=turnier", "1 Runde<"), ("from=2026-04-01", "2 Runden"), ("to=2026-03-31&player=1", "1 Runde<"),
                     ("player=x&kind=x", "4 Runden"), ("from=quatsch", "4 Runden"), ("player=99999999999999999999", "0 Runden")):
        assert f'<p class="muted">{n}' in admin.get(f"{E}/?{query}"), query
    t = admin.get(E + "/statistik")
    assert 'total">2,50<' in t and 'total">1,80<' in t                              # Ada 15/6, Bob 9/5
    assert t.index("<b>Bob</b>") < t.index("<b>Ada Admin</b>")                                # besserer Schnitt zuerst
    assert "<td>Ada Admin, Bob</td><td>05.03.2026</td>" in t and t.index("April 2026") < t.index("März 2026") and "3 (27 %)" in t      # Rekord geteilt, 3 Asse auf 11 Bahnen
    assert ">Bahn 1</th>" not in t
    t = admin.get(E + "/statistik?venue=1&system=beton")
    assert '>Bahn 3</th><td class="num">4</td><td class="num">0 (0 %)</td><td class="num total">3,00<' in t and "<b>Bodendorf · Beton · 2 Bahnen</b>" not in t
    assert "Keine Runde passt" in admin.get(E + "/statistik?from=2030-01-01")


def test_tournament(admin, make, sql):
    venue(admin)
    (_, bob), (_, eva) = make("bob"), make("eva")
    assert "Noch kein Turnier" in admin.get(E + "/turniere/")
    for bad in ({"name": " "}, {"venue_id": "9"}, {"system": "x"}, {"lanes": "0"}, {"rounds": "0"}, {"rounds": "11"}, {"player": []}, {"player": ["99"]}, {"start_on": ""}, {"end_on": str(TODAY - timedelta(days=1))}):
        assert 'class="note error"' in tournament(admin, 1, bob, **bad), bad
    assert "0 von 6 Runden" not in tournament(admin, 1, bob, eva) and "0 von 6 Runden" in admin.get(E + "/turniere/")
    turn = "&tournament=1&round=%d"
    t = admin.get(E + "/neu?tournament=1&round=1")
    assert t.count("checked") == 3 and "Runde 1 erfassen" in t
    assert "3 Runden gespeichert" in play(admin, (1, [2, 2, 2]), (bob, [1, 2, 3]), (eva, [3, 3, 3]), query=turn % 1)
    t = admin.get(E + "/turniere/1")
    assert ranking(t) == [("1", "Bob"), ("2", "Ada Admin"), ("3", "Eva")] and "Runde 1 erfassen" not in t and "Runde 2 erfassen" in t      # gleich viele Schläge: mehr Asse
    assert "schon erfasst" in play(admin, (1, [1, 1, 1]), query=turn % 1) and len(sql("SELECT * FROM rounds")) == 3
    assert "Runde gespeichert" in play(admin, (1, [2, 3, 1]), query=turn % 2)                 # gleiche Summe ist im Turnier normal
    t = admin.get(E + "/turniere/1")
    assert ranking(t)[:2] == [("1", "Ada Admin"), ("2", "Bob")] and '<td class="num">6</td><td class="num">6</td>' in t     # mehr gespielte Runden zuerst
    assert "Führung: Ada Admin" in admin.get(E + "/turniere/")
    assert "findet das Turnier nicht statt" in play(admin, (bob, [1, 1, 1]), query=turn % 2, played_on=str(TODAY - timedelta(days=1)))
    for n in (0, 3, -1):
        admin.get(f"{E}/neu?tournament=1&round={n}", 404)
    venue(admin, "Bodendorf")
    form = {"name": "Pokal", "venue_id": "1", "system": "beton", "lanes": "3", "start_on": str(TODAY), "rounds": "2", "player": [1, bob, eva]}
    for bad in ({"venue_id": "2"}, {"system": "filz"}, {"lanes": "4"}, {"rounds": "1"}, {"player": [1, bob]}, {"start_on": str(TODAY - timedelta(days=9)), "end_on": str(TODAY - timedelta(days=8))}, {"start_on": str(TODAY + timedelta(days=9))}):
        assert 'class="note error"' in admin.post(E + "/turniere/1/bearbeiten", **{**form, **bad}), bad
    moved = TODAY - timedelta(days=5)
    assert "gespeichert" in admin.post(E + "/turniere/1/bearbeiten", **{**form, "name": "Cup", "start_on": str(moved)})
    assert {r["played_on"] for r in sql("SELECT played_on FROM rounds")} == {moved}
    assert "gelöscht" in admin.post(E + "/turniere/1/loeschen")
    assert [(r["kind"], r["tournament_id"]) for r in sql("SELECT * FROM rounds")] == [("turnier", None)] * 4


def test_only_same_lane_count_compares(admin):
    venue(admin)
    play(admin, (1, [2, 2, 2]))
    t = play(admin, (1, [2, 2]), lanes=2)
    assert "Platz 1 von 1, beste 4" in t and "Godesberg · Beton · 2 Bahnen" in t
    t = admin.get(E + "/statistik")
    assert "· 3 Bahnen</b>" in t and "· 2 Bahnen</b>" in t                                     # eigene Rekorde
    assert ">Bahn 3</th>" in admin.get(E + "/statistik?venue=1&system=beton")


def test_results_are_kept(admin, make):
    """Anlagen und Konten mit Ergebnissen bleiben."""
    venue(admin)
    _, bob = make("bob")
    for add, remove in ((lambda: play(admin, (bob, [1, 2, 3])), "/1/loeschen"), (lambda: tournament(admin, bob), "/turniere/1/loeschen")):
        add()
        assert "Lösche sie zuerst" in admin.post("/anlagen/1/loeschen") and "sperre das Konto" in admin.post(f"/verwaltung/benutzer/{bob}/loeschen")
        admin.post(E + remove)
    assert "gelöscht" in admin.post("/anlagen/1/loeschen") and "gelöscht" in admin.post(f"/verwaltung/benutzer/{bob}/loeschen")


def test_rights(admin, make, sql):
    venue(admin)
    b, bob = make("bob")
    play(admin, (1, [1, 2, 3]))
    tournament(admin, 1)
    b.get(E + "/", 403)
    group(admin, sql, "Leser", [bob], ergebnisse="Lesen")
    for p in ("/", "/1", "/statistik", "/turniere/", "/turniere/1"):
        t = b.get(E + p)
        assert "erfassen" not in t and "earbeiten" not in t and "löschen" not in t and "/anlagen/" not in t, p
    play(b, (bob, [1, 1, 1]), status=403)
    for p in ("/1/bearbeiten", "/1/loeschen", "/turniere/neu", "/turniere/1/bearbeiten", "/turniere/1/loeschen"):
        b.post(E + p, 403)
    assert "Ergebnisse</a>" not in b.get("/")
    group(admin, sql, "Schreiber", [bob], ergebnisse="Bearbeiten")
    assert "Runde gespeichert" in play(b, (1, [2, 2, 1]))
    b.post(E + "/1/loeschen", 403)
