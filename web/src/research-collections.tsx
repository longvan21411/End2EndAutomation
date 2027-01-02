import { Download, Eye, Search } from "lucide-react";
import { SourceReference } from "./source-reference";
import { useEffect, useRef, useState } from "react";
import {
    documentFormats,
    errorText,
    type Citation,
    type Api,
    type DocumentRow,
} from "./api";

const root = "/research/collections";
type Targets = {
    sharepoint: string | null;
    confluence: string | null;
    url_imports: boolean;
    can_assign: boolean;
    targets: Record<
        string,
        { name: string; version: string; sources: string[] }
    >;
};
type Discovery = {
    items: { url: string; kind: string }[];
    limited: boolean;
};

type UrlPreview = {
    action: "create" | "replace" | "reuse" | "unchanged";
    duplicate: { source: string; revision: number } | null;
    source: string;
    preview_id: string;
    expires_at: string;
    revision: number;
    chunk_count: number;
    bytes: number;
    excerpt: string;
};

type Collection = {
    stale_urls?: { document_id: string; revision: number }[];
    assignments: Record<string, string>;
    collection_id: string;
    category: string;
    members: { document_id: string; revision: number }[];
    name: string;
    description: string;
    archived: boolean;
    revision: number;
};

type SearchResults = {
    conflicts?: { references: number[] }[];
    findings?: { text: string; references: number[] }[];
    warnings: string[];
    matches: {
        freshness: {
            status: "reviewed" | "unknown";
            expires_at: string | null;
        };
        collections?: Pick<Collection, "name" | "revision" | "collection_id">[];
        excerpt: string;
        citation: Citation & {
            revision: number;
            document_id: string;
            chunk_id: string;
        };
    }[];
};

function CollectionSearch({
    api,
    collection,
    others,
}: {
    api: Api;
    collection: Collection;
    others: Collection[];
}) {
    const [extra, setExtra] = useState<string[]>([]);
    const [query, setQuery] = useState("");
    const [results, setResults] = useState<SearchResults>();
    const [error, setError] = useState("");
    const [pending, setPending] = useState(false);
    const request = useRef<AbortController | null>(null);
    useEffect(() => () => request.current?.abort(), [api]);

    async function search() {
        if (pending || !query.trim()) return;
        const controller = new AbortController();
        request.current = controller;
        setPending(true);
        setResults(undefined);
        setError("");
        try {
            const scoped = api.scoped(controller.signal, () =>
                setResults(undefined),
            );
            const collections = [
                collection,
                ...others.filter((c) => extra.includes(c.collection_id)),
            ].map(({ collection_id, revision }) => ({
                collection_id,
                revision,
            }));
            setResults(
                await scoped.request<SearchResults>(
                    extra.length
                        ? "/research/synthesis"
                        : root + "/" + collection.collection_id + "/search",
                    "POST",
                    {
                        query: query.trim(),
                        ...(extra.length
                            ? { collections }
                            : { revision: collection.revision }),
                    },
                ),
            );
        } catch (e) {
            if (!controller.signal.aborted) setError(errorText(e));
        } finally {
            setPending(false);
        }
    }
    return (
        <form
            role="search"
            aria-label="Saved collection"
            onSubmit={(e) => {
                e.preventDefault();
                void search();
            }}
        >
            <fieldset className="research-fields" disabled={pending}>
                <legend>Search saved documents</legend>
                {others.length > 0 && (
                    <fieldset>
                        <legend>
                            Include other collections ({extra.length}/4)
                        </legend>
                        {others.map(({ collection_id: id, name }) => (
                            <label key={id}>
                                <input
                                    type="checkbox"
                                    checked={extra.includes(id)}
                                    disabled={
                                        extra.length === 4 &&
                                        !extra.includes(id)
                                    }
                                    onChange={(e) => {
                                        setExtra(
                                            e.target.checked
                                                ? [...extra, id]
                                                : extra.filter((x) => x !== id),
                                        );
                                        setResults(undefined);
                                        setError("");
                                    }}
                                />
                                {name}
                            </label>
                        ))}
                    </fieldset>
                )}
                <label>
                    Search terms
                    <input
                        type="search"
                        maxLength={8000}
                        value={query}
                        onChange={(e) => {
                            setQuery(e.target.value);
                            setResults(undefined);
                            setError("");
                        }}
                    />
                </label>
                <button disabled={!query.trim()}>
                    <Search size={16} aria-hidden />
                    {extra.length
                        ? "Synthesize collections"
                        : "Search collection"}
                </button>
            </fieldset>
            {error && <p role="alert">{error}</p>}
            <div role="status">
                {pending && "Searching…"}
                {results?.warnings.map((w) => (
                    <p key={w}>{w}</p>
                ))}
                {results?.conflicts?.map(({ references }) => (
                    <p key={references.join(",")}>
                        <strong>Possible conflict</strong>{" "}
                        {references.map((n) => (
                            <a
                                key={n}
                                href={"#research-source-" + n}
                                aria-label={"Compare source " + n}
                            >
                                [{n}]
                            </a>
                        ))}
                    </p>
                ))}
                {results?.matches.length === 0 && "No matching passages."}
            </div>
            {!!results?.findings?.length && (
                <div style={{ overflowWrap: "anywhere" }}>
                    <h4>Key passages</h4>
                    <ul>
                        {results.findings.map(({ text, references }) => (
                            <li key={references[0]}>
                                {text}{" "}
                                {references.map((n) => (
                                    <a
                                        key={n}
                                        href={"#research-source-" + n}
                                        aria-label={"Source " + n}
                                    >
                                        [{n}]
                                    </a>
                                ))}
                            </li>
                        ))}
                    </ul>
                    <h4>Sources</h4>
                </div>
            )}
            {results && (
                <ol style={{ overflowWrap: "anywhere" }}>
                    {results.matches.map(
                        ({ excerpt, citation, collections, freshness }, i) => (
                            <li
                                id={"research-source-" + (i + 1)}
                                key={
                                    citation.document_id +
                                    ":" +
                                    citation.chunk_id
                                }
                            >
                                <strong>
                                    <SourceReference citation={citation} />
                                    {!citation.managed_url &&
                                        " · revision " + citation.revision}
                                </strong>
                                <div>
                                    {freshness.expires_at
                                        ? "Review expires " +
                                          new Date(
                                              freshness.expires_at,
                                          ).toLocaleString()
                                        : "Freshness unknown"}
                                </div>
                                {collections && (
                                    <div>
                                        {collections
                                            .map(
                                                (c) =>
                                                    c.name +
                                                    " · revision " +
                                                    c.revision,
                                            )
                                            .join(" / ")}
                                    </div>
                                )}
                                <p>{excerpt}</p>
                            </li>
                        ),
                    )}
                </ol>
            )}
        </form>
    );
}

export function ResearchCollections({
    api,
    onSaved,
    focusUrl,
    setupPages,
    onAssigned,
    onSaving,
}: {
    onSaving?: (value: boolean) => void;
    setupPages?: Map<string, number>;
    onAssigned?: (assigned: boolean) => void;
    api: Api;
    onSaved: () => Promise<void>;
    focusUrl?: string;
}) {
    const [documents, setDocuments] = useState<DocumentRow[]>([]);
    const [items, setItems] = useState<Collection[]>([]);
    const [access, setAccess] = useState<Targets>();
    const [selected, select] = useState("");
    const [busy, setBusy] = useState(true);
    const [error, fail] = useState("");
    const [note, notify] = useState("");
    const [refresh, reload] = useState(0);
    const [results, setResults] = useState<string[]>([]);
    const [url, setUrl] = useState("");
    const [source, setSource] = useState("url");
    const sources = [
        ...(access?.url_imports ? ["url"] : []),
        ...(access?.confluence ? ["wiki"] : []),
        ...(access?.sharepoint ? ["sharepoint"] : []),
    ];
    const active = sources.includes(source) ? source : sources[0];
    const confluence = active === "wiki";
    const sharepoint = active === "sharepoint";
    const endpoint = sharepoint
        ? "/research/sharepoint"
        : confluence
          ? "/research/confluence"
          : "/research/urls";
    const [preview, setPreview] = useState<UrlPreview>();
    const batch = useRef<AbortController | null>(null);
    useEffect(() => () => batch.current?.abort(), [api]);

    const [discovery, setDiscovery] = useState<Discovery>();
    const [selectedUrl, selectUrl] = useState("");
    function clearLinks() {
        setDiscovery(undefined);
        selectUrl("");
        setPreview(undefined);
    }

    async function importUrl(discover = false) {
        if (busy) return;
        const controller = new AbortController();
        batch.current = controller;
        const scoped = api.scoped(controller.signal, () =>
            setPreview(undefined),
        );
        setBusy(true);
        notify("");
        fail("");
        setPreview(undefined);
        try {
            if (discover) {
                clearLinks();
                setDiscovery(
                    await scoped.request<Discovery>(
                        "/research/urls/discover",
                        "POST",
                        { url: url.trim() },
                    ),
                );
                return;
            }
            if (!preview) {
                setPreview(
                    await scoped.request<UrlPreview>(
                        endpoint + "/preview",
                        "POST",
                        sharepoint
                            ? { path: url.trim() }
                            : confluence
                              ? { page_id: url.trim() }
                              : { url: selectedUrl || url.trim() },
                    ),
                );
                return;
            }
            const doc = await scoped.request<DocumentRow>(
                endpoint + "/import",
                "POST",
                { preview_id: preview.preview_id },
            );
            setDocuments((old) => [
                doc,
                ...old.filter((d) => d.document_id !== doc.document_id),
            ]);
            notify(
                (doc.duplicate ? "Already indexed as " : "Imported ") +
                    doc.source,
            );
            if (discovery) selectUrl("");
            else setUrl("");
            await onSaved().catch(() =>
                fail("Could not refresh the agent list."),
            );
        } catch (e) {
            if (!controller.signal.aborted) fail(errorText(e));
        } finally {
            setBusy(false);
        }
    }

    async function schedule(doc: DocumentRow, enabled: boolean) {
        setBusy(true);
        fail("");
        try {
            const sync = await api.request<DocumentRow["sync"]>(
                "/research/sync/" + doc.document_id,
                "PUT",
                { revision: doc.revision, auto_update: enabled },
            );
            setDocuments((old) =>
                old.map((d) =>
                    d.document_id === doc.document_id ? { ...d, sync } : d,
                ),
            );
        } catch (e) {
            fail(errorText(e));
        } finally {
            setBusy(false);
        }
    }

    async function upload(files: File[]) {
        if (!files.length || busy) return;
        setResults([]);
        notify("");
        fail("");
        if (
            files.length > 5 ||
            files.reduce((n, f) => n + f.size, 0) > 20 * 1024 * 1024
        ) {
            fail("Select up to 5 files totaling at most 20 MiB.");
            return;
        }
        if (new Set(files.map((f) => f.name.trim())).size !== files.length) {
            fail("Select files with distinct names.");
            return;
        }
        const controller = new AbortController();
        batch.current = controller;
        const scoped = api.scoped(controller.signal, () => controller.abort());
        setBusy(true);
        try {
            for (const file of files) {
                const data = new FormData();
                data.set("file", file);
                try {
                    const doc = await scoped.request<DocumentRow>(
                        "/documents",
                        "POST",
                        data,
                    );
                    setDocuments((old) => [
                        doc,
                        ...old.filter((d) => d.document_id !== doc.document_id),
                    ]);
                    setResults((old) => [
                        ...old,
                        file.name +
                            (doc.duplicate
                                ? " · Already indexed as " + doc.source
                                : " · Indexed"),
                    ]);
                } catch (e) {
                    if (controller.signal.aborted) {
                        fail(
                            "Upload stopped. Reload collections to check access.",
                        );
                        return;
                    }
                    setResults((old) => [
                        ...old,
                        file.name + " · " + errorText(e),
                    ]);
                }
            }
            await onSaved().catch(() =>
                fail("Could not refresh the agent list."),
            );
        } finally {
            setBusy(false);
        }
    }
    const current = items.find((c) => c.collection_id === selected);
    const focused = focusUrl && documents.find((d) => d.source === focusUrl);
    useEffect(() => {
        const controller = new AbortController();
        const scoped = api.scoped(controller.signal, () => setItems([]));
        setBusy(true);
        fail("");
        Promise.all([
            scoped.list<Collection>(root),
            scoped.list<DocumentRow>("/documents"),
            scoped.request<Targets>("/research/targets"),
        ])
            .then(([rows, docs, grants]) => {
                if (controller.signal.aborted) return;
                setItems(rows);
                setAccess(grants);
                setDocuments(
                    docs.filter(
                        (d) =>
                            d.status === "ready" &&
                            !d.source.startsWith("official/"),
                    ),
                );
            })
            .catch((e) => {
                if (!controller.signal.aborted) {
                    setItems([]);
                    setDocuments([]);
                    setAccess(undefined);
                    fail(e.message);
                }
            })
            .finally(() => {
                if (!controller.signal.aborted) setBusy(false);
            });
        return () => controller.abort();
    }, [api, refresh]);

    async function save(form: HTMLFormElement) {
        const fields = new FormData(form);
        const data = {
            category: fields.get("category"),
            name: fields.get("name"),
            description: fields.get("description"),
        };
        setBusy(true);
        onSaving?.(true);
        fail("");
        notify("");
        try {
            const row = current
                ? await api.request<Collection>(
                      root + "/" + current.collection_id,
                      "PUT",
                      {
                          ...data,
                          revision: current.revision,
                          assignments: Object.fromEntries(
                              Object.entries(access?.targets ?? {})
                                  .filter(([id]) => fields.has("agent-" + id))
                                  .map(([id, target]) => [id, target.version]),
                          ),
                          members: documents
                              .filter((d) => fields.has("doc-" + d.document_id))
                              .map(({ document_id, revision }) => ({
                                  document_id,
                                  revision,
                              })),
                          archived: fields.has("archived"),
                      },
                  )
                : await api.request<Collection>(root, "POST", data);
            setItems((old) => [
                row,
                ...old.filter((c) => c.collection_id !== row.collection_id),
            ]);
            select(row.collection_id);
            notify("Saved " + row.name);
            if (setupPages && current)
                onAssigned?.(
                    !row.archived &&
                        Object.keys(row.assignments).length > 0 &&
                        row.members.some((m) =>
                            documents.some(
                                (d) =>
                                    d.document_id === m.document_id &&
                                    setupPages.get(d.source) === m.revision,
                            ),
                        ),
                );
            await onSaved().catch(() =>
                fail("Saved, but the agent list could not refresh."),
            );
        } catch (e) {
            fail(e instanceof Error ? e.message : "Could not save collection.");
        } finally {
            setBusy(false);
            onSaving?.(false);
        }
    }
    return (
        <section aria-label="Research knowledge base">
            <div className="agent-heading">
                <h3>My knowledge collections</h3>
                <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                        notify("");
                        reload((n) => n + 1);
                    }}
                >
                    Reload collections
                </button>
            </div>
            <p>
                Organize your indexed documents here. Archiving keeps the
                original files and existing profile references.
            </p>
            {error && <p role="alert">{error}</p>}
            <p role="status">{busy ? "Updating collections…" : note}</p>
            {focused && (
                <section
                    aria-label="Pinned revisions"
                    style={{ overflowWrap: "anywhere" }}
                >
                    <strong>
                        {focused.source} · revision {focused.revision}
                    </strong>
                    {items
                        .filter((c) => !c.archived)
                        .map((c) => {
                            const pin = c.members.find(
                                (m) => m.document_id === focused.document_id,
                            );
                            const stale = c.stale_urls?.find(
                                (m) => m.document_id === focused.document_id,
                            );
                            const names = Object.keys(c.assignments)
                                .map((id) => access?.targets[id]?.name)
                                .filter(Boolean);
                            return (
                                <p key={c.collection_id}>
                                    <button
                                        disabled={busy}
                                        onClick={() => select(c.collection_id)}
                                    >
                                        {c.name}
                                    </button>{" "}
                                    {stale
                                        ? "Excluded · pinned revision " +
                                          stale.revision +
                                          " · reselect revision " +
                                          focused.revision
                                        : pin
                                          ? "Pinned revision " +
                                            pin.revision +
                                            (names.length
                                                ? " · " + names.join(", ")
                                                : "")
                                          : "Not included"}
                                </p>
                            );
                        })}
                </section>
            )}
            {!focusUrl && access && sources.length > 0 && (
                <form
                    onSubmit={(e) => {
                        e.preventDefault();
                        void importUrl();
                    }}
                >
                    <fieldset className="research-fields" disabled={busy}>
                        <legend>
                            {sharepoint
                                ? "Import from SharePoint"
                                : confluence
                                  ? "Import from Confluence"
                                  : "Import from URL"}
                        </legend>
                        {sources.length > 1 && (
                            <label>
                                Import source
                                <select
                                    value={active}
                                    onChange={(e) => {
                                        setSource(e.target.value);
                                        setUrl("");
                                        clearLinks();
                                        notify("");
                                        fail("");
                                    }}
                                >
                                    {access.url_imports && (
                                        <option value="url">Public URL</option>
                                    )}
                                    {access.confluence && (
                                        <option value="wiki">Confluence</option>
                                    )}
                                    {access.sharepoint && (
                                        <option value="sharepoint">
                                            SharePoint
                                        </option>
                                    )}
                                </select>
                            </label>
                        )}
                        {confluence && <small>{access.confluence}</small>}
                        {sharepoint && (
                            <small style={{ overflowWrap: "anywhere" }}>
                                {access.sharepoint}
                            </small>
                        )}
                        <label>
                            {sharepoint
                                ? "SharePoint file path"
                                : confluence
                                  ? "Confluence page ID"
                                  : "Public HTTPS URL"}
                            <input
                                type={active === "url" ? "url" : "text"}
                                inputMode={
                                    sharepoint
                                        ? "text"
                                        : confluence
                                          ? "numeric"
                                          : "url"
                                }
                                pattern={
                                    confluence ? "[1-9][0-9]{0,18}" : undefined
                                }
                                required
                                maxLength={
                                    sharepoint ? 400 : confluence ? 19 : 1024
                                }
                                value={url}
                                onChange={(e) => {
                                    setUrl(e.target.value);
                                    clearLinks();
                                }}
                            />
                        </label>
                        {active === "url" && (
                            <button
                                type="button"
                                disabled={!url.trim()}
                                onClick={() => void importUrl(true)}
                            >
                                <Search size={16} aria-hidden /> Discover links
                            </button>
                        )}
                        {discovery && (
                            <>
                                <span role="status">
                                    {discovery.items.length
                                        ? `${discovery.items.length} eligible links`
                                        : "No eligible links"}
                                    {discovery.limited && " · Results limited"}
                                </span>
                                {!!discovery.items.length && (
                                    <label>
                                        Discovered document
                                        <select
                                            style={{ maxWidth: "100%" }}
                                            value={selectedUrl}
                                            onChange={(e) => {
                                                selectUrl(e.target.value);
                                                setPreview(undefined);
                                                notify("");
                                                fail("");
                                            }}
                                        >
                                            <option value="">
                                                Original page
                                            </option>
                                            {discovery.items.map((item) => (
                                                <option
                                                    key={item.url}
                                                    value={item.url}
                                                >
                                                    {item.kind.toUpperCase()} ·{" "}
                                                    {item.url}
                                                </option>
                                            ))}
                                        </select>
                                    </label>
                                )}
                            </>
                        )}
                        {preview && (
                            <div className="research-options">
                                <strong>{preview.source}</strong>
                                <span>
                                    {preview.bytes} bytes ·{" "}
                                    {preview.chunk_count} chunks · Expires{" "}
                                    {new Date(
                                        preview.expires_at,
                                    ).toLocaleTimeString()}
                                </span>
                                {preview.action === "create" && (
                                    <span>New document</span>
                                )}
                                {preview.action === "unchanged" && (
                                    <span>
                                        Already indexed · revision{" "}
                                        {preview.revision}
                                    </span>
                                )}
                                {preview.action === "reuse" &&
                                    preview.duplicate && (
                                        <span>
                                            Identical content ·{" "}
                                            {preview.duplicate.source} ·
                                            revision{" "}
                                            {preview.duplicate.revision}
                                            {preview.revision > 0 &&
                                                " · Current source stays unchanged"}
                                        </span>
                                    )}
                                {preview.action === "replace" && (
                                    <span>
                                        Changed content will replace revision{" "}
                                        {preview.revision}.
                                    </span>
                                )}
                                <p>{preview.excerpt}</p>
                            </div>
                        )}
                        <button type="submit" disabled={!url.trim()}>
                            {preview ? (
                                <>
                                    <Download size={16} aria-hidden />{" "}
                                    {preview.duplicate
                                        ? "Use existing document"
                                        : preview.action === "replace"
                                          ? "Replace document"
                                          : "Import document"}
                                </>
                            ) : (
                                <>
                                    <Eye size={16} aria-hidden />{" "}
                                    {sharepoint
                                        ? "Preview file"
                                        : confluence
                                          ? "Preview page"
                                          : "Preview URL"}
                                </>
                            )}
                        </button>
                    </fieldset>
                </form>
            )}
            {!focusUrl && documents.some((d) => d.sync) && (
                <fieldset className="research-options" disabled={busy}>
                    <legend>Automatic updates</legend>
                    {documents.map(
                        (d) =>
                            d.sync && (
                                <label key={d.document_id}>
                                    <input
                                        type="checkbox"
                                        checked={d.sync.auto_update}
                                        onChange={(e) =>
                                            void schedule(d, e.target.checked)
                                        }
                                    />{" "}
                                    {d.source} · {d.sync.outcome} · Next check{" "}
                                    {new Date(
                                        d.sync.next_check,
                                    ).toLocaleString()}
                                </label>
                            ),
                    )}
                </fieldset>
            )}
            {!focusUrl && (
                <>
                    <label>
                        Upload documents
                        <input
                            type="file"
                            multiple
                            accept={documentFormats}
                            disabled={busy}
                            onChange={(e) => {
                                const files = Array.from(e.target.files ?? []);
                                e.target.value = "";
                                void upload(files);
                            }}
                        />
                    </label>
                    <p>
                        Up to 5 files · 20 MiB total · PDF, Markdown, TXT, DOCX,
                        XLSX or JSON. Spreadsheet formulas are skipped. Changed
                        files with the same name replace the indexed revision.
                    </p>
                    <ul aria-live="polite">
                        {results.map((result, i) => (
                            <li key={i}>{result}</li>
                        ))}
                    </ul>
                </>
            )}
            <label>
                Collection
                <select
                    disabled={busy}
                    value={current?.collection_id ?? ""}
                    onChange={(e) => {
                        select(e.target.value);
                        notify("");
                        fail("");
                    }}
                >
                    <option value="">New collection</option>
                    {items.map((c) => (
                        <option key={c.collection_id} value={c.collection_id}>
                            {c.name}
                            {c.archived ? " (archived)" : ""}
                        </option>
                    ))}
                </select>
            </label>
            {current && !current.archived && !busy && (
                <CollectionSearch
                    key={["search", selected, current.revision, refresh].join(
                        ":",
                    )}
                    api={api}
                    collection={current}
                    others={items.filter(
                        (c) => !c.archived && c.collection_id !== selected,
                    )}
                />
            )}
            <form
                key={[selected, current?.revision, refresh].join(":")}
                onSubmit={(e) => {
                    e.preventDefault();
                    void save(e.currentTarget);
                }}
            >
                <fieldset className="research-fields" disabled={busy}>
                    <legend>
                        {current
                            ? "Edit collection · revision " + current.revision
                            : "Create collection"}
                    </legend>
                    <label>
                        Collection name
                        <input
                            name="name"
                            required
                            maxLength={120}
                            defaultValue={current?.name}
                        />
                    </label>
                    <label>
                        Description
                        <textarea
                            name="description"
                            maxLength={1000}
                            defaultValue={current?.description}
                        />
                    </label>
                    <label>
                        Category
                        <select
                            name="category"
                            defaultValue={current?.category}
                        >
                            {[
                                "overview",
                                "glossary",
                                "architecture",
                                "requirements",
                                "api",
                                "code",
                                "build",
                                "test",
                                "incident",
                                "lesson",
                            ].map((c) => (
                                <option key={c}>{c}</option>
                            ))}
                        </select>
                    </label>
                    {current ? (
                        <fieldset className="research-options">
                            <legend>Indexed documents (up to 200)</legend>
                            <p>
                                Only the revisions selected here are included.
                                Reselect after reindexing.
                            </p>
                            {!documents.length && (
                                <p>
                                    Upload a file in Documents, then reload
                                    collections.
                                </p>
                            )}
                            {documents.map((d) => (
                                <label key={d.document_id}>
                                    <input
                                        key={d.revision}
                                        name={"doc-" + d.document_id}
                                        type="checkbox"
                                        defaultChecked={current.members.some(
                                            (m) =>
                                                m.document_id ===
                                                    d.document_id &&
                                                m.revision === d.revision,
                                        )}
                                    />{" "}
                                    {setupPages?.get(d.source) ===
                                        d.revision && (
                                        <strong>From this crawl · </strong>
                                    )}
                                    {d === focused ? (
                                        <strong>{d.source}</strong>
                                    ) : (
                                        d.source
                                    )}{" "}
                                    · {d.scope} · revision {d.revision}
                                </label>
                            ))}
                        </fieldset>
                    ) : (
                        <p>
                            Create the collection to choose indexed documents.
                        </p>
                    )}
                    {current &&
                        (access?.can_assign ? (
                            <fieldset className="research-options">
                                <legend>Assign to User Agents</legend>
                                <p>
                                    For your account only. Choose agents with
                                    all selected source skills. Start a new chat
                                    after changing assignments. General,
                                    deployment-managed and reviewed projects
                                    keep their own access rules.
                                </p>
                                {Object.entries(access.targets).map(
                                    ([id, target]) => (
                                        <label key={id}>
                                            <input
                                                type="checkbox"
                                                name={"agent-" + id}
                                                defaultChecked={
                                                    current.assignments[id] ===
                                                    target.version
                                                }
                                            />{" "}
                                            {target.name} ·{" "}
                                            {target.sources.join(", ")}
                                        </label>
                                    ),
                                )}
                                {!Object.keys(access.targets).length && (
                                    <p>No eligible agents.</p>
                                )}
                            </fieldset>
                        ) : (
                            <p>
                                Only administrators can assign collections to
                                User Agents.
                            </p>
                        ))}
                    {current && (
                        <label>
                            <input
                                name="archived"
                                type="checkbox"
                                defaultChecked={current.archived}
                            />{" "}
                            Archived (clears collection assignments)
                        </label>
                    )}
                    <button className="primary">
                        {current ? "Save collection" : "Create collection"}
                    </button>
                </fieldset>
            </form>
        </section>
    );
}
