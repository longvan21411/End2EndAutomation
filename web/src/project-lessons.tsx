import { useState } from "react";
import { Check, X, History, Inbox, BookOpen, Undo2, Send } from "lucide-react";
import type { Workspace } from "./project-knowledge";

type Pin = { document_id: string; binding_revision: number };
export type Lesson = {
    id: string;
    version: number;
    summary: string;
    state: string;
    applicability: string;
    expires_at: string;
    can_withdraw: boolean;
    supersedes?: string;
    pin: Pin & {
        incident: string;
        environment: string;
        observations: string[];
    };
    history?: {
        version: number;
        intent: string;
        rationale: string;
        created_at: string;
    }[];
};

export function Correction({
    api,
    base,
    version,
    pin,
    services,
}: Omit<Workspace, "actions"> & { pin: Pin; services: string[] }) {
    const [summary, set] = useState("");
    const [note, tell] = useState("");
    const [busy, wait] = useState(false);
    const preview = summary.replace(
        /(?:bearer|password|secret|token|authorization|api[_ -]?key)\b.*|\S+@\S+|\S*:\/\/\S+|[\w-]{32,}/gi,
        "[redacted]",
    );
    return (
        <form
            onSubmit={async (e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                wait(true);
                try {
                    await api.request(
                        base + "/lessons/proposals",
                        "POST",
                        {
                            configuration_version: version,
                            intent: "propose",
                            summary: preview,
                            applicability: f.get("service"),
                            expires_at: new Date(
                                String(f.get("expiry")) + "Z",
                            ).toISOString(),
                            pins: [pin],
                        },
                        crypto.randomUUID(),
                    );
                    set("");
                    tell("Correction submitted for independent review.");
                } catch {
                    tell(
                        "Cannot propose this correction. Check the shared incident, text and expiry.",
                    );
                } finally {
                    wait(false);
                }
            }}
        >
            <fieldset disabled={busy}>
                <legend>Incident correction</legend>
                <label>
                    Service
                    <select required name="service">
                        {services.map((s) => (
                            <option key={s}>{s}</option>
                        ))}
                    </select>
                </label>
                <label>
                    Correction summary
                    <input
                        required
                        maxLength={400}
                        value={summary}
                        onChange={(e) => {
                            set(e.target.value);
                            tell("");
                        }}
                    />
                </label>
                <label>
                    Expires (UTC)
                    <input required type="datetime-local" name="expiry" />
                </label>
                <p>Preview for project repository readers · {preview}</p>
                <button disabled={!preview.trim()}>
                    <Send size={16} aria-hidden />
                    Propose correction
                </button>
            </fieldset>
            <p role="status">{note}</p>
        </form>
    );
}

export function ProjectLessons({
    api,
    base,
    version,
    actions,
    approver,
}: Workspace & { approver: boolean }) {
    const [items, set] = useState<Lesson[]>([]);
    const [view, select] = useState("");
    const [note, tell] = useState("");
    const [busy, wait] = useState(false);
    const path = base + "/lessons";
    async function load(tab: string) {
        wait(true);
        set([]);
        tell("");
        select(tab);
        try {
            const { result } = await api.request<{
                result: { items: Lesson[] };
            }>(path + tab + "?configuration_version=" + version);
            set(result.items);
            if (!result.items.length) tell("No visible lessons.");
        } catch {
            tell("Lessons unavailable. Check access and refresh.");
        } finally {
            wait(false);
        }
    }
    async function decide(item: Lesson, intent: string, rationale: string) {
        wait(true);
        tell("");
        try {
            await api.request(
                path + "/" + item.id + "/decision",
                "POST",
                {
                    configuration_version: version,
                    intent,
                    expected_version: item.version,
                    rationale,
                },
                crypto.randomUUID(),
            );
            await load(view);
        } catch {
            set([]);
            tell(
                "Decision unavailable. Refresh and check the current version and permissions.",
            );
        } finally {
            wait(false);
        }
    }
    return (
        <section
            id="project-lessons"
            tabIndex={-1}
            aria-label="Project lessons"
            style={{ overflowWrap: "anywhere" }}
        >
            <h4>Project lessons</h4>
            {actions.includes("lessons.read") && (
                <button disabled={busy} onClick={() => load("")}>
                    <BookOpen size={16} aria-hidden />
                    Approved lessons
                </button>
            )}
            {approver && actions.includes("lessons.review") && (
                <button disabled={busy} onClick={() => load("/queue")}>
                    <Inbox size={16} aria-hidden />
                    Review queue
                </button>
            )}
            {actions.some((a) =>
                [
                    "lessons.propose",
                    "lessons.review",
                    "lessons.withdraw",
                ].includes(a),
            ) && (
                <button disabled={busy} onClick={() => load("/history")}>
                    <History size={16} aria-hidden />
                    Decision history
                </button>
            )}
            <p role="status">{busy ? "Loading lessons…" : note}</p>
            {items.map((i) => (
                <article key={i.id}>
                    <strong>{i.summary}</strong>
                    {i.supersedes && <p>Replaces lesson {i.supersedes}</p>}
                    <p>
                        {i.state} · {i.applicability} in {i.pin.environment} ·{" "}
                        {i.pin.incident} revision {i.pin.binding_revision} ·{" "}
                        {i.pin.observations.join(", ")} · expires {i.expires_at}
                    </p>
                    {i.history?.map((h) => (
                        <p key={h.version}>
                            {h.created_at} · {h.intent} {h.rationale}
                        </p>
                    ))}
                    {(view === "/queue" || i.can_withdraw) && (
                        <form
                            onSubmit={(e) => {
                                e.preventDefault();
                                const button = (e.nativeEvent as SubmitEvent)
                                    .submitter as HTMLButtonElement;
                                if (button)
                                    decide(
                                        i,
                                        button.value,
                                        String(
                                            new FormData(e.currentTarget).get(
                                                "reason",
                                            ),
                                        ),
                                    );
                            }}
                        >
                            <fieldset disabled={busy}>
                                <label>
                                    Lesson rationale
                                    <input
                                        name="reason"
                                        required
                                        maxLength={400}
                                    />
                                </label>
                                {view === "/queue" ? (
                                    <>
                                        <button value="approve">
                                            <Check size={16} aria-hidden />
                                            Approve lesson
                                        </button>
                                        <button value="reject">
                                            <X size={16} aria-hidden />
                                            Reject lesson
                                        </button>
                                    </>
                                ) : (
                                    <button value="withdraw">
                                        <Undo2 size={16} aria-hidden />
                                        Withdraw lesson
                                    </button>
                                )}
                            </fieldset>
                        </form>
                    )}
                </article>
            ))}
        </section>
    );
}
