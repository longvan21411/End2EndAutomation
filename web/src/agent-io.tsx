import type { AgentEvent } from "./api";

export function AgentIO({
    event,
    prompt,
    answer,
}: {
    event: AgentEvent;
    prompt?: string | null;
    answer?: string;
}) {
    const io = event.agent_io;
    if (!io) return null;
    return (
        <>
            {(event.role === "git" || !!io.output.provider_calls) && (
                <p>
                    Git · {String(io.output.skill ?? "verification")} ·{" "}
                    {String(io.output.result ?? event.outcome)} · attempt{" "}
                    {String(io.output.attempt ?? "—")} ·{" "}
                    {String(io.output.provider_calls ?? "—")} provider calls{" "}
                    {io.output.index_job
                        ? " · index " + String(io.output.index_job)
                        : ""}
                </p>
            )}
            <details className="agent-io">
                <summary>Input &amp; output</summary>
                <div>
                    <section>
                        <strong>Input</strong>
                        {prompt && io.input.message_sequence !== undefined && (
                            <p>Prompt preview · {prompt}</p>
                        )}
                        <pre>{JSON.stringify(io.input, null, 2)}</pre>
                    </section>
                    <section>
                        <strong>Output</strong>
                        {event.step === "respond" &&
                            io.output.response === "completed" &&
                            answer && <p>Saved reply · {answer}</p>}
                        <pre>{JSON.stringify(io.output, null, 2)}</pre>
                    </section>
                </div>
            </details>
        </>
    );
}
