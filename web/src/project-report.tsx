import { useRef, useState } from "react";
import type { Workspace } from "./project-knowledge";

type Summary = {
    workflows: number;
    completed: number;
    attempts: number;
    tasks: number;
    retries: number;
    failed_calls: number;
    p95_ms: number | null;
    timed_requests: number;
    outcomes: Record<string, number>;
    usage: { calls: number; known_tokens: number | null; missing: number };
};
type Report = {
    quality: { checks: number; findings: number; incomplete: number } | null;
    totals: Summary;
    items: (Summary & { day: string })[];
    snapshot: string;
    filters: object;
    definitions: Record<string, string>;
    links: {
        request: string;
        duration_ms: number | null;
        workflow: string | null;
    }[];
};
type Score = {
    recall_at_5: number | null;
    missing: number;
    grounding: { passed: number; total: number };
    invented: number;
    wrong_refusals: number;
    abstention: { passed: number; total: number };
};
type BuildScore = Score & {
    build: string;
    checks: { passed: number; total: number };
    missing_checks: number;
};
type Comparison = {
    baseline: BuildScore;
    candidate: BuildScore;
    items: {
        group: string;
        count: number;
        paired: number;
        baseline: Score;
        candidate: Score;
    }[];
};
type Response<T> = { result: T; gaps: string[] };
type Props = Workspace & {
    trace: (id: string) => void;
    tokens: (id: string) => void;
    reviewer: boolean;
};
const date = (offset: number) =>
    new Date(Date.now() + offset * 86400000).toISOString().slice(0, 10);
function score(data: Score) {
    const { passed, total } = data.grounding;
    return (
        <>
            Recall {data.recall_at_5?.toFixed(2) ?? "unknown"} · Supported{" "}
            {total ? passed + "/" + total : "unknown"} · Missing {data.missing}{" "}
            · Invented {data.invented} · Correct abstentions{" "}
            {data.abstention.total
                ? data.abstention.passed + "/" + data.abstention.total
                : "unknown"}{" "}
            · Wrong refusals {data.wrong_refusals}
        </>
    );
}
export function ProjectReport({
    api,
    base,
    version,
    actions,
    trace,
    tokens,
    reviewer,
}: Props) {
    const [report, show] = useState<Report>();
    const [evaluation, compare] = useState<Comparison>();
    const [notice, say] = useState("");
    const [busy, wait] = useState(false);
    const current = useRef(0);
    function reset() {
        current.current++;
        show(undefined);
        compare(undefined);
        say("");
    }
    async function run(
        mode: "query" | "export" | "evaluation",
        form?: FormData,
    ) {
        const prior = report;
        if (mode !== "export") reset();
        const ticket = ++current.current;
        wait(true);
        try {
            if (mode === "evaluation" && form) {
                const response = await api.request<Response<Comparison>>(
                    base +
                        "/evaluations/" +
                        form.get("id") +
                        "?configuration_version=" +
                        version,
                );
                if (current.current !== ticket) return;
                compare(response.result);
                say(response.gaps.join(" ") || "Comparison loaded.");
            } else if (mode === "export" && prior) {
                const data = await api.request<Response<unknown>>(
                    base + "/reports/export",
                    "POST",
                    { ...prior.filters, snapshot: prior.snapshot },
                );
                if (current.current !== ticket) return;
                const file = document.createElement("a");
                file.href = URL.createObjectURL(
                    new Blob(
                        [
                            JSON.stringify(
                                { report: data.result, gaps: data.gaps },
                                null,
                                2,
                            ),
                        ],
                        { type: "application/json" },
                    ),
                );
                file.download = "project-activity.json";
                try {
                    file.click();
                } finally {
                    URL.revokeObjectURL(file.href);
                }
                say("Aggregate report downloaded.");
            } else if (form) {
                const response = await api.request<Response<Report>>(
                    base + "/reports/query",
                    "POST",
                    {
                        configuration_version: version,
                        metric_version: "cfw-v1",
                        start: form.get("start"),
                        end: form.get("end"),
                        profile_revision:
                            Number(form.get("profile")) || undefined,
                        build: form.get("build") || undefined,
                    },
                );
                if (current.current !== ticket) return;
                show(response.result);
                say(response.gaps.join(" ") || "Activity loaded.");
            }
        } catch {
            if (current.current === ticket) {
                reset();
                say(
                    "Report unavailable or changed. Check access and filters, then reload.",
                );
            }
        } finally {
            wait(false);
        }
    }
    const total = report?.totals;
    return (
        <section
            aria-label="Project activity report"
            style={{ overflowWrap: "anywhere" }}
        >
            <h3>Project activity</h3>
            <p>
                Your current project configuration and policy only. Times are
                UTC. Select up to 93 days.
            </p>
            <form
                onChange={reset}
                onSubmit={(e) => {
                    e.preventDefault();
                    run("query", new FormData(e.currentTarget));
                }}
            >
                <fieldset disabled={busy}>
                    <label>
                        Start date
                        <input
                            type="date"
                            name="start"
                            required
                            defaultValue={date(-6)}
                        />
                    </label>
                    <label>
                        End date (exclusive)
                        <input
                            type="date"
                            name="end"
                            required
                            defaultValue={date(1)}
                        />
                    </label>
                    <label>
                        Requirement profile revision
                        <input type="number" min="1" name="profile" />
                    </label>
                    <label>
                        Plan build digest
                        <input pattern="sha256:[a-f0-9]{64}" name="build" />
                    </label>
                    <button>Load activity</button>
                </fieldset>
            </form>
            <p role="status">{busy ? "Loading report…" : notice}</p>
            {report && total && (
                <>
                    <p>
                        {total.completed} of {total.workflows} workflows
                        completed · {total.tasks} tasks · {total.attempts}{" "}
                        attempts · {total.retries}{" "}
                        {total.retries === 1 ? "retry" : "retries"}
                    </p>
                    <p>
                        {total.usage.calls} provider calls ·{" "}
                        {total.failed_calls} failed · Known tokens{" "}
                        {total.usage.known_tokens ?? "unknown"} · Missing
                        measurements {total.usage.missing} · Cost unknown
                    </p>
                    <p>
                        Request p95 (ms) {total.p95_ms ?? "unknown"} across{" "}
                        {total.timed_requests} timed requests
                    </p>
                    {report.quality && (
                        <p>
                            Requirement checks {report.quality.checks} ·
                            Findings {report.quality.findings} · Checks with
                            gaps {report.quality.incomplete}
                        </p>
                    )}
                    {total.attempts > 0 && <h4>Attempt outcomes</h4>}
                    {Object.entries(total.outcomes).map(([state, n]) => (
                        <span key={state}>
                            {state} {n}{" "}
                        </span>
                    ))}
                    {report.items.length > 0 && (
                        <table className="project-trace-table">
                            <caption>Daily activity</caption>
                            <thead>
                                <tr>
                                    {["Day", "Calls", "Tokens", "p95 ms"].map(
                                        (h) => (
                                            <th scope="col" key={h}>
                                                {h}
                                            </th>
                                        ),
                                    )}
                                </tr>
                            </thead>
                            <tbody>
                                {report.items.map((row) => (
                                    <tr key={row.day}>
                                        <th scope="row">{row.day}</th>
                                        <td>{row.usage.calls}</td>
                                        <td>
                                            {row.usage.known_tokens ??
                                                "unknown"}
                                        </td>
                                        <td>{row.p95_ms ?? "unknown"}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    )}
                    <details>
                        <summary>Metric definitions · cfw-v1</summary>
                        {Object.values(report.definitions).map((t) => (
                            <p key={t}>{t}</p>
                        ))}
                    </details>
                    {actions.includes("reports.export") && (
                        <button disabled={busy} onClick={() => run("export")}>
                            Export aggregates
                        </button>
                    )}
                    {!!report.links.length && (
                        <details>
                            <summary>Slowest retained requests</summary>
                            <ol>
                                {report.links.map((item) => (
                                    <li key={item.request}>
                                        {item.duration_ms ?? "unknown"} ms ·{" "}
                                        {item.request}
                                        <button
                                            onClick={() => trace(item.request)}
                                        >
                                            Flask Requests
                                        </button>
                                        {item.workflow && (
                                            <button
                                                onClick={() =>
                                                    tokens(item.workflow!)
                                                }
                                            >
                                                Token detail
                                            </button>
                                        )}
                                    </li>
                                ))}
                            </ol>
                        </details>
                    )}
                </>
            )}
            {reviewer && actions.includes("evaluation.review") && (
                <form
                    onChange={reset}
                    onSubmit={(e) => {
                        e.preventDefault();
                        run("evaluation", new FormData(e.currentTarget));
                    }}
                >
                    <fieldset disabled={busy}>
                        <label>
                            Approved evaluation ID
                            <input required name="id" pattern="[a-f0-9]{32}" />
                        </label>
                        <button>Compare builds</button>
                    </fieldset>
                </form>
            )}
            {evaluation && (
                <>
                    {" "}
                    {(["baseline", "candidate"] as const).map((key) => {
                        const build = evaluation[key];
                        return (
                            <p key={key}>
                                {key} · {build.build} · {build.checks.passed} of{" "}
                                {build.checks.total} recorded safety checks
                                passed · {build.missing_checks} missing
                            </p>
                        );
                    })}
                    <table className="project-trace-table">
                        <caption>Paired evaluation</caption>
                        <thead>
                            <tr>
                                <th scope="col">Cohort</th>
                                <th scope="col">Baseline</th>
                                <th scope="col">Candidate</th>
                            </tr>
                        </thead>
                        <tbody>
                            {evaluation.items.map((row) => (
                                <tr key={row.group}>
                                    <th scope="row">
                                        {row.group} ({row.paired} paired of{" "}
                                        {row.count})
                                    </th>
                                    <td>{score(row.baseline)}</td>
                                    <td>{score(row.candidate)}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </>
            )}
        </section>
    );
}
