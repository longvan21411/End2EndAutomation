-- Each coverage record commits with all candidates from that block.
CREATE TABLE ai_req_extraction_blocks (
    owner_id uuid NOT NULL,
    project text NOT NULL,
    source_id uuid NOT NULL,
    source_revision integer NOT NULL,
    ordinal integer NOT NULL,
    extractor text NOT NULL,
    outcome text NOT NULL,
    PRIMARY KEY (owner_id,project,source_id,source_revision,ordinal,extractor),
    FOREIGN KEY (owner_id,project,source_id,source_revision,ordinal)
        REFERENCES ai_req_source_blocks ON DELETE CASCADE
);

CREATE TABLE ai_req_requirements (
    requirement_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL,
    project text NOT NULL,
    requirement_key text NOT NULL,
    source_id uuid NOT NULL,
    source_revision integer NOT NULL,
    ordinal integer NOT NULL,
    extractor text NOT NULL,
    sentence_start integer NOT NULL CHECK (sentence_start>=0),
    sentence_end integer NOT NULL CHECK (sentence_end>sentence_start),
    sentence_sha256 text NOT NULL,
    span_digest text NOT NULL,
    fields jsonb NOT NULL,
    flags jsonb NOT NULL,
    revision integer NOT NULL DEFAULT 1 CHECK (revision>0),
    UNIQUE(project,requirement_key),
    UNIQUE(owner_id,project,source_id,source_revision,ordinal,extractor,span_digest),
    FOREIGN KEY (owner_id,project,source_id,source_revision,ordinal,extractor)
        REFERENCES ai_req_extraction_blocks ON DELETE CASCADE
);
CREATE INDEX ai_req_review ON ai_req_requirements(owner_id,project,requirement_id);

CREATE TABLE ai_req_versions (
    requirement_id uuid NOT NULL REFERENCES ai_req_requirements ON DELETE CASCADE,
    revision integer NOT NULL CHECK (revision>0),
    parent integer,
    wording text NOT NULL,
    sha256 text NOT NULL,
    origin text NOT NULL CHECK (origin IN ('extraction','manual')),
    created_by uuid NOT NULL REFERENCES ai_principals,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(requirement_id,revision),
    CHECK ((revision=1 AND parent IS NULL) OR (revision>1 AND parent IS NOT NULL AND parent=revision-1)),
    FOREIGN KEY(requirement_id,parent) REFERENCES ai_req_versions DEFERRABLE INITIALLY DEFERRED
);
ALTER TABLE ai_req_requirements ADD FOREIGN KEY(requirement_id,revision)
    REFERENCES ai_req_versions DEFERRABLE INITIALLY DEFERRED;

-- All wording revisions share immutable origin spans in the pinned block.
CREATE TABLE ai_req_spans (
    requirement_id uuid NOT NULL REFERENCES ai_req_requirements ON DELETE CASCADE,
    position integer NOT NULL CHECK(position>=0),
    role text NOT NULL CHECK(role IN ('context','clause')),
    start_offset integer NOT NULL CHECK(start_offset>=0),
    end_offset integer NOT NULL CHECK(end_offset>start_offset),
    sha256 text NOT NULL,
    PRIMARY KEY(requirement_id,position)
);

CREATE TABLE ai_req_draft_operations (
    owner_id uuid NOT NULL,
    project text NOT NULL,
    operation_key text NOT NULL,
    input_digest text NOT NULL,
    source_id uuid NOT NULL,
    source_revision integer NOT NULL,
    receipt jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(owner_id,project,operation_key),
    FOREIGN KEY(owner_id,project,source_id,source_revision)
        REFERENCES ai_req_sources ON DELETE CASCADE
);

CREATE TABLE ai_req_key_counters (
    project text NOT NULL,
    prefix text NOT NULL,
    last_key bigint NOT NULL,
    PRIMARY KEY(project,prefix)
);
