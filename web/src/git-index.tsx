import { useEffect, useState } from "react";
import { errorText, type Api } from "./api";

type Target = {
    repository_id: string;
    name: string;
    branch: string;
    refs: string[];
    options: string[];
    grants: string[];
};
type Job = {
    job_id: string;
    ref: string;
    sha: string;
    state: string;
    counts: Record<string, number>;
    tokens: number | null;
    started_at: string;
    finished_at: string | null;
    parser: string;
    embedding: string;
    error: string | null;
};

export function GitIndex({
    api,
    id,
    admin,
}: {
    api: Api;
    id: string;
    admin: boolean;
}) {
    const base = "/agents/" + id + "/git/repositories";
    const [targets, setTargets] = useState<Target[]>([]);
    const [selected, select] = useState("");
    const [error, setError] = useState("");
    const [loading, setLoading] = useState(true);
    useEffect(() => {
        let active = true;
        api.list<Target>(base)
            .then((rows) => {
                if (!active) return;
                const eligible = rows.filter(
                    (r) =>
                        r.grants.includes("git_repository_index") &&
                        r.options.some((o) =>
                            ["source", "configuration"].includes(o),
                        ),
                );
                setTargets(eligible);
                select(eligible[0]?.repository_id ?? "");
            })
            .catch((e) => {
                if (active) setError(errorText(e));
            })
            .finally(() => {
                if (active) setLoading(false);
            });
        return () => {
            active = false;
        };
    }, [api, base]);
    const repo = targets.find((t) => t.repository_id === selected);
    return (
        <section className="skill-record">
            <h3>Repository source index</h3>
            {error ? (
                <p role="alert">{error}</p>
            ) : loading ? (
                <p>Loading repositories…</p>
            ) : !repo ? (
                <p>
                    Save a repository policy with source or configuration access
                    and the git_repository_index skill.
                </p>
            ) : (
                <>
                    <label>
                        Repository
                        <select
                            value={selected}
                            onChange={(e) => select(e.target.value)}
                        >
                            {targets.map((t) => (
                                <option
                                    key={t.repository_id}
                                    value={t.repository_id}
                                >
                                    {t.name}
                                </option>
                            ))}
                        </select>
                    </label>
                    <Snapshot
                        key={selected}
                        api={api}
                        repo={repo}
                        path={base + "/" + selected + "/index"}
                        admin={admin}
                    />
                </>
            )}
        </section>
    );
}

function Snapshot({
    api,
    path,
    repo,
    admin,
}: {
    api: Api;
    path: string;
    repo: Target;
    admin: boolean;
}) {
    const [ref, setRef] = useState(repo.branch);
    const [jobs, setJobs] = useState<Job[]>();
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [note, setNote] = useState("");
    const [tick, refresh] = useState(0);
    useEffect(() => {
        let active = true;
        let timer: number;
        async function poll() {
            try {
                const data = await api.request<{ jobs: Job[] }>(path);
                if (!active) return;
                setJobs(data.jobs);
                if (busy || data.jobs.some((j) => j.state === "running"))
                    timer = window.setTimeout(poll, 3000);
            } catch (e) {
                if (active) {
                    setJobs(undefined);
                    setError(errorText(e));
                }
            }
        }
        void poll();
        return () => {
            active = false;
            clearTimeout(timer);
        };
    }, [api, path, busy, tick]);
    async function start() {
        setBusy(true);
        setError("");
        setNote("");
        try {
            const result = await api.request<{ reused: boolean }>(
                path,
                "POST",
                { ref },
            );
            setNote(
                result.reused
                    ? "Snapshot unchanged. No new embedding tokens."
                    : "Snapshot published.",
            );
        } catch (e) {
            setError(errorText(e));
        } finally {
            setBusy(false);
            refresh((t) => t + 1);
        }
    }
    const visible = jobs?.filter((j) => j.ref === ref);
    return (
        <>
            <p>
                Python, TypeScript, TSX and C# syntax only. Configuration and
                malformed code use text chunks. Generated, vendor and sensitive
                files are excluded.
            </p>
            <div className="agent-bar">
                <label>
                    Index ref
                    <select
                        disabled={busy}
                        value={ref}
                        onChange={(e) => {
                            setRef(e.target.value);
                            setNote("");
                            setError("");
                        }}
                    >
                        {repo.refs.map((r) => (
                            <option key={r}>{r}</option>
                        ))}
                    </select>
                </label>
                {admin && (
                    <button disabled={busy} onClick={start}>
                        {busy ? "Indexing…" : "Index snapshot"}
                    </button>
                )}
                <button
                    onClick={() => {
                        setError("");
                        refresh((t) => t + 1);
                    }}
                >
                    Refresh status
                </button>
            </div>
            {error && <p role="alert">{error}</p>}
            {note && <p role="status">{note}</p>}
            {admin && repo.grants.includes("git_repository_sync") && (
                <Sync
                    key={ref}
                    api={api}
                    path={path.replace(/\/index$/, "/sync")}
                    branch={ref}
                    tick={tick}
                    refresh={() => refresh((t) => t + 1)}
                    indexing={busy}
                />
            )}
            {visible?.length === 0 && <p>No index for this ref yet.</p>}
            {visible?.map((j) => (
                <article key={j.job_id}>
                    <strong>
                        {j.state} · {j.ref} · <code>{j.sha}</code>
                    </strong>
                    <p>
                        {j.finished_at ?? j.started_at} · {j.counts.files ?? 0}{" "}
                        files · {j.counts.symbols ?? 0} symbols ·{" "}
                        {j.counts.verified ?? 0}/{j.counts.chunks ?? 0} chunks
                        verified · {j.tokens ?? "—"} embedding tokens
                    </p>
                    {j.error && <p role="alert">{j.error}</p>}
                    <details>
                        <summary>Counts, exclusions and versions</summary>
                        <p>
                            {Object.entries(j.counts)
                                .map(([k, v]) => v + " " + k)
                                .join(" · ")}
                        </p>
                        <p>
                            Parser <code>{j.parser}</code>
                            <br />
                            Embedding <code>{j.embedding}</code>
                        </p>
                    </details>
                </article>
            ))}
        </>
    );
}

type Freshness = {
    freshness: string;
    can_schedule: boolean;
    target: string | null;
    published: { sha: string } | null;
    schedule: { minutes: number; next_run: string; failures: number } | null;
    last_success: string | null;
    last: {
        started_at: string;
        state: string;
        sync_id: string;
        trigger_kind: string;
        attempt: number;
        error: string | null;
        expired: boolean;
        cancel_requested: boolean;
        cursor_chunks: number;
    } | null;
};
function Sync({
    api,
    path,
    branch,
    tick,
    refresh,
    indexing,
}: {
    api: Api;
    path: string;
    branch: string;
    tick: number;
    refresh: () => void;
    indexing: boolean;
}) {
    const [data, setData] = useState<Freshness>();
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const [minutes, setMinutes] = useState(60);
    const last = data?.last;
    const running = last?.state === "running" && !last.expired;
    useEffect(() => {
        let active = true;
        let timer: number;
        async function load() {
            try {
                const row = await api.request<Freshness>(path, "POST", {
                    ref: branch,
                    action: "status",
                });
                if (!active) return;
                setData(row);
                if (
                    busy ||
                    (row.last?.state === "running" && !row.last.expired)
                )
                    timer = window.setTimeout(load, 3000);
            } catch (e) {
                if (active) {
                    setData(undefined);
                    setError(errorText(e));
                }
            }
        }
        void load();
        return () => {
            active = false;
            clearTimeout(timer);
        };
    }, [api, path, branch, tick, busy]);
    async function act(action: string) {
        setError("");
        if (action !== "cancel") setBusy(true);
        try {
            await api.request(path, "POST", {
                ref: branch,
                action,
                minutes,
                sync_id: action === "cancel" ? last?.sync_id : undefined,
            });
        } catch (e) {
            setError(errorText(e));
        } finally {
            if (action !== "cancel") setBusy(false);
            refresh();
        }
    }
    return (
        <article>
            <strong>
                Source synchronization · {data?.freshness ?? "Checking…"}
            </strong>
            {error && <p role="alert">{error}</p>}
            {data && (
                <>
                    <p>
                        Last attempt ·{" "}
                        {last
                            ? `${last.started_at} · ${last.trigger_kind} · ${last.expired ? "interrupted" : last.state} · attempt ${last.attempt} · ${last.cursor_chunks} verified chunks`
                            : "Never"}
                    </p>
                    <p>
                        Live head · <code>{data.target ?? "Unavailable"}</code>
                        <br />
                        Published · <code>{data.published?.sha ?? "None"}</code>
                    </p>
                    <p>Last successful sync · {data.last_success ?? "Never"}</p>
                    {last?.error && <p role="alert">{last.error}</p>}
                    <p>
                        {data.schedule
                            ? `Every ${data.schedule.minutes} minutes · Next due ${data.schedule.next_run} · ${data.schedule.failures} consecutive failures`
                            : "Automatic sync off"}
                        . Scheduled runs require the Git sync worker.
                    </p>
                    {!data.can_schedule && !data.schedule && (
                        <p>Scheduling requires permission for your account.</p>
                    )}
                    <div className="agent-bar">
                        <button
                            disabled={indexing || busy || running}
                            onClick={() => void act("run")}
                        >
                            Sync now
                        </button>
                        {running && (
                            <button
                                disabled={last?.cancel_requested}
                                onClick={() => void act("cancel")}
                            >
                                Cancel sync
                            </button>
                        )}
                        {data.can_schedule && !data.schedule && (
                            <label>
                                Sync interval
                                <select
                                    value={minutes}
                                    onChange={(e) =>
                                        setMinutes(Number(e.target.value))
                                    }
                                >
                                    {[15, 60, 360, 1440].map((m) => (
                                        <option key={m} value={m}>
                                            {m} minutes
                                        </option>
                                    ))}
                                </select>
                            </label>
                        )}
                        <button
                            disabled={
                                busy || (!data.can_schedule && !data.schedule)
                            }
                            onClick={() =>
                                void act(data.schedule ? "disable" : "schedule")
                            }
                        >
                            {data.schedule
                                ? "Disable automatic sync"
                                : "Enable automatic sync"}
                        </button>
                    </div>
                </>
            )}
        </article>
    );
}
