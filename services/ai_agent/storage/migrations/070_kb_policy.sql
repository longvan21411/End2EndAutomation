CREATE TABLE ai_kb_policy_generation (
    singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
    generation bigint NOT NULL DEFAULT 0
);
INSERT INTO ai_kb_policy_generation DEFAULT VALUES;
CREATE TABLE ai_kb_rules (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES ai_principals,
    url text NOT NULL CHECK(length(url) BETWEEN 1 AND 1024),
    kind text NOT NULL CHECK(kind IN ('directory','index')),
    reason text NOT NULL,
    state text NOT NULL DEFAULT 'pending'
        CHECK(state IN ('pending','approved','rejected','disabled','removed')),
    revision integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX ai_kb_unique_rule ON ai_kb_rules(url) WHERE state!='rejected';
CREATE INDEX ai_kb_requests ON ai_kb_rules(owner_id,id);
CREATE TABLE ai_kb_rule_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_id uuid NOT NULL REFERENCES ai_kb_rules,
    actor uuid NOT NULL REFERENCES ai_principals,
    request_key uuid NOT NULL,
    action text NOT NULL, url text NOT NULL, reason text NOT NULL,
    revision integer NOT NULL, generation bigint NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(actor,request_key), UNIQUE(rule_id,revision)
);
ALTER FUNCTION ai_kb_public_visible(uuid) RENAME TO ai_kb_directory_visible;
CREATE FUNCTION ai_kb_public_visible(did uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT ai_kb_directory_visible(did) AND (
        d.kb_source_id IS NULL OR g.generation=0 OR
        current_setting('ai.kb_generation',true)=g.generation::text)
    FROM ai_documents d CROSS JOIN ai_kb_policy_generation g WHERE d.document_id=did
$$;
