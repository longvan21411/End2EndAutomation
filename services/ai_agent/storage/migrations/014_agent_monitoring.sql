-- Support role-filtered reports and owner-scoped session history without copying usage.
CREATE INDEX ai_token_role_recent ON ai_agent_token_usage(owner_id,agent_role,created_at DESC);
CREATE INDEX ai_session_agent_recent ON ai_sessions(owner_id,agent_id,updated_at DESC);
