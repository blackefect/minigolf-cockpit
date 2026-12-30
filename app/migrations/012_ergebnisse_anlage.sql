-- Ergebnisse hängen an Anlage und Art statt an einem Pistenplan. Vorhandene übernehmen beides von ihrem Plan.
ALTER TABLE rounds ADD venue_id int REFERENCES venues ON DELETE RESTRICT, ADD system text;
UPDATE rounds r SET venue_id = c.venue_id, system = c.system FROM courses c WHERE c.id = r.course_id;
ALTER TABLE rounds ALTER venue_id SET NOT NULL, ALTER system SET NOT NULL, DROP course_id,
    ADD CHECK (system IN ('beton', 'miniaturgolf', 'filz', 'cobigolf', 'andere'));
CREATE INDEX rounds_venue ON rounds (venue_id, system, played_on);
ALTER TABLE tournaments ADD venue_id int REFERENCES venues ON DELETE RESTRICT, ADD system text, ADD lanes smallint;
UPDATE tournaments t SET venue_id = c.venue_id, system = c.system, lanes = (SELECT count(*) FROM lanes WHERE course_id = c.id) FROM courses c WHERE c.id = t.course_id;
ALTER TABLE tournaments ALTER venue_id SET NOT NULL, ALTER system SET NOT NULL, ALTER lanes SET NOT NULL, DROP course_id,
    ADD CHECK (system IN ('beton', 'miniaturgolf', 'filz', 'cobigolf', 'andere')), ADD CHECK (lanes BETWEEN 1 AND 36);
CREATE INDEX tournaments_venue ON tournaments (venue_id);
