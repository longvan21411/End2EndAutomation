-- Scoped to the original job and its retention window.
CREATE TABLE ai_ui_accessibility_reviews (
    review_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES ai_agent_jobs ON DELETE CASCADE,
    reviewer text NOT NULL,
    observation jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (run_id, reviewer, observation)
);
