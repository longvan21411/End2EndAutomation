import { useRef, useState } from "react";
import {
    ArrowRight,
    Download,
    Search,
    Check,
    Send,
    GitMerge,
} from "lucide-react";
import type { Workspace } from "./project-knowledge";
type Props = Workspace & { baseline?: string; profile_revision: number };
type Row = { source: string; target: string; stale: boolean; pin: string };
type Report = {
    items: Row[];
    coverage: null | {
        eligible: number;
        implementation: number;
        design: number;
        verified: number;
    };
    export?: unknown;
};
type Preview = {
    digest: string;
    expected_revision: number;
    source: Record<string, unknown>;
    target: Record<string, unknown>;
};
export function ProjectTrace({
    api,
    base,
    version,
    actions,
    baseline,
    profile_revision,
}: Props) {
    const [data, show] = useState<Report>();
    const [note, tell] = useState("");
    const [busy, wait] = useState(false);
    const [preview, set] = useState<Preview>();
    const [decision, bind] = useState("");
    const [root, select] = useState("");
    const [direction, orient] = useState("forward");
    const filter = useRef<HTMLFormElement>(null);
    const active = useRef(true);
    const path = base + "/trace/";
    async function query(download = false, node = root, way = direction) {
        if (!filter.current?.reportValidity()) return;
        const f = new FormData(filter.current);
        select(node);
        orient(way);
        show(undefined);
        tell("");
        wait(true);
        try {
            const response = await api.request<{
                result: Report;
                gaps: string[];
            }>(path + (download ? "export" : "query"), "POST", {
                configuration_version: version,
                baseline,
                profile_revision,
                root: node,
                direction: way,
                build: f.get("build"),
                environment: f.get("environment"),
            });
            if (!active.current) return;
            show(response.result);
            tell(response.gaps.join(" "));
            if (download && response.result.export) {
                const a = document.createElement("a");
                a.download = "trace.json";
                a.href = URL.createObjectURL(
                    new Blob(
                        [JSON.stringify(response.result.export, null, 2)],
                        { type: "application/json" },
                    ),
                );
                try {
                    a.click();
                } finally {
                    URL.revokeObjectURL(a.href);
                }
            }
        } catch {
            tell("Trace unavailable. Check baseline, build and grants.");
        } finally {
            wait(false);
        }
    }
    async function review(f: FormData, intent: string) {
        wait(true);
        tell("");
        show(undefined);
        const pair = {
            configuration_version: version,
            source: f.get("source"),
            target: f.get("target"),
        };
        try {
            if (intent === "preview") {
                const r = await api.request<{ result: Preview }>(
                    path + "preview",
                    "POST",
                    pair,
                );
                set(r.result);
                return;
            }
            const r = await api.request<{ result: { decision_id: string } }>(
                path + "decisions",
                "POST",
                {
                    ...pair,
                    expected_revision: preview?.expected_revision,
                    digest: preview?.digest,
                    intent,
                    rationale: f.get("reason"),
                    outcome: f.get("outcome"),
                    decision_id: intent === "propose" ? undefined : decision,
                },
                crypto.randomUUID(),
            );
            bind(r.result.decision_id);
            tell(
                intent === "apply"
                    ? "Decision applied"
                    : intent === "approve"
                      ? "Decision approved"
                      : "Proposal submitted",
            );
            if (intent === "apply") set(undefined);
        } catch {
            set(undefined);
            tell("Decision unavailable. Check pins, role and revision.");
        } finally {
            wait(false);
        }
    }
    const counts = data?.coverage;
    return (
        <section
            ref={(el) => {
                active.current = !!el;
            }}
            aria-label="Lifecycle trace"
            style={{ overflowWrap: "anywhere" }}
        >
            <h4>Lifecycle trace</h4>
            {baseline && (
                <form
                    ref={filter}
                    onChange={() => {
                        show(undefined);
                        tell("");
                    }}
                    onSubmit={(e) => {
                        e.preventDefault();
                        query();
                    }}
                >
                    <fieldset disabled={busy}>
                        <label>
                            Build digest
                            <input required name="build" />
                        </label>
                        <label>
                            Environment
                            <input required name="environment" />
                        </label>
                        <label>
                            Root
                            <input
                                value={root}
                                onChange={(e) => select(e.target.value)}
                            />
                        </label>
                        <label>
                            Direction
                            <select
                                value={direction}
                                onChange={(e) => orient(e.target.value)}
                            >
                                <option value="forward">Forward</option>
                                <option value="reverse">Reverse</option>
                            </select>
                        </label>
                        <button>
                            <Search size={15} />
                            Query trace
                        </button>
                        {actions.includes("trace.export") && (
                            <button type="button" onClick={() => query(true)}>
                                <Download size={15} />
                                Export JSON
                            </button>
                        )}
                    </fieldset>
                </form>
            )}
            <p role="status">{note}</p>
            {data && (
                <>
                    <p>
                        {counts
                            ? [
                                  "Implementation " + counts.implementation,
                                  "Design " + counts.design,
                                  "Verified " + counts.verified,
                              ]
                                  .map((t) => t + "/" + counts.eligible)
                                  .join(" · ")
                            : "Totals unavailable"}
                    </p>
                    <details>
                        <summary>Directed graph</summary>
                        {data.items.map((e, i) => (
                            <p key={i}>
                                {e.source} <ArrowRight size={15} /> {e.target}{" "}
                                {e.stale ? "(stale)" : ""}
                            </p>
                        ))}
                    </details>
                    <table className="project-trace-table">
                        <caption>Lifecycle evidence links</caption>
                        <thead>
                            <tr>
                                <th scope="col">Follow source</th>
                                <th scope="col">Reverse from target</th>
                                <th scope="col">State</th>
                            </tr>
                        </thead>
                        <tbody>
                            {data.items.map((e, i) => (
                                <tr key={i}>
                                    <td>
                                        <button
                                            onClick={() =>
                                                query(
                                                    false,
                                                    e.source,
                                                    "forward",
                                                )
                                            }
                                        >
                                            {e.source}
                                        </button>
                                    </td>
                                    <td>
                                        <button
                                            onClick={() =>
                                                query(
                                                    false,
                                                    e.target,
                                                    "reverse",
                                                )
                                            }
                                        >
                                            {e.target}
                                        </button>
                                    </td>
                                    <td>{e.stale ? "Stale" : "Current"}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </>
            )}
            {actions.includes("trace.confirm") && (
                <form
                    onSubmit={(e) => {
                        e.preventDefault();
                        review(
                            new FormData(e.currentTarget),
                            (
                                e.nativeEvent as SubmitEvent
                            ).submitter?.getAttribute("value") || "preview",
                        );
                    }}
                >
                    <fieldset disabled={busy}>
                        <legend>Relationship review</legend>
                        <label>
                            Source key
                            <input
                                name="source"
                                required
                                onChange={() => set(undefined)}
                            />
                        </label>
                        <label>
                            Target key
                            <input
                                name="target"
                                required
                                onChange={() => set(undefined)}
                            />
                        </label>
                        <label>
                            Rationale
                            <input name="reason" required maxLength={300} />
                        </label>
                        <label>
                            Outcome
                            <select name="outcome">
                                <option value="confirm">Confirm</option>
                                <option value="withdraw">Withdraw</option>
                            </select>
                        </label>
                        <button value="preview">
                            <Search size={15} />
                            Resolve pins
                        </button>
                        {preview && (
                            <>
                                <p>
                                    Revision {preview.expected_revision} ·{" "}
                                    {preview.digest}
                                </p>
                                <details>
                                    <summary>Endpoint evidence</summary>
                                    <pre style={{ whiteSpace: "pre-wrap" }}>
                                        {JSON.stringify(
                                            [preview.source, preview.target],
                                            null,
                                            2,
                                        )}
                                    </pre>
                                </details>
                                <button value="propose">
                                    <Send size={15} />
                                    Propose link
                                </button>
                                <label>
                                    Link decision ID
                                    <input
                                        value={decision}
                                        onChange={(e) => bind(e.target.value)}
                                    />
                                </label>
                                <button value="approve" disabled={!decision}>
                                    <Check size={15} />
                                    Approve link
                                </button>
                                <button value="apply" disabled={!decision}>
                                    <GitMerge size={15} />
                                    Apply link
                                </button>
                            </>
                        )}
                    </fieldset>
                </form>
            )}
        </section>
    );
}
