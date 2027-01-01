-- Freigaben: owner_id lässt user_id die eigenen Einträge eines Moduls lesen. Ändern kann sie weiter nur, wer sie nach 015 ändern darf
CREATE TABLE shares (
    owner_id int NOT NULL DEFAULT app_user() REFERENCES users ON DELETE CASCADE,
    user_id  int NOT NULL REFERENCES users ON DELETE CASCADE,
    module   text NOT NULL,                         -- Schlüssel aus access.py
    PRIMARY KEY (owner_id, user_id, module),
    CHECK (owner_id <> user_id)
);
CREATE INDEX shares_user ON shares (user_id, module);
ALTER TABLE shares ENABLE ROW LEVEL SECURITY;
CREATE POLICY own ON shares USING (owner_id = app_user());
CREATE POLICY received ON shares FOR SELECT USING (user_id = app_user());

-- Wer mir dieses Modul freigibt
CREATE FUNCTION sharers(m text) RETURNS SETOF int LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$ SELECT owner_id FROM shares WHERE user_id = app_user() AND module = m $$;
CREATE PROCEDURE make_shareable(t regclass, module text) LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE format('CREATE POLICY shared ON %s FOR SELECT USING (owner_id IN (SELECT sharers(%L)))', t, module);
END $$;
CALL make_shareable('venues', 'anlagen');
CALL make_shareable('courses', 'pistenplaene');
CALL make_shareable('tournaments', 'ergebnisse');
CALL make_shareable('rounds', 'ergebnisse');
CALL make_shareable('balls', 'baelle');
CREATE POLICY shared ON tournament_players FOR SELECT USING (player_id IN (SELECT sharers('ergebnisse')));

-- Woran freigegebene Pläne und Runden hängen, ist mit lesbar. uses_… bleibt für eigene Einträge: Nur daran darf Neues hängen
CREATE FUNCTION shared_tournament(t int) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT EXISTS (SELECT 1 FROM rounds WHERE tournament_id = t AND owner_id IN (SELECT sharers('ergebnisse')))
        OR EXISTS (SELECT 1 FROM tournament_players WHERE tournament_id = t AND player_id IN (SELECT sharers('ergebnisse'))) $$;
CREATE FUNCTION shared_venue(v int) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT EXISTS (SELECT 1 FROM courses WHERE venue_id = v AND owner_id IN (SELECT sharers('pistenplaene'))) OR EXISTS (SELECT 1 FROM rounds WHERE venue_id = v AND owner_id IN (SELECT sharers('ergebnisse')))
        OR EXISTS (SELECT 1 FROM tournaments WHERE venue_id = v AND (owner_id IN (SELECT sharers('ergebnisse')) OR shared_tournament(id))) $$;
CREATE POLICY shared_used ON venues FOR SELECT USING (shared_venue(id));
CREATE POLICY shared_used ON tournaments FOR SELECT USING (shared_tournament(id));

-- Ein lesbarer Plan ist jetzt nicht mehr immer ein änderbarer. Fassungen gehören nicht zur Freigabe
DROP POLICY own ON lanes;
CREATE POLICY own ON lanes USING (EXISTS (SELECT 1 FROM courses WHERE id = course_id AND app_sees(owner_id, private)));
CREATE POLICY shared ON lanes FOR SELECT USING (EXISTS (SELECT 1 FROM courses WHERE id = course_id));
DROP POLICY own ON lane_versions;
CREATE POLICY own ON lane_versions USING (EXISTS (SELECT 1 FROM courses WHERE id = course_id AND app_sees(owner_id, private)));
DROP POLICY own ON plan_images;
CREATE POLICY own ON plan_images USING (owner_id = app_user());
CREATE POLICY used ON plan_images FOR SELECT USING (EXISTS (SELECT 1 FROM courses WHERE map_id = plan_images.id) OR EXISTS (SELECT 1 FROM lanes WHERE image_id = plan_images.id)
                                                    OR EXISTS (SELECT 1 FROM lane_versions WHERE image_id = plan_images.id));
