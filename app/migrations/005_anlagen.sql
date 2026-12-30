-- Anlagen als eigenes Modul: Jeder Pistenplan (courses) gehört zu einer Anlage (venues), eine Anlage kann mehrere Pläne haben
CREATE TABLE venues (
    id      int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name    text NOT NULL CHECK (btrim(name) <> ''),
    place   text NOT NULL DEFAULT '',
    address text NOT NULL DEFAULT '',
    website text NOT NULL DEFAULT '' CHECK (website = '' OR website ~ '^https?://'),
    notes   text NOT NULL DEFAULT '',
    created timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX venues_name ON venues (lower(name), lower(place));

-- Bisher waren Anlage und Plan eins: Name und Ort wandern zur Anlage, der Plan heißt ohne eigenen Namen nach seiner Art
INSERT INTO venues (name, place) SELECT name, place FROM (SELECT DISTINCT ON (lower(name), lower(place)) * FROM courses ORDER BY lower(name), lower(place), id) c ORDER BY id;
ALTER TABLE courses ADD COLUMN venue_id int REFERENCES venues ON DELETE RESTRICT;
UPDATE courses c SET venue_id = v.id FROM venues v WHERE lower(v.name) = lower(c.name) AND lower(v.place) = lower(c.place);
ALTER TABLE courses DROP CONSTRAINT courses_name_check, DROP COLUMN place, ALTER COLUMN venue_id SET NOT NULL, ALTER COLUMN name SET DEFAULT '';
UPDATE courses SET name = '';
CREATE INDEX courses_venue ON courses (venue_id);

-- Wer bisher Anlagen in den Pistenplänen sehen oder ändern durfte, darf es weiter
INSERT INTO group_roles (group_id, module, role_id) SELECT group_id, 'anlagen', role_id FROM group_roles WHERE module = 'pistenplaene';
