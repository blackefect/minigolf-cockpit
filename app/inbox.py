"""Inbox jedes Kontos: Änderungen (Tabelle notices), Einladungen in Tenants und Terminabfragen. Sie gilt über alle Arbeitsbereiche hinweg.

Module melden Änderungen mit news() an die anderen Mitglieder des Tenants, tell() schreibt an bestimmte Konten."""
from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from app import db
from app.access import login_required

bp = Blueprint("inbox", __name__, url_prefix="/inbox")

TABS = {"aenderungen": "Änderungen", "einladungen": "Einladungen", "termine": "Termine"}
KEEP = "90 days"
# Nachrichten aus einem Tenant sieht nur, wer noch dazugehört
VISIBLE = "user_id = %(me)s AND (tenant_id IS NULL OR EXISTS (SELECT 1 FROM tenant_members m WHERE m.tenant_id = notices.tenant_id AND m.user_id = %(me)s))"


def tell(users, text, path="", key="", tenant_id=None):
    """Nachricht an Konten, nie an mich selbst. path ist eine Adresse dieser App, samt Arbeitsbereich."""
    users = [u for u in users if u and u != g.user["id"]]
    if users:
        with db.unscoped():
            db.run("""INSERT INTO notices (user_id, tenant_id, key, text, path) SELECT u, %s, %s, %s, %s FROM unnest(%s::int[]) u
                      ON CONFLICT (user_id, key) WHERE read_at IS NULL AND key <> '' DO UPDATE SET text = EXCLUDED.text, path = EXCLUDED.path, created = now()""", (tenant_id, key, text, path, users))


def tell_members(tid, text, path="", key=""):
    """Allen anderen Mitgliedern eines Tenants: „Eva hat …“."""
    tell([r["user_id"] for r in db.rows("SELECT user_id FROM tenant_members WHERE tenant_id = %s", (tid,))], f"{g.user['name']} {text}", path, key, tid)


def news(text, path="", key=""):
    """Etwas hat sich im jetzigen Tenant geändert. Außerhalb der Tenants meldet die App nichts."""
    if g.tenant:
        tell_members(g.tenant["id"], text, path, key)


def open_items():
    """{Reiter: Zahl}, was noch ungelesen ist oder eine Antwort braucht."""
    from app import tenants, termine
    if "inbox" not in g:
        w = tenants.overview()
        g.inbox = {"aenderungen": db.value(f"SELECT count(*) FROM notices WHERE read_at IS NULL AND {VISIBLE}", {"me": g.user["id"]}) + len(w["questions"]),
                   "einladungen": len(w["invites"]), "termine": termine.waiting()}
    return g.inbox


@bp.get("/", defaults={"tab": None})
@bp.get("/<tab>")
@login_required
def index(tab):
    """Ohne Reiter der erste, in dem etwas offen ist. Gezeigte Nachrichten gelten als gelesen."""
    from app import termine
    counts = open_items()
    if tab is None:
        tab = next((t for t in TABS if counts[t]), "aenderungen")
    if tab not in TABS:
        abort(404)
    me, notices = {"me": g.user["id"]}, []
    if tab == "aenderungen":
        db.run(f"DELETE FROM notices WHERE user_id = %(me)s AND created < now() - interval '{KEEP}'", me)
        notices = db.rows(f"SELECT notices.*, (SELECT name FROM tenants WHERE id = tenant_id) AS tenant FROM notices WHERE {VISIBLE} ORDER BY created DESC, id DESC LIMIT 100", me)
        db.run("UPDATE notices SET read_at = now() WHERE read_at IS NULL AND id = ANY(%s)", ([n["id"] for n in notices],))
        del g.inbox
    return render_template("inbox/index.html", tab=tab, TABS=TABS, notices=notices, events=termine.mine() if tab == "termine" else [])


@bp.post("/termine/<int:eid>")
@login_required
def reply(eid):
    from app import termine
    termine.reply(eid, request.form)
    return redirect(url_for(".index", tab="termine"))
