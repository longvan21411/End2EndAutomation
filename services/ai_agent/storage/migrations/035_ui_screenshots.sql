CREATE TABLE ai_ui_screenshots (
    handle uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id text NOT NULL REFERENCES ai_ui_project_profiles ON DELETE CASCADE,
    run_id uuid NOT NULL REFERENCES ai_agent_jobs ON DELETE CASCADE,
    kind text NOT NULL CHECK(kind IN ('capture','reference')),
    digest text NOT NULL,
    policy text NOT NULL,
    metadata jsonb NOT NULL,
    ciphertext bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(run_id,kind,digest)
);
ALTER TABLE ai_ui_screenshots ADD COLUMN vision_request text UNIQUE;
