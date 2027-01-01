CREATE TABLE ai_git_repositories (
 repository_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project text NOT NULL, provider text NOT NULL, locator text NOT NULL,
 name text NOT NULL, credential text NOT NULL, branch text NOT NULL,
 options text[] NOT NULL, revision integer NOT NULL DEFAULT 1,
 status text NOT NULL DEFAULT 'connected',
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(project, provider, locator), UNIQUE(project, repository_id)
);
CREATE TABLE ai_git_repository_access (
 project text NOT NULL, repository_id uuid NOT NULL, agent_id text NOT NULL,
 subject text NOT NULL, refs text[] NOT NULL, paths text[] NOT NULL,
 skills text[] NOT NULL, mode text NOT NULL DEFAULT 'read' CHECK(mode='read'),
 revision integer NOT NULL, PRIMARY KEY(repository_id,agent_id,subject),
 FOREIGN KEY(project,repository_id) REFERENCES ai_git_repositories(project,repository_id),
 CHECK(agent_id=project)
);
CREATE TABLE ai_git_repository_changes (
 repository_id uuid REFERENCES ai_git_repositories, revision integer NOT NULL,
 actor uuid NOT NULL REFERENCES ai_principals, changed_at timestamptz NOT NULL DEFAULT now(),
 policy jsonb NOT NULL, PRIMARY KEY(repository_id,revision)
);
