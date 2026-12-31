CREATE TABLE ai_project_edges (
    project text NOT NULL,
    source_key text NOT NULL,
    target_key text NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    configuration text NOT NULL,
    pin_digest text NOT NULL,
    decision_id uuid NOT NULL UNIQUE,
    outcome text NOT NULL CHECK (outcome IN ('confirm','withdraw')),
    rationale text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(project,source_key,target_key,revision),
    FOREIGN KEY(project,decision_id) REFERENCES ai_project_decisions(project,decision_id)
);
CREATE INDEX ai_project_edges_reverse ON ai_project_edges(project,target_key,source_key,revision);
