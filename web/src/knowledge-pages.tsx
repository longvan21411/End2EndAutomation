import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, RefreshCw, RotateCcw } from "lucide-react";
import type { Api, WebsiteCapabilities } from "./api";
import type { ImportJob } from "./url-sources";

type Page = {
    url: string;
    title?: string;
    outcome: string;
    indexing?: string;
    observation?: string;
    saved: boolean;
    searchable: boolean;
    preview?: string;
    checked_at?: string;
    revision?: number;
    chunk_count?: number;
};
const size = 10;
const filters: Record<string, (p: Page) => boolean> = {
    "All pages": () => true,
    Searchable: (p) => p.searchable,
    "Not saved": (p) => !p.saved,
    Eligible: (p) => p.outcome === "eligible",
    "Budget reached": (p) => p.outcome === "budget" || p.indexing === "budget",
    Failed: (p) =>
        [p.outcome, p.indexing].some(
            (s) =>
                s &&
                ![
                    "eligible",
                    "redirect",
                    "pending",
                    "budget",
                    "excluded",
                    "imported",
                    "unchanged",
                    "retained",
                    "removed",
                ].includes(s),
        ),
};
const label = (value: string) =>
    value === "budget" ? "Budget reached" : value.replaceAll("_", " ");

export function KnowledgePages({
    api,
    source,
    watch,
    monitor,
}: {
    api: Api;
    source: string;
    watch?: string;
    monitor: (id: string) => void;
}) {
    const [result, setResult] = useState<{
        run?: ImportJob;
        pages: Page[];
        saved?: WebsiteCapabilities["saved"];
    }>();
    const [query, search] = useState("");
    const [filter, select] = useState("All pages");
    const [offset, move] = useState(0);
    const [version, reload] = useState(0);
    const [error, fail] = useState("");
    const [busy, setBusy] = useState(false);
    useEffect(() => {
        let alive = true;
        setResult(undefined);
        fail("");
        move(0);
        async function load() {
            const [jobs, caps] = await Promise.all([
                api.list<ImportJob>(source + "/jobs"),
                api.request<WebsiteCapabilities>(source + "/website"),
            ]);
            const run = jobs.find((j) => j.website && !j.inventory_id);
            const pages = run
                ? await api.list<Page>(
                      "/website-crawl/jobs/" + run.job_id + "/knowledge-pages",
                  )
                : [];
            if (alive) setResult({ run, pages, saved: caps.saved });
        }
        load().catch(() => {
            if (alive)
                fail("Page report unavailable. Check access and reload.");
        });
        return () => {
            alive = false;
        };
    }, [api, source, version, watch]);
    async function retry() {
        if (!result?.saved || busy || watch) return;
        setBusy(true);
        try {
            const job = await api.request<{ job_id: string }>(
                source + "/discover",
                "POST",
                result.saved,
                crypto.randomUUID(),
            );
            monitor(job.job_id);
        } catch {
            fail(
                "Could not restart discovery. Check the scope in Website Crawl.",
            );
        } finally {
            setBusy(false);
        }
    }
    const pages = result?.pages ?? [];
    const matches = pages.filter(
        (p) =>
            filters[filter](p) &&
            [p.title, p.url]
                .join(" ")
                .toLowerCase()
                .includes(query.trim().toLowerCase()),
    );
    return (
        <section className="kb-pages" aria-label="Page report">
            <div className="agent-actions">
                <button onClick={() => reload((v) => v + 1)}>
                    <RefreshCw size={16} aria-hidden />
                    Reload report
                </button>
                {result?.saved && (
                    <button
                        disabled={busy || !!watch}
                        onClick={() => void retry()}
                        title={result.saved.directory}
                    >
                        <RotateCcw size={16} aria-hidden />
                        Retry discovery
                    </button>
                )}
            </div>
            {error && <p role="alert">{error}</p>}
            {!result && !error && <p role="status">Checking saved pages...</p>}
            {result && !result.run && <p>No website discovery yet.</p>}
            {result?.run && (
                <>
                    <p>
                        Latest discovery · {result.run.stage} ·{" "}
                        {new Date(result.run.updated_at).toLocaleString()}
                    </p>
                    <p role="status">
                        {pages.length} discovered ·{" "}
                        {pages.filter((p) => p.saved).length} saved ·{" "}
                        {pages.filter(filters.Searchable).length} searchable ·{" "}
                        {pages.filter(filters.Failed).length} failed ·{" "}
                        {pages.filter(filters["Budget reached"]).length} over
                        budget
                    </p>
                    <div className="kb-page-tools">
                        <label>
                            Search titles and URLs
                            <input
                                type="search"
                                value={query}
                                onChange={(e) => {
                                    search(e.target.value);
                                    move(0);
                                }}
                            />
                        </label>
                        <label>
                            Page status
                            <select
                                value={filter}
                                onChange={(e) => {
                                    select(e.target.value);
                                    move(0);
                                }}
                            >
                                {Object.keys(filters).map((k) => (
                                    <option key={k}>{k}</option>
                                ))}
                            </select>
                        </label>
                    </div>
                    {!matches.length && <p>No matching pages.</p>}
                    <ul>
                        {matches.slice(offset, offset + size).map((p) => (
                            <li key={p.url}>
                                <div>
                                    <strong>{p.title || p.url}</strong>
                                    {p.title && <small>{p.url}</small>}
                                    {p.preview && (
                                        <details>
                                            <summary>Saved preview</summary>
                                            <p>{p.preview}</p>
                                        </details>
                                    )}
                                </div>
                                <div>
                                    Discovery · {label(p.outcome)}
                                    {p.observation && " · " + p.observation}
                                    {p.indexing && (
                                        <small>
                                            Indexing · {label(p.indexing)}
                                        </small>
                                    )}
                                </div>
                                <div>
                                    <strong>
                                        {p.searchable
                                            ? "Searchable"
                                            : p.saved
                                              ? "Saved, unavailable"
                                              : "Not saved"}
                                    </strong>
                                    {p.saved && (
                                        <small>
                                            Revision {p.revision} ·{" "}
                                            {p.chunk_count} chunks
                                        </small>
                                    )}
                                    {p.checked_at && (
                                        <small>
                                            Last checked ·{" "}
                                            {new Date(
                                                p.checked_at,
                                            ).toLocaleString()}
                                        </small>
                                    )}
                                </div>
                            </li>
                        ))}
                    </ul>
                    {matches.length > size && (
                        <div className="agent-actions">
                            <button
                                aria-label="Previous pages"
                                disabled={!offset}
                                onClick={() => move(offset - size)}
                            >
                                <ChevronLeft size={16} />
                            </button>
                            {offset + 1}–
                            {Math.min(offset + size, matches.length)} of{" "}
                            {matches.length}
                            <button
                                aria-label="Next pages"
                                disabled={offset + size >= matches.length}
                                onClick={() => move(offset + size)}
                            >
                                <ChevronRight size={16} />
                            </button>
                        </div>
                    )}
                </>
            )}
        </section>
    );
}
