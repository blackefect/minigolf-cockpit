-- Übliche Lackierungen als Startauswahl; was es schon gibt, bleibt
INSERT INTO ball_finishes (name) VALUES ('Lackiert'), ('Rohling'), ('Raulack'), ('Mattlack'), ('Rauer Rohling'), ('Extra rauer Raulack'), ('Speziallack') ON CONFLICT DO NOTHING;
