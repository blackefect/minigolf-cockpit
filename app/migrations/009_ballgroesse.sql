-- Größe als Klein, Medium oder Groß statt in mm (üblich sind etwa 38, 40 und 43 mm)
ALTER TABLE balls DROP CONSTRAINT balls_size_check;
ALTER TABLE balls ALTER COLUMN size TYPE text USING CASE WHEN size < 39 THEN 'Klein' WHEN size < 41.5 THEN 'Medium' WHEN size IS NOT NULL THEN 'Groß' END;
ALTER TABLE balls ADD CONSTRAINT balls_size_check CHECK (size IN ('Klein', 'Medium', 'Groß'));
