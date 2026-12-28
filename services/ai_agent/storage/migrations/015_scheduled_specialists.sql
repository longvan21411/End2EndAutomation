-- Existing synchronous workflows retain NULL. The active-session unique index still applies.
ALTER TABLE ai_workflows ADD COLUMN scheduled_for timestamptz;
CREATE INDEX ai_scheduled_due ON ai_workflows(scheduled_for,workflow_id)
    WHERE scheduled_for IS NOT NULL AND status='running';
