import html
import io
import json
import math
import re
from pathlib import Path

from app.pistenplaene import plan
from conftest import ORIGIN
from PIL import Image
from test_app import group

P = "/pistenplaene"
LINE = [{"t": "l", "c": "r", "p": [[400, 1700], [700, 1000], [500, 480]]}]


def venue(b, name="Godesberg", place="Bonn"):
    """Anlage anlegen, falls es sie noch nicht gibt; liefert die ID."""
    b.post("/anlagen/neu", name=name, place=place)
    return re.search(rf'<option value="(\d+)"[^>]*>{re.escape(html.escape(f"{name}, {place}"))}</option>', b.get(P + "/neu"))[1]


def course(b, venue_name="Godesberg", **extra):
    return b.post(P + "/neu", **{"venue": venue(b, venue_name), "system": "beton", "count": "18", **extra})


def image(size=(3000, 4000), fmt="JPEG", mode="RGB", **save):
    buf = io.BytesIO()
    Image.new(mode, size, "green").save(buf, fmt, **save)
    return buf.getvalue()


def upload(b, data, nr=1, status=200, name="foto.jpg"):
    r = b.c.post(f"{P}/1/bahn/{nr}/foto", data={"photo": (io.BytesIO(data), name)}, headers=ORIGIN, follow_redirects=True)
    assert r.status_code == status, r.text[:2000]
    return r.text


def test_course(admin, sql):
    t = course(admin)
    assert "Godesberg · Beton</h1>" in t and "<p>Bonn</p>" in t and t.count("Noch kein Plan") == 18
    assert "0 von 18 Bahnen mit Plan" in admin.get(P + "/")
    for bad in ({"venue": "99"}, {"venue": ""}, {"system": "x"}, {"count": "0"}, {"count": "37"}, {"count": "abc"}):
        assert 'class="note error"' in course(admin, **bad), bad
    assert sql("SELECT count(*) AS n FROM courses")[0]["n"] == 1
    form = {"venue": "1", "system": "beton"}
    t = admin.post(P + "/1/bearbeiten", count="20", lane_1="<i>Blitz</i>", **form)
    assert "&lt;i&gt;Blitz" in t and "Bahn 20" in t
    admin.post(P + "/1/bahn/20/bearbeiten", version="1", notes="Weicher Ball")
    assert "Bahn 20 hat schon einen Plan" in admin.post(P + "/1/bearbeiten", count="18", **form)
    assert "Bahn 20" in admin.get(P + "/1")
    assert "gelöscht" in admin.post(P + "/1/loeschen")
    assert sql("SELECT count(*) AS n FROM lanes")[0]["n"] == 0


def run(**extra):
    return {"name": "Vorlauf", "farbe": "#D8000F", "zeigen": True, "text": "Über die Bande", "ablegen": "links", "abl": [[-1, 0]], "richtung": "geradeaus", "baelle": "Ball 1",
            "mehr": [{"k": "Schläger", "v": "hart"}], "quelle": "", "dauer": 5, "p": [[500, 1770, 1], [700, 1000, 1], [500, 480, 1]], **extra}


def save(b, nr=1, version=1, runs=(), **data):
    return b.post(f"{P}/1/bahn/{nr}/bearbeiten", version=str(version), runs=json.dumps(list(runs)), **data)


def test_runs(admin, sql):
    course(admin, system="andere")          # ohne Bahngrafik: Zeichenfläche 1000 × 2000
    t = save(admin, 2, 1, [run(), run(name="<i>Zwei", farbe="#007fd0", zeigen=False)], notes="Ball 1\r\nBande")
    assert "Bahn 2 gespeichert" in t and "Ball 1\nBande" in t and "von Ada Admin" in t and "&lt;i&gt;Zwei" in t and "Schläger" in t
    assert t.count('class="run"') == 1                                                     # der zweite ist ausgeblendet
    assert 'd="M500.0 1770.0C' in t
    # Jemand anderes war schneller: nichts geht verloren, erneutes Speichern gilt
    t = save(admin, 2, 1, [run(name="Meiner")], notes="Mein Stand")
    assert "inzwischen geändert" in t and "Mein Stand" in t and "Meiner" in t and "data-dirty" in t
    assert sql("SELECT notes, version FROM lanes WHERE nr = 2")[0] == {"notes": "Ball 1\nBande", "version": 2}
    assert "gespeichert" in save(admin, 2, 2, [run(name="Meiner")])
    # Gleiche Farben bekommen eine eigene, solange welche frei sind
    save(admin, 3, 1, [run(), run(), run(farbe="#1C9412")])
    colors = [r["farbe"] for r in sql("SELECT runs FROM lanes WHERE nr = 3")[0]["runs"]]
    assert colors[0] == "#D8000F" and colors[2] == "#1C9412" and len(set(colors)) == 3


def test_bad_plans(admin, sql):
    course(admin, system="filz")
    bad = ["{", "5", "[5]", "null", '{"a":1}', "[{}]", "[" * 100000, json.dumps([run()] * 31)]
    bad += [json.dumps([run(**x)]) for x in ({"p": [[1, 2, 1]]}, {"p": [[1, "2", 1], [3, 4, 1]]}, {"p": [[1, 2]] * 2}, {"p": [[True, 2, 1]] * 2}, {"p": [[1, 2, 0]] * 301}, {"farbe": 5}, {"name": 5}, {"name": "x" * 81},
                                             {"text": "x" * 4001}, {"abl": [[1]]}, {"abl": [[0, 0]] * 21}, {"mehr": ["x"]}, {"dauer": None}, {"dauer": float("nan")}, {"p": [[float("inf"), 2, 1]] * 2}, {"text": "\0"})]
    for d in bad:
        assert 'class="note error"' in admin.post(P + "/1/bahn/1/bearbeiten", version="1", runs=d), d[:80]
    for d in ("{", "[5]", '[{"t":"l","c":"r","p":[[1,2],[3,4]]}]', '[{"t":"f","c":"x","p":[[1,2],[3,4]]}]', '[{"t":"f","c":"s","p":[[1,2]]}]', '[{"t":["f"],"c":"s","p":[[1,2],[3,4]]}]',
              json.dumps([{"t": "f", "c": "s", "p": [[1, 2], [3, 4]]}] * 301)):
        assert 'class="note error"' in admin.post(P + "/1/bahn/1/bearbeiten", version="1", drawing=d), d[:80]
    assert sql("SELECT version FROM lanes WHERE nr = 1")[0]["version"] == 1
    save(admin, 1, 1, [run(farbe='"onload=', p=[[-5, 99999, 0], [500, 500, 0]], dauer=999)])
    r = sql("SELECT runs FROM lanes WHERE nr = 1")[0]["runs"][0]
    assert r["p"][0] == [0, 2000, 1] and r["dauer"] == 60 and r["farbe"].startswith("#")


def test_photo_and_versions(admin, sql):
    course(admin)
    save(admin, 1, 1, [run()], notes="Bleibt", drawing='[{"t":"f","c":"s","p":[[1,2],[3,4]]}]')
    exif = Image.Exif()
    exif[0x0112] = 6                                             # quer gespeichert, hochkant aufgenommen
    exif[0x010F] = "GEHEIME-KAMERA"
    assert "Foto gespeichert" in upload(admin, image((4000, 3000), exif=exif))
    row = sql("SELECT l.*, i.height, i.photo FROM lanes l JOIN plan_images i ON i.id = l.image_id WHERE nr = 1")[0]
    assert (row["height"], row["drawing"], row["notes"], row["runs"][0]["baelle"], len(row["runs"][0]["p"])) == (1333, [], "Bleibt", "Ball 1", 2)
    assert b"GEHEIME" not in row["photo"]
    url = f"{P}/bild/{row['image_id']}"
    r = admin.c.get(url)
    assert r.mimetype == "image/jpeg" and Image.open(io.BytesIO(r.data)).size == (1200, 1600) and "private" in r.headers["Cache-Control"]
    assert max(Image.open(io.BytesIO(admin.c.get(url + "?klein=1").data)).size) == 480
    assert "Foto gespeichert" in upload(admin, image((500, 400), "PNG", "RGBA"), 2)
    for data in (b"kein Bild", image()[:5000], image((100, 1000)), image((50, 50), "GIF")):
        assert 'class="note error"' in upload(admin, data, 3)
    assert "Datei zu groß" in upload(admin, b"x" * (21 * 1024 * 1024), 3, 413)
    admin.get(P + "/bild/999", 404)
    # Zurückholen bringt Linien und Hintergrund zusammen zurück, in beide Richtungen
    ids = [v["id"] for v in sql("SELECT id FROM lane_versions WHERE nr = 1 ORDER BY id")]
    t = admin.get(P + "/1/bahn/1/fassungen")
    assert "neues Foto" in t and t.count("Zurückholen</button>") == 1
    assert "Fassung zurückgeholt" in admin.post(f"{P}/1/bahn/1/fassungen/{ids[0]}")
    now = sql("SELECT image_id, drawing, runs FROM lanes WHERE nr = 1")[0]
    assert now["image_id"] is None and len(now["drawing"]) == 1 and len(now["runs"][0]["p"]) == 3
    admin.post(f"{P}/1/bahn/1/fassungen/{ids[1]}")
    assert sql("SELECT image_id FROM lanes WHERE nr = 1")[0]["image_id"] == row["image_id"]
    admin.post(f"{P}/1/bahn/2/fassungen/{ids[0]}", 404)                                     # gehört zu einer anderen Bahn
    assert "Foto entfernt" in admin.post(P + "/1/bahn/1/foto", remove="1")
    # Es bleiben höchstens 50 Fassungen, unbenutzte Bilder verschwinden
    v = sql("SELECT version FROM lanes WHERE nr = 1")[0]["version"]
    for k in range(51):
        save(admin, 1, v + k, [run()])
    assert sql("SELECT count(*) AS n FROM lane_versions WHERE nr = 1")[0]["n"] == 50
    assert sql("SELECT count(*) AS n FROM plan_images")[0]["n"] == 1
    admin.post(P + "/1/loeschen")
    assert sql("SELECT (SELECT count(*) FROM plan_images) + (SELECT count(*) FROM lane_versions) AS n")[0]["n"] == 0


def test_own_map(admin, sql):
    course(admin)
    assert "Lageplan" not in admin.get(P + "/1")
    r = admin.c.post(P + "/1/lageplan/bild", data={"photo": (io.BytesIO(image((800, 600))), "x.jpg")}, headers=ORIGIN, follow_redirects=True)
    assert "Tippe jetzt" in r.text
    t = admin.post(P + "/1/lageplan", places='{"1": [100, 200], "2": [5000, 300], "77": [1, 1]}')
    assert 'aria-label="Lageplan"' in t and t.count('class="sign"') == 2
    for bad in ("[]", '{"x": [1, 2]}', '{"1": [1]}', '{"1": ["a", 2]}', "{"):
        admin.post(P + "/1/lageplan", 400, places=bad)
    assert sql("SELECT map_x, map_y FROM lanes WHERE nr = 2")[0] == {"map_x": 1000, "map_y": 300}
    assert admin.c.get(P + "/1/pdf").data.startswith(b"%PDF")
    admin.post(P + "/1/lageplan/bild", remove="1")
    assert 'aria-label="Lageplan"' not in admin.get(P + "/1")
    assert sql("SELECT count(*) AS n FROM plan_images")[0]["n"] == 0


def test_lane_art(admin, sql):
    t = course(admin)
    assert t.count("bahnen/beton/") == 18 and "beton/18.svg" in t
    assert "<image" not in course(admin, "Eternit", system="miniaturgolf") and "<image" not in course(admin, "Cobi", system="cobigolf")
    assert "Kastenpass" in admin.get(P + "/3/bahn/1/bearbeiten") and "Beton Bahn 5" not in admin.get(P + "/3/bahn/1/bearbeiten")
    t = admin.get(P + "/2/bahn/3/bearbeiten")                                                # freie Reihenfolge: je Bahn wählen
    assert "Salto (Normbahn 2)" in t and "Beton Bahn" not in t
    assert "miniaturgolf/02m.svg" in admin.post(P + "/2/bahn/3/grafik", art="miniaturgolf/02m")
    # Spiegeln nimmt Linien, Skizze und Ablegepunkte mit, zweimal ergibt den alten Stand
    save(admin, 5, 1, [run(p=[[10, 20, 1], [30, 300, 0], [50, 60, 1]])], drawing='[{"t":"f","c":"s","p":[[1,2],[3,4]]}]')
    assert "Bahn spiegeln" in admin.get(P + "/1/bahn/5/bearbeiten") and "Bahn spiegeln" not in admin.get(P + "/1/bahn/6/bearbeiten")
    h = json.loads((Path(__file__).parent.parent / "app/pistenplaene/bahnen.json").read_text())["beton/05"]["height"]
    before = sql("SELECT runs, drawing FROM lanes WHERE course_id = 1 AND nr = 5")[0]
    assert "beton/05m.svg" in admin.post(P + "/1/bahn/5/grafik", art="beton/05m")
    r = sql("SELECT runs, drawing FROM lanes WHERE course_id = 1 AND nr = 5")[0]
    assert r["runs"][0]["p"] == [[10, h - 20, 1], [30, h - 300, 0], [50, h - 60, 1]] and r["runs"][0]["abl"] == [[1, 0]] and r["drawing"][0]["p"] == [[1, h - 2], [3, h - 4]]
    admin.post(P + "/1/bahn/5/grafik", art="beton/05")
    assert sql("SELECT runs, drawing FROM lanes WHERE course_id = 1 AND nr = 5")[0] == before
    # Andere Grafik: Linie beginnt von vorn und folgt der Bahn, Texte bleiben
    admin.post(P + "/1/bahn/5/grafik", art="beton/04")
    r = sql("SELECT runs, art FROM lanes WHERE course_id = 1 AND nr = 5")[0]
    assert r["art"] == "beton/04" and len(r["runs"][0]["p"]) == 3 and r["runs"][0]["baelle"] == "Ball 1"
    for bad in ("beton/99", "../x", "beton/01m", "miniaturgolf/04m"):
        admin.post(P + "/1/bahn/5/grafik", 400, art=bad)
    # Foto geht vor, danach ist die Grafik wieder da
    assert "beton/06.svg" not in upload(admin, image((400, 400)), 6)
    assert "beton/06.svg" in admin.post(P + "/1/bahn/6/foto", remove="1")
    # Andere Art der Anlage: neue Grafiken nur für Bahnen ohne Linien
    admin.post(P + "/1/bearbeiten", venue="1", system="filz", count="18")
    assert {r["nr"]: r["art"] for r in sql("SELECT nr, art FROM lanes WHERE course_id = 1 AND art IS NOT NULL")} == {5: "beton/04"}
    # Mehr Bahnen: die neuen bekommen ihre Grafik
    course(admin, "Klein", count="3")
    assert admin.post(P + "/4/bearbeiten", venue="4", system="beton", count="5").count("bahnen/beton/") == 5


def test_arts_page(admin, sql):
    t = course(admin, "Eternit", system="miniaturgolf", count="6")                       # freie Reihenfolge: gleich zur Auswahl
    assert "Wähle jetzt die Grafiken" in t and t.count("<select") == 6 and "Salto (Normbahn 2)" in t and "Beton Bahn" not in t
    seen = lambda: {f"seen_{r['nr']}": f"{r['version']} {r['art'] or ''}" for r in sql("SELECT nr, version, art FROM lanes WHERE course_id = 1")}
    arts = lambda: {r["nr"]: r["art"] for r in sql("SELECT nr, art FROM lanes WHERE course_id = 1")}
    M, url = "miniaturgolf/", P + "/1/grafiken"
    empty = {f"art_{n}": "" for n in range(1, 7)}
    assert "Keine Grafik geändert" in admin.post(url, **seen(), **empty)
    t = admin.post(url, **seen(), **{**empty, "art_1": M + "02", "art_3": M + "18"})
    assert "Grafiken für 2 Bahnen übernommen" in t and M + "18.svg" in t and arts() == {1: M + "02", 2: None, 3: M + "18", 4: None, 5: None, 6: None}
    assert sql("SELECT nr FROM lane_versions ORDER BY nr") == [{"nr": 1}, {"nr": 3}]          # die anderen Bahnen bleiben unberührt
    # Spiegeln nimmt Linien mit, eine andere Grafik beginnt sie von vorn, ein Foto bleibt
    save(admin, 1, 2, [run(p=[[10, 20, 1], [50, 60, 1]])])
    save(admin, 3, 2, [run(p=[[10, 20, 1], [50, 60, 1]])])
    upload(admin, image((400, 400)), 4)
    t = admin.get(url)
    assert t.count("Hat schon Linien") == 2 and "Eigenes Foto" in t and "art_4" not in t
    old = seen()
    admin.post(url, **old, art_1=M + "02m", art_3=M + "20", art_4=M + "20")
    r = {r["nr"]: r["runs"] for r in sql("SELECT nr, runs FROM lanes WHERE course_id = 1")}
    assert arts()[1] == M + "02m" and r[1][0]["p"][0][0] == 10 and r[1][0]["p"][0][1] > 100 and r[3][0]["p"][0][0] != 10 and r[3][0]["baelle"] == "Ball 1"
    assert arts()[4] is None and sql("SELECT image_id FROM lanes WHERE nr = 4")[0]["image_id"]
    # Inzwischen geändert: nichts überschreiben, Unberührtes nicht melden
    t = admin.post(url, **old, art_1=M + "05", art_2=M + "06", art_3=M + "18")
    assert "Bahn 1 hat inzwischen jemand anderes geändert" in t and "Grafik für eine Bahn übernommen" in t and arts()[1] == M + "02m" and arts()[2] == M + "06" and arts()[3] == M + "20"
    before = arts()
    admin.post(url, 400, **seen(), art_5=M + "01", art_6="../x")
    assert arts() == before
    # Knopf nur, wo es Grafiken gibt
    assert "Grafiken wählen" in admin.get(P + "/1") and "Grafiken wählen" not in course(admin, "F", system="andere")


def test_every_art_works(admin, sql):
    from app.pistenplaene import pdf, plan
    from fpdf import FPDF
    static = Path(plan.__file__).parent.parent / "static"
    assert len([k for k in plan.ARTS if k.startswith("beton/") and k[-1] != "m"]) == 18 == len([k for k in plan.ARTS if k.startswith("cobigolf/")])
    assert {k for k in plan.ARTS if k.startswith("miniaturgolf/") and k[-1].isdigit()} == {f"miniaturgolf/{n:02}" for n in range(1, 31)}
    assert {k for k in plan.ARTS if k[-1] == "m"} == {f"beton/{n:02}m" for n in (4, 5, 9, 11, 12, 13, 14, 16)} | {f"miniaturgolf/{n:02}m" for n in (1, 2, 3, 5, 11, 12, 18, 19, 29)} \
        | {f"filz/{k}m" for k in ("03", "05", "10", "10b", "11", "11b", "15", "17", "17o", "20", "22")} | {f"grosscobigolf/{n:02}m" for n in (3, 6, 13, 17, 18)}
    assert {k for k in plan.ARTS if k.startswith("grosscobigolf/") and k[-1].isdigit()} == {f"grosscobigolf/{n:02}" for n in range(1, 19)}
    assert {k for k, a in plan.ARTS.items() if a["ring"]} == {"cobigolf/11", "cobigolf/18", "grosscobigolf/13", "grosscobigolf/13m", "grosscobigolf/16"}
    assert {k for k in plan.ARTS if k.startswith("filz/") and k[-1].isdigit()} == {f"filz/{n:02}" for n in range(1, 33)}
    doc = FPDF()
    doc.add_page()
    for key, a in plan.ARTS.items():
        text = (static / f"bahnen/{key}.svg").read_text(encoding="utf-8")
        assert f'viewBox="0 0 1000 {a["height"]}"' in text
        for x, y in (a["tee"], a["hole"], *(w[:2] for w in a.get("way", []))):
            assert 0 < x < 1000 and 0 < y < a["height"], key
        pdf.draw_svg(doc, pdf.lane_art(f"bahnen/{key}.svg"), a["height"], 10, 10, 80)
    assert doc.output().startswith(b"%PDF")


def test_ball_temperature(admin, sql):
    from io import BytesIO
    from pypdf import PdfReader
    course(admin)
    save(admin, 1, 1, [run(temperatur=" 25 °C "), run(name="Alt")])                  # der zweite Lauf kennt die Angabe noch nicht
    assert [r["temperatur"] for r in sql("SELECT runs FROM lanes WHERE nr = 1")[0]["runs"]] == ["25 °C", ""]
    sql("UPDATE lanes SET runs = runs #- '{1,temperatur}' WHERE nr = 1 RETURNING nr")
    assert admin.get(P + "/1/bahn/1").count("<dt>Balltemperatur</dt>") == 1 and "r_temperatur" in admin.get(P + "/1/bahn/1/bearbeiten")
    text = "".join(p.extract_text() for p in PdfReader(BytesIO(admin.c.get(P + "/1/pdf").data)).pages)
    assert text.count("Balltemperatur: 25 °C") == text.count("Balltemperatur") == 1


def test_save_name_and_next(admin, sql):
    course(admin)
    assert "Bahn 2 bearbeiten" in save(admin, 1, 1, [run()], lane_name="  Erste   Bahn ", next="1")
    assert sql("SELECT name FROM lanes WHERE nr = 1")[0]["name"] == "Erste Bahn"


def test_pdf_with_difficult_content(admin, sql):
    from pypdf import PdfReader
    course(admin, "Größe → ✓ 日本", name="✓ 日本", count="5")
    long = "Sehr langer Text mit vielen Wörtern. " * 100
    save(admin, 1, 1, [run(text=long), run(baelle=long, zeigen=False)], notes=long, drawing='[{"t":"f","c":"s","p":[[1,2],[300,400]]},{"t":"p","c":"r","p":[[5,5]]}]')
    save(admin, 2, 1, [run(text="X" * 900, p=[[500, 500, 1], [500, 500, 1]])])
    upload(admin, image((900, 400)), 3)
    save(admin, 3, 2, [run(p=[[10, 10, 1], [500, 200, 0], [700, 100, 0], [990, 400, 1]])])
    r = admin.c.get(P + "/1/pdf")
    pages = [p.extract_text() for p in PdfReader(io.BytesIO(r.data)).pages]
    assert r.status_code == 200 and len(pages) > 1 and "Bahn 5" in "".join(pages)
    assert "".join(pages).count("vielen") >= 290                                            # nichts abgeschnitten: 3 × 100 Sätze, abzüglich Trennstellen


def test_migration_keeps_old_plans(app, sql):
    """Stand vor 003: Spiellinien werden Läufe, Skizzen und Fotos bleiben."""
    from app import db
    sql("DROP SCHEMA public CASCADE")
    sql("CREATE SCHEMA public")
    for name in ("001_basis.sql", "002_pistenplaene.sql"):
        sql((db.MIGRATIONS / name).read_text(encoding="utf-8"))
    sql("CREATE TABLE migrations (name text PRIMARY KEY, at timestamptz NOT NULL DEFAULT now())")
    sql("INSERT INTO migrations (name) VALUES ('001_basis.sql'), ('002_pistenplaene.sql')")
    sql("INSERT INTO courses (name, place, system) VALUES ('Alt', 'Bonn', 'beton'), ('Neu', '', 'filz'), ('ALT', 'bonn', 'filz')")
    old = [{"t": "f", "c": "s", "p": [[1, 2], [3, 4]]}, *LINE, {"t": "p", "c": "b", "p": [[7, 8]]}, {**LINE[0], "c": "b"}]
    sql("INSERT INTO lanes (course_id, nr, notes, drawing, photo, thumb, height, version) VALUES (1, 1, 'n', %s, 'foto', 'klein', 1500, 3), (1, 2, '', '[]', NULL, NULL, 2000, 1), (1, 3, '', '[{\"t\":\"f\",\"c\":\"s\",\"p\":[[1,2],[3,4]]}]', NULL, NULL, 2000, 2)", json.dumps(old))
    with app.extensions["pool"].connection() as c:
        db.migrate(c)
    a = sql("SELECT l.*, i.photo, i.height FROM lanes l LEFT JOIN plan_images i ON i.id = l.image_id ORDER BY nr")
    assert [e["t"] for e in a[0]["drawing"]] == ["f", "p"] and a[0]["photo"] == b"foto" and a[0]["height"] == 1500
    assert [(r["name"], r["farbe"], r["p"]) for r in a[0]["runs"]] == [("Lauf 1", "#D8000F", [[400, 1700, 1], [700, 1000, 1], [500, 480, 1]]), ("Lauf 2", "#007FD0", [[400, 1700, 1], [700, 1000, 1], [500, 480, 1]])]
    from app.pistenplaene.plan import clean_runs
    assert clean_runs(json.dumps(a[0]["runs"]), 1500)[0]["dauer"] == 5
    assert a[1]["runs"] == [] and a[1]["image_id"] is None
    assert [r["art"] for r in a] == [None, "beton/02", None]                                # was auf der einfachen Form gezeichnet ist, bleibt dort
    assert [(v["nr"], v["notes"]) for v in sql("SELECT nr, notes FROM lane_versions ORDER BY nr")] == [(1, "n"), (3, "")]
    # Aus jeder Anlage mit Plan wird eine Anlage und ein Plan; gleicher Name und Ort ist dieselbe Anlage
    assert [(v["name"], v["place"]) for v in sql("SELECT * FROM venues ORDER BY id")] == [("Alt", "Bonn"), ("Neu", "")]
    assert [(c["id"], c["venue_id"], c["name"]) for c in sql("SELECT * FROM courses ORDER BY id")] == [(1, 1, ""), (2, 2, ""), (3, 1, "")]
    assert sql("SELECT module, role_id FROM group_roles ORDER BY module") == [{"module": "anlagen", "role_id": 1}, {"module": "pistenplaene", "role_id": 1}]


def test_duplicate(admin, sql):
    """Die Kopie ist vollständig und unabhängig vom Original, auch bei gemeinsam genutzten Bildern."""
    course(admin, name="Turnier")
    save(admin, 1, runs=[run()], notes="Achtung", lane_name="Start")
    upload(admin, image((400, 400)), nr=2)
    admin.c.post(P + "/1/lageplan/bild", data={"photo": (io.BytesIO(image((800, 600))), "x.jpg")}, headers=ORIGIN)
    admin.post(P + "/1/lageplan", places='{"1": [100, 200]}')
    admin.post(P + "/1/bearbeiten", venue="1", system="beton", count="18", name="Turnier", notes="Notiz", source="Quelle")
    t = admin.post(P + "/1/duplizieren")
    assert "Pistenplan dupliziert" in t and 'value="Turnier (Kopie)"' in t
    part = "SELECT nr, name, notes, drawing, runs, target, image_id, art, map_x, map_y FROM lanes WHERE course_id = %s ORDER BY nr"
    whole = "SELECT venue_id, system, notes, source, map_id FROM courses WHERE id = %s"
    before = sql(part, 1)
    assert sql(part, 2) == before and len(before) == 18 and sql(whole, 1) == sql(whole, 2)
    assert [(v["nr"], v["remark"]) for v in sql("SELECT * FROM lane_versions WHERE course_id = 2 ORDER BY nr")] == [(1, "kopiert"), (2, "kopiert")]
    admin.post(P + "/2/bahn/1/bearbeiten", version="1", notes="Anders", runs="[]")
    admin.post(P + "/2/bahn/2/foto", remove="1")
    assert sql(part, 1) == before
    admin.post(P + "/1/loeschen")                                                             # Bilder bleiben, solange die Kopie sie braucht
    assert sql("SELECT count(*) AS n FROM plan_images")[0]["n"] == 2 and 'aria-label="Lageplan"' in admin.get(P + "/2")
    admin.post(P + "/2/loeschen")
    assert sql("SELECT count(*) AS n FROM plan_images")[0]["n"] == 0
    course(admin, name="x" * 80)
    assert "x" * 72 + " (Kopie)" in admin.post(P + "/3/duplizieren")
    admin.post(P + "/9/duplizieren", 404)


def test_rights(admin, make, browser, sql):
    course(admin)
    upload(admin, image((400, 400)))
    b, uid = make("bob")
    edit = {"venue": "1", "system": "beton", "count": "18"}
    img = f"/bild/{sql('SELECT id FROM plan_images')[0]['id']}"
    for p in ("/", "/1", "/1/bahn/1", "/1/pdf", img):
        b.get(P + p, 403)
    assert browser().c.get(P + img).status_code == 302
    gid = group(admin, sql, "G", [uid], pistenplaene="Lesen")
    for p in ("/", "/1", "/1/bahn/1", img):
        r = b.c.get(P + p)
        assert r.status_code == 200 and b"earbeiten" not in r.data and b"Duplizieren" not in r.data and b"Pistenplan anlegen" not in r.data and b"/anlagen/" not in r.data
    assert b.c.get(P + "/1/pdf").data.startswith(b"%PDF")
    for p in ("/neu", "/1/bahn/1/fassungen", "/1/lageplan"):
        b.get(P + p, 403)
    for p in ("/neu", "/1/bearbeiten", "/1/bahn/1/bearbeiten", "/1/bahn/1/foto", "/1/bahn/1/fassungen/1", "/1/lageplan", "/1/lageplan/bild", "/1/bahn/1/grafik", "/1/loeschen", "/1/duplizieren"):
        b.post(P + p, 403, **edit)
    role = sql("SELECT id FROM roles WHERE name = 'Bearbeiten'")[0]["id"]
    admin.post(f"/verwaltung/gruppen/{gid}", name="G", members=[uid], role_pistenplaene=role)
    b.post(P + "/1/bearbeiten", **edit)
    b.post(P + "/1/bahn/1/bearbeiten", version="2", notes="ok")
    b.post(P + "/1/loeschen", 403)
    b.get(P + "/1/bahn/1/fassungen")
    for p in ("/9", "/9/bearbeiten", "/1/bahn/99", "/1/bahn/99/bearbeiten", "/1/bahn/99999999", "/1/bahn/99/fassungen", "/9/pdf", "/9/lageplan"):
        admin.get(P + p, 404)


def test_joined_lines(admin, sql):
    """Gerade und Bogen aneinander: am Übergang ohne Knick, an der Bande mit."""
    from app.pistenplaene.plan import curves

    def turn(p, i):
        """Knick am Punkt i als Kreuzprodukt der Richtungen davor und danach."""
        c = curves(p)
        (a, b), (d, e) = c[i - 1][2:], c[i][:2]
        u, v = [b[0] - a[0], b[1] - a[1]], [e[0] - d[0], e[1] - d[1]]
        return abs(u[0] * v[1] - u[1] * v[0]) / (sum(q * q for q in u) * sum(q * q for q in v)) ** .5
    straight = lambda c: abs((c[1][0] - c[0][0]) * (c[3][1] - c[0][1]) - (c[1][1] - c[0][1]) * (c[3][0] - c[0][0])) < 1e-6
    a, b, c, d = [0, 0], [300, 60], [600, 40], [900, 200]
    p = [[*a, 1], [*b, 2], [*d, 1]]                                                          # Gerade, dann ein Stück Bogen
    assert turn(p, 1) < 1e-9 and [straight(q) for q in curves(p)] == [True, False]
    p = [[*a, 1], [*b, 2], [*c, 2], [*d, 1]]                                                 # Gerade, Bogen, Gerade
    assert turn(p, 1) < 1e-9 and turn(p, 2) < 1e-9 and [straight(q) for q in curves(p)] == [True, False, True]
    p = [[*a, 1], [*b, 0], [*c, 2], [*d, 1]]                                                 # Bogen, dann Gerade
    assert turn(p, 2) < 1e-9 and [straight(q) for q in curves(p)] == [False, False, True]
    assert turn([[*a, 1], [*b, 1], [*c, 0], [*d, 1]], 1) > .05                               # Bande
    curves([[*a, 1], [*a, 2], [*a, 2], [*a, 1]])                                             # alles auf einem Fleck
    course(admin)
    save(admin, 1, 1, [run(p=[[10, 20, 2], [30, 60, 2], [50, 60, 7]])])
    assert [q[2] for q in sql("SELECT runs FROM lanes WHERE nr = 1")[0]["runs"][0]["p"]] == [1, 2, 1]
    assert admin.c.get(P + "/1/pdf").data.startswith(b"%PDF")


def test_cobigolf_formats(admin, sql):
    """Klein und Groß haben eigene Grafiken; beide gelten auch für Ergebnisse."""
    course(admin, system="cobigolf"), course(admin, system="grosscobigolf")
    assert [r["system"] for r in sql("SELECT system FROM courses ORDER BY id")] == ["cobigolf", "grosscobigolf"]
    assert "Kleincobigolf" in admin.get(P + "/1") and "Großcobigolf" in admin.get(P + "/2")
    small, large = (admin.get(P + f"/{cid}/bahn/1/bearbeiten") for cid in (1, 2))
    assert "Geradschlag" in small and "Startbahn (Normbahn 1)" not in small and "Startbahn (Normbahn 1)" in large and "Geradschlag" not in large
    admin.post(P + "/2/bahn/1/grafik", art="grosscobigolf/16")
    assert "grosscobigolf/16.svg" in admin.get(P + "/2/bahn/1") and sql("SELECT art FROM lanes WHERE course_id = 2 AND nr = 1")[0]["art"] == "grosscobigolf/16"
    for table in ("rounds", "tournaments"):
        assert "grosscobigolf" in sql("SELECT pg_get_constraintdef(oid) AS d FROM pg_constraint WHERE conname = %s", table + "_system_check")[0]["d"]


def test_tee_field(admin, sql):
    """Ablegen: Kreis bei Beton, Rechteck bei Miniaturgolf, Blech bei Filz; die Grafik der Bahn geht vor."""
    from app.pistenplaene import plan
    assert [plan.tee_field(*q) for q in (("beton", None), ("filz", None), ("filz", "miniaturgolf/01"), ("andere", "filz/03m"), ("cobigolf", "cobigolf/11", True), ("cobigolf", None))] \
        == ["kreis", "blech", "rechteck", "blech", "ring", "kreis"]
    assert plan.spots([[1, -1.5], [0, 0]], "blech") == [(.6, -1), (0, 0)]
    for cid, (system, hint, mark) in enumerate((("beton", "in den Kreis", '<circle class="ring" r="24"/>'), ("miniaturgolf", "in das Rechteck", "H30.0V24"), ("filz", "Teil des Blechs", 'class="ring plate"')), 1):
        course(admin, system=system)
        url = f"{P}/{cid}/bahn/1"
        t = admin.get(url + "/bearbeiten")
        assert hint in t and mark in t, system
        assert mark in admin.post(url + "/bearbeiten", version="1", runs=json.dumps([run()]))
        assert admin.c.get(f"{P}/{cid}/pdf").data.startswith(b"%PDF")


def test_start_points(admin, sql):
    """Eine Linie beginnt an den Ablegepunkten des Laufs, auf jeder Grafik im Abschlagfeld."""
    back = plan.background("miniaturgolf/01", None)
    x, y = back["tee"]
    assert plan.starts(back, "rechteck", []) == [[x, y]]
    front, right = plan.starts(back, "rechteck", [[0, 1], [1.25, 0]])
    assert front[0] > x and front[1] == y and right[0] == x and right[1] > y                     # vorn ist zum Loch, rechts davon unten
    assert plan.starts(plan.background(None, 700), "kreis", [[0, 1]]) == [[500, 630]]             # Foto: Lage unbekannt
    for key, a in plan.ARTS.items():
        field = plan.tee_field("", key, a["ring"])
        f, (left, top, w, h) = plan.FIELDS[field], a["back"]
        assert 0 <= left < left + w <= 1000 and 0 <= top < top + h <= a["height"] and left <= a["hole"][0] <= left + w and top <= a["hole"][1] <= top + h, key
        for q in plan.starts(plan.background(key, None), field, [[u * f["x"], v * f["y"]] for u in (-1, 1) for v in (-1, 1)]):
            assert 0 < q[0] < 1000 and 0 < q[1] < a["height"] and math.dist(q, a["tee"]) < 70, key
    course(admin)
    save(admin, 1, 1, [run(abl=[[0, 1]])])
    admin.post(P + "/1/bahn/1/grafik", art="miniaturgolf/01")
    assert sql("SELECT runs FROM lanes WHERE nr = 1")[0]["runs"][0]["p"][0][:2] == front                     # neue Grafik: wieder am Ablegepunkt


def test_target_plan(admin, sql):
    course(admin)
    zone = [[700, 80], [760, 80], [760, 140]]
    items = [run(name="Punkt 1", p=[[700, 60, 1], [879.6, 112.2, 1]]), run(name="Bereich <1>", text="Weich schieben", zone=zone, p=[[740, 100, 1], [879.6, 112.2, 1]])]
    save(admin, 1, 1, [run(zone=zone)], target=json.dumps(items))
    stored = sql("SELECT target FROM lanes WHERE nr = 1")[0]["target"]
    assert [t["zone"] for t in stored] == [[], zone] and "zone" not in sql("SELECT runs FROM lanes WHERE nr = 1")[0]["runs"][0]
    t = admin.get(P + "/1/bahn/1")
    assert "Weich schieben" in t and "Bereich &lt;1&gt;" in t and 'class="zone"' in t and "Bereich <1>" not in t
    assert "Lochplan" in admin.get(P + "/1/bahn/1/fassungen") and admin.c.get(P + "/1/pdf").data[:4] == b"%PDF"
    save(admin, 1, 2, [run()])                                                                     # alte Seite ohne das Feld: nichts geht verloren
    assert len(sql("SELECT target FROM lanes WHERE nr = 1")[0]["target"]) == 2
    for bad in ("{", json.dumps([run(zone=[[1, 2]])]), json.dumps([run(zone=[["x", 2]] * 3)]), json.dumps([run(zone=5)])):
        assert "Der Lochplan konnte nicht gelesen werden" in admin.post(P + "/1/bahn/1/bearbeiten", version="3", runs="[]", target=bad)
    save(admin, 5, 1, [], target=json.dumps(items))
    assert "Bahn 5 hat schon einen Plan" in admin.post(P + "/1/bearbeiten", venue="1", system="beton", count="4")
    admin.post(P + "/1/bahn/5/grafik", art="beton/05m")
    assert sql("SELECT target FROM lanes WHERE nr = 5")[0]["target"][1]["zone"][0] == [700, 275]                # gespiegelt
    admin.post(P + "/1/bahn/5/grafik", art="beton/01")
    assert sql("SELECT target FROM lanes WHERE nr = 5")[0]["target"] == []


# --- PDF importieren ----------------------------------------------------------------------------

def book(*pages, **save):
    """PDF mit einfarbigen Seiten; sizes in Punkt."""
    from PIL import ImageDraw
    sheets = []
    for color in pages:
        i = Image.new("RGB", (600, 800), "white")
        ImageDraw.Draw(i).rectangle((300, 400, 600, 800), fill=color)                       # unten rechts ein Viertel in Farbe
        sheets.append(i)
    buf = io.BytesIO()
    sheets[0].save(buf, "PDF", save_all=True, append_images=sheets[1:], **save)
    return buf.getvalue()


def send_pdf(b, data, vid="1", status=200, path=P + "/import"):
    r = b.c.post(path, data={"venue": vid, "file": (io.BytesIO(data), "plan.pdf")}, headers=ORIGIN, follow_redirects=True)
    assert r.status_code == status, r.text[:2000]
    return r.text


def test_import_cockpit_pdf(admin, sql):
    """Herunterladen, hochladen: derselbe Plan noch einmal, bearbeitbar und unabhängig vom ersten."""
    course(admin, name="Turnier", system="filz", count="5")
    sql("UPDATE courses SET notes = 'Notiz ✓', source = 'Quelle'")
    target = run(zone=[[400, 400], [500, 400], [450, 500]])
    save(admin, 1, 1, [run(text="Erste\nzweite 日本"), run(name="Aus", zeigen=False, farbe="#007FD0")], notes="Hinweis", lane_name="Blitz", target=json.dumps([target]), drawing='[{"t":"f","c":"s","p":[[1,2],[300,400]]}]')
    admin.post(P + "/1/bahn/2/grafik", art="filz/05")
    upload(admin, image((1500, 900)), 3)
    save(admin, 3, 2, [run(p=[[10, 10, 1], [500, 200, 0], [990, 400, 1]])])
    admin.c.post(P + "/1/lageplan/bild", data={"photo": (io.BytesIO(image((500, 400))), "f.jpg")}, headers=ORIGIN)
    admin.post(P + "/1/lageplan", places='{"1": [100, 200]}')
    data = admin.c.get(P + "/1/pdf").data
    assert "mit allen Läufen" in send_pdf(admin, data)
    q = "SELECT nr, name, notes, drawing, runs, target, art, map_x, map_y, image_id IS NOT NULL AS image FROM lanes WHERE course_id = %s ORDER BY nr"
    assert sql(q, 2) == sql(q, 1) and sql(q, 2)[0]["runs"][1]["zeigen"] is False and sql(q, 2)[1]["art"] == "filz/05"
    c = "SELECT name, system, notes, source, venue_id FROM courses WHERE id = %s"
    assert sql(c, 2) == sql(c, 1) and len(sql("SELECT * FROM plan_images")) == 4 and sql("SELECT i.height FROM courses c JOIN plan_images i ON i.id = map_id WHERE c.id = 2") == [{"height": 800}]
    assert [r["nr"] for r in sql("SELECT nr FROM lane_versions WHERE course_id = 2 ORDER BY nr")] == [1, 3] and "aus PDF" in admin.get(P + "/2/bahn/1/fassungen")
    admin.post(P + "/1/loeschen")
    assert "zweite 日本" in admin.get(P + "/2/bahn/1") and not sql("SELECT * FROM plan_imports")
    assert admin.c.get(P + "/2/pdf").data.startswith(b"%PDF") and b"Ada" not in json.dumps(sql(q, 2), default=str).encode()


def test_import_rejects_broken_cockpit_pdf(admin, sql):
    """Der Anhang ist eine Eingabe wie jede andere: Was das Formular ablehnt, kommt auch so nicht hinein."""
    from fpdf import FPDF
    from app.pistenplaene import lesen
    course(admin, count="1")
    save(admin, 1, 1, [run()])
    good = sql("SELECT nr, name, notes, drawing, runs, target, art, map_x, map_y FROM lanes")[0]
    lane = {**good, "image": None}
    plan_ = {"version": 1, "name": "", "system": "beton", "notes": "", "source": "", "map": None, "lanes": [lane]}

    def made(d, **files):
        doc = FPDF()
        doc.add_page()
        doc.embed_file(bytes=d if isinstance(d, bytes) else json.dumps(d).encode(), basename=lesen.PLAN)
        for name, f in files.items():
            doc.embed_file(bytes=f, basename=name)
        return bytes(doc.output())
    for bad in (b"{", b"[]", b"[" * 100000, {**plan_, "version": 2}, {**plan_, "system": "x"}, {**plan_, "lanes": []}, {**plan_, "lanes": [lane] * 37}, {**plan_, "lanes": [lane, lane]}, {**plan_, "map": "weg.jpg"}, {**plan_, "name": "x" * 81},
                *({**plan_, "lanes": [{**lane, **c}]} for c in ({"nr": 2}, {"nr": "1"}, {"runs": [{"p": 1}]}, {"runs": {}}, {"drawing": [{"t": "x"}]}, {"target": [1]}, {"art": []}, {"map_x": "1"}, {"notes": None}, {"image": "weg"}))):
        t = send_pdf(admin, made(bad))
        assert 'class="note error"' in t and "PDF hochladen" in t, bad
    assert 'class="note error"' in send_pdf(admin, made({**plan_, "map": "a", "lanes": [lane, {**lane, "nr": 2, "image": "b"}]}, a=image((400, 400)), b=b"kein Bild"))
    assert len(sql("SELECT * FROM courses")) == 1 and len(sql("SELECT * FROM lanes")) == 1 and not sql("SELECT * FROM plan_images")      # nichts halb angelegt
    t = send_pdf(admin, made({**plan_, "lanes": [{**lane, "name": "<i>x", "art": "gibt/es/nicht"}]}))
    assert "&lt;i&gt;x" in t and sql("SELECT art FROM lanes ORDER BY course_id DESC")[0]["art"] is None


def test_import_other_pdf(admin, sql):
    course(admin)
    t = send_pdf(admin, book("red", "blue", "lime"))
    assert "Bahnen markieren" in t and t.count('class="page"') == 3 and 'data-height="1333"' in t and len(sql("SELECT * FROM courses")) == 1
    page = admin.c.get(P + "/import/1/seite/2")
    i = Image.open(io.BytesIO(page.data))
    assert page.mimetype == "image/jpeg" and i.size == (900, 1200) and i.getpixel((800, 1100))[2] > 240 and i.getpixel((100, 100)) > (240, 240, 240)
    post = lambda areas, **d: admin.post(P + "/import/1", areas=areas if isinstance(areas, str) else json.dumps(areas), **{"system": "beton", "name": "Alt", **d})
    for bad, error in (([], "mindestens eine Bahn"), ([[0, 1, 0, 0, 500, 500], [1, 1, 0, 0, 500, 500]], "Bahn 1 ist zweimal"), ([[0, 37, 0, 0, 500, 500]], "zwischen 1 und 36"), ([[0, "1", 0, 0, 500, 500]], "zwischen 1 und 36"), ([[0, 1, 0, 0, 1000, 100]], "zu schmal")):
        t = post(bad)
        assert error in t and json.dumps(bad).replace('"', "&#34;") in t and "<title>Bahnen markieren" in t and "abmelden" in t, bad      # Markierungen bleiben stehen
    assert "wähle die Art" in post([[0, 1, 0, 0, 500, 500]], system="x")
    for bad in ("x", "{}1", "[1]", "[[3,1,0,0,9,9]]", "[[-1,1,0,0,9,9]]", "[[0,1,0,0,null,9]]", "[[0,1,NaN,0,9,9]]", "[[true,1,0,0,9,9]]"):
        assert admin.c.post(P + "/import/1", data={"areas": bad, "system": "beton"}, headers=ORIGIN).status_code == 400, bad
    assert len(sql("SELECT * FROM courses")) == 1
    # Seite 1 als Ausschnitt unten rechts, Seite 3 ganz, Seite 2 bleibt weg
    t = post([[0, 4, 500, 667, 500, 666], [2, 2, 0, 0, 1000, 1333]])
    assert "Godesberg · Alt</h1>" in t and "Pistenplan importiert" in t and t.count("Noch kein Plan") == 2
    cid = sql("SELECT max(id) AS id FROM courses")[0]["id"]                                   # abgelehnte Versuche verbrauchen Nummern
    got = {r["nr"]: r for r in sql("SELECT l.nr, l.art, i.photo, i.height FROM lanes l LEFT JOIN plan_images i ON i.id = l.image_id WHERE course_id = %s", cid)}
    assert set(got) == {1, 2, 3, 4} and got[4]["height"] == 1332 and got[2]["height"] == 1333 and got[1]["photo"] is None and got[1]["art"] == "beton/01"
    cut = Image.open(io.BytesIO(got[4]["photo"]))
    assert max(cut.size) == 1600 and all(cut.getpixel(q)[0] > 230 and cut.getpixel(q)[1] < 40 for q in ((20, 20), (cut.width - 20, cut.height - 20)))
    assert not sql("SELECT * FROM plan_imports") and "gespeichert" in admin.post(f"{P}/{cid}/bahn/4/bearbeiten", version="2", runs=json.dumps([run(p=[[1, 1, 1], [9, 1300, 1]])]))
    admin.get(P + "/import/1", 404)


def test_import_turned_pages(admin, sql):
    course(admin)
    send_pdf(admin, book("red", "blue"))                                                      # Farbe unten rechts, nach einer Vierteldrehung unten links
    spots = {0: (800, 1100), 1: (100, 800), 2: (100, 100), 3: (1100, 100)}
    for turn, spot in spots.items():
        i = Image.open(io.BytesIO(admin.c.get(f"{P}/import/1/seite/1?gedreht={turn}").data))
        assert i.size == ((1200, 900) if turn % 2 else (900, 1200)) and i.getpixel(spot)[1] < 40, turn
        assert all(i.getpixel(q)[1] > 240 for t, q in spots.items() if t != turn and q[0] < i.width and q[1] < i.height and (t + turn) % 2 == 0), turn
    admin.get(P + "/import/1/seite/1?gedreht=4", 404)
    send = lambda areas, turns: admin.c.post(P + "/import/1", data={"system": "beton", "areas": json.dumps(areas), "turns": turns}, headers=ORIGIN, follow_redirects=True)
    for bad in ("x", "[]", "[0]", "[0,4]", "[0,-1]", '[0,"1"]', "[true,0]", "{}", "5"):
        assert send([[0, 1, 0, 0, 500, 500]], bad).status_code == 400, bad
    t = send([], "[1, 0]").text                                                               # die Drehung bleibt nach einem Fehler stehen
    assert "mindestens eine Bahn" in t and "gedreht=1" in t and 'data-height="750"' in t and 'data-height="1333"' in t
    assert "Pistenplan importiert" in send([[0, 1, 0, 375, 500, 375], [1, 2, 0, 0, 1000, 1333]], "[1, 0]").text
    got = sql("SELECT i.photo, i.height FROM lanes l JOIN plan_images i ON i.id = l.image_id ORDER BY nr")
    cut = Image.open(io.BytesIO(got[0]["photo"]))
    assert [r["height"] for r in got] == [750, 1333] and all(cut.getpixel(q)[0] > 230 and cut.getpixel(q)[1] < 40 for q in ((20, 20), (cut.width - 20, cut.height - 20)))


def test_import_bad_files(admin, sql):
    import pypdf
    course(admin)
    locked = pypdf.PdfWriter(clone_from=io.BytesIO(book("red")))
    locked.encrypt("geheim", algorithm="RC4-128")
    buf = io.BytesIO()
    locked.write(buf)
    for data in (b"", b"kein PDF", image(), book("red")[:300], buf.getvalue()):
        assert "lässt sich nicht lesen" in send_pdf(admin, data)
    long = pypdf.PdfWriter()
    for _ in range(61):
        long.add_blank_page(100, 100)
    buf = io.BytesIO()
    long.write(buf)
    assert "höchstens 60 Seiten" in send_pdf(admin, buf.getvalue())
    assert "wähle die Anlage" in send_pdf(admin, book("red"), "99") and "wähle zuerst ein PDF" in admin.post(P + "/import", venue="1") and not sql("SELECT * FROM plan_imports")
    big = book("red") + b"\0" * (21 * 1024 * 1024)                                            # mehr als ein Foto darf
    assert "Bahnen markieren" in send_pdf(admin, big)
    send_pdf(admin, b"%PDF" + b"\0" * (51 * 1024 * 1024), status=413)


def test_import_rights(admin, make, browser, sql):
    course(admin)
    data = book("red")
    b, uid = make("bob")
    e, eid = make("eva")
    b.get(P + "/import", 403)
    send_pdf(b, data, status=403)
    group(admin, sql, "Seher", [uid], pistenplaene="Lesen")
    b.get(P + "/import", 403)
    assert "PDF importieren" not in b.get(P + "/") and "PDF importieren" in admin.get(P + "/")
    group(admin, sql, "Planer", [eid], pistenplaene="Bearbeiten")
    send_pdf(admin, data)
    for path in ("/import/1", "/import/1/seite/1"):                                           # ein angefangener Import gehört nur dem eigenen Konto
        e.get(P + path, 404)
        assert "Anmelden" in browser().get(P + path)
    e.post(P + "/import/1", 404, areas="[[0,1,0,0,500,500]]", system="beton")
    for path in ("/import/1/seite/0", "/import/1/seite/2", "/import/9"):
        admin.get(P + path, 404)
    send_pdf(admin, data)
    send_pdf(e, data)
    assert [r["id"] for r in sql("SELECT id FROM plan_imports ORDER BY id")] == [2, 3]          # je Konto nur der letzte
    sql("UPDATE plan_imports SET created = now() - interval '2 days'")
    send_pdf(e, data)
    assert [r["id"] for r in sql("SELECT id FROM plan_imports")] == [4]
