import { useState } from "react";
import { GitCompare } from "lucide-react";
import type { Workspace } from "./project-knowledge";
type Pin = { repository_id: string; ref: string; commit: string };
type Report = {
    base: Pin;
    head: Pin;
    risk: string;
    items: {
        path: string;
        kind: string;
        distance: number;
        chain: string[];
        before?: string;
    }[];
    related: Record<string, number>;
    candidate_tests: string[];
    unknown: { path: string; line: number }[];
};
export function ProjectImpact({
    api,
    base,
    version,
    repo,
    head,
}: Workspace & {
    repo: { repository_id: string; refs: string[] };
    head: string;
}) {
    const [data, show] = useState<Report>();
    const [note, tell] = useState("");
    const [busy, wait] = useState(false);
    async function inspect(f: FormData) {
        wait(true);
        show(undefined);
        tell("");
        try {
            const { result, gaps } = await api.request<{
                result: Report;
                gaps: string[];
            }>(base + "/impact/compare", "POST", {
                configuration_version: version,
                base: data?.base ?? {
                    repository_id: repo.repository_id,
                    ref: f.get("before"),
                },
                head: data?.head ?? {
                    repository_id: repo.repository_id,
                    ref: head,
                },
                baseline: f.get("baseline") || undefined,
                profile_revision: Number(f.get("profile")) || undefined,
            });
            show(result);
            tell(gaps.join(" "));
        } catch {
            tell(
                "Comparison unavailable. Check both refs, index and permissions.",
            );
        } finally {
            wait(false);
        }
    }
    return (
        <section
            aria-label="Change impact"
            style={{ overflowWrap: "anywhere" }}
        >
            <h4>Change impact</h4>
            <form
                onChange={() => {
                    show(undefined);
                    tell("");
                }}
                onSubmit={(e) => {
                    e.preventDefault();
                    inspect(new FormData(e.currentTarget));
                }}
            >
                <fieldset disabled={busy}>
                    <label>
                        Compare from
                        <select required name="before">
                            {repo.refs
                                .filter((r) => r !== head)
                                .map((r) => (
                                    <option key={r}>{r}</option>
                                ))}
                        </select>
                    </label>
                    <label>
                        Baseline ID (optional)
                        <input name="baseline" />
                    </label>
                    <label>
                        Profile revision
                        <input name="profile" type="number" min={1} />
                    </label>
                    <button>
                        <GitCompare size={16} aria-hidden />
                        {data ? "Verify comparison" : "Estimate impact"}
                    </button>
                </fieldset>
            </form>
            <p role="status">{note}</p>
            {data && (
                <>
                    <p>
                        {data.base.commit} → {data.head.commit}
                    </p>
                    <p>{data.risk}</p>
                    <ol>
                        {data.items.map((i) => (
                            <li key={i.path}>
                                {i.distance ? "Inferred" : "Direct"} · {i.kind}{" "}
                                ·{" "}
                                {i.before && i.before !== i.path
                                    ? i.before + " → "
                                    : ""}
                                {i.chain.join(" → ")}
                            </li>
                        ))}
                    </ol>
                    {Object.entries(data.related).map(([key, d]) => (
                        <p key={key}>
                            Possible impact · {key} · distance {d}
                        </p>
                    ))}
                    {data.unknown.map((u, i) => (
                        <p key={i}>
                            Unresolved · {u.path}:{u.line}
                        </p>
                    ))}
                    <h5>Recommended checks</h5>
                    {data.candidate_tests.map((t) => (
                        <p key={t}>Review and rerun {t}</p>
                    ))}
                    <p>
                        Check API compatibility and runtime consumers. No tests
                        executed.
                    </p>
                </>
            )}
        </section>
    );
}
