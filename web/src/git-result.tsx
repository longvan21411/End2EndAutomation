import { useState } from "react";
import { type Api, errorText } from "./api";

type Reference = { agent: string; query: { offset: number; revision: string } };
type Entry = {
    path?: string;
    kind?: string;
    old_path?: string;
    mode_change?: string;
    additions?: number;
    deletions?: number;
    omitted?: string;
    patch_omitted?: boolean;
    symbols_limited?: boolean;
    before_symbols?: string[];
    after_symbols?: string[];
    conflict?: string;
    hunks?: {
        old_start: number;
        old_count: number;
        new_start: number;
        new_count: number;
        patch: string;
    }[];
    line_start?: number;
    line_end?: number;
    text?: string;
    definitions?: string[];
    imports?: string[];
    sha?: string;
    ref?: string;
    summary?: string;
    author?: string | null;
    committed_at?: string;
    line?: number;
    index?: string;
    worktree?: string;
    annotated?: boolean;
};
type Result = {
    changes?: Entry[];
    components?: Entry[];
    unknown?: Entry[];
    dependencies?: Entry[];
    tests?: string[];
    findings?: (Entry & { severity: string })[];
    checks?: string[];
    discussion?: string[];
    next_offset?: number | null;
    repository?: string;
    comparison?: string;
    base?: string;
    base_revision?: string;
    merge_base?: string;
    risk?: string;
    suggestion?: string;
    ref?: string;
    revision?: string;
    summary?: string;
    text?: string;
    items?: Entry[];
    warning?: string;
    remotes?: string[];
    operations?: string[];
    range?: string;
    paths?: string[];
};
function EntryRow({ item: r }: { item: Entry }) {
    return (
        <li>
            {r.line && <strong>Line {r.line} · </strong>}
            {r.ref && (
                <strong>
                    {r.ref}
                    {r.annotated ? " (annotated)" : ""} ·{" "}
                </strong>
            )}
            {r.old_path && r.old_path !== r.path && (
                <>
                    <code>{r.old_path}</code> →{" "}
                </>
            )}
            {r.path && (
                <code>
                    {r.path}
                    {r.kind === "directory" ? "/" : ""}
                </code>
            )}
            {r.hunks !== undefined || r.omitted || r.additions !== undefined ? (
                <>
                    <strong> · {r.kind}</strong>
                    {r.additions !== undefined && (
                        <>
                            {" "}
                            · +{r.additions} −{r.deletions}
                        </>
                    )}
                    {r.omitted && <span> · Content omitted ({r.omitted})</span>}
                    {r.mode_change && <div>File mode · {r.mode_change}</div>}
                    {r.conflict && <p>Three-way check · {r.conflict}</p>}
                    {!!r.before_symbols?.length && (
                        <div>
                            Before · <code>{r.before_symbols.join(", ")}</code>
                        </div>
                    )}
                    {!!r.after_symbols?.length && (
                        <div>
                            After · <code>{r.after_symbols.join(", ")}</code>
                        </div>
                    )}
                    {r.symbols_limited && <p>Limited symbol coverage</p>}
                    {r.hunks?.map((h, i) => (
                        <details key={i}>
                            <summary>
                                Patch · −{h.old_start},{h.old_count} +
                                {h.new_start},{h.new_count}
                            </summary>
                            <pre>{h.patch}</pre>
                        </details>
                    ))}
                    {r.patch_omitted && (
                        <p>Patch limit reached. Some hunks omitted.</p>
                    )}
                </>
            ) : null}
            {r.text !== undefined && (
                <>
                    <strong>
                        {" "}
                        · lines {r.line_start}–{r.line_end}
                    </strong>
                    {!!r.definitions?.length && (
                        <div>
                            Defines <code>{r.definitions.join(", ")}</code>
                        </div>
                    )}
                    {!!r.imports?.length && (
                        <div>
                            Observed imports <code>{r.imports.join(", ")}</code>
                        </div>
                    )}
                    <pre>{r.text}</pre>
                </>
            )}
            {r.index && (
                <span>
                    {" "}
                    · Index {r.index.trim() || "unchanged"} · Worktree{" "}
                    {r.worktree?.trim() || "unchanged"}
                </span>
            )}
            {r.sha && <code title={r.sha}>{r.sha.slice(0, 12)}</code>}
            {r.summary && <> · {r.summary}</>}
            {r.committed_at && (
                <div>
                    <small>
                        {r.author || "Author withheld"} ·{" "}
                        {new Date(r.committed_at).toLocaleString()}
                    </small>
                </div>
            )}
        </li>
    );
}
export function GitResult({
    api,
    reference,
}: {
    api: Api;
    reference: unknown;
}) {
    const { agent, query } = reference as Reference;
    const [data, setData] = useState<Result>();
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    async function load(offset: number) {
        setBusy(true);
        setData(undefined);
        setError("");
        try {
            setData(
                await api.request<Result>(
                    "/agents/" +
                        encodeURIComponent(agent) +
                        "/git/repositories/read",
                    "POST",
                    { ...query, offset },
                ),
            );
        } catch (e) {
            setError(errorText(e));
        } finally {
            setBusy(false);
        }
    }
    const { text, ...metadata } = data ?? {};
    return (
        <section className="git-result">
            <button disabled={busy} onClick={() => void load(query.offset)}>
                {busy ? "Checking access…" : "View Git result"}
            </button>
            {error && <p role="alert">{error}</p>}
            {data && (
                <>
                    {data.summary && data.items && (
                        <>
                            <p>{data.summary}</p>
                            <p>
                                {data.repository} · {data.ref} ·{" "}
                                <code>{data.revision}</code>
                            </p>
                        </>
                    )}
                    {data.warning && <p role="status">{data.warning}</p>}
                    {data.components && (
                        <>
                            <strong>Indexed components</strong>
                            {data.components.map((c) => (
                                <p key={c.path}>
                                    {c.path} · {c.definitions?.join(", ")}
                                </p>
                            ))}
                            {(
                                [
                                    ["Endpoint changes", data.changes],
                                    ["Direct dependencies", data.dependencies],
                                    ["Unresolved references", data.unknown],
                                ] as const
                            ).map(([label, entries]) =>
                                entries?.length ? (
                                    <section key={label}>
                                        <strong>{label}</strong>
                                        <ul>
                                            {entries.map((e, i) => (
                                                <EntryRow key={i} item={e} />
                                            ))}
                                        </ul>
                                    </section>
                                ) : null,
                            )}
                            {!!data.tests?.length && (
                                <p>Candidate tests · {data.tests.join(", ")}</p>
                            )}
                            <strong>Consumer paths</strong>
                        </>
                    )}
                    {data.checks && (
                        <p>
                            Checks · {data.checks.join(", ") || "Unavailable"}
                        </p>
                    )}
                    {data.discussion?.map((comment, i) => (
                        <blockquote key={i}>{comment}</blockquote>
                    ))}
                    {!!data.findings?.length && (
                        <>
                            <strong>Private findings</strong>
                            <ul>
                                {data.findings.map((f, i) => (
                                    <EntryRow
                                        key={i}
                                        item={{
                                            ...f,
                                            summary:
                                                f.severity + " · " + f.summary,
                                        }}
                                    />
                                ))}
                            </ul>
                        </>
                    )}
                    {data.comparison ? (
                        <>
                            <p>
                                Endpoint comparison · Base {data.base} ·{" "}
                                <code>{data.base_revision}</code>
                            </p>
                            {data.merge_base && (
                                <p>
                                    Common ancestor ·{" "}
                                    <code>{data.merge_base}</code>
                                </p>
                            )}
                            {data.risk && (
                                <p>
                                    <strong>Risk</strong> · {data.risk}
                                </p>
                            )}
                            {data.suggestion && (
                                <p>
                                    <strong>Suggested resolution</strong> ·{" "}
                                    {data.suggestion}
                                </p>
                            )}
                        </>
                    ) : (
                        data.range && <code>{data.range}</code>
                    )}
                    {data.items &&
                        (data.items.length ? (
                            <ul>
                                {data.items.map((r, i) => (
                                    <EntryRow key={i} item={r} />
                                ))}
                            </ul>
                        ) : (
                            <p>No matching entries.</p>
                        ))}
                    {data.paths?.map((path) => (
                        <div key={path}>
                            <code>{path}</code>
                        </div>
                    ))}
                    {data.remotes && (
                        <p>Remotes · {data.remotes.join(", ") || "None"}</p>
                    )}
                    {data.operations && (
                        <p>
                            Provider operations · {data.operations.join(", ")}
                        </p>
                    )}
                    {text !== undefined && <pre>{text}</pre>}
                    <details>
                        <summary>Revision and metadata</summary>
                        <pre>{JSON.stringify(metadata, null, 2)}</pre>
                    </details>
                    {data.next_offset != null && (
                        <button onClick={() => void load(data.next_offset!)}>
                            Next page
                        </button>
                    )}
                    <button onClick={() => setData(undefined)}>
                        Hide result
                    </button>
                </>
            )}
        </section>
    );
}
