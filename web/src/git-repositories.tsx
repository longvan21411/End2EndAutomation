import { useEffect, useState } from "react";
import { errorText, type Api } from "./api";

import { GitActions } from "./git-actions";
type Repo = {
    repository_id: string;
    revision: number;
    name: string;
    provider: string;
    locator: string;
    credential: string;
    branch: string;
    refs: string[];
    paths: string[];
    subjects: string[];
    options: string[];
    operations: string[];
    grants: string[];
    writes: string[];
    write_grants: string[];
    changes?: {
        actor: string;
        revision: number;
        changed_at: string;
        policy: object;
    }[];
};
export function GitRepositories({
    api,
    id,
    admin,
    writes,
}: {
    api: Api;
    id: string;
    admin: boolean;
    writes: string[];
}) {
    const base = "/agents/" + id + "/git/repositories";
    const [rows, setRows] = useState<Repo[]>();
    const [edit, setEdit] = useState<Repo>();
    const [busy, setBusy] = useState(false);
    const [note, setNote] = useState("");
    const [error, setError] = useState("");
    const [tick, refresh] = useState(0);
    useEffect(() => {
        let active = true;
        api.list<Repo>(base)
            .then((r) => {
                if (active) setRows(r);
            })
            .catch((e) => {
                if (active) setError(errorText(e));
            });
        return () => {
            active = false;
        };
    }, [api, base, tick]);
    async function submit(data: FormData, save: boolean) {
        setBusy(true);
        setNote("");
        setError("");
        const list = (name: string) =>
            String(data.get(name))
                .split(",")
                .map((s) => s.trim());
        try {
            const result = await api.request<{
                operations: string[];
                sha: string;
            }>(base + (save ? "/save" : "/test"), "POST", {
                ...Object.fromEntries(data),
                repository_id: edit?.repository_id,
                revision: edit?.revision,
                refs: list("refs"),
                paths: list("paths"),
                subjects: list("subjects"),
                writes: data.getAll("writes"),
                options: data.getAll("options"),
            });
            setNote(
                (save ? "Saved" : "Connected without saving") +
                    " · " +
                    result.sha +
                    " · " +
                    result.operations.join(", "),
            );
            if (save) {
                setEdit(undefined);
                refresh((t) => t + 1);
            }
        } catch (e) {
            setError(errorText(e));
        } finally {
            setBusy(false);
        }
    }
    return (
        <section className="git-connections">
            <h3>Repositories · {id}</h3>
            <p>
                Read only by default · Auto-sync off. Access requires an
                assigned account, approved ref, path and skill.
            </p>
            {error && <p role="alert">{error}</p>}
            {note && <p role="status">{note}</p>}
            {!rows?.length && (
                <p>
                    {rows
                        ? "No assigned repositories."
                        : error
                          ? ""
                          : "Loading…"}
                </p>
            )}
            {rows?.map((r) => (
                <article className="skill-record" key={r.repository_id}>
                    <strong>
                        {r.name} · {r.provider} · v{r.revision}
                    </strong>
                    <p>
                        ID <code>{r.repository_id}</code>
                        <br />
                        Default {r.branch} · Refs {r.refs.join(", ")} · Paths{" "}
                        {r.paths.join(", ")}
                    </p>
                    <small>
                        {r.options.join(", ")} · Supports{" "}
                        {r.operations.join(", ")}
                    </small>
                    <p>
                        Assigned read skills ·{" "}
                        {r.grants.join(", ") ||
                            "None. Configure skills on an editable User Agent, then save its policy."}
                    </p>
                    {!!r.write_grants.length && (
                        <GitActions
                            key={r.revision}
                            api={api}
                            id={id}
                            repo={r}
                        />
                    )}
                    {admin && (
                        <>
                            <button disabled={busy} onClick={() => setEdit(r)}>
                                Edit policy
                            </button>
                            <details>
                                <summary>Policy history</summary>
                                {r.changes?.map((c) => (
                                    <p key={c.revision}>
                                        v{c.revision} · {c.changed_at} ·{" "}
                                        {c.actor}{" "}
                                        <code>{JSON.stringify(c.policy)}</code>
                                    </p>
                                ))}
                            </details>
                        </>
                    )}
                </article>
            ))}
            {admin && (
                <form
                    key={edit?.repository_id ?? "new"}
                    onInput={() => setNote("")}
                    onSubmit={(e) => {
                        e.preventDefault();
                        void submit(
                            new FormData(e.currentTarget),
                            (
                                e.nativeEvent as SubmitEvent
                            ).submitter?.getAttribute("value") === "save",
                        );
                    }}
                >
                    <h3>{edit ? "Update policy" : "Connect repository"}</h3>
                    <p>
                        Assigned User Agent · {id}. Use comma-separated lists.
                        Include your account and the default branch. Use
                        refs/tags/ for tags. Pull requests require GitHub or
                        GitLab and history access.
                    </p>
                    <fieldset disabled={busy}>
                        <label>
                            Provider
                            <select
                                name="provider"
                                defaultValue={edit?.provider}
                            >
                                {["local", "github", "gitlab"].map((p, i) => (
                                    <option
                                        key={p}
                                        value={p}
                                        disabled={!!edit && edit.provider !== p}
                                    >
                                        {
                                            [
                                                "Local",
                                                "GitHub Enterprise",
                                                "GitLab",
                                            ][i]
                                        }
                                    </option>
                                ))}
                            </select>
                        </label>
                        {(
                            [
                                ["name", "Repository name", ""],
                                ["locator", "Approved URL or local alias", ""],
                                [
                                    "credential",
                                    "Credential reference (remote only)",
                                    "",
                                ],
                                ["branch", "Default branch", "main"],
                                ["refs", "Allowed refs", "main"],
                                ["paths", "Allowed paths", "*"],
                                ["subjects", "Assigned accounts", ""],
                            ] as const
                        ).map(([k, title, d]) => (
                            <label key={k}>
                                {title}
                                <input
                                    name={k}
                                    required={k !== "credential"}
                                    readOnly={
                                        !!edit &&
                                        (k === "locator" || k === "credential")
                                    }
                                    defaultValue={String(edit?.[k] ?? d)}
                                />
                            </label>
                        ))}
                        <div className="agent-bar">
                            {[
                                "documentation",
                                "source",
                                "configuration",
                                "history",
                                "pull_requests",
                            ].map((o) => (
                                <label key={o}>
                                    <input
                                        type="checkbox"
                                        name="options"
                                        value={o}
                                        defaultChecked={edit?.options.includes(
                                            o,
                                        )}
                                    />
                                    {o.replace("_", " ")}
                                </label>
                            ))}
                        </div>
                        {!!writes.length && (
                            <fieldset>
                                <legend>Managed local operations</legend>
                                <p>
                                    Requires history, full path scope, a
                                    deployment writer grant and human approval.
                                    Local reviews also require pull requests.
                                </p>
                                {writes.map((w) => (
                                    <label key={w}>
                                        <input
                                            type="checkbox"
                                            name="writes"
                                            value={w}
                                            defaultChecked={edit?.writes.includes(
                                                w,
                                            )}
                                        />
                                        {w}
                                    </label>
                                ))}
                            </fieldset>
                        )}
                        <div className="agent-bar">
                            <button value="test">Test connection</button>
                            <button value="save">Save repository</button>
                            {edit && (
                                <button
                                    type="button"
                                    onClick={() => setEdit(undefined)}
                                >
                                    Cancel
                                </button>
                            )}
                        </div>
                    </fieldset>
                </form>
            )}
        </section>
    );
}
