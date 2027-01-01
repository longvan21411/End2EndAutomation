-- Existing sessions remain normal conversations. Tests retain their own audit trail.
ALTER TABLE ai_sessions ADD COLUMN playground boolean NOT NULL DEFAULT false;
