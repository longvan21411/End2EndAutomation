import { useState } from "react";
import { SourceLine, type Snapshot } from "./project-code";
import type { Workspace } from "./project-knowledge";
type Contract = {
    source: string;
    category: string;
    active: boolean;
    document_id: string;
    revision: number;
    document_revision: number;
};
type Repo = {
    repository_id: string;
    name: string;
    refs: string[];
    branch: string;
};
type Comparison = {
    documented: Record<string, unknown>;
    match: string;
    contract: { source: string; revision: number; operation_index: number };
    snapshot: Snapshot | null;
    items: {
        kind: string;
        location: { path: string; line: number };
        fields: Record<string, unknown>;
        differences: string[];
        unknown: string[];
    }[];
};

function Fields({ values }: { values: Record<string, unknown> }) {
    return (
        <dl>
            {Object.entries(values).map(([name, value]) => (
                <div key={name}>
                    <dt>{name.replaceAll("_", " ")}</dt>
                    <dd>
                        {typeof value === "object" && value !== null
                            ? JSON.stringify(value)
                            : String(value ?? "Unknown")}
                    </dd>
                </div>
            ))}
        </dl>
    );
}

export function ProjectInterfaces({ api, base, version, actions }: Workspace) {
    const [docs, setDocs] = useState<Contract[]>([]);
    const [repos, setRepos] = useState<Repo[]>([]);
    const [repo, choose] = useState<Repo>();
    const [data, show] = useState<Comparison>();
    const [note, tell] = useState("");
    const [busy, wait] = useState(false);

    async function load() {
        wait(true);
        show(undefined);
        tell("");
        setDocs([]);
        setRepos([]);
        choose(undefined);
        try {
            const { result } = await api.request<{
                result: { items: Contract[]; truncated: boolean };
            }>(base + "/sources?configuration_version=" + version);
            const active = result.items.filter(
                (row) => row.category === "api" && row.active,
            );
            setDocs(active);
            if (!active.length)
                tell("No active API contracts in the available sources.");
            else if (result.truncated)
                tell("Showing contracts in the first 100 sources.");
            if (actions.includes("repository.read")) {
                const path =
                    base.slice(0, -"/expert".length) + "/git/repositories";
                setRepos(await api.list<Repo>(path).catch(() => []));
            }
        } catch {
            tell("Contract list unavailable. Check source permissions.");
        } finally {
            wait(false);
        }
    }

    async function compare(form: FormData) {
        wait(true);
        show(undefined);
        tell("");
        const doc = docs[Number(form.get("contract"))];
        try {
            const response = await api.request<{
                result: Comparison;
                gaps: string[];
            }>(base + "/interfaces/compare", "POST", {
                configuration_version: version,
                operation_id: form.get("operation"),
                contract: {
                    document_id: doc.document_id,
                    binding_revision: doc.revision,
                },
                snapshot: repo
                    ? {
                          repository_id: repo.repository_id,
                          ref: form.get("ref"),
                          commit: form.get("commit") || undefined,
                      }
                    : undefined,
            });
            show(response.result);
            tell(response.gaps.join(" · "));
        } catch {
            tell(
                "Comparison unavailable. Reload contracts and check the operation ID, schema, revision and access.",
            );
        } finally {
            wait(false);
        }
    }
    return (
        <section
            id="project-interfaces"
            tabIndex={-1}
            aria-label="API contracts"
        >
            <h3>API contracts</h3>
            <button disabled={busy} onClick={load}>
                Load contracts
            </button>
            {docs.length > 0 && (
                <form
                    onSubmit={(e) => {
                        e.preventDefault();
                        compare(new FormData(e.currentTarget));
                    }}
                    onChange={() => {
                        show(undefined);
                        tell("");
                    }}
                >
                    <fieldset disabled={busy}>
                        <label>
                            Contract edition
                            <select name="contract">
                                {docs.map((doc, i) => (
                                    <option key={doc.document_id} value={i}>
                                        {doc.source} · revision{" "}
                                        {doc.document_revision}
                                    </option>
                                ))}
                            </select>
                        </label>
                        <label>
                            Operation ID
                            <input required name="operation" maxLength={80} />
                        </label>
                        <label>
                            Implementation
                            <select
                                value={repo?.repository_id ?? ""}
                                onChange={(e) =>
                                    choose(
                                        repos.find(
                                            (r) =>
                                                r.repository_id ===
                                                e.target.value,
                                        ),
                                    )
                                }
                            >
                                <option value="">Documentation only</option>
                                {repos.map((r) => (
                                    <option
                                        key={r.repository_id}
                                        value={r.repository_id}
                                    >
                                        {r.name}
                                    </option>
                                ))}
                            </select>
                        </label>
                        {repo && (
                            <label>
                                Implementation ref
                                <select
                                    key={repo.repository_id}
                                    name="ref"
                                    defaultValue={repo.branch}
                                >
                                    {repo.refs.map((ref) => (
                                        <option key={ref}>{ref}</option>
                                    ))}
                                </select>
                            </label>
                        )}
                        {repo && (
                            <label>
                                Expected commit (optional)
                                <input name="commit" pattern="[a-f0-9]{40}" />
                            </label>
                        )}
                        <button>Inspect operation</button>
                    </fieldset>
                </form>
            )}
            <p role="status">{busy ? "Reading evidence…" : note}</p>
            {data && (
                <>
                    <h4>
                        {data.match.replaceAll("_", " ")} · No runtime
                        observation
                    </h4>
                    {data.snapshot && <code>{data.snapshot.commit}</code>}
                    <div className="interface-comparison">
                        <article>
                            <strong>Documented</strong>
                            <p>
                                {data.contract.source} · revision{" "}
                                {data.contract.revision} · entry{" "}
                                {data.contract.operation_index + 1}
                            </p>
                            <Fields values={data.documented} />
                        </article>
                        <div>
                            {data.items.map((row, i) => (
                                <article key={i}>
                                    <strong>Static {row.kind}</strong>{" "}
                                    {data.snapshot && (
                                        <SourceLine
                                            api={api}
                                            base={base}
                                            version={version}
                                            snapshot={data.snapshot}
                                            path={row.location.path}
                                            line={row.location.line}
                                        />
                                    )}
                                    <Fields values={row.fields} />
                                    {row.differences.map((d) => (
                                        <p key={d}>
                                            <strong>{d}</strong>
                                        </p>
                                    ))}
                                    {row.unknown.map((u) => (
                                        <p key={u}>{u}</p>
                                    ))}
                                </article>
                            ))}
                        </div>
                    </div>
                </>
            )}
        </section>
    );
}
