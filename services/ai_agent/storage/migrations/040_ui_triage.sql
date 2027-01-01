CREATE TABLE ai_ui_triage (
    review_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES ai_agent_jobs ON DELETE CASCADE,
    finding text NOT NULL,
    disposition text NOT NULL CHECK(disposition IN ('assigned','confirmed','retest','resolved')),
    reviewer text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ai_ui_triage_run ON ai_ui_triage(run_id,review_id);
