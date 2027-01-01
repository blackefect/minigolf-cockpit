-- Betriebsmodus: Jeder Eintrag bekommt einen Besitzer (owner_id), und die Datenbank selbst zeigt jedem nur, was er sehen darf (Row Level Security).
-- app/db.py nennt ihr je Anfrage Nutzer und Modus. Ohne diese Angaben ist nichts sichtbar. Migrationen laufen als Superuser und sehen alles.
--   Personal Mode: alle Einträge gemeinsam, außer den privaten anderer (private: im Shared Mode entstanden oder geändert)
--   Shared Mode:   nur die eigenen
CREATE FUNCTION app_user() RETURNS int LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.user', true), '')::int $$;
CREATE FUNCTION app_shared() RETURNS boolean LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('app.mode', true), '') = 'shared' $$;
CREATE FUNCTION app_sees(owner int, private boolean) RETURNS boolean LANGUAGE sql STABLE AS $$ SELECT owner = app_user() OR (NOT private AND NOT app_shared()) $$;

-- Inhalt einer Zeile ohne das, was beim Mitspielen anderer von selbst mitwächst
CREATE FUNCTION row_content(r jsonb) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$ SELECT r - '{owner_id,private,rounds,end_on,source,source_place}'::text[] $$;

CREATE FUNCTION mark_private() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF app_shared() AND row_content(to_jsonb(NEW)) <> row_content(to_jsonb(OLD)) THEN NEW.private := true; END IF;
    RETURN NEW;
END $$;

-- Für jede Tabelle, deren Zeilen einem Nutzer gehören. Abfragen und INSERTs der Module bleiben, wie sie sind
CREATE PROCEDURE make_owned(t regclass) LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE format('ALTER TABLE %s ADD owner_id int DEFAULT app_user() REFERENCES users ON DELETE SET NULL, ADD private boolean NOT NULL DEFAULT coalesce(app_shared(), false),
                    ADD CHECK (owner_id IS NOT NULL OR NOT private), ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE INDEX ON %s (owner_id)', t);
    EXECUTE format('CREATE POLICY own ON %s USING (app_sees(owner_id, private))', t);
    EXECUTE format('CREATE TRIGGER mark_private BEFORE UPDATE ON %s FOR EACH ROW EXECUTE FUNCTION mark_private()', t);
END $$;
CALL make_owned('venues');
CALL make_owned('courses');
CALL make_owned('tournaments');
CALL make_owned('rounds');
CALL make_owned('balls');
CALL make_owned('ball_finishes');
UPDATE rounds SET owner_id = player_id;

-- Eindeutig sind Namen nur noch je Besitzer, sonst verriete eine Fehlermeldung fremde Einträge
DROP INDEX venues_name, ball_finishes_name, tournaments_source;
CREATE UNIQUE INDEX venues_name ON venues (coalesce(owner_id, 0), private, lower(name), lower(place));
CREATE UNIQUE INDEX ball_finishes_name ON ball_finishes (coalesce(owner_id, 0), private, lower(name));
CREATE UNIQUE INDEX tournaments_source ON tournaments (coalesce(owner_id, 0), private, source, source_place) WHERE source <> '';

-- Woran eigene Einträge hängen, bleibt lesbar, auch wenn es jemand anderes angelegt hat: sonst verschwänden beim Wechsel eigene Runden mit
CREATE FUNCTION uses_tournament(t int) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT EXISTS (SELECT 1 FROM rounds WHERE tournament_id = t AND owner_id = app_user()) OR EXISTS (SELECT 1 FROM tournament_players WHERE tournament_id = t AND player_id = app_user()) $$;
CREATE FUNCTION uses_venue(v int) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT EXISTS (SELECT 1 FROM courses WHERE venue_id = v AND owner_id = app_user()) OR EXISTS (SELECT 1 FROM rounds WHERE venue_id = v AND owner_id = app_user())
        OR EXISTS (SELECT 1 FROM tournaments WHERE venue_id = v AND (owner_id = app_user() OR uses_tournament(id))) $$;
CREATE POLICY used ON venues FOR SELECT USING (uses_venue(id));
CREATE POLICY used ON tournaments FOR SELECT USING (uses_tournament(id));

-- Lackierungen: Im Personal Mode angelegte und die mitgelieferten gehören niemandem und stehen allen zur Auswahl
ALTER TABLE ball_finishes ALTER owner_id SET DEFAULT CASE WHEN app_shared() THEN app_user() END;
CREATE POLICY used ON ball_finishes FOR SELECT USING (owner_id IS NULL OR EXISTS (SELECT 1 FROM balls WHERE finish_id = ball_finishes.id));

-- Was an einem Eintrag hängt, folgt ihm
ALTER TABLE lanes ENABLE ROW LEVEL SECURITY;
ALTER TABLE lane_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE tournament_players ENABLE ROW LEVEL SECURITY;
ALTER TABLE plan_images ADD owner_id int DEFAULT app_user() REFERENCES users ON DELETE SET NULL, ENABLE ROW LEVEL SECURITY;
CREATE INDEX plan_images_owner ON plan_images (owner_id);
CREATE POLICY own ON lanes USING (EXISTS (SELECT 1 FROM courses WHERE id = course_id));
CREATE POLICY own ON lane_versions USING (EXISTS (SELECT 1 FROM courses WHERE id = course_id));
CREATE POLICY own ON tournament_players USING (player_id = app_user() OR (NOT app_shared() AND EXISTS (SELECT 1 FROM tournaments WHERE id = tournament_id)));
CREATE POLICY own ON plan_images USING (owner_id = app_user() OR EXISTS (SELECT 1 FROM courses WHERE map_id = plan_images.id) OR EXISTS (SELECT 1 FROM lanes WHERE image_id = plan_images.id)
                                        OR EXISTS (SELECT 1 FROM lane_versions WHERE image_id = plan_images.id));
CREATE FUNCTION mark_course_private() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF app_shared() THEN UPDATE courses SET private = true WHERE id = coalesce(NEW.course_id, OLD.course_id) AND NOT private; END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER mark_course_private AFTER INSERT OR UPDATE OR DELETE ON lanes FOR EACH ROW EXECUTE FUNCTION mark_course_private();

-- Hängen für den Nutzer unsichtbare Einträge anderer daran, bleibt eine Anlage oder ein Turnier, wie es ist
CREATE FUNCTION keep_used() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE used boolean;
BEGIN
    IF app_shared() IS NULL THEN RETURN coalesce(NEW, OLD); END IF;
    IF TG_OP = 'UPDATE' THEN
        IF row_content(to_jsonb(NEW)) = row_content(to_jsonb(OLD))
           AND coalesce((to_jsonb(NEW) ->> 'rounds')::int >= (to_jsonb(OLD) ->> 'rounds')::int AND (to_jsonb(NEW) ->> 'end_on')::date >= (to_jsonb(OLD) ->> 'end_on')::date, true) THEN RETURN NEW; END IF;
    END IF;
    IF TG_TABLE_NAME = 'venues' THEN
        used := EXISTS (SELECT 1 FROM courses WHERE venue_id = OLD.id AND NOT coalesce(app_sees(owner_id, private), false)) OR EXISTS (SELECT 1 FROM rounds WHERE venue_id = OLD.id AND NOT coalesce(app_sees(owner_id, private), false))
             OR EXISTS (SELECT 1 FROM tournaments WHERE venue_id = OLD.id AND NOT coalesce(app_sees(owner_id, private), false));
    ELSE
        used := EXISTS (SELECT 1 FROM rounds WHERE tournament_id = OLD.id AND NOT coalesce(app_sees(owner_id, private), false)) OR (app_shared() AND EXISTS (SELECT 1 FROM tournament_players WHERE tournament_id = OLD.id AND player_id <> app_user()));
    END IF;
    IF used THEN RAISE EXCEPTION 'used by entries of other users' USING ERRCODE = 'foreign_key_violation'; END IF;
    RETURN coalesce(NEW, OLD);
END $$;
CREATE TRIGGER keep_used BEFORE UPDATE OR DELETE ON venues FOR EACH ROW EXECUTE FUNCTION keep_used();
CREATE TRIGGER keep_used BEFORE UPDATE OR DELETE ON tournaments FOR EACH ROW EXECUTE FUNCTION keep_used();
