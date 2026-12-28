import { useSystemRoles } from "./registry";

export type Metric = {
    provider: string;
    agent_role: string | null;
    model: string | null;
    day: string;
    hour: number;
    total: number | null;
    input: number | null;
    output: number | null;
    records: number;
    executions: number;
    workflows: number;
    workflow_tokens: number;
    measured_workflows: number;
    calls: number;
    measured: number;
    missing: number;
    historical: number;
};
export type Prompt = {
    workflow_id: string;
    prompt: string;
    total: number;
    provider: string;
};
export type Summary = {
    totals: Metric[];
    agents: Metric[];
    models: Metric[];
    days: Metric[];
    hours: Metric[];
    prompts: Prompt[];
};
export const num = (n?: number | null) =>
    n == null ? "—" : n.toLocaleString();
const colors = [
    "#4f69dd",
    "#089481",
    "#dd8c29",
    "#9662d4",
    "#d75d88",
    "#508cb6",
    "#8290a8",
];
function Donut({
    data,
    byModel,
    select,
}: {
    data: Metric[];
    byModel?: boolean;
    select: (v: string) => void;
}) {
    const { label } = useSystemRoles();
    const total = data.reduce((n, m) => n + (m.total ?? 0), 0);
    let start = 0;
    return (
        <div className="tk-donut">
            <svg viewBox="0 0 100 100" aria-hidden="true">
                <circle
                    cx="50"
                    cy="50"
                    r="39"
                    fill="none"
                    stroke="var(--edge)"
                    strokeWidth="13"
                />
                {data.map((m, i) => {
                    const part = (100 * (m.total ?? 0)) / (total || 1),
                        offset = start;
                    start += part;
                    return (
                        <circle
                            key={i}
                            cx="50"
                            cy="50"
                            r="39"
                            fill="none"
                            stroke={colors[i % colors.length]}
                            strokeWidth="13"
                            pathLength="100"
                            strokeDasharray={part + " 100"}
                            strokeDashoffset={-offset}
                            transform="rotate(-90 50 50)"
                        />
                    );
                })}
            </svg>
            <div>
                {data.map((m, i) => {
                    const v = byModel ? m.model : m.agent_role;
                    return (
                        <button
                            key={i}
                            disabled={!v}
                            onClick={() => v && select(v)}
                        >
                            <i
                                style={{
                                    background: colors[i % colors.length],
                                }}
                            />
                            {byModel ? v || "Unspecified" : label(v)}{" "}
                            <b>
                                {num(m.total)} ·{" "}
                                {total && m.total != null
                                    ? Math.round((100 * m.total) / total) + "%"
                                    : "—"}
                            </b>
                        </button>
                    );
                })}
                {!data.length && "No recorded calls"}
            </div>
        </div>
    );
}

function History({
    days,
    hours,
    select,
}: {
    days: Metric[];
    hours: Metric[];
    select: (v: string) => void;
}) {
    const max = Math.max(1, ...days.map((m) => m.total ?? 0));
    const peak = Math.max(1, ...hours.map((m) => m.total ?? 0));
    const x = (i: number) =>
        days.length === 1 ? 160 : 8 + (i * 304) / (days.length - 1);
    const y = (v: number | null) => 100 - (90 * (v ?? 0)) / max;
    return (
        <article>
            <h3>Daily usage</h3>
            {days.length ? (
                <>
                    <svg
                        className="tk-trend"
                        viewBox="0 0 320 110"
                        role="img"
                        aria-label="Token totals by active day"
                    >
                        {[10, 55, 100].map((n) => (
                            <path
                                key={n}
                                d={"M8 " + n + " H312"}
                                stroke="var(--edge)"
                            />
                        ))}
                        <polyline
                            fill="none"
                            stroke="var(--accent)"
                            strokeWidth="2"
                            points={days
                                .map((m, i) => x(i) + "," + y(m.total))
                                .join(" ")}
                        />
                        {days.map((m, i) => (
                            <circle
                                key={m.day}
                                cx={x(i)}
                                cy={y(m.total)}
                                r="3.5"
                                fill="var(--accent)"
                                onClick={() => select(m.day)}
                            >
                                <title>
                                    {m.day} · {num(m.total)}
                                </title>
                            </circle>
                        ))}
                    </svg>
                    <div className="split">
                        <small>{days[0].day}</small>
                        <select
                            aria-label="Inspect daily totals"
                            value=""
                            onChange={(e) => select(e.target.value)}
                        >
                            <option value="" disabled>
                                Inspect day
                            </option>
                            {days.map((m) => (
                                <option key={m.day} value={m.day}>
                                    {m.day} · {num(m.total)}
                                </option>
                            ))}
                        </select>
                        <small>{days.at(-1)?.day}</small>
                    </div>
                </>
            ) : (
                <p>No activity</p>
            )}
            <h4>Usage by hour · UTC</h4>
            <div className="tk-heat">
                {Array.from({ length: 24 }, (_, i) => {
                    const count = hours.find((h) => h.hour === i)?.total;
                    return (
                        <span
                            key={i}
                            title={i + ":00 UTC · " + num(count)}
                            style={{
                                background:
                                    "color-mix(in srgb,var(--accent) " +
                                    (count ? 15 + (85 * count) / peak : 0) +
                                    "%,var(--hover))",
                            }}
                        />
                    );
                })}
            </div>
            <div className="split">
                <small>00</small>
                <small>06</small>
                <small>12</small>
                <small>18</small>
                <small>23</small>
            </div>
        </article>
    );
}

export function Charts({
    data,
    provider,
    choose,
    detail,
    workflow,
    tab,
}: {
    data: Summary;
    provider: string;
    choose: (filter: Record<string, string>) => void;
    detail: (v: string) => void;
    workflow: (id: string) => void;
    tab: string;
}) {
    const { agents, label } = useSystemRoles();
    const match = (m: { provider: string }) => m.provider === provider;
    const s = data.totals.find(match);
    const roles = data.agents
        .filter(match)
        .sort((a, b) => (b.total ?? 0) - (a.total ?? 0));
    const models = data.models
        .filter(match)
        .filter((m) => m.model || m.total || m.missing);
    const prompts = data.prompts.filter(match);
    const best = roles.find((m) => m.agent_role && m.total);
    const max = Math.max(1, ...roles.map((m) => m.total ?? 0));
    const overview = tab === "Overview";
    const stats = [
        ["Recorded tokens", num(s?.total)],
        ["Input", num(s?.input)],
        ["Output", provider === "MiniLM" ? "N/A" : num(s?.output)],
        ["Workflows", num(s?.workflows ?? 0)],
        ["Agent steps", num(s?.executions ?? 0)],
        ["Call coverage", s?.calls ? s.measured + " / " + s.calls : "—"],
        ["Top agent", best ? label(best.agent_role) : "—"],
        [
            "Avg / workflow",
            s?.measured_workflows
                ? num(
                      Math.round(
                          (s.workflow_tokens ?? 0) / s.measured_workflows,
                      ),
                  )
                : "—",
        ],
    ];
    return (
        <section aria-label={provider + " summary"}>
            <h3>
                {provider}{" "}
                {provider === "MiniLM"
                    ? "· Local embeddings"
                    : "· Model inference"}
            </h3>
            {overview && (
                <>
                    <div className="tk-stats">
                        {stats.map(([k, v]) => (
                            <article key={k}>
                                <small>{k}</small>
                                <strong>{v}</strong>
                            </article>
                        ))}
                    </div>
                    <p>
                        {s
                            ? s.records +
                              " records · " +
                              s.missing +
                              " unavailable · " +
                              s.historical +
                              " historical"
                            : "No matching records"}{" "}
                        · Coverage counts measured calls out of observed calls.
                    </p>
                    <div className="tk-grid">
                        <History
                            days={data.days.filter(match)}
                            hours={data.hours.filter(match)}
                            select={(v) =>
                                choose({ range: "Custom", start: v, end: v })
                            }
                        />
                        <article>
                            <h3>Agent distribution</h3>
                            <Donut data={roles} select={detail} />
                        </article>
                    </div>
                    <article>
                        <h3>Agent comparison</h3>
                        <p>
                            <i /> Input <i className="tk-output" /> Output ·
                            Select a role to inspect
                        </p>
                        <div className="tk-table">
                            <table>
                                <thead>
                                    <tr>
                                        {[
                                            "Agent",
                                            "Steps",
                                            "Input",
                                            "Output",
                                            "Total",
                                            "Token mix",
                                            "",
                                        ].map((c) => (
                                            <th key={c}>{c}</th>
                                        ))}
                                    </tr>
                                </thead>
                                <tbody>
                                    {agents.map(([role, name]) => {
                                        const m = roles.find(
                                            (r) => r.agent_role === role,
                                        );
                                        return (
                                            <tr key={role}>
                                                <td>
                                                    <button
                                                        onClick={() =>
                                                            detail(role)
                                                        }
                                                    >
                                                        {name}
                                                    </button>
                                                </td>
                                                <td>{m?.executions ?? 0}</td>
                                                <td>{num(m?.input)}</td>
                                                <td>{num(m?.output)}</td>
                                                <td>
                                                    {num(m?.total)}
                                                    {m?.missing ? " *" : ""}
                                                </td>
                                                <td>
                                                    <div className="tk-bar">
                                                        <span
                                                            style={{
                                                                width:
                                                                    (100 *
                                                                        (m?.input ??
                                                                            0)) /
                                                                        max +
                                                                    "%",
                                                            }}
                                                        />
                                                        <span
                                                            className="tk-output"
                                                            style={{
                                                                width:
                                                                    (100 *
                                                                        (m?.output ??
                                                                            0)) /
                                                                        max +
                                                                    "%",
                                                            }}
                                                        />
                                                    </div>
                                                </td>
                                                <td>
                                                    <button
                                                        aria-label={
                                                            name + " details"
                                                        }
                                                        onClick={() =>
                                                            detail(role)
                                                        }
                                                    >
                                                        Details →
                                                    </button>
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                        <small>
                            0 means no tokens used. A dash means no matching
                            measurements. * Missing counts excluded.
                        </small>
                    </article>
                </>
            )}
            <div className="tk-grid">
                {(overview || tab === "Models") && (
                    <article>
                        <h3>Models</h3>
                        <Donut
                            byModel
                            data={models}
                            select={(model) => choose({ model })}
                        />
                        {models.map((m) => (
                            <p key={m.model}>
                                {m.model || "Unspecified"} · {m.calls} calls ·{" "}
                                {m.missing} unavailable
                            </p>
                        ))}
                    </article>
                )}
                {(overview || tab === "Prompts") && (
                    <article>
                        <h3>Top prompts by tokens</h3>
                        {prompts.length ? (
                            prompts.map((p) => (
                                <button
                                    className="tk-rank"
                                    key={p.workflow_id}
                                    onClick={() => workflow(p.workflow_id)}
                                >
                                    <span>{p.prompt}</span>
                                    <b>{num(p.total)}</b>
                                    <div className="tk-bar">
                                        <span
                                            style={{
                                                width:
                                                    (100 * p.total) /
                                                        prompts[0].total +
                                                    "%",
                                            }}
                                        />
                                    </div>
                                </button>
                            ))
                        ) : (
                            <p>No measured consumption</p>
                        )}
                    </article>
                )}
            </div>
        </section>
    );
}
