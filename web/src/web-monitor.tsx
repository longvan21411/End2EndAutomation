import { useEffect, useState, useRef } from "react";
import { type Api, errorText } from "./api";

type View =
    | "trace"
    | "logs"
    | "activity"
    | "status"
    | "explorer"
    | "documents"
    | "tokens";
type Props = {
    api: Api;
    ui?: boolean;
    view: View;
    workflow?: string | null;
    levels?: string[];
    refresh?: string | number;
    project?: string;
};
type Item = {
    skill?: string;
    outcome?: string;
    source?: string;
    version?: string;
    review?: string;
    level?: string;
    duration_ms?: number;
    workflow_id?: string;
    run_id?: string;
    repository_id?: string;
    ref?: string;
    sha?: string;
    embedding_tokens?: number;
    chunk_count?: number;
    status?: string;
    created_at?: string;
};
type Report = {
    project: string;
    projects: string[];
    checked_at: string;
    total: number;
    items: Item[];
    parser?: string;
    cost_usd?: number | null;
    pending?: Record<string, number>;
    workers?: { skill: string; checked_at: string; recent: boolean }[];
    queue?: {
        skill: string;
        status: string;
        jobs: number;
        overdue: number;
        cleanup_pending: number;
    }[];
    usage?: {
        provider: string;
        model?: string;
        calls: number;
        tokens: number | null;
        missing: number;
        errors: number;
    }[];
};
export function WebMonitor(props: Props) {
    return (
        <>
            <MonitorPanel {...props} />
            <MonitorPanel {...props} ui />
        </>
    );
}
function MonitorPanel(props: Props) {
    const [open, toggle] = useState(false);
    return (
        <details
            className="web-monitor"
            onToggle={(e) => toggle(e.currentTarget.open)}
        >
            <summary>
                {props.ui ? "UI/UX" : "React/Node.js"} ·{" "}
                {props.view === "documents"
                    ? "source freshness"
                    : props.view === "status"
                      ? "queue and worker checks"
                      : "execution evidence"}
            </summary>
            {open && (
                <ReportView
                    {...props}
                    key={JSON.stringify([
                        props.workflow,
                        props.levels,
                        props.project,
                    ])}
                />
            )}
        </details>
    );
}

function ReportView({
    api,
    view,
    workflow,
    levels,
    refresh,
    project: initial,
    ui,
}: Props) {
    const [project, choose] = useState(initial ?? ""),
        [offset, page] = useState(0),
        [tick, update] = useState(0),
        [data, set] = useState<Report>(),
        [error, fail] = useState("");
    const alive = useRef(0);
    const [focused, focus] = useState(!!workflow);
    const [exporting, lock] = useState(false);
    function fetchReport() {
        return api.request<Report>(
            ui ? "/ui-ux/monitor" : "/react-node/monitor",
            "POST",
            {
                view,
                project,
                workflow_id: focused ? workflow : undefined,
                levels,
                offset,
            },
        );
    }
    useEffect(() => {
        const revision = ++alive.current;
        set(undefined);
        fail("");
        fetchReport()
            .then((value) => {
                if (alive.current === revision) set(value);
            })
            .catch((e) => {
                if (alive.current === revision) fail(errorText(e));
            });
        return () => {
            alive.current++;
        };
    }, [tick, project, offset, focused, refresh]);
    async function download() {
        const revision = alive.current;
        lock(true);
        try {
            const latest = await fetchReport();
            if (revision !== alive.current || latest.project !== data?.project)
                return;
            set(latest);
            const url = URL.createObjectURL(
                new Blob(
                    [
                        JSON.stringify(
                            {
                                project: latest.project,
                                checked_at: latest.checked_at,
                                records: latest.items,
                            },
                            null,
                            2,
                        ),
                    ],
                    { type: "application/json" },
                ),
            );
            const a = document.createElement("a");
            a.download = ui
                ? "bmf-ui-ux-logs.json"
                : "bmf-react-node-logs.json";
            a.href = url;
            a.click();
            window.setTimeout(() => URL.revokeObjectURL(url), 30000);
        } catch (e) {
            if (revision === alive.current) {
                set(undefined);
                fail(errorText(e));
            }
        } finally {
            lock(false);
        }
    }
    const size = view === "documents" ? 10 : 20;
    return (
        <>
            <div className="agent-actions">
                <button disabled={exporting} onClick={() => update(tick + 1)}>
                    Refresh evidence
                </button>
                {workflow && (
                    <label>
                        <input
                            type="checkbox"
                            checked={focused}
                            onChange={(e) => {
                                focus(e.target.checked);
                                page(0);
                            }}
                        />{" "}
                        Selected workflow only
                    </label>
                )}
                {data && (
                    <label>
                        Evidence project{" "}
                        <select
                            value={data.project}
                            disabled={exporting}
                            onChange={(e) => {
                                choose(e.target.value);
                                page(0);
                            }}
                        >
                            {data.projects.map((id) => (
                                <option key={id}>{id}</option>
                            ))}
                        </select>
                    </label>
                )}
                {view === "logs" && data && (
                    <button
                        disabled={exporting || !data.items.length}
                        onClick={download}
                    >
                        {ui ? "Export UI/UX logs" : "Export filtered evidence"}
                    </button>
                )}
            </div>
            {error ? (
                <p role="alert">{error}</p>
            ) : !data ? (
                <p role="status">Loading evidence…</p>
            ) : (
                <>
                    <small>
                        {data.project} ·{" "}
                        {new Date(data.checked_at).toLocaleString()} ·{" "}
                        {data.total} records
                    </small>
                    {ui && data.pending && (
                        <>
                            <p>
                                {data.workers?.[0]?.recent
                                    ? "Recent worker poll"
                                    : "Worker unavailable or stale"}{" "}
                                ·{" "}
                                {data.workers?.[0]?.checked_at ??
                                    "No poll recorded"}
                            </p>
                            <p>
                                {data.pending.queued ?? 0} queued ·{" "}
                                {data.pending.running ?? 0} running
                            </p>
                        </>
                    )}
                    {data.parser && (
                        <>
                            <p>Parser · {data.parser}</p>
                            {!data.workers?.length && (
                                <p>No worker poll recorded for granted jobs.</p>
                            )}
                            {data.workers?.map((w) => (
                                <p key={w.skill}>
                                    {w.skill} ·{" "}
                                    {w.recent ? "recent poll" : "stale poll"} ·{" "}
                                    {w.checked_at}
                                </p>
                            ))}
                            {data.queue?.length ? (
                                data.queue.map((q, i) => (
                                    <p key={i}>
                                        {q.skill} · {q.status} {q.jobs} ·
                                        overdue {q.overdue} · cleanup pending{" "}
                                        {q.cleanup_pending}
                                    </p>
                                ))
                            ) : (
                                <p>No outstanding jobs in scope.</p>
                            )}
                        </>
                    )}
                    {data.usage && (
                        <>
                            <p>
                                {ui
                                    ? "Estimated model cost · " +
                                      (data.cost_usd == null
                                          ? "Unknown"
                                          : "$" + data.cost_usd)
                                    : "All recorded calls in scope. Standalone compute has no model charge."}
                            </p>
                            {data.usage.length ? (
                                data.usage.map((u) => (
                                    <p key={u.provider + u.model}>
                                        {u.provider} {u.model} · {u.calls} calls
                                        ·{" "}
                                        {u.missing
                                            ? "Unknown"
                                            : (u.tokens ?? "Unknown")}{" "}
                                        tokens · {u.missing} unreported ·{" "}
                                        {u.errors} errors
                                    </p>
                                ))
                            ) : (
                                <p>No metered calls.</p>
                            )}
                        </>
                    )}
                    {data.items.map((r, i) => (
                        <details key={i}>
                            <summary>
                                {[
                                    r.level,
                                    r.skill ?? r.source,
                                    r.version,
                                    r.outcome ?? r.status,
                                    r.review,
                                    r.sha?.slice(0, 10),
                                    r.duration_ms != null
                                        ? r.duration_ms + " ms"
                                        : null,
                                ]
                                    .filter(Boolean)
                                    .join(" · ")}
                            </summary>
                            {view === "documents" && (
                                <p>
                                    {r.chunk_count} chunks ·{" "}
                                    {r.embedding_tokens ?? "Unknown"} embedding
                                    tokens
                                </p>
                            )}
                            {ui && r.run_id && (
                                <a
                                    href={
                                        "#" +
                                        new URLSearchParams({
                                            "ui-ux": "UI Audits",
                                            project: data.project,
                                            build:
                                                r.repository_id + ":" + r.ref,
                                            run: r.run_id,
                                        })
                                    }
                                >
                                    Inspect audit evidence
                                </a>
                            )}
                            {ui && r.workflow_id && (
                                <a
                                    href={
                                        "#" +
                                        new URLSearchParams({
                                            "ui-ux": "UI Audits",
                                            project: data.project,
                                            workflow: r.workflow_id,
                                        })
                                    }
                                >
                                    Plan a linked audit
                                </a>
                            )}
                            <pre>{JSON.stringify(r, null, 2)}</pre>
                        </details>
                    ))}
                    {data.total > size && (
                        <div className="agent-actions">
                            <button
                                disabled={!offset}
                                onClick={() => page(offset - size)}
                            >
                                Previous records
                            </button>
                            <button
                                disabled={offset + size >= data.total}
                                onClick={() => page(offset + size)}
                            >
                                Next records
                            </button>
                        </div>
                    )}
                </>
            )}
        </>
    );
}
