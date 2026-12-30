CREATE TABLE ai_ui_design_systems (
    fingerprint text PRIMARY KEY,
    profile_id text NOT NULL REFERENCES ai_ui_project_profiles ON DELETE CASCADE,
    report jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ai_ui_system_profile ON ai_ui_design_systems(profile_id);
