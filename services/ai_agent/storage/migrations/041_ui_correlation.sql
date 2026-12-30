ALTER TABLE ai_agent_jobs ADD COLUMN started_at timestamptz,
    ADD COLUMN ui_workflow_id uuid,
    ADD FOREIGN KEY (ui_workflow_id,owner_id) REFERENCES ai_workflows(workflow_id,owner_id)
        ON DELETE SET NULL (ui_workflow_id);
CREATE INDEX ai_ui_workflow_jobs ON ai_agent_jobs(owner_id,project,ui_workflow_id)
    WHERE skill='ui_inspection';
