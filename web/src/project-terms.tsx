import { useState } from "react";
import type { Workspace } from "./project-knowledge";

type Meaning = {
    namespace: string;
    canonical: string;
    definition: string;
    unit?: string;
    effective: string;
    expires: string;
    source: { source: string; revision: number; ordinal: number };
};
type Resolution = {
    status: "unknown" | "clarify" | "resolved";
    candidates: Meaning[];
};
export function ProjectTerms({ api, base, version }: Workspace) {
    const [term, type] = useState("");
    const [resolution, show] = useState<Resolution>();
    const [notice, tell] = useState("");
    const [busy, wait] = useState(false);
    async function lookup(namespace?: string) {
        wait(true);
        show(undefined);
        tell("");
        try {
            const { result } = await api.request<{
                result: { items: Resolution[] };
            }>(base + "/terms/resolve", "POST", {
                configuration_version: version,
                terms: [term],
                namespace,
            });
            show(result.items[0]);
        } catch {
            tell("Term unavailable. Check the spelling and current access.");
        } finally {
            wait(false);
        }
    }
    return (
        <section id="project-terms" tabIndex={-1} aria-label="Project terms">
            <h3>Project terms</h3>
            <form
                onSubmit={(e) => {
                    e.preventDefault();
                    lookup();
                }}
            >
                <label>
                    Term or abbreviation
                    <input
                        required
                        maxLength={80}
                        value={term}
                        disabled={busy}
                        onChange={(e) => {
                            type(e.target.value);
                            show(undefined);
                        }}
                    />
                </label>
                <button disabled={busy}>Resolve term</button>
            </form>
            <p role="status">
                {notice ||
                    (resolution?.status === "unknown"
                        ? "No current approved definition."
                        : resolution?.status === "clarify"
                          ? "Choose a domain to resolve this term."
                          : "")}
            </p>
            {resolution?.candidates.map((m) =>
                resolution.status === "clarify" ? (
                    <button
                        key={m.namespace}
                        onClick={() => lookup(m.namespace)}
                    >
                        {m.namespace}
                    </button>
                ) : (
                    <article key={m.namespace}>
                        <h4>
                            {m.canonical} · {m.namespace}
                        </h4>
                        <p>{m.definition}</p>
                        {m.unit && <p>Unit · {m.unit}</p>}
                        <small>
                            {m.source.source} · Revision {m.source.revision} ·
                            Chunk {m.source.ordinal}
                        </small>
                        <p>
                            Effective {m.effective} through {m.expires}
                        </p>
                    </article>
                ),
            )}
        </section>
    );
}
