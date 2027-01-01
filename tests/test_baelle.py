import io
from datetime import date, timedelta
from decimal import Decimal

from conftest import ORIGIN
from test_app import group
from test_pistenplaene import course

B = "/baelle"
FULL = {"maker": "3D", "series": "Classic", "name": " Test  <b> ", "bounce": "12,5", "hardness": "68", "weight": "36.0", "size": "Klein", "finish_id": "1", "bought": "2025-03-09", "price": "14,90"}


def test_ball(admin, sql):
    assert "Noch kein Ball" in admin.get(B + "/")
    t = admin.post(B + "/neu", **FULL)
    for x in ("<h1>Test &lt;b&gt;</h1>", ">3D</a>", ">Classic</a>", "12,5 cm", "68 Shore", "36 g", "Klein", "Lackiert", "09.03.2025", "14,90 €"):
        assert x in t, x
    b = sql("SELECT * FROM balls")[0]
    assert (b["name"], b["bounce"], b["price"], b["bought"]) == ("Test <b>", Decimal("12.5"), Decimal("14.90"), date(2025, 3, 9))
    t = admin.get(B + "/1/bearbeiten")
    for x in ('value="12,5"', 'value="36"', 'value="2025-03-09"', 'value="14,90"', '<option value="1" selected>'):
        assert x in t, x
    t = admin.post(B + "/1/bearbeiten", maker="3D", name="Nur Pflicht", bounce="0", price="0")      # Null ist ein Wert, leer ist keiner
    assert "0 cm" in t and "0,00 €" in t and 'value="0"' in admin.get(B + "/1/bearbeiten")
    b = sql("SELECT * FROM balls")[0]
    assert (b["series"], b["weight"], b["finish_id"], b["bought"]) == ("", None, None, None)
    assert "gelöscht" in admin.post(B + "/1/loeschen") and sql("SELECT * FROM balls") == []
    for p in ("/1", "/1/bearbeiten"):
        admin.get(B + p, 404)


def test_validation(admin, sql):
    admin.post(B + "/neu", **FULL)
    tomorrow = str(date.today() + timedelta(days=2))
    for bad in ({"maker": " "}, {"name": ""}, {"name": "x" * 81}, {"series": "x" * 81}, {"bounce": "-1"}, {"bounce": "100,1"}, {"bounce": "zwölf"}, {"bounce": "1e1"}, {"hardness": "101"}, {"hardness": "NaN"},
                {"weight": "0"}, {"weight": "36,55"}, {"size": "380"}, {"size": "klein"}, {"finish_id": "99"}, {"finish_id": "x"}, {"bought": "2025-02-30"}, {"bought": tomorrow}, {"bought": "0025-01-01"},
                {"price": "-5"}, {"price": "14,999"}, {"price": "100000"}):
        for p in ("/neu", "/1/bearbeiten"):
            t = admin.post(B + p, **{**FULL, **bad})
            assert 'class="note error"' in t and f'value="{bad.get("bought", FULL["bought"])}"' in t, (p, bad)       # Eingaben bleiben stehen
            assert "gespeichert" not in t, (p, bad)
    assert [(b["name"], b["size"]) for b in sql("SELECT * FROM balls")] == [("Test <b>", "Klein")]
    for edge in ({"bounce": "100", "size": ""}, {"size": "Groß", "weight": "200", "price": "99999", "bought": str(date.today() - timedelta(days=1))}):
        assert "gespeichert" in admin.post(B + "/1/bearbeiten", **{**FULL, **edge}), edge


def test_search_and_filter(admin):
    for maker, series, name, finish in (("Reisinger", "", "Alpha", "1"), ("3D", "Classic", "Beta 100%", "2"), ("3D", "Turnier", "Gamma", "")):
        admin.post(B + "/neu", maker=maker, series=series, name=name, finish_id=finish)

    def found(query):
        t = admin.get(f"{B}/?q=&{query}" if "q=" not in query else f"{B}/?{query}")
        return [n for n in ("Beta 100%", "Gamma", "Alpha") if f"<b>{n}</b>" in t]
    t = admin.get(B + "/?q=")
    assert "3 Bälle" in t and t.index("<b>Beta") < t.index("<b>Gamma") < t.index("<b>Alpha")                  # nach Hersteller, dann Serie
    for query, names in (("q=ALPHA", ["Alpha"]), ("q=3d+turnier", ["Gamma"]), ("q=%25", ["Beta 100%"]), ("q=_", []), ("maker=3D", ["Beta 100%", "Gamma"]), ("series=Classic", ["Beta 100%"]),
                         ("finish=1", ["Alpha"]), ("maker=3D&finish=1", []), ("finish=x", []), ("maker=3D&q=gam", ["Gamma"])):
        assert found(query) == names, query
    assert "2 von 3 Bällen" in admin.get(B + "/?q=&maker=3D") and "Kein Ball passt" in admin.get(B + "/?q=xyz")


def test_browse(admin):
    for maker, series, name in (("Reisinger", "", "Alpha"), ("3D & Co", "Classic", "Beta"), ("3D & Co", "", "Gamma")):
        admin.post(B + "/neu", maker=maker, series=series, name=name)
    t = admin.get(B + "/")
    assert t.index("<b>3D &amp; Co</b>") < t.index("<b>Reisinger</b>") and "2 Bälle" in t and "<b>Beta</b>" not in t          # die meisten zuerst
    t = admin.get(B + "/?maker=3D+%26+Co")
    assert "<h1>3D &amp; Co</h1>" in t and "<b>Classic</b>" in t and "<b>Ohne Serie</b>" in t and "<b>Beta</b>" not in t
    t = admin.get(B + "/?maker=3D+%26+Co&series=-")
    assert "<h1>Ohne Serie</h1>" in t and "<b>Gamma</b>" in t and "<b>Beta</b>" not in t
    assert "<b>Alpha</b>" in admin.get(B + "/?maker=Reisinger")                                                # nur eine Gruppe: gleich die Bälle
    t = admin.get(B + "/neu")
    assert '<option value="3D &amp; Co">' in t and '<option value="Classic">' in t


def test_ranges_and_sort(admin):
    for name, bounce, size in (("Alpha", "45", "Groß"), ("Beta", "12,5", "Klein"), ("Gamma", "", "Medium")):
        admin.post(B + "/neu", maker="3D", name=name, bounce=bounce, size=size)

    def order(query):
        t = admin.get(f"{B}/?{query}")
        return sorted((n for n in ("Alpha", "Beta", "Gamma") if f"<b>{n}</b>" in t), key=lambda n: t.index(f"<b>{n}</b>"))
    for query, names in (("bounce_min=12,5", ["Alpha", "Beta"]), ("bounce_max=12.5", ["Beta"]), ("bounce_min=13&bounce_max=50&size=Groß", ["Alpha"]), ("bounce_min=90", []),
                         ("sort=bounce", ["Beta", "Alpha", "Gamma"]), ("size=Medium", ["Gamma"]), ("sort=size", ["Beta", "Gamma", "Alpha"]), ("q=&sort=id;--", ["Alpha", "Beta", "Gamma"])):
        assert order(query) == names, query
    t = admin.get(B + "/?q=&bounce_min=viel")
    assert 'class="note error"' in t and "<b>Alpha</b>" in t and '<details class="more" open>' in t


def test_finishes(admin, sql):
    assert "hinzugefügt" in admin.post(B + "/lackierungen", name=" Rau  lack ") and ">Rau lack</option>" in admin.get(B + "/neu")
    assert "gibt es schon" in admin.post(B + "/lackierungen", name="RAU LACK") and "fehlt" in admin.post(B + "/lackierungen", name=" ")
    fid = sql("SELECT id FROM ball_finishes WHERE name = 'Rau lack'")[0]["id"]
    admin.post(B + "/neu", **{**FULL, "finish_id": str(fid)})
    assert "noch bei Bällen eingetragen" in admin.post(f"{B}/lackierungen/{fid}/loeschen")
    admin.post(B + "/1/loeschen")
    assert "gelöscht" in admin.post(f"{B}/lackierungen/{fid}/loeschen")
    assert [f["name"] for f in sql("SELECT name FROM ball_finishes ORDER BY id")] == ["Lackiert", "Rohling", "Raulack", "Mattlack", "Rauer Rohling", "Extra rauer Raulack", "Speziallack"]


def test_rights(admin, make, sql):
    admin.post(B + "/neu", **FULL)
    b, uid = make("bob")
    b.get(B + "/", 403)
    assert "Ballverwaltung" not in b.get("/")
    group(admin, sql, "Leser", [uid], baelle="Lesen")
    assert "Ballverwaltung" in b.get("/") and "Lackierungen" not in b.get(B + "/") and "earbeiten" not in b.get(B + "/1") and "löschen" not in b.get(B + "/1")
    b.get(B + "/vorlage.csv", 403)
    for p in ("/neu", "/import", "/1/bearbeiten", "/1/loeschen", "/lackierungen", "/lackierungen/2/loeschen"):
        b.post(B + p, 403, **FULL)
    group(admin, sql, "Pfleger", [uid], baelle="Bearbeiten")
    assert "gespeichert" in b.post(B + "/1/bearbeiten", **FULL) and "hinzugefügt" in b.post(B + "/lackierungen", name="Neu")
    b.post(B + "/1/loeschen", 403)


def test_lines_in_lane_editor(admin, make, sql):
    course(admin)
    edit = "/pistenplaene/1/bahn/1/bearbeiten"
    assert "Ballverwaltung einfügen" not in admin.get(edit)
    admin.post(B + "/neu", **FULL)
    admin.post(B + "/neu", **FULL)                                                                             # zweimal derselbe Ball: eine Zeile
    admin.post(B + "/neu", maker="Reisinger", name="Ohne Werte")
    t = admin.get(edit)
    assert t.count('<option value="3D Classic Test &lt;b&gt; (12,5 cm, 68 Shore, 36 g, Klein, Lackiert)">') == 1 and '<option value="Reisinger Ohne Werte">' in t
    b, uid = make("bob")
    group(admin, sql, "Planer", [uid], pistenplaene="Bearbeiten")
    assert "Reisinger" not in b.get(edit)                                                                      # ohne Recht auf die Bälle


def load(b, text, encoding="utf-8"):
    data = {"file": (io.BytesIO(text if isinstance(text, bytes) else text.encode(encoding)), "b.csv")}
    r = b.c.post(B + "/import", data=data, headers=ORIGIN, follow_redirects=True)
    assert r.status_code == 200, r.text[:2000]
    return r.text


def test_csv_import(admin, sql):
    text = ("\ufeffHersteller;Serie;Ballname;Sprunghöhe (cm);Härte;Gewicht;Größe;Lackierung;Kaufdatum;Kaufpreis;Fach\r\n"
            "3D;Classic;Eins <b>;12,5 cm;68 Shore;36 g;klein;LACKIERT;9.3.2025;14,90 €;A1\r\n;;;;;;;;;;\r\n"
            'Reisinger;;"Zwei; mit Zeichen";;;;;Glanzlack;2024-01-02;;\r\nReisinger;;Drei\r\nReisinger;;Drei\r\n')
    t = load(admin, text)
    assert "4 Bälle importiert." in t and "Neue Lackierungen: Glanzlack." in t and "Nicht übernommene Spalten: Fach." in t
    rows = sql("SELECT b.*, f.name AS finish FROM balls b LEFT JOIN ball_finishes f ON f.id = b.finish_id ORDER BY b.id")
    assert [rows[0][k] for k in ("maker", "series", "name", "bounce", "hardness", "weight", "size", "finish", "bought", "price")] \
        == ["3D", "Classic", "Eins <b>", Decimal("12.5"), 68, 36, "Klein", "Lackiert", date(2025, 3, 9), Decimal("14.90")]
    assert [(r["name"], r["finish"], r["bounce"]) for r in rows[1:]] == [("Zwei; mit Zeichen", "Glanzlack", None), ("Drei", None, None), ("Drei", None, None)]
    assert "Keine neuen Bälle. 4 Bälle gab es genau so schon." in load(admin, text)                            # dieselbe Datei noch einmal
    assert "1 Ball importiert. 2 Bälle gab" in load(admin, text.replace("Classic", "Neu").replace("Reisinger;;Drei\r\n", "", 1))
    for other in ("sep=,\nMarke,Ball,Größe\nÄhre,Fünf,Mittel\n", "Name\tMarke\tHärte\nFünf\tÄhre\t40\n"):
        assert "1 Ball importiert" in load(admin, other, "cp1252"), other
    assert {r["size"] for r in sql("SELECT size FROM balls WHERE maker = 'Ähre'")} == {"Medium", None}
    r = admin.c.get(B + "/vorlage.csv")
    assert r.data.startswith(b"\xef\xbb\xbfHersteller;Serie;Ballname;") and "keine Bälle" in load(admin, r.data)


def test_csv_errors(admin, make, sql):
    head = "Hersteller;Ballname;Härte;Größe;Kaufdatum;Lackierung\n"
    t = load(admin, head + "3D;Gut;40;Klein;;Neuer Lack\n;Ohne;;;;\n3D;X;hart;;;\n3D;X;;XL;;\n3D;X;;;31.02.2025;\n3D;X;;;;;zu viel\n3D;X;;;;" + "l" * 81)
    for nr, error in ((3, "Der Hersteller fehlt"), (4, "Härte: Bitte nur eine Zahl"), (5, "Klein, Medium oder Groß"), (6, "Kaufdatum gibt es nicht"), (7, "Mehr Werte als Spalten"), (8, "Die Lackierung ist zu lang")):
        assert f"<li>Zeile {nr}: " in t and error in t, error
    assert "Nichts importiert" in t and not sql("SELECT * FROM balls") and not sql("SELECT * FROM ball_finishes WHERE name = 'Neuer Lack'")      # alles oder nichts
    assert "Und 10 weitere" in load(admin, head + "3D;;;;;\n" * 30)
    for bad, error in ((b"", "keine lesbare"), (b"PK\x03\x04\0\0", "keine lesbare"), ("Hersteller;Farbe\n3D;rot", "fehlt die Spalte Ballname"), ("Hersteller;Ball;Name\n", "Ballname kommt mehrfach"),
                       (head, "keine Bälle"), (head + "3D;X\n" * 5001, "Höchstens 5000"), ('Hersteller;Ballname\n3D;"' + "x" * 140000, "beschädigt")):
        assert error in load(admin, bad), error
    assert "wähle eine CSV-Datei" in admin.post(B + "/import")
    b, uid = make("bob")
    sql("INSERT INTO roles (name, actions) VALUES ('Sammler', '{ansehen,anlegen}') RETURNING id")
    group(admin, sql, "Sammler", [uid], baelle="Sammler")
    assert "„Neuer Lack“ gibt es noch nicht" in load(b, head + "3D;Gut;40;Klein;;Neuer Lack") and "1 Ball importiert" in load(b, head + "3D;Gut;40;Klein;;Rohling")
