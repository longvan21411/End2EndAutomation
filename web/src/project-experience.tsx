import { useState } from "react";
import { SourceLine, type Snapshot } from "./project-code";
import type { Workspace } from "./project-knowledge";

type Observation = {
    inspection_id: string;
    scenario: string;
    status: string;
    observed_at: string;
    expires_at: string;
    manual_outstanding: string[];
    viewports: {
        width: number;
        height: number;
        status: string;
        mode?: string;
        id?: number;
    }[];
    findings: {
        element?: string;
        rule: string;
        status?: string;
        criterion?: string;
        environments: number[];
    }[];
};
type Trace = {
    snapshot: Snapshot;
    build: string;
    items: { description: string; path: string; line: number }[];
    inspection: Observation | null;
};

export function ProjectExperience({
    api,
    base,
    version,
    snapshot,
}: Workspace & { snapshot: Snapshot }) {
    const [data, show] = useState<Trace>();
    const [note, tell] = useState("");
    const [busy, wait] = useState(false);
    async function inspect(form: FormData) {
        wait(true);
        show(undefined);
        tell("");
        try {
            const response = await api.request<{
                result: Trace;
                gaps: string[];
            }>(base + "/experience/trace", "POST", {
                configuration_version: version,
                snapshot,
                build: form.get("build"),
                journey_id: form.get("event"),
                component: form.get("component"),
                inspection_id: form.get("run") || undefined,
                viewport: Number(form.get("width")) || undefined,
            });
            show(response.result);
            tell(response.gaps.join(" · "));
        } catch {
            tell(
                "Unavailable. Check the approved build, permissions, viewport and inspection expiry.",
            );
        } finally {
            wait(false);
        }
    }
    const run = data?.inspection;
    return (
        <section aria-label="UI journey">
            <h3>UI journey</h3>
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
                        React component
                        <input required name="component" />
                    </label>
                    <label>
                        Trigger
                        <select name="event">
                            <option>click</option>
                            <option>Enter</option>
                        </select>
                    </label>
                    <label>
                        Build digest
                        <input required name="build" placeholder="sha256:…" />
                    </label>
                    <label>
                        Inspection ID (optional)
                        <input name="run" />
                    </label>
                    <label>
                        Viewport width (optional)
                        <input type="number" min="1" max="16384" name="width" />
                    </label>
                    <button>Trace journey</button>
                </fieldset>
            </form>
            <p role="status">{busy ? "Checking evidence…" : note}</p>
            {data && (
                <>
                    {run && (
                        <a href={"#inspection-" + run.inspection_id}>
                            Jump to inspection
                        </a>
                    )}
                    <h4>Static path · possible events</h4>
                    <code>{data.snapshot.commit}</code>
                    <ol>
                        {data.items.map((e, i) => (
                            <li key={i}>
                                {e.description}{" "}
                                <SourceLine
                                    api={api}
                                    base={base}
                                    version={version}
                                    snapshot={data.snapshot}
                                    path={e.path}
                                    line={e.line}
                                />
                            </li>
                        ))}
                    </ol>
                    {run && (
                        <article
                            id={"inspection-" + run.inspection_id}
                            tabIndex={-1}
                        >
                            <h4>
                                Inspection · {run.scenario} · {run.status}
                            </h4>
                            <p>
                                {run.inspection_id} · {data.build}
                            </p>
                            <p>
                                Observed {run.observed_at} · Expires{" "}
                                {run.expires_at}
                            </p>
                            <ul>
                                {run.viewports.map((v, i) => (
                                    <li key={i}>
                                        {v.id !== undefined
                                            ? "#" + v.id + " · "
                                            : ""}
                                        {v.width} × {v.height} {v.mode} ·{" "}
                                        {v.status}
                                    </li>
                                ))}
                            </ul>
                            <ul>
                                {run.findings.map((f, i) => (
                                    <li key={i}>
                                        {f.rule} · {f.element} {f.criterion}{" "}
                                        {f.status}{" "}
                                        {f.environments
                                            .map((n) => "#" + n)
                                            .join(", ")}
                                    </li>
                                ))}
                            </ul>
                            <p>
                                Manual keyboard and screen reader review is
                                separate. {run.manual_outstanding.join(", ")}
                            </p>
                        </article>
                    )}
                </>
            )}
        </section>
    );
}
