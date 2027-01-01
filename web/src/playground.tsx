import { useEffect, useState } from "react";
import { FlaskConical, Play } from "lucide-react";
import { GitResult } from "./git-result";
import { SourceReference } from "./source-reference";
import { Trace } from "./agent-monitor";
import {
    type Citation,
    type Match,
    errorText,
    type Api,
    type Workflow,
} from "./api";

type Collection = {
    collection_id: string;
    revision: number;
    name: string;
    archived: boolean;
};
type Result = Workflow & {
    collection?: Omit<Collection, "archived"> & {
        eligible: number;
        matched: number;
        review_excluded: number;
        scope_excluded: number;
    };
    git_references?: unknown[];
    git_answer?: string;
    evidence: Match[];
    answer?: string;
    citations?: Citation[];
    elapsed_ms: number;
    configuration_version: string;
    failure?: string;
    usage: { provider: string; total: number | null; missing: number }[];
};

export function Playground({
    api,
    id,
    draft,
    research,
    creating = false,
    issue,
    blocked,
    onBusy,
    gitTarget,
}: {
    api: Api;
    id: string;
    draft?: object;
    research?: boolean;
    creating?: boolean;
    issue?: string;
    blocked?: boolean;
    gitTarget?: { repo: string; ref: string; revision: string };
    onBusy?: (running: boolean) => void;
}) {
    const [prompt, setPrompt] = useState("");
    const [open, setOpen] = useState(false);
    const [options, setOptions] = useState<Collection[]>([]);
    const [selected, select] = useState("");
    const [loadError, setLoadError] = useState("");
    useEffect(() => {
        if (!research) {
            select("");
            return;
        }
        if (!open) return;
        const controller = new AbortController();
        const scoped = api.scoped(controller.signal, () => setOptions([]));
        setLoadError("");
        scoped
            .list<Collection>("/research/collections")
            .then((rows) => {
                if (!controller.signal.aborted)
                    setOptions(rows.filter((row) => !row.archived));
            })
            .catch((e) => {
                if (!controller.signal.aborted) setLoadError(errorText(e));
            });
        return () => controller.abort();
    }, [api, open, research]);
    const chosen =
        research &&
        options.find((c) => c.collection_id + ":" + c.revision === selected);
    const collection = chosen
        ? { collection_id: chosen.collection_id, revision: chosen.revision }
        : undefined;
    const stale = research && !!selected && !collection;
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [last, setLast] = useState<{ run: Result; configuration: string }>();
    const configuration = JSON.stringify({
        agent_id: id,
        draft,
        creating,
        gitTarget,
        collection,
    });
    const message = gitTarget
        ? prompt.trim() +
          " repo=" +
          gitTarget.repo +
          " ref=" +
          gitTarget.ref +
          " revision=" +
          gitTarget.revision
        : prompt.trim();
    async function test() {
        if (busy || blocked || issue || !prompt.trim()) return;
        setBusy(true);
        onBusy?.(true);
        setError("");
        setLast(undefined);
        try {
            if (gitTarget && !message.startsWith("/git "))
                throw Error("Enter a read-only /git command.");
            const result = await api.request<Result>(
                "/agents/playground",
                "POST",
                {
                    agent_id: id,
                    draft,
                    creating,
                    prompt: message,
                    collection,
                },
                crypto.randomUUID(),
            );
            setLast({
                run: {
                    ...result,
                    agent_id: id,
                    playground: true,
                    prompt: message,
                },
                configuration,
            });
        } catch (e) {
            setError(errorText(e));
        } finally {
            setBusy(false);
            onBusy?.(false);
        }
    }
    const run = last?.run;
    return (
        <details
            className="playground"
            onToggle={(e) => {
                if (e.target === e.currentTarget) setOpen(e.currentTarget.open);
            }}
        >
            <summary>
                <FlaskConical size={17} /> Playground ·{" "}
                {draft ? "Test draft" : "Test saved configuration"}
            </summary>
            <p>
                Each test starts an isolated conversation. The system saves the
                prompt, result and logs. Real model and embedding calls count
                toward usage. Testing leaves Chat and published settings
                unchanged.
            </p>
            {research && (
                <label>
                    Test collection
                    <select
                        value={selected}
                        disabled={busy}
                        onChange={(e) => select(e.target.value)}
                    >
                        <option value="">Draft documents</option>
                        {stale && (
                            <option value={selected} disabled>
                                Collection changed
                            </option>
                        )}
                        {options.map((c) => (
                            <option
                                key={c.collection_id}
                                value={c.collection_id + ":" + c.revision}
                            >
                                {c.name} · revision {c.revision} only
                            </option>
                        ))}
                    </select>
                </label>
            )}
            {research && loadError && <p role="alert">{loadError}</p>}
            <label>
                Test prompt
                <textarea
                    rows={3}
                    maxLength={8000}
                    disabled={busy}
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    placeholder="Ask a question to test this agent"
                />
            </label>
            {issue && <p className="evidence-note">{issue}</p>}
            <button
                type="button"
                className="primary"
                disabled={busy || blocked || stale || !!issue || !prompt.trim()}
                onClick={test}
            >
                <Play size={15} />
                {busy ? "Running test…" : "Run test"}
            </button>
            {error && <p role="alert">{error}</p>}
            {run && (
                <section
                    className="agent-monitor"
                    aria-label="Playground result"
                >
                    <h3>Test result · {run.status}</h3>
                    {run.collection && (
                        <div aria-label="Collection diagnostics" role="group">
                            <strong>
                                {run.collection.name} · revision{" "}
                                {run.collection.revision}
                            </strong>
                            <p>
                                {run.collection.matched} of{" "}
                                {run.collection.eligible} eligible documents
                                matched
                            </p>
                            <small>
                                Excluded by review{" "}
                                {run.collection.review_excluded} · Outside draft
                                scope {run.collection.scope_excluded}
                            </small>
                        </div>
                    )}
                    {last.configuration !== configuration && (
                        <p className="evidence-note">
                            Configuration changed since this run. Test again to
                            evaluate the current draft.
                        </p>
                    )}
                    <small>
                        Version {run.configuration_version.slice(0, 8)} ·{" "}
                        {run.elapsed_ms.toLocaleString()} ms elapsed
                    </small>
                    {run.failure && <p role="alert">{run.failure}</p>}
                    <div className="skill-list">
                        {!run.usage.length && (
                            <small>No model or embedding calls recorded.</small>
                        )}
                        {run.usage.map((row) => (
                            <code key={row.provider}>
                                {row.provider} ·{" "}
                                {row.total === null
                                    ? "Usage unavailable"
                                    : row.total.toLocaleString() + " tokens"}
                                {row.missing > 0 && row.total !== null
                                    ? " (partial)"
                                    : ""}
                            </code>
                        ))}
                    </div>
                    {run.collection && run.answer && (
                        <section aria-label="Collection answer">
                            <p>{run.answer}</p>
                            {run.citations?.length ? (
                                run.citations.map((c) => (
                                    <div key={c.reference}>
                                        [{c.reference}]{" "}
                                        <SourceReference citation={c} />
                                    </div>
                                ))
                            ) : (
                                <small>No supporting citation.</small>
                            )}
                        </section>
                    )}
                    {run.evidence.length > 0 && (
                        <details className="source-preview">
                            <summary>
                                Retrieved document excerpts (
                                {run.evidence.length})
                            </summary>
                            {run.evidence.map((hit, i) => (
                                <blockquote key={i}>
                                    <strong>
                                        <SourceReference
                                            citation={hit.citation}
                                        />
                                    </strong>
                                    <p>{hit.excerpt}</p>
                                </blockquote>
                            ))}
                        </details>
                    )}
                    {run.git_answer && <p>{run.git_answer}</p>}
                    {run.git_references?.map((r, i) => (
                        <GitResult key={i} api={api} reference={r} />
                    ))}
                    <Trace api={api} run={run} />
                </section>
            )}
        </details>
    );
}
