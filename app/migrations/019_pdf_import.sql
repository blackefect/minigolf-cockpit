-- PDF-Import: Das hochgeladene PDF wartet hier, bis seine Bahnen markiert sind. Je Konto eines, nach einem Tag räumt der nächste Import auf.
-- Der Arbeitsbereich folgt aus der Anlage
CREATE TABLE plan_imports (
    id       int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id  int NOT NULL UNIQUE REFERENCES users ON DELETE CASCADE,
    venue_id int NOT NULL REFERENCES venues ON DELETE CASCADE,
    heights  int[] NOT NULL,                        -- Höhe jeder Seite bei Breite 1000
    file     bytea NOT NULL,
    created  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX plan_imports_venue ON plan_imports (venue_id);
