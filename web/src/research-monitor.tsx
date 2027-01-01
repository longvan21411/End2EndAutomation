import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { errorText, type Api } from "./api";

type Health = {
    collections: Record<
        "active" | "archived" | "without_ready" | "stale_pins",
        number
    >;
    indexing: Record<
        "ready" | "indexing" | "failed" | "chunks" | "tokens" | "unmetered",
        number
    >;
    sync: Record<
        "imports" | "automatic" | "due" | "retry" | "changed" | "duplicate",
        number
    > & {
        last_check: string | null;
        next_check: string | null;
    };
};

export function ResearchMonitor({ api }: { api: Api }) {
    const [refresh, reload] = useState(0);
    const [data, setData] = useState<Health>();
    const [error, fail] = useState("");
    useEffect(() => {
        const controller = new AbortController();
        const scoped = api.scoped(controller.signal, () => setData(undefined));
        setData(undefined);
        fail("");
        scoped
            .request<Health>("/research/monitoring")
            .then((result) => {
                if (!controller.signal.aborted) setData(result);
            })
            .catch((e) => {
                if (!controller.signal.aborted) fail(errorText(e));
            });
        return () => controller.abort();
    }, [api, refresh]);

    const busy = !data && !error;
    return (
        <section aria-label="Research monitoring" aria-busy={busy}>
            <div className="agent-bar">
                <h3>Your research activity</h3>
                <button disabled={busy} onClick={() => reload((n) => n + 1)}>
                    <RefreshCw size={15} /> Refresh monitoring
                </button>
            </div>
            {busy && <p role="status">Loading research activity...</p>}
            {error && <p role="alert">{error}</p>}
            {data && (
                <>
                    <h4>Collections</h4>
                    <div className="agent-overview">
                        <div>
                            <b>{data.collections.active}</b> Active
                        </div>
                        <div>
                            <b>{data.collections.archived}</b> Archived
                        </div>
                        <div>
                            <b>{data.collections.without_ready}</b> Active
                            without ready documents
                        </div>
                        <div>
                            <b>{data.collections.stale_pins}</b> Outdated or
                            unready pins
                        </div>
                    </div>
                    <h4>Personal document index</h4>
                    <p>
                        {data.indexing.ready} ready · {data.indexing.indexing}{" "}
                        indexing · {data.indexing.failed} failed
                    </p>
                    <p>
                        {data.indexing.chunks.toLocaleString()} chunks ·{" "}
                        {data.indexing.tokens.toLocaleString()} recorded
                        embedding tokens in ready documents
                        {data.indexing.unmetered > 0 &&
                            ` · Usage missing for ${data.indexing.unmetered} documents`}
                    </p>
                    <h4>Import synchronization</h4>
                    {!data.sync.imports ? (
                        <p>No scheduled imports.</p>
                    ) : (
                        <>
                            <p>
                                {data.sync.imports} imports ·{" "}
                                {data.sync.automatic} with automatic updates
                            </p>
                            <p>
                                {data.sync.due} due now · {data.sync.retry}{" "}
                                retrying · {data.sync.changed} changed ·{" "}
                                {data.sync.duplicate} duplicates
                            </p>
                            <small>
                                Last check{" "}
                                {data.sync.last_check
                                    ? new Date(
                                          data.sync.last_check,
                                      ).toLocaleString()
                                    : "pending"}{" "}
                                · Next check{" "}
                                {data.sync.next_check &&
                                    new Date(
                                        data.sync.next_check,
                                    ).toLocaleString()}
                            </small>
                        </>
                    )}
                </>
            )}
        </section>
    );
}
