import io
import json

from conftest import ORIGIN
from PIL import Image
from test_app import group

P = "/pistenplaene"
LINE = [{"t": "l", "c": "r", "p": [[400, 1700], [700, 1000], [500, 480]]}]


def course(admin, **extra):
    return admin.post(P + "/neu", **{"name": "Godesberg", "place": "Bonn", "system": "beton", "count": "18", **extra})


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
    assert "Bonn · Beton" in t and t.count("Noch kein Plan") == 18
    assert "0 von 18 Bahnen mit Plan" in admin.get(P + "/")
    for bad in ({"name": " "}, {"system": "x"}, {"count": "0"}, {"count": "37"}, {"count": "abc"}):
        assert 'class="note error"' in course(admin, **bad), bad
    assert sql("SELECT count(*) AS n FROM courses")[0]["n"] == 1
    form = {"name": "Godesberg", "system": "beton"}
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
    course(admin)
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
    course(admin)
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


def test_vogelheim(admin, sql):
    t = admin.post(P + "/vogelheim")
    assert "Cobigolf Essen-Vogelheim" in t and t.count('class="sign"') == 18 and "Kastenpass" in t and "OpenStreetMap" in t and "Blau-Gold" in t
    t = admin.get(P + "/1/bahn/9")
    assert "TDI glatt, mg\u00a0V2" in t and "schraeg_09.webp" in t and t.count('class="run"') == 2 and "bahn_09.svg" in t
    r = sql("SELECT runs FROM lanes WHERE nr = 9")[0]["runs"][1]
    assert abs(r["p"][-1][0] - (63.79 + .6) * 1000 / 77.44) < .1                              # endet im Loch
    r = admin.c.get(P + "/1/pdf")
    assert r.mimetype == "application/pdf" and r.data.startswith(b"%PDF") and "Pistenplan-Cobigolf-Essen-Vogelheim.pdf" in r.headers["Content-Disposition"]
    # Foto und zurück zum mitgelieferten Bild
    upload(admin, image((400, 400)), 9)
    assert "bahn_09.svg" not in admin.get(P + "/1/bahn/9")
    admin.post(P + "/1/bahn/9/foto", remove="1")
    assert "bahn_09.svg" in admin.get(P + "/1/bahn/9")


def test_vogelheim_from_file(admin, sql):
    from app.pistenplaene.plan import VOGELHEIM
    d = json.loads(json.dumps(VOGELHEIM["stand"]))
    d["titel"], d["bahnen"]["3"]["laeufe"][0]["baelle"] = "Mein Plan", "Eigener </script> Ball"
    html = '<html><script type="application/json" id="daten">\n' + json.dumps(d).replace("<", "\\u003c") + '\n</script><script id="x">1</script>'

    def send(text):
        return admin.c.post(P + "/vogelheim", data={"file": (io.BytesIO(text.encode()), "plan.html")}, headers=ORIGIN, follow_redirects=True).text
    assert "Mein Plan" in send(html)
    assert sql("SELECT runs FROM lanes WHERE nr = 3")[0]["runs"][0]["baelle"] == "Eigener </script> Ball"
    for bad in ("", "kein Plan", "{}", '{"bahnen": {}}', "[" * 100000):
        assert "keinen Pistenplan" in send(bad)
    assert sql("SELECT count(*) AS n FROM courses")[0]["n"] == 1


def test_pdf_with_difficult_content(admin, sql):
    from pypdf import PdfReader
    course(admin, name="Größe → ✓ 日本", count="5")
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
    from pathlib import Path
    from app import db
    sql("DROP SCHEMA public CASCADE")
    sql("CREATE SCHEMA public")
    for name in ("001_basis.sql", "002_pistenplaene.sql"):
        sql((db.MIGRATIONS / name).read_text(encoding="utf-8"))
    sql("CREATE TABLE migrations (name text PRIMARY KEY, at timestamptz NOT NULL DEFAULT now())")
    sql("INSERT INTO migrations (name) VALUES ('001_basis.sql'), ('002_pistenplaene.sql')")
    sql("INSERT INTO courses (name, system) VALUES ('Alt', 'beton')")
    old = [{"t": "f", "c": "s", "p": [[1, 2], [3, 4]]}, *LINE, {"t": "p", "c": "b", "p": [[7, 8]]}, {**LINE[0], "c": "b"}]
    sql("INSERT INTO lanes (course_id, nr, notes, drawing, photo, thumb, height, version) VALUES (1, 1, 'n', %s, 'foto', 'klein', 1500, 3), (1, 2, '', '[]', NULL, NULL, 2000, 1)", json.dumps(old))
    with app.extensions["pool"].connection() as c:
        db.migrate(c)
    a = sql("SELECT l.*, i.photo, i.height FROM lanes l LEFT JOIN plan_images i ON i.id = l.image_id ORDER BY nr")
    assert [e["t"] for e in a[0]["drawing"]] == ["f", "p"] and a[0]["photo"] == b"foto" and a[0]["height"] == 1500
    assert [(r["name"], r["farbe"], r["p"]) for r in a[0]["runs"]] == [("Lauf 1", "#D8000F", [[400, 1700, 1], [700, 1000, 1], [500, 480, 1]]), ("Lauf 2", "#007FD0", [[400, 1700, 1], [700, 1000, 1], [500, 480, 1]])]
    from app.pistenplaene.plan import clean_runs
    assert clean_runs(json.dumps(a[0]["runs"]), 1500)[0]["dauer"] == 5
    assert a[1]["runs"] == [] and a[1]["image_id"] is None
    assert [(v["nr"], v["notes"]) for v in sql("SELECT nr, notes FROM lane_versions")] == [(1, "n")]


def test_rights(admin, make, browser, sql):
    course(admin)
    upload(admin, image((400, 400)))
    b, uid = make("bob")
    edit = {"name": "X", "system": "beton", "count": "18"}
    img = f"/bild/{sql('SELECT id FROM plan_images')[0]['id']}"
    for p in ("/", "/1", "/1/bahn/1", "/1/pdf", img):
        b.get(P + p, 403)
    assert browser().c.get(P + img).status_code == 302
    gid = group(admin, sql, "G", [uid], pistenplaene="Lesen")
    for p in ("/", "/1", "/1/bahn/1", img):
        r = b.c.get(P + p)
        assert r.status_code == 200 and b"earbeiten" not in r.data and b"Anlage anlegen" not in r.data
    assert b.c.get(P + "/1/pdf").data.startswith(b"%PDF")
    for p in ("/neu", "/1/bahn/1/fassungen", "/1/lageplan"):
        b.get(P + p, 403)
    for p in ("/neu", "/1/bearbeiten", "/1/bahn/1/bearbeiten", "/1/bahn/1/foto", "/1/bahn/1/fassungen/1", "/1/lageplan", "/1/lageplan/bild", "/vogelheim", "/1/loeschen"):
        b.post(P + p, 403, **edit)
    role = sql("SELECT id FROM roles WHERE name = 'Bearbeiten'")[0]["id"]
    admin.post(f"/verwaltung/gruppen/{gid}", name="G", members=[uid], role_pistenplaene=role)
    b.post(P + "/1/bearbeiten", **edit)
    b.post(P + "/1/bahn/1/bearbeiten", version="2", notes="ok")
    b.post(P + "/1/loeschen", 403)
    b.get(P + "/1/bahn/1/fassungen")
    for p in ("/9", "/9/bearbeiten", "/1/bahn/99", "/1/bahn/99/bearbeiten", "/1/bahn/99999999", "/1/bahn/99/fassungen", "/9/pdf", "/9/lageplan"):
        admin.get(P + p, 404)
