-- Immutable operation results. Every record pins its authorized input versions.
CREATE TABLE ai_req_records (
    record_id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES ai_principals,
    project text NOT NULL,
    actor uuid NOT NULL REFERENCES ai_principals,
    kind text NOT NULL,
    operation_key text NOT NULL,
    input_digest text NOT NULL,
    receipt jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(actor,project,operation_key)
);
CREATE INDEX ai_req_record_scope ON ai_req_records(owner_id,project,kind);
CREATE TABLE ai_req_record_members (
    record_id uuid REFERENCES ai_req_records ON DELETE CASCADE,
    requirement_id uuid,
    revision integer NOT NULL,
    PRIMARY KEY(record_id,requirement_id),
    FOREIGN KEY(requirement_id,revision) REFERENCES ai_req_versions ON DELETE CASCADE
);
CREATE INDEX ai_req_record_version ON ai_req_record_members(requirement_id,revision);
-- Withdrawal of any member invalidates the entire derived record.
CREATE FUNCTION ai_req_invalidate_records() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM ai_req_records WHERE record_id IN (
        SELECT record_id FROM ai_req_record_members
        WHERE requirement_id=OLD.requirement_id AND revision=OLD.revision
    );
    RETURN OLD;
END $$;
CREATE TRIGGER ai_req_invalidate BEFORE DELETE ON ai_req_versions
FOR EACH ROW EXECUTE FUNCTION ai_req_invalidate_records();
