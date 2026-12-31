-- A missing head means the legacy profile. Never copy grants into the project layer.
CREATE TABLE ai_project_decisions (
    decision_id uuid PRIMARY KEY,
    project text NOT NULL,
    proposer uuid NOT NULL REFERENCES ai_principals,
    digest text NOT NULL,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '30 minutes',
    reviewer uuid REFERENCES ai_principals CHECK (reviewer <> proposer),
    applied boolean NOT NULL DEFAULT false,
    UNIQUE(project,decision_id)
);
CREATE TABLE ai_project_receipts (
    project text NOT NULL,
    actor uuid NOT NULL REFERENCES ai_principals,
    operation_key text NOT NULL,
    digest text NOT NULL,
    decision_id uuid NOT NULL,
    PRIMARY KEY(project,actor,operation_key),
    FOREIGN KEY(project,decision_id) REFERENCES ai_project_decisions(project,decision_id)
);
CREATE TABLE ai_project_policy (
    project text NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    configuration text NOT NULL,
    actions text[] NOT NULL,
    decision_id uuid NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(project,revision),
    FOREIGN KEY(project,decision_id) REFERENCES ai_project_decisions(project,decision_id)
);
ALTER TABLE ai_sessions ADD COLUMN project_revision integer NOT NULL DEFAULT 0;
