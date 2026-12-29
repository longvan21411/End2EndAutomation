import { DocumentInfo } from "./document-info";
import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import {
    errorText,
    locationOf,
    type Api,
    type Citation,
    type DocumentRow,
} from "./api";

type Source = DocumentRow & {
    reviewed_revision: number | null;
    reviewed_at: string | null;
    topic: string | null;
    steward: string | null;
    locator: Omit<Citation, "source"> | null;
};
type Props = {
    api: Api;
    id: string;
    topics: string[];
    admin: boolean;
    indexing: boolean;
};

function reviewed(row: Source) {
    return row.reviewed_revision === row.revision && row.revision > 0;
}

export function GitKnowledge({ api, id, topics, admin, indexing }: Props) {
    const base = "/agents/" + id + "/git/sources";
    const [docs, setDocs] = useState<Source[]>();
    const [busy, setBusy] = useState("");
    const [error, setError] = useState("");
    const [note, setNote] = useState("");
    const [tick, refresh] = useState(0);
    const [filter, setFilter] = useState("");
    useEffect(() => {
        if (!topics.length) return;
        let active = true;
        setDocs(undefined);
        api.list<Source>(base)
            .then((rows) => {
                if (active) setDocs(rows);
            })
            .catch((e) => {
                if (active) setError(errorText(e));
            });
        return () => {
            active = false;
        };
    }, [api, base, tick, topics]);
    async function submit(label: string, action: () => Promise<string>) {
        if (busy) return;
        setBusy(label);
        setNote("");
        setError("");
        try {
            setNote(await action());
        } catch (e) {
            setError(errorText(e));
        } finally {
            setBusy("");
            refresh((t) => t + 1);
        }
    }
    function upload(file: File) {
        const body = new FormData();
        body.set("file", file);
        return submit("Indexing " + file.name, async () => {
            const doc = await api.request<DocumentRow>(
                "/documents",
                "POST",
                body,
            );
            return doc.duplicate
                ? "Already indexed as " +
                      doc.source +
                      ". No new embedding call."
                : "Indexed " + doc.source + " · Revision " + doc.revision;
        });
    }
    if (!topics.length)
        return (
            <p>
                Git review is unavailable for this profile. Choose an accessible
                User Agent with git_review enabled.
            </p>
        );
    const active = docs?.filter((d) => d.revision > 0) ?? [];
    const covered = new Set(active.filter(reviewed).map((d) => d.topic));
    const rows = docs?.filter(
        (d) =>
            !filter ||
            d.source.toLowerCase().includes(filter.toLowerCase()) ||
            d.topic?.toLowerCase().includes(filter.toLowerCase()),
    );
    return (
        <section
            className="git-inventory"
            aria-label={indexing ? "Git indexing" : "Git knowledge"}
            aria-busy={!!busy}
        >
            <h3>
                {id === "general"
                    ? "General Git references"
                    : "Project policy sources"}
            </h3>
            <p>
                {id === "general"
                    ? "These are your accessible documents. Review a revision to classify it as a Git reference."
                    : "Only assigned documents you can read appear here. Administrators can upload and assign sources in Configure."}{" "}
                Reviews record provenance. They do not grant access or restrict
                retrieval.
            </p>
            {docs && (
                <div className="agent-overview">
                    <div>
                        <b>{active.length}</b>Indexed sources
                    </div>
                    <div>
                        <b>{active.reduce((n, d) => n + d.chunk_count, 0)}</b>
                        Active chunks
                    </div>
                    <div>
                        <b>
                            {covered.size}/{topics.length}
                        </b>
                        Topics reviewed
                    </div>
                </div>
            )}
            {!indexing && docs && (
                <details className="source-preview">
                    <summary>Review coverage</summary>
                    <div className="skill-list">
                        {topics.map((t) => (
                            <code key={t}>
                                {covered.has(t) ? "✓ " : "Missing · "}
                                {t}
                            </code>
                        ))}
                    </div>
                </details>
            )}
            {indexing && id === "general" && (
                <label>
                    Upload a personal reference
                    <input
                        type="file"
                        accept=".md,.txt,.pdf"
                        disabled={!!busy}
                        onChange={(e) => {
                            const file = e.currentTarget.files?.[0];
                            e.currentTarget.value = "";
                            if (file) void upload(file);
                        }}
                    />
                    <small>
                        A matching filename replaces your active revision for
                        all assigned profiles.
                    </small>
                </label>
            )}
            <div className="agent-filters">
                <input
                    type="search"
                    aria-label="Filter Git sources"
                    placeholder="Filter by filename or topic"
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                />
                <button
                    className="outline"
                    disabled={!!busy}
                    onClick={() => {
                        setError("");
                        setNote("");
                        refresh((t) => t + 1);
                    }}
                >
                    <RefreshCw size={15} />
                    Refresh sources
                </button>
            </div>
            {busy && (
                <p role="status">
                    <progress aria-label={busy} /> {busy}…
                </p>
            )}
            {error && <p role="alert">{error}</p>}
            {note && <p role="status">{note}</p>}
            {!docs && !error && <p role="status">Loading inventory…</p>}
            {rows?.length === 0 && (
                <p>
                    {filter ? "No matching sources." : "No accessible sources."}
                </p>
            )}
            {!indexing && docs && (
                <Lessons
                    key={tick}
                    api={api}
                    path={"/agents/" + id + "/git/lessons"}
                    docs={active.filter(reviewed)}
                />
            )}
            {rows?.map((d) => (
                <article
                    className="skill-record"
                    key={d.document_id + ":" + d.revision}
                >
                    <div className="agent-heading">
                        <strong>
                            {locationOf({ source: d.source, ...d.locator })}
                        </strong>
                        <span>{d.status}</span>
                    </div>
                    <p>
                        {d.scope === "knowledge"
                            ? "Personal · Only you"
                            : "Repository · Authorized readers"}{" "}
                        ·{" "}
                        {d.revision
                            ? "Revision " + d.revision
                            : "No active revision"}{" "}
                        · {new Date(d.updated_at).toLocaleString()}
                    </p>
                    <p>
                        {d.chunk_count} chunks ·{" "}
                        {d.embedding_tokens?.toLocaleString() ?? "No data"}{" "}
                        MiniLM tokens
                    </p>
                    {d.error && (
                        <p role="alert">
                            {d.error}.{" "}
                            {d.revision > 0 &&
                                "The previous index is still active."}
                        </p>
                    )}
                    {!indexing && d.revision > 0 && (
                        <DocumentInfo doc={d} api={api} />
                    )}
                    {d.reviewed_at ? (
                        <p>
                            {reviewed(d) ? "Reviewed" : "Review needed"} ·{" "}
                            {d.topic} · {d.steward} · Revision{" "}
                            {d.reviewed_revision} ·{" "}
                            {new Date(d.reviewed_at).toLocaleString()}
                        </p>
                    ) : (
                        <p>Unreviewed</p>
                    )}
                    {indexing ? (
                        d.scope === "knowledge" ? (
                            <button
                                className="outline"
                                disabled={!!busy || d.status === "indexing"}
                                onClick={() =>
                                    submit(
                                        "Reindexing " + d.source,
                                        async () => {
                                            const updated =
                                                await api.request<DocumentRow>(
                                                    "/documents/" +
                                                        d.document_id +
                                                        "/reindex",
                                                    "POST",
                                                );
                                            return (
                                                "Reindexed " +
                                                updated.source +
                                                " · Revision " +
                                                updated.revision
                                            );
                                        },
                                    )
                                }
                            >
                                Reindex {d.source}
                            </button>
                        ) : (
                            <small>
                                Repository indexing is managed by the operator.
                            </small>
                        )
                    ) : (
                        admin &&
                        d.status === "ready" &&
                        !reviewed(d) && (
                            <details className="source-preview">
                                <summary>Review revision {d.revision}</summary>
                                <form
                                    onSubmit={(e) => {
                                        e.preventDefault();
                                        const form = new FormData(
                                            e.currentTarget,
                                        );
                                        void submit(
                                            "Recording review",
                                            async () => {
                                                await api.request(
                                                    base +
                                                        "/" +
                                                        d.document_id +
                                                        "/review",
                                                    "POST",
                                                    {
                                                        topic: form.get(
                                                            "topic",
                                                        ),
                                                        steward:
                                                            form.get("steward"),
                                                        revision: d.revision,
                                                    },
                                                );
                                                return (
                                                    "Review recorded for " +
                                                    d.source
                                                );
                                            },
                                        );
                                    }}
                                >
                                    <label>
                                        Topic
                                        <select
                                            name="topic"
                                            required
                                            defaultValue={d.topic ?? ""}
                                        >
                                            <option value="">
                                                Select topic
                                            </option>
                                            {topics.map((t) => (
                                                <option key={t}>{t}</option>
                                            ))}
                                        </select>
                                    </label>
                                    <label>
                                        Source owner
                                        <input
                                            name="steward"
                                            required
                                            maxLength={120}
                                            defaultValue={d.steward ?? ""}
                                        />
                                    </label>
                                    <label>
                                        <input type="checkbox" required /> I
                                        checked the source, revision and
                                        permission to use it.
                                    </label>
                                    <button
                                        disabled={!!busy}
                                        className="primary"
                                    >
                                        Record review
                                    </button>
                                </form>
                            </details>
                        )
                    )}
                </article>
            ))}
        </section>
    );
}

type Lesson = {
    lesson_id: string;
    source: string;
    topic: string;
    scope: string;
    revision: number;
    ordinal: number;
    version: number;
    state: string;
    fresh: boolean;
    submitted_by: string;
    reviewed_by: string;
    can_review: boolean;
    excerpt: string;
    reason: string;
    checks: Record<string, boolean>;
    supersedes: string;
    events: unknown[];
};
function Lessons({
    api,
    path,
    docs,
}: {
    api: Api;
    path: string;
    docs: Source[];
}) {
    const [rows, setRows] = useState<Lesson[]>([]);
    const [error, setError] = useState("");
    const [tick, reload] = useState(0);
    const [busy, setBusy] = useState(false);
    useEffect(() => {
        let active = true;
        setRows([]);
        api.list<Lesson>(path)
            .then((r) => {
                if (active) setRows(r);
            })
            .catch((e) => {
                if (active) setError(errorText(e));
            });
        return () => {
            active = false;
        };
    }, [api, path, tick]);
    async function send(body: object, id = "") {
        setBusy(true);
        setError("");
        try {
            await api.request(path + (id ? "/" + id : ""), "POST", body);
        } catch (e) {
            setError(errorText(e));
        } finally {
            setBusy(false);
            reload((x) => x + 1);
        }
    }
    return (
        <details className="skill-record">
            <summary>
                Git lessons ·{" "}
                {rows.filter((r) => r.state === "published" && r.fresh).length}{" "}
                approved
            </summary>
            <p>
                Nominate a reviewed chunk for this assistant. Personal sources
                stay private. Ask Chat about approved Git lessons to use
                published evidence.
            </p>
            {error && <p role="alert">{error}</p>}
            {docs.map((d) => {
                const prior = rows.find(
                    (r) =>
                        r.topic === d.topic &&
                        r.scope === d.scope &&
                        r.state === "published",
                );
                return (
                    <form
                        key={d.document_id}
                        onSubmit={(e) => {
                            e.preventDefault();
                            void send({
                                document_id: d.document_id,
                                ordinal:
                                    Number(
                                        new FormData(e.currentTarget).get(
                                            "chunk",
                                        ),
                                    ) - 1,
                                revision: d.revision,
                                consent: true,
                                supersedes: prior?.lesson_id,
                            });
                        }}
                    >
                        <label>
                            {d.source} · Chunk
                            <input
                                type="number"
                                min={1}
                                max={d.chunk_count}
                                name="chunk"
                                defaultValue={1}
                                required
                            />
                        </label>
                        <label>
                            <input type="checkbox" required /> I nominate this
                            source for review
                            {prior
                                ? " to replace version " + prior.version
                                : ""}
                            .
                        </label>
                        <button disabled={busy}>Propose lesson</button>
                    </form>
                );
            })}
            {rows.map((r) => (
                <section key={r.lesson_id}>
                    <strong>
                        {r.topic} · v{r.version} · {r.fresh ? r.state : "stale"}
                    </strong>
                    <p>
                        {r.source} · Revision {r.revision} · Chunk{" "}
                        {r.ordinal + 1} · {r.submitted_by}
                    </p>
                    <blockquote>{r.excerpt}</blockquote>
                    {r.reviewed_by && (
                        <p>
                            {r.reviewed_by} · {r.reason}
                        </p>
                    )}
                    <details>
                        <summary>Review history and checks</summary>
                        <pre>
                            {JSON.stringify(
                                { checks: r.checks, events: r.events },
                                null,
                                2,
                            )}
                        </pre>
                    </details>
                    {r.can_review &&
                        (["pending", "published"].includes(r.state) ||
                            rows.some(
                                (x) =>
                                    x.state === "published" &&
                                    x.supersedes === r.lesson_id,
                            )) && (
                            <form
                                onSubmit={(e) => {
                                    e.preventDefault();
                                    void send(
                                        {
                                            action: (
                                                e.nativeEvent as SubmitEvent
                                            ).submitter?.getAttribute("value"),
                                            reason: new FormData(
                                                e.currentTarget,
                                            ).get("reason"),
                                        },
                                        r.lesson_id,
                                    );
                                }}
                            >
                                <label>
                                    Decision reason
                                    <select
                                        name="reason"
                                        required
                                        defaultValue=""
                                    >
                                        <option value="">Select reason</option>
                                        {[
                                            "Verified against source",
                                            "Conflicting policy",
                                            "Obsolete guidance",
                                            "Insufficient evidence",
                                            "Restore prior policy",
                                        ].map((t) => (
                                            <option key={t}>{t}</option>
                                        ))}
                                    </select>
                                </label>
                                {(r.state === "pending"
                                    ? ["approve", "reject"]
                                    : r.state === "published"
                                      ? ["withdraw"]
                                      : ["rollback"]
                                ).map((a) => (
                                    <button disabled={busy} key={a} value={a}>
                                        {a} lesson
                                    </button>
                                ))}
                            </form>
                        )}
                </section>
            ))}
        </details>
    );
}
