-- Lochplan: Punkte und Bereiche im hinteren Teil der Bahn, aus denen der Ball ins Loch gespielt wird
ALTER TABLE lanes ADD COLUMN target jsonb NOT NULL DEFAULT '[]';            -- Aufbau: siehe pistenplaene/plan.py
ALTER TABLE lane_versions ADD COLUMN target jsonb NOT NULL DEFAULT '[]';
