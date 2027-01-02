import { UrlPolicy } from "./url-policy";
import { useEffect, useRef, useState } from "react";
import { WebsiteWorkspace } from "./website-workspace";
import type { Api, WebsiteCapabilities, WebsiteJob } from "./api";
import {
    CalendarClock,
    Library,
    Network,
    Save,
    FileSearch,
    History,
    RefreshCw,
    ArrowRight,
} from "lucide-react";
import { ResearchCollections } from "./research-collections";

type Crawl = { mode: "crawl"; max_depth: number; max_pages: number };
export type ImportJob = Partial<WebsiteJob> & {
    crawl?: Crawl;
    pages?: { url: string; outcome: string; depth: number }[];
    reads: number;
    charged_bytes: number;
    exclusions: Record<string, number>;
    job_id: string;
    source_id: string;
    state: string;
    stage: string;
    attempts: number;
    error_code?: string;
    revision?: number;
    chunk_count?: number;
    created_at: string;
    updated_at: string;
    events?: { stage: string; attempt: number }[];
};
type Provider = "url" | "confluence" | "sharepoint";
type Schedule = {
    revision: number;
    enabled: boolean;
    interval_minutes: number | null;
    intervals: number[];
    auto_update: boolean;
    pages: {
        url: string;
        last_attempt: string | null;
        last_success: string | null;
        next_check: string | null;
        outcome: string;
        repin: boolean;
    }[];
};
export type Source = {
    website_enabled?: boolean;
    provider: Provider;
    active_job?: string;
    document?: { status: string; revision: number; chunk_count: number };
    allowed: boolean;
    id: string;
    name: string;
    url: string;
    revision: number;
};
type Preview = {
    crawl?: Crawl;
    preview_id: string;
    action: string;
    expires_at: string;
    chunk_count: number;
    excerpt: string;
    source: string;
};
type Revision = {
    event_id: string;
    revision: number | null;
    outcome: string;
    retrieved_at: string;
    retired_at: string | null;
    parser_version: string | null;
};
const root = "/kb-url/sources";

const sourceTools = [
    {
        id: "preview",
        label: "Preview & import",
        icon: FileSearch,
        eligible: (r: Source) => r.allowed,
        empty: "No approved sources.",
    },
    {
        id: "crawl",
        label: "Website crawl",
        icon: Network,
        eligible: (r: Source) => r.allowed && r.provider === "url",
        empty: "No approved public HTTPS sources.",
    },
    {
        id: "refresh",
        label: "Manual refresh",
        icon: RefreshCw,
        eligible: (r: Source) => r.allowed,
        empty: "No approved sources.",
    },
    {
        id: "history",
        label: "Import history",
        icon: History,
        eligible: () => true,
        empty: "No sources with history available.",
    },
    {
        id: "schedule",
        label: "Refresh schedule",
        icon: CalendarClock,
        eligible: (r: Source) => !!r.document,
        empty: "No imported sources.",
    },
    {
        id: "library",
        label: "Collections",
        icon: Library,
        eligible: (r: Source) => r.allowed && r.document?.status === "ready",
        empty: "No indexed sources with access.",
    },
] as const;

function SourceTools({
    rows,
    busy,
    editing,
    watching,
}: {
    rows: Source[];
    busy: boolean;
    editing: boolean;
    watching: boolean;
}) {
    const [selected, setSelected] = useState<(typeof sourceTools)[number]>();
    const matches = selected && rows.filter(selected.eligible);
    return (
        <section aria-label="Source tools">
            <h3>Source tools</h3>
            <div className="kb-tools">
                {sourceTools.map((tool) => (
                    <button
                        key={tool.id}
                        type="button"
                        aria-expanded={selected === tool}
                        aria-controls="kb-tool-sources"
                        onClick={() =>
                            setSelected(selected === tool ? undefined : tool)
                        }
                    >
                        <tool.icon size={17} aria-hidden />
                        {tool.label}
                        <span>{rows.filter(tool.eligible).length}</span>
                    </button>
                ))}
            </div>
            <div id="kb-tool-sources" hidden={!selected}>
                {selected &&
                    matches &&
                    (matches.length ? (
                        matches.map((row) => (
                            <button
                                key={row.id}
                                type="button"
                                disabled={
                                    busy ||
                                    (selected.id !== "history" &&
                                        (watching ||
                                            (editing &&
                                                selected.id !== "library")))
                                }
                                onClick={() => {
                                    const control = document.getElementById(
                                        "kb-" + selected.id + "-" + row.id,
                                    );
                                    if (control instanceof HTMLDetailsElement) {
                                        control.open = true;
                                        control
                                            .querySelector("select")
                                            ?.focus();
                                    } else control?.focus();
                                }}
                            >
                                {row.name} <ArrowRight size={15} aria-hidden />
                            </button>
                        ))
                    ) : (
                        <p>{busy ? "Loading…" : selected.empty}</p>
                    ))}
            </div>
        </section>
    );
}

function CrawlScope({ url, crawl }: { url: string; crawl: Crawl }) {
    return (
        <p style={{ overflowWrap: "anywhere" }}>
            Directory {url.slice(0, url.lastIndexOf("/") + 1)} · depth{" "}
            {crawl.max_depth} · up to {crawl.max_pages} reads including root and
            retries · {crawl.max_pages * 2} MiB total · one read per second ·
            120 seconds maximum for downloads
        </p>
    );
}

function CrawlOptions({
    row,
    disabled,
    onPreview,
}: {
    row: Source;
    disabled: boolean;
    onPreview: (crawl: Crawl) => void;
}) {
    const [depth, setDepth] = useState(1);
    const [pages, setPages] = useState(4);
    const crawl: Crawl = { mode: "crawl", max_depth: depth, max_pages: pages };
    return (
        <details id={"kb-crawl-" + row.id}>
            <summary>Crawl website</summary>
            <CrawlScope url={row.url} crawl={crawl} />
            <div className="agent-actions">
                <label>
                    Maximum depth{" "}
                    <select
                        disabled={disabled}
                        value={depth}
                        onChange={(e) => setDepth(Number(e.target.value))}
                    >
                        {[0, 1, 2].map((n) => (
                            <option key={n}>{n}</option>
                        ))}
                    </select>
                </label>
                <label>
                    Page limit{" "}
                    <select
                        disabled={disabled}
                        value={pages}
                        onChange={(e) => setPages(Number(e.target.value))}
                    >
                        {Array.from({ length: 10 }, (_, i) => (
                            <option key={i}>{i + 1}</option>
                        ))}
                    </select>
                </label>
                <button disabled={disabled} onClick={() => onPreview(crawl)}>
                    <Network size={16} aria-hidden /> Preview crawl
                </button>
            </div>
        </details>
    );
}

export function UrlSources({
    api,
    onSaved,
}: {
    api: Api;
    onSaved: () => Promise<void>;
}) {
    const [view, setView] = useState("Sources");
    const [websiteSource, setWebsiteSource] = useState("");
    const [library, setLibrary] = useState<string>();
    const [schedule, setSchedule] = useState<{ row: Source; data: Schedule }>();
    async function editSchedule(row: Source, change?: Schedule) {
        setBusy(true);
        setError("");
        setMessage("");
        try {
            const path = root + "/" + row.id + "/schedule";
            const data = change
                ? await api.request<Schedule>(path, "PUT", {
                      expected_revision: change.revision,
                      enabled: change.enabled,
                      auto_update: change.enabled && change.auto_update,
                      interval_minutes:
                          change.interval_minutes ?? change.intervals[0] ?? 60,
                  })
                : await api.request<Schedule>(path);
            setSchedule({ row, data });
            if (change) {
                setRows((items) =>
                    items.map((item) =>
                        item.id === row.id
                            ? { ...item, revision: data.revision }
                            : item,
                    ),
                );
                setPreview(undefined);
                setMessage(
                    data.enabled
                        ? "Schedule saved."
                        : "Scheduled checks disabled.",
                );
            }
        } catch {
            setError("Schedule unavailable. Reload sources and check access.");
        } finally {
            setBusy(false);
        }
    }
    const [watch, setWatch] = useState<string>();
    const [job, setJob] = useState<ImportJob>();
    const [history, setHistory] = useState<{
        name: string;
        jobs: ImportJob[];
        pages: { page_id: string; url: string; revisions: Revision[] }[];
    }>();
    const [preview, setPreview] = useState<{ row: Source; data: Preview }>();
    const [rows, setRows] = useState<Source[]>([]);
    const [editing, setEditing] = useState<Source>();
    const [name, setName] = useState("");
    const [url, setUrl] = useState("");
    const [provider, setProvider] = useState<Provider>("url");
    const [targets, setTargets] = useState<{
        url_policy?: boolean;
        policy_admin?: boolean;
        confluence?: string;
        sharepoint?: string;
    }>({});
    const [busy, setBusy] = useState(true);
    const [message, setMessage] = useState("");
    const [error, setError] = useState("");
    const [reload, setReload] = useState(0);
    const field = useRef<HTMLInputElement>(null);
    const reloadButton = useRef<HTMLButtonElement>(null);

    useEffect(() => {
        let current = true;
        api.request<{ confluence?: string; sharepoint?: string }>(
            "/research/targets",
        )
            .then((data) => {
                if (current) setTargets(data);
            })
            .catch(() => {
                if (current) setTargets({});
            });
        api.list<Source>(root)
            .then((items) => {
                if (current) {
                    setRows(items);
                    const active = items.find((item) => item.active_job);
                    if (active) setWatch(active.active_job);
                }
            })
            .catch(() => {
                if (current)
                    setError("Could not load URL sources. Reload to retry.");
            })
            .finally(() => {
                if (current) setBusy(false);
            });
        return () => {
            current = false;
        };
    }, [api, reload]);

    useEffect(() => {
        if (!watch) return;
        let current = true,
            delay = 500;
        let timer: ReturnType<typeof setTimeout>;
        let snapshot = 0;
        async function poll() {
            try {
                const next = await api.request<ImportJob>(
                    "/kb-url/jobs/" + watch,
                );
                if (!current) return;
                if ((next.snapshot ?? 0) < snapshot) {
                    timer = setTimeout(poll, delay);
                    return;
                }
                snapshot = next.snapshot ?? 0;
                setJob((old) =>
                    old?.job_id === next.job_id &&
                    (old?.snapshot ?? 0) > (next.snapshot ?? 0)
                        ? old
                        : next,
                );
                if (["queued", "running"].includes(next.state)) {
                    timer = setTimeout(poll, delay);
                    delay = Math.min(delay * 2, 4000);
                } else {
                    setWatch(undefined);
                    setReload((n) => n + 1);
                }
            } catch {
                if (current) {
                    setError(
                        "Unable to check import progress. Reload sources to reconnect.",
                    );
                    setWatch(undefined);
                }
            }
        }
        void poll();
        return () => {
            current = false;
            clearTimeout(timer);
        };
    }, [api, watch]);

    async function cancel() {
        if (!watch) return;
        try {
            const next = await api.request<ImportJob>(
                "/kb-url/jobs/" + watch + "/cancel",
                "POST",
            );
            setWatch(undefined);
            setJob(next);
            setReload((n) => n + 1);
        } catch {
            setError("Could not cancel. Reload to check the job.");
        }
    }
    async function showHistory(row: Source) {
        setBusy(true);
        try {
            const jobs = await api.list<ImportJob>(
                root + "/" + row.id + "/jobs",
            );
            const path = root + "/" + row.id + "/pages";
            const pages = row.allowed
                ? await api.list<{ page_id: string; url: string }>(path)
                : [];
            const entries = await Promise.all(
                pages.map(async (page) => ({
                    ...page,
                    revisions: await api.list<Revision>(
                        path + "/" + page.page_id + "/revisions",
                    ),
                })),
            );
            setHistory({ jobs, name: row.name, pages: entries });
        } catch {
            setError("Could not load import history.");
        } finally {
            setBusy(false);
        }
    }
    const target = rows.find((item) => item.id === job?.source_id);

    async function acquire(
        row: Source,
        operation: "preview" | "refresh" | "import",
        crawl?: Crawl,
    ) {
        if (busy) return;
        setBusy(true);
        setHistory(undefined);
        setJob(undefined);
        setError("");
        setMessage("");
        const path = root + "/" + row.id + "/" + operation;
        const body = {
            expected_revision: row.revision,
            crawl: operation === "import" ? preview?.data.crawl : crawl,
        };
        setPreview(undefined);
        try {
            if (operation === "refresh" && !crawl && row.website_enabled) {
                const source = root + "/" + row.id;
                const { saved } = await api.request<WebsiteCapabilities>(
                    source + "/website",
                );
                if (saved) {
                    if (saved.expected_revision !== row.revision)
                        throw new Error("Source changed. Reload sources.");
                    const receipt = await api.request<{ job_id: string }>(
                        source + "/discover",
                        "POST",
                        saved,
                        crypto.randomUUID(),
                    );
                    setWebsiteSource(row.id);
                    setWatch(receipt.job_id);
                    setView("Website Crawl");
                    return;
                }
            }
            if (operation === "import" && preview) {
                const receipt = await api.request<{ job_id: string }>(
                    path,
                    "POST",
                    { ...body, preview_id: preview.data.preview_id },
                    preview.data.preview_id,
                );
                setJob(undefined);
                setWatch(receipt.job_id);
            } else {
                const data = await api.request<Preview>(path, "POST", body);
                setPreview({ row, data });
            }
        } catch (e) {
            setError(
                (e instanceof Error && "status" in e && e.status === 400
                    ? "No readable text or unsupported format. Check the source file."
                    : e instanceof Error
                      ? e.message
                      : "Source unavailable.") +
                    (row.provider && row.provider !== "url"
                        ? " Ask your administrator to reconnect this account, then refresh."
                        : ""),
            );
        } finally {
            setBusy(false);
        }
    }
    function edit(row?: Source) {
        setSchedule(undefined);
        setPreview(undefined);
        setEditing(row);
        setProvider(row?.provider ?? "url");
        setName(row?.name ?? "");
        setUrl(row?.url ?? "");
        setError("");
        setMessage("");
        field.current?.focus();
    }
    function refresh() {
        edit();
        setBusy(true);
        setRows([]);
        setReload((n) => n + 1);
    }
    async function save(archive?: Source) {
        if (busy) return;
        setSchedule(undefined);
        setPreview(undefined);
        if (
            archive &&
            !window.confirm(
                "Archive " +
                    archive.name +
                    "? Existing documents will be retained.",
            )
        )
            return;
        setBusy(true);
        setError("");
        setMessage("");
        try {
            if (archive) {
                await api.request(
                    root + "/" + archive.id,
                    "DELETE",
                    undefined,
                    { ifMatch: archive.revision },
                );
                setRows((items) =>
                    items.filter((item) => item.id !== archive.id),
                );
                setHistory(undefined);
                setMessage(
                    "Source archived. Managed access withdrawn. Personal copies retained.",
                );
            } else {
                const data = { name: name.trim(), url: url.trim() };
                const saved = editing
                    ? await api.request<Source>(
                          root + "/" + editing.id,
                          "PATCH",
                          { ...data, expected_revision: editing.revision },
                      )
                    : await api.request<Source>(
                          root,
                          "POST",
                          provider === "url" ? data : { ...data, provider },
                      );
                setRows((items) => [
                    saved,
                    ...items.filter((item) => item.id !== saved.id),
                ]);
                setMessage("Source saved. No content was fetched.");
            }
            setEditing(undefined);
            setProvider("url");
            setName("");
            setUrl("");
            field.current?.focus();
        } catch (e) {
            if (
                e instanceof Error &&
                "status" in e &&
                (e.status === 409 || e.status === 404)
            ) {
                setError(
                    "This URL is already saved or the source changed. Reload sources to review the current list.",
                );
                reloadButton.current?.focus();
            } else
                setError(
                    e instanceof Error ? e.message : "Unable to save source.",
                );
        } finally {
            setBusy(false);
        }
    }
    const sources = (
        <div
            hidden={
                view !== "Sources" &&
                (targets.url_policy || rows.some((r) => r.website_enabled))
            }
        >
            <SourceTools
                rows={rows}
                busy={busy}
                editing={!!editing}
                watching={!!watch}
            />
            <h3>Knowledge Sources</h3>
            <p>
                Private sources · Public HTTPS (approved directories only)
                {targets.confluence && " · Confluence"}
                {targets.sharepoint && " · SharePoint"}
            </p>
            <form
                className="research-fields"
                onSubmit={(e) => {
                    e.preventDefault();
                    void save();
                }}
            >
                <label>
                    Source name
                    <input
                        ref={field}
                        required
                        maxLength={120}
                        readOnly={busy}
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                    />
                </label>
                {(targets.confluence ||
                    targets.sharepoint ||
                    provider !== "url") && (
                    <label>
                        Source provider
                        <select
                            value={provider}
                            disabled={busy || !!editing}
                            onChange={(e) => {
                                setProvider(e.target.value as Provider);
                                setUrl("");
                            }}
                        >
                            <option value="url">Public HTTPS</option>
                            {(targets.confluence ||
                                provider === "confluence") && (
                                <option value="confluence">Confluence</option>
                            )}
                            {(targets.sharepoint ||
                                provider === "sharepoint") && (
                                <option value="sharepoint">SharePoint</option>
                            )}
                        </select>
                    </label>
                )}
                <label>
                    {provider === "url"
                        ? "Public HTTPS URL"
                        : provider === "confluence"
                          ? "Confluence page URL"
                          : "SharePoint file URL"}
                    <input
                        type="url"
                        placeholder={
                            provider === "confluence" && targets.confluence
                                ? targets.confluence +
                                  "/pages/viewpage.action?pageId=123"
                                : provider === "sharepoint"
                                  ? targets.sharepoint
                                  : undefined
                        }
                        required
                        maxLength={1024}
                        autoComplete="off"
                        readOnly={busy}
                        value={url}
                        onChange={(e) => setUrl(e.target.value)}
                    />
                </label>
                <div className="agent-actions">
                    <button disabled={busy || !name.trim() || !url.trim()}>
                        {editing ? "Save changes" : "Add source"}
                    </button>
                    {editing && (
                        <button
                            type="button"
                            disabled={busy}
                            onClick={() => edit()}
                        >
                            Cancel edit
                        </button>
                    )}
                    <button
                        type="button"
                        ref={reloadButton}
                        aria-disabled={busy}
                        onClick={() => !busy && refresh()}
                    >
                        Reload sources
                    </button>
                </div>
            </form>
            {error && <p role="alert">{error}</p>}
            {schedule && (
                <section aria-label="Refresh schedule">
                    <h3>Refresh schedule · {schedule.row.name}</h3>
                    <fieldset
                        disabled={busy || !!watch}
                        className="research-fields"
                    >
                        <label>
                            <input
                                type="checkbox"
                                checked={schedule.data.enabled}
                                disabled={
                                    !schedule.data.enabled &&
                                    (!schedule.row.allowed ||
                                        !schedule.data.intervals.length)
                                }
                                onChange={(e) =>
                                    setSchedule({
                                        ...schedule,
                                        data: {
                                            ...schedule.data,
                                            enabled: e.target.checked,
                                        },
                                    })
                                }
                            />{" "}
                            Scheduled checks
                        </label>
                        <label>
                            Refresh interval
                            <select
                                disabled={!schedule.data.enabled}
                                value={
                                    schedule.data.interval_minutes ??
                                    schedule.data.intervals[0]
                                }
                                onChange={(e) =>
                                    setSchedule({
                                        ...schedule,
                                        data: {
                                            ...schedule.data,
                                            interval_minutes: Number(
                                                e.target.value,
                                            ),
                                        },
                                    })
                                }
                            >
                                {schedule.data.intervals.map((n) => (
                                    <option key={n} value={n}>
                                        {n} minutes
                                    </option>
                                ))}
                            </select>
                        </label>
                        <label>
                            <input
                                type="checkbox"
                                disabled={!schedule.data.enabled}
                                checked={
                                    schedule.data.enabled &&
                                    schedule.data.auto_update
                                }
                                onChange={(e) =>
                                    setSchedule({
                                        ...schedule,
                                        data: {
                                            ...schedule.data,
                                            auto_update: e.target.checked,
                                        },
                                    })
                                }
                            />{" "}
                            Automatically replace changed content
                        </label>
                        <button
                            onClick={() =>
                                void editSchedule(schedule.row, schedule.data)
                            }
                        >
                            <Save size={15} /> Save schedule
                        </button>
                        <button onClick={() => setSchedule(undefined)}>
                            Close schedule
                        </button>
                    </fieldset>
                    {schedule.data.pages.map((p) => (
                        <div key={p.url} style={{ overflowWrap: "anywhere" }}>
                            <strong>{p.url}</strong> ·{" "}
                            {p.outcome === "changed"
                                ? "Change pending"
                                : p.outcome}
                            {p.repin && " · Collection repin required"}
                            <p>
                                Last attempt{" "}
                                {p.last_attempt
                                    ? new Date(p.last_attempt).toLocaleString()
                                    : "never"}{" "}
                                · Last success{" "}
                                {p.last_success
                                    ? new Date(p.last_success).toLocaleString()
                                    : "never"}{" "}
                                · Next check{" "}
                                {p.next_check
                                    ? new Date(p.next_check).toLocaleString()
                                    : "paused"}
                            </p>
                        </div>
                    ))}
                </section>
            )}
            <p role="status">{busy ? "Loading…" : message}</p>
            {watch && (
                <div className="agent-actions">
                    <progress aria-label="Import progress" />
                    <span aria-live="polite">
                        {target?.name} · {job?.stage ?? "queued"} · attempt{" "}
                        {job?.attempts ?? 0} of 3
                    </span>
                    <button onClick={() => void cancel()}>Cancel import</button>
                </div>
            )}
            {job?.crawl && job.pages && (
                <section
                    aria-label="Crawl results"
                    style={{ overflowWrap: "anywhere" }}
                >
                    <h3>
                        {job.stage === "partial"
                            ? "Partial crawl"
                            : "Crawl results"}
                    </h3>
                    <p>
                        {job.pages.filter((p) => p.outcome === "ready").length}{" "}
                        pages ready · {job.reads} of {job.crawl.max_pages} reads
                        · {job.charged_bytes} bytes charged
                    </p>
                    {Object.entries(job.exclusions).map(([reason, count]) => (
                        <div key={reason}>
                            {reason.replaceAll("_", " ")} · {count}
                        </div>
                    ))}
                    <ul>
                        {job.pages.map((p) => (
                            <li key={p.url}>
                                {p.url} · depth {p.depth} ·{" "}
                                {p.outcome.replaceAll("_", " ")}
                            </li>
                        ))}
                    </ul>
                </section>
            )}
            {!watch && target && job && !job.website && (
                <div aria-live="polite">
                    {job.state === "succeeded" ? (
                        target.name +
                        " ready · revision " +
                        job.revision +
                        " · " +
                        job.chunk_count +
                        " chunks"
                    ) : (
                        <>
                            <p>
                                Import {job.state} ·{" "}
                                {job.error_code?.replaceAll("_", " ")}. Check
                                access and preview again.
                            </p>
                            <button
                                disabled={busy || !target.allowed}
                                onClick={() =>
                                    void acquire(target, "refresh", job.crawl)
                                }
                            >
                                Retry with fresh preview
                            </button>
                        </>
                    )}
                    <small>{job.events?.map((e) => e.stage).join(" → ")}</small>
                </div>
            )}
            {history && (
                <section aria-label="Import history">
                    <h3>Import history · {history.name}</h3>
                    {history.pages.map((page) => (
                        <div
                            key={page.page_id}
                            style={{ overflowWrap: "anywhere" }}
                        >
                            <strong>{page.url}</strong>
                            <ol>
                                {page.revisions.map((event) => (
                                    <li key={event.event_id}>
                                        {event.outcome === "duplicate"
                                            ? "Duplicate at another source · no revision published"
                                            : event.outcome === "withdrawn"
                                              ? "Access withdrawn"
                                              : "Revision " +
                                                event.revision +
                                                (event.retired_at
                                                    ? " · retired"
                                                    : " · published")}
                                        {" · "}
                                        {new Date(
                                            event.retrieved_at,
                                        ).toLocaleString()}
                                        {event.parser_version &&
                                            " · " + event.parser_version}
                                    </li>
                                ))}
                            </ol>
                        </div>
                    ))}
                    {!!history.pages.length && (
                        <small>Retired revisions retain metadata only.</small>
                    )}
                    {!history.jobs.length && <p>No imports yet.</p>}
                    <div className="research-options">
                        {history.jobs.map((h) => (
                            <div key={h.job_id}>
                                {new Date(h.created_at).toLocaleString()} ·{" "}
                                {h.state} · {h.stage} · attempts {h.attempts}{" "}
                                {h.error_code?.replaceAll("_", " ")}
                            </div>
                        ))}
                    </div>
                    <button onClick={() => setHistory(undefined)}>
                        Close history
                    </button>
                </section>
            )}
            {!rows.length && !busy && !error && <p>No saved sources.</p>}
            <div className="research-options">
                {rows.map((row) => (
                    <div className="agent-actions" key={row.id}>
                        <strong>{row.name}</strong>
                        {row.allowed && row.document && (
                            <span>
                                {row.document.status === "ready"
                                    ? "Indexed revision " +
                                      row.document.revision +
                                      " · " +
                                      row.document.chunk_count +
                                      " chunks"
                                    : "Unavailable. Refresh and confirm to rebuild."}
                            </span>
                        )}
                        <button
                            disabled={
                                busy || !!editing || !row.allowed || !!watch
                            }
                            aria-label={"Preview " + row.name}
                            id={"kb-preview-" + row.id}
                            onClick={() => void acquire(row, "preview")}
                        >
                            Preview
                        </button>
                        {row.allowed && row.provider === "url" && (
                            <CrawlOptions
                                row={row}
                                disabled={busy || !!editing || !!watch}
                                onPreview={(crawl) =>
                                    void acquire(row, "preview", crawl)
                                }
                            />
                        )}
                        <button
                            disabled={
                                busy || !!editing || !row.allowed || !!watch
                            }
                            aria-label={"Refresh " + row.name}
                            id={"kb-refresh-" + row.id}
                            title="Refresh the last website discovery scope or preview this page if no scope is saved"
                            onClick={() => void acquire(row, "refresh")}
                        >
                            Refresh
                        </button>
                        {row.website_enabled && (
                            <button
                                disabled={busy || !!editing || !!watch}
                                aria-label={"Website crawl for " + row.name}
                                onClick={() => {
                                    setWebsiteSource(row.id);
                                    setView("Website Crawl");
                                }}
                            >
                                <Network size={16} aria-hidden /> Website crawl
                            </button>
                        )}
                        <button
                            disabled={busy}
                            aria-label={"History " + row.name}
                            id={"kb-history-" + row.id}
                            onClick={() => void showHistory(row)}
                        >
                            History
                        </button>
                        {row.document && (
                            <button
                                aria-label={"Schedule refresh for " + row.name}
                                id={"kb-schedule-" + row.id}
                                disabled={busy || !!editing || !!watch}
                                onClick={() => void editSchedule(row)}
                            >
                                <CalendarClock size={15} /> Schedule refresh
                            </button>
                        )}
                        {row.allowed && row.document?.status === "ready" && (
                            <button
                                aria-label={"Collections for " + row.name}
                                id={"kb-library-" + row.id}
                                disabled={busy || !!watch}
                                onClick={() => setLibrary(row.id)}
                            >
                                <Library size={15} /> Collections
                            </button>
                        )}
                        <span>{row.url}</span>
                        <small>
                            {row.allowed
                                ? "Saved"
                                : row.provider && row.provider !== "url"
                                  ? "Ask your administrator to reconnect your account, then reload sources."
                                  : "Outside current URL policy"}{" "}
                            · revision {row.revision}
                        </small>
                        <button
                            disabled={busy || !!editing}
                            aria-label={"Edit " + row.name}
                            onClick={() => edit(row)}
                        >
                            Edit
                        </button>
                        <button
                            disabled={busy || !!editing}
                            aria-label={"Archive " + row.name}
                            onClick={() => void save(row)}
                        >
                            Archive
                        </button>
                    </div>
                ))}
            </div>
            {rows
                .filter(
                    (r) =>
                        r.id === library &&
                        r.allowed &&
                        r.document?.status === "ready",
                )
                .map((row) => (
                    <section
                        key={row.id + ":" + row.document?.revision}
                        aria-label="Source collections"
                    >
                        <button onClick={() => setLibrary(undefined)}>
                            Close collections
                        </button>
                        <ResearchCollections
                            api={api}
                            onSaved={onSaved}
                            focusUrl={row.url}
                        />
                    </section>
                ))}
            <p>
                Previewing replaces your pending preview across Knowledge
                Sources and Research. Refresh checks for changes before import.
            </p>
            {preview && (
                <section aria-label="Import preview">
                    <h3>{preview.row.name}</h3>
                    <p>{preview.data.source}</p>
                    {preview.data.crawl && (
                        <CrawlScope
                            url={preview.data.source}
                            crawl={preview.data.crawl}
                        />
                    )}
                    <p>
                        {preview.data.action === "reindex"
                            ? "Reindex with updated extraction"
                            : preview.data.action}{" "}
                        · {preview.data.chunk_count} chunks · Expires{" "}
                        {new Date(preview.data.expires_at).toLocaleString()}
                    </p>
                    {preview.data.action === "unchanged" && (
                        <p>
                            Reuses the existing revision. Collection pins stay
                            current.
                        </p>
                    )}
                    {["replace", "reindex"].includes(preview.data.action) && (
                        <p>
                            Publishes a new revision. Collections using the
                            previous revision require explicit repinning.
                        </p>
                    )}
                    <pre
                        style={{
                            whiteSpace: "pre-wrap",
                            overflowWrap: "anywhere",
                        }}
                    >
                        {preview.data.excerpt}
                    </pre>
                </section>
            )}
            <div className="agent-actions">
                <button
                    disabled={!preview || busy || !!watch}
                    onClick={() =>
                        preview && void acquire(preview.row, "import")
                    }
                >
                    {preview?.data.crawl ? "Confirm crawl" : "Import knowledge"}
                </button>
            </div>
        </div>
    );
    return (
        <section aria-label="Knowledge Sources">
            {(targets.url_policy || rows.some((r) => r.website_enabled)) && (
                <nav className="agent-actions" aria-label="URL workspace">
                    {[
                        "Sources",
                        ...(rows.some((r) => r.website_enabled)
                            ? ["Website Crawl", "Knowledge Pages", "History"]
                            : []),
                        "Settings",
                    ].map((v) => (
                        <button
                            key={v}
                            aria-pressed={view === v}
                            onClick={() => setView(v)}
                        >
                            {v}
                        </button>
                    ))}
                </nav>
            )}
            {view !== "Sources" && (
                <WebsiteWorkspace
                    initialSource={websiteSource}
                    api={api}
                    rows={rows.filter((r) => r.website_enabled)}
                    view={view}
                    job={job}
                    watch={watch}
                    monitor={(id) => {
                        setJob(undefined);
                        setWatch(id);
                    }}
                />
            )}
            {view === "Settings" && targets.url_policy && (
                <UrlPolicy
                    api={api}
                    admin={!!targets.policy_admin}
                    refresh={() => {
                        setPreview(undefined);
                        setReload((n) => n + 1);
                    }}
                />
            )}
            {sources}
        </section>
    );
}
