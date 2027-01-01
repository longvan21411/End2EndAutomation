import { ProjectIncidents } from "./project-incidents";
import { useState } from "react";
import type { Workspace } from "./project-knowledge";
import type { Snapshot } from "./project-code";

type Observation = { status: string; observed_at: string; approval?: string };
type Result = {
    pipeline: string;
    run_id: string;
    commit: string;
    artifact: string | null;
    environment: string;
    verified_at: string;
    issuer: string;
    status: string;
    promotion: Observation | null;
    deployment: Observation | null;
    items: {
        name: string;
        status: string;
        inputs: string[];
        outputs: string[];
        failed_step?: string;
    }[];
};
type Source = {
    scope: string;
    document_id: string;
    revision: number;
    source: string;
    active: boolean;
    category: string;
};

export function ProjectBuilds({
    api,
    base,
    version,
    snapshot,
    actions,
}: Workspace & { snapshot: Snapshot }) {
    const [data, show] = useState<Result>();
    const [sources, set] = useState<Source[]>([]);
    const [incidents, list] = useState<Source[]>([]);
    const [busy, wait] = useState(false);
    const [note, tell] = useState("");
    async function inspect(form?: FormData) {
        wait(true);
        show(undefined);
        tell("");
        try {
            if (!form) {
                set([]);
                const { result } = await api.request<{
                    result: { items: Source[]; truncated: boolean };
                }>(base + "/sources?configuration_version=" + version);
                list(
                    result.items.filter(
                        (s) => s.active && s.category === "incident",
                    ),
                );
                const docs = result.items.filter(
                    (d) => d.active && d.category === "build",
                );
                set(docs);
                if (result.truncated)
                    tell("Showing matches from the first 100 sources.");
                else if (!docs.length)
                    tell("No reviewed build inventories available.");
                return;
            }
            const doc = sources[Number(form.get("doc"))];
            const { result, gaps } = await api.request<{
                result: Result;
                gaps: string[];
            }>(base + "/builds/inspect", "POST", {
                configuration_version: version,
                snapshot,
                pipeline: {
                    document_id: doc.document_id,
                    binding_revision: doc.revision,
                },
                run_id: form.get("run"),
                environment: form.get("environment"),
            });
            show(result);
            tell(gaps.join(" "));
        } catch {
            tell(
                "Build evidence unavailable. Check the run, revision and permissions.",
            );
        } finally {
            wait(false);
        }
    }
    return (
        <section aria-label="Build evidence">
            <h4>Build evidence</h4>
            <button type="button" disabled={busy} onClick={() => inspect()}>
                Load pipelines
            </button>
            {sources.length > 0 && (
                <form
                    onChange={() => {
                        show(undefined);
                        tell("");
                    }}
                    onSubmit={(e) => {
                        e.preventDefault();
                        inspect(new FormData(e.currentTarget));
                    }}
                >
                    <fieldset disabled={busy}>
                        <label>
                            Pipeline inventory
                            <select name="doc">
                                {sources.map((s, i) => (
                                    <option value={i} key={s.document_id}>
                                        {s.source} · revision {s.revision}
                                    </option>
                                ))}
                            </select>
                        </label>
                        <label>
                            Run ID
                            <input required name="run" />
                        </label>
                        <label>
                            Environment
                            <input required name="environment" />
                        </label>
                        <button>Inspect build</button>
                    </fieldset>
                </form>
            )}
            <p role="status">{note}</p>
            {data && (
                <>
                    <p>
                        {data.pipeline} · {data.run_id} · Build {data.status} ·{" "}
                        {data.environment}
                    </p>
                    <p style={{ overflowWrap: "anywhere" }}>
                        Commit {data.commit}
                        <br />
                        Artifact {data.artifact ?? "unknown"}
                    </p>
                    <ol>
                        {data.items.map((s, i) => (
                            <li key={i}>
                                {s.name} · {s.status} {s.failed_step} ·{" "}
                                {s.inputs.join(", ")} → {s.outputs.join(", ")}
                            </li>
                        ))}
                    </ol>
                    {(["promotion", "deployment"] as const).map((k) => {
                        const o = data[k];
                        return (
                            <p key={k}>
                                {k === "promotion" ? "Promotion" : "Deployment"}{" "}
                                {o
                                    ? o.status +
                                      " · " +
                                      o.observed_at +
                                      " · approval " +
                                      (o.approval ?? "unknown")
                                    : "unconfirmed"}
                            </p>
                        );
                    })}
                    <p>
                        {data.issuer} · verified {data.verified_at}
                    </p>
                </>
            )}
            {actions.includes("incidents.read") &&
                incidents.length > 0 &&
                sources.length > 0 && (
                    <ProjectIncidents
                        {...{
                            api,
                            base,
                            version,
                            snapshot,
                            docs: incidents,
                            actions,
                            pipelines: sources,
                        }}
                    />
                )}
        </section>
    );
}
