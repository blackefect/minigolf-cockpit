"""Pistenpläne aus CSV und Text."""
import io

import pytest

from app.accounts import Invalid
from app.pistenplaene import plan, schreiben
from conftest import ORIGIN
from test_app import group
from test_pistenplaene import P, course
from test_tenants import In, team  # noqa: F401


def read(raw):
    return schreiben.read(raw, 36)


def lanes(raw):
    return read(raw)["lanes"]


def send(b, text="", file=None, status=200, **extra):
    r = b.c.post(P + "/import/text", data={"venue": "1", "system": "beton", "text": text, **({"file": (io.BytesIO(file), "plan.csv")} if file else {}), **extra}, headers=ORIGIN, follow_redirects=True)
    assert r.status_code == status, r.text[:2000]
    return r.text


def test_table():
    t = ("Bahn;Bahnname;Hinweise;Lauf;Bälle;Balltemperatur;Farbe;Schläger;Beschreibung\r\n1;Pyramiden;feucht;Links;\"A; B\";22 °C;Rot;hart;\"Erste\nZweite\"\r\n"
         ";;;Rechts;C;;Türkis;;\r\nBahn 3;;feucht;;;;;;\r\n3;;feucht;;D;;;;\r\n")
    for raw in (t, "\ufeff".encode() + t.encode(), t.encode("cp1252"), "sep=;\r\n".encode() + t.encode()):
        found = lanes(raw)
        assert found == {1: {"name": "Pyramiden", "notes": "feucht", "runs": [
            {"mehr": [{"k": "Schläger", "v": "hart"}], "name": "Links", "baelle": "A; B", "temperatur": "22 °C", "farbe": "#D8000F", "text": "Erste\nZweite"},
            {"mehr": [{"k": "Farbe", "v": "Türkis"}], "name": "Rechts", "baelle": "C"}]}, 3: {"name": "", "notes": "feucht", "runs": [{"mehr": [], "baelle": "D"}]}}
    assert lanes("Ball\tBahn Nr.\nX\t7")[7]["runs"][0]["baelle"] == "X" and lanes("Nr,Ball\n2,\"1,5\"")[2]["runs"][0]["baelle"] == "1,5"       # aus Excel eingefügt
    for bad, error in (("Bahn;Ball\n;A", "Zeile 2: In der Spalte „Bahn“ fehlt"), ("Bahn;Ball\nx;A", "fehlt die Nummer"), ("Bahn;Ball\n37;A", "Bahn 37 gibt es nicht"), ("Bahn;Ball\n0;A", "Bahn 0 gibt es nicht"),
                       ("Bahn;Ball\n1;A;B", "Zeile 2: Mehr Werte"), ("Bahn;Ball\n", "keine Bahn zu erkennen"), (b"PK\0\0", "keine Excel")):
        with pytest.raises(Invalid, match=error):
            read(bad)
    assert lanes("Bahn\tBälle, Temperatur\n1\tA")[1]["runs"] == [{"mehr": [{"k": "Bälle, Temperatur", "v": "A"}]}]      # Komma in der Überschrift
    with pytest.raises(Invalid, match="Spalte „Bahn“ nicht zu erkennen"):
        read("Bahn\tHinweise (a, b, c)\n1\tx")
    assert lanes('Bahn;Hinweis;Ball\n1;"a\nb";A\n1;"a\nb";B\n1;b;C')[1]["notes"] == "a\nb"                         # mehrzeilig und wiederholt
    for code in ("utf-16", "utf-8-sig"):
        assert lanes("Bahn\tBall\n1\tÄ".encode(code))[1]["runs"][0]["baelle"] == "Ä"                              # „Unicode-Text“ aus Excel


def test_text():
    found = read("""Plan vom Sommer
Alles trocken gespielt

**Bahn 1: Pyramiden**
Lauf: Links
- Ball: Turnierball 20
Temperatur: 22 °C
Über die linke Bande
ins Loch.
Schläger: hart
Lauf 2
Bälle:
A
B

Nur bei Regen
Hinweis: Morgens feucht

Loch 2 – Gerade mittig, siehe https://example.org
Bahn Nr. 4
Bahn 5: Ball: C
## Bahn 6
Farbe: blau
Achtung:
langsam""")
    assert found["notes"] == "Plan vom Sommer\nAlles trocken gespielt"
    assert found["lanes"] == {
        1: {"name": "Pyramiden", "notes": "Morgens feucht", "runs": [{"mehr": [{"k": "Schläger", "v": "hart"}], "name": "Links", "baelle": "Turnierball 20", "temperatur": "22 °C", "text": "Über die linke Bande\nins Loch."},
                                                                    {"mehr": [], "name": "Lauf 2", "baelle": "A\nB", "text": "Nur bei Regen"}]},
        2: {"name": "", "notes": "", "runs": [{"mehr": [], "text": "Gerade mittig, siehe https://example.org"}]}, 4: {"name": "", "notes": "", "runs": []},
        5: {"name": "", "notes": "", "runs": [{"mehr": [], "baelle": "C"}]}, 6: {"name": "", "notes": "", "runs": [{"mehr": [], "farbe": "#007FD0", "text": "Achtung:\nlangsam"}]}}
    found = lanes("1. Pyramiden\nBall: A\n2) Gerade\nerst:\n1. links\n2. rechts\n3\nBall: 3D\n")                       # nur Nummern; eine Aufzählung in Bahn 2 bleibt dort
    assert list(found) == [1, 2, 3] and found[1]["name"] == "Pyramiden" and found[2]["runs"][0]["text"] == "erst:\n1. links\n2. rechts" and found[3]["runs"][0]["baelle"] == "3D"
    assert lanes("Bahn 1\nBahnname:\nPyramide\nÜber die Bande\nins Loch.")[1] == {"name": "Pyramide", "notes": "", "runs": [{"mehr": [], "text": "Über die Bande\nins Loch."}]}
    long = "x" * 70
    assert lanes(f"Bahn 1: {long}\nBall: A")[1] == {"name": "", "notes": "", "runs": [{"mehr": [], "baelle": "A", "text": long}]}
    assert lanes("Bahn 1 - 3D Ball")[1]["runs"][0]["text"] == "3D Ball" and lanes("Bahn 1\nBall: A\nBahn 1\nBall: B")[1]["runs"] == [{"mehr": [], "baelle": "A"}, {"mehr": [], "baelle": "B"}]
    assert lanes("Bahn 1: a" + " " * 400_000 + "b")[1]["runs"]                                   # bleibt schnell
    for bad, error in (("Bahn 1" + "\n" * 5001, "mehr als 5000"), ("Hallo Welt", "keine Bahn"), (" ", "keine Bahn"), ("Bahn 99", "höchstens 36"), ("Bahn 1 bis 3: links", "mehrere Bahnen"), ("Bahn 1-3", "mehrere Bahnen")):
        with pytest.raises(Invalid, match=error):
            read(bad)


def test_every_template_column_is_known():
    assert all(schreiben.key(c) for c in schreiben.COLUMNS)


def test_import(admin, make, sql):
    assert "Noch keine Anlage" in admin.get(P + "/import/text")
    course(admin)
    t = send(admin, "Notiz\nBahn 1: <b>Tor\nBall: A\nLauf 2\nBall: B\nBahn 20: nur das", name="Aus Text", system="filz")
    assert "2 Bahnen, 3 Läufe" in t and "Aus Text" in t and "Notiz" in t
    cid = sql("SELECT max(id) AS id FROM courses")[0]["id"]
    assert len(sql("SELECT * FROM lanes WHERE course_id = %s", cid)) == 20 and sql("SELECT system FROM courses WHERE id = %s", cid)[0]["system"] == "filz"
    runs = sql("SELECT runs FROM lanes WHERE course_id = %s AND nr = 1", cid)[0]["runs"]
    assert [r["name"] for r in runs] == ["Lauf 1", "Lauf 2"] and runs[0]["farbe"] != runs[1]["farbe"] and runs[0]["p"][0][:2] == plan.SHAPE["tee"]
    assert "&lt;b&gt;Tor" in admin.get(f"{P}/{cid}/bahn/1") and "importiert" in admin.get(f"{P}/{cid}/bahn/1/fassungen") and admin.c.get(f"{P}/{cid}/pdf").status_code == 200
    admin.get(f"{P}/{cid}/bahn/1/bearbeiten")
    assert "1 Bahn, 1 Lauf." in send(admin, file="Bahn;Ball\n2;Ä".encode("cp1252"))
    b = sql("SELECT art, runs FROM lanes WHERE course_id = (SELECT max(id) FROM courses) AND nr = 2")[0]
    assert b["art"] == "beton/02" and b["runs"][0]["baelle"] == "Ä"
    r = admin.c.get(P + "/import/vorlage.csv")
    assert r.data.startswith(b"\xef\xbb\xbfBahn;") and "keine Bahn" in send(admin, file=r.data)
    before = sql("SELECT count(*) AS n FROM courses")
    for data, error in (({"text": "Bahn 1"}, None), ({}, "wähle eine Datei"), ({"text": "Bahn 1", "file": b"Bahn 1"}, "entweder"), ({"text": "Bahn 1", "venue": "99"}, "wähle die Anlage"), ({"text": "Bahn 1", "system": "x"}, "Art der Anlage"),
                        ({"text": "Bahn 1\nLauf: a\nBall: " + "x" * 4001}, "Bahn 1, Lauf 1"), ({"text": "Bahn 1\n" + "Lauf: a\n" * 31}, "mehr als 30"), ({"text": "Bahn 1\nHinweis: " + "x" * 4001}, "Hinweis ist zu lang"), ({"text": "x" * 4001 + "\nBahn 1"}, "Vor der ersten Bahn")):
        t = send(admin, **data)
        assert error is None or error in t and "<h1>Pistenplan importieren" in t, data
    assert sql("SELECT count(*) AS n FROM courses")[0]["n"] == before[0]["n"] + 1
    assert "Bahn 1\nBall" in send(admin, "Bahn 1\nBall: a", venue="99")                          # der Text bleibt stehen
    b, uid = make("bob")
    group(admin, sql, "Leser", [uid], pistenplaene="Lesen")
    b.get(P + "/import/text", 403)
    b.get(P + "/import/vorlage.csv", 403)
    send(b, "Bahn 1", status=403)


def test_import_stays_in_its_tenant(admin, team, sql):
    b, bid, e, eid, k, kid = team
    course(admin)
    with pytest.raises(AssertionError, match="403"):
        send(b, "Bahn 1")
    one = In(b, 1)
    assert "Noch keine Anlage" in one.get(P + "/import/text")
    one.post(P + "/import/text", venue="1", system="beton", text="Bahn 1")                       # die Anlage gehört nicht hierher
    assert len(sql("SELECT * FROM courses")) == 1
    vid = sql("INSERT INTO venues (name, tenant_id, owner_id) VALUES ('Team', 1, %s) RETURNING id", bid)[0]["id"]
    assert "importiert" in one.post(P + "/import/text", venue=str(vid), system="beton", text="Bahn 1: links")
    assert sql("SELECT tenant_id FROM courses ORDER BY id DESC LIMIT 1") == [{"tenant_id": 1}] and "angelegt" in e.get("/inbox/aenderungen")
