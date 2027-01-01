import { WebMonitor } from "./web-monitor";
import { GitMonitor } from "./git-monitor";
import { useState, useEffect } from "react";
import {
    Database,
    Table2,
    Maximize,
    Minimize,
    LockKeyhole,
} from "lucide-react";
import { errorText, type Api } from "./api";
import { Charts, VectorPlot } from "./explorer-charts";
import "./explorer.css";

export type RecordData = Record<string, unknown>;
type Item = {
    database: string;
    namespace: string;
    name: string;
    count: number | null;
};
type Catalog = { items: Item[]; admin: boolean; chroma: boolean };
type Data = {
    rows: RecordData[];
    fields: string[];
    total: number;
    restricted?: boolean;
    structure?: RecordData[];
    constraints?: string[];
};
const key = (item: Item) =>
    JSON.stringify([item.database, item.namespace, item.name]);
const target = (item: Item) => ({
    database: item.database,
    namespace: item.namespace,
    name: item.name,
});
const path = "/data/explore";
const saved = "bmf.explorer";
const display = (v: unknown) =>
    typeof v === "string" ? v : (JSON.stringify(v) ?? "");
type Open = (name: string, column?: string, value?: string) => void;

function useRead<T>(api: Api, query: object, refresh: number) {
    const body = JSON.stringify(query);
    const [state, set] = useState<{ body: string; data?: T; error?: string }>({
        body: "",
    });
    useEffect(() => {
        let current = true;
        api.request<T>(path, "POST", JSON.parse(body)).then(
            (data) => {
                if (current) set({ body, data });
            },
            (err) => {
                if (current) set({ body, error: errorText(err) });
            },
        );
        return () => {
            current = false;
        };
    }, [body, refresh]);
    return state.body === body ? state : { body };
}

export function Explorer({
    api,
    refresh,
    initialId,
}: {
    api: Api;
    refresh: number;
    initialId?: string;
}) {
    const [period, setPeriod] = useState(0),
        [tick, setTick] = useState(0);
    const [full, setFull] = useState(false);
    const [filter, setFilter] = useState("");
    const [selection, select] = useState({
        key: initialId
            ? JSON.stringify(["postgres", "public", "ai_agent_token_usage"])
            : sessionStorage.getItem(saved) || "",
        column: initialId ? "workflow_id" : "",
        value: initialId || "",
    });
    useEffect(() => {
        if (!period) return;
        const timer = setInterval(() => {
            if (!document.hidden) setTick((v) => v + 1);
        }, period * 1000);
        return () => clearInterval(timer);
    }, [period]);
    useEffect(() => {
        const close = (e: KeyboardEvent) => {
            if (e.key === "Escape") setFull(false);
        };
        window.addEventListener("keydown", close);
        return () => window.removeEventListener("keydown", close);
    }, []);
    const { data, error } = useRead<Catalog>(
        api,
        { mode: "catalog" },
        tick + refresh,
    );
    const items = data?.items || [];
    const item =
        items.find((i) => key(i) === selection.key) ??
        items.find((i) => i.name === "ai_messages" && i.namespace === "public");
    function choose(i: Item, column = "", value = "") {
        sessionStorage.setItem(saved, key(i));
        select({ key: key(i), column, value });
    }
    const open: Open = (name, column, value) => {
        const i = items.find(
            (i) =>
                i.name === name &&
                (i.namespace === "public" || i.database === "chroma"),
        );
        if (i) choose(i, column, value);
    };
    return (
        <section
            aria-label="Data Explorer"
            className={"explorer" + (full ? " expanded" : "")}
        >
            <div className="ex-bar">
                <strong>Database navigator</strong>
                <span className="ex-pill">
                    Read only · {data?.admin ? "Administrator" : "My access"}
                </span>
                <span className="spacer" />
                <select
                    aria-label="Auto-refresh"
                    value={period}
                    onChange={(e) => setPeriod(+e.target.value)}
                >
                    {[0, 15, 30, 60].map((n) => (
                        <option key={n} value={n}>
                            {n ? "Every " + n + "s" : "Manual refresh"}
                        </option>
                    ))}
                </select>
                <button onClick={() => setTick((v) => v + 1)}>
                    Refresh data
                </button>
                <button
                    aria-label={full ? "Exit fullscreen" : "Fullscreen"}
                    onClick={() => setFull(!full)}
                >
                    {full ? <Minimize /> : <Maximize />}
                </button>
            </div>
            {error ? (
                <p role="alert">{error}</p>
            ) : !data ? (
                <p>Connecting to storage…</p>
            ) : (
                <>
                    <GitMonitor
                        view="explorer"
                        api={api}
                        refresh={refresh + tick}
                    />
                    <WebMonitor
                        view="explorer"
                        api={api}
                        refresh={refresh + tick}
                    />
                    <div className="ex-overview">
                        {[
                            ["Sessions", "ai_sessions"],
                            ["Messages", "ai_messages"],
                            ["Workflows", "ai_workflows"],
                            ["Documents", "ai_documents"],
                            ["Chunks", "ai_chunks"],
                        ].map(([label, name]) => (
                            <button key={name} onClick={() => open(name)}>
                                <span>{label}</span>
                                <strong>
                                    {items.find(
                                        (i) =>
                                            i.namespace === "public" &&
                                            i.name === name,
                                    )?.count ?? "—"}
                                </strong>
                            </button>
                        ))}
                    </div>
                    <div className="ex-layout">
                        <div className="ex-tree">
                            <input
                                placeholder="Search tables and collections"
                                aria-label="Search tables and collections"
                                value={filter}
                                onChange={(e) => setFilter(e.target.value)}
                            />
                            {["postgres", "chroma"].map((database) => {
                                const group = items.filter(
                                    (i) => i.database === database,
                                );
                                const down =
                                    database === "chroma" && !data.chroma;
                                return (
                                    <details open key={database}>
                                        <summary>
                                            <Database />{" "}
                                            {database === "postgres"
                                                ? "PostgreSQL"
                                                : "ChromaDB"}{" "}
                                            ·{" "}
                                            {down
                                                ? "Offline"
                                                : "Connected (" +
                                                  group.length +
                                                  ")"}
                                        </summary>
                                        {down ? (
                                            <p role="alert">
                                                ChromaDB unavailable
                                            </p>
                                        ) : !group.length ? (
                                            <p>No collections</p>
                                        ) : (
                                            Array.from(
                                                new Set(
                                                    group.map(
                                                        (i) => i.namespace,
                                                    ),
                                                ),
                                            ).map((ns) => (
                                                <details key={ns} open>
                                                    <summary>{ns}</summary>
                                                    {group
                                                        .filter(
                                                            (i) =>
                                                                i.namespace ===
                                                                    ns &&
                                                                i.name
                                                                    .toLowerCase()
                                                                    .includes(
                                                                        filter.toLowerCase(),
                                                                    ),
                                                        )
                                                        .map((i) => (
                                                            <button
                                                                key={key(i)}
                                                                aria-label={
                                                                    i.name
                                                                }
                                                                aria-pressed={
                                                                    item === i
                                                                }
                                                                onClick={() =>
                                                                    choose(i)
                                                                }
                                                            >
                                                                <Table2 />
                                                                {i.name}
                                                                <span>
                                                                    {i.count ?? (
                                                                        <LockKeyhole aria-label="Restricted" />
                                                                    )}
                                                                </span>
                                                            </button>
                                                        ))}
                                                </details>
                                            ))
                                        )}
                                    </details>
                                );
                            })}
                            <p>
                                Counts include accessible rows and linked vector
                                IDs.
                            </p>
                        </div>
                        {item && (
                            <Viewer
                                key={key(item) + JSON.stringify(selection)}
                                api={api}
                                item={item}
                                admin={data.admin}
                                open={open}
                                refresh={tick + refresh}
                                initial={
                                    key(item) === selection.key
                                        ? selection
                                        : undefined
                                }
                            />
                        )}
                    </div>
                </>
            )}
        </section>
    );
}

function Viewer({
    api,
    item,
    admin,
    open,
    refresh,
    initial,
}: {
    api: Api;
    item: Item;
    admin: boolean;
    open: Open;
    refresh: number;
    initial?: { column: string; value: string };
}) {
    const chroma = item.database === "chroma";
    const [tab, setTab] = useState("Data");
    const [column, setColumn] = useState(initial?.column || ""),
        [search, setSearch] = useState(initial?.value || "");
    const [exact, setExact] = useState(!!initial?.value);
    const [query, setQuery] = useState({
        column,
        search,
        exact,
        page: 0,
        size: 25,
        sort: "",
        desc: false,
    });
    const [hidden, hide] = useState<string[]>([]);
    const [selectedKey, select] = useState("");
    const [prompt, setPrompt] = useState("");
    const [action, setAction] = useState<RecordData>();
    const [auditPage, setAuditPage] = useState(0);
    const [notice, setNotice] = useState("");
    const { data, error } = useRead<Data>(
        api,
        { mode: "rows", ...target(item), ...query },
        refresh,
    );
    const rows = data?.rows ?? [];
    const fields = data?.fields ?? [];
    // Match the API's stable sort keys when a polling update moves a row.
    function identity(r: RecordData) {
        return item.name.startsWith("checkpoint") ||
            item.name === "ai_revision_cleanup"
            ? JSON.stringify(r)
            : String(r[fields[0]]);
    }
    const selected = selectedKey
        ? rows.findIndex((r) => identity(r) === selectedKey)
        : 0;
    const row = rows[selected];
    const currentKey = row && identity(row);
    useEffect(() => {
        setAction(undefined);
        setNotice("");
    }, [currentKey]);
    const all = chroma
        ? [...fields, "stored", "dimensions", "metadata", "embedding"]
        : fields;
    const visible = all.filter((c) => !hidden.includes(c));
    const { page, size } = query;
    function change(patch: Partial<typeof query>) {
        setQuery({ ...query, page: 0, ...patch });
        select("");
        setAction(undefined);
    }
    function copy(v: unknown) {
        try {
            navigator.clipboard.writeText(display(v)).then(
                () => setNotice("Copied"),
                () => setNotice("Clipboard unavailable"),
            );
        } catch {
            setNotice("Clipboard unavailable");
        }
    }
    function download(format: string) {
        const values = rows.map((r) =>
            Object.fromEntries(visible.map((f) => [f, r[f]])),
        );
        const quote = (v: unknown) => {
            let s = display(v);
            if (typeof v === "string" && /^\s*[=+@-]|^[\t\r\n]/.test(s))
                s = "'" + s;
            return '"' + s.replaceAll('"', '""') + '"';
        };
        const body =
            format === "json"
                ? JSON.stringify(values, null, 2)
                : [visible, ...values.map((r) => Object.values(r))]
                      .map((line) => line.map(quote).join(","))
                      .join("\r\n");
        const href = URL.createObjectURL(
            new Blob([body], {
                type:
                    format === "json"
                        ? "application/json"
                        : "text/csv;charset=utf-8",
            }),
        );
        const a = document.createElement("a");
        a.href = href;
        a.download = item.name + "-page-" + (page + 1) + "." + format;
        a.click();
        setTimeout(() => URL.revokeObjectURL(href), 1000);
    }
    const tabs = chroma
        ? ["Data", "Charts", "Similarity"]
        : ["Data", "Structure", "Relationships", "Charts"];
    return (
        <div className="ex-view" data-tab={tab}>
            <div className="ex-bar">
                <h2>{item.name}</h2>
                <span className="ex-pill">{item.namespace}</span>
            </div>
            {error ? (
                <p role="alert">{error}</p>
            ) : !data ? (
                <p>Loading records…</p>
            ) : (
                <>
                    <div className="ex-bar ex-tabs">
                        {tabs.map((t) => (
                            <button
                                key={t}
                                aria-pressed={tab === t}
                                onClick={() => {
                                    setTab(t);
                                    setAction(undefined);
                                }}
                            >
                                {t}
                            </button>
                        ))}
                    </div>
                    {tab === "Structure" ? (
                        <>
                            <p>
                                Fields marked restricted are excluded from data,
                                filters and exports.
                            </p>
                            <div className="ex-grid">
                                <table>
                                    <thead>
                                        <tr>
                                            {[
                                                "Column",
                                                "Type",
                                                "Nullable",
                                                "Default",
                                                "Access",
                                            ].map((s) => (
                                                <th key={s}>{s}</th>
                                            ))}
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {data.structure?.map((c) => (
                                            <tr key={String(c.name)}>
                                                {[
                                                    "name",
                                                    "type",
                                                    "nullable",
                                                    "default_value",
                                                ].map((k) => (
                                                    <td key={k}>
                                                        {display(c[k])}
                                                    </td>
                                                ))}
                                                <td>
                                                    {fields.includes(
                                                        String(c.name),
                                                    )
                                                        ? "Visible"
                                                        : "Restricted"}
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                            <h3>Keys and indexes</h3>
                            {data.constraints?.map((c) => (
                                <pre key={c}>{c}</pre>
                            ))}
                        </>
                    ) : data.restricted ? (
                        <p>Administrator access required to view rows.</p>
                    ) : (
                        <>
                            {tab === "Relationships" && (
                                <>
                                    <h3>Database constraints</h3>
                                    {data.constraints
                                        ?.filter((s) => s.startsWith("FOREIGN"))
                                        .map((c) => (
                                            <pre key={c}>{c}</pre>
                                        ))}
                                    <p>
                                        Choose a record under Data to follow its
                                        application links.
                                    </p>
                                </>
                            )}
                            {tab === "Data" && (
                                <>
                                    <form
                                        className="ex-bar"
                                        onSubmit={(e) => {
                                            e.preventDefault();
                                            change({ search, column, exact });
                                        }}
                                    >
                                        <input
                                            className="grow"
                                            aria-label="Search records"
                                            placeholder="Search records"
                                            maxLength={500}
                                            value={search}
                                            onChange={(e) =>
                                                setSearch(e.target.value)
                                            }
                                        />
                                        <select
                                            aria-label="Filter column"
                                            value={column}
                                            onChange={(e) =>
                                                setColumn(e.target.value)
                                            }
                                        >
                                            <option value="">
                                                All source columns
                                            </option>
                                            {fields.map((f) => (
                                                <option key={f}>{f}</option>
                                            ))}
                                        </select>
                                        <label>
                                            <input
                                                type="checkbox"
                                                checked={exact}
                                                onChange={(e) =>
                                                    setExact(e.target.checked)
                                                }
                                            />{" "}
                                            Exact
                                        </label>
                                        <button className="primary">
                                            Apply
                                        </button>
                                        <button
                                            type="button"
                                            onClick={() => {
                                                setSearch("");
                                                setColumn("");
                                                setExact(false);
                                                change({
                                                    column: "",
                                                    search: "",
                                                    exact: false,
                                                });
                                            }}
                                        >
                                            Clear
                                        </button>
                                    </form>
                                    <div className="ex-bar">
                                        <details>
                                            <summary>Columns</summary>
                                            <div className="ex-bar">
                                                {all.map((f) => (
                                                    <label key={f}>
                                                        <input
                                                            type="checkbox"
                                                            disabled={
                                                                visible.length ===
                                                                    1 &&
                                                                visible.includes(
                                                                    f,
                                                                )
                                                            }
                                                            checked={visible.includes(
                                                                f,
                                                            )}
                                                            onChange={() =>
                                                                hide(
                                                                    hidden.includes(
                                                                        f,
                                                                    )
                                                                        ? hidden.filter(
                                                                              (
                                                                                  h,
                                                                              ) =>
                                                                                  h !==
                                                                                  f,
                                                                          )
                                                                        : [
                                                                              ...hidden,
                                                                              f,
                                                                          ],
                                                                )
                                                            }
                                                        />
                                                        {f}
                                                    </label>
                                                ))}
                                            </div>
                                        </details>
                                        <span className="spacer" />
                                        Export page
                                        {["csv", "json"].map((fmt) => (
                                            <button
                                                key={fmt}
                                                disabled={!rows.length}
                                                onClick={() => download(fmt)}
                                            >
                                                {fmt.toUpperCase()}
                                            </button>
                                        ))}
                                    </div>
                                    <div className="ex-grid">
                                        <table>
                                            <thead>
                                                <tr>
                                                    <th>Row</th>
                                                    {visible.map((c) => (
                                                        <th key={c}>
                                                            {fields.includes(
                                                                c,
                                                            ) ? (
                                                                <button
                                                                    onClick={() =>
                                                                        change({
                                                                            sort: c,
                                                                            desc:
                                                                                query.sort ===
                                                                                    c &&
                                                                                !query.desc,
                                                                        })
                                                                    }
                                                                >
                                                                    {c}
                                                                    {query.sort ===
                                                                    c
                                                                        ? query.desc
                                                                            ? " ↓"
                                                                            : " ↑"
                                                                        : ""}
                                                                </button>
                                                            ) : (
                                                                c
                                                            )}
                                                        </th>
                                                    ))}
                                                </tr>
                                            </thead>
                                            <tbody>
                                                {rows.map((r, i) => (
                                                    <tr
                                                        key={i}
                                                        aria-selected={
                                                            selected === i
                                                        }
                                                        onClick={() => {
                                                            select(identity(r));
                                                            setAction(
                                                                undefined,
                                                            );
                                                            setNotice("");
                                                        }}
                                                    >
                                                        <td>
                                                            <button
                                                                aria-label={
                                                                    "Inspect row " +
                                                                    (i + 1)
                                                                }
                                                            >
                                                                {page * size +
                                                                    i +
                                                                    1}
                                                            </button>
                                                        </td>
                                                        {visible.map((c) => (
                                                            <td key={c}>
                                                                {display(
                                                                    r[c],
                                                                ).slice(0, 160)}
                                                            </td>
                                                        ))}
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    </div>
                                    {!rows.length && (
                                        <p>
                                            {query.search
                                                ? "No matching records."
                                                : "No accessible records on this page."}
                                        </p>
                                    )}
                                    <div className="ex-bar">
                                        {data.total} records · Page {page + 1}
                                        <span className="spacer" />
                                        <select
                                            aria-label="Rows per page"
                                            value={size}
                                            onChange={(e) =>
                                                change({
                                                    size: +e.target.value,
                                                })
                                            }
                                        >
                                            {[10, 25, 50, 100].map((n) => (
                                                <option key={n}>{n}</option>
                                            ))}
                                        </select>
                                        <button
                                            disabled={!page}
                                            onClick={() =>
                                                change({ page: page - 1 })
                                            }
                                        >
                                            Previous
                                        </button>
                                        <button
                                            disabled={
                                                (page + 1) * size >= data.total
                                            }
                                            onClick={() =>
                                                change({ page: page + 1 })
                                            }
                                        >
                                            Next
                                        </button>
                                    </div>
                                    {chroma && admin && (
                                        <div className="ex-bar">
                                            <label>
                                                Raw collection batch{" "}
                                                <input
                                                    type="number"
                                                    min={1}
                                                    max={1000001}
                                                    value={auditPage + 1}
                                                    onChange={(e) =>
                                                        setAuditPage(
                                                            Math.max(
                                                                0,
                                                                Math.floor(
                                                                    +e.target
                                                                        .value,
                                                                ) - 1,
                                                            ),
                                                        )
                                                    }
                                                />
                                            </label>
                                            <button
                                                onClick={() =>
                                                    setAction({
                                                        mode: "audit",
                                                        page: auditPage,
                                                        size,
                                                    })
                                                }
                                            >
                                                Audit ChromaDB batch{" "}
                                                {auditPage + 1}
                                            </button>
                                        </div>
                                    )}
                                </>
                            )}
                            {tab === "Charts" && (
                                <Charts rows={rows} fields={fields} />
                            )}
                            {tab === "Similarity" && (
                                <form
                                    className="ex-bar"
                                    onSubmit={(e) => {
                                        e.preventDefault();
                                        setAction({ mode: "similar", prompt });
                                    }}
                                >
                                    <input
                                        className="grow"
                                        value={prompt}
                                        aria-label="Similarity query"
                                        placeholder="Find similar text with MiniLM"
                                        maxLength={500}
                                        onChange={(e) =>
                                            setPrompt(e.target.value)
                                        }
                                    />
                                    <button
                                        disabled={!prompt.trim()}
                                        className="primary"
                                    >
                                        Find matches
                                    </button>
                                </form>
                            )}
                            {row && tab !== "Charts" && (
                                <>
                                    <div className="ex-bar">
                                        <h3>
                                            Selected record ·{" "}
                                            {page * size + selected + 1}
                                        </h3>
                                        <button onClick={() => copy(row)}>
                                            Copy record
                                        </button>
                                        <span role="status">{notice}</span>
                                    </div>
                                    <Links
                                        row={row}
                                        name={item.name}
                                        open={open}
                                    />
                                    <div className="ex-bar">
                                        {row.workflow_id ||
                                        row.thread_id ||
                                        item.name === "ai_messages" ? (
                                            <button
                                                className="primary"
                                                onClick={() =>
                                                    setAction({
                                                        mode: "flow",
                                                        id:
                                                            row.workflow_id ||
                                                            row.thread_id ||
                                                            row.message_id,
                                                    })
                                                }
                                            >
                                                Prompt lifecycle
                                            </button>
                                        ) : null}
                                        {row.document_id ? (
                                            <button
                                                className="primary"
                                                onClick={() =>
                                                    setAction({
                                                        mode: "integrity",
                                                        id: row.document_id,
                                                    })
                                                }
                                            >
                                                Check integrity
                                            </button>
                                        ) : null}
                                        {row.stored ? (
                                            <button
                                                className="primary"
                                                onClick={() =>
                                                    setAction({
                                                        mode: "similar",
                                                        vector: row.vector_id,
                                                    })
                                                }
                                            >
                                                Find similar vectors
                                            </button>
                                        ) : null}
                                    </div>
                                </>
                            )}
                            {action && (
                                <Inspection
                                    api={api}
                                    query={{ ...target(item), ...action }}
                                    refresh={refresh}
                                    open={open}
                                />
                            )}
                            {row && tab === "Data" && (
                                <>
                                    {chroma &&
                                        (row.stored ? (
                                            <VectorPlot
                                                vector={
                                                    row.embedding as number[]
                                                }
                                            />
                                        ) : (
                                            <p role="alert">
                                                Vector missing from ChromaDB.
                                            </p>
                                        ))}
                                    <details>
                                        <summary>Formatted JSON</summary>
                                        <pre>
                                            {JSON.stringify(row, null, 2)}
                                        </pre>
                                    </details>
                                    {Object.entries(row).map(([k, v]) => (
                                        <div className="ex-field" key={k}>
                                            <strong>{k}</strong>
                                            {v && typeof v === "object" ? (
                                                <details>
                                                    <summary>
                                                        Expand value
                                                    </summary>
                                                    <pre>
                                                        {JSON.stringify(
                                                            v,
                                                            null,
                                                            2,
                                                        )}
                                                    </pre>
                                                </details>
                                            ) : (
                                                <span>{display(v)}</span>
                                            )}
                                            <button onClick={() => copy(v)}>
                                                Copy
                                            </button>
                                        </div>
                                    ))}
                                </>
                            )}
                        </>
                    )}
                </>
            )}
        </div>
    );
}

function Links({
    row,
    name,
    open,
}: {
    row: RecordData;
    name: string;
    open: Open;
}) {
    const links: [string, string, string][] = [];
    function add(value: unknown, field: string, ...tables: string[]) {
        if (value)
            for (const t of tables)
                if (t !== name) links.push([t, field, String(value)]);
    }
    add(
        row.session_id,
        "session_id",
        "ai_sessions",
        "ai_messages",
        "ai_workflows",
        "ai_request_traces",
    );
    const wid = row.workflow_id || row.thread_id;
    add(
        wid,
        "workflow_id",
        "ai_workflows",
        "ai_workflow_events",
        "ai_prompt_logs",
        "ai_actions",
    );
    if (row.checkpoint_id)
        add(
            row.checkpoint_id,
            "checkpoint_id",
            "checkpoints",
            "checkpoint_writes",
        );
    else add(wid, "thread_id", "checkpoints", "checkpoint_writes");
    add(wid, "thread_id", "checkpoint_blobs");
    add(row.document_id, "document_id", "ai_documents", "ai_chunks");
    add(row.message_id, "message_id", "ai_messages", "ai_memory_entries");
    add(row.owner_id, "owner_id", "ai_principals");
    add(row.request_id, "request_id", "ai_prompt_logs", "ai_request_traces");
    if (row.vector_id) {
        const scope = String(row.vector_id).split(":")[0];
        add(
            row.vector_id,
            "vector_id",
            "bmf_" + scope,
            row.document_id ? "ai_chunks" : "ai_memory_entries",
        );
    }
    if (row.scope) add(row.document_id, "document_id", "bmf_" + row.scope);
    return (
        <div className="ex-links">
            <strong>{name || "Prompt"} · Related records</strong>
            {links.length ? (
                links.map(([t, c, v]) => (
                    <button
                        key={t + c}
                        title={c + " = " + v}
                        onClick={() => open(t, c, v)}
                    >
                        → {t}
                        <small aria-hidden="true">{c}</small>
                    </button>
                ))
            ) : (
                <span>No linked records</span>
            )}
        </div>
    );
}

type Flow = {
    agent_id?: string;
    configuration_version?: string;
    prompt: string;
    status: string;
    session_created: string;
    session_id: string;
    message_id: string;
    prompt_saved: string;
    created_at: string;
    workflow_id: string;
    reply_id?: string;
    reply_saved?: string;
    checkpoints: number;
    events: RecordData[];
    requests: RecordData[];
    retrieval?: { source?: string; searches?: RecordData[] };
    citations?: RecordData[];
};
function Lifecycle({ data, open }: { data: Flow; open: Open }) {
    const steps: [string, unknown][] = [
        ["Session created", [data.session_created, data.session_id]],
        ["User Agent", [data.agent_id, data.configuration_version]],
        ["Prompt saved", [data.prompt_saved, data.message_id]],
        ["Workflow · " + data.status, [data.created_at, data.workflow_id]],
        ["LangGraph checkpoints", data.checkpoints],
        [
            "Retrieval · " + (data.retrieval?.source || "Unknown"),
            data.retrieval?.searches,
        ],
        ...(data.retrieval?.searches || []).map((search, index) => {
            const stats = search.storage as RecordData | undefined;
            const label = !stats
                ? "Storage evidence unknown"
                : stats.embedding_dimensions
                  ? "MiniLM · " +
                    stats.embedding_dimensions +
                    " dimensions → ChromaDB · " +
                    stats.chroma_candidates +
                    " candidates → PostgreSQL · " +
                    stats.postgres_matches +
                    " matches"
                  : "No active sources · embedding skipped";
            return ["Search " + (index + 1) + " · " + label, search] as [
                string,
                unknown,
            ];
        }),
        ...data.events.map(
            (e) =>
                [e.role + " · " + e.step + " · " + e.outcome, e] as [
                    string,
                    unknown,
                ],
        ),
        [
            "Reply saved",
            data.reply_id ? [data.reply_saved, data.reply_id] : null,
        ],
        ["API responses", data.requests],
    ];
    return (
        <>
            <h3>{data.prompt}</h3>
            <p>
                Saved evidence grouped by stage. Unrecorded steps are unknown.
            </p>
            <ol>
                {steps.map(([label, value], i) => (
                    <li key={i}>
                        <details>
                            <summary>
                                {label} ·{" "}
                                {value == null
                                    ? "Unknown"
                                    : Array.isArray(value)
                                      ? value.length + " entries"
                                      : typeof value === "number"
                                        ? value + " saved"
                                        : "Details"}
                            </summary>
                            <pre>{JSON.stringify(value, null, 2)}</pre>
                        </details>
                    </li>
                ))}
            </ol>
            <Links
                name=""
                row={{
                    workflow_id: data.workflow_id,
                    session_id: data.session_id,
                }}
                open={open}
            />
            {data.citations?.map((c, i) => (
                <button
                    key={i}
                    onClick={() =>
                        open("ai_chunks", "document_id", String(c.document_id))
                    }
                >
                    View chunks · {String(c.source)}
                </button>
            ))}
        </>
    );
}

function Inspection({
    api,
    query,
    refresh,
    open,
}: {
    api: Api;
    query: RecordData;
    refresh: number;
    open: Open;
}) {
    const { data, error } = useRead<RecordData>(api, query, refresh);
    if (error) return <p role="alert">{error}</p>;
    if (!data) return <p>Reading evidence…</p>;
    return (
        <div className="ex-result">
            {query.mode === "flow" ? (
                <Lifecycle data={data as Flow} open={open} />
            ) : query.mode === "similar" ? (
                <>
                    <h3>Nearest matches · lower distance is closer</h3>
                    {!(data.matches as RecordData[]).length && (
                        <p>No accessible matches</p>
                    )}
                    {(data.matches as RecordData[]).map((r) => (
                        <details key={String(r.vector_id)}>
                            <summary>
                                {Number(r.distance).toFixed(4)} ·{" "}
                                {String(r.source || r.vector_id)} ·{" "}
                                {String(r.excerpt).slice(0, 80)}
                            </summary>
                            {String(r.excerpt)}
                            <Links
                                name={String(query.name)}
                                row={r}
                                open={open}
                            />
                        </details>
                    ))}
                </>
            ) : (
                <>
                    <h3>
                        {query.mode === "audit"
                            ? "Unlinked vector audit · raw collection batch"
                            : data.verified
                              ? "Integrity verified"
                              : "Integrity check needs attention"}
                    </h3>
                    <pre>{JSON.stringify(data, null, 2)}</pre>
                </>
            )}
        </div>
    );
}
