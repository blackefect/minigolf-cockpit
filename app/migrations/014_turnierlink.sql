-- Turniere von den Ergebnisseiten des Verbands: source ist das Turnier dort, source_place die Anlage in dessen Worten.
-- Daran findet der nächste Link dasselbe Turnier und dieselbe Anlage wieder. Dort gibt es auch Turniere mit mehr als 10 Runden.
ALTER TABLE tournaments ADD source text NOT NULL DEFAULT '', ADD source_place text NOT NULL DEFAULT '',
    DROP CONSTRAINT tournaments_rounds_check, ADD CONSTRAINT tournaments_rounds_check CHECK (rounds BETWEEN 1 AND 20);
CREATE UNIQUE INDEX tournaments_source ON tournaments (source, source_place) WHERE source <> '';
