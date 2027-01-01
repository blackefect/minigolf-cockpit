"""Einstellungen aus der Oberfläche (Tabelle settings). Das SMTP-Passwort liegt verschlüsselt in der Datenbank."""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from flask import current_app, g
from psycopg.types.json import Jsonb

import app.db as db

DEFAULTS = {
    "app_name": "Minigolf-Cockpit", "base_url": "", "mode": "personal",
    "registration": False, "approval": True, "default_group": None,
    "smtp_host": "", "smtp_port": 587, "smtp_security": "starttls", "smtp_user": "", "smtp_password": "",
    "mail_from": "", "mail_name": "",
    "mail_log": None,           # letzte Test-E-Mail: at, to, lines
}


def all():
    if "settings" not in g:
        g.settings = {**DEFAULTS, **{r["key"]: r["value"] for r in db.rows("SELECT key, value FROM settings")}}
    return g.settings


def get(key):
    return all()[key]


def save(**values):
    for k, v in values.items():
        assert k in DEFAULTS
        db.run("INSERT INTO settings VALUES (%s, %s) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", (k, Jsonb(v)))
    g.pop("settings", None)


def mail_ready():
    s = all()
    return bool(s["smtp_host"] and s["mail_from"] and s["base_url"])


def registration_open():
    return get("registration") and mail_ready()


def _fernet():
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"smtp:" + current_app.config["SECRET_KEY"].encode()).digest()))


def encrypt(text):
    return _fernet().encrypt(text.encode()).decode() if text else ""


def decrypt(text):
    try:
        return _fernet().decrypt(text.encode()).decode() if text else ""
    except InvalidToken:            # SECRET_KEY wurde geändert: Passwort neu eingeben
        return ""
