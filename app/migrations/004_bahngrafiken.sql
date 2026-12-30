-- Pistenpläne: jede Bahn bekommt ihre Grafik, die mitgelieferte Anlage Vogelheim entfällt
ALTER TABLE lanes ADD COLUMN art text;              -- Schlüssel aus pistenplaene/bahnen.json; NULL: einfache Bahnform
ALTER TABLE lane_versions ADD COLUMN art text;

-- Betonbahnen stehen laut Norm immer in derselben Reihenfolge. Bahnen mit Linien auf der einfachen Form behalten diese.
UPDATE lanes l SET art = 'beton/' || lpad(nr::text, 2, '0') FROM courses c
WHERE c.id = l.course_id AND c.system = 'beton' AND nr <= 18 AND runs = '[]' AND drawing = '[]';

-- Wer Vogelheim schon übernommen hatte, behält Bahnbilder und Läufe
UPDATE lanes l SET art = 'cobigolf/' || lpad(nr::text, 2, '0') FROM courses c WHERE c.id = l.course_id AND c.template IS NOT NULL AND nr <= 18;
UPDATE lane_versions l SET art = 'cobigolf/' || lpad(nr::text, 2, '0') FROM courses c WHERE c.id = l.course_id AND c.template IS NOT NULL AND nr <= 18;
ALTER TABLE courses DROP COLUMN template;
