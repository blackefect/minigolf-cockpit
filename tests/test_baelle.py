from datetime import date, timedelta
from decimal import Decimal

from test_app import group

B = "/baelle"
FULL = {"maker": "3D", "series": "Classic", "name": " Test  <b> ", "bounce": "12,5", "hardness": "68", "weight": "36.0", "size": "38", "finish_id": "1", "bought": "2025-03-09", "price": "14,90"}


def test_ball(admin, sql):
    assert "Noch kein Ball" in admin.get(B + "/")
    t = admin.post(B + "/neu", **FULL)
    for x in ("<h1>Test &lt;b&gt;</h1>", "3D · Classic", "12,5 cm", "68 Shore", "36 g", "38 mm", "Lackiert", "09.03.2025", "14,90 €"):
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
                {"weight": "0"}, {"weight": "36,55"}, {"size": "380"}, {"size": "٣٨"}, {"finish_id": "99"}, {"finish_id": "x"}, {"bought": "2025-02-30"}, {"bought": tomorrow}, {"bought": "0025-01-01"},
                {"price": "-5"}, {"price": "14,999"}, {"price": "100000"}):
        for p in ("/neu", "/1/bearbeiten"):
            t = admin.post(B + p, **{**FULL, **bad})
            assert 'class="note error"' in t and f'value="{bad.get("bought", FULL["bought"])}"' in t, (p, bad)       # Eingaben bleiben stehen
            assert "gespeichert" not in t, (p, bad)
    assert [(b["name"], b["size"]) for b in sql("SELECT * FROM balls")] == [("Test <b>", 38)]
    for edge in ({"bounce": "100", "size": "30"}, {"size": "50", "weight": "200", "price": "99999", "bought": str(date.today() - timedelta(days=1))}):
        assert "gespeichert" in admin.post(B + "/1/bearbeiten", **{**FULL, **edge}), edge


def test_search_and_filter(admin):
    for maker, series, name, finish in (("Reisinger", "", "Alpha", "1"), ("3D", "Classic", "Beta 100%", "2"), ("3D", "Turnier", "Gamma", "")):
        admin.post(B + "/neu", maker=maker, series=series, name=name, finish_id=finish)

    def found(query):
        t = admin.get(f"{B}/?{query}")
        return [n for n in ("Beta 100%", "Gamma", "Alpha") if f"<b>{n}</b>" in t]
    t = admin.get(B + "/")
    assert "3 Bälle" in t and t.index("<b>Beta") < t.index("<b>Gamma") < t.index("<b>Alpha")                  # nach Hersteller, dann Serie
    for query, names in (("q=ALPHA", ["Alpha"]), ("q=3d+turnier", ["Gamma"]), ("q=%25", ["Beta 100%"]), ("q=_", []), ("maker=3D", ["Beta 100%", "Gamma"]), ("series=Classic", ["Beta 100%"]),
                         ("finish=1", ["Alpha"]), ("maker=3D&finish=1", []), ("finish=x", []), ("maker=3D&q=gam", ["Gamma"])):
        assert found(query) == names, query
    assert "2 von 3 Bällen" in admin.get(B + "/?maker=3D") and "Kein Ball passt" in admin.get(B + "/?q=xyz")


def test_finishes(admin, sql):
    assert "hinzugefügt" in admin.post(B + "/lackierungen", name=" Rau  lack ") and ">Rau lack</option>" in admin.get(B + "/neu")
    assert "gibt es schon" in admin.post(B + "/lackierungen", name="RAU LACK") and "fehlt" in admin.post(B + "/lackierungen", name=" ")
    admin.post(B + "/neu", **{**FULL, "finish_id": "3"})
    assert "noch bei Bällen eingetragen" in admin.post(B + "/lackierungen/3/loeschen")
    admin.post(B + "/1/loeschen")
    assert "gelöscht" in admin.post(B + "/lackierungen/3/loeschen")
    assert [f["name"] for f in sql("SELECT name FROM ball_finishes ORDER BY id")] == ["Lackiert", "Rohling"]


def test_rights(admin, make, sql):
    admin.post(B + "/neu", **FULL)
    b, uid = make("bob")
    b.get(B + "/", 403)
    assert "Ballverwaltung" not in b.get("/")
    group(admin, sql, "Leser", [uid], baelle="Lesen")
    assert "Ballverwaltung" in b.get("/") and "Lackierungen" not in b.get(B + "/") and "earbeiten" not in b.get(B + "/1") and "löschen" not in b.get(B + "/1")
    for p in ("/neu", "/1/bearbeiten", "/1/loeschen", "/lackierungen", "/lackierungen/2/loeschen"):
        b.post(B + p, 403, **FULL)
    group(admin, sql, "Pfleger", [uid], baelle="Bearbeiten")
    assert "gespeichert" in b.post(B + "/1/bearbeiten", **FULL) and "hinzugefügt" in b.post(B + "/lackierungen", name="Neu")
    b.post(B + "/1/loeschen", 403)
