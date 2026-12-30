"""Datenbank: eine Verbindung je Anfrage, eine Transaktion je Anfrage; Migrationen beim Start."""
from pathlib import Path

from flask import current_app, g
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

MIGRATIONS = Path(__file__).parent / "migrations"


def init(app, url):
    pool = ConnectionPool(url, min_size=1, max_size=10, timeout=10, open=True, check=ConnectionPool.check_connection,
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


def conn():
    if "db" not in g:
        g.db = current_app.extensions["pool"].getconn()
    return g.db


def run(sql, args=()):
    return conn().execute(sql, args)


def rows(sql, args=()):
    return run(sql, args).fetchall()


def row(sql, args=()):
    return run(sql, args).fetchone()


def value(sql, args=()):
    r = row(sql, args)
    return next(iter(r.values())) if r else None
