CREATE TABLE ai_req_findings (
    finding_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL,
    project text NOT NULL,
    requirement_id uuid NOT NULL,
    revision integer NOT NULL,
    skill text NOT NULL CHECK (
        skill IN (
            'ambiguity_detection',
            'completeness_analysis',
            'duplicate_detection',
            'testability_analysis'
        )
    ),
    rule_id text NOT NULL,
    rule_version text NOT NULL,
    fingerprint text NOT NULL,
    span_start integer,
    span_end integer,
    span_text text,
    missing_field text,
    related_requirement_id uuid REFERENCES ai_req_requirements ON DELETE CASCADE,
    related_revision integer,
    severity text NOT NULL CHECK (severity IN ('blocking', 'warning', 'info')),
    rationale text NOT NULL,
    suggested_fix text NOT NULL,
    state text NOT NULL CHECK (state IN ('open', 'dismissed', 'reopened')),
    dismissed_by uuid REFERENCES ai_principals,
    dismissed_at timestamptz,
    dismissal_reason text,
    evidence_sha256 text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (requirement_id, revision, fingerprint),
    FOREIGN KEY (requirement_id, revision) REFERENCES ai_req_versions ON DELETE CASCADE
);
CREATE INDEX ai_req_findings_lookup
    ON ai_req_findings (owner_id, project, requirement_id, revision, state);

CREATE TABLE ai_req_quality_operations (
    owner_id uuid NOT NULL,
    project text NOT NULL,
    operation_key text NOT NULL,
    input_digest text NOT NULL,
    requirement_id uuid NOT NULL,
    revision integer NOT NULL,
    receipt jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, project, operation_key),
    FOREIGN KEY (requirement_id, revision) REFERENCES ai_req_versions ON DELETE CASCADE
);

-- Exclude superseded sources and stale peer evidence without destroying prior decisions.
CREATE VIEW ai_req_quality_peers AS
SELECT r.owner_id,r.project,r.requirement_id,r.requirement_key,r.revision,
       COALESCE(s.profile_revision,0) AS profile_revision
FROM ai_req_requirements r
JOIN ai_req_sources s USING (owner_id,project,source_id)
WHERE s.revision=r.source_revision AND NOT EXISTS (
    SELECT 1 FROM ai_req_sources newer
    WHERE newer.owner_id=r.owner_id AND newer.project=r.project
      AND newer.source_id=r.source_id AND newer.revision>r.source_revision
);

CREATE VIEW ai_req_current_findings AS
SELECT f.* FROM ai_req_findings f
WHERE f.related_requirement_id IS NULL OR EXISTS (
    SELECT 1 FROM ai_req_quality_peers p
    WHERE p.requirement_id=f.related_requirement_id AND p.revision=f.related_revision
      AND p.owner_id=f.owner_id AND p.project=f.project
);
