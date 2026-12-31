-- Cobigolf gibt es im Klein- und im Großformat. „cobigolf“ ist das Kleinformat, weil die Grafiken es zeigen (ein Tor).
ALTER TABLE courses DROP CONSTRAINT courses_system_check, ADD CONSTRAINT courses_system_check CHECK (system IN ('beton', 'miniaturgolf', 'filz', 'cobigolf', 'grosscobigolf', 'andere'));
ALTER TABLE rounds DROP CONSTRAINT rounds_system_check, ADD CONSTRAINT rounds_system_check CHECK (system IN ('beton', 'miniaturgolf', 'filz', 'cobigolf', 'grosscobigolf', 'andere'));
ALTER TABLE tournaments DROP CONSTRAINT tournaments_system_check, ADD CONSTRAINT tournaments_system_check CHECK (system IN ('beton', 'miniaturgolf', 'filz', 'cobigolf', 'grosscobigolf', 'andere'));
