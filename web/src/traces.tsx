import { WebMonitor } from "./web-monitor";
import { LogExport } from "./log-export";
import { AgentIO } from "./agent-io";
import { useEffect, useState } from "react";
import {
    ArrowUpRight,
    ArrowRight,
    CircleCheck,
    CircleDashed,
    Pause,
    Play,
    Radio,
    Send,
} from "lucide-react";
import { errorText, type AgentEvent, type Api, type Session } from "./api";

type Trace = {
    playground?: boolean;
    agent_id?: string;
    request_id: string;
    created_at: string;
    method: string;
    path: string;
    status_code: number | null;
    duration_ms: number | null;
    session_id: string | null;
    workflow_id: string | null;
    session_created: string | null;
    prompt_sequence?: number;
    prompt_saved: string | null;
    reply_saved: string | null;
    prompt: string | null;
    status: string | null;
    step: string | null;
    attempts: number | null;
};
type Snapshot = {
    items: Trace[];
    selected: string | null;
    events: AgentEvent[];
};

function requestLog(t: Trace) {
    return {
        request_id: t.request_id,
        created_at: t.created_at,
        method: t.method,
        path: t.path,
        status_code: t.status_code,
        duration_ms: t.duration_ms,
        agent_id: t.agent_id,
        session_id: t.session_id,
        workflow_id: t.workflow_id,
        session_created: t.session_created,
        prompt_sequence: t.prompt_sequence,
        prompt_saved: t.prompt_saved,
        reply_saved: t.reply_saved,
        status: t.status,
        step: t.step,
        attempts: t.attempts,
    };
}

const time = (iso: string) =>
    new Date(iso).toLocaleTimeString([], { hour12: false });
const route = (t: Trace) =>
    t.method + " " + t.path.replace("/api/ai-agent", "");
const timing = (t: Trace) =>
    t.duration_ms === null ? "Pending" : t.duration_ms + " ms";
const failed = (t: Trace) => (t.status_code ?? 0) >= 400;

export function GraphPath({ events }: { events: Snapshot["events"] }) {
    // These three nodes fan out from plan_turn and join at review.
    const specialist = (step: string) =>
        ["api", "research", "lookup"].includes(step);
    const stages: AgentEvent[][] = [];
    for (const event of events) {
        const previous = stages.at(-1);
        if (
            previous &&
            specialist(previous[0].step) &&
            specialist(event.step)
        ) {
            previous.push(event);
        } else stages.push([event]);
    }
    if (!stages.length) return null;
    return (
        <div
            className="trace-path"
            role="group"
            aria-label="Recorded LangGraph path"
        >
            {stages.map((stage, index) => (
                <div key={stage[0].event_id}>
                    {index > 0 && <ArrowRight />}
                    <div>
                        {stage.map((node) => (
                            <span
                                key={node.event_id}
                                title={node.role + " · " + node.outcome}
                                className={
                                    node.outcome === "error"
                                        ? "workflow-error"
                                        : ""
                                }
                            >
                                {node.step.replaceAll("_", " ")}
                            </span>
                        ))}
                    </div>
                </div>
            ))}
        </div>
    );
}

function Detail({
    item,
    events,
    openChat,
}: {
    item: Trace;
    events: Snapshot["events"];
    openChat: (id: string) => void;
}) {
    const sid = item.session_id;
    return (
        <section className="box trace-detail" aria-label="Request details">
            <div className="split">
                <strong>
                    {item.method} {item.path}
                </strong>
                <b className={failed(item) ? "workflow-error" : ""}>
                    {item.status_code === null
                        ? "Pending"
                        : item.status_code + " · " + timing(item)}
                </b>
            </div>
            <p className="trace-meta">
                {new Date(item.created_at).toLocaleString()}
            </p>
            <div className="split">
                <code>Request · {item.request_id}</code>
                <LogExport
                    kind="trace"
                    label="Download trace JSON"
                    id={item.request_id}
                    records={() => ({ request: requestLog(item) })}
                    events={events}
                />
            </div>
            {item.prompt && (
                <blockquote>
                    {item.prompt}
                    {item.prompt.length === 240 ? "…" : ""}
                </blockquote>
            )}
            {sid && (
                <>
                    <div className="split">
                        <h3>PostgreSQL</h3>
                        {item.playground ? (
                            <strong>Playground</strong>
                        ) : (
                            <button onClick={() => openChat(sid)}>
                                Open chat <ArrowUpRight />
                            </button>
                        )}
                    </div>
                    <code>Session · {sid}</code>
                    {item.prompt_sequence && (
                        <small>
                            {item.prompt_sequence > 1
                                ? "Reused conversation"
                                : "First turn"}
                        </small>
                    )}
                    {item.agent_id && <code>User Agent · {item.agent_id}</code>}
                    <div className="trace-checks">
                        {[
                            ["Session created", item.session_created],
                            ...(item.workflow_id
                                ? [
                                      ["Prompt saved", item.prompt_saved],
                                      ["Reply saved", item.reply_saved],
                                  ]
                                : []),
                        ].map(([label, stamp]) => (
                            <div key={label} className="line">
                                {stamp ? <CircleCheck /> : <CircleDashed />}
                                <span>{label}</span>
                                <small>
                                    {stamp ? time(stamp) : "No record"}
                                </small>
                            </div>
                        ))}
                    </div>
                </>
            )}
            {!sid && (
                <p className="trace-meta">
                    No chat session linked to this request.
                </p>
            )}
            {item.workflow_id && (
                <>
                    <div className="split">
                        <h3>LangGraph</h3>
                        <strong className="trace-status">
                            {item.status?.replaceAll("_", " ")}
                        </strong>
                    </div>
                    <code>Workflow · {item.workflow_id}</code>
                    <p className="trace-meta">
                        Last step · {item.step} &nbsp; Attempts ·{" "}
                        {item.attempts}
                    </p>
                    <GraphPath events={events} />
                    <ol className="trace-steps">
                        {events.map((event) => (
                            <li key={event.event_id}>
                                <div className="split">
                                    <strong>
                                        {event.step.replaceAll("_", " ")}
                                    </strong>
                                    <span
                                        className={
                                            !["error", "partial"].includes(
                                                event.outcome,
                                            )
                                                ? ""
                                                : "workflow-error"
                                        }
                                    >
                                        {event.outcome}
                                    </span>
                                </div>
                                <div className="split trace-meta">
                                    <span>
                                        {event.role} · {time(event.created_at)}
                                    </span>
                                    <span>
                                        {event.usage?.total_tokens
                                            ? event.usage.total_tokens +
                                              " tokens · "
                                            : ""}
                                        {event.duration_ms} ms
                                    </span>
                                </div>
                                <AgentIO event={event} prompt={item.prompt} />
                            </li>
                        ))}
                    </ol>
                    {!events.length && <p>No steps recorded yet.</p>}
                </>
            )}
        </section>
    );
}

export function TracePanel({
    initialId = "",
    api,
    refresh,
    created,
    openChat,
}: {
    initialId?: string;
    api: Api;
    refresh: number;
    created: (s: Session) => void;
    openChat: (id: string) => void;
}) {
    const [data, setData] = useState<Snapshot>();
    const [live, setLive] = useState(true);
    const [selected, setSelected] = useState(initialId);
    const [filter, setFilter] = useState("all");
    const [query, setQuery] = useState("");
    const [error, setError] = useState("");
    const [prompt, setPrompt] = useState("");
    const [sending, setSending] = useState(false);
    const [sendError, setSendError] = useState("");
    const [revision, setRevision] = useState(0);

    useEffect(() => {
        let stopped = false;
        let timer: number;
        async function update() {
            try {
                const result = await api.request<Snapshot>(
                    "/traces" +
                        (selected
                            ? "?selected=" + encodeURIComponent(selected)
                            : ""),
                );
                if (!stopped) {
                    setData(result);
                    setError("");
                }
            } catch (e) {
                if (!stopped) setError(errorText(e));
            }
            if (!stopped && live) timer = window.setTimeout(update, 2000);
        }
        update();
        return () => {
            stopped = true;
            window.clearTimeout(timer);
        };
    }, [api, live, selected, refresh, revision]);

    async function send() {
        const message = prompt.trim();
        if (sending || !message) return;
        setSending(true);
        setLive(true);
        setSendError("");
        setSelected("");
        setQuery("");
        setFilter("all");
        try {
            const session = await api.request<Session>("/sessions", "POST", {
                title: message.slice(0, 70),
            });
            created(session);
            await api.request(
                "/chat",
                "POST",
                { session_id: session.session_id, message },
                crypto.randomUUID(),
                undefined,
                setSelected,
            );
            setPrompt("");
        } catch (e) {
            setSendError(errorText(e));
        } finally {
            setSending(false);
            setRevision((n) => n + 1);
        }
    }
    const needle = query.trim().toLowerCase();
    const rows =
        data?.items.filter(
            (t) =>
                (filter === "all" ||
                    (filter === "errors"
                        ? failed(t)
                        : t.path.endsWith("/chat"))) &&
                [
                    t.prompt,
                    t.request_id,
                    t.path,
                    t.method,
                    t.workflow_id,
                    t.session_id,
                    t.status_code,
                ]
                    .join(" ")
                    .toLowerCase()
                    .includes(needle),
        ) ?? [];
    const focus = rows.find(
        (t) => t.request_id === (selected || data?.selected),
    );
    return (
        <section className="page traces">
            <WebMonitor view="trace" api={api} workflow={focus?.workflow_id} />
            <div className="split">
                <h2>Flask Requests</h2>
                <button className="outline" onClick={() => setLive(!live)}>
                    {live ? (
                        <>
                            <Radio /> Live · 2s <Pause /> Pause
                        </>
                    ) : (
                        <>
                            <Play /> Resume
                        </>
                    )}
                </button>
            </div>
            <p>
                Your latest 200 AI requests. Select one to inspect its saved
                messages and workflow.
            </p>
            <form
                className="line trace-send"
                onSubmit={(e) => {
                    e.preventDefault();
                    send();
                }}
            >
                <input
                    aria-label="Trace a new prompt"
                    placeholder="Send a prompt in a new chat"
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    disabled={sending}
                    maxLength={8000}
                />
                <button
                    className="primary"
                    disabled={!prompt.trim() || sending}
                >
                    <Send />
                    {sending ? "Tracing…" : "Send & trace"}
                </button>
            </form>
            {sendError && <p role="alert">{sendError}</p>}
            {error && (
                <p role="alert">
                    Trace refresh failed. {error}{" "}
                    <button onClick={() => setRevision((n) => n + 1)}>
                        Try again
                    </button>
                </p>
            )}
            <div className="trace-grid">
                <section aria-label="Flask access log">
                    <div className="line trace-filter">
                        <input
                            type="search"
                            aria-label="Search traces"
                            placeholder="Prompt, route or ID"
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                        />
                        <select
                            aria-label="Filter requests"
                            value={filter}
                            onChange={(e) => setFilter(e.target.value)}
                        >
                            <option value="all">All AI</option>
                            <option value="chat">Chat</option>
                            <option value="errors">Errors</option>
                        </select>
                    </div>
                    <div className="split trace-export">
                        <small>{rows.length} requests · Metadata only</small>
                        <LogExport
                            kind="requests"
                            label="Download list JSON"
                            disabled={!rows.length}
                            records={() => ({ requests: rows.map(requestLog) })}
                        />
                    </div>
                    <div className="trace-list">
                        {rows.map((t) => (
                            <button
                                key={t.request_id}
                                aria-pressed={
                                    focus?.request_id === t.request_id
                                }
                                onClick={() => setSelected(t.request_id)}
                            >
                                <span className="split">
                                    <span>{route(t)}</span>
                                    <b
                                        className={
                                            failed(t) ? "workflow-error" : ""
                                        }
                                    >
                                        {t.status_code ?? "Pending"}
                                    </b>
                                </span>
                                {t.prompt && t.method === "POST" && (
                                    <span className="trace-preview">
                                        {t.prompt}
                                    </span>
                                )}
                                <span className="split trace-meta">
                                    <span>
                                        {time(t.created_at)} · {timing(t)}
                                    </span>
                                    <code>{t.request_id.slice(-8)}</code>
                                </span>
                            </button>
                        ))}
                        {!rows.length && !error && (
                            <p>
                                {!data
                                    ? "Loading requests…"
                                    : !data.items.length
                                      ? "No requests yet. Send a prompt to start."
                                      : "No matching requests."}
                            </p>
                        )}
                    </div>
                </section>
                <div>
                    {selected && (
                        <button
                            className="trace-follow"
                            onClick={() => setSelected("")}
                        >
                            Follow latest chat
                        </button>
                    )}
                    {data && focus && data.selected === focus.request_id ? (
                        <Detail
                            item={focus}
                            events={data.events}
                            openChat={openChat}
                        />
                    ) : (
                        <p>
                            {selected && data && !data.selected
                                ? "This trace is no longer available."
                                : focus
                                  ? "Loading details…"
                                  : "Select a request to see details."}
                        </p>
                    )}
                </div>
            </div>
        </section>
    );
}
