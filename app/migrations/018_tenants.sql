-- Tenants: eigene Arbeitsbereiche neben dem bisherigen Bestand. Jede Zeile mit Besitzer gehört zu genau einem Bereich: tenant_id, NULL ist der bisherige.
-- app/db.py nennt den Bereich je Anfrage, nachdem app/tenants.py die Mitgliedschaft geprüft hat. In einem Tenant gilt der Modus „personal“: alles gehört allen Mitgliedern
CREATE TABLE tenants (
    id          int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        text NOT NULL CHECK (btrim(name) <> ''),
    description text NOT NULL DEFAULT '',
    creator_id  int REFERENCES users ON DELETE SET NULL,     -- wird gefragt, wenn es keine Mitglieder mehr gibt
    created     timestamptz NOT NULL DEFAULT now(),
    idle_since  timestamptz DEFAULT now(),                   -- Beginn der Frist bis zur Frage, ob der Tenant noch gebraucht wird; NULL ab zwei Mitgliedern
    asked_at    timestamptz,                                 -- gefragt; ohne Antwort folgt die Löschung
    CHECK (asked_at IS NULL OR idle_since IS NOT NULL)
);
CREATE INDEX tenants_creator ON tenants (creator_id);
CREATE TABLE tenant_members (
    tenant_id int NOT NULL REFERENCES tenants ON DELETE CASCADE,
    user_id   int NOT NULL REFERENCES users ON DELETE CASCADE,
    is_admin  boolean NOT NULL DEFAULT false,
    joined    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id)
);
CREATE INDEX tenant_members_user ON tenant_members (user_id);
CREATE TABLE tenant_invites (
    id         int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id  int NOT NULL REFERENCES tenants ON DELETE CASCADE,
    user_id    int NOT NULL REFERENCES users ON DELETE CASCADE,
    invited_by int REFERENCES users ON DELETE SET NULL,
    expires    timestamptz NOT NULL,
    UNIQUE (tenant_id, user_id)
);
CREATE INDEX tenant_invites_user ON tenant_invites (user_id);
CREATE INDEX tenant_invites_by ON tenant_invites (invited_by);
ALTER TABLE users ADD workspace int REFERENCES tenants ON DELETE SET NULL;      -- zuletzt gewählt

-- Gilt auch, wenn ein Konto gelöscht wird: Die Frist läuft nur mit höchstens einem Mitglied, und wer übrig ist, hat einen Admin
CREATE FUNCTION tenant_members_changed() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE t int := coalesce(NEW.tenant_id, OLD.tenant_id);
BEGIN
    IF TG_OP <> 'UPDATE' THEN
        IF (SELECT count(*) FROM tenant_members WHERE tenant_id = t) > 1 THEN UPDATE tenants SET idle_since = NULL, asked_at = NULL WHERE id = t AND idle_since IS NOT NULL;
        ELSE UPDATE tenants SET idle_since = now(), asked_at = NULL WHERE id = t; END IF;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tenant_members WHERE tenant_id = t AND is_admin) THEN
        UPDATE tenant_members SET is_admin = true WHERE tenant_id = t AND user_id = (SELECT user_id FROM tenant_members WHERE tenant_id = t ORDER BY joined, user_id LIMIT 1);
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER changed AFTER INSERT OR UPDATE OR DELETE ON tenant_members FOR EACH ROW EXECUTE FUNCTION tenant_members_changed();

CREATE FUNCTION app_tenant() RETURNS int LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.tenant', true), '')::int $$;
-- RESTRICTIVE: gilt zusätzlich zu allen anderen Regeln. Auch eigene und freigegebene Zeilen sind nur in ihrem Bereich sichtbar
CREATE PROCEDURE make_tenant(t regclass) LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE format('ALTER TABLE %s ADD tenant_id int DEFAULT app_tenant() REFERENCES tenants', t);
    EXECUTE format('CREATE INDEX ON %s (tenant_id)', t);
    EXECUTE format('CREATE POLICY tenant ON %s AS RESTRICTIVE USING (tenant_id IS NOT DISTINCT FROM app_tenant())', t);
END $$;
CALL make_tenant('venues');
CALL make_tenant('courses');
CALL make_tenant('tournaments');
CALL make_tenant('rounds');
CALL make_tenant('balls');
CALL make_tenant('ball_finishes');
CALL make_tenant('plan_images');
-- lanes und lane_versions folgen schon ihrem Plan, Teilnehmer waren für sich selbst immer sichtbar
CREATE POLICY tenant ON tournament_players AS RESTRICTIVE USING (EXISTS (SELECT 1 FROM tournaments WHERE id = tournament_id));

-- Tabellen neuer Module sind damit von selbst getrennt
CREATE OR REPLACE PROCEDURE make_owned(t regclass) LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE format('ALTER TABLE %s ADD owner_id int DEFAULT app_user() REFERENCES users ON DELETE SET NULL, ADD private boolean NOT NULL DEFAULT coalesce(app_shared(), false),
                    ADD CHECK (owner_id IS NOT NULL OR NOT private), ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE INDEX ON %s (owner_id)', t);
    EXECUTE format('CREATE POLICY own ON %s USING (app_sees(owner_id, private))', t);
    EXECUTE format('CREATE TRIGGER mark_private BEFORE UPDATE ON %s FOR EACH ROW EXECUTE FUNCTION mark_private()', t);
    CALL make_tenant(t);
END $$;

DROP INDEX venues_name, ball_finishes_name, tournaments_source;
CREATE UNIQUE INDEX venues_name ON venues (coalesce(tenant_id, 0), coalesce(owner_id, 0), private, lower(name), lower(place));
CREATE UNIQUE INDEX ball_finishes_name ON ball_finishes (coalesce(tenant_id, 0), coalesce(owner_id, 0), private, lower(name));
CREATE UNIQUE INDEX tournaments_source ON tournaments (coalesce(tenant_id, 0), coalesce(owner_id, 0), private, source, source_place) WHERE source <> '';
