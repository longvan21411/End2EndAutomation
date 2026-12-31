CREATE TABLE ai_project_terms (
    project text NOT NULL,
    term_id text NOT NULL,
    revision integer NOT NULL,
    namespace text NOT NULL,
    names text[] NOT NULL,
    document_id uuid NOT NULL,
    binding_revision integer NOT NULL,
    ordinal integer NOT NULL,
    entry jsonb NOT NULL,
    decision_id uuid NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(project,term_id,revision),
    FOREIGN KEY(project,document_id,binding_revision)
        REFERENCES ai_project_sources(project,document_id,revision),
    FOREIGN KEY(project,decision_id) REFERENCES ai_project_decisions(project,decision_id)
);
CREATE INDEX ai_project_alias_lookup ON ai_project_terms USING gin(names);
