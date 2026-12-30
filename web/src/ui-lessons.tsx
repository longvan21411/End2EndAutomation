import { useState } from "react";

type Lesson = {
    lesson_id: string;
    finding: string;
    kind: string;
    guidance: string;
    rationale: string;
    state: string;
    expires_at: string;
    author: string;
};
type Props = {
    findings: { fingerprint: string; rule: string; element?: string }[];
    active: Lesson[];
    history: Lesson[];
    approve: boolean;
    submit: (body: object) => void;
};

export function DesignLessons({
    findings,
    active,
    history,
    approve,
    submit,
}: Props) {
    const [deleting, setDeleting] = useState("");
    return (
        <section aria-label="Project decisions">
            <h4>Project decisions</h4>
            <form
                onSubmit={(e) => {
                    e.preventDefault();
                    const fields = Object.fromEntries(
                        new FormData(e.currentTarget),
                    );
                    submit({
                        ...fields,
                        action: "suggest",
                        hours: Number(fields.hours),
                        consent: fields.consent === "on",
                    });
                }}
            >
                <label>
                    Design finding
                    <select required name="finding">
                        {findings.map((f) => (
                            <option key={f.fingerprint} value={f.fingerprint}>
                                {f.element ?? "Chat"} · {f.rule}
                            </option>
                        ))}
                    </select>
                </label>
                <label>
                    Decision type
                    <select name="kind">
                        <option>preference</option>
                        <option>rule</option>
                        <option>exception</option>
                    </select>
                </label>
                <label>
                    Project guidance
                    <input
                        required
                        name="guidance"
                        minLength={10}
                        maxLength={300}
                    />
                </label>
                <label>
                    Project rationale
                    <input
                        required
                        name="rationale"
                        minLength={10}
                        maxLength={300}
                    />
                </label>
                <label>
                    Hours until expiry
                    <input
                        name="hours"
                        type="number"
                        min={1}
                        max={24}
                        defaultValue={24}
                    />
                </label>
                <label>
                    <input required name="consent" type="checkbox" />I consent
                    to retaining this guidance until expiry or source removal.
                </label>
                <button>Suggest decision</button>
            </form>
            {history.map((row) => {
                const conflict = active.find(
                    (a) =>
                        a.kind === row.kind &&
                        a.finding === row.finding &&
                        a.lesson_id !== row.lesson_id,
                );
                const send = (action: string) =>
                    submit({
                        action,
                        lesson_id: row.lesson_id,
                        supersedes:
                            action === "approve"
                                ? conflict?.lesson_id
                                : undefined,
                    });
                return (
                    <article key={row.lesson_id}>
                        <strong>
                            {row.kind} · {row.state}
                        </strong>
                        <p>
                            {row.guidance} — {row.rationale}
                        </p>
                        <small>
                            {row.author} · expires {row.expires_at}
                        </small>
                        {row.state === "pending" && approve && (
                            <>
                                {conflict && (
                                    <p>Conflicts with “{conflict.guidance}”</p>
                                )}
                                <button onClick={() => send("approve")}>
                                    {conflict
                                        ? "Replace current decision"
                                        : "Publish decision"}
                                </button>
                                <button onClick={() => send("reject")}>
                                    Reject decision
                                </button>
                            </>
                        )}
                        {row.state !== "withdrawn" && (
                            <button onClick={() => send("withdraw")}>
                                Withdraw consent
                            </button>
                        )}
                        {deleting === row.lesson_id ? (
                            <>
                                <button onClick={() => send("delete")}>
                                    Confirm deletion
                                </button>
                                <button onClick={() => setDeleting("")}>
                                    Keep decision
                                </button>
                            </>
                        ) : (
                            <button onClick={() => setDeleting(row.lesson_id)}>
                                Delete decision
                            </button>
                        )}
                    </article>
                );
            })}
        </section>
    );
}
