-- A reviewed map is a complete edition scoped to one approved document.
CREATE TABLE ai_project_maps (
    project text NOT NULL,
    document_id uuid NOT NULL,
    revision integer NOT NULL,
    binding_revision integer NOT NULL,
    decision_id uuid NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(project,document_id,revision),
    FOREIGN KEY(project,document_id,binding_revision)
        REFERENCES ai_project_sources(project,document_id,revision),
    FOREIGN KEY(project,decision_id) REFERENCES ai_project_decisions(project,decision_id)
);
CREATE TABLE ai_project_components (
    project text NOT NULL,
    document_id uuid NOT NULL,
    revision integer NOT NULL,
    component text NOT NULL,
    description jsonb NOT NULL,
    PRIMARY KEY(project,document_id,revision,component),
    FOREIGN KEY(project,document_id,revision) REFERENCES ai_project_maps(project,document_id,revision)
);
CREATE TABLE ai_project_relationships (
    project text NOT NULL,
    document_id uuid NOT NULL,
    revision integer NOT NULL,
    origin text NOT NULL,
    target text NOT NULL CHECK(target<>origin),
    relation text NOT NULL,
    rationale text NOT NULL,
    ordinal integer NOT NULL,
    PRIMARY KEY(project,document_id,revision,origin,target,relation),
    FOREIGN KEY(project,document_id,revision,origin)
        REFERENCES ai_project_components(project,document_id,revision,component),
    FOREIGN KEY(project,document_id,revision,target)
        REFERENCES ai_project_components(project,document_id,revision,component)
);
