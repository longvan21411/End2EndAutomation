import { useEffect, useState, useRef } from "react";
import type { Directory, UserAgent } from "./agents";
import { errorText, type Api } from "./api";
import "./requirement-workspace.css";

type Row = Record<string, any>;
type Pin = {
    requirement_id: string;
    revision: number;
    requirement_key: string;
};
const sections = {
    drafts: "Requirements",
    sources: "Documents",
    profile: "Profile",
    knowledge: "Knowledge",
    conflicts: "Conflicts",
    clarifications: "Clarifications",
    specifications: "Reviews",
    baselines: "Baselines",
    stories: "Stories",
    changes: "Changes",
    cases: "Test plans",
    trace: "Traceability",
    compliance: "Compliance",
    reviews: "Decisions",
    answers: "Answers",
    "change-decisions": "Change history",
    report: "Report",
};
type Section = keyof typeof sections;
const title = (key: string) =>
    key.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const idPattern = /^[0-9a-f-]{36}$/;
function Evidence({ value }: { value: Row }) {
    return (
        <details>
            <summary>Evidence and identifiers</summary>
            <pre>{JSON.stringify(value, null, 2)}</pre>
        </details>
    );
}
function Action({
    label,
    fields = [],
    onSubmit,
    children,
}: {
    label: string;
    fields?: string[];
    onSubmit: (data: Record<string, string>) => void;
    children?: React.ReactNode;
}) {
    return (
        <form
            onSubmit={(e) => {
                e.preventDefault();
                onSubmit(
                    Object.fromEntries(new FormData(e.currentTarget)) as Record<
                        string,
                        string
                    >,
                );
            }}
        >
            {fields.map((name) => (
                <label key={name}>
                    {title(name)}
                    {["wording", "rationale", "markdown", "answer"].includes(
                        name,
                    ) ? (
                        <textarea name={name} required />
                    ) : (
                        <input name={name} required maxLength={500} />
                    )}
                </label>
            ))}
            {children}
            <button type="submit">{label}</button>
        </form>
    );
}
export function RequirementWorkspace({
    projects,
    directory,
    api,
    close,
}: {
    projects: UserAgent[];
    directory: Directory;
    api: Api;
    close: () => void;
}) {
    const [selected, select] = useState(projects[0].id);
    const project = projects.find((p) => p.id === selected) || projects[0];
    return (
        <section
            className="page agent-directory req"
            aria-label="Requirement workspace"
        >
            <header>
                <div>
                    <button onClick={close}>← Agent Management</button>
                    <h2>Requirements</h2>
                </div>
                <label>
                    Requirement project
                    <select
                        value={project.id}
                        onChange={(e) => select(e.target.value)}
                    >
                        {projects.map((p) => (
                            <option key={p.id} value={p.id}>
                                {p.name}
                            </option>
                        ))}
                    </select>
                </label>
            </header>
            <Project
                key={JSON.stringify([
                    directory.subject,
                    project.id,
                    project.version,
                    project.skills,
                ])}
                project={project}
                directory={directory}
                api={api}
            />
        </section>
    );
}
function Project({
    project,
    directory,
    api,
}: {
    project: UserAgent;
    directory: Directory;
    api: Api;
}) {
    const base = "/agents/" + encodeURIComponent(project.id) + "/requirements/";
    const [tab, setTab] = useState<Section>("drafts"),
        [profile, setProfile] = useState<Row>(),
        [items, setItems] = useState<Row[]>([]),
        [selected, select] = useState<Pin[]>([]),
        [detail, show] = useState<Row>(),
        [result, setResult] = useState<Row>(),
        [busy, setBusy] = useState(false),
        [error, setError] = useState(""),
        [message, notify] = useState(""),
        [query, setQuery] = useState(""),
        [page, setPage] = useState(0),
        [more, setMore] = useState(false),
        [format, setFormat] = useState("json");
    const epoch = useRef(0),
        heading = useRef<HTMLHeadingElement>(null),
        notice = useRef<HTMLDivElement>(null);
    const [retry, setRetry] = useState<() => void>();
    const revision = profile?.revision || 0;
    const members = selected.map(({ requirement_id, revision }) => ({
        requirement_id,
        revision,
    }));
    const get = (path: string) => api.request<Row>(base + path);
    const write = (
        path: string,
        data: Row,
        key = crypto.randomUUID(),
        method = "POST",
    ) => api.request<Row>(base + path, method, data, key);
    async function run(
        task: () => Promise<Row>,
        success: (data: Row) => void,
        ok: string,
    ) {
        const token = ++epoch.current;
        setError("");
        notify("");
        setBusy(true);
        setRetry(undefined);
        try {
            const data = await task();
            if (epoch.current !== token) return;
            if (!data || typeof data !== "object" || Array.isArray(data))
                throw Error("Malformed workspace response.");
            success(data);
            notify(ok);
        } catch (e) {
            if (epoch.current !== token) return;
            const code = (e as { status?: number }).status;
            if (code === 403 || code === 401 || code === 404) {
                setProfile(undefined);
                select([]);
                show(undefined);
                setItems([]);
                setResult(undefined);
                setQuery("");
            } else if (!code || code >= 500)
                setRetry(() => () => run(task, success, ok));
            setError(
                code === 409
                    ? "This revision or operation is stale. Refresh before trying again."
                    : errorText(e),
            );
            requestAnimationFrame(() => notice.current?.focus());
        } finally {
            if (epoch.current === token) setBusy(false);
        }
    }
    function load(section = tab, n = 0, filter = query) {
        setTab(section);
        setPage(n);
        setQuery(filter);
        setItems([]);
        setResult(undefined);
        show(undefined);
        setMore(false);
        run(
            async () => {
                const p = await get("profile");
                if (
                    !Number.isInteger(p?.revision) ||
                    p.revision < 0 ||
                    (p.revision && !p.policy?.stakeholders)
                )
                    throw Error("Malformed project profile.");
                if (section === "report") {
                    const report = await write("report", {
                        profile_revision: p.revision,
                    });
                    if (
                        report?.definition !== "requirement-report-v1" ||
                        typeof report.quality_state !== "string" ||
                        typeof report.usage?.state !== "string" ||
                        !Array.isArray(report.trend) ||
                        !Array.isArray(report.activity) ||
                        !Array.isArray(report.baselines)
                    )
                        throw Error("Malformed project report.");
                    return { p, items: [], report };
                }
                if (section === "sources")
                    return { p, items: await api.list<Row>(base + "sources") };
                if (
                    ["knowledge", "profile", "trace", "compliance"].includes(
                        section,
                    )
                )
                    return { p, items: [] };
                const list = await write("workspace", {
                    kind: section,
                    page: n,
                    query: filter,
                    profile_revision: p.revision,
                });
                return { p, ...list };
            },
            (data) => {
                if (
                    !Array.isArray(data.items) ||
                    data.items.some(
                        (row: Row) =>
                            !row ||
                            !idPattern.test(
                                row.requirement_id ||
                                    row.record_id ||
                                    row.source_id,
                            ) ||
                            (section === "drafts" &&
                                typeof row.wording !== "string"),
                    )
                )
                    throw Error("Malformed workspace results.");
                if (profile && profile.revision !== data.p.revision) select([]);
                setProfile(data.p);
                setResult(data.report);
                setItems(data.items);
                setMore(Boolean(data.more));
            },
            "",
        );
    }
    useEffect(() => {
        load("drafts", 0, "");
        return () => {
            epoch.current++;
        };
    }, []);
    function switchTo(section: Section) {
        load(section, 0, "");
        requestAnimationFrame(() => heading.current?.focus());
    }
    function act(path: string, data: Row, next?: Section, method = "POST") {
        const key = crypto.randomUUID();
        const body =
            path === "profile" ||
            path === "knowledge" ||
            data instanceof FormData
                ? data
                : { ...data, profile_revision: revision };
        run(
            () => write(path, body, key, method),
            (value) => {
                if (next) {
                    if (next === "drafts" || next === "profile") select([]);
                    switchTo(next);
                } else {
                    setResult(value);
                    requestAnimationFrame(() => notice.current?.focus());
                }
            },
            "Action completed.",
        );
    }
    function open(row: Row) {
        const id = row.record_id;
        setResult(undefined);
        if (tab === "drafts" || tab === "sources") {
            show(row);
            requestAnimationFrame(() =>
                document.getElementById("req-detail")?.focus(),
            );
            return;
        }
        const prefix = ["changes", "answers", "change-decisions"].includes(tab)
            ? "records/"
            : "";
        run(
            () =>
                get(
                    tab === "reviews"
                        ? "specifications/" + row.packet + "/review"
                        : prefix + tab + "/" + id,
                ),
            (value) => {
                if (value.record_id !== id) throw Error("Malformed record.");
                show({ ...value, owned: row.owned });
                requestAnimationFrame(() =>
                    document.getElementById("req-detail")?.focus(),
                );
            },
            "",
        );
    }
    function download() {
        run(
            () =>
                api.request<Blob>(base + "export", "POST", {
                    members,
                    format,
                    profile_revision: revision,
                }),
            (data) => {
                if (!(data instanceof Blob)) throw Error("Invalid export.");
                const url = URL.createObjectURL(data),
                    a = document.createElement("a");
                a.href = url;
                a.download = "requirements." + format;
                a.click();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
            },
            "Snapshot downloaded.",
        );
    }
    const d = detail,
        ref = d ? { packet: d.record_id, digest: d.digest } : {};
    const filtered = ![
        "report",
        "knowledge",
        "profile",
        "sources",
        "trace",
        "compliance",
    ].includes(tab);
    const selectedList = (
        <div className="req-actions">
            <strong>{selected.length} selected</strong>
            {selected.length > 0 && (
                <>
                    <span>
                        {selected
                            .map((p) => p.requirement_key + " v" + p.revision)
                            .join(", ")}
                    </span>
                    <button onClick={() => select([])}>Clear selection</button>
                </>
            )}
        </div>
    );
    return (
        <>
            <nav aria-label="Requirement sections">
                {(Object.keys(sections) as Section[]).map((k) => (
                    <button
                        key={k}
                        hidden={
                            k === "report" &&
                            !project.skills.requirement?.includes(
                                "requirement_report",
                            )
                        }
                        aria-pressed={tab === k}
                        onClick={() => switchTo(k)}
                    >
                        {sections[k]}
                    </button>
                ))}
            </nav>
            <div className="req-actions">
                <h3 ref={heading} tabIndex={-1}>
                    {sections[tab]}
                </h3>
                <button onClick={() => load(tab, page)}>Refresh</button>
                {profile && <span>Profile v{revision}</span>}
            </div>
            <div tabIndex={-1} ref={notice} role={error ? "alert" : "status"}>
                {busy ? "Loading…" : error || message}{" "}
                {error && (
                    <button onClick={() => (retry ? retry() : load(tab, page))}>
                        Retry workspace
                    </button>
                )}
            </div>
            {profile && (
                <fieldset disabled={busy}>
                    {tab === "profile" && (
                        <>
                            <p>
                                Set decision authority, mandatory fields and
                                terminology. A policy change requires fresh
                                source revisions.
                            </p>
                            {directory.can_manage ? (
                                <form
                                    key={revision}
                                    onSubmit={(e) => {
                                        e.preventDefault();
                                        const f = new FormData(e.currentTarget);
                                        try {
                                            const reviewer = String(
                                                    f.get("reviewer"),
                                                ),
                                                actor = directory.subject!;
                                            const policy = revision
                                                ? JSON.parse(
                                                      String(f.get("policy")),
                                                  )
                                                : {
                                                      decision_owner: actor,
                                                      stakeholders: {
                                                          [actor]: {
                                                              role: "owner",
                                                              responsibility:
                                                                  "Decide scope",
                                                          },
                                                          [reviewer]: {
                                                              role: "reviewer",
                                                              responsibility:
                                                                  "Review evidence",
                                                          },
                                                      },
                                                      review_roles: [
                                                          "reviewer",
                                                      ],
                                                      glossary: {
                                                          [String(
                                                              f.get("term"),
                                                          )]: f.get("meaning"),
                                                      },
                                                      mandatory_fields: [
                                                          "actor",
                                                          "outcome",
                                                      ],
                                                      id_format: "REQ-######",
                                                  };
                                            act(
                                                "profile",
                                                {
                                                    expected_revision: revision,
                                                    policy,
                                                },
                                                "profile",
                                                "PUT",
                                            );
                                        } catch {
                                            setError("Check the policy JSON.");
                                        }
                                    }}
                                >
                                    {revision ? (
                                        <label>
                                            Policy JSON
                                            <textarea
                                                rows={15}
                                                name="policy"
                                                defaultValue={JSON.stringify(
                                                    profile.policy,
                                                    null,
                                                    2,
                                                )}
                                            />
                                        </label>
                                    ) : (
                                        <>
                                            <label>
                                                Reviewer account
                                                <input
                                                    name="reviewer"
                                                    required
                                                />
                                            </label>
                                            <label>
                                                Glossary term
                                                <input name="term" required />
                                            </label>
                                            <label>
                                                Definition
                                                <input
                                                    name="meaning"
                                                    required
                                                />
                                            </label>
                                        </>
                                    )}
                                    <button>Save profile</button>
                                </form>
                            ) : (
                                <Evidence value={profile} />
                            )}
                        </>
                    )}
                    {tab === "knowledge" && (
                        <>
                            <Action
                                label="Search guidance"
                                fields={["query"]}
                                onSubmit={(f) =>
                                    act("knowledge/search", {
                                        ...f,
                                        profile_revision: revision || undefined,
                                    })
                                }
                            />
                            {directory.can_manage && (
                                <details>
                                    <summary>
                                        Publish reviewed reference
                                    </summary>
                                    <Action
                                        fields={[
                                            "title",
                                            "owner",
                                            "edition",
                                            "url",
                                            "rights",
                                            "sha256",
                                            "markdown",
                                        ]}
                                        label="Publish reference"
                                        onSubmit={(f) =>
                                            act("knowledge", {
                                                ...f,
                                                approved: true,
                                                expected_revision: Number(
                                                    f.expected_revision,
                                                ),
                                            })
                                        }
                                    >
                                        <label>
                                            Reference type
                                            <select name="kind">
                                                {[
                                                    "standard",
                                                    "interface",
                                                    "glossary",
                                                    "decision",
                                                    "baseline",
                                                    "template",
                                                ].map((k) => (
                                                    <option key={k}>{k}</option>
                                                ))}
                                            </select>
                                        </label>
                                        <label>
                                            Current revision
                                            <input
                                                name="expected_revision"
                                                type="number"
                                                defaultValue="0"
                                            />
                                        </label>
                                        <label>
                                            <input type="checkbox" required /> I
                                            confirm approval and usage rights
                                        </label>
                                    </Action>
                                </details>
                            )}
                        </>
                    )}
                    {tab === "sources" && (
                        <form
                            onSubmit={(e) => {
                                e.preventDefault();
                                const form = new FormData(e.currentTarget);
                                form.set("profile_revision", String(revision));
                                act("sources", form, "sources");
                            }}
                        >
                            <label>
                                Requirement file
                                <input name="file" type="file" required />
                            </label>
                            <label>
                                Existing revision for replacement
                                <input
                                    type="number"
                                    min="0"
                                    name="expected_revision"
                                    defaultValue="0"
                                    required
                                />
                            </label>
                            <label>
                                <input
                                    type="checkbox"
                                    required
                                    name="approved"
                                    value="true"
                                />{" "}
                                Approved for private import
                            </label>
                            <button>Import document</button>
                        </form>
                    )}
                    {filtered && (
                        <form
                            className="req-actions"
                            onSubmit={(e) => {
                                e.preventDefault();
                                load(tab, 0, query);
                            }}
                        >
                            <label>
                                Filter {sections[tab]}
                                <input
                                    type="search"
                                    value={query}
                                    onChange={(e) => setQuery(e.target.value)}
                                    maxLength={160}
                                />
                            </label>
                            <button>Search records</button>
                        </form>
                    )}
                    {[
                        "drafts",
                        "specifications",
                        "conflicts",
                        "clarifications",
                        "stories",
                        "changes",
                        "trace",
                    ].includes(tab) && selectedList}
                    {tab === "drafts" && selected.length > 0 && (
                        <div className="req-actions">
                            <label>
                                Snapshot format
                                <select
                                    value={format}
                                    onChange={(e) => setFormat(e.target.value)}
                                >
                                    {["json", "md", "xlsx", "pdf"].map((f) => (
                                        <option key={f} value={f}>
                                            {f.toUpperCase()}
                                        </option>
                                    ))}
                                </select>
                            </label>
                            <button onClick={download}>Export selected</button>
                        </div>
                    )}
                    {tab === "specifications" && selected.length > 0 && (
                        <Action
                            label="Submit for review"
                            fields={["goal", "scope"]}
                            onSubmit={(f) =>
                                act(
                                    "specifications",
                                    { ...f, members },
                                    "specifications",
                                )
                            }
                        >
                            <label>
                                Share packet with
                                <select name="reviewer" required>
                                    <option value="">Choose reviewer</option>
                                    {Object.entries(
                                        profile.policy?.stakeholders || {},
                                    )
                                        .filter(
                                            ([id, x]) =>
                                                id !== directory.subject &&
                                                profile.policy.review_roles.includes(
                                                    (x as Row).role,
                                                ),
                                        )
                                        .map(([id]) => (
                                            <option key={id}>{id}</option>
                                        ))}
                                </select>
                            </label>
                        </Action>
                    )}
                    {tab === "stories" && selected.length > 0 && (
                        <Action
                            label="Generate story"
                            fields={[
                                "epic",
                                "feature",
                                "persona",
                                "need",
                                "benefit",
                            ]}
                            onSubmit={(f) =>
                                act(
                                    "stories",
                                    {
                                        ...f,
                                        members,
                                        previous: f.previous || undefined,
                                    },
                                    "stories",
                                )
                            }
                        >
                            <label>
                                Previous story record (optional)
                                <input name="previous" />
                            </label>
                        </Action>
                    )}
                    {tab === "changes" && selected.length > 0 && (
                        <Action
                            label="Compare with baseline"
                            fields={["baseline", "risk", "rationale"]}
                            onSubmit={(f) =>
                                act("changes", { ...f, members }, "changes")
                            }
                        />
                    )}
                    {tab === "conflicts" && (
                        <button
                            disabled={!selected.length}
                            onClick={() =>
                                act("conflicts", { members }, "conflicts")
                            }
                        >
                            Check selection
                        </button>
                    )}
                    {tab === "clarifications" && (
                        <button
                            disabled={!selected.length}
                            onClick={() =>
                                act(
                                    "clarifications",
                                    { members },
                                    "clarifications",
                                )
                            }
                        >
                            Ask about selection
                        </button>
                    )}
                    {tab === "trace" && (
                        <>
                            <Action
                                label="Show coverage"
                                fields={["baseline"]}
                                onSubmit={(f) =>
                                    act("traceability", {
                                        baseline: f.baseline,
                                        build: f.build || undefined,
                                        reverse: f.reverse || undefined,
                                    })
                                }
                            >
                                <label>
                                    Build (optional)
                                    <input name="build" />
                                </label>
                                <label>
                                    Reverse endpoint (optional)
                                    <input name="reverse" />
                                </label>
                            </Action>
                            {members.length === 1 && (
                                <Action
                                    label="Confirm artifact link"
                                    fields={["artifact", "digest", "rationale"]}
                                    onSubmit={(f) =>
                                        act("links", {
                                            ...f,
                                            source: members[0],
                                        })
                                    }
                                >
                                    <label>
                                        Relation
                                        <select name="relation">
                                            {[
                                                "design",
                                                "commit",
                                                "case",
                                                "run",
                                            ].map((k) => (
                                                <option key={k}>{k}</option>
                                            ))}
                                        </select>
                                    </label>
                                </Action>
                            )}
                            {members.length === 2 && (
                                <Action
                                    label="Confirm dependency"
                                    fields={["rationale"]}
                                    onSubmit={(f) =>
                                        act("links", {
                                            ...f,
                                            source: members[0],
                                            target: members[1],
                                            relation: "requires",
                                        })
                                    }
                                />
                            )}
                        </>
                    )}
                    {tab === "compliance" && (
                        <Action
                            fields={["baseline", "build"]}
                            label="Assess build"
                            onSubmit={(f) => act("compliance", f)}
                        />
                    )}
                    {(filtered || tab === "sources") && (
                        <>
                            {!items.length && !busy && !error && (
                                <p>No records found.</p>
                            )}
                            {items.map((r) => (
                                <article
                                    key={
                                        r.record_id ||
                                        r.source_id + r.requirement_key
                                    }
                                >
                                    {tab === "drafts" && (
                                        <label>
                                            <input
                                                type="checkbox"
                                                checked={selected.some(
                                                    (p) =>
                                                        p.requirement_id ===
                                                        r.requirement_id,
                                                )}
                                                onChange={(e) =>
                                                    select(
                                                        e.target.checked
                                                            ? [
                                                                  ...selected,
                                                                  r as Pin,
                                                              ]
                                                            : selected.filter(
                                                                  (p) =>
                                                                      p.requirement_id !==
                                                                      r.requirement_id,
                                                              ),
                                                    )
                                                }
                                            />{" "}
                                            {r.requirement_key} · v{r.revision}
                                        </label>
                                    )}
                                    <p>{r.wording || r.filename || r.title}</p>
                                    {r.record_id && (
                                        <small>
                                            {r.record_id} · {r.created_at}
                                        </small>
                                    )}
                                    <button onClick={() => open(r)}>
                                        Open{" "}
                                        {r.requirement_key ||
                                            r.filename ||
                                            r.title}
                                    </button>
                                </article>
                            ))}
                            {filtered && (
                                <div className="req-actions">
                                    <button
                                        disabled={!page}
                                        onClick={() => load(tab, page - 1)}
                                    >
                                        Previous
                                    </button>
                                    Page {page + 1}
                                    <button
                                        disabled={!more}
                                        onClick={() => load(tab, page + 1)}
                                    >
                                        Next
                                    </button>
                                </div>
                            )}
                        </>
                    )}
                    {d && (
                        <article
                            id="req-detail"
                            tabIndex={-1}
                            key={d.record_id || d.requirement_id || d.source_id}
                        >
                            <h3>
                                {d.requirement_key ||
                                    d.filename ||
                                    d.business?.proposed_goal ||
                                    sections[tab]}
                            </h3>
                            {tab === "sources" && (
                                <>
                                    <p>
                                        Revision {d.revision} · {d.status} ·{" "}
                                        {d.block_count} blocks
                                    </p>
                                    <button
                                        onClick={() =>
                                            act(
                                                "sources/" +
                                                    d.source_id +
                                                    "/extract",
                                                {
                                                    source_revision: d.revision,
                                                    limit: 100,
                                                },
                                            )
                                        }
                                    >
                                        Extract requirements
                                    </button>
                                </>
                            )}
                            {tab === "drafts" && (
                                <>
                                    <form
                                        onSubmit={(e) => {
                                            e.preventDefault();
                                            act(
                                                "drafts/" + d.requirement_id,
                                                {
                                                    expected_revision:
                                                        d.revision,
                                                    wording: new FormData(
                                                        e.currentTarget,
                                                    ).get("wording"),
                                                },
                                                "drafts",
                                                "PUT",
                                            );
                                        }}
                                    >
                                        <label>
                                            Draft wording
                                            <textarea
                                                name="wording"
                                                required
                                                defaultValue={d.wording}
                                            />
                                        </label>
                                        <button>Save draft</button>
                                    </form>
                                    <button
                                        onClick={() =>
                                            act(
                                                "drafts/" +
                                                    d.requirement_id +
                                                    "/quality",
                                                {},
                                            )
                                        }
                                    >
                                        Analyze quality
                                    </button>
                                    {d.revision > 1 && (
                                        <button
                                            onClick={() =>
                                                run(
                                                    () =>
                                                        get(
                                                            "drafts/" +
                                                                d.requirement_id +
                                                                "/" +
                                                                (d.revision -
                                                                    1),
                                                        ),
                                                    setResult,
                                                    "Previous revision loaded.",
                                                )
                                            }
                                        >
                                            Compare previous version
                                        </button>
                                    )}
                                </>
                            )}
                            {d.members?.map((m: Row) => (
                                <p key={m.requirement_id}>
                                    <b>
                                        {m.requirement_key} · v{m.revision}
                                    </b>{" "}
                                    {m.wording}
                                </p>
                            ))}
                            {d.blocked && (
                                <p role="alert">
                                    Resolve blocking questions before approval.
                                </p>
                            )}
                            {tab === "specifications" &&
                                (d.owned ? (
                                    <button
                                        onClick={() =>
                                            run(
                                                () =>
                                                    get(
                                                        "specifications/" +
                                                            d.record_id +
                                                            "/review",
                                                    ),
                                                setResult,
                                                "Decision loaded.",
                                            )
                                        }
                                    >
                                        Check decision
                                    </button>
                                ) : (
                                    <Action
                                        fields={["rationale"]}
                                        label="Record review"
                                        onSubmit={(f) =>
                                            act(
                                                "reviews",
                                                { ...ref, ...f },
                                                "reviews",
                                            )
                                        }
                                    >
                                        <label>
                                            Outcome
                                            <select required name="outcome">
                                                <option value="">
                                                    Choose decision
                                                </option>
                                                <option
                                                    value="approve"
                                                    disabled={d.blocked}
                                                >
                                                    Approve
                                                </option>
                                                <option value="reject">
                                                    Reject
                                                </option>
                                            </select>
                                        </label>
                                    </Action>
                                ))}
                            {tab === "stories" && (
                                <>
                                    <p>
                                        Story v{d.revision} · {d.state}
                                    </p>
                                    <p>{d.proposal.story}</p>
                                    {d.criteria.map((c: Row) => (
                                        <p key={c.id}>
                                            {c.path} · {c.then}
                                        </p>
                                    ))}
                                    {d.state === "draft" && (
                                        <Action
                                            fields={["rationale"]}
                                            label="Mark ready"
                                            onSubmit={(f) =>
                                                act(
                                                    "readiness",
                                                    {
                                                        ...f,
                                                        story: d.record_id,
                                                        digest: d.digest,
                                                    },
                                                    "stories",
                                                )
                                            }
                                        />
                                    )}
                                    {d.state === "ready" && (
                                        <button
                                            onClick={() =>
                                                act(
                                                    "cases",
                                                    { story: d.record_id },
                                                    "cases",
                                                )
                                            }
                                        >
                                            Generate test cases
                                        </button>
                                    )}
                                </>
                            )}
                            {tab === "cases" && d.status === "proposal" && (
                                <Action
                                    fields={["rationale"]}
                                    label="Review test plan"
                                    onSubmit={(f) =>
                                        act(
                                            "case-reviews",
                                            {
                                                ...f,
                                                plan: d.record_id,
                                                digest: d.digest,
                                            },
                                            "cases",
                                        )
                                    }
                                />
                            )}
                            {tab === "changes" && (
                                <Action
                                    fields={["rationale"]}
                                    label="Record change decision"
                                    onSubmit={(f) =>
                                        act(
                                            "change-decisions",
                                            {
                                                ...f,
                                                change: d.record_id,
                                                digest: d.digest,
                                            },
                                            "change-decisions",
                                        )
                                    }
                                >
                                    <label>
                                        Decision
                                        <select name="outcome" required>
                                            <option value="">
                                                Choose decision
                                            </option>
                                            <option>accept</option>
                                            <option>reject</option>
                                        </select>
                                    </label>
                                </Action>
                            )}
                            {tab === "clarifications" &&
                                [
                                    ...d.questions.blocking,
                                    ...d.questions.advisory,
                                ].map((q: Row) => (
                                    <details key={q.question}>
                                        <summary>
                                            {q.state} · {q.prompt}
                                        </summary>
                                        {q.state !== "resolved" && (
                                            <Action
                                                fields={["rationale"]}
                                                label="Record answer"
                                                onSubmit={(f) =>
                                                    act(
                                                        "answers",
                                                        {
                                                            ...f,
                                                            thread: d.record_id,
                                                            question:
                                                                q.question,
                                                            expected_head:
                                                                q.head,
                                                            wording:
                                                                f.wording ||
                                                                undefined,
                                                            answer:
                                                                f.answer ||
                                                                undefined,
                                                        },
                                                        "clarifications",
                                                    )
                                                }
                                            >
                                                <label>
                                                    Target
                                                    <select name="target">
                                                        {q.targets.map(
                                                            (t: string) => (
                                                                <option key={t}>
                                                                    {t}
                                                                </option>
                                                            ),
                                                        )}
                                                    </select>
                                                </label>
                                                <label>
                                                    Decision
                                                    <select name="decision">
                                                        <option>defer</option>
                                                        <option>reject</option>
                                                        <option>accept</option>
                                                    </select>
                                                </label>
                                                <label>
                                                    Answer
                                                    <input name="answer" />
                                                </label>
                                                <label>
                                                    Replacement wording
                                                    <textarea name="wording" />
                                                </label>
                                            </Action>
                                        )}
                                    </details>
                                ))}
                            <Evidence value={d} />
                        </article>
                    )}
                    {tab === "report" && result && (
                        <article>
                            <h4>Quality and coverage</h4>
                            <p>
                                {result.checked} of {result.drafts} current
                                drafts checked · {result.blockers} open blockers
                                · {result.document_revisions} document revisions
                            </p>
                            <p>
                                Quality data:{" "}
                                {result.quality_state.replaceAll("_", " ")}.
                                Generated {result.generated_at}.
                            </p>
                            <details>
                                <summary>
                                    Recent quality checks ({result.trend.length}
                                    )
                                </summary>
                                <ol>
                                    {result.trend.map((t: Row, i: number) => (
                                        <li key={i}>
                                            {t.created_at} · {t.findings}{" "}
                                            findings · {t.request_id}
                                        </li>
                                    ))}
                                </ol>
                            </details>
                            <h4>Latest baselines</h4>
                            {result.baselines.length === 0 && (
                                <p>No baselines.</p>
                            )}
                            {result.baselines.map((b: Row) => (
                                <p key={b.record_id}>
                                    {b.created_at} · {b.current_members} of{" "}
                                    {b.members} revisions current
                                </p>
                            ))}
                            {result.member_delta !== null && (
                                <p>
                                    Change in baseline size:{" "}
                                    {result.member_delta}
                                </p>
                            )}
                            <h4>My project usage</h4>
                            <p>
                                Requirement workflows ·{" "}
                                {result.usage.state.replaceAll("_", " ")} ·{" "}
                                {result.usage.calls} calls ·{" "}
                                {result.usage.known_tokens ?? "Unknown"} tokens
                                · cost unknown
                            </p>
                            <details>
                                <summary>
                                    Recent activity ({result.activity.length})
                                </summary>
                                <ol>
                                    {result.activity.map((a: Row) => (
                                        <li key={a.usage_id}>
                                            {a.created_at} · {a.workflow_status}{" "}
                                            · {a.status} ·{" "}
                                            {a.request_id || a.workflow_id}
                                        </li>
                                    ))}
                                </ol>
                            </details>
                            <details>
                                <summary>Report data and filters</summary>
                                <pre>{JSON.stringify(result, null, 2)}</pre>
                            </details>
                        </article>
                    )}
                    {tab !== "report" && result && (
                        <article>
                            <h3>Action result</h3>
                            {result.next_block && (
                                <button
                                    onClick={() =>
                                        act(
                                            "sources/" +
                                                result.source_id +
                                                "/extract",
                                            {
                                                source_revision:
                                                    result.source_revision,
                                                after_block: result.next_block,
                                                limit: 100,
                                            },
                                        )
                                    }
                                >
                                    Extract next batch
                                </button>
                            )}
                            {result.status && <p>{result.status}</p>}
                            {result.wording && (
                                <p>
                                    v{result.revision} · {result.wording}
                                </p>
                            )}
                            {result.outcome && (
                                <p>
                                    {result.outcome} · {result.rationale}
                                </p>
                            )}
                            {result.outcome === "approve" && (
                                <Action
                                    label="Freeze baseline"
                                    fields={["name"]}
                                    onSubmit={(f) =>
                                        act(
                                            "baselines",
                                            {
                                                ...ref,
                                                ...f,
                                                approval: result.record_id,
                                            },
                                            "baselines",
                                        )
                                    }
                                />
                            )}
                            {result.findings?.map((f: Row) => (
                                <details key={f.finding_id}>
                                    <summary>
                                        {f.state} · {f.rationale}
                                    </summary>
                                    <p>{f.suggested_fix}</p>
                                    {f.state !== "dismissed" && (
                                        <Action
                                            fields={["reason"]}
                                            label="Dismiss finding"
                                            onSubmit={(data) =>
                                                act(
                                                    "drafts/" +
                                                        d?.requirement_id +
                                                        "/findings/" +
                                                        f.finding_id +
                                                        "/dismiss",
                                                    {
                                                        ...data,
                                                        expected_revision:
                                                            d?.revision,
                                                        expected_related_revision:
                                                            f.related_revision,
                                                    },
                                                )
                                            }
                                        />
                                    )}
                                </details>
                            ))}
                            {result.coverage && (
                                <p>
                                    {result.coverage.planned} planned ·{" "}
                                    {result.coverage.verified} verified ·{" "}
                                    {result.coverage.eligible} eligible
                                </p>
                            )}
                            {result.assessments?.map((v: Row) => (
                                <p key={v.requirement_id}>
                                    {v.requirement_id} · {v.status} ·{" "}
                                    {v.gaps.join(", ")}
                                </p>
                            ))}
                            {result.assessments && (
                                <Action
                                    label="Record assessment review"
                                    fields={["rationale"]}
                                    onSubmit={(f) =>
                                        act("verification", {
                                            ...f,
                                            baseline: result.baseline,
                                            build: result.build,
                                            digest: result.digest,
                                        })
                                    }
                                >
                                    <label>
                                        Decision
                                        <select name="decision">
                                            <option>acknowledge</option>
                                            <option>dispute</option>
                                        </select>
                                    </label>
                                </Action>
                            )}
                            <Evidence value={result} />
                        </article>
                    )}
                </fieldset>
            )}
        </>
    );
}
