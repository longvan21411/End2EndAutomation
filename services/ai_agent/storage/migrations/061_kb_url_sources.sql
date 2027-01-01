CREATE TABLE ai_kb_url_sources (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES ai_principals,
    name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
    provider text NOT NULL DEFAULT 'url' CHECK (provider = 'url'),
    mode text NOT NULL DEFAULT 'single' CHECK (mode = 'single'),
    -- Public URL policy accepts only canonical spelling.
    url text NOT NULL CHECK (length(url) BETWEEN 1 AND 1024),
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    archived_at timestamptz,
    UNIQUE (owner_id, id)
);
CREATE UNIQUE INDEX ai_kb_url_active ON ai_kb_url_sources(owner_id, provider, url)
    WHERE archived_at IS NULL;

CREATE UNIQUE INDEX ai_documents_owner_document ON ai_documents(owner_id, document_id);
CREATE TABLE ai_kb_url_pages (
    owner_id uuid NOT NULL,
    source_id uuid NOT NULL,
    url text NOT NULL CHECK (length(url) BETWEEN 1 AND 1024),
    citation_url text NOT NULL,
    document_id uuid,
    document_revision integer CHECK (document_revision > 0),
    access_state text NOT NULL DEFAULT 'pending'
        CHECK (access_state IN ('pending','ready','withdrawn')),
    checked_at timestamptz,
    PRIMARY KEY (source_id, url),
    FOREIGN KEY (owner_id,source_id) REFERENCES ai_kb_url_sources(owner_id,id),
    FOREIGN KEY (owner_id,document_id) REFERENCES ai_documents(owner_id,document_id)
        ON DELETE SET NULL (document_id),
    UNIQUE (document_id)
);
CREATE UNIQUE INDEX ai_kb_url_active_page ON ai_kb_url_pages(owner_id, url)
    WHERE access_state <> 'withdrawn';
