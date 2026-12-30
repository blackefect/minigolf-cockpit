-- Ballverwaltung: die Bälle im Besitz. Lackierungen stehen in einer eigenen Tabelle, damit sie sich in der App ergänzen lassen
CREATE TABLE ball_finishes (
    id   int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL CHECK (btrim(name) <> '')
);
CREATE UNIQUE INDEX ball_finishes_name ON ball_finishes (lower(name));
INSERT INTO ball_finishes (name) VALUES ('Lackiert'), ('Rohling');

CREATE TABLE balls (
    id        int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    maker     text NOT NULL CHECK (btrim(maker) <> ''),
    series    text NOT NULL DEFAULT '',
    name      text NOT NULL CHECK (btrim(name) <> ''),
    bounce    numeric(4,1) CHECK (bounce BETWEEN 0 AND 100),      -- Sprunghöhe in cm
    hardness  numeric(4,1) CHECK (hardness BETWEEN 0 AND 100),    -- Shore
    weight    numeric(4,1) CHECK (weight BETWEEN 1 AND 200),      -- g
    size      numeric(3,1) CHECK (size BETWEEN 30 AND 50),        -- Durchmesser in mm
    finish_id int REFERENCES ball_finishes ON DELETE RESTRICT,
    bought    date,
    price     numeric(7,2) CHECK (price >= 0),                    -- Euro
    created   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX balls_finish ON balls (finish_id);
