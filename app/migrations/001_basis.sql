-- Konten, Anmeldung, Einstellungen, Rechte
CREATE TABLE users (
    id            int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name          text NOT NULL CHECK (btrim(name) <> ''),
    username      text CHECK (username ~ '^[a-z0-9][a-z0-9._-]{2,39}$'),        -- lokales Konto
    email         text CHECK (email = lower(email) AND email LIKE '%_@_%'),
    password_hash text,
    -- invited: noch kein Passwort gesetzt, waiting: wartet auf Freischaltung
    status        text NOT NULL DEFAULT 'active' CHECK (status IN ('invited', 'waiting', 'active', 'locked')),
    origin        text NOT NULL CHECK (origin IN ('setup', 'local', 'invite', 'registration')),
    is_admin      boolean NOT NULL DEFAULT false,
    must_change   boolean NOT NULL DEFAULT false,                               -- Startpasswort beim ersten Anmelden ändern
    created       timestamptz NOT NULL DEFAULT now(),
    last_login    timestamptz,
    CHECK (username IS NOT NULL OR email IS NOT NULL)
);
CREATE UNIQUE INDEX users_username ON users (username);
CREATE UNIQUE INDEX users_email ON users (email);

-- Sitzungen und Links aus E-Mails: gespeichert ist nur der Hash
CREATE TABLE sessions (
    token_hash text PRIMARY KEY,
    user_id    int NOT NULL REFERENCES users ON DELETE CASCADE,
    seen       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX sessions_user ON sessions (user_id);
CREATE TABLE password_links (
    token_hash text PRIMARY KEY,
    user_id    int NOT NULL REFERENCES users ON DELETE CASCADE,
    expires    timestamptz NOT NULL
);
CREATE INDEX password_links_user ON password_links (user_id);
CREATE TABLE attempts (key text NOT NULL, at timestamptz NOT NULL DEFAULT now());
CREATE INDEX attempts_key ON attempts (key, at);

CREATE TABLE settings (key text PRIMARY KEY, value jsonb NOT NULL);

-- Rechte: Eine Rolle bündelt Aktionen. Eine Gruppe bekommt je Modul höchstens eine Rolle; Module stehen in access.py
CREATE TABLE roles (
    id          int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        text NOT NULL CHECK (btrim(name) <> ''),
    description text NOT NULL DEFAULT '',
    actions     text[] NOT NULL CHECK (actions <@ ARRAY['ansehen', 'anlegen', 'bearbeiten', 'loeschen'] AND 'ansehen' = ANY (actions))
);
CREATE UNIQUE INDEX roles_name ON roles (lower(name));
CREATE TABLE groups (
    id          int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        text NOT NULL CHECK (btrim(name) <> ''),
    description text NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX groups_name ON groups (lower(name));
CREATE TABLE group_members (
    group_id int NOT NULL REFERENCES groups ON DELETE CASCADE,
    user_id  int NOT NULL REFERENCES users ON DELETE CASCADE,
    PRIMARY KEY (group_id, user_id)
);
CREATE INDEX group_members_user ON group_members (user_id);
CREATE TABLE group_roles (
    group_id int NOT NULL REFERENCES groups ON DELETE CASCADE,
    module   text NOT NULL,
    role_id  int NOT NULL REFERENCES roles ON DELETE RESTRICT,
    PRIMARY KEY (group_id, module)
);
CREATE INDEX group_roles_role ON group_roles (role_id);

INSERT INTO roles (name, description, actions) VALUES
    ('Lesen', 'Nur ansehen', '{ansehen}'),
    ('Bearbeiten', 'Ansehen, anlegen und bearbeiten', '{ansehen,anlegen,bearbeiten}'),
    ('Verwalten', 'Alles, auch löschen', '{ansehen,anlegen,bearbeiten,loeschen}');
INSERT INTO groups (name, description) VALUES ('Mitglieder', 'Neue Konten aus der Registrierung');
INSERT INTO group_roles SELECT g.id, 'pistenplaene', r.id FROM groups g, roles r WHERE r.name = 'Lesen';
INSERT INTO settings SELECT 'default_group', to_jsonb(id) FROM groups;
