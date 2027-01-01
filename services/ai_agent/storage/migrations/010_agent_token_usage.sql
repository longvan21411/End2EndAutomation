-- One row per observed invocation, or a zero-cost marker for a local graph step.
CREATE TABLE ai_agent_token_usage (
    usage_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES ai_principals ON DELETE CASCADE,
    workflow_id uuid,
    event_id uuid REFERENCES ai_workflow_events ON DELETE CASCADE,
    document_id uuid REFERENCES ai_documents ON DELETE CASCADE,
    revision integer,
    request_id text,
    agent_role text,
    step text NOT NULL,
    model text,
    provider text NOT NULL CHECK (provider IN ('BMF','MiniLM')),
    input_tokens bigint CHECK (input_tokens >= 0),
    output_tokens bigint CHECK (output_tokens >= 0),
    total_tokens bigint CHECK (total_tokens >= 0),
    duration_ms integer,
    attempt integer,
    status text NOT NULL,
    usage_source text NOT NULL CHECK (usage_source IN ('provider','local','historical','step')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (workflow_id,owner_id) REFERENCES ai_workflows(workflow_id,owner_id) ON DELETE CASCADE
);
CREATE INDEX ai_token_recent ON ai_agent_token_usage(owner_id,created_at DESC,usage_id);
CREATE INDEX ai_token_event ON ai_agent_token_usage(event_id);
CREATE INDEX ai_token_workflow ON ai_agent_token_usage(workflow_id);
CREATE INDEX ai_token_document ON ai_agent_token_usage(document_id);

-- Older drafts could be reused on resume. Count a saved aggregate only once per turn.
WITH prior AS (
 SELECT w.owner_id,e.*,a.model,
   count(*) FILTER (WHERE e.usage IS NOT NULL AND e.step IN ('tools','retrieval')
      AND (e.usage->>'total_tokens')::bigint > 0)
      OVER (PARTITION BY e.workflow_id ORDER BY e.sequence) AS measured
 FROM ai_workflow_events e JOIN ai_workflows w USING(workflow_id)
 LEFT JOIN ai_messages a ON a.session_id=w.session_id AND a.sequence=w.sequence+1
 WHERE e.role <> 'agent'
)
INSERT INTO ai_agent_token_usage(owner_id,workflow_id,event_id,agent_role,step,model,
    provider,input_tokens,output_tokens,total_tokens,duration_ms,status,usage_source,created_at)
SELECT owner_id,workflow_id,event_id,role,step,
    CASE WHEN step IN ('tools','retrieval') THEN model END,'BMF',
    CASE WHEN measured > 1 THEN 0 ELSE (usage->>'input_tokens')::bigint END,
    CASE WHEN measured > 1 THEN 0 ELSE (usage->>'output_tokens')::bigint END,
    CASE WHEN measured > 1 THEN 0 ELSE (usage->>'total_tokens')::bigint END,
    duration_ms,outcome,'historical',created_at
FROM prior;

INSERT INTO ai_agent_token_usage(owner_id,document_id,revision,step,model,provider,
    input_tokens,output_tokens,total_tokens,status,usage_source,created_at)
SELECT owner_id,document_id,revision,'index','all-MiniLM-L6-v2','MiniLM',
    embedding_tokens,0,embedding_tokens,'ok','historical',updated_at
FROM ai_documents WHERE owner_id IS NOT NULL AND revision>0;
