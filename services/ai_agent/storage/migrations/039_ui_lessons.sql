CREATE TABLE ai_ui_lessons (
    lesson_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_id uuid NOT NULL REFERENCES ai_ui_design_decisions ON DELETE CASCADE,
    finding text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('rule','preference','exception')),
    guidance text NOT NULL,
    rationale text NOT NULL,
    author text NOT NULL,
    reviewer text,
    consent_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','published','rejected','withdrawn','superseded')),
    reviewed_at timestamptz,
    withdrawn_at timestamptz,
    supersedes uuid REFERENCES ai_ui_lessons ON DELETE SET NULL,
    UNIQUE(proposal_id,finding,kind,guidance,rationale)
);
CREATE INDEX ai_ui_published ON ai_ui_lessons(proposal_id,expires_at) WHERE state='published';
