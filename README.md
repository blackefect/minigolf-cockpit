# Minigolf-Cockpit

Web-App für den Minigolfverein. Dies ist die Grundlage: Konten, Rechte, Einstellungen und ein einheitliches Design. Fachliche Funktionen kommen als Module dazu; das erste sind die Pistenpläne.

## Starten

Nötig ist nur Docker mit Compose.

    ./init-env.sh                    # legt .env mit zufälligen Geheimnissen an
    docker compose up -d --build
    grep SETUP_CODE .env             # Code für die Einrichtung

Dann `http://<server>:8080` öffnen und das Administratorkonto anlegen. Aktualisieren: neuen Stand holen und `docker compose up -d --build`; Änderungen an der Datenbank laufen beim Start.

`.env` gut aufheben: Ohne `SECRET_KEY` muss das SMTP-Passwort neu eingegeben werden. Hinter einem HTTPS-Proxy `TRUST_PROXY=1` setzen (nur dann, sonst ließe sich die Absenderadresse fälschen).

## Konten

| Art | Entsteht durch | Passwort |
|---|---|---|
| Lokal | Verwaltung → Konto anlegen | Startpasswort, beim ersten Anmelden zu ändern |
| Eingeladen | Verwaltung → Per E-Mail einladen | setzt die Person über den Link |
| Registriert | Seite „Registrieren“, wenn erlaubt | setzt die Person über den Link; danach auf Wunsch Freischaltung |

Einladung, Registrierung und „Passwort vergessen“ brauchen den E-Mail-Versand: Verwaltung → E-Mail.

## Rechte

- **Rolle**: Bündel aus Ansehen, Anlegen, Bearbeiten, Löschen.
- **Gruppe**: hat Mitglieder und bekommt je **Modul** eine Rolle. Rechte aus mehreren Gruppen gelten zusammen.
- **Administrator**: darf alles, auch Einstellungen, Gruppen und Rollen.

Wer in der Benutzerverwaltung bearbeiten darf, kann fremde Passwörter neu setzen, außer die von Administratoren. Diese Rolle also nur an Vertraute geben.

## Pistenpläne

Eine Anlage hat 1 bis 36 Bahnen, und jede Bahn hat genau einen Plan, den alle gemeinsam nutzen: ein Foto oder die einfache Bahnform, darauf Spiellinien, Freihandstriche und Punkte, dazu Hinweise als Text. Fotos werden verkleinert, von Metadaten befreit und in der Datenbank gespeichert.

## Neues Modul

1. In `app/access.py` in `MODULES` eintragen.
2. Datei nach dem Muster von `app/pistenplaene.py` anlegen, jede Seite mit `@requires("modul", "aktion")` schützen und in `app/__init__.py` registrieren.
3. Tabellen in eine neue Datei `app/migrations/NNN_name.sql`. Vorhandene Dateien nie ändern.
4. Seiten aus den Bausteinen bauen: `docs/DESIGN.md`.

## Tests

    docker compose -f compose.test.yaml up --build --abort-on-container-exit --exit-code-from test
    docker compose -f compose.test.yaml down -v

`tests/browser.py` prüft im echten Browser gegen eine frische, noch nicht eingerichtete Umgebung (Variablen `URL`, `CODE`, `ENG=chromium|webkit`).
