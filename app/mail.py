"""E-Mails über den in der Oberfläche eingestellten SMTP-Server."""
import smtplib
import ssl
import threading
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from flask import current_app

import app.settings as settings

TIMEOUT = 10


class MailError(Exception):
    """Versand fehlgeschlagen; der Text ist für die Oberfläche gedacht."""


def _config():
    s = settings.all()
    if not settings.mail_ready():
        raise MailError("Der E-Mail-Versand ist noch nicht eingerichtet.")
    return {**s, "password": settings.decrypt(s["smtp_password"])}


def _send(c, to, subject, body):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = formataddr((c["mail_name"] or c["app_name"], c["mail_from"])), to, f"{subject} – {c['app_name']}"
    m["Date"], m["Message-ID"] = formatdate(localtime=True), make_msgid(domain=c["mail_from"].split("@")[-1])
    m.set_content(body + f"\n\n--\n{c['app_name']}\n{c['base_url']}\n")
    try:
        if c["smtp_security"] == "tls":
            server = smtplib.SMTP_SSL(c["smtp_host"], c["smtp_port"], timeout=TIMEOUT, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(c["smtp_host"], c["smtp_port"], timeout=TIMEOUT)
        with server:
            if c["smtp_security"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if c["smtp_user"]:
                server.login(c["smtp_user"], c["password"])
            server.send_message(m)
    except smtplib.SMTPAuthenticationError:
        raise MailError("Der Mailserver lehnt Benutzername oder Passwort ab.")
    except smtplib.SMTPRecipientsRefused:
        raise MailError("Der Mailserver lehnt die Empfängeradresse ab.")
    except smtplib.SMTPSenderRefused:
        raise MailError("Der Mailserver lehnt die Absenderadresse ab.")
    except ssl.SSLError as e:
        raise MailError(f"Die verschlüsselte Verbindung kam nicht zustande ({e.reason or e}). Passen Port und Verschlüsselung zusammen?")
    except smtplib.SMTPNotSupportedError as e:
        raise MailError(f"Der Mailserver unterstützt das nicht: {e}")
    except (OSError, smtplib.SMTPException, UnicodeError) as e:
        raise MailError(f"Der Mailserver ist nicht erreichbar oder antwortet nicht richtig ({e}).")


def send(to, subject, body):
    _send(_config(), to, subject, body)


def send_later(to, subject, body):
    """Im Hintergrund: Die Antwortzeit verrät so nicht, ob es zu einer Adresse ein Konto gibt."""
    try:
        c = _config()
    except MailError:
        return
    log = current_app.logger

    def job():
        try:
            _send(c, to, subject, body)
        except MailError as e:
            log.warning("E-Mail nicht gesendet: %s", e)
    threading.Thread(target=job, daemon=True).start()
