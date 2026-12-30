CREATE TABLE ai_ui_design_proposals (
    proposal_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid NOT NULL REFERENCES ai_agent_jobs ON DELETE CASCADE,
    operation_id uuid NOT NULL,
    operation_digest text NOT NULL,
    parent_id uuid UNIQUE REFERENCES ai_ui_design_proposals ON DELETE CASCADE,
    version integer NOT NULL CHECK(version>0),
    author text NOT NULL,
    specification jsonb NOT NULL,
    digest text NOT NULL,
    preview_digest text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL,
    UNIQUE(run_id,operation_id)
);
CREATE TABLE ai_ui_design_decisions (
    proposal_id uuid PRIMARY KEY REFERENCES ai_ui_design_proposals ON DELETE CASCADE,
    reviewer text NOT NULL,
    decision text NOT NULL CHECK(decision IN ('approve','reject')),
    digest text NOT NULL,
    rationale text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
