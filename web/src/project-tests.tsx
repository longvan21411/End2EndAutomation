import { useState } from "react";
import type { Workspace } from "./project-knowledge";
type Run = {
    key: string;
    outcome: string;
    build: string;
    environment: string;
    observed: string;
    failed_steps: string[];
};
type Matrix = {
    eligible: number | null;
    passed: number | null;
    missing: string[];
    excluded: { run: Run; reason: string }[];
    items: {
        case: { key: string; digest: string };
        status: string;
        runs: Run[];
    }[];
};
export type Scope = Workspace & { baseline: string; profile_revision: number };
export function ProjectTests({
    api,
    base,
    version,
    baseline,
    profile_revision,
}: Scope) {
    const [data, show] = useState<Matrix>();
    const [note, tell] = useState("");
    const [busy, wait] = useState(false);
    async function inspect(form: FormData) {
        show(undefined);
        tell("");
        wait(true);
        try {
            const { result, gaps } = await api.request<{
                result: Matrix;
                gaps: string[];
            }>(base + "/tests/coverage", "POST", {
                configuration_version: version,
                baseline,
                profile_revision,
                build: form.get("build"),
                environment: form.get("environment"),
                since: form.get("since") || undefined,
                until: form.get("until") || undefined,
            });
            show(result);
            tell(gaps.join(" "));
        } catch {
            tell(
                "Coverage unavailable. Check the baseline, build and permissions.",
            );
        } finally {
            wait(false);
        }
    }
    return (
        <section
            aria-label="Test coverage"
            style={{ overflowWrap: "anywhere" }}
        >
            <h4>Test coverage</h4>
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
                        Build digest
                        <input
                            name="build"
                            required
                            pattern="sha256:[a-f0-9]{64}"
                        />
                    </label>
                    <label>
                        Environment
                        <input required name="environment" />
                    </label>
                    <label>
                        From
                        <input
                            name="since"
                            placeholder="2026-01-01T00:00:00Z"
                        />
                    </label>
                    <label>
                        Through
                        <input
                            name="until"
                            placeholder="2026-12-31T23:59:59Z"
                        />
                    </label>
                    <button>Check coverage</button>
                </fieldset>
            </form>
            <p role="status">{note}</p>
            {data && (
                <>
                    <p>
                        {data.eligible === null
                            ? "Coverage unavailable"
                            : data.passed +
                              " / " +
                              data.eligible +
                              " reviewed cases passed"}
                    </p>
                    <table>
                        <thead>
                            <tr>
                                <th>Reviewed case</th>
                                <th>Outcome</th>
                                <th>Runs and failed steps</th>
                            </tr>
                        </thead>
                        <tbody>
                            {data.items.map((i) => (
                                <tr key={i.case.key + i.case.digest}>
                                    <th>{i.case.key}</th>
                                    <td>{i.status}</td>
                                    <td>
                                        {i.runs.map((r) => (
                                            <p key={r.key}>
                                                {r.key} · {r.observed}{" "}
                                                {r.failed_steps.join(", ")}
                                            </p>
                                        ))}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                    {data.excluded.map(({ run, reason }, i) => (
                        <p key={i}>
                            Excluded {run.key} · {run.outcome} · {reason} ·{" "}
                            {run.build} · {run.environment}
                        </p>
                    ))}
                    {data.missing.map((id) => (
                        <p key={id}>
                            <a href={"#proposal-" + id}>
                                Propose a case for {id}
                            </a>
                        </p>
                    ))}
                    {data.missing.map((id) => (
                        <details id={"proposal-" + id} key={id}>
                            <summary>Proposal · {id}</summary>Check the
                            acceptance boundary and an invalid input against the
                            approved requirement. Record the expected outcome
                            before review.
                        </details>
                    ))}
                </>
            )}
        </section>
    );
}
