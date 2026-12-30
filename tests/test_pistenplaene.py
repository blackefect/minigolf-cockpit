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


def test_drawing(admin, sql):
    course(admin)
    t = admin.post(P + "/1/bahn/2/bearbeiten", version="1", notes="Ball 1\r\nBande", drawing=json.dumps(LINE))
    assert "Bahn 2 gespeichert" in t and 'd="M400 1700L700 1000L500 480M' in t and "Ball 1\nBande" in t and "von Ada Admin" in t
    # Jemand anderes war schneller: nichts geht verloren, erneutes Speichern gilt
    t = admin.post(P + "/1/bahn/2/bearbeiten", version="1", notes="Mein Stand")
    assert "inzwischen geändert" in t and "Mein Stand" in t
    assert sql("SELECT notes, version FROM lanes WHERE nr = 2")[0] == {"notes": "Ball 1\nBande", "version": 2}
    assert "gespeichert" in admin.post(P + "/1/bahn/2/bearbeiten", version="2", notes="Mein Stand")


def test_bad_drawings(admin, sql):
    course(admin)
    bad = ["{", "5", "[5]", "null", '{"a":1}', '[{"t":"l","c":"r","p":[[1,2]]}]', '[{"t":"p","c":"r","p":[[1,2],[3,4]]}]', '[{"t":"x","c":"r","p":[[1,2],[3,4]]}]',
           '[{"t":"l","c":"\\" onload=","p":[[1,2],[3,4]]}]', '[{"t":"l","c":"r","p":[[1,"2"],[3,4]]}]', '[{"t":"p","c":"r","p":[[NaN,2]]}]', '[{"t":"p","c":"r","p":[[Infinity,2]]}]',
           '[{"t":["l"],"c":"r","p":[[1,2],[3,4]]}]', json.dumps(LINE * 301), "[" * 100000]
    for d in bad:
        assert 'class="note error"' in admin.post(P + "/1/bahn/1/bearbeiten", version="1", drawing=d), d[:60]
    assert sql("SELECT version FROM lanes WHERE nr = 1")[0]["version"] == 1
    admin.post(P + "/1/bahn/1/bearbeiten", version="1", drawing='[{"t":"p","c":"s","p":[[-5.4,99999]]}]')
    assert sql("SELECT drawing FROM lanes WHERE nr = 1")[0]["drawing"] == [{"t": "p", "c": "s", "p": [[0, 2000]]}]


def test_photo(admin, sql):
    course(admin)
    admin.post(P + "/1/bahn/1/bearbeiten", version="1", notes="Bleibt", drawing=json.dumps(LINE))
    exif = Image.Exif()
    exif[0x0112] = 6                                             # quer gespeichert, hochkant aufgenommen
    exif[0x010F] = "GEHEIME-KAMERA"
    assert "Foto gespeichert" in upload(admin, image((4000, 3000), exif=exif))
    row = sql("SELECT height, drawing, notes, photo FROM lanes WHERE nr = 1")[0]
    assert (row["height"], row["drawing"], row["notes"]) == (1333, [], "Bleibt")
    assert b"GEHEIME" not in row["photo"]
    r = admin.c.get(P + "/1/bahn/1/foto")
    assert r.mimetype == "image/jpeg" and Image.open(io.BytesIO(r.data)).size == (1200, 1600) and "private" in r.headers["Cache-Control"]
    assert max(Image.open(io.BytesIO(admin.c.get(P + "/1/bahn/1/foto?klein=1").data)).size) == 480
    assert "Foto gespeichert" in upload(admin, image((500, 400), "PNG", "RGBA"), 2)
    for data in (b"kein Bild", image()[:5000], image((100, 1000)), image((50, 50), "GIF")):
        assert 'class="note error"' in upload(admin, data, 3)
    assert "Datei zu groß" in upload(admin, b"x" * (21 * 1024 * 1024), 3, 413)
    admin.get(P + "/1/bahn/3/foto", 404)
    assert "Foto entfernt" in admin.post(P + "/1/bahn/1/foto/entfernen")
    assert sql("SELECT height, photo FROM lanes WHERE nr = 1")[0] == {"height": 2000, "photo": None}


def test_rights(admin, make, browser, sql):
    course(admin)
    upload(admin, image((400, 400)))
    b, uid = make("bob")
    edit = {"name": "X", "system": "beton", "count": "18"}
    for p in ("/", "/1", "/1/bahn/1", "/1/bahn/1/foto"):
        b.get(P + p, 403)
    assert browser().c.get(P + "/1/bahn/1/foto").status_code == 302
    gid = group(admin, sql, "G", [uid], pistenplaene="Lesen")
    for p in ("/", "/1", "/1/bahn/1", "/1/bahn/1/foto"):
        r = b.c.get(P + p)
        assert r.status_code == 200 and b"earbeiten" not in r.data and b"Anlage anlegen" not in r.data
    b.get(P + "/neu", 403)
    for p in ("/neu", "/1/bearbeiten", "/1/bahn/1/bearbeiten", "/1/bahn/1/foto", "/1/bahn/1/foto/entfernen", "/1/loeschen"):
        b.post(P + p, 403, **edit)
    role = sql("SELECT id FROM roles WHERE name = 'Bearbeiten'")[0]["id"]
    admin.post(f"/verwaltung/gruppen/{gid}", name="G", members=[uid], role_pistenplaene=role)
    b.post(P + "/1/bearbeiten", **edit)
    b.post(P + "/1/bahn/1/bearbeiten", version="2", notes="ok")
    b.post(P + "/1/loeschen", 403)
    for p in ("/9", "/9/bearbeiten", "/1/bahn/99", "/1/bahn/99/bearbeiten"):
        admin.get(P + p, 404)
