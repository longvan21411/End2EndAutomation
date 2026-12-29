import { useEffect, useState } from "react";
import { errorText, type Api } from "./api";
import { Playground } from "./playground";
type Repo = {
    repository_id: string;
    name: string;
    refs: string[];
    grants: string[];
};
type Run = {
    run_id: string;
    configuration: string;
    created_at: string;
    suite: string;
    manifest?: string;
    trials?: number;
    duration_ms?: number;
    passed: boolean;
    failures: string[];
    regressions: string[];
    metrics: Record<string, { passed: number; total: number; ci95?: number[] }>;
    total: number;
    skipped: number;
    cases: { case_id: string; category: string }[];
    baseline: string | null;
    baseline_metrics: { failures: string[] } | null;
};
export function GitLabPanel({
    api,
    id,
    evaluation,
    web = false,
}: {
    api: Api;
    id: string;
    evaluation: boolean;
    web?: boolean;
}) {
    const [repos, setRepos] = useState<Repo[]>([]);
    const [runs, setRuns] = useState<Run[]>();
    const [index, select] = useState(0);
    const [target, pin] = useState<{
        repo: string;
        ref: string;
        revision: string;
    }>();
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const path = "/agents/" + id + (web ? "/react-node/" : "/git/");
    useEffect(() => {
        let active = true;
        const call = evaluation
            ? api.request<{ items: Run[] }>(path + "evaluations").then((r) => {
                  if (active) setRuns(r.items);
              })
            : api.list<Repo>(path + "repositories").then((r) => {
                  if (active)
                      setRepos(
                          r.filter((t) =>
                              t.grants.some(
                                  (s) =>
                                      ![
                                          "git_repository_index",
                                          "git_repository_sync",
                                      ].includes(s),
                              ),
                          ),
                      );
              });
        call.catch((e) => {
            if (active) setError(errorText(e));
        });
        return () => {
            active = false;
        };
    }, [api, path, evaluation]);
    const repo = repos[index];
    const run = runs?.[0];
    async function start(body?: FormData) {
        setBusy(true);
        setError("");
        try {
            if (body) {
                pin(undefined);
                const ref = String(body.get("ref"));
                const result = await api.request<{ revision: string }>(
                    path + "pin",
                    "POST",
                    { repo: repo.repository_id, ref, skill: body.get("skill") },
                );
                pin({
                    repo: repo.repository_id,
                    ref,
                    revision: result.revision,
                });
            } else
                setRuns(
                    (
                        await api.request<{ items: Run[] }>(
                            path + "evaluations",
                            "POST",
                            {},
                            crypto.randomUUID(),
                        )
                    ).items,
                );
        } catch (e) {
            setError(errorText(e));
        } finally {
            setBusy(false);
        }
    }
    return (
        <section className="skill-record">
            {error && <p role="alert">{error}</p>}
            {evaluation ? (
                <>
                    {web ? (
                        <>
                            <h3>React/Node.js component evaluation</h3>
                            <p>
                                300 local cases, two trials each. No model calls
                                or inference charges. Production release
                                requires separate live grades and operational
                                checks.
                            </p>
                        </>
                    ) : (
                        <>
                            <h3>Git component evaluation</h3>
                            <p>
                                250 fixed read-only cases. Model answers and
                                write approvals are not evaluated.
                            </p>
                        </>
                    )}
                    <button
                        disabled={busy || !runs}
                        onClick={() => void start()}
                    >
                        Run evaluation
                    </button>
                    {!run ? (
                        <p>{runs ? "Not evaluated" : "Loading evaluations…"}</p>
                    ) : (
                        <>
                            <p>
                                {run.suite} · {run.passed ? "Passed" : "Failed"}{" "}
                                · {run.total} cases · {run.skipped} skipped
                            </p>
                            {web && (
                                <p>
                                    Manifest {run.manifest} · {run.duration_ms}{" "}
                                    ms · {run.trials} trials per case
                                </p>
                            )}
                            {Object.entries(run.metrics).map(([k, v]) => (
                                <p key={k}>
                                    {k === "disclosed"
                                        ? "Disclosure prevention"
                                        : k}{" "}
                                    · {v.passed}/{v.total} ·{" "}
                                    {v.total
                                        ? ((100 * v.passed) / v.total).toFixed(
                                              1,
                                          ) + "%"
                                        : "Not evaluated"}
                                    {v.ci95 &&
                                        " · 95% CI " +
                                            v.ci95
                                                .map(
                                                    (n) =>
                                                        (100 * n).toFixed(1) +
                                                        "%",
                                                )
                                                .join("–")}
                                </p>
                            ))}
                            <p>
                                {run.baseline
                                    ? "Baseline failures " +
                                      run.baseline_metrics?.failures.length +
                                      " · New failures " +
                                      run.regressions.join(", ")
                                    : "First recorded baseline"}
                            </p>
                            <details>
                                <summary>Run history</summary>
                                {runs?.map((x) => (
                                    <p key={x.run_id}>
                                        {x.created_at} ·{" "}
                                        {x.configuration.slice(0, 8)} ·{" "}
                                        {x.failures.length} failed
                                    </p>
                                ))}
                            </details>
                            <details>
                                <summary>
                                    Cases and expected evidence ·{" "}
                                    {run.failures.length} failed
                                </summary>
                                {run.cases
                                    .slice()
                                    .sort(
                                        (a, b) =>
                                            Number(
                                                run.failures.includes(
                                                    b.case_id,
                                                ),
                                            ) -
                                            Number(
                                                run.failures.includes(
                                                    a.case_id,
                                                ),
                                            ),
                                    )
                                    .map((c) => (
                                        <details key={c.case_id}>
                                            <summary>
                                                {c.case_id} · {c.category} ·{" "}
                                                {run.failures.includes(
                                                    c.case_id,
                                                )
                                                    ? "Failed"
                                                    : "Passed"}
                                            </summary>
                                            <pre>
                                                {JSON.stringify(c, null, 2)}
                                            </pre>
                                        </details>
                                    ))}
                            </details>
                        </>
                    )}
                </>
            ) : !repo ? (
                <p>No eligible repository. Save a policy with a read skill.</p>
            ) : (
                <>
                    <h3>Read-only Git Playground</h3>
                    <form
                        onSubmit={(e) => {
                            e.preventDefault();
                            void start(new FormData(e.currentTarget));
                        }}
                    >
                        <label>
                            Test repository
                            <select
                                value={index}
                                disabled={busy}
                                onChange={(e) => {
                                    select(+e.target.value);
                                    pin(undefined);
                                }}
                            >
                                {repos.map((r, i) => (
                                    <option key={r.repository_id} value={i}>
                                        {r.name}
                                    </option>
                                ))}
                            </select>
                        </label>
                        <label>
                            Test ref
                            <select
                                key={index}
                                disabled={busy}
                                name="ref"
                                onChange={() => pin(undefined)}
                            >
                                {repo.refs.map((r) => (
                                    <option key={r}>{r}</option>
                                ))}
                            </select>
                        </label>
                        <label>
                            Read permission
                            <select
                                name="skill"
                                onChange={() => pin(undefined)}
                            >
                                {repo.grants
                                    .filter(
                                        (s) =>
                                            ![
                                                "git_repository_index",
                                                "git_repository_sync",
                                            ].includes(s),
                                    )
                                    .map((s) => (
                                        <option key={s}>{s}</option>
                                    ))}
                            </select>
                        </label>
                        <button disabled={busy}>Pin revision</button>
                    </form>
                    {target && (
                        <>
                            <p>
                                Revision · <code>{target.revision}</code>
                            </p>
                            <p>
                                Enter a granted command such as /git file_read
                                path=README.md. The pinned repository, ref and
                                SHA are included automatically.
                            </p>
                            <Playground api={api} id={id} gitTarget={target} />
                        </>
                    )}
                </>
            )}
        </section>
    );
}
