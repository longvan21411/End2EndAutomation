import { useSystemRoles } from "./registry";
import { useEffect, useState } from "react";
import { type Api, errorText } from "./api";

type RecordRow = {
    project: string;
    name: string;
    provider: string;
    branch: string;
    freshness?: string;
    sync?: { state: string; error: string | null; expired: boolean };
    last_success?: string;
    schedule?: { minutes: number; failures: number; next_run: string };
    jobs?: {
        job_id: string;
        ref: string;
        state: string;
        sha: string;
        tokens: number | null;
        counts: { files: number; chunks: number; verified: number };
        error?: string;
    }[];
    vectors?: {
        path: string;
        vector_id: string;
        revision_key: string | null;
        ordinal: number;
        line_start: number;
        line_end: number;
    }[];
    sample_job?: string;
    warning?: string;
};
type Snapshot = {
    items: RecordRow[];
    more: boolean;
    connected: number;
    files?: number;
    chunks?: number;
    executions: number;
    attempts: number;
    playground: number;
    provider_calls: number;
    success_rate?: number;
    mean_ms?: number;
    tokens?: number;
    indexing_tokens?: number;
    last_sync?: string;
    accuracy?: number;
    failed: number;
};

function stat(value: number | string | null | undefined, suffix = "") {
    return value == null ? "No data" : value + suffix;
}

export function GitMonitor(props: Parameters<typeof GitPanel>[0]) {
    const { agents } = useSystemRoles();
    return agents.some(([id]) => id === "git") ? <GitPanel {...props} /> : null;
}

function GitPanel({
    api,
    view,
    project = "",
    refresh = 0,
}: {
    api: Api;
    view: "overview" | "status" | "explorer" | "documents";
    project?: string;
    refresh?: number;
}) {
    const [data, setData] = useState<Snapshot>();
    const [error, setError] = useState("");
    const [offset, page] = useState(0);
    const [tick, reload] = useState(0);
    useEffect(() => {
        let live = true;
        setData(undefined);
        setError("");
        api.request<Snapshot>("/git/monitor", "POST", { view, project, offset })
            .then((result) => {
                if (live) setData(result);
            })
            .catch((e) => {
                if (live) setError(errorText(e));
            });
        return () => {
            live = false;
        };
    }, [api, view, project, refresh, tick, offset]);
    if (view !== "overview" && data && !data.items.length && !offset)
        return null;
    const title = {
        overview: "Git performance",
        documents: "Git source indexes",
        status: "Git providers and sync",
        explorer: "Git index rows and vector metadata",
    }[view];
    return (
        <section className="box git-monitor">
            <div className="split">
                <strong>{title}</strong>
                <button
                    className="outline"
                    aria-label={"Refresh " + title}
                    onClick={() => reload((t) => t + 1)}
                >
                    Refresh Git
                </button>
            </div>
            {error ? (
                <p role="alert">{error}</p>
            ) : !data ? (
                <small>Checking access…</small>
            ) : view === "overview" ? (
                <>
                    <p>
                        Current inventory · {data.connected} connected
                        repositories · {stat(data.files)} indexed files ·{" "}
                        {stat(data.chunks)} chunks
                    </p>
                    <p>Last successful sync · {data.last_sync ?? "No data"}</p>
                    <p>
                        Latest component accuracy ·{" "}
                        {data.accuracy == null
                            ? "Not evaluated"
                            : stat(data.accuracy, "%")}
                    </p>
                    <h4>Your last 30 days</h4>
                    <p>
                        {data.executions} terminal chat runs · {data.failed}{" "}
                        failed or incomplete · {stat(data.success_rate, "%")}{" "}
                        success · {stat(data.mean_ms, " ms")} mean elapsed
                    </p>
                    <p>
                        {stat(data.attempts)} Git attempts ·{" "}
                        {stat(data.provider_calls)} provider calls ·{" "}
                        {data.playground} separate Playground runs
                    </p>
                    <p>
                        Measured chat tokens · {stat(data.tokens)} · Standalone
                        indexing tokens · {stat(data.indexing_tokens)}
                    </p>
                </>
            ) : (
                <>
                    {data.items.map((r, i) => (
                        <details key={i} open={view === "status"}>
                            <summary>
                                {r.project} · {r.name} · {r.provider} ·{" "}
                                {r.branch} ·{" "}
                                {r.freshness ?? r.jobs?.length + " index jobs"}
                            </summary>
                            {view === "status" && (
                                <p>
                                    Default ref · Last sync{" "}
                                    {r.last_success ?? "No data"} ·{" "}
                                    {r.sync?.expired
                                        ? "interrupted"
                                        : (r.sync?.state ?? "No attempts")}{" "}
                                    {r.sync?.error}{" "}
                                    {r.schedule &&
                                        " · Next due " +
                                            r.schedule.next_run +
                                            " · Failures " +
                                            r.schedule.failures}
                                </p>
                            )}
                            {r.jobs?.map((j) => (
                                <p key={j.job_id}>
                                    {j.ref} · {j.state} · {stat(j.counts.files)}{" "}
                                    files · {stat(j.counts.verified)}/
                                    {stat(j.counts.chunks)} verified chunks ·{" "}
                                    {stat(j.tokens)} embedding tokens
                                    <br />
                                    <code>{j.sha}</code>
                                    {j.error}
                                    {view === "explorer" && (
                                        <>
                                            <br />
                                            ai_git_index_jobs ·{" "}
                                            <code>{j.job_id}</code>
                                        </>
                                    )}
                                </p>
                            ))}
                            {r.warning && <p>{r.warning}</p>}
                            {r.vectors && (
                                <>
                                    <strong>
                                        ai_git_chunks ↔ bmf_git_source_code
                                    </strong>
                                    <p>Up to 20 chunks · job {r.sample_job}</p>
                                    {r.vectors.map((v) => (
                                        <p key={v.vector_id}>
                                            {v.path} · lines {v.line_start}–
                                            {v.line_end} · ordinal {v.ordinal}
                                            <br />
                                            <code>{v.vector_id}</code>
                                            <br />
                                            revision_key ·{" "}
                                            {v.revision_key ?? "Missing vector"}
                                        </p>
                                    ))}
                                </>
                            )}
                        </details>
                    ))}
                    {offset > 0 && (
                        <button onClick={() => page(offset - 4)}>
                            Previous Git repositories
                        </button>
                    )}
                    {data.more && (
                        <button onClick={() => page(offset + 4)}>
                            Next Git repositories
                        </button>
                    )}
                </>
            )}
        </section>
    );
}
