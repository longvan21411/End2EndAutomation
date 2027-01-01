import { WebMonitor } from "./web-monitor";
import { useEffect, useState } from "react";
import { Pause, Play } from "lucide-react";
import { errorText, type Api, type Workflow } from "./api";
import { LogExport } from "./log-export";
import "./system-logs.css";

const levels = ["Information", "Debug", "Error", "Unknown"] as const;
type Level = (typeof levels)[number];
const preference = "bmf.logLevels";
function savedLevels() {
    try {
        const saved = JSON.parse(localStorage.getItem(preference) || "null");
        if (Array.isArray(saved))
            return levels.filter((level) => saved.includes(level));
    } catch {
        // Storage can be unavailable in private browsing.
    }
    return [...levels];
}
function category(level: string): Level {
    switch (level) {
        case "INFO":
            return "Information";
        case "DEBUG":
            return "Debug";
        case "ERROR":
            return "Error";
        default:
            return "Unknown";
    }
}
type Entry = {
    created_at: string;
    level: string;
    source: string;
    message: string;
    request_id?: string;
    event_id?: string;
    error_code?: string;
    duration_ms?: number;
};
type Timeline = { workflow_id: string; status: string; items: Entry[] };

export function SystemLogs({
    embedded = false,
    initialId = "",
    api,
    workflows,
}: {
    embedded?: boolean;
    initialId?: string;
    api: Api;
    workflows: Workflow[];
}) {
    const [query, setQuery] = useState("");
    const [selected, setSelected] = useState(initialId);
    const [enabled, setEnabled] = useState<Level[]>(savedLevels);
    const [data, setData] = useState<Timeline>();
    const [live, setLive] = useState(true);
    const [failure, setFailure] = useState("");
    const [retry, setRetry] = useState(0);
    const needle = query.trim().toLowerCase();
    const matches = workflows.filter((w) =>
        [w.prompt, w.workflow_id, w.session_id, w.agent_id]
            .join(" ")
            .toLowerCase()
            .includes(needle),
    );
    const focus = matches.find((w) => w.workflow_id === selected) ?? matches[0];
    const id = focus?.workflow_id;

    useEffect(() => {
        if (!id) return;
        let stopped = false;
        let timer: number;
        setFailure("");
        async function load() {
            try {
                const result = await api.request<Timeline>(
                    "/system-logs/" + id,
                );
                if (stopped) return;
                if (result.workflow_id !== id || !Array.isArray(result.items))
                    throw Error("Unexpected log response.");
                setData(result);
                setFailure("");
            } catch (e) {
                if (!stopped) setFailure(errorText(e));
            }
            if (!stopped && live) timer = window.setTimeout(load, 3000);
        }
        load();
        return () => {
            stopped = true;
            window.clearTimeout(timer);
        };
    }, [api, id, live, retry]);

    const current = data && data.workflow_id === id ? data : undefined;
    const entries = current?.items ?? [];
    const visible = entries.filter((e) => enabled.includes(category(e.level)));
    function toggle(level: Level) {
        const next = enabled.includes(level)
            ? enabled.filter((l) => l !== level)
            : [...enabled, level];
        setEnabled(next);
        try {
            localStorage.setItem(preference, JSON.stringify(next));
        } catch {
            /* Keep in memory. */
        }
    }

    return (
        <section className={embedded ? "system-logs" : "page system-logs"}>
            {!embedded && (
                <WebMonitor
                    view="logs"
                    api={api}
                    workflow={id}
                    levels={enabled}
                />
            )}
            <div className="split">
                <h2>System logs</h2>
                <button className="outline" onClick={() => setLive(!live)}>
                    {live ? (
                        <>
                            <Pause /> Pause · 3s
                        </>
                    ) : (
                        <>
                            <Play /> Resume
                        </>
                    )}
                </button>
            </div>
            {!embedded && (
                <p>
                    Select a prompt to inspect its logs. Use Refresh to load new
                    prompts.
                </p>
            )}
            {workflows.length === 0 ? (
                <p>No prompts yet.</p>
            ) : (
                <>
                    {!embedded && (
                        <input
                            type="search"
                            placeholder="Search prompts or IDs"
                            aria-label="Search prompts or IDs"
                            value={query}
                            onChange={(e) => {
                                setSelected("");
                                setQuery(e.target.value);
                            }}
                        />
                    )}
                    {focus ? (
                        <>
                            {!embedded && (
                                <select
                                    aria-label="Select prompt"
                                    value={id}
                                    onChange={(e) =>
                                        setSelected(e.target.value)
                                    }
                                >
                                    {matches.map((w) => (
                                        <option
                                            value={w.workflow_id}
                                            key={w.workflow_id}
                                        >
                                            {new Date(
                                                w.created_at,
                                            ).toLocaleString()}{" "}
                                            · {w.playground && "Playground · "}
                                            {w.prompt || w.workflow_id}
                                        </option>
                                    ))}
                                </select>
                            )}
                            <div className="box log-context">
                                <strong>
                                    {focus.playground && "Playground · "}
                                    {focus.prompt || "Prompt unavailable"}
                                    {focus.agent_id && (
                                        <small>
                                            {" "}
                                            · User Agent · {focus.agent_id}
                                        </small>
                                    )}
                                </strong>
                                <small>
                                    {(
                                        current?.status || focus.status
                                    ).replaceAll("_", " ")}{" "}
                                    · Workflow {id}
                                </small>
                            </div>
                            <div
                                role="group"
                                aria-label="Log levels"
                                className="log-levels"
                            >
                                {levels.map((level) => (
                                    <button
                                        key={level}
                                        aria-pressed={enabled.includes(level)}
                                        aria-label={level}
                                        data-level={level}
                                        onClick={() => toggle(level)}
                                    >
                                        {level}{" "}
                                        <span>
                                            {
                                                entries.filter(
                                                    (e) =>
                                                        category(e.level) ===
                                                        level,
                                                ).length
                                            }
                                        </span>
                                    </button>
                                ))}
                            </div>
                            {failure && (
                                <p role="alert">
                                    Could not refresh logs. {failure}{" "}
                                    <button
                                        onClick={() => setRetry((n) => n + 1)}
                                    >
                                        Try again
                                    </button>
                                </p>
                            )}
                            {current ? (
                                <>
                                    <div className="split">
                                        <small>
                                            {visible.length} of {entries.length}{" "}
                                            entries · Oldest first
                                        </small>
                                        <LogExport
                                            kind="system-logs"
                                            id={id}
                                            label="Download logs JSON"
                                            disabled={!visible.length}
                                            records={() => ({
                                                workflow_id: id,
                                                agent_id: focus.agent_id,
                                                status: current.status,
                                                levels: enabled,
                                                entries: visible,
                                            })}
                                        />
                                    </div>
                                    {!visible.length && (
                                        <p>
                                            {entries.length
                                                ? "No entries match the selected levels."
                                                : "No logs recorded for this prompt."}
                                        </p>
                                    )}
                                    {visible.map((e, i) => (
                                        <details
                                            className="log-entry"
                                            key={
                                                e.event_id ||
                                                e.request_id ||
                                                id + e.created_at + i
                                            }
                                        >
                                            <summary>
                                                <span
                                                    className="log-label"
                                                    data-level={category(
                                                        e.level,
                                                    )}
                                                >
                                                    {category(e.level)}
                                                </span>
                                                <span>
                                                    {e.message}{" "}
                                                    {e.error_code && (
                                                        <strong>
                                                            {e.error_code}
                                                        </strong>
                                                    )}
                                                    <small>
                                                        {e.source} ·{" "}
                                                        {new Date(
                                                            e.created_at,
                                                        ).toLocaleString()}
                                                        {e.event_id &&
                                                            e.duration_ms !=
                                                                null &&
                                                            " · " +
                                                                e.duration_ms +
                                                                " ms"}
                                                    </small>
                                                </span>
                                            </summary>
                                            <pre>
                                                {JSON.stringify(e, null, 2)}
                                            </pre>
                                        </details>
                                    ))}
                                </>
                            ) : (
                                !failure && <p>Loading logs…</p>
                            )}
                        </>
                    ) : (
                        <p>No matching prompts.</p>
                    )}
                </>
            )}
        </section>
    );
}
