import re
from datetime import date, timedelta

import pytest

from app import arena
from test_app import group
from test_pistenplaene import venue

E = "/ergebnisse"
TODAY = date.today() - timedelta(days=1)          # der Testrechner läuft in UTC, die App in deutscher Zeit


def sheet(strokes):
    return {f"s_{nr}": s for nr, s in enumerate(strokes, 1)}


def play(b, strokes, vid=1, lanes=3, query="", status=200, **extra):
    """Eigene Runde erfassen."""
    return b.post(f"{E}/neu?venue_id={vid}&system=beton&lanes={lanes}{query}", status, **{"played_on": str(TODAY), "kind": "training", **extra, **sheet(strokes)})


@pytest.fixture
def bob(admin, make, sql):
    """Zweiter Spieler, der alles darf außer verwalten; liefert (Browser, ID)."""
    b, uid = make("bob")
    group(admin, sql, "Spieler", [uid], ergebnisse="Verwalten")
    return b, uid


def ranking(t):
    return re.findall(r'<td class="place">(.*?)</td><th[^>]*>.*?<b>(.*?)</b>', t)


def tournament(b, **extra):
    return b.post(E + "/turniere/neu", **{"name": "Pokal", "venue_id": "1", "system": "beton", "lanes": "3", "start_on": str(TODAY), "rounds": "2", **extra})


def test_round(admin, bob, sql):
    assert "Noch keine Anlage" in admin.get(E + "/") and "Noch keine Anlage" in admin.get(E + "/neu")
    venue(admin)
    t = admin.get(E + "/neu")
    assert "Noch keine Runde" in admin.get(E + "/") and "Godesberg, Bonn" in t and "Pistenplan" not in t and "Wer hat gespielt" not in t
    for bad in ("", "&venue_id=9&system=beton&lanes=3", "&venue_id=1&system=x&lanes=3", "&venue_id=1&system=beton&lanes=37", "&venue_id=1&system=beton&lanes=0"):
        assert 'class="note error"' in admin.get(E + "/neu?go=1" + bad), bad
    assert "Runde gespeichert" in play(admin, [1, 2, 3], note="<Wind>\r\nstark")
    play(bob[0], [2, 2, 1])
    rows = sql("SELECT * FROM rounds ORDER BY id")
    assert [(r["player_id"], r["strokes"], r["kind"], r["played_on"], r["note"]) for r in rows] == [(1, [1, 2, 3], "training", TODAY, "<Wind>\nstark"), (bob[1], [2, 2, 1], "training", TODAY, "")]
    t = admin.get(E + "/neu")                                                                 # beim nächsten Mal gleich am letzten Ort
    assert t.count('name="s_') == 3 and "Godesberg · Beton · 3 Bahnen" in t and "Andere Anlage" in t
    play(admin, [1, 1, 1])
    t = admin.get(E + "/1")
    assert "<h1>Ada Admin: 6</h1>" in t and "Platz 2 von 2, beste 3" in t and "<dt>Rekord</dt><dd>3</dd>" in t and "&lt;Wind&gt;" in t and "Ø 1,50" in t and "<b>Bob</b>" in t
    t = admin.post(E + "/1/bearbeiten", played_on=str(TODAY), kind="neu", tournament_name="Cup", **sheet([7, 7, 7]))
    assert "<h1>Ada Admin: 21</h1>" in t and "Turnier, Runde 1" in t and ">Cup</a>" in t and "Mitspieler" not in t
    t = admin.get(E + "/1/bearbeiten")
    assert t.count('required value="7"') == 3 and "data-draft" not in t
    assert "Runde von Ada Admin gelöscht" in admin.post(E + "/1/loeschen")
    for p in ("/1", "/1/bearbeiten", "/99999999999999999999"):
        admin.get(E + p, 404)


def test_only_own_rounds(admin, bob, sql):
    """Niemand trägt für andere ein oder ändert deren Runden; löschen darf sie außerdem ein Administrator."""
    venue(admin)
    b, uid = bob
    play(admin, [1, 2, 3])
    play(b, [2, 2, 2], query="&player=1", status=403)
    play(b, [2, 2, 2], player="1", player_id="1", **{"s_1_1": "1"})
    assert [r["player_id"] for r in sql("SELECT * FROM rounds ORDER BY id")] == [1, uid]
    t = b.get(E + "/1")
    assert "Runde bearbeiten" not in t and "Runde löschen" not in t and "Runde bearbeiten" in b.get(E + "/2")
    b.get(E + "/1/bearbeiten", 403)
    b.post(E + "/1/bearbeiten", 403, played_on=str(TODAY), kind="training", **sheet([7, 7, 7]))
    b.post(E + "/1/loeschen", 403)
    admin.post(E + "/2/bearbeiten", 403, played_on=str(TODAY), kind="training", **sheet([7, 7, 7]))
    assert [r["strokes"] for r in sql("SELECT * FROM rounds ORDER BY id")] == [[1, 2, 3], [2, 2, 2]]
    assert "gelöscht" in admin.post(E + "/2/loeschen")


def test_validation(admin, sql):
    venue(admin)
    good = [1, 2, 3]
    for bad in ([1, 2, ""], [1, 2, 0], [1, 2, 8], [1, 2, "x"], [1, 2, "1.5"], [1, 2, "²"]):
        t = play(admin, bad)
        assert "Bahn 3: Bitte 1 bis 7" in t and 'value="2"' in t, bad                       # Eingaben bleiben stehen
    for bad in ({"played_on": ""}, {"played_on": "2026-02-30"}, {"played_on": str(date.today() + timedelta(days=3))}, {"played_on": "1890-01-01"}, {"kind": "x"}, {"kind": "turnier"}, {"kind": "99"}, {"kind": "neu"}, {"kind": "neu", "tournament_name": " "}, {"kind": "neu", "tournament_name": "x" * 81}):
        assert 'class="note error"' in play(admin, good, **bad), bad
    assert sql("SELECT * FROM rounds") == []
    assert "Runde gespeichert" in play(admin, good)
    t = play(admin, [3, 2, 1])                                                                # gleiche Summe am selben Tag
    assert "schon eine Runde mit gleichem Ergebnis" in t and len(sql("SELECT * FROM rounds")) == 1
    play(admin, [3, 2, 1], again="1")
    play(admin, [3, 3, 3])
    play(admin, good, played_on=str(TODAY - timedelta(days=1)))
    assert len(sql("SELECT * FROM rounds")) == 4


def test_filter_and_stats(admin, bob):
    venue(admin)
    venue(admin, "Bodendorf")
    bob = bob[0]
    assert "Sobald Runden erfasst sind" in admin.get(E + "/statistik")
    play(admin, [1, 1, 4], played_on="2026-03-05")
    play(bob, [2, 2, 2], played_on="2026-03-05")
    play(admin, [3, 3, 3], kind="neu", tournament_name="Cup", played_on="2026-04-05")
    play(bob, [1, 2], vid=2, lanes=2, played_on="2026-04-06")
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


def test_tournament(admin, bob, make, sql):
    venue(admin)
    (b, bob), (e, eva) = bob, make("eva")
    group(admin, sql, "Noch eine", [eva], ergebnisse="Verwalten")
    assert "Noch kein Turnier" in admin.get(E + "/turniere/")
    for bad in ({"name": " "}, {"venue_id": "9"}, {"system": "x"}, {"lanes": "0"}, {"rounds": "0"}, {"rounds": "21"}, {"start_on": ""}, {"end_on": str(TODAY - timedelta(days=1))}):
        assert 'class="note error"' in tournament(admin, **bad), bad
    assert ranking(tournament(admin, player=[bob, eva])) == [("–", "Ada Admin")] and "0 von 2 Runden" in admin.get(E + "/turniere/")     # andere lassen sich nicht eintragen
    t = b.get(E + "/turniere/1")
    assert "Meine Runde 1 erfassen" in t and "Meine Runde 2 erfassen" not in t
    turn = "&tournament=1&round=%d"
    assert "Runde 1 erfassen" in admin.get(E + "/neu?tournament=1&round=1") and "Meine Runde 2 erfassen" in admin.get(E + "/turniere/1")
    for who, strokes in ((admin, [2, 2, 2]), (b, [1, 2, 3]), (e, [3, 3, 3])):
        assert "Als Runde 1 gespeichert" in play(who, strokes, query=turn % 1)
    t = admin.get(E + "/turniere/1")
    assert ranking(t) == [("1", "Bob"), ("2", "Ada Admin"), ("3", "Eva")] and "Runde 1 erfassen" not in t and "Runde 2 erfassen" in t      # gleich viele Schläge: mehr Asse
    assert "schon erfasst" in play(admin, [1, 1, 1], query=turn % 1) and len(sql("SELECT * FROM rounds")) == 3
    assert "Als Runde 2 gespeichert" in play(admin, [2, 3, 1], query=turn % 2)                      # gleiche Summe ist im Turnier normal
    t = admin.get(E + "/turniere/1")
    assert ranking(t)[:2] == [("1", "Ada Admin"), ("2", "Bob")] and '<td class="num">6</td><td class="num">6</td>' in t     # mehr gespielte Runden zuerst
    assert "erfassen" not in t and "Runde 2 erfassen" in b.get(E + "/turniere/1")
    assert "Führung: Ada Admin" in admin.get(E + "/turniere/")
    assert "findet das Turnier nicht statt" in play(b, [1, 1, 1], query=turn % 2, played_on=str(TODAY - timedelta(days=1)))
    for n in (0, 3, -1):
        admin.get(f"{E}/neu?tournament=1&round={n}", 404)
    venue(admin, "Bodendorf")
    form = {"name": "Pokal", "venue_id": "1", "system": "beton", "lanes": "3", "start_on": str(TODAY), "rounds": "2"}
    for bad in ({"venue_id": "2"}, {"system": "filz"}, {"lanes": "4"}, {"rounds": "1"}, {"start_on": str(TODAY - timedelta(days=9)), "end_on": str(TODAY - timedelta(days=8))}, {"start_on": str(TODAY + timedelta(days=9))}):
        assert 'class="note error"' in admin.post(E + "/turniere/1/bearbeiten", **{**form, **bad}), bad
    moved = TODAY - timedelta(days=5)
    assert "gespeichert" in admin.post(E + "/turniere/1/bearbeiten", **{**form, "name": "Cup", "start_on": str(moved)})
    assert len(ranking(admin.get(E + "/turniere/1"))) == 3                                     # Bearbeiten lässt die Spieler, wie sie sind
    assert {r["played_on"] for r in sql("SELECT played_on FROM rounds")} == {moved}
    assert "gelöscht" in admin.post(E + "/turniere/1/loeschen")
    assert [(r["kind"], r["tournament_id"]) for r in sql("SELECT * FROM rounds")] == [("turnier", None)] * 4


def test_tournament_round_needs_its_tournament(admin, bob, sql):
    """Turnierrunden gibt es nur mit Turnier: ein vorhandenes dieser Anlage oder ein neues, die Runde zählt weiter."""
    venue(admin)
    b, uid = bob
    t = play(admin, [1, 2, 3], kind="neu", tournament_name="Clubabend")
    assert "Als Runde 1 gespeichert" in t and "<h1>Clubabend</h1>" in t
    assert "Als Runde 1 gespeichert" in play(b, [1, 1, 3], kind="neu", tournament_name="clubabend")     # gleicher Name am gleichen Tag: dasselbe Turnier
    assert f'<option value="1">Turnier: Clubabend, {TODAY:%d.%m.%Y}</option>' in b.get(E + "/neu")
    assert "Als Runde 2 gespeichert" in play(b, [3, 1, 1], kind="1")
    assert "Meine Runde 2 erfassen" in admin.get(E + "/turniere/1")
    assert "findet das Turnier nicht statt" in play(admin, [1, 1, 1], kind="1", played_on=str(TODAY - timedelta(days=1)))
    assert "Turnier: Clubabend" not in admin.get(E + "/neu?venue_id=1&system=filz&lanes=3") and 'class="note error"' in play(admin, [1, 1], lanes=2, kind="1")
    assert [(r["player_id"], r["kind"], r["tournament_id"], r["tournament_round"]) for r in sql("SELECT * FROM rounds ORDER BY id")] == [(1, "turnier", 1, 1), (uid, "turnier", 1, 1), (uid, "turnier", 1, 2)]
    assert [t["rounds"] for t in sql("SELECT * FROM tournaments")] == [2]
    play(admin, [2, 2, 3])                                                                    # Training nachträglich zuordnen
    admin.post(E + "/4/bearbeiten", played_on=str(TODAY), kind="1", **sheet([2, 2, 3]))
    assert sql("SELECT * FROM rounds WHERE id = 4")[0]["tournament_round"] == 2
    admin.post(E + "/turniere/1/loeschen")                                                    # danach fragt das Bearbeiten wieder nach dem Turnier
    assert '<option value="" selected>Bitte wählen' in admin.get(E + "/4/bearbeiten")
    assert "Training oder das Turnier" in admin.post(E + "/4/bearbeiten", played_on=str(TODAY), kind="", **sheet([2, 2, 3]))


def test_only_same_lane_count_compares(admin):
    venue(admin)
    play(admin, [2, 2, 2])
    t = play(admin, [2, 2], lanes=2)
    assert "Platz 1 von 1, beste 4" in t and "Godesberg · Beton · 2 Bahnen" in t
    t = admin.get(E + "/statistik")
    assert "· 3 Bahnen</b>" in t and "· 2 Bahnen</b>" in t                                     # eigene Rekorde
    assert ">Bahn 3</th>" in admin.get(E + "/statistik?venue=1&system=beton")


def test_results_are_kept(admin, bob):
    """Anlagen und Konten mit Ergebnissen bleiben."""
    venue(admin)
    b, bob = bob
    for add, remove in ((lambda: play(b, [1, 2, 3]), "/1/loeschen"), (lambda: tournament(b), "/turniere/1/loeschen")):
        add()
        assert "Lösche sie zuerst" in admin.post("/anlagen/1/loeschen") and "sperre das Konto" in admin.post(f"/verwaltung/benutzer/{bob}/loeschen")
        admin.post(E + remove)
    assert "gelöscht" in admin.post("/anlagen/1/loeschen") and "gelöscht" in admin.post(f"/verwaltung/benutzer/{bob}/loeschen")


def test_rights(admin, make, sql):
    venue(admin)
    b, bob = make("bob")
    play(admin, [1, 2, 3])
    tournament(admin)
    b.get(E + "/", 403)
    group(admin, sql, "Leser", [bob], ergebnisse="Lesen")
    for p in ("/", "/1", "/statistik", "/turniere/", "/turniere/1"):
        t = b.get(E + p)
        assert "erfassen" not in t and "earbeiten" not in t and "löschen" not in t and "/anlagen/" not in t, p
    play(b, [1, 1, 1], status=403)
    b.get(E + "/link", 403)
    for p in ("/1/bearbeiten", "/1/loeschen", "/turniere/neu", "/turniere/1/bearbeiten", "/turniere/1/loeschen"):
        b.post(E + p, 403)
    assert "Ergebnisse</a>" not in b.get("/")
    group(admin, sql, "Schreiber", [bob], ergebnisse="Bearbeiten")
    assert "Runde gespeichert" in play(b, [2, 2, 1])
    b.post(E + "/2/loeschen", 403)


# --- Ergebnisseite des Verbands: nachgebaut nach echten Seiten, Namen erfunden -----------------------

BA = "https://ba.minigolfsport.de/turnier1/"


def page(*parts, name="9. Adventsturnier", player="Ada Admin", days="12.12.2026;13.12.2026"):
    """parts: (Kennung, Anlage, [Schläge je Runde])."""
    lines = [f"1;{name};{days};{player}"]
    for code, place, rounds in parts:
        lines += [f"{code};{place}", *(f"{nr};{lane};{''.join(map(str, strokes))}" for nr, (lane, strokes) in enumerate(zip(("Pyramiden", "St&auml;be", "V - Hindernis"), zip(*rounds)), 1))]
    return '<HTML><script>var csv="' + "\\n".join(lines) + '\\n"</script><BODY>'


@pytest.fixture
def site(monkeypatch):
    """Ergebnisseiten statt des Netzes: {Adresse: Inhalt}."""
    pages = {}

    def fetch(url):
        if url not in pages:
            raise arena.Invalid("nicht erreichbar")
        return pages[url]
    monkeypatch.setattr(arena, "fetch", fetch)
    return pages


def post(b, url=BA + "116.htm", **data):
    return b.post(E + "/link", url=url, **data)


def test_link_saves_at_once(admin, sql, site):
    venue(admin, "Helle")
    site[BA + "116.htm"] = page(("E", "Halver Helle Miniaturgolf", [[1, 2, 1], [1, 1, 1], [2, 0, 0]]))
    t = post(admin, "http://www.ba.minigolfsport.de/turnier1/116.htm?x=1#top")
    assert "mit 2 neuen Runden übernommen. Noch nicht vollständig: Runde 3." in t and "<h1>9. Adventsturnier</h1>" in t and "12.12.2026 bis 13.12.2026 · Helle" in t and BA + "result.htm" in t
    rows = sql("SELECT r.*, t.rounds FROM rounds r JOIN tournaments t ON t.id = r.tournament_id ORDER BY r.id")
    assert [(r["player_id"], r["strokes"], r["kind"], r["system"], str(r["played_on"]), r["tournament_round"], r["rounds"]) for r in rows] \
        == [(1, [1, 2, 1], "turnier", "miniaturgolf", "2026-12-12", 1, 2), (1, [1, 1, 1], "turnier", "miniaturgolf", "2026-12-12", 2, 2)]
    assert "sind schon erfasst" in post(admin)
    site[BA + "116.htm"] = page(("E", "Halver Helle Miniaturgolf", [[1, 2, 1], [1, 1, 1], [2, 1, 1]]))           # Runde 3 ist fertig
    assert "mit 1 neuer Runde" in post(admin)
    assert len(sql("SELECT * FROM rounds")) == 3 and [(t["rounds"], t["source"]) for t in sql("SELECT * FROM tournaments")] == [(3, "ba.minigolfsport.de/turnier1")]


def test_link_joins_the_same_tournament(admin, bob, sql, site):
    venue(admin, "Helle")
    site[BA + "116.htm"] = page(("E", "Halver Helle Miniaturgolf", [[1, 2, 1]]))
    site[BA + "117.htm"] = page(("E", "Halver Helle Miniaturgolf", [[1, 1, 1]]), player="Bob")
    site[BA + "result.htm"] = "<table><TR><TD class='namn'><a href=116.htm>Ada Admin</a></TD></TR><TR><TD><a href='117.htm'><img src=x> Bob</a></TD></TR></table>"
    post(admin, BA + "result.htm#t0")                                                         # im Gesamtergebnis findet es mich selbst
    t = post(bob[0], BA)
    assert ranking(t) == [("1", "Bob"), ("2", "Ada Admin")] and len(sql("SELECT * FROM tournaments")) == 1


def test_link_asks_for_what_is_missing(admin, sql, site):
    venue(admin, "Waldpark")
    site[BA + "116.htm"] = page(("M", "Winterberg Adventure", [[1, 2, 1]]), player="Anna Adler")
    site[BA + "result.htm"] = "<a href=116.htm>Anna Adler</a><a href=117.htm>Ada Anders</a>"
    t = post(admin, BA + "result.htm")
    assert "Wer bist du?" in t and f'value="{BA}117.htm" selected' in t
    t = post(admin)
    assert "Das ist mein Ergebnis" in t and "auf der Ergebnisseite steht „Anna Adler“" in t and "Runde 1: 4" in t and "Neu anlegen: Winterberg Adventure" in t and 'name="system_0"' in t
    for data in ({}, {"mine": "1"}, {"mine": "1", "venue_0": "1"}, {"venue_0": "1", "system_0": "andere"}, {"mine": "1", "venue_0": "99", "system_0": "andere"}):
        assert "offenen Fragen" in post(admin, confirm="1", **data), data
    assert not sql("SELECT * FROM rounds") and not sql("SELECT * FROM tournaments")
    assert "1 neuer Runde" in post(admin, confirm="1", mine="1", venue_0="1", system_0="andere")
    site[BA.replace("turnier1", "turnier2") + "5.htm"] = page(("E", "Winterberg Adventure", [[2, 2, 2]]), name="Anderes")     # dieselbe Bezeichnung: Anlage ist gemerkt
    assert "1 neuer Runde" in post(admin, BA.replace("turnier1", "turnier2") + "5.htm")
    assert {t["venue_id"] for t in sql("SELECT * FROM tournaments")} == {1}


def test_link_combined_tournament(admin, sql, site):
    """Beton und Miniaturgolf in einem Turnier: je Art ein Turnier, die neue Anlage nur einmal."""
    site[BA + "116.htm"] = page(("C", "Vizela Parque Concrete", [[1, 2, 1], [3, 3, 3]]), ("E", "Vizela Parque Miniaturegolf", [[1, 1, 1]]), name="Kombi " * 20)
    assert "3 neuen Runden" in post(admin, confirm="1", venue_0="neu", venue_1="neu")
    assert [v["name"] for v in sql("SELECT name FROM venues")] == ["Vizela Parque"]
    rows = sql("SELECT name, system, rounds FROM tournaments ORDER BY id")
    assert [(t["system"], t["rounds"]) for t in rows] == [("beton", 2), ("miniaturgolf", 1)] and rows[0]["name"].endswith(", Beton") and len(rows[1]["name"]) <= 80


def test_link_adopts_what_is_there(admin, sql, site):
    """Von Hand angelegtes Turnier und einzeln eingetragene Runde werden nicht verdoppelt."""
    venue(admin, "Helle")
    tournament(admin, name="9. adventsturnier", system="miniaturgolf", start_on="2026-12-12", rounds="1")
    admin.post(f"{E}/neu?venue_id=1&system=miniaturgolf&lanes=3", played_on="2026-12-12", kind="training", **sheet([1, 2, 1]))
    site[BA + "116.htm"] = page(("E", "Halver Helle Miniaturgolf", [[1, 2, 1], [1, 1, 1]]))
    assert "2 neuen Runden" in post(admin)
    assert [(r["tournament_id"], r["tournament_round"], r["kind"]) for r in sql("SELECT * FROM rounds ORDER BY id")] == [(1, 1, "turnier"), (1, 2, "turnier")]
    site[BA + "118.htm"] = page(("E", "Halver Helle Miniaturgolf", [[1, 2]]))
    assert "gibt es hier schon mit 3 Bahnen" in post(admin, BA + "118.htm")


def test_link_errors(admin, site, sql):
    venue(admin)
    for bad in ("", "quatsch", "https://example.org/turnier1/116.htm", "http://127.0.0.1/turnier1/116.htm", "https://ba.minigolfsport.de@127.0.0.1/turnier1/116.htm", "https://ba.minigolfsport.de/../116.htm", "file:///etc/passwd",
                "https://ba.minigolfsport.de:22/turnier1/116.htm"):
        assert "kein Link zu einem Turnierergebnis" in post(admin, bad), bad
    assert "nicht erreichbar" in post(admin)
    site[BA + "result.htm"] = "<html>"
    assert "noch keine Spieler" in post(admin, BA)
    for text, error in (("<html>alt", "keine lesbaren Schläge"), ('var csv="Unsinn"', "anders aufgebaut"), ('var csv="1;T;x;y;Ada Admin"', "anders aufgebaut"), ('var csv="1;T;01.01.2026;;Ada Admin\\n1;Bahn 1;12"', "anders aufgebaut"),
                        (page(("E", "Halle", [[1, 0, 0]])), "noch keine vollständig gespielte"), (page(("E", "Halle", [[1, 1, 9]])), "noch keine vollständig gespielte")):
        site[BA + "116.htm"] = text
        assert error in post(admin), error
    site[BA + "116.htm"] = page(("E", "Godesberg Miniaturgolf", [[1, 1, 1]] * 21))
    assert "zu groß" in post(admin)
    site[BA + "116.htm"] = page(("E", "Godesberg Miniaturgolf", [[1, 1, 1]]), name="<script>alert(1)</script>", player="<b>Eva</b>")
    t = post(admin)
    assert "<script>alert" not in t and "<b>Eva" not in t and not sql("SELECT * FROM tournaments")
