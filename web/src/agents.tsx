import { ProjectPolicy } from "./project-policy";
import { clearWebLink, webLink } from "./web-expert";
import { DocumentInfo } from "./document-info";
import { useState, useEffect } from "react";
import { Bot, ChevronRight, Plus, Settings2 } from "lucide-react";
import { documentFormats, type Api, type DocumentRow } from "./api";
import { AgentVersions } from "./agent-versions";
import { Playground } from "./playground";
import { AgentMonitor } from "./agent-monitor";
import { SystemDetail } from "./system-detail";
import { RequirementWorkspace } from "./requirement-workspace";
import "./agents.css";

type Skills = Record<string, string[]>;
export type UserAgent = {
    version?: string;
    compatible_versions?: string[];
    id: string;
    name: string;
    instructions: string;
    skills: Skills;
    available_sources?: string[];
    document_count: number | null;
};
export type Profile = Omit<UserAgent, "document_count" | "version"> & {
    subjects: string[] | null;
    documents: string[];
    max_attempts: number;
    model_timeout_seconds: number;
};
type Execution = {
    workflow_id: string;
    title: string;
    created_at: string;
    outcome: string;
    step: string;
    duration_ms: number;
};
type Info = {
    source: string;
    activity: {
        runs: number;
        failures: number;
        tokens: number | null;
        history: Execution[];
    } | null;
};
type SystemAgent = {
    name: string;
    id: string;
    description: string;
    skills: string[];
};
export type Catalog = { system: SystemAgent[]; user: UserAgent[] };
type Managed = UserAgent &
    Info & {
        version: string;
        max_attempts: number;
        model_timeout_seconds: number;
        session_count: number;
        enabled: boolean;
        selectable: boolean;
        effective_skills: Skills;
        git_topics: string[];
        profile?: Profile;
        revision?: number;
    };
export type Directory = {
    system: (SystemAgent &
        Info & {
            dependencies: string[];
            version: number;
            required_skills: string[];
            project_skills: string[];
            unavailable_skills?: {
                name: string;
                dispatch: string;
                dependencies: string[];
            }[];
        })[];
    user: Managed[];
    can_manage: boolean;
    subject: string | null;
    skills: {
        role: string;
        name: string;
        requires_approval: boolean;
        description: string;
        effect: string;
        dispatch?: string;
        schema_version?: number;
        arguments?: string;
        result?: string;
        max_attempts?: number;
        timeout_seconds?: number;
        max_searches?: number;
    }[];
    skill_schemas: Record<string, { properties: Record<string, unknown> }>;
};
const title = (s: string) =>
    s === "api" ? "API" : s[0].toUpperCase() + s.slice(1);
const message = (e: unknown) =>
    e instanceof Error ? e.message : "Unable to load agents.";
function WorkflowPreview({
    directory,
    skills,
}: {
    directory: Directory;
    skills: Skills;
}) {
    const assigned = directory.system.filter((a) => skills[a.id]?.length);
    const optional = assigned.filter((a) => !a.required_skills.length);
    const approval = directory.skills.some(
        (s) => s.requires_approval && skills[s.role]?.includes(s.name),
    );
    const name = (id: string) =>
        assigned.find((a) => a.id === id)?.name ?? title(id);
    return (
        <section className="workflow-preview" aria-label="Workflow preview">
            <strong>LangGraph routing</strong>
            <div className="route-map">
                <span>{name("planner")}</span>
                <ChevronRight aria-hidden size={16} />
                <div>
                    {optional.map((a) => (
                        <span key={a.id}>{a.name}</span>
                    ))}
                    {!optional.length && "Choose a role"}
                </div>
                <ChevronRight aria-hidden size={16} />
                <span>{name("reviewer")}</span>
                <ChevronRight aria-hidden size={16} />
                <span>{name("response")}</span>
            </div>
            <small>
                The planner chooses from the roles above. Eligible research, API
                and lookup tasks can run in parallel. Each prompt can use one
                domain specialist. See Agent activity for actual runs.
            </small>
            {approval && (
                <p>Actions marked for approval pause before execution.</p>
            )}
            <details>
                <summary>Dependencies by role ({assigned.length})</summary>
                <dl className="role-skills">
                    {assigned.map((a) => (
                        <div key={a.id}>
                            <dt>{a.name}</dt>
                            <dd>{a.dependencies.join(", ")}</dd>
                        </div>
                    ))}
                </dl>
            </details>
        </section>
    );
}

function availability(a: Managed) {
    return !a.enabled ? "Disabled" : a.selectable ? "Available" : "Restricted";
}

function Stats({
    item,
    open,
    system,
}: {
    item: Info;
    open: (id: string) => void;
    system: boolean;
}) {
    const a = item.activity;
    return (
        <>
            <div className="agent-stats">
                <span>
                    <b>{(a?.runs ?? 0).toLocaleString()}</b>
                    {system ? "Steps" : "Workflows"}
                </span>
                <span>
                    <b>{a?.tokens?.toLocaleString() ?? "—"}</b>Known tokens
                </span>
                <span>
                    <b>{a?.failures ?? 0}</b>
                    {system ? "Errors" : "Failures"}
                </span>
            </div>
            <details className="agent-history">
                <summary>Execution history ({a?.history.length ?? 0})</summary>
                {!a?.history.length ? (
                    <p>No executions yet.</p>
                ) : (
                    a.history.map((e, i) => (
                        <button key={i} onClick={() => open(e.workflow_id)}>
                            <span>
                                {e.title || "Untitled chat"} · {e.outcome}
                                <small>
                                    {new Date(e.created_at).toLocaleString()} ·{" "}
                                    {e.step} · {e.duration_ms} ms
                                    {system ? "" : " summed steps"}
                                </small>
                            </span>
                            <ChevronRight size={16} />
                        </button>
                    ))
                )}
            </details>
        </>
    );
}

export function AgentSummary({
    agent,
    system,
}: {
    agent: UserAgent;
    system: SystemAgent[];
}) {
    return (
        <>
            <h3>Instructions</h3>
            <p className="agent-instructions">{agent.instructions}</p>
            <h3>System Agents and skills</h3>
            <dl className="role-skills">
                {Object.entries(agent.skills).map(([id, skills]) => (
                    <div key={id}>
                        <dt>
                            {system.find((role) => role.id === id)?.name ??
                                title(id)}
                        </dt>
                        <dd>{skills.join(", ")}</dd>
                    </div>
                ))}
            </dl>
        </>
    );
}

export function Sources({ agent, api }: { agent: UserAgent; api: Api }) {
    const [docs, setDocs] = useState<DocumentRow[]>();
    const [error, setError] = useState("");
    useEffect(() => {
        let active = true;
        api.list<DocumentRow>("/documents")
            .then((rows) => {
                if (active)
                    setDocs(
                        rows.filter(
                            (d) =>
                                agent.id === "general" ||
                                d.project_ids?.includes(agent.id),
                        ),
                    );
            })
            .catch((e) => {
                if (active) setError(message(e));
            });
        return () => {
            active = false;
        };
    }, [agent.id, agent.version, api]);
    if (error) return <p role="alert">{error}</p>;
    if (!docs) return <p role="status">Loading sources…</p>;
    if (!docs.length) return <p>No accessible sources.</p>;
    return (
        <ul>
            {docs.map((d) => (
                <li key={d.document_id}>
                    {d.source} · {d.scope}
                    <DocumentInfo doc={d} api={api} />
                </li>
            ))}
        </ul>
    );
}

export function Agents({
    trace,
    initialId,
    directory,
    choose,
    api,
    refresh,
    tokens,
    logs,
    open,
}: {
    trace: (id: string) => void;
    initialId: string;
    directory: Directory;
    choose: (id: string) => void;
    api: Api;
    refresh: () => Promise<void>;
    tokens: (id: string) => void;
    logs: (id: string) => void;
    open: (id: string) => void;
}) {
    const [requirements, setRequirements] = useState(false);
    const projects = directory.user.filter(
        (a) =>
            a.selectable &&
            a.id !== "general" &&
            a.skills.requirement?.includes("requirement_extract"),
    );
    const [detailId, setDetailId] = useState(initialId);
    const detail = directory.user.find((a) => a.id === detailId);
    const [query, setQuery] = useState("");
    const [status, setStatus] = useState("");
    const users = directory.user.filter(
        (a) =>
            (!status || availability(a) === status) &&
            [a.name, a.id, ...Object.keys(a.skills)].some((value) =>
                value.toLowerCase().includes(query.trim().toLowerCase()),
            ),
    );
    function resetFilters() {
        setQuery("");
        setStatus("");
    }
    const [system, setSystem] = useState(
        webLink().has("react-node") || webLink().has("ui-ux"),
    );
    const [selectedProfile, selectProfile] = useState(
        webLink().get("project") || "general",
    );
    const [roleId, setRole] = useState(
        webLink().has("react-node")
            ? "react_express"
            : webLink().has("ui-ux")
              ? "ui_ux"
              : "",
    );
    const role = directory.system.find((a) => a.id === roleId);
    const [edit, setEdit] = useState<{ item?: Managed; docs: DocumentRow[] }>();
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");
    async function begin(item?: Managed) {
        setBusy(true);
        setError("");
        setNotice("");
        try {
            const docs = await api.list<DocumentRow>("/documents");
            setEdit({ item, docs: docs.filter((d) => d.revision > 0) });
        } catch (e) {
            setError(message(e));
        } finally {
            setBusy(false);
        }
    }
    async function restored(revision: number, source: number) {
        setError("");
        setNotice(
            "Restored revision " + source + " as revision " + revision + ".",
        );
        try {
            await refresh();
        } catch (e) {
            setError("Restored, but the list could not refresh. " + message(e));
        }
    }
    async function saved(name: string) {
        resetFilters();
        setEdit(undefined);
        setNotice(name + " saved.");
        try {
            await refresh();
        } catch (e) {
            setError("Saved, but the list could not refresh. " + message(e));
        }
    }
    function actions(a: Managed, details?: () => void) {
        return (
            <div className="agent-actions">
                {details && (
                    <button
                        className="outline"
                        disabled={busy}
                        onClick={details}
                    >
                        View details
                    </button>
                )}
                {a.selectable && (
                    <button className="primary" onClick={() => choose(a.id)}>
                        Chat with {a.name}
                    </button>
                )}
                {a.profile && (
                    <button
                        className="outline"
                        disabled={busy}
                        aria-label={"Configure " + a.name}
                        onClick={() => begin(a)}
                    >
                        <Settings2 size={16} />
                        Configure
                    </button>
                )}
            </div>
        );
    }
    if (edit)
        return (
            <Editor
                {...edit}
                directory={directory}
                cancel={() => setEdit(undefined)}
                api={api}
                saved={saved}
            />
        );
    if (role)
        return (
            <section className="page agent-directory">
                <button
                    className="outline"
                    disabled={busy}
                    onClick={() => {
                        clearWebLink();
                        setRole("");
                        setNotice("");
                        setError("");
                    }}
                >
                    ← System Agents
                </button>
                {error && <p role="alert">{error}</p>}
                {notice && <p role="status">{notice}</p>}
                {busy && <p role="status">Loading document sources…</p>}
                <SystemDetail
                    refresh={refresh}
                    role={role}
                    directory={directory}
                    api={api}
                    busy={busy}
                    selected={selectedProfile}
                    select={selectProfile}
                    edit={begin}
                    restored={restored}
                    tokens={() => tokens("role:" + role.id)}
                    logs={logs}
                >
                    <Stats item={role} open={open} system />
                </SystemDetail>
            </section>
        );
    if (requirements && projects.length)
        return (
            <RequirementWorkspace
                projects={projects}
                api={api}
                directory={directory}
                close={() => setRequirements(false)}
            />
        );
    if (detail)
        return (
            <section className="page agent-directory">
                <button
                    className="outline"
                    disabled={busy}
                    onClick={() => setDetailId("")}
                >
                    ← User Agents
                </button>
                {error && <p role="alert">{error}</p>}
                {notice && <p role="status">{notice}</p>}
                <article className="agent-detail">
                    <div className="agent-heading">
                        <Bot />
                        <h2>{detail.name}</h2>
                        <span>{availability(detail)}</span>
                    </div>
                    <small>
                        {detail.id} · {detail.session_count} sessions · Version{" "}
                        {detail.version.slice(0, 8)}
                    </small>
                    {actions(detail)}
                    {detail.selectable && detail.id !== "general" && (
                        <ProjectPolicy
                            trace={trace}
                            tokens={tokens}
                            key={JSON.stringify([
                                detail.id,
                                detail.version,
                                detail.effective_skills,
                                directory.subject,
                                directory.can_manage,
                            ])}
                            api={api}
                            project={detail.id}
                            version={detail.version}
                        />
                    )}
                    {detail.profile && detail.revision !== undefined && (
                        <AgentVersions
                            key={detail.id + ":" + detail.revision}
                            current={{
                                profile: detail.profile,
                                enabled: detail.enabled,
                            }}
                            revision={detail.revision}
                            api={api}
                            restored={restored}
                        />
                    )}
                    {directory.can_manage && detail.selectable && (
                        <Playground
                            api={api}
                            id={detail.id}
                            key={detail.id + detail.version}
                        />
                    )}
                    <AgentMonitor
                        key={detail.id}
                        selectable={detail.selectable}
                        id={detail.id}
                        api={api}
                        open={open}
                        tokens={tokens}
                    >
                        <h3>Your activity across versions</h3>
                        <Stats item={detail} open={open} system={false} />
                        <AgentSummary
                            agent={detail}
                            system={directory.system}
                        />
                        <WorkflowPreview
                            directory={directory}
                            skills={detail.skills}
                        />
                        <h3>Knowledge</h3>
                        <p>
                            {detail.document_count === null
                                ? "Account sources"
                                : detail.document_count +
                                  " configured documents"}
                        </p>
                        {detail.selectable && (
                            <Sources api={api} agent={detail} />
                        )}
                        <h3>Configuration</h3>
                        <p>
                            {detail.max_attempts} maximum attempts ·{" "}
                            {detail.model_timeout_seconds}s model timeout
                        </p>
                        <code>{detail.source}</code>
                        {detail.profile && (
                            <>
                                <h3>Allowed accounts</h3>
                                <p>
                                    {detail.profile.subjects?.join(", ") ??
                                        "All signed-in accounts"}
                                </p>
                            </>
                        )}
                    </AgentMonitor>
                </article>
            </section>
        );
    return (
        <section className="page agent-directory">
            <div className="agent-bar">
                <button
                    aria-pressed={system}
                    disabled={busy}
                    onClick={() => setSystem(true)}
                >
                    System Agents
                </button>
                <button
                    aria-pressed={!system}
                    disabled={busy}
                    onClick={() => setSystem(false)}
                >
                    User Agents
                </button>
                {projects.length > 0 && (
                    <button onClick={() => setRequirements(true)}>
                        Requirements
                    </button>
                )}
                {!system && directory.can_manage && (
                    <button
                        className="create-agent"
                        disabled={busy}
                        onClick={() => begin()}
                    >
                        <Plus size={16} />
                        Create User Agent
                    </button>
                )}
            </div>
            {system ? (
                <p>
                    LangGraph selects these internal roles. Usage covers your
                    saved workflows across versions.
                </p>
            ) : (
                <>
                    <div className="agent-overview">
                        <div>
                            <b>{directory.user.length}</b> User Agents
                        </div>
                        <div>
                            <b>
                                {
                                    directory.user.filter((a) => a.selectable)
                                        .length
                                }
                            </b>{" "}
                            Available in Chat
                        </div>
                        <div>
                            <b>
                                {directory.user
                                    .reduce((n, a) => n + a.session_count, 0)
                                    .toLocaleString()}
                            </b>{" "}
                            Your sessions
                        </div>
                    </div>
                    <div className="agent-filters">
                        <input
                            type="search"
                            aria-label="Search User Agents"
                            placeholder="Search by name, ID or role"
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                        />
                        <select
                            aria-label="Agent status"
                            value={status}
                            onChange={(e) => setStatus(e.target.value)}
                        >
                            <option value="">All statuses</option>
                            <option>Available</option>
                            {directory.can_manage && (
                                <>
                                    <option>Restricted</option>
                                    <option>Disabled</option>
                                </>
                            )}
                        </select>
                        {(query || status) && (
                            <button className="outline" onClick={resetFilters}>
                                Clear filters
                            </button>
                        )}
                    </div>
                    <p>
                        {directory.can_manage
                            ? "Agent administrator"
                            : "Read-only access"}{" "}
                        · Usage covers your saved workflows across versions.
                    </p>
                    {!users.length && (
                        <p role="status">No User Agents match these filters.</p>
                    )}
                </>
            )}
            {error && <p role="alert">{error}</p>}
            {notice && <p role="status">{notice}</p>}
            {busy && <p role="status">Loading document sources…</p>}
            <div className="agent-grid">
                {system
                    ? directory.system.map((a) => (
                          <article key={a.id}>
                              <div className="agent-heading">
                                  <Bot size={20} />
                                  <h3>{a.name} Agent</h3>
                                  <span>Registered</span>
                              </div>
                              <p>{a.description}</p>
                              <strong>Registered skills</strong>
                              <div className="skill-list">
                                  {a.skills.map((s) => (
                                      <code key={s}>{s}</code>
                                  ))}
                              </div>
                              <dl>
                                  <dt>Dependencies</dt>
                                  <dd>{a.dependencies.join(", ")}</dd>
                                  <dt>Source · v{a.version}</dt>
                                  <dd>
                                      <code>{a.source}</code>
                                  </dd>
                              </dl>
                              <Stats item={a} open={open} system />
                              <div className="agent-actions">
                                  <button
                                      className="outline"
                                      onClick={() => setRole(a.id)}
                                  >
                                      View details
                                  </button>
                              </div>
                          </article>
                      ))
                    : users.map((a) => (
                          <article key={a.id}>
                              <div className="agent-heading">
                                  <Bot size={20} />
                                  <h3>{a.name}</h3>
                                  <span className={a.selectable ? "" : "muted"}>
                                      {availability(a)}
                                  </span>
                              </div>
                              <p className="agent-description">
                                  {a.instructions}
                              </p>
                              <div className="agent-stats agent-counts">
                                  <span>
                                      <b>{Object.keys(a.skills).length}</b>
                                      System Agents
                                  </span>
                                  <span>
                                      <b>{a.document_count ?? "Account"}</b>
                                      Documents
                                  </span>
                                  <span>
                                      <b>{a.session_count.toLocaleString()}</b>
                                      Sessions
                                  </span>
                              </div>
                              {a.document_count === 0 && a.skills.research && (
                                  <small>
                                      No accessible project evidence selected.
                                  </small>
                              )}
                              <Stats item={a} open={open} system={false} />
                              {actions(a, () => setDetailId(a.id))}
                          </article>
                      ))}
            </div>
        </section>
    );
}

function toggle(list: string[], value: string) {
    return list.includes(value)
        ? list.filter((x) => x !== value)
        : [...list, value];
}

function Editor({
    item,
    docs: initialDocs,
    directory,
    api,
    saved,
    cancel,
}: {
    item?: Managed;
    docs: DocumentRow[];
    directory: Directory;
    api: Api;
    saved: (name: string) => Promise<void>;
    cancel: () => void;
}) {
    const grantable = directory.system.filter((a) => a.project_skills.length);
    const core: Skills = Object.fromEntries(
        directory.system
            .filter((a) => a.required_skills.length)
            .map((a) => [a.id, a.required_skills]),
    );
    const [profile, setProfile] = useState<Profile>(
        item?.profile ?? {
            id: "",
            name: "",
            instructions: "",
            documents: [],
            subjects: [directory.subject!],
            skills: { ...core, tool: ["chat"] },
            max_attempts: 3,
            model_timeout_seconds: 120,
        },
    );
    const [access, setAccess] = useState(profile.subjects?.join(", ") ?? "");
    const [all, setAll] = useState(profile.subjects === null);
    const [enabled, setEnabled] = useState(item?.enabled ?? true);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    function update(change: Partial<Profile>) {
        setError("");
        setProfile({ ...profile, ...change });
    }
    function toggleRole(role: Directory["system"][number]) {
        const skills = { ...profile.skills };
        if (skills[role.id]) delete skills[role.id];
        else
            skills[role.id] =
                role.id === "git"
                    ? ["git_review"]
                    : role.project_skills.length === 1
                      ? [...role.project_skills]
                      : [];
        update({ skills });
    }
    function skill(role: string, name: string) {
        const skills = {
            ...profile.skills,
            [role]: toggle(profile.skills[role] ?? [], name),
        };
        if (!skills[role].length) delete skills[role];
        update({ skills });
    }
    const [docs, setDocs] = useState(initialDocs);
    const [uploading, setUploading] = useState(false);
    const [uploadNote, setUploadNote] = useState("");
    const [uploadError, setUploadError] = useState("");
    async function upload(file: File) {
        setUploading(true);
        setUploadError("");
        setUploadNote("");
        try {
            const data = new FormData();
            data.set("file", file);
            const doc = await api.request<DocumentRow>(
                "/documents",
                "POST",
                data,
            );
            if (!doc.revision)
                throw Error(doc.error || "No indexed revision available.");
            setDocs([
                doc,
                ...docs.filter((d) => d.document_id !== doc.document_id),
            ]);
            setFilter("");
            update({
                documents: [
                    ...new Set([...profile.documents, doc.document_id]),
                ],
                skills: {
                    ...profile.skills,
                    research: [
                        ...new Set([
                            ...(profile.skills.research ?? []),
                            doc.scope,
                        ]),
                    ],
                },
            });
            setUploadNote(
                (doc.duplicate ? "Reused existing index" : "Indexed") +
                    " · " +
                    doc.source +
                    ". Selected with " +
                    doc.scope +
                    " research. Save the agent to apply.",
            );
        } catch (e) {
            setUploadError(message(e));
        } finally {
            setUploading(false);
        }
    }
    const unknown = profile.documents.filter(
        (id) => !docs.some((d) => d.document_id === id),
    );
    const subjects = all
        ? null
        : [
              ...new Set(
                  access
                      .split(",")
                      .map((id) => id.trim())
                      .filter(Boolean),
              ),
          ];
    const visible =
        enabled && (!subjects || subjects.includes(directory.subject!));
    const [filter, setFilter] = useState("");
    function validate() {
        if (!profile.name.trim() || !profile.instructions.trim())
            return "Enter a name and project instructions.";
        if (
            !item &&
            [...directory.user, ...directory.system].some(
                (a) => a.id === profile.id,
            )
        )
            return "Choose an unused agent ID.";
        if (subjects && !subjects.length)
            return "Enter at least one account ID.";
        return issue;
    }
    function capabilityIssue() {
        for (const role of directory.system) {
            const selected = profile.skills[role.id];
            if (
                role.required_skills.some((skill) => !selected?.includes(skill))
            )
                return role.name + " is required.";
            if (selected && !selected.length)
                return (
                    "Choose a skill for " + role.name + " or disable the role."
                );
        }
        if (!profile.skills.research && !profile.skills.tool?.includes("chat"))
            return "Select a research source or the chat skill.";
        if (
            docs.some(
                (d) =>
                    profile.documents.includes(d.document_id) &&
                    !profile.skills.research?.includes(d.scope),
            )
        )
            return "Enable the matching research skill for each selected document.";
    }
    const [testing, setTesting] = useState(false);
    const draft = {
        profile: { ...profile, subjects },
        enabled,
        revision: item?.revision ?? 0,
    };
    const issue = capabilityIssue();
    async function submit() {
        if (testing || busy || uploading) return;
        const problem = validate();
        if (problem) return setError(problem);
        setBusy(true);
        setError("");
        try {
            await api.request(
                item ? "/agents/" + item.id : "/agents",
                item ? "PUT" : "POST",
                draft,
            );
            await saved(profile.name);
        } catch (e) {
            setError(message(e));
            setBusy(false);
        }
    }
    return (
        <section className="page agent-editor">
            <h2>{item ? "Configure " + item.name : "Create User Agent"}</h2>
            <form
                id="agent-config"
                onSubmit={(e) => {
                    e.preventDefault();
                    void submit();
                }}
            >
                <fieldset disabled={busy || uploading || testing}>
                    <div className="profile-preview">
                        <small>
                            Chat preview ·{" "}
                            {visible
                                ? "Available to you"
                                : enabled
                                  ? "Restricted for you"
                                  : "Disabled"}
                        </small>
                        <strong>
                            <Bot size={18} />{" "}
                            {profile.name.trim() || "New assistant"}
                        </strong>
                        <p>
                            {Object.keys(profile.skills).length} System Agents ·{" "}
                            {profile.documents.length} documents ·{" "}
                            {subjects
                                ? subjects.length + " allowed accounts"
                                : "All signed-in accounts"}
                        </p>
                    </div>
                    <h3>Identity and instructions</h3>
                    <p>
                        Choose a permanent ID. The display name appears in Chat.
                    </p>
                    <div className="editor-pair">
                        <label>
                            Agent ID
                            <input
                                required
                                disabled={!!item}
                                pattern="[a-z][a-z0-9_\-]{0,47}"
                                title="Start with a lowercase letter. Use lowercase letters, digits, underscores or hyphens."
                                value={profile.id}
                                onChange={(e) => update({ id: e.target.value })}
                            />
                        </label>
                        <label>
                            Display name
                            <input
                                required
                                maxLength={80}
                                value={profile.name}
                                onChange={(e) =>
                                    update({ name: e.target.value })
                                }
                            />
                        </label>
                    </div>
                    <label>
                        Project instructions
                        <textarea
                            required
                            placeholder="Describe the project, permitted tasks, required evidence and how to handle missing information."
                            maxLength={4000}
                            rows={4}
                            value={profile.instructions}
                            onChange={(e) =>
                                update({ instructions: e.target.value })
                            }
                        />
                    </label>
                    <small>
                        {profile.instructions.length} / 4000 characters
                    </small>
                    <h3>Chat access</h3>
                    <p>
                        Only enabled agents appear for accounts on the access
                        list.
                    </p>
                    <label>
                        <input
                            type="checkbox"
                            checked={enabled}
                            onChange={() => setEnabled(!enabled)}
                        />
                        Enabled for Chat
                    </label>
                    <label>
                        <input
                            type="checkbox"
                            checked={all}
                            onChange={() => setAll(!all)}
                        />
                        Allow all signed-in accounts
                    </label>
                    {!all && (
                        <label>
                            Allowed account IDs (comma-separated)
                            <input
                                required
                                value={access}
                                onChange={(e) => setAccess(e.target.value)}
                            />
                        </label>
                    )}
                    <h3>System Agents and skills</h3>
                    <p>
                        Planning, review and response are required. Account
                        permissions still apply.
                    </p>
                    <WorkflowPreview
                        directory={directory}
                        skills={profile.skills}
                    />
                    {issue && (
                        <p className="evidence-note" role="status">
                            {issue}
                        </p>
                    )}
                    {grantable.map((a) => (
                        <div className="skill-group" key={a.id}>
                            <label className="role-control">
                                <input
                                    type="checkbox"
                                    aria-label={"Enable " + a.name + " role"}
                                    disabled={!!core[a.id]}
                                    checked={!!profile.skills[a.id]}
                                    onChange={() => toggleRole(a)}
                                />
                                <b>{a.name}</b>
                                <small>
                                    {core[a.id]
                                        ? "Required"
                                        : profile.skills[a.id]
                                          ? profile.skills[a.id].length +
                                            " selected"
                                          : "Off"}
                                </small>
                            </label>
                            <small>{a.description}</small>
                            <div>
                                {a.project_skills.map((s) => (
                                    <label key={s}>
                                        <input
                                            type="checkbox"
                                            disabled={!!core[a.id]}
                                            checked={
                                                profile.skills[a.id]?.includes(
                                                    s,
                                                ) ?? false
                                            }
                                            onChange={() => skill(a.id, s)}
                                        />
                                        {s}
                                        {directory.skills.some(
                                            (k) =>
                                                k.role === a.id &&
                                                k.name === s &&
                                                k.requires_approval,
                                        )
                                            ? " (approval required)"
                                            : ""}
                                    </label>
                                ))}
                            </div>
                        </div>
                    ))}
                    <h3>Project documents</h3>
                    <p>
                        Only assigned documents the caller can access are
                        searched. Uploads stay in your personal Documents even
                        if you cancel. Saving an assignment does not grant
                        others access.
                    </p>
                    <label>
                        Upload and select a document
                        <input
                            type="file"
                            accept={documentFormats}
                            onChange={(e) => {
                                const file = e.currentTarget.files?.[0];
                                e.currentTarget.value = "";
                                if (file) void upload(file);
                            }}
                        />
                    </label>
                    {uploading && <p role="status">Indexing document…</p>}
                    {uploadNote && <p role="status">{uploadNote}</p>}
                    {uploadError && <p role="alert">{uploadError}</p>}
                    {profile.skills.research &&
                        !docs.some(
                            (d) =>
                                profile.documents.includes(d.document_id) &&
                                profile.skills.research.includes(d.scope),
                        ) && (
                            <p className="evidence-note">
                                No accessible project evidence selected.
                                Research needs an accessible indexed source.
                            </p>
                        )}
                    {docs.length > 0 && (
                        <input
                            type="search"
                            placeholder="Filter indexed documents"
                            aria-label="Filter indexed documents"
                            value={filter}
                            onChange={(e) => setFilter(e.target.value)}
                        />
                    )}
                    {docs
                        .filter((d) =>
                            d.source
                                .toLowerCase()
                                .includes(filter.toLowerCase()),
                        )
                        .map((d) => (
                            <div className="source-row" key={d.document_id}>
                                <label>
                                    <input
                                        type="checkbox"
                                        checked={profile.documents.includes(
                                            d.document_id,
                                        )}
                                        onChange={() =>
                                            update({
                                                documents: toggle(
                                                    profile.documents,
                                                    d.document_id,
                                                ),
                                            })
                                        }
                                    />
                                    {d.source} · {d.scope}
                                </label>
                                <DocumentInfo doc={d} api={api} />
                            </div>
                        ))}
                    {unknown.map((id) => (
                        <label key={id}>
                            <input
                                type="checkbox"
                                checked
                                onChange={() =>
                                    update({
                                        documents: toggle(
                                            profile.documents,
                                            id,
                                        ),
                                    })
                                }
                            />
                            Unavailable source · {id}
                        </label>
                    ))}
                    <h3>Execution limits</h3>
                    <div className="editor-pair">
                        <label>
                            Maximum attempts
                            <input
                                type="number"
                                required
                                min={1}
                                max={3}
                                value={profile.max_attempts || ""}
                                onChange={(e) =>
                                    update({
                                        max_attempts: Number(e.target.value),
                                    })
                                }
                            />
                        </label>
                        <label>
                            Model timeout (seconds)
                            <input
                                type="number"
                                required
                                min={0.001}
                                step="any"
                                max={120}
                                value={profile.model_timeout_seconds || ""}
                                onChange={(e) =>
                                    update({
                                        model_timeout_seconds: Number(
                                            e.target.value,
                                        ),
                                    })
                                }
                            />
                        </label>
                    </div>
                    {item && (
                        <p>
                            Configuration changes require a new chat. Earlier
                            chats remain readable.
                        </p>
                    )}
                    <details className="agent-preview">
                        <summary>Review configuration</summary>
                        <AgentSummary
                            agent={{
                                ...profile,
                                document_count: profile.documents.length,
                            }}
                            system={directory.system}
                        />
                        <p>
                            {!enabled
                                ? "Hidden from Chat"
                                : visible
                                  ? "Available to you in Chat"
                                  : "Your account is outside this access list."}
                        </p>
                    </details>
                </fieldset>
            </form>
            <Playground
                api={api}
                id={profile.id}
                draft={draft}
                research={!!profile.skills.research?.length}
                creating={!item}
                blocked={busy || uploading}
                onBusy={setTesting}
                issue={
                    validate() ||
                    (!/^[a-z][a-z0-9_-]{0,47}$/.test(profile.id)
                        ? "Enter a valid agent ID."
                        : subjects && !subjects.includes(directory.subject!)
                          ? "Your account must be allowed to test this draft."
                          : undefined)
                }
            />
            {error && <p role="alert">{error}</p>}
            <fieldset disabled={busy || uploading || testing}>
                <div className="agent-actions">
                    <button
                        type="submit"
                        form="agent-config"
                        className="primary"
                    >
                        {busy ? "Saving…" : "Save agent"}
                    </button>
                    <button type="button" className="outline" onClick={cancel}>
                        Cancel
                    </button>
                </div>
            </fieldset>
        </section>
    );
}
