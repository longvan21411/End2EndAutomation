import { ProjectImpact } from "./project-impact";
import { ProjectBuilds } from "./project-builds";
import { ProjectExperience } from "./project-experience";
import { ProjectCode } from "./project-code";
import { useState } from "react";
import { GitResult } from "./git-result";
import type { Workspace } from "./project-knowledge";

const skills = {
    file: "git_file_read",
    history: "git_commit_history",
    compare: "git_diff_analysis",
    symbol: "git_symbol_search",
};
type Repo = {
    repository_id: string;
    name: string;
    refs: string[];
    paths: string[];
    grants: string[];
    branch: string;
};
type Pin = { path: string; commit: string };
type Row = {
    change_id?: string;
    committed_at?: string;
    before?: Pin;
    after?: Pin;
    kind?: string;
    text?: string;
    line_start?: number;
    line_end?: number;
    definitions?: string[];
};
type Result = {
    commit: string;
    base_commit?: string;
    index: string;
    items: Row[];
};
export function ProjectGit({ api, base, version, actions }: Workspace) {
    const [repos, setRepos] = useState<Repo[]>([]);
    const [repo, choose] = useState<Repo>();
    const [ref, setRef] = useState("");
    const [path, setPath] = useState("");
    const [operation, setOperation] = useState("");
    const [result, show] = useState<Result>();
    const [note, tell] = useState("");
    const [busy, wait] = useState(false);
    const native = base.slice(0, -"/expert".length);
    const allowed = (r: Repo) =>
        Object.keys(skills).filter((k) =>
            r.grants.includes(skills[k as keyof typeof skills]),
        );
    function select(r: Repo | undefined) {
        choose(r);
        setRef(r?.branch || "");
        setOperation(r ? allowed(r)[0] : "");
        setPath("");
        show(undefined);
    }
    async function load() {
        select(undefined);
        setRepos([]);
        wait(true);
        tell("");
        try {
            const rows = (
                await api.list<Repo>(native + "/git/repositories")
            ).filter((r) => allowed(r).length);
            setRepos(rows);
            select(rows[0]);
            if (!rows.length) tell("No assigned repository reads.");
        } catch {
            tell("Repository access unavailable.");
        } finally {
            wait(false);
        }
    }
    async function inspect(form: FormData, refresh: boolean) {
        if (!repo) return;
        wait(true);
        tell("");
        show(undefined);
        try {
            const { result: data, gaps } = await api.request<{
                result: Result;
                gaps: string[];
            }>(base + "/repository/evidence", "POST", {
                configuration_version: version,
                repository_id: repo.repository_id,
                ref,
                path,
                operation,
                ...(refresh
                    ? {}
                    : {
                          commit: result?.commit,
                          base_commit: result?.base_commit,
                      }),
                ...(operation === "compare" ? { base: form.get("base") } : {}),
                ...(operation === "symbol" ? { query: form.get("query") } : {}),
                ...(operation === "file"
                    ? {
                          start: Number(form.get("start")),
                          limit: Number(form.get("limit")),
                      }
                    : {}),
            });
            show(data);
            tell(gaps.join(" "));
        } catch {
            tell(
                "Evidence unavailable. Check access, path and index, then refresh the commit.",
            );
        } finally {
            wait(false);
        }
    }
    return (
        <section
            id="project-repository"
            tabIndex={-1}
            aria-label="Repository evidence"
        >
            <h3>Repository evidence</h3>
            <button disabled={busy} onClick={load}>
                Load assigned repositories
            </button>
            {repo && (
                <form
                    onChange={() => {
                        show(undefined);
                        tell("");
                    }}
                    onSubmit={(e) => {
                        e.preventDefault();
                        const submit = e.nativeEvent as SubmitEvent;
                        inspect(
                            new FormData(e.currentTarget),
                            submit.submitter?.getAttribute("value") ===
                                "refresh",
                        );
                    }}
                >
                    <fieldset disabled={busy}>
                        <label>
                            Repository
                            <select
                                value={repo.repository_id}
                                onChange={(e) =>
                                    select(
                                        repos.find(
                                            (r) =>
                                                r.repository_id ===
                                                e.target.value,
                                        ),
                                    )
                                }
                            >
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
                        <label>
                            Approved ref
                            <select
                                value={ref}
                                onChange={(e) => setRef(e.target.value)}
                            >
                                {repo.refs.map((r) => (
                                    <option key={r}>{r}</option>
                                ))}
                            </select>
                        </label>
                        <label>
                            Read operation
                            <select
                                value={operation}
                                onChange={(e) => setOperation(e.target.value)}
                            >
                                {allowed(repo).map((k) => (
                                    <option key={k}>{k}</option>
                                ))}
                            </select>
                        </label>
                        <label>
                            File path
                            <input
                                required
                                value={path}
                                onChange={(e) => setPath(e.target.value)}
                                placeholder={repo.paths.join(", ")}
                            />
                        </label>
                        {operation === "file" && (
                            <>
                                <label>
                                    First line
                                    <input
                                        type="number"
                                        min="1"
                                        required
                                        name="start"
                                        defaultValue={1}
                                    />
                                </label>
                                <label>
                                    Lines
                                    <input
                                        type="number"
                                        required
                                        min="1"
                                        max="100"
                                        name="limit"
                                        defaultValue={20}
                                    />
                                </label>
                            </>
                        )}
                        {operation === "compare" && (
                            <label>
                                Base ref
                                <select name="base" required>
                                    <option value="">Select base</option>
                                    {repo.refs
                                        .filter((r) => r !== ref)
                                        .map((r) => (
                                            <option key={r}>{r}</option>
                                        ))}
                                </select>
                            </label>
                        )}
                        {operation === "symbol" && (
                            <label>
                                Symbol
                                <input name="query" required />
                            </label>
                        )}
                        <button type="submit" value="refresh">
                            Refresh commit
                        </button>
                        {result && (
                            <button type="submit">Verify pinned commit</button>
                        )}
                    </fieldset>
                </form>
            )}
            {repo &&
                actions.includes("impact.read") &&
                repo.refs.length > 1 && (
                    <ProjectImpact
                        key={"impact" + repo.repository_id + ref}
                        {...{ api, base, version, actions, repo, head: ref }}
                    />
                )}
            {repo && actions.includes("builds.read") && (
                <ProjectBuilds
                    key={"build" + repo.repository_id + ref}
                    api={api}
                    base={base}
                    version={version}
                    actions={actions}
                    snapshot={{ repository_id: repo.repository_id, ref }}
                />
            )}
            {repo && actions.includes("experience.read") && (
                <ProjectExperience
                    key={"ui" + repo.repository_id + ref}
                    api={api}
                    base={base}
                    version={version}
                    actions={actions}
                    snapshot={{ repository_id: repo.repository_id, ref }}
                />
            )}
            {repo && actions.includes("code.read") && (
                <ProjectCode
                    key={repo.repository_id + ref}
                    api={api}
                    base={base}
                    version={version}
                    snapshot={{ repository_id: repo.repository_id, ref }}
                    actions={actions}
                />
            )}
            <p role="status">{note}</p>
            {repo && result && (
                <>
                    <p>
                        Pinned commit · <code>{result.commit}</code>
                    </p>
                    <p>Index · {result.index}</p>
                    {result.base_commit && (
                        <p>
                            Base commit · <code>{result.base_commit}</code>
                        </p>
                    )}
                    {result.items.map((r, i) => (
                        <article key={i}>
                            {r.change_id && (
                                <p>
                                    {r.change_id} · {r.committed_at}
                                </p>
                            )}
                            {r.kind && (
                                <p>
                                    {r.kind} ·{" "}
                                    {[r.before?.path, r.after?.path]
                                        .filter(Boolean)
                                        .join(" → ")}
                                </p>
                            )}
                            {r.line_start !== undefined && (
                                <p>
                                    {path} · Lines {r.line_start}–{r.line_end}
                                </p>
                            )}
                            {r.text && <pre>{r.text}</pre>}
                            {r.definitions?.join(", ")}
                        </article>
                    ))}
                    {repo.grants.includes(skills.history) && (
                        <>
                            <a href="#native-project-history">Native history</a>
                            <div id="native-project-history" tabIndex={-1}>
                                <GitResult
                                    api={api}
                                    reference={{
                                        agent: native.split("/").pop(),
                                        query: {
                                            repo: repo.repository_id,
                                            skill: skills.history,
                                            path,
                                            ref,
                                            revision: result.commit,
                                            offset: 0,
                                        },
                                    }}
                                />
                            </div>
                        </>
                    )}
                </>
            )}
        </section>
    );
}
