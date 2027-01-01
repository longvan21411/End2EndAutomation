CREATE TABLE ai_project_sources (
    project text NOT NULL,
    document_id uuid NOT NULL,
    revision integer NOT NULL,
    document_revision integer NOT NULL,
    digest text NOT NULL,
    category text NOT NULL,
    audience text NOT NULL CHECK(audience IN ('owner','repository')),
    authority text NOT NULL,
    expires_at timestamptz NOT NULL,
    withdrawn boolean NOT NULL,
    decision_id uuid NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(project, document_id, revision),
    FOREIGN KEY(project,decision_id) REFERENCES ai_project_decisions(project,decision_id)
);
CREATE INDEX ai_project_current ON ai_project_sources(project,withdrawn,document_revision);
ALTER TABLE ai_sessions ADD COLUMN project_corpus text;
