import { useState } from "react";
import type { RecordData } from "./explorer";

export function VectorPlot({ vector }: { vector: number[] }) {
    const max = Math.max(0.00001, ...vector.map(Math.abs));
    return (
        <figure>
            <figcaption>
                Embedding · {vector.length} dimensions · ±{max.toFixed(3)}
            </figcaption>
            <svg
                viewBox={"0 0 " + vector.length + " 90"}
                aria-label="Embedding components"
                role="img"
            >
                {vector.map((x, i) => (
                    <rect
                        key={i}
                        x={i}
                        width={0.9}
                        y={45 - (Math.max(0, x) * 44) / max}
                        height={(Math.abs(x) * 44) / max}
                        fill={x > 0 ? "var(--accent)" : "#d97746"}
                    >
                        <title>{i + " · " + x}</title>
                    </rect>
                ))}
            </svg>
        </figure>
    );
}

export function Charts({
    rows,
    fields,
}: {
    rows: RecordData[];
    fields: string[];
}) {
    const [field, choose] = useState(
        fields.find((f) =>
            [
                "role",
                "status",
                "scope",
                "source",
                "outcome",
                "kind",
                "level",
                "type",
            ].includes(f),
        ) || fields[0],
    );
    const vectors = rows.filter((r) => Array.isArray(r.embedding));
    const [kind, set] = useState(vectors.length ? "Scatter" : "Bar");
    if (!rows.length) return <p>No records on this page to chart.</p>;
    const groups = new Map<string, number>();
    const values = rows
        .map((r) => r[field])
        .filter((v): v is number => typeof v === "number");
    const min = Math.min(...values),
        step = (Math.max(...values) - min) / 8 || 1;
    for (const r of rows) {
        const v = r[field];
        if (kind === "Histogram" && typeof v !== "number") continue;
        const label =
            kind === "Histogram"
                ? String(
                      +(
                          min +
                          Math.min(7, Math.floor((Number(v) - min) / step)) *
                              step
                      ).toFixed(3),
                  )
                : typeof v === "object"
                  ? JSON.stringify(v)
                  : String(v);
        groups.set(label, 1 + (groups.get(label) || 0));
    }
    const entries = [...groups.entries()];
    if (kind === "Line")
        entries.sort(([a], [b]) =>
            a.localeCompare(b, undefined, { numeric: true }),
        );
    const max = Math.max(...groups.values());
    let offset = 0;
    const points = vectors.map((r) => (r.embedding as number[]).slice(0, 2));
    const scale = Math.max(0.00001, ...points.flat().map(Math.abs));
    return (
        <>
            <div className="ex-bar">
                <strong>Current page · {rows.length} records</strong>
                <select
                    aria-label="Chart type"
                    value={kind}
                    onChange={(e) => set(e.target.value)}
                >
                    {[
                        "Bar",
                        "Pie",
                        "Line",
                        "Histogram",
                        ...(fields.includes("vector_id") ? ["Scatter"] : []),
                    ].map((k) => (
                        <option key={k}>{k}</option>
                    ))}
                </select>
                {kind !== "Scatter" && (
                    <select
                        aria-label="Group by column"
                        value={field}
                        onChange={(e) => choose(e.target.value)}
                    >
                        {fields.map((f) => (
                            <option key={f}>{f}</option>
                        ))}
                    </select>
                )}
            </div>
            {kind === "Scatter" ? (
                <figure>
                    <figcaption>
                        Embedding dimensions 1 and 2 · hover for vector IDs
                    </figcaption>
                    <svg
                        role="img"
                        aria-label="Embedding scatter plot"
                        viewBox="0 0 300 200"
                    >
                        <path d="M150 0V200M0 100H300" stroke="var(--edge)" />
                        {points.map(([x, y], i) => (
                            <circle
                                key={i}
                                cx={150 + (140 * x) / scale}
                                cy={100 - (90 * y) / scale}
                                r="3"
                                fill="var(--accent)"
                            >
                                <title>{String(vectors[i].vector_id)}</title>
                            </circle>
                        ))}
                    </svg>
                </figure>
            ) : (
                <>
                    {kind === "Histogram" && (
                        <p>
                            {values.length
                                ? "Counts by bin lower bound · width " +
                                  step.toPrecision(3)
                                : "Select a numeric column."}
                        </p>
                    )}
                    {kind === "Pie" && (
                        <svg
                            role="img"
                            aria-label="Record proportions"
                            viewBox="0 0 110 110"
                        >
                            {entries.map(([k, n], i) => {
                                const a = offset;
                                offset += (100 * n) / rows.length;
                                return (
                                    <circle
                                        key={k}
                                        cx="55"
                                        cy="55"
                                        r="37"
                                        fill="none"
                                        pathLength="100"
                                        stroke={
                                            "hsl(" + i * 137.5 + " 65% 54%)"
                                        }
                                        strokeWidth="24"
                                        strokeDasharray={offset - a + " 100"}
                                        strokeDashoffset={-a}
                                    >
                                        <title>{k + " · " + n}</title>
                                    </circle>
                                );
                            })}
                        </svg>
                    )}
                    {kind === "Line" && (
                        <svg
                            role="img"
                            aria-label="Count by sorted value"
                            viewBox="0 0 400 130"
                        >
                            <polyline
                                fill="none"
                                stroke="var(--accent)"
                                strokeWidth="2"
                                points={entries
                                    .map(([, n], i) =>
                                        [
                                            5 +
                                                (390 * i) /
                                                    Math.max(
                                                        1,
                                                        entries.length - 1,
                                                    ),
                                            125 - (120 * n) / max,
                                        ].join(","),
                                    )
                                    .join(" ")}
                            />
                            {entries.map(([k, n], i) => (
                                <circle
                                    key={k}
                                    cx={
                                        5 +
                                        (390 * i) /
                                            Math.max(1, entries.length - 1)
                                    }
                                    cy={125 - (120 * n) / max}
                                    r="3"
                                    fill="var(--accent)"
                                >
                                    <title>{k + " · " + n}</title>
                                </circle>
                            ))}
                        </svg>
                    )}
                    {entries.map(([k, n], i) => (
                        <div key={k} className="ex-field">
                            <span title={k}>{k.slice(0, 60)}</span>
                            <div>
                                <div
                                    style={{
                                        height: 10,
                                        borderRadius: 6,
                                        width: (100 * n) / max + "%",
                                        background:
                                            kind === "Pie"
                                                ? "hsl(" +
                                                  i * 137.5 +
                                                  " 65% 54%)"
                                                : "var(--accent)",
                                    }}
                                />
                            </div>
                            <strong>{n}</strong>
                        </div>
                    ))}
                </>
            )}
        </>
    );
}
