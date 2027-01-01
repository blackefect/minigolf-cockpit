-- Einzelne Pistenpläne und Runden freigeben, zusätzlich zu ganzen Modulen (016). Gelesen wird wie dort
CREATE TABLE item_shares (
    owner_id  int NOT NULL DEFAULT app_user() REFERENCES users ON DELETE CASCADE,
    user_id   int NOT NULL REFERENCES users ON DELETE CASCADE,
    course_id int REFERENCES courses ON DELETE CASCADE,
    round_id  int REFERENCES rounds ON DELETE CASCADE,
    CHECK (owner_id <> user_id),
    CHECK (num_nonnulls(course_id, round_id) = 1),
    UNIQUE (user_id, course_id),
    UNIQUE (user_id, round_id)
);
CREATE INDEX item_shares_owner ON item_shares (owner_id);
CREATE INDEX item_shares_course ON item_shares (course_id);
CREATE INDEX item_shares_round ON item_shares (round_id);
ALTER TABLE item_shares ENABLE ROW LEVEL SECURITY;
-- Freigeben lässt sich nur, was einem gehört
CREATE POLICY own ON item_shares USING (owner_id = app_user())
    WITH CHECK (owner_id = app_user() AND (EXISTS (SELECT 1 FROM courses c WHERE c.id = course_id AND c.owner_id = app_user()) OR EXISTS (SELECT 1 FROM rounds r WHERE r.id = round_id AND r.owner_id = app_user())));
CREATE POLICY received ON item_shares FOR SELECT USING (user_id = app_user());

CREATE FUNCTION shared_courses() RETURNS SETOF int LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT c.id FROM item_shares s JOIN courses c ON c.id = s.course_id AND c.owner_id = s.owner_id WHERE s.user_id = app_user() $$;
CREATE FUNCTION shared_rounds() RETURNS SETOF int LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT r.id FROM item_shares s JOIN rounds r ON r.id = s.round_id AND r.owner_id = s.owner_id WHERE s.user_id = app_user() $$;
CREATE FUNCTION shared_player(t int, p int) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT EXISTS (SELECT 1 FROM rounds WHERE tournament_id = t AND player_id = p AND id IN (SELECT shared_rounds())) $$;
CREATE POLICY shared_item ON courses FOR SELECT USING (id IN (SELECT shared_courses()));
CREATE POLICY shared_item ON rounds FOR SELECT USING (id IN (SELECT shared_rounds()));
CREATE POLICY shared_item ON tournament_players FOR SELECT USING (shared_player(tournament_id, player_id));

-- Anlage und Turnier dazu, wie in 016
CREATE OR REPLACE FUNCTION shared_tournament(t int) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT EXISTS (SELECT 1 FROM rounds WHERE tournament_id = t AND (owner_id IN (SELECT sharers('ergebnisse')) OR id IN (SELECT shared_rounds())))
        OR EXISTS (SELECT 1 FROM tournament_players WHERE tournament_id = t AND player_id IN (SELECT sharers('ergebnisse'))) $$;
CREATE OR REPLACE FUNCTION shared_venue(v int) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT EXISTS (SELECT 1 FROM courses WHERE venue_id = v AND (owner_id IN (SELECT sharers('pistenplaene')) OR id IN (SELECT shared_courses())))
        OR EXISTS (SELECT 1 FROM rounds WHERE venue_id = v AND (owner_id IN (SELECT sharers('ergebnisse')) OR id IN (SELECT shared_rounds())))
        OR EXISTS (SELECT 1 FROM tournaments WHERE venue_id = v AND (owner_id IN (SELECT sharers('ergebnisse')) OR shared_tournament(id))) $$;
