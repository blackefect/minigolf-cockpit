-- Pistenpläne: Eine Anlage hat Bahnen; jede Bahn trägt ihren Plan (Foto oder Bahnform, Zeichnung, Hinweise)
CREATE TABLE courses (
    id      int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name    text NOT NULL CHECK (btrim(name) <> ''),
    place   text NOT NULL DEFAULT '',
    system  text NOT NULL CHECK (system IN ('beton', 'miniaturgolf', 'filz', 'cobigolf', 'andere')),
    created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE lanes (
    course_id  int NOT NULL REFERENCES courses ON DELETE CASCADE,
    nr         smallint NOT NULL CHECK (nr BETWEEN 1 AND 36),
    name       text NOT NULL DEFAULT '',
    notes      text NOT NULL DEFAULT '',
    drawing    jsonb NOT NULL DEFAULT '[]',         -- Aufbau: siehe pistenplaene.py
    photo      bytea,                               -- JPEG, verkleinert und ohne Metadaten
    thumb      bytea,
    height     int NOT NULL DEFAULT 2000 CHECK (height > 0),   -- Höhe der Zeichenfläche, die Breite ist immer 1000
    version    int NOT NULL DEFAULT 1,
    changed    timestamptz,
    changed_by int REFERENCES users ON DELETE SET NULL,
    PRIMARY KEY (course_id, nr),
    CHECK ((photo IS NULL) = (thumb IS NULL))
);
CREATE INDEX lanes_changed_by ON lanes (changed_by);
