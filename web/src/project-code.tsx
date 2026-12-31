import { useState } from "react";
import type { Workspace } from "./project-knowledge";

export type Snapshot = { repository_id: string; ref: string; commit?: string };
type Location = { path: string; line: number };
type Definition = {
    name: string;
    path: string;
    line_start: number;
    line_end: number;
    kind: string;
};
type Explanation = {
    snapshot: Snapshot;
    items: Definition[];
    observations: string[];
    consumers: (Location & { summary: string })[];
    dependencies: (Location & { summary: string })[];
    callers: Location[];
    design?: {
        id: string;
        responsibility: string;
        revision: number;
        interfaces: string[];
    };
};
type SourceProps = Pick<Workspace, "api" | "base" | "version"> & {
    snapshot: Snapshot;
};

export function SourceLine({
    api,
    base,
    version,
    snapshot,
    path,
    line,
}: SourceProps & Location) {
    const [preview, setPreview] = useState("");
    const [busy, wait] = useState(false);
    async function open() {
        setPreview("");
        wait(true);
        try {
            const { result } = await api.request<{
                result: { items: { text: string }[] };
            }>(base + "/repository/evidence", "POST", {
                configuration_version: version,
                ...snapshot,
                path,
                start: line,
                limit: 1,
                operation: "file",
            });
            setPreview(result.items[0].text);
        } catch {
            setPreview(
                "Pinned line unavailable. Check permissions or refresh the snapshot.",
            );
        } finally {
            wait(false);
        }
    }
    return (
        <>
            <button type="button" disabled={busy} onClick={open}>
                {path}:{line}
            </button>
            {preview && <pre tabIndex={0}>{preview}</pre>}
        </>
    );
}

export function ProjectCode({
    api,
    base,
    version,
    snapshot,
    actions,
}: Workspace & SourceProps) {
    const [data, show] = useState<Explanation>();
    const [notice, tell] = useState("");
    const [busy, wait] = useState(false);
    const [symbol, setSymbol] = useState("");
    const [path, setPath] = useState("");
    const [depth, setDepth] = useState("2");
    const [component, setComponent] = useState("");
    async function search(choice?: Definition) {
        wait(true);
        show(undefined);
        tell("");
        try {
            const response = await api.request<{
                result: Explanation;
                gaps: string[];
            }>(base + "/code/explain", "POST", {
                configuration_version: version,
                snapshot: choice ? data?.snapshot : snapshot,
                symbol: choice?.name ?? symbol,
                path: choice?.path ?? path,
                line: choice?.line_start,
                depth: Number(depth),
                component: component || undefined,
            });
            show(response.result);
            tell(response.gaps.join(" "));
        } catch {
            tell(
                "Source unavailable. Check permissions, the component and the current Git index.",
            );
        } finally {
            wait(false);
        }
    }
    const source = { api, base, version, snapshot: data?.snapshot ?? snapshot };
    return (
        <section aria-label="Source navigation">
            <h3>Source navigation</h3>
            <form
                onChange={() => {
                    show(undefined);
                    tell("");
                }}
                onSubmit={(e) => {
                    e.preventDefault();
                    search();
                }}
            >
                <fieldset disabled={busy}>
                    <label>
                        Symbol name
                        <input
                            value={symbol}
                            onChange={(e) => setSymbol(e.target.value)}
                        />
                    </label>
                    <label>
                        Limit to file
                        <input
                            value={path}
                            onChange={(e) => setPath(e.target.value)}
                        />
                    </label>
                    <label>
                        Consumer depth
                        <select
                            value={depth}
                            onChange={(e) => setDepth(e.target.value)}
                        >
                            {[1, 2, 3, 4].map((n) => (
                                <option key={n}>{n}</option>
                            ))}
                        </select>
                    </label>
                    {actions.includes("architecture.read") && (
                        <label>
                            Compare component ID
                            <input
                                value={component}
                                onChange={(e) => setComponent(e.target.value)}
                            />
                        </label>
                    )}
                    <button disabled={!symbol && !path}>Explain source</button>
                </fieldset>
            </form>
            <p role="status">{busy ? "Resolving definitions…" : notice}</p>
            {data && (
                <>
                    <h4>Static evidence</h4>
                    <code>{data.snapshot.commit}</code>
                    {data.items.map((d, i) => (
                        <p key={i}>
                            {data.items.length > 1 ? (
                                <button onClick={() => search(d)}>
                                    Choose {d.name} · {d.path}:{d.line_start}
                                </button>
                            ) : (
                                <>
                                    {d.name} ·{" "}
                                    <SourceLine
                                        {...source}
                                        path={d.path}
                                        line={d.line_start}
                                    />{" "}
                                    – {d.line_end}
                                </>
                            )}
                        </p>
                    ))}
                    {data.observations.map((s) => (
                        <p key={s}>{s}</p>
                    ))}
                    {data.design && (
                        <p>
                            Design · {data.design.id} · revision{" "}
                            {data.design.revision} ·{" "}
                            {data.design.responsibility} ·{" "}
                            {data.design.interfaces.join(", ")}
                        </p>
                    )}
                    {(["callers", "consumers", "dependencies"] as const).map(
                        (key) =>
                            data[key].length > 0 && (
                                <div key={key}>
                                    <h4>
                                        {key === "callers"
                                            ? "Possible callers"
                                            : key === "consumers"
                                              ? "Consumers"
                                              : "Dependencies"}
                                    </h4>
                                    <ul>
                                        {data[key].map((r, i) => (
                                            <li key={i}>
                                                {"summary" in r &&
                                                    String(r.summary)}{" "}
                                                <SourceLine
                                                    {...source}
                                                    path={r.path}
                                                    line={r.line}
                                                />
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            ),
                    )}
                </>
            )}
        </section>
    );
}
