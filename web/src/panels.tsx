import { WebMonitor } from "./web-monitor";
import { GitMonitor } from "./git-monitor";
import { useSystemRoles } from "./registry";
import { LogExport, workflowLog } from "./log-export";
import { AgentIO } from "./agent-io";
import { useEffect, useRef, useState } from "react";
import {
    FileText,
    CircleCheck,
    CircleAlert,
    X,
    Trash2,
    RefreshCw,
    Search,
    Upload,
    ChevronRight,
    Check,
    Clock3,
} from "lucide-react";
import {
    locationOf,
    inspectWorkflow,
    errorText,
    type Api,
    type AgentEvent,
    type DocumentRow,
    type Match,
    type Session,
    type Workflow,
} from "./api";

export type Run = (label: string, job: () => Promise<void>) => void;
export type IndexResult = {
    source: string;
    action: "upload" | "reindex" | "view";
    doc?: DocumentRow;
    failure?: string;
};

function IndexSummary({
    result,
    close,
}: {
    result: IndexResult;
    close: () => void;
}) {
    const { doc, source, failure, action } = result;
    const card = useRef<HTMLElement>(null);
    useEffect(() => {
        card.current?.scrollIntoView?.({ block: "nearest" });
    }, [result]);
    const failed = !!failure || doc?.status === "failed";
    const heading = failed
        ? "Indexing failed"
        : doc?.status !== "ready"
          ? "Indexing in progress"
          : doc.duplicate
            ? "Already indexed"
            : action === "view"
              ? "Ready for search"
              : action === "reindex"
                ? "Reindexing complete"
                : "Indexing complete";
    const preview = doc?.preview ?? [];
    return (
        <section
            className="index-result box"
            ref={card}
            aria-label="Indexing result"
        >
            <div className="split">
                <strong
                    className={"line " + (failed ? "workflow-error" : "")}
                    role={failed ? "alert" : "status"}
                >
                    {failed ? (
                        <CircleAlert />
                    ) : doc?.status === "ready" ? (
                        <CircleCheck />
                    ) : (
                        <Clock3 />
                    )}
                    {heading}
                </strong>
                <button
                    className="icon"
                    aria-label="Dismiss indexing result"
                    onClick={close}
                >
                    <X />
                </button>
            </div>
            <strong>{source}</strong>
            {doc?.duplicate && (
                <p>
                    This content is already indexed as{" "}
                    <strong>{doc.source}</strong>. No new chunks were created. 0
                    new tokens used.
                </p>
            )}
            {failed && (
                <p>
                    {failure || doc?.error}{" "}
                    {doc?.revision
                        ? "The previous revision is still searchable."
                        : ""}{" "}
                    {doc?.status === "failed" &&
                        "Check System status before trying Reindex again."}
                </p>
            )}
            {doc && doc.revision > 0 && (
                <>
                    <div className="index-stats">
                        <span>
                            {doc.chunk_count}{" "}
                            {doc.chunk_count === 1 ? "chunk" : "chunks"}
                        </span>
                        <span>Revision {doc.revision}</span>
                        <span title="Non-padding input tokens across all chunks of this revision, including overlap and special tokens.">
                            MiniLM tokens ·{" "}
                            {doc.embedding_tokens?.toLocaleString() ??
                                "Unavailable"}
                        </span>
                        <span>0 BMF tokens · Local indexing</span>
                        <span>
                            Updated {new Date(doc.updated_at).toLocaleString()}
                        </span>
                    </div>
                    {!failed && doc.status === "ready" && (
                        <p>
                            Search below or select{" "}
                            <strong>
                                {doc.scope === "knowledge"
                                    ? "My documents"
                                    : "Repository"}
                            </strong>{" "}
                            in chat to ask a question.
                        </p>
                    )}
                    {preview.length > 0 && (
                        <div className="index-preview">
                            <strong>Indexed text</strong>{" "}
                            <small>
                                Showing {preview.length} of {doc.chunk_count}{" "}
                                {doc.chunk_count === 1 ? "chunk" : "chunks"}
                            </small>
                            {preview.map(({ ordinal, locator, excerpt }, i) => (
                                <details key={ordinal} open={i === 0}>
                                    <summary>
                                        Chunk {ordinal + 1} ·{" "}
                                        {locator.page
                                            ? "Page " + locator.page
                                            : "Lines " +
                                              locator.line_start +
                                              "–" +
                                              locator.line_end}
                                    </summary>
                                    <p>{excerpt}</p>
                                </details>
                            ))}
                        </div>
                    )}
                </>
            )}
        </section>
    );
}

type DocumentsProps = {
    api: Api;
    run: Run;
    items: DocumentRow[];
    upload: () => void;
    reload: () => Promise<void>;
    result?: IndexResult;
    showResult: (value?: IndexResult) => void;
    reindex: (doc: DocumentRow) => void;
};
export function Documents({
    api,
    run,
    items,
    upload,
    reload,
    result,
    showResult,
    reindex,
}: DocumentsProps) {
    const [hits, setHits] = useState<Match[]>();
    useEffect(() => {
        if (result) setHits(undefined);
    }, [result]);
    function remove(doc: DocumentRow) {
        if (!confirm("Delete “" + doc.source + "” and its search index?"))
            return;
        run("Deleting document", async () => {
            await api.request("/documents/" + doc.document_id, "DELETE");
            setHits(undefined);
            await reload();
        });
    }
    function inspect(doc: DocumentRow) {
        run("Loading indexed text", async () => {
            const saved = await api.request<DocumentRow>(
                "/documents/" + doc.document_id,
            );
            showResult({ source: saved.source, action: "view", doc: saved });
        });
    }
    return (
        <div className="page">
            <div className="split">
                <h2>Document library</h2>
                <button className="primary" onClick={upload}>
                    <Upload /> Upload
                </button>
            </div>
            <p>PDF, Markdown or plain text · Up to 20 MiB per file</p>
            <GitMonitor view="documents" api={api} refresh={items.length} />
            <WebMonitor view="documents" api={api} refresh={items.length} />
            {result && (
                <IndexSummary result={result} close={() => showResult()} />
            )}
            <form
                className="line"
                onSubmit={(e) => {
                    e.preventDefault();
                    const query = String(
                        new FormData(e.currentTarget).get("query"),
                    ).trim();
                    if (!query) return;
                    showResult();
                    run("Searching", async () =>
                        setHits(
                            (
                                await api.request<{ matches: Match[] }>(
                                    "/search",
                                    "POST",
                                    { query },
                                )
                            ).matches,
                        ),
                    );
                }}
            >
                <input
                    name="query"
                    aria-label="Search documents"
                    maxLength={8000}
                    required
                    placeholder="Search document contents"
                    onChange={() => setHits(undefined)}
                />
                <button className="outline" aria-label="Search">
                    <Search />
                </button>
            </form>
            {hits && (
                <section>
                    <h3>Search results</h3>
                    {!hits.length && <p>No matching excerpts.</p>}
                    {hits.map((hit, i) => (
                        <article className="box" key={i}>
                            <strong>{locationOf(hit.citation)}</strong>
                            <p>{hit.excerpt}</p>
                        </article>
                    ))}
                </section>
            )}
            <h3>Files ({items.length})</h3>
            {!items.length && (
                <p>Upload a file to make it searchable in chat.</p>
            )}
            {items.map((doc) => (
                <div className="row" key={doc.document_id}>
                    <FileText />
                    <button
                        className="grow doc-view"
                        aria-label={"View index for " + doc.source}
                        title="View indexing result"
                        onClick={() => inspect(doc)}
                    >
                        {doc.source}
                        {doc.projects?.length ? (
                            <small>
                                Project agents · {doc.projects.join(", ")}
                            </small>
                        ) : null}
                        <small>
                            {doc.scope} · {doc.status} · Revision {doc.revision}{" "}
                            · {doc.chunk_count}{" "}
                            {doc.chunk_count === 1 ? "chunk" : "chunks"}
                        </small>
                    </button>
                    {doc.scope === "knowledge" && (
                        <>
                            <button
                                className="icon"
                                aria-label={"Reindex " + doc.source}
                                title="Reindex"
                                onClick={() => reindex(doc)}
                            >
                                <RefreshCw />
                            </button>
                            <button
                                className="icon"
                                aria-label={"Delete " + doc.source}
                                title="Delete"
                                onClick={() => remove(doc)}
                            >
                                <Trash2 />
                            </button>
                        </>
                    )}
                </div>
            ))}
        </div>
    );
}
// The backend records the "run" step only when an attempt exits with an error.
function interrupted(workflow: Workflow) {
    return (
        !workflow.scheduled_for &&
        workflow.status === "running" &&
        workflow.step === "run"
    );
}

function workflowLabel(workflow: Workflow) {
    if (workflow.status === "running" && workflow.step === "scheduled")
        return "Scheduled";
    return interrupted(workflow)
        ? "Interrupted"
        : workflow.status.replaceAll("_", " ");
}

function active(w: Workflow) {
    return w.status === "running" || w.status === "awaiting_approval";
}

function AgentSummary({
    workflow,
    events,
}: {
    workflow: Workflow;
    events: AgentEvent[];
}) {
    const { agents } = useSystemRoles();
    return (
        <ul className="agent-summary" aria-label="Agents for this message">
            {agents.map(([role, name]) => {
                const steps = events.filter((e) => e.role === role);
                const last = steps.at(-1);
                const duration = steps.reduce(
                    (sum, e) => sum + e.duration_ms,
                    0,
                );
                return (
                    <li key={role} data-outcome={last?.outcome}>
                        <strong>{name} Agent</strong>
                        <small>
                            {last
                                ? (last.outcome === "ok"
                                      ? "Completed"
                                      : last.outcome) +
                                  " · " +
                                  duration +
                                  " ms"
                                : active(workflow)
                                  ? "No steps yet"
                                  : "Did not run"}
                        </small>
                    </li>
                );
            })}
        </ul>
    );
}

export function ActivityList({
    initialId = "",
    api,
    items,
    sessions,
    open,
    act,
}: {
    initialId?: string;
    api: Api;
    items: Workflow[];
    sessions: Session[];
    open: (w: Workflow) => void;
    act: (choice: string, w: Workflow) => void;
}) {
    const [rows, setRows] = useState(items);
    const { agents } = useSystemRoles();
    const [selected, setSelected] = useState(initialId);
    const [filter, setFilter] = useState("all");
    const [detail, setDetail] =
        useState<Awaited<ReturnType<typeof inspectWorkflow>>>();
    const [failure, setFailure] = useState("");
    const [revision, setRevision] = useState(0);
    const monitoring = rows.some(active);

    useEffect(() => {
        let stopped = false;
        let timer: number;
        async function update(refreshList: boolean) {
            try {
                const list = refreshList
                    ? await api.list<Workflow>("/workflows")
                    : undefined;
                if (stopped) return;
                if (list) {
                    setRows(list);
                    if (
                        selected &&
                        !list.some((w) => w.workflow_id === selected)
                    ) {
                        setDetail(undefined);
                        setSelected("");
                        setFailure("");
                        return;
                    }
                }
                if (selected) {
                    const result = await inspectWorkflow(api, selected);
                    if (stopped) return;
                    setDetail(result);
                    setRows((old) =>
                        old.map((w) =>
                            w.workflow_id === selected
                                ? {
                                      ...w,
                                      ...result.workflow,
                                      roles: result.events.map((e) => e.role),
                                  }
                                : w,
                        ),
                    );
                }
                setFailure("");
            } catch (e) {
                if (!stopped) setFailure(errorText(e));
            }
            if (!stopped && monitoring)
                timer = window.setTimeout(() => update(true), 5000);
        }
        if (selected || revision) update(revision > 0);
        else if (monitoring)
            timer = window.setTimeout(() => update(true), 5000);
        return () => {
            stopped = true;
            window.clearTimeout(timer);
        };
    }, [api, selected, monitoring, revision]);

    function chatLabel(w: Workflow) {
        const title =
            sessions.find((s) => s.session_id === w.session_id)?.title ||
            "Chat";
        return title === w.prompt ? "" : title + " · ";
    }

    const visible = rows.filter(
        (w) =>
            w.workflow_id === selected ||
            filter === "all" ||
            (filter === "interrupted"
                ? interrupted(w)
                : w.status === filter && !interrupted(w)),
    );
    if (initialId && selected === initialId)
        visible.sort(
            (a, b) =>
                Number(b.workflow_id === initialId) -
                Number(a.workflow_id === initialId),
        );
    const current =
        detail?.workflow.workflow_id === selected &&
        rows.some(
            (w) =>
                w.workflow_id === selected &&
                w.status === detail.workflow.status,
        )
            ? detail
            : undefined;
    return (
        <section className="page activity">
            <WebMonitor view="activity" api={api} workflow={selected} />
            <div className="split">
                <h2>Agent activity</h2>
                <select
                    aria-label="Filter workflows"
                    value={filter}
                    onChange={(e) => {
                        setFilter(e.target.value);
                        setFailure("");
                        setSelected("");
                        setDetail(undefined);
                    }}
                >
                    <option value="all">All workflows</option>
                    <option value="awaiting_approval">Awaiting approval</option>
                    <option value="interrupted">Interrupted</option>
                    <option value="running">Running</option>
                    <option value="completed">Completed</option>
                    <option value="rejected">Rejected</option>
                    <option value="failed">Failed</option>
                </select>
            </div>
            <p>
                Each message lists the agents that ran. Select a message to
                inspect registered roles and their recorded steps.
            </p>
            {monitoring && (
                <small>Checking open workflows every 5 seconds.</small>
            )}
            {failure && (
                <p role="alert">
                    Could not update activity. {failure}
                    <button onClick={() => setRevision((n) => n + 1)}>
                        Try again
                    </button>
                </p>
            )}
            {!rows.length ? (
                <p>No workflows yet.</p>
            ) : (
                !visible.length && <p>No workflows match this status.</p>
            )}
            {visible.map((w) => (
                <div key={w.workflow_id}>
                    <button
                        className="row"
                        aria-expanded={selected === w.workflow_id}
                        onClick={() => {
                            setFailure("");
                            setDetail(undefined);
                            setSelected(
                                selected === w.workflow_id ? "" : w.workflow_id,
                            );
                        }}
                    >
                        {w.status === "completed" ? <Check /> : <Clock3 />}
                        <span className="grow">
                            {w.prompt && (
                                <strong className="activity-prompt">
                                    {w.prompt}
                                </strong>
                            )}
                            <small>
                                {w.playground && "Playground · "}
                                {w.agent_id && w.agent_id + " · "}
                                {chatLabel(w)}
                                {new Date(w.created_at).toLocaleString()} ·{" "}
                                {w.step.replaceAll("_", " ")}
                            </small>
                            <span className="agent-tags">
                                {agents
                                    .filter(([role]) => w.roles?.includes(role))
                                    .map(([role, name]) => (
                                        <span key={role}>{name}</span>
                                    ))}
                            </span>
                        </span>
                        <span>{workflowLabel(w)}</span>
                        <ChevronRight />
                    </button>
                    {selected === w.workflow_id &&
                        (current ? (
                            <>
                                <div className="split activity-info">
                                    <small>
                                        Workflow · {w.workflow_id}
                                        {current.workflow.attempts !==
                                            undefined &&
                                            " · Attempts " +
                                                current.workflow.attempts}
                                    </small>
                                    <LogExport
                                        kind="workflow"
                                        id={w.workflow_id}
                                        label="Download workflow JSON"
                                        records={() => ({
                                            workflow: workflowLog({
                                                ...w,
                                                ...current.workflow,
                                            }),
                                        })}
                                        events={current.events}
                                    />
                                    {!w.playground && (
                                        <button
                                            className="outline"
                                            onClick={() => open(w)}
                                        >
                                            Open chat
                                        </button>
                                    )}
                                </div>
                                <AgentSummary
                                    workflow={current.workflow}
                                    events={current.events}
                                />
                                <Progress
                                    expanded
                                    workflow={{
                                        ...current.workflow,
                                        playground: w.playground,
                                        prompt: w.prompt,
                                    }}
                                    events={current.events}
                                    act={(choice) =>
                                        act(choice, current.workflow)
                                    }
                                />
                            </>
                        ) : (
                            !failure && <p>Loading workflow…</p>
                        ))}
                </div>
            ))}
        </section>
    );
}
export function Progress({
    expanded = false,
    workflow,
    events,
    act,
}: {
    expanded?: boolean;
    workflow: Workflow;
    events: AgentEvent[];
    act: (choice: string) => void;
}) {
    const action = workflow.pending_action;
    return (
        <section className="progress box" aria-label="Workflow">
            {workflow.scheduled_for && (
                <p>
                    Scheduled for{" "}
                    {new Date(workflow.scheduled_for).toLocaleString()}
                </p>
            )}
            {interrupted(workflow) && (
                <p className="workflow-error">
                    The last attempt stopped before it could reply. Select
                    Resume workflow to retry the same request.
                </p>
            )}
            {workflow.status === "failed" && (
                <p className="workflow-error">
                    {workflow.scheduled_for
                        ? "Scheduled workflow stopped."
                        : "Retry limit reached."}{" "}
                    Check System status, then send your request again as a new
                    message.
                </p>
            )}
            <details
                open={
                    expanded ||
                    (workflow.status === "running" && !interrupted(workflow))
                }
            >
                <summary>Agent activity · {workflowLabel(workflow)}</summary>
                {!events.length && <small>No steps recorded yet.</small>}
                {events.map((e) => (
                    <div key={e.event_id}>
                        <div className="event">
                            {e.role} · {e.step} · {e.outcome}
                            <small>
                                {e.duration_ms} ms{" "}
                                {e.usage &&
                                    " · " + e.usage.total_tokens + " tokens"}
                            </small>
                        </div>
                        <AgentIO
                            event={e}
                            prompt={workflow.prompt}
                            answer={workflow.result?.answer}
                        />
                    </div>
                ))}
            </details>
            {action && (
                <>
                    <p>
                        Rename this chat to{" "}
                        <strong>“{action.arguments.title}”</strong>?
                    </p>
                    <div className="line">
                        <button
                            className="primary"
                            onClick={() => act("approve")}
                        >
                            Approve
                        </button>
                        <button
                            className="outline"
                            onClick={() => act("reject")}
                        >
                            Reject
                        </button>
                    </div>
                </>
            )}
            {workflow.status === "running" &&
                !workflow.scheduled_for &&
                !workflow.playground && (
                    <button className="outline" onClick={() => act("retry")}>
                        Resume workflow
                    </button>
                )}
        </section>
    );
}
