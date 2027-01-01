import { useState } from "react";
import { Correction, type Lesson } from "./project-lessons";
import { Search } from "lucide-react";
import type { Workspace } from "./project-knowledge";
import type { Snapshot } from "./project-code";
type Source = {
    source: string;
    document_id: string;
    revision: number;
    scope: string;
};
type Report = {
    lessons?: Lesson[];
    items: {
        time: string;
        id: string;
        kind: string;
        status?: number;
        service?: string;
        workflow?: string;
    }[];
    confidence: string;
    reason: string;
    hypothesis: string;
    checks: string[];
    supporting: string[];
    opposing: string[];
    commit: string;
};
function pin(doc: Source) {
    return { document_id: doc.document_id, binding_revision: doc.revision };
}
export function ProjectIncidents({
    api,
    base,
    version,
    snapshot,
    docs,
    actions,
    pipelines,
}: Workspace & {
    snapshot: Snapshot;
    docs: Source[];
    pipelines: Source[];
}) {
    const [data, show] = useState<Report>();
    const [source, choose] = useState<Source>();
    const [busy, wait] = useState(false);
    const [note, tell] = useState("");
    async function analyze(f: FormData) {
        show(undefined);
        wait(true);
        tell("");
        try {
            const res = await api.request<{ result: Report; gaps: string[] }>(
                base + "/incidents/analyze",
                "POST",
                {
                    configuration_version: version,
                    snapshot,
                    incident: pin(docs[Number(f.get("doc"))]),
                    pipeline: pin(pipelines[Number(f.get("pipeline"))]),
                    build: f.get("build"),
                    since: f.get("since"),
                    until: f.get("until"),
                },
            );
            choose(docs[Number(f.get("doc"))]);
            show(res.result);
            tell(res.gaps.join(" "));
        } catch {
            tell(
                "Incident unavailable. Check permissions, build and time window.",
            );
        } finally {
            wait(false);
        }
    }
    return (
        <section
            aria-label="Incident timeline"
            style={{ overflowWrap: "anywhere" }}
        >
            <h4>Incident timeline · UTC</h4>
            <form
                onChange={() => {
                    show(undefined);
                    tell("");
                }}
                onSubmit={(e) => {
                    e.preventDefault();
                    analyze(new FormData(e.currentTarget));
                }}
            >
                <fieldset disabled={busy}>
                    <label>
                        Incident
                        <select name="doc">
                            {docs.map((d, i) => (
                                <option key={d.document_id} value={i}>
                                    {d.source}
                                </option>
                            ))}
                        </select>
                    </label>
                    <label>
                        Pipeline
                        <select name="pipeline">
                            {pipelines.map((d, i) => (
                                <option key={d.document_id} value={i}>
                                    {d.source}
                                </option>
                            ))}
                        </select>
                    </label>
                    <label>
                        Build digest
                        <input name="build" required />
                    </label>
                    <label>
                        From
                        <input
                            name="since"
                            required
                            placeholder="2026-01-01T00:00:00Z"
                        />
                    </label>
                    <label>
                        Through
                        <input
                            name="until"
                            required
                            placeholder="2026-01-01T01:00:00Z"
                        />
                    </label>
                    <button>
                        <Search size={16} aria-hidden />
                        Analyze incident
                    </button>
                </fieldset>
            </form>
            <p role="status">{note}</p>
            {data && (
                <>
                    <p>
                        {data.hypothesis} · {data.confidence} confidence
                    </p>
                    <p>{data.reason} Root cause unconfirmed.</p>
                    <ol>
                        {data.items.map((e) => (
                            <li key={e.id}>
                                <details>
                                    <summary>
                                        {e.time} · {e.kind} {e.status}
                                    </summary>
                                    {e.id} {e.service} {e.workflow} ·{" "}
                                    {data.supporting.includes(e.id)
                                        ? "Supporting"
                                        : data.opposing.includes(e.id)
                                          ? "Contrary"
                                          : "Observation"}{" "}
                                    · {data.commit}
                                </details>
                            </li>
                        ))}
                    </ol>
                    <h5>Next checks</h5>
                    <ul>
                        {data.checks.map((c) => (
                            <li key={c}>{c}</li>
                        ))}
                    </ul>
                    {Boolean(data.lessons?.length) && (
                        <>
                            <h5>Reviewed advice</h5>
                            {data.lessons?.map((i) => (
                                <p key={i.id}>
                                    {i.applicability} · {i.summary} · expires{" "}
                                    {i.expires_at}
                                </p>
                            ))}
                        </>
                    )}
                    {source?.scope === "repository" &&
                        actions.includes("lessons.propose") && (
                            <Correction
                                api={api}
                                base={base}
                                version={version}
                                pin={pin(source)}
                                services={Array.from(
                                    new Set(
                                        data.items.flatMap((e) =>
                                            e.service && e.kind !== "gap"
                                                ? [e.service]
                                                : [],
                                        ),
                                    ),
                                )}
                            />
                        )}
                </>
            )}
        </section>
    );
}
