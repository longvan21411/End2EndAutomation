import { useEffect, useState } from "react";
import { errorText, type Api } from "./api";
import type { Directory } from "./agents";

export const webTabs = [
    "Knowledge",
    "Projects",
    "Dependencies",
    "Code Analysis",
    "Browser Debugging",
    "Test Execution",
    "Lessons Learned",
    "Evaluations",
    "Execution History",
    "Token Usage",
    "Settings",
];
export const webLink = () => new URLSearchParams(location.hash.slice(1));
export function clearWebLink() {
    if (webLink().has("react-node") || webLink().has("ui-ux"))
        history.replaceState(null, "", location.pathname + location.search);
}
type Profile = Directory["user"][number];
type Repo = {
    repository_id: string;
    name: string;
    branch: string;
    refs: string[];
    paths: string[];
    grants: string[];
    staging_branches?: string[];
};
type Row = {
    source?: string;
    version?: string;
    provider?: string;
    skill?: string;
    status?: string;
    outcome?: string;
    state?: string;
    sha?: string;
    path?: string;
    workflow_id?: string;
    run_id?: string;
    lesson_id?: string;
    can_review?: boolean;
    fresh?: boolean;
    total_tokens?: number | null;
    created_at?: string;
};
type Report = { items: Row[]; total: number; revision?: string };
type Evidence = {
    action_id?: string;
    digest?: string;
    request?: { branch: string };
    snapshot?: { head: string; tree: string; tests: string };
    patch?: { diff: string; risk: string; before: unknown; after: unknown };
    expires_at?: string;
    revision?: string;
    partial?: boolean;
    profile?: Record<string, unknown>;
    findings?: Row[];
    test_digest?: string;
    proposal?: { proposal_digest: string };
    run_id?: string;
    status?: string;
    artifact?: unknown;
};
type Props = {
    profile: Profile;
    tab: string;
    api: Api;
    directory: Directory;
    logs: (id: string) => void;
    tokens: () => void;
};
const changeSkills = [
    "architecture_review",
    "code_review",
    "react_performance",
];
const projectViews = [
    "Projects",
    "Dependencies",
    "Code Analysis",
    "Browser Debugging",
    "Test Execution",
    "Lessons Learned",
];
export function WebExpert(props: Props) {
    const { tab, api, profile } = props;
    const [targets, setTargets] = useState<Repo[]>(),
        [error, setError] = useState(""),
        [tick, refresh] = useState(0);
    const [repo, pick] = useState(""),
        [branch, setBranch] = useState("");
    const scoped = projectViews.includes(tab);
    const grants = profile.effective_skills.react_express ?? [];
    const allowed =
        grants.length && (!scoped || profile.effective_skills.git?.length);
    useEffect(() => {
        if (!scoped || !allowed) return;
        let active = true;
        setTargets(undefined);
        setError("");
        api.list<Repo>("/agents/" + profile.id + "/git/repositories")
            .then((items) => {
                if (active) setTargets(items);
            })
            .catch((e) => {
                if (active) setError(errorText(e));
            });
        return () => {
            active = false;
        };
    }, [tick, profile.id, scoped, allowed]);
    if (!allowed)
        return (
            <p role="status">
                Access unavailable. Check the User Agent and its React/Node.js
                and Git grants.
            </p>
        );
    const target =
        targets?.find((t) => t.repository_id === repo) ?? targets?.[0];
    const ref = target?.refs.includes(branch) ? branch : target?.branch;
    return (
        <section className="web-expert" aria-label={tab}>
            <div className="agent-actions">
                <h3>
                    {tab} · {profile.name}
                </h3>
                <button className="outline" onClick={() => refresh(tick + 1)}>
                    Refresh view
                </button>
            </div>
            {error ? (
                <p role="alert">{error}</p>
            ) : scoped && !targets ? (
                <p role="status">Loading permitted repositories…</p>
            ) : scoped && !target ? (
                <p>No assigned repositories.</p>
            ) : (
                <>
                    {target && (
                        <>
                            <div className="agent-bar">
                                <label>
                                    Repository
                                    <select
                                        value={target.repository_id}
                                        onChange={(e) => {
                                            pick(e.target.value);
                                            setBranch("");
                                        }}
                                    >
                                        {targets?.map((t) => (
                                            <option
                                                value={t.repository_id}
                                                key={t.repository_id}
                                            >
                                                {t.name}
                                            </option>
                                        ))}
                                    </select>
                                </label>
                                <label>
                                    Ref
                                    <select
                                        value={ref}
                                        onChange={(e) =>
                                            setBranch(e.target.value)
                                        }
                                    >
                                        {target.refs.map((r) => (
                                            <option key={r}>{r}</option>
                                        ))}
                                    </select>
                                </label>
                            </div>
                            <p>Allowed paths · {target.paths.join(", ")}</p>
                        </>
                    )}
                    <Workspace
                        key={[target?.repository_id, ref, tick].join(":")}
                        {...props}
                        target={target}
                        branch={ref}
                    />
                </>
            )}
        </section>
    );
}

function Workspace({
    profile,
    api,
    tab,
    logs,
    tokens,
    directory,
    target,
    branch,
}: Props & { target?: Repo; branch?: string }) {
    const [workflow, link] = useState("");
    const root = "/agents/" + profile.id + "/react-node/";
    const scope = { repo: target?.repository_id, ref: branch };
    const grants = profile.effective_skills.react_express ?? [];
    const analyses = directory.skills.filter(
        (s) =>
            s.role === "react_express" &&
            s.dispatch === "analysis" &&
            grants.includes(s.name) &&
            !["test_generation", "patch_generation"].includes(s.name),
    );
    const [skill, choose] = useState(analyses[0]?.name ?? ""),
        [baseline, base] = useState(""),
        [baseSha, setBase] = useState("");
    const [data, setData] = useState<Report>(),
        [error, fail] = useState(""),
        [busy, setBusy] = useState(false),
        [tick, reload] = useState(0);
    const [offset, page] = useState(0),
        [query, search] = useState(""),
        [days, period] = useState(30);
    const [result, show] = useState<Evidence>(),
        [trace, index] = useState(0),
        [parent, select] = useState("");
    const [running, poll] = useState(false);
    const browser = tab === "Browser Debugging",
        tests = tab === "Test Execution",
        lessons = tab === "Lessons Learned",
        analysis = tab === "Code Analysis";
    const project = tab === "Projects" || tab === "Dependencies" || analysis;
    const required =
        tab === "Dependencies" ? "dependency_analysis" : "web_review";
    const change = changeSkills.includes(skill);
    const generation = parent ? "patch_generation" : "test_generation";
    const execution = parent ? "patch_verification" : "test_execution";
    const action = {
        ...scope,
        revision: data?.revision,
        profile: "reply-v1",
        ...(parent ? { regression_run: parent } : {}),
    };
    useEffect(() => {
        let active = true;
        async function load() {
            if (project) {
                if (!analysis && !grants.includes(required))
                    throw Error("Requires " + required + " permission.");
                const response = await api.request<Evidence>(
                    root +
                        (analysis
                            ? "dashboard"
                            : tab === "Dependencies"
                              ? required
                              : "profile"),
                    "POST",
                    analysis ? { view: tab, ...scope } : scope,
                );
                if (active) {
                    setData({
                        revision: response.revision,
                        items: [],
                        total: 0,
                    });
                    show(response);
                }
            } else if (lessons) {
                const list = await api.list<Row>(
                    root +
                        scope.repo +
                        "/lessons/" +
                        branch!.split("/").map(encodeURIComponent).join("/"),
                );
                const rows = list.filter((r) =>
                    JSON.stringify(r)
                        .toLowerCase()
                        .includes(query.toLowerCase()),
                );
                if (active)
                    setData({
                        items: rows.slice(offset, offset + 10),
                        total: rows.length,
                    });
            } else {
                const report = await api.request<Report>(
                    root + "dashboard",
                    "POST",
                    { ...scope, view: tab, search: query, days, offset },
                );
                if (active) {
                    setData(report);
                    poll(
                        report.items.some((r) =>
                            ["queued", "running"].includes(r.status ?? ""),
                        ),
                    );
                }
            }
        }
        if (!running)
            setData((old) =>
                old ? { ...old, items: [], total: 0 } : undefined,
            );
        fail("");
        load().catch((e) => {
            if (active) {
                setData(undefined);
                show(undefined);
                poll(false);
                fail(errorText(e));
            }
        });
        return () => {
            active = false;
        };
    }, [tick, offset, query, days]);
    useEffect(() => {
        if (!running || busy) return;
        const timer = setTimeout(() => reload(tick + 1), 2500);
        return () => clearTimeout(timer);
    }, [running, busy, tick]);
    async function send(path: string, body: object, refresh = false) {
        setBusy(true);
        fail("");
        show(undefined);
        try {
            const value = await api.request<Evidence>(
                path.startsWith("/") ? path : root + path,
                "POST",
                body,
                undefined,
                undefined,
                undefined,
                workflow || undefined,
            );
            show(value);
            if (refresh) {
                page(0);
                search("");
                reload(tick + 1);
            }
        } catch (e) {
            fail(errorText(e));
            setData(undefined);
            poll(false);
        } finally {
            setBusy(false);
        }
    }
    function job(row: Row, action: string) {
        return send(
            row.skill + "/" + row.run_id,
            { action },
            action === "cancel",
        );
    }
    return (
        <>
            {error && <p role="alert">{error}</p>}
            {!error && !data && <p role="status">Loading records…</p>}
            {data?.revision && (
                <p>
                    Revision <code>{data.revision}</code>
                </p>
            )}
            {busy && <p role="status">Waiting for the server…</p>}
            {data && (
                <fieldset disabled={busy}>
                    {(analysis || tests || browser) &&
                        grants.includes("web_review") && (
                            <label>
                                Related Chat workflow ID (optional){" "}
                                <input
                                    value={workflow}
                                    maxLength={36}
                                    onChange={(e) =>
                                        link(e.target.value.trim())
                                    }
                                />
                            </label>
                        )}
                    {tab === "Projects" &&
                        directory.can_manage &&
                        profile.effective_skills.git?.includes(
                            "git_repository_sync",
                        ) && (
                            <div className="agent-actions">
                                {["status", "run"].map((a) => (
                                    <button
                                        key={a}
                                        onClick={() =>
                                            send(
                                                "/agents/" +
                                                    profile.id +
                                                    "/git/repositories/" +
                                                    scope.repo +
                                                    "/sync",
                                                { action: a, ref: branch },
                                                a === "run",
                                            )
                                        }
                                    >
                                        {a === "run"
                                            ? "Refresh index"
                                            : "Sync status"}
                                    </button>
                                ))}
                            </div>
                        )}
                    {analysis &&
                        (analyses.length ? (
                            <div className="agent-bar">
                                <label>
                                    Analysis skill
                                    <select
                                        value={skill}
                                        onChange={(e) => {
                                            choose(e.target.value);
                                            show(undefined);
                                        }}
                                    >
                                        {analyses.map((s) => (
                                            <option key={s.name}>
                                                {s.name}
                                            </option>
                                        ))}
                                    </select>
                                </label>
                                {change && (
                                    <>
                                        <label>
                                            Base ref
                                            <select
                                                value={baseline}
                                                onChange={(e) =>
                                                    base(e.target.value)
                                                }
                                            >
                                                <option value="">
                                                    Choose ref
                                                </option>
                                                {target?.refs.map((r) => (
                                                    <option key={r}>{r}</option>
                                                ))}
                                            </select>
                                        </label>
                                        <label>
                                            Base SHA
                                            <input
                                                value={baseSha}
                                                maxLength={40}
                                                onChange={(e) =>
                                                    setBase(e.target.value)
                                                }
                                            />
                                        </label>
                                    </>
                                )}
                                <button
                                    disabled={
                                        change &&
                                        (!baseline ||
                                            !data.revision ||
                                            !/^[a-f0-9]{40}$/.test(baseSha))
                                    }
                                    onClick={() =>
                                        send(skill, {
                                            ...scope,
                                            revision: data.revision,
                                            ...(change
                                                ? {
                                                      base: baseline,
                                                      base_revision: baseSha,
                                                  }
                                                : {}),
                                        })
                                    }
                                >
                                    Analyze revision
                                </button>
                                <button disabled>
                                    Apply changes · unavailable
                                </button>
                            </div>
                        ) : (
                            <p>No analysis skills granted.</p>
                        ))}
                    {browser && (
                        <div className="agent-bar">
                            <label>
                                chat-v1 · POST trace index
                                <input
                                    type="number"
                                    min="0"
                                    max="127"
                                    value={trace}
                                    onChange={(e) =>
                                        index(Number(e.target.value))
                                    }
                                />
                            </label>
                            <button
                                onClick={() =>
                                    send(
                                        "browser_debug",
                                        {
                                            ...scope,
                                            revision: data.revision,
                                            scenario: "chat-v1",
                                            trace_id: trace,
                                            operation_id: crypto.randomUUID(),
                                        },
                                        true,
                                    )
                                }
                            >
                                Queue browser check
                            </button>
                        </div>
                    )}
                    {tests && (
                        <div className="agent-actions">
                            <button
                                onClick={() => {
                                    select("");
                                    send("test_generation", {
                                        ...scope,
                                        revision: data.revision,
                                        profile: "reply-v1",
                                    });
                                }}
                            >
                                Generate reply-v1 tests
                            </button>
                            {result?.test_digest && (
                                <button
                                    disabled={!grants.includes(execution)}
                                    onClick={() =>
                                        send(
                                            execution,
                                            {
                                                ...action,
                                                operation_id:
                                                    crypto.randomUUID(),
                                                test_digest: result.test_digest,
                                                proposal_digest:
                                                    result.proposal
                                                        ?.proposal_digest,
                                            },
                                            true,
                                        )
                                    }
                                >
                                    {parent
                                        ? "Verify proposal"
                                        : "Run generated tests"}
                                </button>
                            )}
                        </div>
                    )}
                    {tab === "Token Usage" && (
                        <button onClick={tokens}>Open token report</button>
                    )}
                    {!project && (
                        <>
                            <div className="agent-bar">
                                <label>
                                    Filter records
                                    <input
                                        type="search"
                                        placeholder="Version, skill or outcome"
                                        maxLength={100}
                                        value={query}
                                        onChange={(e) => {
                                            page(0);
                                            search(e.target.value);
                                            show(undefined);
                                        }}
                                    />
                                </label>
                                {!lessons && tab !== "Knowledge" && (
                                    <label>
                                        Period
                                        <select
                                            value={days}
                                            onChange={(e) => {
                                                period(Number(e.target.value));
                                                page(0);
                                            }}
                                        >
                                            {[1, 7, 30, 90, 365].map((d) => (
                                                <option key={d} value={d}>
                                                    {d} days
                                                </option>
                                            ))}
                                        </select>
                                    </label>
                                )}
                            </div>
                            <p role="status">
                                {data.total
                                    ? data.total + " matching records"
                                    : "No matching records."}
                            </p>
                            {data.items.map((row, i) => (
                                <article
                                    className="skill-record"
                                    key={
                                        row.run_id ??
                                        row.lesson_id ??
                                        offset + i
                                    }
                                >
                                    <strong>
                                        {[
                                            row.source ?? row.path ?? row.skill,
                                            row.version,
                                            row.provider,
                                            row.status ??
                                                row.state ??
                                                row.outcome,
                                            row.created_at,
                                        ]
                                            .filter(Boolean)
                                            .join(" · ")}
                                    </strong>
                                    {row.provider && (
                                        <p>
                                            {row.total_tokens ?? "Unavailable"}{" "}
                                            tokens
                                        </p>
                                    )}
                                    <details>
                                        <summary>Record details</summary>
                                        <pre>
                                            {JSON.stringify(row, null, 2)}
                                        </pre>
                                    </details>
                                    <div className="agent-actions">
                                        {row.workflow_id && (
                                            <button
                                                onClick={() =>
                                                    logs(row.workflow_id!)
                                                }
                                            >
                                                Workflow logs
                                            </button>
                                        )}
                                        {(browser || tests) && (
                                            <>
                                                {["queued", "running"].includes(
                                                    row.status ?? "",
                                                ) ? (
                                                    <button
                                                        onClick={() =>
                                                            job(row, "cancel")
                                                        }
                                                    >
                                                        Cancel job
                                                    </button>
                                                ) : (
                                                    row && (
                                                        <button
                                                            onClick={() =>
                                                                job(
                                                                    row,
                                                                    "artifact",
                                                                )
                                                            }
                                                        >
                                                            Inspect evidence
                                                        </button>
                                                    )
                                                )}
                                                {row.skill ===
                                                    "test_execution" &&
                                                    row.status === "failed" &&
                                                    grants.includes(
                                                        "patch_generation",
                                                    ) && (
                                                        <button
                                                            onClick={() => {
                                                                select(
                                                                    row.run_id!,
                                                                );
                                                                send(
                                                                    "patch_generation",
                                                                    {
                                                                        ...scope,
                                                                        revision:
                                                                            data.revision,
                                                                        profile:
                                                                            "reply-v1",
                                                                        regression_run:
                                                                            row.run_id,
                                                                    },
                                                                );
                                                            }}
                                                        >
                                                            Propose fix
                                                        </button>
                                                    )}
                                                {row.skill ===
                                                    "patch_verification" &&
                                                    row.status === "passed" &&
                                                    grants.includes(
                                                        "patch_verification",
                                                    ) &&
                                                    target?.staging_branches?.map(
                                                        (b) => (
                                                            <button
                                                                key={b}
                                                                onClick={() =>
                                                                    send(
                                                                        "stage",
                                                                        {
                                                                            repository_id:
                                                                                scope.repo,
                                                                            run_id: row.run_id,
                                                                            branch: b,
                                                                        },
                                                                    )
                                                                }
                                                            >
                                                                Review staging
                                                                for {b}
                                                            </button>
                                                        ),
                                                    )}
                                                {row.skill ===
                                                    "patch_verification" &&
                                                    row.status === "passed" &&
                                                    grants.includes(
                                                        "web_review",
                                                    ) && (
                                                        <button
                                                            onClick={() =>
                                                                send(
                                                                    "lessons",
                                                                    {
                                                                        run_id: row.run_id,
                                                                        consent: true,
                                                                    },
                                                                )
                                                            }
                                                        >
                                                            Submit evidence for
                                                            lesson review
                                                        </button>
                                                    )}
                                            </>
                                        )}
                                        {lessons &&
                                            row.can_review &&
                                            (row.state === "pending"
                                                ? ["approve", "reject"]
                                                : row.state === "published"
                                                  ? ["withdraw"]
                                                  : row.state === "superseded"
                                                    ? ["rollback"]
                                                    : []
                                            ).map((action) => (
                                                <button
                                                    key={action}
                                                    disabled={
                                                        !row.fresh &&
                                                        [
                                                            "approve",
                                                            "rollback",
                                                        ].includes(action)
                                                    }
                                                    onClick={() =>
                                                        send(
                                                            "lessons/" +
                                                                row.lesson_id,
                                                            {
                                                                action,
                                                                reason: (
                                                                    {
                                                                        approve:
                                                                            "Verified against source",
                                                                        reject: "Insufficient evidence",
                                                                        withdraw:
                                                                            "Obsolete guidance",
                                                                        rollback:
                                                                            "Restore prior policy",
                                                                    } as Record<
                                                                        string,
                                                                        string
                                                                    >
                                                                )[action],
                                                            },
                                                            true,
                                                        )
                                                    }
                                                >
                                                    {action}
                                                </button>
                                            ))}
                                    </div>
                                </article>
                            ))}
                            {data.total > 10 && (
                                <div className="agent-actions">
                                    <button
                                        disabled={!offset}
                                        onClick={() => page(offset - 10)}
                                    >
                                        Previous
                                    </button>
                                    Page {offset / 10 + 1}
                                    <button
                                        disabled={offset + 10 >= data.total}
                                        onClick={() => page(offset + 10)}
                                    >
                                        Next
                                    </button>
                                </div>
                            )}
                        </>
                    )}
                </fieldset>
            )}
            {result?.action_id && (
                <section aria-label="Managed patch">
                    <h4>Private Git staging · {result.status}</h4>
                    <p>Operation {result.action_id}</p>
                    {result.snapshot && (
                        <p>
                            {result.request?.branch} · base{" "}
                            {result.snapshot.head} · tree {result.snapshot.tree}
                        </p>
                    )}
                    {result.patch && result.status === "awaiting_approval" && (
                        <>
                            <p>
                                Creates a private tree only. The branch,
                                checkout and shared index stay unchanged. No
                                commit or push.
                            </p>
                            <p>{result.patch.risk}</p>
                            <pre>{result.patch.diff}</pre>
                            <p>Test digest {result.snapshot?.tests}</p>
                            <pre>
                                {JSON.stringify(
                                    {
                                        before: result.patch.before,
                                        after: result.patch.after,
                                    },
                                    null,
                                    2,
                                )}
                            </pre>
                            <p>Expires {result.expires_at}</p>
                            {["reject", "approve"].map((choice) => (
                                <button
                                    key={choice}
                                    disabled={busy}
                                    onClick={() =>
                                        send("stage/" + result.action_id, {
                                            choice,
                                            digest: result.digest,
                                        })
                                    }
                                >
                                    {choice === "approve"
                                        ? "Approve private staging"
                                        : "Reject"}
                                </button>
                            ))}
                        </>
                    )}
                    {["dispatching", "uncertain"].includes(
                        result.status ?? "",
                    ) && (
                        <button
                            disabled={busy}
                            onClick={() =>
                                send("stage/" + result.action_id, {
                                    choice: "reconcile",
                                    digest: result.digest,
                                })
                            }
                        >
                            Reconcile tree
                        </button>
                    )}
                </section>
            )}
            {result && !result.action_id && (
                <EvidenceView
                    key={JSON.stringify(result).slice(0, 90)}
                    value={result}
                />
            )}
        </>
    );
}

function EvidenceView({ value }: { value: Evidence }) {
    const [query, filter] = useState(""),
        [offset, page] = useState(0);
    const records = Object.entries(value.profile ?? value)
        .flatMap(([key, item]) =>
            key === "files" && item && typeof item === "object"
                ? Object.entries(item).map(([path, file]) => ({
                      key: path,
                      item: file,
                  }))
                : Array.isArray(item)
                  ? item.map((v, i) => ({ key: key + " " + (i + 1), item: v }))
                  : [{ key, item }],
        )
        .filter((r) =>
            JSON.stringify(r).toLowerCase().includes(query.toLowerCase()),
        );
    return (
        <section>
            <h4>Evidence</h4>
            {value.partial && (
                <p role="status">
                    Partial result · inspect limitations before relying on this
                    report.
                </p>
            )}
            {value.proposal && (
                <pre>{(value.proposal as { diff?: string }).diff}</pre>
            )}
            <label>
                Search evidence
                <input
                    type="search"
                    placeholder="Symbol, path, severity or confidence"
                    value={query}
                    onChange={(e) => {
                        filter(e.target.value);
                        page(0);
                    }}
                />
            </label>
            {records.slice(offset, offset + 10).map((r, i) => (
                <details key={i + offset} open={records.length < 6}>
                    <summary>{r.key}</summary>
                    <pre>
                        {typeof r.item === "string"
                            ? r.item
                            : JSON.stringify(r.item, null, 2)}
                    </pre>
                </details>
            ))}
            {!records.length && <p>No matching evidence.</p>}
            {records.length > 10 && (
                <div className="agent-actions">
                    <button
                        disabled={!offset}
                        onClick={() => page(offset - 10)}
                    >
                        Previous evidence
                    </button>
                    {offset + 1}–{Math.min(records.length, offset + 10)} of{" "}
                    {records.length}
                    <button
                        disabled={offset + 10 >= records.length}
                        onClick={() => page(offset + 10)}
                    >
                        Next evidence
                    </button>
                </div>
            )}
        </section>
    );
}
