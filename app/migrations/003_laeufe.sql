-- Pistenpläne: mehrere Läufe je Bahn, Fassungen, Lageplan, mitgelieferte Anlagen
CREATE TABLE plan_images (                          -- JPEG, verkleinert und ohne Metadaten; ändert sich nie
    id     int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    photo  bytea NOT NULL,
    thumb  bytea NOT NULL,
    height int NOT NULL CHECK (height > 0)          -- Höhe der Zeichenfläche bei Breite 1000
);
ALTER TABLE courses
    ADD COLUMN template text CHECK (template IN ('vogelheim')),
    ADD COLUMN notes text NOT NULL DEFAULT '',
    ADD COLUMN source text NOT NULL DEFAULT '',
    ADD COLUMN map_id int REFERENCES plan_images;
ALTER TABLE lanes
    ADD COLUMN runs jsonb NOT NULL DEFAULT '[]',    -- Aufbau: siehe pistenplaene/plan.py
    ADD COLUMN image_id int REFERENCES plan_images,
    ADD COLUMN map_x int,
    ADD COLUMN map_y int;

DO $$
DECLARE l record; i int;
BEGIN
    FOR l IN SELECT * FROM lanes WHERE photo IS NOT NULL LOOP
        INSERT INTO plan_images (photo, thumb, height) VALUES (l.photo, l.thumb, l.height) RETURNING id INTO i;
        UPDATE lanes SET image_id = i WHERE course_id = l.course_id AND nr = l.nr;
    END LOOP;
END $$;

-- Bisherige Spiellinien werden Läufe, Freihandstriche und Punkte bleiben Skizze
UPDATE lanes SET runs = (
    SELECT jsonb_agg(jsonb_build_object(
        'name', 'Lauf ' || n, 'farbe', CASE e ->> 'c' WHEN 'r' THEN '#D8000F' WHEN 'b' THEN '#007FD0' ELSE '#161D22' END,
        'zeigen', true, 'text', '', 'ablegen', '', 'abl', '[]'::jsonb, 'richtung', '', 'baelle', '', 'mehr', '[]'::jsonb, 'quelle', '', 'dauer', 5,
        'p', (SELECT jsonb_agg(q || '1'::jsonb ORDER BY o) FROM jsonb_array_elements(e -> 'p') WITH ORDINALITY x (q, o))) ORDER BY n)
    FROM (SELECT e, row_number() OVER (ORDER BY o) AS n FROM jsonb_array_elements(drawing) WITH ORDINALITY t (e, o) WHERE e ->> 't' = 'l') s)
WHERE drawing @> '[{"t": "l"}]';
UPDATE lanes SET drawing = COALESCE((SELECT jsonb_agg(e ORDER BY o) FROM jsonb_array_elements(drawing) WITH ORDINALITY t (e, o) WHERE e ->> 't' <> 'l'), '[]')
WHERE drawing @> '[{"t": "l"}]';

ALTER TABLE lanes DROP COLUMN photo, DROP COLUMN thumb, DROP COLUMN height;
CREATE INDEX lanes_image ON lanes (image_id);
CREATE INDEX courses_map ON courses (map_id);

-- Jedes Speichern ist eine Fassung, die neueste gilt
CREATE TABLE lane_versions (
    id        int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    course_id int NOT NULL,
    nr        smallint NOT NULL,
    at        timestamptz NOT NULL DEFAULT now(),
    author    text NOT NULL,                        -- Name als Text: bleibt lesbar, wenn das Konto gelöscht ist
    remark    text NOT NULL DEFAULT '',
    notes     text NOT NULL,
    drawing   jsonb NOT NULL,
    runs      jsonb NOT NULL,
    image_id  int REFERENCES plan_images,
    FOREIGN KEY (course_id, nr) REFERENCES lanes ON DELETE CASCADE
);
CREATE INDEX lane_versions_lane ON lane_versions (course_id, nr, id);
CREATE INDEX lane_versions_image ON lane_versions (image_id);
INSERT INTO lane_versions (course_id, nr, at, author, notes, drawing, runs, image_id)
SELECT l.course_id, l.nr, COALESCE(l.changed, now()), COALESCE(u.name, ''), l.notes, l.drawing, l.runs, l.image_id
FROM lanes l LEFT JOIN users u ON u.id = l.changed_by WHERE l.version > 1;
