import { useEffect, useState, type ReactNode } from "react";
import { ChevronRight, RefreshCw } from "lucide-react";
import {
    errorText,
    inspectWorkflow,
    locationOf,
    type Api,
    type Message,
    type Session,
    type Workflow,
} from "./api";
import { useSystemRoles } from "./registry";
import { AgentIO } from "./agent-io";
import { GraphPath } from "./traces";
import { SystemLogs } from "./system-logs";

type Conversation = Session & { updated_at: string };
type Usage = {
    agent_role: string | null;
    provider: string;
    executions: number;
    calls: number;
    missing: number;
    input: number | null;
    output: number | null;
    total: number | null;
};
type Page<T> = { items: T[]; next_cursor: string | null };
const sections = {
    overview: "Overview",
    sessions: "Conversations",
    workflows: "Activity & traces",
    tokens: "Token usage",
};
type Section = keyof typeof sections;
type Props = {
    api: Api;
    open: (id: string) => void;
    tokens: (id: string) => void;
};
const number = (value: number | null) => value?.toLocaleString() ?? "—";

function Load<T>({
    fetchData,
    children,
}: {
    fetchData: () => Promise<T>;
    children: (data: T) => ReactNode;
}) {
    // The parent keys each request by agent, section, cursor and selected record.
    const [request] = useState(() => fetchData);
    const [result, setResult] = useState<T>();
    const [error, setError] = useState("");
    const [retry, setRetry] = useState(0);
    useEffect(() => {
        let active = true;
        request()
            .then((value) => {
                if (active) setResult(value);
            })
            .catch((e) => {
                if (active) setError(errorText(e));
            });
        return () => {
            active = false;
        };
    }, [request, retry]);
    if (error)
        return (
            <p role="alert">
                {error}{" "}
                <button
                    className="outline"
                    onClick={() => {
                        setError("");
                        setRetry(retry + 1);
                    }}
                >
                    Try again
                </button>
            </p>
        );
    return result === undefined ? (
        <p role="status">Loading records…</p>
    ) : (
        children(result)
    );
}

function UsageTable({ rows }: { rows: Usage[] }) {
    const { label } = useSystemRoles();
    if (!rows.length) return <p>No recorded workflow usage.</p>;
    return (
        <>
            <p>
                All versions · Workflow usage only. Standalone indexing is
                excluded. A dash means no recorded count.
            </p>
            {["BMF", "MiniLM"].map((provider) => {
                const entries = rows.filter((r) => r.provider === provider);
                if (!entries.length) return null;
                const known = entries.filter((r) => r.total !== null);
                return (
                    <section key={provider}>
                        <h3>
                            {provider} ·{" "}
                            {known.length
                                ? number(
                                      known.reduce(
                                          (sum, r) => sum + r.total!,
                                          0,
                                      ),
                                  ) + " known tokens"
                                : "Usage unavailable"}
                        </h3>
                        {entries.some((r) => r.missing > 0) && (
                            <p>Some measurements are missing.</p>
                        )}
                        <div className="usage-scroll">
                            <table aria-label={provider + " token usage"}>
                                <thead>
                                    <tr>
                                        {[
                                            "System Agent",
                                            "Steps",
                                            "Calls",
                                            "Input",
                                            "Output",
                                            "Total",
                                        ].map((h) => (
                                            <th key={h}>{h}</th>
                                        ))}
                                    </tr>
                                </thead>
                                <tbody>
                                    {entries.map((r) => (
                                        <tr key={r.agent_role}>
                                            <th scope="row">
                                                {label(r.agent_role)}
                                            </th>
                                            <td>{r.executions}</td>
                                            <td>{r.calls}</td>
                                            <td>{number(r.input)}</td>
                                            <td>{number(r.output)}</td>
                                            <td>{number(r.total)}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    </section>
                );
            })}
        </>
    );
}

export function Trace({
    api,
    run,
    open,
    tokens,
}: Partial<Props> & { api: Api; run: Workflow }) {
    const { label } = useSystemRoles();
    const [logs, setLogs] = useState(false);
    const id = run.workflow_id;
    return (
        <>
            <h3>{run.prompt || "Prompt unavailable"}</h3>
            <div className="agent-actions">
                {open && (
                    <button className="outline" onClick={() => open(id)}>
                        View activity
                    </button>
                )}
                {tokens && (
                    <button className="outline" onClick={() => tokens(id)}>
                        Prompt tokens
                    </button>
                )}
                <button
                    className="outline"
                    aria-expanded={logs}
                    onClick={() => setLogs(!logs)}
                >
                    {logs ? "Hide logs" : "Show system logs"}
                </button>
            </div>
            {logs && <SystemLogs api={api} workflows={[run]} embedded />}
            <Load fetchData={() => inspectWorkflow(api, id)}>
                {({ workflow, events }) => {
                    const result = workflow.result;
                    const references =
                        result?.retrieval?.searches?.flatMap(
                            (s) => s.references ?? [],
                        ) ?? [];
                    const sources = [
                        ...new Set(
                            references.filter((r) => r.source).map(locationOf),
                        ),
                    ];
                    return (
                        <>
                            <p>
                                {workflow.status} · {workflow.attempts} attempts
                                · {events.length} steps ·{" "}
                                {events
                                    .reduce((ms, e) => ms + e.duration_ms, 0)
                                    .toLocaleString()}{" "}
                                ms summed steps
                            </p>
                            <small>
                                Workflow {id} · Session {run.session_id}
                            </small>
                            {workflow.issues?.map((issue, i) => (
                                <p key={i} className="monitor-error">
                                    {issue.code}
                                </p>
                            ))}
                            {result?.answer && (
                                <details open={run.playground}>
                                    <summary>Saved reply</summary>
                                    <p>{result.answer}</p>
                                </details>
                            )}
                            <h3>Knowledge used</h3>
                            {sources.length > 0 && (
                                <p>Retrieved · {sources.join(", ")}</p>
                            )}
                            <p>
                                {result?.citations?.length
                                    ? "Cited · " +
                                      result.citations
                                          .map(locationOf)
                                          .join(", ")
                                    : "No visible citations recorded."}
                            </p>
                            <h3>Recorded workflow</h3>
                            <GraphPath events={events} />
                            {!events.length && <p>No steps recorded yet.</p>}
                            {events.map((e) => (
                                <div className="monitor-step" key={e.event_id}>
                                    <strong>
                                        {label(e.role)} · {e.step}
                                    </strong>
                                    <span
                                        className={
                                            e.outcome === "error"
                                                ? "monitor-error"
                                                : ""
                                        }
                                    >
                                        {" "}
                                        {e.outcome} · {e.duration_ms} ms
                                    </span>
                                    <AgentIO
                                        event={e}
                                        prompt={run.prompt}
                                        answer={result?.answer}
                                    />
                                </div>
                            ))}
                        </>
                    );
                }}
            </Load>
        </>
    );
}

function Records<T extends Conversation | Workflow>({
    api,
    path,
    version,
    open,
    tokens,
}: Props & { path: string; version: number }) {
    const [cursors, setCursors] = useState([""]);
    const cursor = cursors.at(-1)!;
    const [selected, setSelected] = useState<T>();
    if (selected)
        return (
            <>
                <button
                    className="outline"
                    onClick={() => setSelected(undefined)}
                >
                    ← Back to list
                </button>
                {"workflow_id" in selected ? (
                    <Trace
                        key={version}
                        api={api}
                        run={selected}
                        open={open}
                        tokens={tokens}
                    />
                ) : (
                    <>
                        <h3>{selected.title || "Untitled chat"}</h3>
                        <small>
                            Session {selected.session_id} · Version{" "}
                            {selected.configuration_version?.slice(0, 8) ??
                                "legacy"}
                        </small>
                        <Load
                            key={version}
                            fetchData={() =>
                                api.list<Message>(
                                    "/sessions/" + selected.session_id,
                                )
                            }
                        >
                            {(messages) =>
                                messages.length ? (
                                    messages.map((m) => (
                                        <div
                                            className="monitor-step"
                                            key={m.message_id}
                                        >
                                            <strong>{m.role}</strong>
                                            <p>{m.content}</p>
                                            {m.citations?.length > 0 && (
                                                <small>
                                                    {m.citations
                                                        .map(locationOf)
                                                        .join(", ")}
                                                </small>
                                            )}
                                        </div>
                                    ))
                                ) : (
                                    <p>No saved messages.</p>
                                )
                            }
                        </Load>
                    </>
                )}
            </>
        );
    return (
        <Load
            key={cursor + version}
            fetchData={() =>
                api.request<Page<T>>(
                    path +
                        "?limit=15" +
                        (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""),
                )
            }
        >
            {(page) => (
                <>
                    {!page.items.length && <p>No records for this agent.</p>}
                    {page.items.map((item) => {
                        const run = "workflow_id" in item;
                        return (
                            <button
                                key={run ? item.workflow_id : item.session_id}
                                className="agent-record-row"
                                onClick={() => setSelected(item)}
                            >
                                <span>
                                    {run
                                        ? item.prompt || "Prompt unavailable"
                                        : item.title || "Untitled chat"}
                                    <small>
                                        {new Date(
                                            run
                                                ? item.created_at
                                                : item.updated_at,
                                        ).toLocaleString()}{" "}
                                        {run &&
                                            " · " +
                                                item.status +
                                                " · " +
                                                (item.roles?.join(", ") ||
                                                    item.step)}
                                    </small>
                                </span>
                                <ChevronRight size={16} />
                            </button>
                        );
                    })}
                    <div className="agent-actions">
                        {cursor && (
                            <button
                                className="outline"
                                onClick={() => setCursors(cursors.slice(0, -1))}
                            >
                                Previous
                            </button>
                        )}
                        {page.next_cursor && (
                            <button
                                className="outline"
                                onClick={() =>
                                    setCursors([...cursors, page.next_cursor!])
                                }
                            >
                                Next
                            </button>
                        )}
                    </div>
                </>
            )}
        </Load>
    );
}

export function AgentMonitor({
    id,
    selectable,
    children,
    ...props
}: Props & { id: string; selectable: boolean; children: ReactNode }) {
    const [section, setSection] = useState<Section>("overview");
    const [version, setVersion] = useState(0);
    if (!selectable) return children;
    const path = "/agents/" + id + "/monitor/" + section;
    return (
        <section className="agent-monitor">
            <div className="agent-bar" role="group" aria-label="Agent details">
                {(Object.keys(sections) as Section[]).map((s) => (
                    <button
                        key={s}
                        aria-pressed={s === section}
                        onClick={() => setSection(s)}
                    >
                        {sections[s]}
                    </button>
                ))}
                {section !== "overview" && (
                    <button
                        aria-label="Refresh agent records"
                        onClick={() => setVersion(version + 1)}
                    >
                        <RefreshCw size={15} />
                    </button>
                )}
            </div>
            {section === "overview" ? (
                children
            ) : (
                <div key={path}>
                    <h3>{sections[section]}</h3>
                    <small>Your retained records across versions</small>
                    {section === "tokens" ? (
                        <Load
                            key={version}
                            fetchData={() =>
                                props.api.request<Page<Usage>>(path)
                            }
                        >
                            {(page) => <UsageTable rows={page.items} />}
                        </Load>
                    ) : (
                        <Records version={version} path={path} {...props} />
                    )}
                </div>
            )}
        </section>
    );
}
