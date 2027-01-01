-- Module je Tenant ausschalten, Termine mit Rückmeldungen und die Inbox
ALTER TABLE tenants ADD modules_off text[] NOT NULL DEFAULT '{}';            -- Schlüssel aus access.MODULES; so sind neue Module von selbst an

-- Termine gibt es nur in Tenants: Gefragt sind deren Mitglieder. Die Inbox zeigt sie über alle meine Tenants, deshalb zählt hier die Mitgliedschaft
-- und nicht der Arbeitsbereich der Anfrage; app/termine.py schränkt seine Seiten selbst auf ihn ein
CREATE TABLE events (
    id         int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id  int NOT NULL DEFAULT app_tenant() REFERENCES tenants ON DELETE CASCADE,
    created_by int DEFAULT app_user() REFERENCES users ON DELETE SET NULL,
    kind       text NOT NULL CHECK (kind IN ('training', 'turnier')),
    title      text NOT NULL CHECK (btrim(title) <> ''),
    day        date NOT NULL,
    last_day   date NOT NULL,
    starts     time,
    place      text NOT NULL DEFAULT '',
    notes      text NOT NULL DEFAULT '',
    reply_by   date,
    cancelled  boolean NOT NULL DEFAULT false,
    CHECK (last_day >= day),
    CHECK (reply_by <= day)
);
CREATE INDEX events_tenant ON events (tenant_id, last_day);
CREATE INDEX events_created_by ON events (created_by);
CREATE TABLE event_replies (
    event_id int NOT NULL REFERENCES events ON DELETE CASCADE,
    user_id  int NOT NULL DEFAULT app_user() REFERENCES users ON DELETE CASCADE,
    answer   text NOT NULL CHECK (answer IN ('ja', 'vielleicht', 'nein')),
    note     text NOT NULL DEFAULT '',
    at       timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (event_id, user_id)
);
CREATE INDEX event_replies_user ON event_replies (user_id);
ALTER TABLE events ENABLE ROW LEVEL SECURITY;
ALTER TABLE event_replies ENABLE ROW LEVEL SECURITY;
CREATE POLICY member ON events USING (EXISTS (SELECT 1 FROM tenant_members m WHERE m.tenant_id = events.tenant_id AND m.user_id = app_user()));
-- Antworten nur für sich selbst; löschen dürfen alle Mitglieder, denn ein verschobener Termin fragt neu
CREATE POLICY member ON event_replies USING (EXISTS (SELECT 1 FROM events WHERE id = event_id)) WITH CHECK (user_id = app_user() AND EXISTS (SELECT 1 FROM events WHERE id = event_id));

-- Inbox, Reiter „Änderungen“: eine Zeile je Empfänger. Einladungen und Termine liest die Inbox aus deren Tabellen
CREATE TABLE notices (
    id        int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id   int NOT NULL REFERENCES users ON DELETE CASCADE,
    tenant_id int REFERENCES tenants ON DELETE CASCADE,
    key       text NOT NULL DEFAULT '',              -- gleicher Schlüssel: Solange die alte ungelesen ist, ersetzt die neue Nachricht sie
    text      text NOT NULL,
    path      text NOT NULL DEFAULT '',
    created   timestamptz NOT NULL DEFAULT now(),
    read_at   timestamptz
);
CREATE INDEX notices_user ON notices (user_id, created DESC);
CREATE INDEX notices_tenant ON notices (tenant_id);
CREATE UNIQUE INDEX notices_key ON notices (user_id, key) WHERE read_at IS NULL AND key <> '';
ALTER TABLE notices ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON notices USING (user_id = app_user());
