import { useRef, useState } from "react";
import type { Scope } from "./project-tests";

type Task = {
    role: string;
    status: string;
    finding?: {
        decision?: string;
        evidence: { link?: string; commit?: string; path?: string }[];
        items?: { case: { key: string }; status: string }[];
    };
};
type Plan = {
    plan_id: string;
    digest: string;
    items: Task[];
    expires: string;
    deadline: string | null;
    cancelled: boolean;
    confirmed: boolean;
    limits: {
        seconds: number;
        attempts: number;
        parallel: number;
        tokens: number;
        model_calls: number;
    };
};
type Reply = { result: Plan; gaps: string[] };

export function ProjectPlan({
    api,
    base,
    version,
    actions,
    baseline,
    profile_revision,
}: Scope) {
    const [plan, set] = useState<Plan>();
    const [note, say] = useState("");
    const [busy, wait] = useState(false);
    const seq = useRef(0);
    const keys = useRef({ execute: "", cancel: "" });
    const project = base.split("/")[2];
    async function run(
        action: "preview" | "execute" | "cancel" | "progress",
        form?: FormData,
    ) {
        const ticket = ++seq.current;
        wait(true);
        say("");
        const config = { configuration_version: version };
        try {
            let reply: Reply;
            if (form) {
                set(undefined);
                const { session_id } = await api.request<{
                    session_id: string;
                }>("/sessions", "POST", {
                    agent_id: project,
                    title: "Baseline verification",
                });
                const scope = { ...config, baseline, profile_revision };
                const source = form.get("repository_id")
                    ? {
                          ...config,
                          operation: "file",
                          repository_id: form.get("repository_id"),
                          ref: form.get("ref"),
                          path: form.get("path"),
                          commit: form.get("commit"),
                      }
                    : undefined;
                reply = await api.request<Reply>(
                    base + "/plans",
                    "POST",
                    {
                        ...scope,
                        session_id,
                        intent: "verification",
                        source,
                        coverage: {
                            ...scope,
                            build: form.get("build"),
                            environment: form.get("environment"),
                        },
                    },
                    crypto.randomUUID(),
                );
                keys.current = {
                    execute: crypto.randomUUID(),
                    cancel: crypto.randomUUID(),
                };
            } else if (plan && action !== "preview") {
                const url = base + "/plans/" + plan.plan_id;
                reply =
                    action === "progress"
                        ? await api.request<Reply>(
                              url + "?configuration_version=" + version,
                          )
                        : await api.request<Reply>(
                              url + "/" + action,
                              "POST",
                              {
                                  ...config,
                                  intent: action,
                                  ...(action === "execute"
                                      ? { digest: plan.digest }
                                      : {}),
                              },
                              keys.current[action],
                          );
            } else return;
            if (ticket === seq.current) {
                set(reply.result);
                say(reply.gaps.join(" "));
            }
        } catch {
            if (ticket === seq.current) {
                set(undefined);
                say(
                    "Plan unavailable. Check permissions and pins, then preview again.",
                );
            }
        } finally {
            if (ticket === seq.current) wait(false);
        }
    }
    return (
        <section
            aria-label="Verification plan"
            style={{ overflowWrap: "anywhere" }}
        >
            <h4>Verification plan</h4>
            <p>
                Review baseline {baseline} against test results and an optional
                Git file. Preview creates a project chat session.
            </p>
            <form
                onChange={() => {
                    set(undefined);
                    say("");
                }}
                onSubmit={(e) => {
                    e.preventDefault();
                    run("preview", new FormData(e.currentTarget));
                }}
            >
                <fieldset disabled={busy}>
                    <label>
                        Target build
                        <input
                            required
                            name="build"
                            pattern="sha256:[a-f0-9]{64}"
                        />
                    </label>
                    <label>
                        Target environment
                        <input required name="environment" />
                    </label>
                    {actions.includes("repository.read") && (
                        <details>
                            <summary>Optional Git evidence</summary>
                            <label>
                                Repository ID
                                <input name="repository_id" />
                            </label>
                            <label>
                                Source ref
                                <input name="ref" defaultValue="main" />
                            </label>
                            <label>
                                Source path
                                <input name="path" />
                            </label>
                            <label>
                                Pinned SHA
                                <input name="commit" pattern="[a-f0-9]{40}" />
                            </label>
                        </details>
                    )}
                    <button>Preview plan</button>
                </fieldset>
            </form>
            {plan && (
                <>
                    <p>
                        {plan.limits.seconds} seconds · {plan.limits.parallel}{" "}
                        parallel reads · {plan.limits.attempts} attempts per
                        role · {plan.limits.model_calls} model calls ·{" "}
                        {plan.limits.tokens} tokens · Valid until{" "}
                        {new Date(
                            plan.deadline || plan.expires,
                        ).toLocaleTimeString()}
                    </p>
                    <ol>
                        {plan.items.map((t) => (
                            <li key={t.role}>
                                {t.role} · {t.status}
                                {t.finding?.decision &&
                                    " · " + t.finding.decision}
                                {t.finding?.evidence.map((p, i) =>
                                    p.link ? (
                                        <button
                                            key={i}
                                            onClick={() =>
                                                api.request(p.link!).then(
                                                    () =>
                                                        say(
                                                            "Source verified " +
                                                                p.link,
                                                        ),
                                                    () =>
                                                        say(
                                                            "Source unavailable",
                                                        ),
                                                )
                                            }
                                        >
                                            Verify requirement {i + 1}
                                        </button>
                                    ) : p.commit ? (
                                        <p key={i}>
                                            {p.path} · {p.commit}
                                        </p>
                                    ) : null,
                                )}
                                {t.finding?.items?.map((row, i) => (
                                    <p key={i}>
                                        {row.case.key} · {row.status}
                                    </p>
                                ))}
                            </li>
                        ))}
                    </ol>
                    {!plan.cancelled &&
                        plan.items.some((t) =>
                            ["queued", "running"].includes(t.status),
                        ) && (
                            <>
                                {actions.includes("plan.execute") && (
                                    <button
                                        disabled={busy}
                                        onClick={() => run("execute")}
                                    >
                                        {plan.confirmed
                                            ? "Resume plan"
                                            : "Confirm and execute"}
                                    </button>
                                )}
                                {actions.includes("plan.cancel") && (
                                    <button onClick={() => run("cancel")}>
                                        Cancel plan
                                    </button>
                                )}
                            </>
                        )}
                    <button disabled={busy} onClick={() => run("progress")}>
                        Refresh progress
                    </button>
                </>
            )}
            <p role="status">{busy ? "Checking plan…" : note}</p>
        </section>
    );
}
