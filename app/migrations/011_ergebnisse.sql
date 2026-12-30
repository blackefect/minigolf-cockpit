-- Ergebnismanagement: Runden Bahn für Bahn und Turniere. Gespielt wird auf einem Pistenplan, Spieler sind die Konten.
-- Pläne und Konten mit Ergebnissen lassen sich nicht löschen, damit keine Ergebnisse verschwinden.
CREATE TABLE tournaments (
    id        int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name      text NOT NULL CHECK (btrim(name) <> ''),
    course_id int NOT NULL REFERENCES courses ON DELETE RESTRICT,
    start_on  date NOT NULL,
    end_on    date NOT NULL,
    rounds    smallint NOT NULL CHECK (rounds BETWEEN 1 AND 10),
    note      text NOT NULL DEFAULT '',
    created   timestamptz NOT NULL DEFAULT now(),
    CHECK (end_on >= start_on)
);
CREATE INDEX tournaments_course ON tournaments (course_id);
CREATE TABLE tournament_players (
    tournament_id int NOT NULL REFERENCES tournaments ON DELETE CASCADE,
    player_id     int NOT NULL REFERENCES users ON DELETE RESTRICT,
    PRIMARY KEY (tournament_id, player_id)
);
CREATE INDEX tournament_players_player ON tournament_players (player_id);
CREATE TABLE rounds (
    id               int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    player_id        int NOT NULL REFERENCES users ON DELETE RESTRICT,
    course_id        int NOT NULL REFERENCES courses ON DELETE RESTRICT,
    played_on        date NOT NULL,
    kind             text NOT NULL CHECK (kind IN ('training', 'turnier')),
    strokes          smallint[] NOT NULL CHECK (cardinality(strokes) BETWEEN 1 AND 36 AND 1 <= ALL (strokes) AND 7 >= ALL (strokes) AND array_position(strokes, NULL) IS NULL),
    note             text NOT NULL DEFAULT '',
    tournament_id    int REFERENCES tournaments ON DELETE RESTRICT,
    tournament_round smallint,
    created          timestamptz NOT NULL DEFAULT now(),
    CHECK ((tournament_id IS NULL) = (tournament_round IS NULL)),
    CHECK (tournament_id IS NULL OR kind = 'turnier'),
    UNIQUE (tournament_id, player_id, tournament_round)
);
CREATE INDEX rounds_player ON rounds (player_id, played_on);
CREATE INDEX rounds_course ON rounds (course_id, played_on);
