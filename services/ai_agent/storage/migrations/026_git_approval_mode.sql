-- Require a fresh policy save to enable individual writers after an upgrade.
ALTER TABLE ai_git_repository_access
    DROP CONSTRAINT ai_git_repository_access_mode_check,
    ADD CONSTRAINT ai_git_repository_access_mode_check CHECK (mode IN ('read','approval'));
