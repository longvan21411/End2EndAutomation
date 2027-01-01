import { useState } from "react";
import type { Workspace } from "./project-knowledge";

type Summary = {
    id: string;
    document_id: string;
    revision: number;
    source: string;
};
type Component = {
    id: string;
    kind: string;
    responsibility: string;
    owner: string | null;
    interfaces: string[];
    ordinal: number;
};
type Link = {
    origin: string;
    target: string;
    relation: string;
    rationale: string;
    ordinal: number;
};
type Evidence = {
    source: string;
    revision: number;
    ordinal: number;
    excerpt: string;
    digest: string;
};
type Graph = {
    result: {
        items: Component[];
        edges: Link[];
        revision: number;
        truncated: boolean;
    };
    evidence: Evidence[];
    gaps: string[];
};

export function ProjectArchitecture({ api, base, version }: Workspace) {
    const [list, show] = useState<Summary[]>([]);
    const [graph, display] = useState<Graph>();
    const [depth, select] = useState("2");
    const [notice, tell] = useState("");
    const [busy, wait] = useState(false);
    const path = base + "/components";
    const pin = "?configuration_version=" + version;
    async function load(item?: Summary) {
        wait(true);
        display(undefined);
        tell("");
        try {
            if (!item) {
                show([]);
                const { result, gaps } = await api.request<{
                    result: { items: Summary[]; truncated: boolean };
                    gaps: string[];
                }>(path + pin);
                show(result.items);
                tell(
                    result.truncated
                        ? "Showing the first 100 components."
                        : gaps.join(" "),
                );
            } else {
                const data = await api.request<Graph>(
                    path +
                        "/" +
                        item.id +
                        pin +
                        "&document_id=" +
                        item.document_id +
                        "&revision=" +
                        item.revision +
                        "&depth=" +
                        depth,
                );
                display(data);
                tell(
                    [
                        ...data.gaps,
                        ...(data.result.truncated
                            ? ["Traversal limit reached."]
                            : []),
                    ].join(" · "),
                );
            }
        } catch {
            show([]);
            tell("Map unavailable or changed. Reload components.");
        } finally {
            wait(false);
        }
    }
    const reference = (n: number) => (
        <a href={"#component-source-" + n}>Source chunk {n}</a>
    );
    return (
        <section
            id="project-architecture"
            tabIndex={-1}
            aria-label="Project architecture"
        >
            <h3>Project architecture</h3>
            <button disabled={busy} onClick={() => load()}>
                Load components
            </button>
            <p role="status">{notice}</p>
            {list.length > 0 && (
                <fieldset disabled={busy}>
                    <legend>Declared dependencies</legend>
                    <label>
                        Relationship depth
                        <select
                            value={depth}
                            onChange={(e) => {
                                select(e.target.value);
                                display(undefined);
                                tell("");
                            }}
                        >
                            {[0, 1, 2, 3, 4].map((d) => (
                                <option key={d}>{d}</option>
                            ))}
                        </select>
                    </label>
                    {list.map((n) => (
                        <button
                            key={n.document_id + n.id}
                            onClick={() => load(n)}
                        >
                            {n.id} · {n.source} · v{n.revision}
                        </button>
                    ))}
                </fieldset>
            )}
            {graph && (
                <>
                    {graph.result.items.map((n) => (
                        <article key={n.id}>
                            <h4>
                                {n.id} · {n.kind}
                            </h4>
                            <p>{n.responsibility}</p>
                            <p>Owner · {n.owner || "Unknown"}</p>
                            {n.interfaces.length > 0 && (
                                <p>Interfaces · {n.interfaces.join(", ")}</p>
                            )}
                            {reference(n.ordinal)}
                        </article>
                    ))}
                    <h4>Relationships and decisions</h4>
                    {graph.result.edges.length === 0 && (
                        <p>No visible links at this depth.</p>
                    )}
                    {graph.result.edges.map((e) => (
                        <article key={JSON.stringify(e)}>
                            <strong>
                                {e.origin} {e.relation.replaceAll("_", " ")}{" "}
                                {e.target}
                            </strong>
                            <p>{e.rationale}</p>
                            {reference(e.ordinal)}
                        </article>
                    ))}
                    <h4>Source evidence</h4>
                    {graph.evidence.map((e) => (
                        <blockquote
                            key={e.ordinal}
                            id={"component-source-" + e.ordinal}
                            tabIndex={-1}
                        >
                            <strong>
                                {e.source} · Revision {e.revision} · Chunk{" "}
                                {e.ordinal}
                            </strong>
                            <p>{e.excerpt}</p>
                            <small>SHA-256 · {e.digest}</small>
                        </blockquote>
                    ))}
                </>
            )}
        </section>
    );
}
