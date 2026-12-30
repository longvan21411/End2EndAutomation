-- Private project inputs are separate from model-visible knowledge and chat search.
CREATE TABLE ai_req_sources (
    owner_id uuid NOT NULL REFERENCES ai_principals,
    project text NOT NULL,
    source_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    filename text NOT NULL,
    profile_revision integer,
    content_sha256 text NOT NULL,
    parser_version text NOT NULL,
    status text NOT NULL CHECK (status IN ('complete','partial')),
    block_count integer NOT NULL CHECK (block_count > 0),
    gaps jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id,project,source_id,revision),
    UNIQUE (owner_id,project,filename,revision),
    FOREIGN KEY (project,profile_revision) REFERENCES ai_req_profiles(project,revision)
);

CREATE TABLE ai_req_source_blocks (
    owner_id uuid NOT NULL,
    project text NOT NULL,
    source_id uuid NOT NULL,
    revision integer NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    block_id uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
    locator jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('read','unreadable','formula_skipped')),
    wording text NOT NULL,
    sha256 text NOT NULL,
    PRIMARY KEY (owner_id,project,source_id,revision,ordinal),
    FOREIGN KEY (owner_id,project,source_id,revision)
        REFERENCES ai_req_sources ON DELETE CASCADE
);

CREATE TABLE ai_req_imports (
    owner_id uuid NOT NULL,
    project text NOT NULL,
    operation_key text NOT NULL,
    input_digest text NOT NULL,
    source_id uuid NOT NULL,
    revision integer NOT NULL,
    PRIMARY KEY (owner_id,project,operation_key),
    FOREIGN KEY (owner_id,project,source_id,revision)
        REFERENCES ai_req_sources ON DELETE CASCADE
);

-- Reserve cleanup before filesystem writes. Publication removes the reservation atomically.
CREATE TABLE ai_req_file_cleanup (
    owner_id uuid NOT NULL,
    project text NOT NULL,
    source_id uuid NOT NULL,
    revision integer NOT NULL,
    PRIMARY KEY (owner_id,project,source_id,revision)
);
