import { useState } from "react";
import { Download } from "lucide-react";
import type { AgentEvent, Workflow } from "./api";

// Keep chat content, pending action arguments and future API fields out of files.
export function workflowLog(w: Workflow) {
    return {
        workflow_id: w.workflow_id,
        session_id: w.session_id,
        created_at: w.created_at,
        status: w.status,
        step: w.step,
        attempts: w.attempts,
    };
}

function eventLog(e: AgentEvent) {
    return {
        event_id: e.event_id,
        created_at: e.created_at,
        role: e.role,
        step: e.step,
        outcome: e.outcome,
        duration_ms: e.duration_ms,
        usage: e.usage ?? null,
        agent_io: e.agent_io ?? null,
    };
}

export function LogExport({
    label,
    kind,
    id,
    records,
    events,
    disabled,
}: {
    label: string;
    kind: "workflow" | "trace" | "requests" | "system-logs";
    id?: string;
    records: () => object;
    events?: AgentEvent[];
    disabled?: boolean;
}) {
    const [failed, setFailed] = useState(false);
    function download() {
        setFailed(false);
        try {
            const timestamp = new Date().toISOString();
            const log = {
                version: 1,
                kind,
                exported_at: timestamp,
                ...records(),
                events: events?.map(eventLog),
            };
            const file = new Blob([JSON.stringify(log, null, 2)], {
                type: "application/json",
            });
            const link = document.createElement("a");
            link.download =
                ["bmf", kind, id, timestamp.replace(/[:.]/g, "-")]
                    .filter(Boolean)
                    .join("-") + ".json";
            link.href = URL.createObjectURL(file);
            try {
                document.body.append(link);
                link.click();
            } finally {
                link.remove();
                window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
            }
        } catch {
            setFailed(true);
        }
    }
    return (
        <>
            <button
                type="button"
                className="outline"
                onClick={download}
                disabled={disabled}
            >
                <Download /> {label}
            </button>
            {failed && (
                <small role="alert">
                    Could not prepare the JSON file. Try downloading again.
                </small>
            )}
        </>
    );
}
