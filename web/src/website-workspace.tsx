import { WebsiteCoverage } from "./website-coverage";
import { Network } from "lucide-react";
import { KnowledgePages } from "./knowledge-pages";
import { useEffect, useState, useRef } from "react";
import type { Api, WebsitePage, WebsiteCapabilities } from "./api";
import type { ImportJob, Source } from "./url-sources";

type Props = {
    initialSource: string;
    api: Api;
    rows: Source[];
    view: string;
    job?: ImportJob;
    watch?: string;
    monitor: (id: string) => void;
};
const base = "/kb-url/jobs/";
const names = {
    auto: "Automatic",
    links: "Internal links",
    llms: "llms.txt",
    sitemap: "Sitemap",
};
const fields = {
    max_pages: "Maximum pages",
    max_depth: "Maximum depth",
    max_bytes: "Byte budget",
    seconds: "Time budget (seconds)",
    interval: "Seconds between reads",
};
const defaults = {
    max_pages: 50,
    max_depth: 4,
    max_bytes: 67108864,
    seconds: 300,
    interval: 1,
};
const active = (j: ImportJob) => ["queued", "running"].includes(j.state);

export function WebsiteWorkspace(props: Props) {
    const { rows, view } = props;
    const [chosen, choose] = useState(props.initialSource);
    const row =
        rows.find((r) => r.id === chosen) ??
        rows.find((r) => r.active_job) ??
        rows.find((r) => r.id === props.job?.source_id) ??
        rows[0];
    if (!row) return null;
    return (
        <section className="website-workspace" aria-label="Website workspace">
            <h3>{view}</h3>
            <label>
                Website source
                <select value={row.id} onChange={(e) => choose(e.target.value)}>
                    {rows.map((r) => (
                        <option key={r.id} value={r.id}>
                            {r.name}
                        </option>
                    ))}
                </select>
            </label>
            <p>Seed · {row.url}</p>
            {view === "Knowledge Pages" ? (
                <KnowledgePages
                    key={row.id + ":" + row.revision}
                    api={props.api}
                    source={"/kb-url/sources/" + row.id}
                    watch={props.watch}
                    monitor={props.monitor}
                />
            ) : (
                <WebsiteSource
                    key={row.id + ":" + row.revision}
                    {...props}
                    row={row}
                />
            )}
        </section>
    );
}

function WebsiteSource({
    api,
    row,
    view,
    watch,
    job,
    monitor,
}: Props & { row: Source }) {
    const source = "/kb-url/sources/" + row.id;
    const [caps, setCaps] = useState<WebsiteCapabilities>();
    const [history, setHistory] = useState<ImportJob[]>([]);
    const [past, setPast] = useState<ImportJob>();
    const [pages, setPages] = useState<WebsitePage[]>([]);
    const [choice, select] = useState<number[]>([]);
    const [preview, review] = useState<{
        token: string;
        expires_at: string;
        positions: number[];
    }>();
    const [query, search] = useState("");
    const [offset, move] = useState(0);
    const [error, fail] = useState("");
    const [busy, setBusy] = useState(false);
    const [directory, setDirectory] = useState("");
    const [method, setMethod] = useState("auto");
    const key = useRef("");
    const retryUrls = useRef<string[]>([]);
    const heading = useRef<HTMLHeadingElement>(null);
    const current = job?.source_id === row.id && job.website ? job : undefined;
    const run = past ?? current ?? history[0];
    const id = run?.job_id;
    const terminal = run && !active(run);
    const selectable = run?.state === "succeeded" && !run.inventory_id;
    function invalidate() {
        review(undefined);
        key.current = "";
    }
    useEffect(() => {
        let alive = true;
        Promise.all([
            api.request<WebsiteCapabilities>(source + "/website"),
            api.list<ImportJob>(source + "/jobs"),
        ])
            .then(([settings, jobs]) => {
                if (!alive) return;
                setCaps(settings);
                setDirectory(
                    (d) => d || settings.saved?.directory || settings.root,
                );
                if (settings.saved && !caps) setMethod(settings.saved.method);
                setHistory(jobs.filter((j) => j.website));
            })
            .catch(() => {
                if (alive)
                    fail(
                        "Website settings unavailable. Check access and reload sources.",
                    );
            });
        return () => {
            alive = false;
        };
    }, [api, source, view, terminal]);
    useEffect(() => {
        let alive = true;
        if (id) heading.current?.focus();
        setPages([]);
        select([]);
        invalidate();
        move(0);
        search("");
        if (id && terminal)
            api.list<WebsitePage>(base + id + "/inventory")
                .then((items) => {
                    if (alive) {
                        setPages(items);
                        if (retryUrls.current.length) {
                            select(
                                items
                                    .filter(
                                        (p) =>
                                            p.outcome === "eligible" &&
                                            retryUrls.current.includes(p.url),
                                    )
                                    .map((p) => p.position),
                            );
                            retryUrls.current = [];
                        }
                    }
                })
                .catch(() => {
                    if (alive)
                        fail(
                            "Inventory unavailable. Reload sources to check access.",
                        );
                });
        return () => {
            alive = false;
        };
    }, [api, id, terminal]);
    async function perform(fn: () => Promise<void>) {
        if (busy) return;
        setBusy(true);
        fail("");
        try {
            await fn();
        } catch (e) {
            if (e instanceof Error && "status" in e) {
                invalidate();
                if (id) monitor(id);
                fail(
                    "Check permissions and limits, then refresh the selection.",
                );
            } else
                fail(
                    "Connection interrupted. Retry to recover the same request.",
                );
        } finally {
            setBusy(false);
        }
    }
    async function start(path: string, payload: object) {
        key.current ||= crypto.randomUUID();
        const receipt = await api.request<{ job_id: string }>(
            path,
            "POST",
            payload,
            key.current,
        );
        invalidate();
        setPast(undefined);
        monitor(receipt.job_id);
    }
    function discover(form: HTMLFormElement) {
        const data = new FormData(form);
        const prefixes = (field: string) =>
            String(data.get(field) || "")
                .split(",")
                .map((v) => v.trim())
                .filter(Boolean);
        const include = prefixes("include"),
            exclude = prefixes("exclude");
        if (
            !directory.startsWith(caps!.root) ||
            !row.url.startsWith(directory) ||
            !directory.endsWith("/") ||
            [...include, ...exclude].some((p) => !p.startsWith(directory))
        ) {
            fail(
                "Use an approved directory containing the seed and full HTTPS prefixes inside it.",
            );
            return;
        }
        void perform(() =>
            start(source + "/discover", {
                expected_revision: row.revision,
                authorize: true,
                directory,
                method,
                include,
                exclude,
                indexes: method === "links" ? [] : caps!.indexes,
                ...Object.fromEntries(
                    Object.keys(fields).map((k) => [k, Number(data.get(k))]),
                ),
            }),
        );
    }
    const matches = pages.filter((p) =>
        p.url.toLowerCase().includes(query.toLowerCase()),
    );
    const visible = matches.slice(offset, offset + 5);
    const eligible = (items: WebsitePage[]) =>
        items.filter((p) => p.outcome === "eligible").map((p) => p.position);
    function update(ids: number[]) {
        select([...new Set(ids)]);
        invalidate();
    }
    if (view === "Settings")
        return (
            <>
                {error && <p role="alert">{error}</p>}
                <p>Approved directory · {caps?.root}</p>
                <p>Discovery indexes · {caps?.indexes.join(", ") || "None"}</p>
                <p>
                    Maximum {caps?.limits.max_pages} pages. Each request is
                    limited to 2 MiB.
                </p>
            </>
        );
    return (
        <>
            {view === "Website Crawl" && (
                <WebsiteCoverage
                    api={api}
                    source={source}
                    watch={watch}
                    monitor={monitor}
                />
            )}
            {view === "History" && (
                <div className="agent-actions">
                    {!history.length && <p>No website runs.</p>}
                    {history.map((j) => (
                        <button
                            key={j.job_id}
                            disabled={!!watch}
                            onClick={() =>
                                void perform(async () =>
                                    setPast(
                                        await api.request<ImportJob>(
                                            base + j.job_id,
                                        ),
                                    ),
                                )
                            }
                        >
                            {j.inventory_id ? "Indexing" : "Discovery"} ·{" "}
                            {j.stage} ·{" "}
                            {new Date(j.created_at).toLocaleString()}
                        </button>
                    ))}
                </div>
            )}
            {caps && (
                <form
                    hidden={view !== "Website Crawl"}
                    onChange={invalidate}
                    onSubmit={(e) => {
                        e.preventDefault();
                        discover(e.currentTarget);
                    }}
                >
                    <fieldset disabled={busy || !!watch}>
                        <legend>Discovery scope</legend>
                        <button
                            type="button"
                            onClick={(event) => {
                                const form = event.currentTarget.form!;
                                for (const field of [
                                    "max_pages",
                                    "max_depth",
                                    "max_bytes",
                                    "seconds",
                                ] as const) {
                                    const input = form.elements.namedItem(
                                        field,
                                    ) as HTMLInputElement;
                                    input.value = String(caps.limits[field]);
                                }
                                setMethod("auto");
                                invalidate();
                            }}
                        >
                            <Network size={16} aria-hidden />
                            Use maximum crawl limits
                        </button>
                        <label>
                            Content directory
                            <input
                                required
                                type="url"
                                value={directory}
                                onChange={(e) => setDirectory(e.target.value)}
                            />
                        </label>
                        <label>
                            Discovery method
                            <select
                                value={method}
                                onChange={(e) => setMethod(e.target.value)}
                            >
                                {caps.methods.map((m) => (
                                    <option key={m} value={m}>
                                        {names[m]}
                                    </option>
                                ))}
                            </select>
                        </label>
                        <label>
                            Include URL prefixes
                            <input
                                name="include"
                                defaultValue={caps.saved?.include.join(", ")}
                                placeholder="All in directory"
                            />
                        </label>
                        <label>
                            Exclude URL prefixes
                            <input
                                name="exclude"
                                defaultValue={caps.saved?.exclude.join(", ")}
                                placeholder={directory + "next/"}
                            />
                        </label>
                        <small>Separate full URL prefixes with commas.</small>
                        {(Object.keys(fields) as (keyof typeof fields)[]).map(
                            (k) => (
                                <label key={k}>
                                    {fields[k]}
                                    <input
                                        type="number"
                                        required
                                        name={k}
                                        min={
                                            k === "max_depth"
                                                ? 0
                                                : k === "max_bytes"
                                                  ? 2097152
                                                  : k === "seconds"
                                                    ? 15
                                                    : 1
                                        }
                                        max={caps.limits[k]}
                                        defaultValue={
                                            caps.saved?.[k] ?? defaults[k]
                                        }
                                    />
                                </label>
                            ),
                        )}
                        <button>Authorize discovery</button>
                    </fieldset>
                </form>
            )}
            {error && <p role="alert">{error}</p>}
            {run && (
                <section aria-label="Website progress">
                    <h4 tabIndex={-1} ref={heading} role="status">
                        {run.inventory_id ? "Indexing" : "Discovery"} ·{" "}
                        {run.stage}
                    </h4>
                    {terminal &&
                        !run.inventory_id &&
                        run.state === "succeeded" &&
                        (run.exclusions.no_eligible_pages ? (
                            <p role="status">
                                No eligible pages found. Check the entry URL and
                                directory scope.
                            </p>
                        ) : run.stage === "partial" ? (
                            <p role="status">
                                Incomplete discovery. Check the limits and
                                failed pages below.
                            </p>
                        ) : (
                            pages.length === 1 && (
                                <p role="status">
                                    Only one entry found. Wider site coverage is
                                    unverified.
                                </p>
                            )
                        ))}
                    <p>
                        {run.reads} reads · {run.charged_bytes} bytes{" "}
                        {run.error_code?.replaceAll("_", " ")}
                    </p>
                    <p>
                        {Object.entries(run.progress ?? {})
                            .map(([k, v]) => k + " " + v)
                            .join(" · ")}
                    </p>
                    <p>
                        {Object.entries(run.counts ?? {})
                            .filter(
                                ([k]) =>
                                    ![
                                        "pending",
                                        "failed",
                                        "duplicate_content",
                                    ].includes(k),
                            )
                            .map(([label, n]) => label + " " + n)
                            .join(" · ")}
                    </p>
                    <p>
                        {Object.entries(run.exclusions)
                            .map(
                                ([label, n]) =>
                                    label.replaceAll("_", " ") + " " + n,
                            )
                            .join(" · ")}
                    </p>
                    <div className="agent-actions">
                        {run.inventory_id &&
                            terminal &&
                            pages.some((p) =>
                                [
                                    "fetch_failed",
                                    "dns_failed",
                                    "tls_failed",
                                    "connection_failed",
                                    "timeout",
                                    "failed",
                                    "interrupted",
                                    "budget",
                                ].includes(p.outcome),
                            ) && (
                                <button
                                    disabled={busy || !!watch}
                                    onClick={() =>
                                        void perform(async () => {
                                            const discovery =
                                                await api.request<ImportJob>(
                                                    base + run.inventory_id,
                                                );
                                            retryUrls.current = pages
                                                .filter((p) =>
                                                    [
                                                        "fetch_failed",
                                                        "dns_failed",
                                                        "tls_failed",
                                                        "connection_failed",
                                                        "timeout",
                                                        "failed",
                                                        "interrupted",
                                                        "budget",
                                                    ].includes(p.outcome),
                                                )
                                                .map((p) => p.url);
                                            setPast(discovery);
                                        })
                                    }
                                >
                                    Review failed pages
                                </button>
                            )}
                        {run.actions?.map((action) => (
                            <button
                                key={action}
                                disabled={busy}
                                onClick={() =>
                                    void perform(async () => {
                                        await api.request(
                                            base +
                                                id +
                                                (action === "cancel"
                                                    ? "/cancel"
                                                    : "/control"),
                                            "POST",
                                            action === "cancel"
                                                ? undefined
                                                : { action },
                                        );
                                        setPast(undefined);
                                        monitor(run.job_id);
                                    })
                                }
                            >
                                {action === "pause"
                                    ? "Pause"
                                    : action === "resume"
                                      ? "Resume"
                                      : "Cancel run"}
                            </button>
                        ))}
                        {!terminal && !watch && (
                            <button onClick={() => monitor(run.job_id)}>
                                Reconnect
                            </button>
                        )}
                    </div>
                </section>
            )}
            {pages.length > 0 && (
                <>
                    <label>
                        Search inventory
                        <input
                            type="search"
                            value={query}
                            onChange={(e) => {
                                search(e.target.value);
                                move(0);
                            }}
                        />
                    </label>
                    {selectable && (
                        <div className="agent-actions">
                            <button
                                onClick={() =>
                                    update([...choice, ...eligible(visible)])
                                }
                            >
                                Select current page
                            </button>
                            <button onClick={() => update(eligible(pages))}>
                                Select all eligible
                            </button>
                            <button onClick={() => update([])}>
                                Clear selection
                            </button>
                        </div>
                    )}
                    <ul>
                        {visible.map((p) => (
                            <li key={p.position}>
                                <label>
                                    {selectable && p.outcome === "eligible" && (
                                        <input
                                            type="checkbox"
                                            checked={choice.includes(
                                                p.position,
                                            )}
                                            onChange={(e) =>
                                                update(
                                                    e.target.checked
                                                        ? [
                                                              ...choice,
                                                              p.position,
                                                          ]
                                                        : choice.filter(
                                                              (v) =>
                                                                  v !==
                                                                  p.position,
                                                          ),
                                                )
                                            }
                                        />
                                    )}
                                    {p.url}
                                </label>
                                <small>
                                    {p.outcome} · {p.via} · depth {p.depth}{" "}
                                    {p.parent && "from " + p.parent}
                                </small>
                            </li>
                        ))}
                    </ul>
                    <div className="agent-actions">
                        <button
                            disabled={!offset}
                            onClick={() => move(offset - 5)}
                        >
                            Previous
                        </button>
                        {matches.length} results
                        <button
                            disabled={offset + 5 >= matches.length}
                            onClick={() => move(offset + 5)}
                        >
                            Next
                        </button>
                    </div>
                    {selectable && (
                        <>
                            <p aria-live="polite">{choice.length} selected</p>
                            <button
                                disabled={!choice.length || busy || !!watch}
                                onClick={() =>
                                    void perform(async () =>
                                        review(
                                            await api.request(
                                                base + id + "/selection",
                                                "POST",
                                                { positions: choice },
                                            ),
                                        ),
                                    )
                                }
                            >
                                Preview selection
                            </button>
                            {preview && (
                                <>
                                    <p>
                                        Approval expires{" "}
                                        {new Date(
                                            preview.expires_at,
                                        ).toLocaleString()}
                                    </p>
                                    <button
                                        disabled={busy || !!watch}
                                        onClick={() =>
                                            void perform(() =>
                                                start(base + id + "/confirm", {
                                                    positions:
                                                        preview.positions,
                                                    token: preview.token,
                                                }),
                                            )
                                        }
                                    >
                                        Confirm selected pages
                                    </button>
                                </>
                            )}
                        </>
                    )}
                </>
            )}
        </>
    );
}
