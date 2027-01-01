"""Datenbank: eine Verbindung je Anfrage, eine Transaktion je Anfrage; Migrationen beim Start.

Anfragen laufen als Rolle cockpit_app, für die die Zugriffsregeln der Tabellen gelten (migrations/015_betriebsmodus.sql). scope() nennt der Datenbank
Nutzer, Betriebsmodus und Arbeitsbereich; vorher und nach einem Rollback ist in Tabellen mit Besitzer nichts sichtbar."""
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, g
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

MIGRATIONS = Path(__file__).parent / "migrations"


def init(app, url):
    pool = ConnectionPool(url, min_size=1, max_size=10, timeout=10, open=True, check=ConnectionPool.check_connection, reset=forget,
                          kwargs={"row_factory": dict_row})
    app.extensions["pool"] = pool
    with pool.connection(timeout=30) as conn:
        migrate(conn)

    @app.after_request
    def commit(response):
        if "db" in g:                       # Fehlerseiten speichern nichts
            g.db.commit() if response.status_code < 400 else g.db.rollback()
        return response

    @app.teardown_appcontext
    def release(_):
        conn = g.pop("db", None)
        if conn is not None:
            pool.putconn(conn)              # rollt zurück, was noch offen ist


def migrate(conn):
    """Neue Dateien aus migrations/ in der Reihenfolge ihrer Namen ausführen, jede genau einmal."""
    conn.execute("SELECT pg_advisory_xact_lock(4711)")
    conn.execute("CREATE TABLE IF NOT EXISTS migrations (name text PRIMARY KEY, at timestamptz NOT NULL DEFAULT now())")
    done = {r["name"] for r in conn.execute("SELECT name FROM migrations")}
    for f in sorted(MIGRATIONS.glob("*.sql")):
        if f.name not in done:
            conn.execute(f.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO migrations (name) VALUES (%s)", (f.name,))
    # Rollen gehören nicht zur Datenbank und fehlen in Sicherungen, deshalb bei jedem Start
    if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'cockpit_app'").fetchone():
        conn.execute("CREATE ROLE cockpit_app NOLOGIN")
    conn.execute("GRANT USAGE ON SCHEMA public TO cockpit_app; GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO cockpit_app")


def forget(conn):
    """Die Verbindung geht ohne Nutzer und Rolle in den Pool zurück."""
    conn.execute("RESET ALL; RESET ROLE")
    conn.commit()


def conn():
    if "db" not in g:
        g.db = current_app.extensions["pool"].getconn()
        g.db.execute("SET ROLE cockpit_app")
        g.db.commit()
    return g.db


def scope(user_id, mode, tenant_id=None):
    run("SELECT set_config('app.user', %s, false), set_config('app.mode', %s, false), set_config('app.tenant', %s, false)", (str(user_id or ""), mode, str(tenant_id or "")))


@contextmanager
def unscoped():
    """Ohne Zugriffsregeln, nur für Aufgaben der App selbst: nie das Ergebnis einer solchen Abfrage Nutzern zeigen."""
    nested = value("SELECT current_user") != "cockpit_app"
    run("RESET ROLE")
    yield                                   # nach einem Datenbankfehler setzt das Rollback der Anfrage die Rolle zurück
    if not nested:
        run("SET ROLE cockpit_app")


def run(sql, args=()):
    return conn().execute(sql, args)


def rows(sql, args=()):
    return run(sql, args).fetchall()


def row(sql, args=()):
    return run(sql, args).fetchone()


def value(sql, args=()):
    r = row(sql, args)
    return next(iter(r.values())) if r else None


def clone(table, iid, **changed):
    """Zeile kopieren, mit den genannten Änderungen. Besitzer und Arbeitsbereich der Kopie setzt die Datenbank wie bei jeder neuen Zeile. Liefert ihre ID."""
    same = [r["attname"] for r in rows("SELECT attname FROM pg_attribute WHERE attrelid = %s::regclass AND attnum > 0 AND NOT attisdropped AND attname <> ALL(%s)",
                                       (table, ["id", "owner_id", "private", "tenant_id", "created", *changed]))]
    return value(f"INSERT INTO {table} ({', '.join([*same, *changed])}) SELECT {', '.join([*same, *('%s' for _ in changed)])} FROM {table} WHERE id = %s RETURNING id", (*changed.values(), iid))
