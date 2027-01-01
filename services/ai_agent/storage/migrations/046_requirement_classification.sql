CREATE TABLE ai_req_categories (
    requirement_id uuid NOT NULL,
    revision integer NOT NULL,
    axis text NOT NULL CHECK (axis IN ('level', 'attribute')),
    label text NOT NULL,
    method text NOT NULL CHECK (method IN ('rule', 'manual')),
    rule_version text NOT NULL,
    rationale text NOT NULL,
    overridden_by uuid REFERENCES ai_principals,
    overridden_at timestamptz,
    override_reason text,
    PRIMARY KEY (requirement_id, revision, axis, label),
    FOREIGN KEY (requirement_id, revision) REFERENCES ai_req_versions ON DELETE CASCADE
);
CREATE INDEX ai_req_categories_lookup ON ai_req_categories (requirement_id, revision);

CREATE TABLE ai_req_normalizations (
    requirement_id uuid NOT NULL,
    revision integer NOT NULL,
    rule_version text NOT NULL,
    method text NOT NULL CHECK (method IN ('rule', 'manual')),
    constraints jsonb NOT NULL,
    flags jsonb NOT NULL,
    rationale text NOT NULL,
    overridden_by uuid REFERENCES ai_principals,
    overridden_at timestamptz,
    override_reason text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (requirement_id, revision),
    FOREIGN KEY (requirement_id, revision) REFERENCES ai_req_versions ON DELETE CASCADE
);

CREATE TABLE ai_req_classification_operations (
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
