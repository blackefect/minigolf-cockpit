from test_app import group
from test_pistenplaene import P, course, venue

A = "/anlagen"


def test_venue(admin, sql):
    assert "Noch keine Anlage" in admin.get(A + "/") and "Lege zuerst die Anlage an" in admin.get(P + "/neu")
    t = admin.post(A + "/neu", name=" Bad  Godesberg ", place="Bonn", address="Kurpark 1", website="www.example.org/golf/", notes="Ab 11 Uhr\r\n<b>")
    assert "<h1>Bad Godesberg</h1>" in t and 'href="https://www.example.org/golf/"' in t and ">www.example.org/golf</a>" in t and "Ab 11 Uhr\n&lt;b&gt;" in t
    assert "noch keinen Pistenplan" in t and "Noch kein Pistenplan" in admin.get(A + "/")
    for bad in ({"name": " "}, {"name": "x" * 81}, {"name": "bad godesberg", "place": "BONN"}, *({"website": w} for w in ("javascript://x.de/%0aalert(1)", "ftp://x.de", "nur text", "https://", 'x.de/" onclick'))):
        assert 'class="note error"' in admin.post(A + "/neu", **{"name": "Neu", **bad}), bad
    assert sql("SELECT count(*) AS n FROM venues")[0]["n"] == 1
    admin.post(A + "/neu", name="Bad Godesberg", place="Köln")                                # gleicher Name, anderer Ort
    assert "gibt es schon" in admin.post(A + "/2/bearbeiten", name="Bad Godesberg", place="Bonn")
    assert "gespeichert" in admin.post(A + "/1/bearbeiten", name="Bad Godesberg", place="Bonn", website="HTTP://x.de")
    assert sql("SELECT website, notes FROM venues WHERE id = 1")[0] == {"website": "http://x.de", "notes": ""}
    assert "gelöscht" in admin.post(A + "/2/loeschen")
    for p in ("/2", "/2/bearbeiten"):
        admin.get(A + p, 404)


def test_plans_belong_to_venues(admin, sql):
    course(admin, "Zülpich")
    course(admin, "Aachen", system="andere", count="9")
    t = course(admin, "Zülpich", name="Turnier 2027")
    assert "<h1>Zülpich · Turnier 2027</h1>" in t and "<p>Bonn · Beton</p>" in t
    t = admin.get(P + "/")                                                                    # nach Anlagen sortiert
    assert t.count("<h2>") == 2 and t.index("Aachen") < t.index("Zülpich") < t.index("<b>Beton</b>") < t.index("<b>Turnier 2027</b>")
    vid = venue(admin, "Zülpich")
    t = admin.get(f"{A}/{vid}")
    assert "Turnier 2027" in t and "Andere" not in t and "2 Pistenpläne" in admin.get(A + "/")
    assert f'<option value="{vid}" selected>' in admin.get(f"{P}/neu?anlage={vid}")
    assert "gibt es noch Pistenpläne" in admin.post(f"{A}/{vid}/loeschen") and "Endgültig löschen" not in admin.get(f"{A}/{vid}/bearbeiten")
    other = venue(admin, "Aachen")
    for cid in (1, 3):                                                                        # umhängen
        assert "<h1>Aachen · " in admin.post(f"{P}/{cid}/bearbeiten", venue=other, system="beton", count="18")
    assert "gelöscht" in admin.post(f"{A}/{vid}/loeschen")
    assert [c["venue_id"] for c in sql("SELECT venue_id FROM courses")] == [int(other)] * 3
    assert 'filename="Pistenplan-Aachen-Beton.pdf"' in admin.c.get(P + "/1/pdf").headers["Content-Disposition"]


def test_venue_rights(admin, make, sql):
    course(admin)
    b, uid = make("bob")
    form = {"name": "X"}
    for p in ("/", "/1"):
        b.get(A + p, 403)
    group(admin, sql, "Leser", [uid], anlagen="Lesen")
    t = b.get(A + "/1")
    assert "Godesberg" in t and "istenpl" not in t and "istenpl" not in b.get(A + "/") and "earbeiten" not in t    # Pläne nur mit Recht darauf
    for p in ("/neu", "/1/bearbeiten", "/1/loeschen"):
        b.post(A + p, 403, **form)
    group(admin, sql, "Planer", [uid], pistenplaene="Bearbeiten")
    assert "Pistenplan anlegen" in b.get(A + "/1") and "Neue Anlage anlegen" not in b.get(P + "/neu")
    group(admin, sql, "Büro", [uid], anlagen="Bearbeiten")
    b.post(A + "/1/bearbeiten", **form)
    b.post(A + "/1/loeschen", 403)


def test_state_filter(admin, sql):
    admin.post(A + "/neu", name="Godesberg", place="Bonn", state="Nordrhein-Westfalen")
    admin.post(A + "/neu", name="Bodendorf", state="Rheinland-Pfalz")
    admin.post(A + "/neu", name="Irgendwo")
    t = admin.get(A + "/")
    assert all(x in t for x in ("<b>Godesberg</b>", "Bonn · Nordrhein-Westfalen", "<b>Bodendorf</b>", "<b>Irgendwo</b>"))
    t = admin.get(A + "/?state=Rheinland-Pfalz")
    assert "<b>Bodendorf</b>" in t and "<b>Godesberg</b>" not in t and "<b>Irgendwo</b>" not in t and '<option value="Rheinland-Pfalz" selected>' in t
    t = admin.get(A + "/?state=Hessen")
    assert "noch keine Anlage eingetragen" in t and "Noch keine Anlage<" not in t and "Anlage anlegen" in t
    assert 'class="note error"' in admin.post(A + "/1/bearbeiten", name="Godesberg", state="Atlantis")
    assert '<option value="Nordrhein-Westfalen" selected>' in admin.get(A + "/1/bearbeiten")
    assert sql("SELECT state FROM venues ORDER BY id")[0]["state"] == "Nordrhein-Westfalen"
