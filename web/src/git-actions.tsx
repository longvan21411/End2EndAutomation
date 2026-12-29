import { useState } from "react";
import { errorText, type Api } from "./api";

type Action = {
    action_id: string;
    digest: string;
    status: string;
    request: {
        skill: string;
        branch: string;
        source: string;
        message: string;
        request_id?: string;
    };
};
type Review = {
    request_id: string;
    source: string;
    branch: string;
    head: string;
    revision: string;
    title: string;
    comments: string[];
};
type Preview = Action & {
    snapshot: Record<string, string>;
    patch: string;
    expires_at: string;
};
const risks: Record<string, string> = {
    git_stage:
        "Replaces your isolated staging snapshot. Stage another approved snapshot to replace it.",
    git_commit_create:
        "Adds a commit. Reversing it requires a separately approved revert.",
    git_branch_create:
        "Creates a persistent branch. Removal requires an operator.",
    git_merge:
        "Moves the branch ahead by one commit. Review the change before requesting a separate revert.",
    git_push:
        "Publishes one commit to the named mirror. Recovery requires a new corrective commit and separate push.",
    git_revert:
        "Adds a new inverse commit. Reverting again requires separate approval.",
    git_pr_create:
        "Publishes a pull request to local project review. Ask an operator to correct it.",
    git_pr_comment:
        "Publishes a permanent local review comment. Corrections require another approval.",
};
export function GitActions({
    api,
    id,
    repo,
}: {
    api: Api;
    id: string;
    repo: { repository_id: string; write_grants: string[]; refs: string[] };
}) {
    const base = "/agents/" + id + "/git/";
    const [skill, setSkill] = useState(repo.write_grants[0]);
    const [pending, setPending] = useState<Preview>();
    const [reviews, setReviews] = useState<Review[]>([]);
    const [history, setHistory] = useState<Action[]>([]);
    const [busy, setBusy] = useState(false);
    const [note, setNote] = useState("");
    async function run(fn: () => Promise<void>) {
        setBusy(true);
        setNote("");
        try {
            await fn();
        } catch (e) {
            setNote(errorText(e));
        } finally {
            setBusy(false);
        }
    }
    async function refresh() {
        const result = await api.request<{
            items: Action[];
            reviews: Review[];
        }>(base + "repositories/" + repo.repository_id + "/actions");
        setHistory(result.items);
        setReviews(result.reviews);
    }
    function decide(a: Action, choice: string) {
        void run(async () => {
            const result = await api.request<Action>(
                base + "actions/" + a.action_id,
                "POST",
                { digest: a.digest, choice },
            );
            setPending(undefined);
            setNote(a.request.skill + " · " + result.status);
            await refresh();
        });
    }
    return (
        <details>
            <summary>Managed Git actions</summary>
            {!pending ? (
                <form
                    onSubmit={(e) => {
                        e.preventDefault();
                        const data = Object.fromEntries(
                            new FormData(e.currentTarget),
                        );
                        void run(async () =>
                            setPending(
                                await api.request<Preview>(
                                    base + "actions",
                                    "POST",
                                    {
                                        ...data,
                                        skill,
                                        repository_id: repo.repository_id,
                                    },
                                ),
                            ),
                        );
                    }}
                >
                    <fieldset disabled={busy}>
                        <label>
                            Operation
                            <select
                                value={skill}
                                onChange={(e) => setSkill(e.target.value)}
                            >
                                {repo.write_grants.map((s) => (
                                    <option key={s}>{s}</option>
                                ))}
                            </select>
                        </label>
                        <label>
                            Managed branch
                            <select name="branch" required>
                                {repo.refs
                                    .filter((r) => r.startsWith("agent/"))
                                    .map((r) => (
                                        <option key={r}>{r}</option>
                                    ))}
                            </select>
                        </label>
                        {[
                            "git_branch_create",
                            "git_stage",
                            "git_merge",
                            "git_pr_create",
                            "git_pr_comment",
                        ].includes(skill) && (
                            <label>
                                Source branch
                                <select name="source">
                                    {repo.refs.map((r) => (
                                        <option key={r}>{r}</option>
                                    ))}
                                </select>
                            </label>
                        )}
                        {skill === "git_pr_comment" && (
                            <label>
                                Local request ID
                                <input required name="request_id" />
                            </label>
                        )}
                        {[
                            "git_commit_create",
                            "git_revert",
                            "git_pr_create",
                            "git_pr_comment",
                        ].includes(skill) && (
                            <label>
                                Message or title
                                <input
                                    required
                                    name="message"
                                    maxLength={180}
                                />
                            </label>
                        )}
                        <button>Preview operation</button>
                    </fieldset>
                </form>
            ) : (
                <section>
                    <h4>Review {pending.request.skill}</h4>
                    <p>{risks[pending.request.skill]}</p>
                    <p>Expires {pending.expires_at}</p>
                    <dl>
                        <dt>Target</dt>
                        <dd>
                            {pending.snapshot.mirror &&
                                pending.snapshot.mirror + " / "}
                            {pending.request.branch}
                        </dd>
                        <dt>Expected head</dt>
                        <dd>
                            <code>
                                {pending.request.skill === "git_branch_create"
                                    ? "New branch"
                                    : pending.snapshot.mirror_head ||
                                      pending.snapshot.head}
                            </code>
                        </dd>
                        {pending.snapshot.source && (
                            <>
                                <dt>Source</dt>
                                <dd>
                                    {pending.snapshot.source} ·{" "}
                                    <code>{pending.snapshot.revision}</code>
                                </dd>
                            </>
                        )}
                        {pending.snapshot.result && (
                            <>
                                <dt>After approval</dt>
                                <dd>
                                    <code>{pending.snapshot.result}</code>
                                </dd>
                            </>
                        )}
                        {pending.request.message && (
                            <>
                                <dt>Message</dt>
                                <dd>{pending.request.message}</dd>
                            </>
                        )}
                        {pending.request.request_id && (
                            <>
                                <dt>Local request</dt>
                                <dd>{pending.request.request_id}</dd>
                            </>
                        )}
                    </dl>
                    <details>
                        <summary>Exact payload and checks</summary>
                        <pre>{JSON.stringify(pending.request, null, 2)}</pre>
                        <pre>{JSON.stringify(pending.snapshot, null, 2)}</pre>
                    </details>
                    {pending.patch && <pre>{pending.patch}</pre>}
                    <button
                        disabled={busy}
                        onClick={() => decide(pending, "reject")}
                    >
                        Reject operation
                    </button>
                    <button
                        disabled={busy}
                        onClick={() => decide(pending, "approve")}
                    >
                        Approve this operation once
                    </button>
                    <button
                        disabled={busy}
                        onClick={() => setPending(undefined)}
                    >
                        Dismiss preview
                    </button>
                </section>
            )}
            {note && <p role="status">{note}</p>}
            <button disabled={busy} onClick={() => void run(refresh)}>
                Refresh my actions
            </button>
            {reviews.length > 0 && <h4>Local project reviews</h4>}
            {reviews.map((r) => (
                <article key={r.request_id}>
                    <strong>{r.title}</strong>
                    <p>
                        {r.source} ({r.revision}) → {r.branch} ({r.head})
                    </p>
                    <code>{r.request_id}</code>
                    {r.comments.map((c, i) => (
                        <p key={i}>{c}</p>
                    ))}
                </article>
            ))}
            {history.map((a) => (
                <article key={a.action_id}>
                    <strong>
                        {a.request.skill} · {a.status}
                    </strong>
                    <p>
                        {a.request.source} → {a.request.branch}{" "}
                        {a.request.message}
                    </p>
                    <code>{a.action_id}</code>
                    {["dispatching", "uncertain"].includes(a.status) && (
                        <button
                            disabled={busy}
                            onClick={() => decide(a, "reconcile")}
                        >
                            Verify without retry
                        </button>
                    )}
                </article>
            ))}
        </details>
    );
}
