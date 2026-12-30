-- Bundesland der Anlage zum Filtern; leer heißt keine Angabe
ALTER TABLE venues ADD COLUMN state text NOT NULL DEFAULT '';
