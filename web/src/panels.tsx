import { useState } from "react";
import {
    FileText,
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
    type Api,
    type AgentEvent,
    type DocumentRow,
    type Match,
    type Session,
    type Workflow,
    type Status,
} from "./api";

export type Run = (label: string, job: () => Promise<void>) => void;
type DocumentsProps = {
    api: Api;
    run: Run;
    items: DocumentRow[];
    upload: () => void;
    reload: () => Promise<void>;
};
export function Documents({ api, run, items, upload, reload }: DocumentsProps) {
    const [hits, setHits] = useState<Match[]>();
    function change(doc: DocumentRow, remove: boolean) {
        if (
            remove &&
            !confirm("Delete “" + doc.source + "” and its search index?")
        )
            return;
        run(remove ? "Deleting document" : "Reindexing", async () => {
            await api.request(
                "/documents/" + doc.document_id + (remove ? "" : "/reindex"),
                remove ? "DELETE" : "POST",
            );
            setHits(undefined);
            await reload();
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
            <form
                className="line"
                onSubmit={(e) => {
                    e.preventDefault();
                    const query = String(
                        new FormData(e.currentTarget).get("query"),
                    ).trim();
                    if (query)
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
                    <div className="grow">
                        {doc.source}
                        <small>
                            {doc.scope} · {doc.status} · Revision {doc.revision}{" "}
                            · {doc.chunk_count} chunks
                        </small>
                    </div>
                    {doc.scope === "knowledge" && (
                        <>
                            <button
                                className="icon"
                                aria-label={"Reindex " + doc.source}
                                title="Reindex"
                                onClick={() => change(doc, false)}
                            >
                                <RefreshCw />
                            </button>
                            <button
                                className="icon"
                                aria-label={"Delete " + doc.source}
                                title="Delete"
                                onClick={() => change(doc, true)}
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
export function StatusPanel({
    status,
    servers,
}: {
    status?: Status;
    servers: { name: string; available: boolean }[];
}) {
    return (
        <section className="page">
            <h2>System status</h2>
            <p>
                Configuration reported by the API. Unchecked services haven’t
                been tested.
            </p>
            {status &&
                Object.entries(status.components).map(([name, state]) => (
                    <div className="row" key={name}>
                        <strong className="grow">{name.toUpperCase()}</strong>
                        {state}
                    </div>
                ))}
            <h3>MCP discovery</h3>
            {servers.map((server) => (
                <div key={server.name} className="row">
                    {server.name} ·{" "}
                    {server.available ? "Available" : "Unavailable"}
                </div>
            ))}
            {!servers.length && <p>No servers visible to this account.</p>}
        </section>
    );
}
export function ActivityList({
    items,
    sessions,
    open,
}: {
    items: Workflow[];
    sessions: Session[];
    open: (w: Workflow) => void;
}) {
    return (
        <section className="page">
            <h2>Agent activity</h2>
            <p>
                Open a workflow to inspect its steps or review a pending action.
            </p>
            {!items.length && <p>No workflows yet.</p>}
            {items.map((w) => (
                <button
                    className="row"
                    key={w.workflow_id}
                    onClick={() => open(w)}
                >
                    {w.status === "completed" ? <Check /> : <Clock3 />}
                    <span className="grow">
                        {sessions.find((s) => s.session_id === w.session_id)
                            ?.title || "Chat"}
                        <small>{new Date(w.created_at).toLocaleString()}</small>
                    </span>
                    <span>{w.status.replaceAll("_", " ")}</span>
                    <ChevronRight />
                </button>
            ))}
        </section>
    );
}
export function Progress({
    workflow,
    events,
    act,
}: {
    workflow: Workflow;
    events: AgentEvent[];
    act: (choice: string) => void;
}) {
    const action = workflow.pending_action;
    return (
        <section className="progress box" aria-label="Workflow">
            <details open={workflow.status === "running"}>
                <summary>
                    Agent activity · {workflow.status.replaceAll("_", " ")}
                </summary>
                {events.map((e) => (
                    <div className="event" key={e.event_id}>
                        {e.role} · {e.step} · {e.outcome}
                        <small>
                            {e.duration_ms} ms{" "}
                            {e.usage &&
                                " · " + e.usage.total_tokens + " tokens"}
                        </small>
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
            {workflow.status === "running" && (
                <button className="outline" onClick={() => act("retry")}>
                    Resume workflow
                </button>
            )}
        </section>
    );
}
