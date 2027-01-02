import { useEffect, useRef, useState } from "react";
import type { Api } from "./api";
const path = "/website-crawl/policy";
type Rule = {
    id: string;
    kind: string;
    url: string;
    state: string;
    reason: string;
    revision: number;
    mine: boolean;
    affected: number;
    overlaps: boolean;
};
type Event = {
    id: string;
    action: string;
    url: string;
    reason: string;
    created_at: string;
    revision: number;
};
const actions: Record<string, string[]> = {
    pending: ["approve", "edit", "reject"],
    approved: ["disable", "remove"],
    disabled: ["enable", "remove"],
    removed: ["enable"],
};
export function UrlPolicy({
    api,
    admin,
    refresh,
}: {
    api: Api;
    admin: boolean;
    refresh: () => void;
}) {
    const [rules, show] = useState<Rule[]>([]);
    const [audit, events] = useState<Event[]>([]);
    const [busy, waiting] = useState(false);
    const [error, fail] = useState("");
    const [version, reload] = useState(0);
    const request = useRef({ body: "", key: "" });
    useEffect(() => {
        let current = true;
        Promise.all([
            api.list<Rule>(path),
            admin ? api.list<Event>(path + "/audit") : Promise.resolve([]),
        ])
            .then(([rows, log]) => {
                if (current) {
                    show(rows);
                    events(
                        log.sort((a, b) =>
                            b.created_at.localeCompare(a.created_at),
                        ),
                    );
                }
            })
            .catch(() => {
                if (current) {
                    show([]);
                    events([]);
                    fail("Policy unavailable. Check your access.");
                }
            });
        return () => {
            current = false;
        };
    }, [api, admin, version]);
    async function send(body: object, id = "") {
        if (busy) return;
        waiting(true);
        fail("");
        const data = id + JSON.stringify(body);
        if (data !== request.current.body)
            request.current = { body: data, key: crypto.randomUUID() };
        try {
            await api.request(
                path + (id ? "/" + id : ""),
                "POST",
                body,
                request.current.key,
            );
            request.current.body = "";
            refresh();
        } catch {
            fail(
                "Check the delegated scope, overlapping rules and current revision.",
            );
        } finally {
            waiting(false);
            reload((v) => v + 1);
        }
    }
    function decide(rule: Rule, action: string) {
        const url =
            action === "edit"
                ? window.prompt("Replacement scope", rule.url)
                : undefined;
        if (url === null) return;
        const reason = window.prompt("Reason for " + action);
        if (
            reason?.trim() &&
            window.confirm(action + " " + (url || rule.url) + "?")
        )
            void send(
                { action, reason, expected_revision: rule.revision, url },
                rule.id,
            );
    }
    return (
        <section
            className="website-workspace"
            aria-label="Public URL permissions"
        >
            <h3>Public URL permissions</h3>
            <form
                onSubmit={(e) => {
                    e.preventDefault();
                    void send(
                        Object.fromEntries(new FormData(e.currentTarget)),
                    );
                }}
            >
                <fieldset disabled={busy}>
                    <legend>Request access</legend>
                    <label>
                        Permission
                        <select name="kind">
                            <option value="directory">Content directory</option>
                            <option value="index">Exact discovery index</option>
                        </select>
                    </label>
                    <label>
                        Requested URL
                        <input
                            type="url"
                            required
                            maxLength={1024}
                            name="url"
                        />
                    </label>
                    <label>
                        Justification
                        <input name="reason" required maxLength={300} />
                    </label>
                    <button>Submit request</button>
                </fieldset>
            </form>
            {error && <p role="alert">{error}</p>}
            <button disabled={busy} onClick={() => reload((v) => v + 1)}>
                Refresh decisions
            </button>
            {rules.map((r) => (
                <article key={r.id}>
                    <h4>
                        {r.kind} · {r.url}
                    </h4>
                    <p>
                        {r.state} · revision {r.revision} · {r.reason}
                    </p>
                    {admin && (
                        <p>
                            {r.affected} affected sources{" "}
                            {r.overlaps && "· overlapping scope"}
                        </p>
                    )}
                    {admin && !r.mine && (
                        <div className="agent-actions">
                            {actions[r.state]?.map((a) => (
                                <button
                                    key={a}
                                    disabled={busy}
                                    onClick={() => decide(r, a)}
                                >
                                    {a}
                                </button>
                            ))}
                        </div>
                    )}
                </article>
            ))}
            {admin && (
                <details>
                    <summary>Policy audit</summary>
                    {audit.map((a) => (
                        <p key={a.id}>
                            {new Date(a.created_at).toLocaleString()} ·{" "}
                            {a.action} · {a.url} · {a.reason} · revision{" "}
                            {a.revision}
                        </p>
                    ))}
                </details>
            )}
        </section>
    );
}
