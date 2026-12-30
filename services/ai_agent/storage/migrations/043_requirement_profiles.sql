-- Latest committed revision is the head. Retain previous policy for historical reviews.
CREATE TABLE ai_req_profiles (
    project text NOT NULL,
    profile_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    policy jsonb NOT NULL CHECK (jsonb_typeof(policy)='object'),
    digest text NOT NULL,
    created_by uuid NOT NULL REFERENCES ai_principals,
    operation_key text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(project,revision),
    UNIQUE(profile_id,revision),
    UNIQUE(project,created_by,operation_key)
);

CREATE TABLE ai_req_session_profiles (
    session_id uuid PRIMARY KEY REFERENCES ai_sessions ON DELETE CASCADE,
    project text NOT NULL,
    revision integer NOT NULL,
    FOREIGN KEY(project,revision) REFERENCES ai_req_profiles(project,revision)
);
