import { useState } from "react";
import type { Api } from "./api";
export type Workspace = {
    api: Api;
    base: string;
    version: string;
    actions: string[];
};
type Source = {
    source: string;
    document_id: string;
    document_revision: number;
    revision: number;
    preview: string;
    authority: string;
    active: boolean;
    withdrawn: boolean;
    category: string;
    scope: string;
};
type Match = {
    expansions: {
        canonical: string;
        namespace: string;
        term_id: string;
        term_revision: number;
        binding_revision: number;
        ordinal: number;
    }[];
    excerpt: string;
    authority: string;
    citation: { source: string; revision: number; chunk_id: string };
};
export function ProjectKnowledge(props: Workspace) {
    const { api, base, version } = props;
    const [sources, setSources] = useState<Source[]>();
    const [hits, setHits] = useState<Match[]>([]);
    const [category, filter] = useState("");
    const [namespace, setNamespace] = useState("");
    const [query, type] = useState("");
    const [note, tell] = useState("");
    const [busy, wait] = useState(false);
    async function load(search: boolean) {
        wait(true);
        tell("");
        setHits([]);
        setSources(undefined);
        try {
            if (search) {
                const data = await api.request<{
                    result: { items: Match[] };
                    gaps: string[];
                }>(base + "/search", "POST", {
                    query,
                    ...(namespace ? { namespace } : {}),
                    ...(category ? { category } : {}),
                    configuration_version: version,
                });
                setHits(data.result.items);
                tell(data.gaps.join(" "));
            } else {
                const { result } = await api.request<{
                    result: { items: Source[]; truncated: boolean };
                }>(base + "/sources?configuration_version=" + version);
                setSources(result.items);
                if (!result.items.length)
                    tell(
                        "No accessible assignments. Ask a maintainer to assign a reviewed document.",
                    );
                else if (result.truncated)
                    tell("Showing the first 100 assignments.");
            }
        } catch {
            tell("Evidence unavailable. Refresh project access.");
        } finally {
            wait(false);
        }
    }
    return (
        <section
            id="project-knowledge"
            tabIndex={-1}
            aria-label="Project evidence"
        >
            <h3>Project evidence</h3>
            <button disabled={busy} onClick={() => load(false)}>
                Check assignments
            </button>
            <form
                onSubmit={(e) => {
                    e.preventDefault();
                    load(true);
                }}
            >
                <label>
                    Search reviewed evidence
                    <input
                        required
                        maxLength={500}
                        value={query}
                        onChange={(e) => type(e.target.value)}
                    />
                </label>
                <label>
                    Evidence category
                    <select
                        value={category}
                        onChange={(e) => filter(e.target.value)}
                    >
                        <option value="">All categories</option>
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
                            <option key={c} value={c}>
                                {c}
                            </option>
                        ))}
                    </select>
                </label>
                {props.actions.includes("terms.read") && (
                    <label>
                        Domain for search (optional)
                        <input
                            maxLength={64}
                            value={namespace}
                            onChange={(e) => setNamespace(e.target.value)}
                        />
                    </label>
                )}
                <button disabled={busy}>Find evidence</button>
            </form>
            <p role="status">{note}</p>
            {hits[0]?.expansions.map((m) => (
                <p key={m.term_id}>
                    Matched {m.canonical} · {m.namespace} · Definition{" "}
                    {m.term_id} v{m.term_revision} · Binding{" "}
                    {m.binding_revision} · Chunk {m.ordinal}
                </p>
            ))}
            {sources?.map((s) => (
                <details key={s.document_id}>
                    <summary>
                        {s.source} · Revision {s.document_revision} ·{" "}
                        {s.active
                            ? "Approved"
                            : s.withdrawn
                              ? "Withdrawn"
                              : "Needs review"}
                    </summary>
                    <p>
                        {s.authority || "Authority unknown"} ·{" "}
                        {s.category || "Unclassified"} · {s.scope} · Binding{" "}
                        {s.revision}
                    </p>
                    <code>{s.document_id}</code>
                    <blockquote>{s.preview}</blockquote>
                </details>
            ))}
            {hits.map((h) => (
                <article key={JSON.stringify(h.citation)}>
                    <p>{h.excerpt}</p>
                    <small>
                        {h.authority} · {h.citation.source} · Revision{" "}
                        {h.citation.revision} · Chunk {h.citation.chunk_id}
                    </small>
                </article>
            ))}
        </section>
    );
}
