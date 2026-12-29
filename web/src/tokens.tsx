import { WebMonitor } from "./web-monitor";
import { useEffect, useRef, useState } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { useSystemRoles } from "./registry";
import { GraphPath } from "./traces";
import { AgentIO } from "./agent-io";
import { errorText, type Api, type Session, type AgentEvent } from "./api";
import { Charts, num, type Summary } from "./token-charts";
import "./tokens.css";

type Row = {
    usage_id: string;
    provider: string;
    model: string | null;
    agent_role: string | null;
    step: string;
    input_tokens: number | null;
    output_tokens: number | null;
    total_tokens: number | null;
    usage_source: string;
    duration_ms: number | null;
    attempt: number | null;
    status: string;
    created_at: string;
    request_id: string | null;
    workflow_id: string | null;
    session_id: string | null;
    document_id: string | null;
    git_job_id?: string | null;
    revision: number | null;
    prompt?: string;
    workflow_status?: string;
    message_id?: string;
    event_id: string;
    outcome: string;
    step_ms: number;
    agent_io?: AgentEvent["agent_io"];
};
type Turn = {
    workflow_id: string;
    prompt: string;
    reply: string | null;
    bmf: number | null;
    embedding: number | null;
    missing: number;
    records: number;
};
type Report = Summary & {
    rows: Row[];
    model_options: string[];
    turns?: Turn[];
};
type Detail = {
    playground?: boolean;
    agent_id?: string;
    events: AgentEvent[];
    rows: Row[];
    workflow_id: string;
    session_id: string;
    message_id: string;
    prompt: string;
    answer: string;
    attempts: number;
    status: string;
    requests: { request_id: string; status_code: number }[];
};
type Navigate = (
    target:
        | "Chat"
        | "Agent activity"
        | "Agent Traceability"
        | "System logs"
        | "Data Explorer",
    id: string,
    message?: string,
) => void;
const defaults = {
    range: "Last 7 days",
    start: "",
    end: "",
    role: "",
    session: "",
    model: "",
    status: "",
    availability: "",
    provider: "BMF",
    period: "0",
    page: 0,
    detail: "",
    workflow: "",
    tab: "Overview",
};
const storageKey = "bmf.tokens";
function restore(initialId: string): typeof defaults {
    if (initialId.startsWith("role:"))
        return { ...defaults, detail: initialId.slice(5) };
    try {
        const saved = JSON.parse(sessionStorage.getItem(storageKey) || "{}");
        const state = { ...defaults, ...saved };
        if (initialId) state.workflow = initialId;
        return state;
    } catch {
        return { ...defaults, workflow: initialId };
    }
}
function dateAgo(n: number) {
    return new Date(Date.now() - 86400000 * n).toISOString().slice(0, 10);
}
function filters(state: typeof defaults) {
    const {
        range,
        role,
        detail,
        status,
        availability,
        model,
        session,
        provider,
        page,
    } = state;
    const days: Record<string, number> = {
        Today: 0,
        Yesterday: 1,
        "Last 7 days": 6,
        "Last 30 days": 29,
    };
    const start =
        range === "Custom"
            ? state.start
            : range in days
              ? dateAgo(days[range])
              : "";
    const end =
        range === "Custom"
            ? state.end
            : range in days
              ? dateAgo(range === "Yesterday" ? 1 : 0)
              : "";
    return {
        page,
        prompts: state.tab === "Prompts",
        ...Object.fromEntries(
            Object.entries({
                start,
                end,
                role: detail || role,
                model,
                session,
                provider,
                status,
                availability,
            }).filter(([, v]) => v),
        ),
    };
}

function save(rows: object[], format: string) {
    const fields = Object.keys(rows[0] || {});
    const csv = (value: unknown) => {
        const s = String(value ?? "");
        return (
            '"' +
            (/^\s*[=+@-]|^[\t\r\n]/.test(s) ? "'" : "") +
            s.replaceAll('"', '""') +
            '"'
        );
    };
    const text =
        format === "json"
            ? JSON.stringify(rows, null, 2)
            : [fields, ...rows.map((r) => Object.values(r))]
                  .map((row) => row.map(csv).join(","))
                  .join("\r\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
        new Blob([text], {
            type:
                format === "json"
                    ? "application/json"
                    : "text/csv;charset=utf-8",
        }),
    );
    a.download = "agent-tokens-" + dateAgo(0) + "." + format;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}

function Records({
    rows,
    inspect,
    logs = false,
}: {
    rows: Row[];
    inspect?: (id: string) => void;
    logs?: boolean;
}) {
    const { label } = useSystemRoles();
    return (
        <article>
            <h3>{logs ? "Agent logs" : "Execution history"}</h3>
            {!rows.length ? (
                <p>No matching records.</p>
            ) : (
                rows.map((r) => (
                    <div key={r.usage_id} className="tk-entry">
                        <div className="split">
                            <strong>
                                {label(r.agent_role)} · {r.step}
                            </strong>
                            <b>
                                {r.provider} ·{" "}
                                {r.total_tokens == null
                                    ? "Unavailable"
                                    : num(r.total_tokens) + " tokens"}
                            </b>
                        </div>
                        {r.git_job_id && (
                            <small>Standalone Git index · {r.git_job_id}</small>
                        )}
                        {inspect && r.workflow_id && (
                            <button
                                className="tk-prompt"
                                onClick={() => inspect(r.workflow_id!)}
                            >
                                {r.prompt || "View prompt"} →
                            </button>
                        )}
                        <small>
                            {new Date(r.created_at).toLocaleString()} ·{" "}
                            {r.model ||
                                (r.usage_source === "step"
                                    ? "Local step"
                                    : "Model unspecified")}{" "}
                            · {r.usage_source} · {r.status} ·{" "}
                            {num(r.duration_ms)} ms
                        </small>
                        <p>
                            {num(r.input_tokens)} input · {num(r.output_tokens)}{" "}
                            output {r.attempt && " · Attempt " + r.attempt}{" "}
                            {r.workflow_status &&
                                " · Workflow " + r.workflow_status}
                        </p>
                        <details open={logs}>
                            <summary>Record details</summary>
                            <dl>
                                {Object.entries({
                                    Usage: r.usage_id,
                                    Request: r.request_id,
                                    Session: r.session_id,
                                    Workflow: r.workflow_id,
                                    Message: r.message_id,
                                    Event: r.event_id,
                                    Document: r.document_id,
                                    Revision: r.revision,
                                    "Step outcome": r.outcome,
                                    "Step duration (ms)": r.step_ms,
                                }).map(
                                    ([k, v]) =>
                                        v != null && (
                                            <div key={k}>
                                                <dt>{k}</dt>
                                                <dd>{v}</dd>
                                            </div>
                                        ),
                                )}
                            </dl>
                        </details>
                        {logs && (
                            <p>
                                {r.outcome || r.status} · Request{" "}
                                {r.request_id || "unavailable"} ·{" "}
                                {r.agent_io
                                    ? "Step snapshot recorded"
                                    : "Snapshot unavailable"}
                            </p>
                        )}
                        {r.agent_io && (
                            <AgentIO
                                event={{
                                    ...r,
                                    role: r.agent_role || "",
                                    duration_ms: r.step_ms,
                                }}
                            />
                        )}
                    </div>
                ))
            )}
        </article>
    );
}

function Breakdown({ data, navigate }: { data: Detail; navigate: Navigate }) {
    const { agents } = useSystemRoles();
    const wid = data.workflow_id;
    const request =
        data.requests[0]?.request_id ||
        data.rows.find((r) => r.request_id)?.request_id;
    return (
        <>
            <article>
                <h3>Prompt token analysis</h3>
                <p>{data.prompt}</p>
                {data.answer && (
                    <details>
                        <summary>Saved reply</summary>
                        <p>{data.answer}</p>
                    </details>
                )}
                <p>
                    {data.status} · {data.attempts} attempts · Workflow {wid}
                </p>
                <small>
                    {data.playground && "Playground · "}
                    {data.agent_id && "User Agent · " + data.agent_id + " · "}
                    Message {data.message_id} · Session {data.session_id}
                </small>
                <GraphPath events={data.events} />
                <div className="tk-controls">
                    {!data.playground && (
                        <button
                            onClick={() =>
                                navigate(
                                    "Chat",
                                    data.session_id,
                                    data.message_id,
                                )
                            }
                        >
                            Open chat
                        </button>
                    )}
                    <button onClick={() => navigate("Agent activity", wid)}>
                        View activity
                    </button>
                    {request && (
                        <button
                            onClick={() =>
                                navigate("Agent Traceability", request)
                            }
                        >
                            View trace
                        </button>
                    )}
                    <button onClick={() => navigate("System logs", wid)}>
                        View logs
                    </button>
                    <button onClick={() => navigate("Data Explorer", wid)}>
                        Explore data
                    </button>
                </div>
            </article>
            {["BMF", "MiniLM"].map((provider) => {
                const rows = data.rows.filter((r) => r.provider === provider);
                if (!rows.length) return null;
                const sum = (items: Row[]) =>
                    items.some((r) => r.total_tokens != null)
                        ? num(
                              items.reduce(
                                  (n, r) => n + (r.total_tokens ?? 0),
                                  0,
                              ),
                          )
                        : "Unavailable";
                return (
                    <article key={provider}>
                        <div className="split">
                            <h3>{provider} · All attempts</h3>
                            <strong>{sum(rows)} tokens</strong>
                        </div>
                        {agents.map(([role, name]) => {
                            const records = rows.filter(
                                (r) => r.agent_role === role,
                            );
                            return (
                                <div key={role} className="split">
                                    <span>{name}</span>
                                    <span>
                                        {records.length
                                            ? sum(records)
                                            : "Skipped"}
                                    </span>
                                </div>
                            );
                        })}
                        {rows.some((r) => r.total_tokens == null) && (
                            <p>
                                Some counts are unavailable. Totals include
                                known usage only.
                            </p>
                        )}
                    </article>
                );
            })}
            <Records rows={data.rows} />
        </>
    );
}

export function TokenDashboard({
    api,
    sessions,
    initialId,
    navigate,
}: {
    api: Api;
    sessions: Session[];
    initialId: string;
    navigate: Navigate;
}) {
    const { agents, label, descriptions } = useSystemRoles();
    const [state, set] = useState(() => restore(initialId)),
        [tick, refresh] = useState(0);
    const [result, receive] = useState<{
        key: string;
        report?: Report;
        detail?: Detail;
        updated: string;
    }>();
    const [failure, fail] = useState(""),
        [busy, exporting] = useState(false);
    const top = useRef<HTMLElement>(null);
    const { detail, workflow, period, tab, page, provider } = state;
    const query = filters(state);
    const key = workflow || JSON.stringify(query);
    const report = result?.key === key ? result.report : undefined;
    const current = result?.key === key ? result.detail : undefined;
    const count =
        tab === "Prompts"
            ? (report?.turns?.[0]?.records ?? 0)
            : (report?.totals.reduce((n, m) => n + m.records, 0) ?? 0);
    const update = (patch: Partial<typeof defaults>) =>
        set((old) => ({ ...old, page: 0, ...patch }));
    const inspect = (workflow: string) => set((old) => ({ ...old, workflow }));
    const agent = (detail: string) => update({ detail, tab: "Overview" });
    useEffect(() => {
        sessionStorage.setItem(storageKey, JSON.stringify(state));
    }, [state]);
    useEffect(() => {
        top.current?.parentElement?.scrollTo(0, 0);
    }, [workflow, detail, tab]);
    useEffect(() => {
        let stopped = false,
            timer = 0;
        async function read() {
            try {
                const response = workflow
                    ? {
                          detail: await api.request<Detail>(
                              "/tokens/workflows/" +
                                  encodeURIComponent(workflow),
                          ),
                      }
                    : {
                          report: await api.request<Report>(
                              "/tokens/report",
                              "POST",
                              JSON.parse(key),
                          ),
                      };
                if (!stopped) {
                    receive({
                        key,
                        ...response,
                        updated: new Date().toLocaleTimeString(),
                    });
                    fail("");
                }
            } catch (e) {
                if (!stopped) fail(errorText(e));
            }
            if (!stopped && Number(period))
                timer = window.setTimeout(read, Number(period) * 1000);
        }
        fail("");
        read();
        return () => {
            stopped = true;
            clearTimeout(timer);
        };
    }, [api, key, period, tick, workflow]);
    async function download(format: string) {
        exporting(true);
        try {
            if (current) {
                save(
                    current.rows.map(({ agent_io, prompt, ...r }) => r),
                    format,
                );
            } else {
                const rows: Row[] = [];
                let after: string[] | null = null;
                do {
                    const data: { rows: Row[]; after: string[] | null } =
                        await api.request("/tokens/report", "POST", {
                            ...query,
                            after,
                            export: true,
                        });
                    rows.push(...data.rows);
                    after = data.after;
                } while (after);
                save(rows, format);
            }
        } catch (e) {
            fail(errorText(e));
        } finally {
            exporting(false);
        }
    }
    function select(
        key: keyof typeof defaults,
        title: string,
        values: (string | readonly [string, string])[],
    ) {
        return (
            <select
                aria-label={title}
                value={state[key]}
                onChange={(e) => update({ [key]: e.target.value })}
            >
                {values.map((item) => {
                    const [k, v] =
                        typeof item === "string" ? [item, item] : item;
                    return (
                        <option key={k} value={k}>
                            {v}
                        </option>
                    );
                })}
            </select>
        );
    }
    return (
        <section ref={top} className="page tokens">
            <WebMonitor
                view="tokens"
                api={api}
                workflow={workflow}
                refresh={tick}
            />
            <div className="split">
                {workflow ? (
                    <button className="token-link" onClick={() => inspect("")}>
                        <ArrowLeft size={16} />
                        Back to {detail ? label(detail) : "dashboard"}
                    </button>
                ) : detail ? (
                    <button className="token-link" onClick={() => agent("")}>
                        <ArrowLeft size={16} />
                        Back to dashboard
                    </button>
                ) : (
                    <h2>Token usage</h2>
                )}
                <div className="tk-controls">
                    <small>
                        {result?.key === key && "Updated " + result.updated}
                    </small>
                    <button
                        aria-label="Refresh token report"
                        onClick={() => refresh((t) => t + 1)}
                    >
                        <RefreshCw size={15} />
                    </button>
                    {select("period", "Token auto-refresh", [
                        ["0", "Auto-refresh off"],
                        ["15", "15 seconds"],
                        ["30", "30 seconds"],
                        ["60", "60 seconds"],
                    ])}
                    {["csv", "json"].map((fmt) => (
                        <button
                            key={fmt}
                            disabled={busy || !(current?.rows.length || count)}
                            onClick={() => download(fmt)}
                        >
                            Export {fmt.toUpperCase()}
                        </button>
                    ))}
                </div>
            </div>
            {!workflow && (
                <>
                    {detail && (
                        <>
                            <h2>{label(detail)} agent</h2>
                            <p>{descriptions[detail]}</p>
                        </>
                    )}
                    <div className="tk-controls tk-tabs">
                        {[
                            ["BMF", "BMF usage"],
                            ["MiniLM", "Embedding usage"],
                            ["", "Combined overview"],
                        ].map(([id, name]) => (
                            <button
                                key={id}
                                aria-pressed={provider === id}
                                onClick={() =>
                                    update({ provider: id, model: "" })
                                }
                            >
                                {name}
                            </button>
                        ))}
                    </div>
                    <div className="tk-controls">
                        {select("range", "Date range (UTC)", [
                            "Today",
                            "Yesterday",
                            "Last 7 days",
                            "Last 30 days",
                            "All time",
                            "Custom",
                        ])}
                        {state.range === "Custom" && (
                            <>
                                (UTC)
                                <input
                                    aria-label="From UTC"
                                    type="date"
                                    value={state.start}
                                    onChange={(e) =>
                                        update({ start: e.target.value })
                                    }
                                />
                                <input
                                    aria-label="Through UTC"
                                    type="date"
                                    value={state.end}
                                    onChange={(e) =>
                                        update({ end: e.target.value })
                                    }
                                />
                            </>
                        )}
                        {!detail &&
                            select("role", "Agent filter", [
                                ["", "All agents"],
                                ...agents,
                            ])}
                        {select("model", "Model filter", [
                            ["", "All models"],
                            ...new Set(
                                [
                                    ...(report?.model_options || []),
                                    state.model,
                                ].filter(Boolean),
                            ),
                        ])}
                        {select("session", "Session filter", [
                            ["", "All sessions"],
                            ...sessions.map(
                                (s) => [s.session_id, s.title] as const,
                            ),
                        ])}
                        {select("status", "Workflow status", [
                            ["", "All workflows"],
                            "completed",
                            "failed",
                            "running",
                            "rejected",
                            "awaiting_approval",
                        ])}
                        {select("availability", "Usage filter", [
                            ["", "All usage"],
                            ["measured", "Measured"],
                            ["unavailable", "Unavailable"],
                            ["step", "Local steps"],
                            ["historical", "Historical"],
                        ])}
                        <button onClick={() => set({ ...defaults, detail })}>
                            Reset filters
                        </button>
                    </div>
                    {detail && (
                        <div className="tk-controls tk-tabs">
                            {[
                                "Overview",
                                "Executions",
                                "Prompts",
                                "Models",
                                "Logs",
                            ].map((t) => (
                                <button
                                    key={t}
                                    aria-pressed={tab === t}
                                    onClick={() => update({ tab: t })}
                                >
                                    {t}
                                </button>
                            ))}
                        </div>
                    )}
                </>
            )}
            {failure && (
                <p role="alert">
                    {failure}{" "}
                    <button onClick={() => refresh((t) => t + 1)}>Retry</button>
                </p>
            )}
            {!failure && !report && !current && <p>Loading token usage…</p>}
            {current && <Breakdown data={current} navigate={navigate} />}
            {report && (
                <>
                    {["Overview", "Prompts", "Models"].includes(tab) &&
                        (provider ? [provider] : ["BMF", "MiniLM"]).map((p) => (
                            <Charts
                                key={p}
                                provider={p}
                                data={report}
                                detail={agent}
                                workflow={inspect}
                                choose={update}
                                tab={tab}
                            />
                        ))}
                    {tab !== "Models" && (
                        <>
                            {tab === "Prompts" ? (
                                <article>
                                    <h3>Prompts and replies</h3>
                                    {!count && <p>No matching prompts.</p>}
                                    {report.turns?.map((t) => (
                                        <div
                                            key={t.workflow_id}
                                            className="tk-entry"
                                        >
                                            <button
                                                className="tk-prompt"
                                                onClick={() =>
                                                    inspect(t.workflow_id)
                                                }
                                            >
                                                {t.prompt} →
                                            </button>
                                            <p>{t.reply || "No saved reply"}</p>
                                            <small>
                                                BMF {num(t.bmf)} · MiniLM{" "}
                                                {num(t.embedding)}{" "}
                                                {t.missing > 0 &&
                                                    " · Some counts unavailable"}
                                            </small>
                                        </div>
                                    ))}
                                </article>
                            ) : (
                                <Records
                                    rows={report.rows}
                                    inspect={inspect}
                                    logs={tab === "Logs"}
                                />
                            )}
                            <div className="tk-controls">
                                <button
                                    disabled={!page}
                                    onClick={() => update({ page: page - 1 })}
                                >
                                    Previous
                                </button>
                                Page {page + 1} · {count} records
                                <button
                                    disabled={(page + 1) * 25 >= count}
                                    onClick={() => update({ page: page + 1 })}
                                >
                                    Next
                                </button>
                            </div>
                        </>
                    )}
                </>
            )}
        </section>
    );
}
