import os
import re
import time

import psycopg
import pytest
from aiosmtpd.controller import Controller

import app as cockpit

ORIGIN = {"Origin": "http://localhost"}
PW = "ein-gutes-passwort"


class Inbox:
    def __init__(self):
        self.mails = []

    async def handle_DATA(self, server, session, envelope):
        import email
        import email.policy
        m = email.message_from_bytes(envelope.content, policy=email.policy.default)
        self.mails.append({"to": envelope.rcpt_tos[0], "subject": str(m["Subject"]), "from": str(m["From"]), "text": m.get_content()})
        return "250 OK"

    def wait(self, n=1):
        end = time.time() + 5
        while len(self.mails) < n and time.time() < end:
            time.sleep(.02)
        assert len(self.mails) == n, self.mails
        return self.mails[-1]

    def link(self, n=1):
        return re.search(r"http://localhost(/passwort/\S+)", self.wait(n)["text"])[1]


@pytest.fixture
def app():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE")
        c.execute("CREATE SCHEMA public")
    a = cockpit.create_app()
    yield a
    a.extensions["pool"].close()


@pytest.fixture
def sql(app):
    def run(q, *args):
        with app.extensions["pool"].connection() as c:
            cur = c.execute(q, args or None)
            return cur.fetchall() if cur.description else None
    return run


class Browser:
    """Ein Browser: folgt Weiterleitungen und schickt wie ein echter die Herkunft mit."""
    def __init__(self, app):
        self.c = app.test_client()

    def get(self, path, status=200):
        r = self.c.get(path, follow_redirects=True)
        assert r.status_code == status, (path, r.status_code, r.text[:3000])
        return r.text

    def post(self, path, status=200, **data):
        r = self.c.post(path, data=data, headers=ORIGIN, follow_redirects=True)
        assert r.status_code == status, (path, r.status_code, r.text[:3000])
        return r.text

    def login(self, ident, password=PW):
        return self.post("/anmelden", ident=ident, password=password)


@pytest.fixture
def browser(app):
    return lambda: Browser(app)


@pytest.fixture
def admin(browser):
    b = browser()
    b.post("/einrichten", code="setup-test", name="Ada Admin", username="ada", password=PW, repeat=PW)
    return b


@pytest.fixture
def make(admin, browser, sql):
    """Lokales Konto mit eigenem Passwort anlegen; liefert (Browser, ID)."""
    def run(username, **extra):
        admin.post("/verwaltung/benutzer/neu", kind="lokal", name=username.title(), username=username, password="start-passwort", **extra)
        b = browser()
        b.login(username, "start-passwort")
        b.post("/konto/passwort", current="start-passwort", password=PW, repeat=PW)
        return b, sql("SELECT id FROM users WHERE username = %s", username)[0]["id"]
    return run


@pytest.fixture
def inbox(admin):
    box = Inbox()
    ctl = Controller(box, hostname="127.0.0.1", port=0)
    ctl.port = 18025
    ctl.start()
    admin.post("/verwaltung/e-mail", smtp_host="127.0.0.1", smtp_port="18025", smtp_security="none", mail_from="cockpit@example.org", mail_name="Verein")
    yield box
    ctl.stop()
