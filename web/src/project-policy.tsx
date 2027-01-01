import { ProjectReport } from "./project-report";
import { ProjectInterfaces } from "./project-interfaces";
import { ProjectRequirements } from "./project-requirements";
import { ProjectGit } from "./project-git";
import { ProjectArchitecture } from "./project-architecture";
import { ProjectTerms } from "./project-terms";
import { ProjectKnowledge } from "./project-knowledge";
import { ProjectLessons } from "./project-lessons";
import { ProjectWorkspace } from "./project-workspace";
import { Fragment, useEffect, useRef, useState } from "react";
import type { Api } from "./api";

type Revision = { revision: number; actions: string[] };
type Policy = Revision & {
    administrator: boolean;
    approver: boolean;
    catalog: string[];
    history: Revision[];
    reason: string;
    skills: Record<string, string[]>;
};

export function ProjectPolicy({
    api: client,
    trace,
    tokens,
    project,
    version,
}: {
    api: Api;
    trace: (id: string) => void;
    tokens: (id: string) => void;
    project: string;
    version: string;
}) {
    const [policy, set] = useState<Policy>();
    const [selected, choose] = useState<string[]>([]);
    const [decision, bind] = useState("");
    const [notice, say] = useState("");
    const [busy, wait] = useState(false);
    const policyButton = useRef<HTMLButtonElement>(null);
    const restoreFocus = useRef(false);
    useEffect(() => {
        if (restoreFocus.current && !busy && !policy) {
            restoreFocus.current = false;
            policyButton.current?.focus();
        }
    }, [busy, policy]);
    const [generation, bump] = useState(0);
    const [controller, reset] = useState(() => new AbortController());
    useEffect(() => () => controller.abort(), [controller]);
    function refreshPanels() {
        controller.abort();
        reset(new AbortController());
        bump((n) => n + 1);
    }
    function clear() {
        restoreFocus.current = true;
        controller.abort();
        set(undefined);
        choose([]);
        bind("");
        reset(new AbortController());
        say("Project access changed. Reload project policy.");
    }
    const api = client.scoped(controller.signal, clear);
    const base = "/agents/" + project + "/expert";
    async function run(intent = "") {
        wait(true);
        say("");
        try {
            if (intent && policy) {
                const { result } = await api.request<{
                    result: { decision_id: string };
                }>(
                    base + "/policy",
                    "PUT",
                    {
                        configuration_version: version,
                        expected_revision: policy.revision,
                        intent,
                        actions: selected,
                        ...(intent === "propose"
                            ? {}
                            : { decision_id: decision }),
                    },
                    crypto.randomUUID(),
                );
                bind(result.decision_id);
                say(
                    intent === "propose"
                        ? "Share the decision ID and exact selection with an independent approver."
                        : intent === "approve"
                          ? "Approved for the proposer to activate."
                          : "Policy updated. Start a new session.",
                );
                if (intent !== "apply") return;
            }
            const { result } = await api.request<{ result: Policy }>(
                base + "/policy?configuration_version=" + version,
            );
            if (controller.signal.aborted) return;
            if (policy) refreshPanels();
            set(result);
            choose(result.actions);
            bind("");
        } catch (e) {
            if (controller.signal.aborted) return;
            clear();
            say(e instanceof Error ? e.message : "Policy unavailable");
        } finally {
            wait(false);
        }
    }
    return (
        <section className="project-policy" aria-label="Project governance">
            <button
                ref={policyButton}
                className="outline"
                disabled={busy}
                onClick={() => run()}
            >
                {policy ? "Refresh project policy" : "Project policy"}
            </button>
            {policy?.actions.includes("dashboard.read") && (
                <ProjectWorkspace
                    key={policy.revision}
                    generation={generation}
                    api={api}
                    base={base}
                    version={version}
                    revision={policy.revision}
                    onRefresh={refreshPanels}
                    onDeny={clear}
                />
            )}
            {policy && (
                <Fragment key={generation}>
                    {policy.actions.includes("reports.read") && (
                        <ProjectReport
                            {...{
                                api,
                                base,
                                version,
                                trace,
                                tokens,
                                actions: policy.actions,
                                reviewer: policy.approver,
                            }}
                        />
                    )}
                    {policy.actions.some((a) => a.startsWith("lessons.")) && (
                        <ProjectLessons
                            key={base + version + policy.revision}
                            api={api}
                            base={base}
                            version={version}
                            actions={policy.actions}
                            approver={policy.approver}
                        />
                    )}
                    {policy.actions.includes("sources.search") && (
                        <ProjectKnowledge
                            key={policy.revision}
                            api={api}
                            base={base}
                            version={version}
                            actions={policy.actions}
                        />
                    )}
                    {policy.actions.includes("sources.search") &&
                        policy.actions.includes("terms.read") && (
                            <ProjectTerms
                                key={"terms" + policy.revision}
                                api={api}
                                base={base}
                                version={version}
                                actions={policy.actions}
                            />
                        )}
                    {policy.actions.includes("sources.search") &&
                        policy.actions.includes("architecture.read") && (
                            <ProjectArchitecture
                                key={"map" + policy.revision}
                                api={api}
                                base={base}
                                version={version}
                                actions={policy.actions}
                            />
                        )}
                    {policy.actions.includes("repository.read") && (
                        <ProjectGit
                            key={"git" + policy.revision}
                            api={api}
                            base={base}
                            version={version}
                            actions={policy.actions}
                        />
                    )}
                    {policy.actions.includes("interfaces.read") &&
                        policy.actions.includes("sources.search") && (
                            <ProjectInterfaces
                                key={"interfaces" + policy.revision}
                                api={api}
                                base={base}
                                version={version}
                                actions={policy.actions}
                            />
                        )}
                    {policy.actions.includes("requirements.read") && (
                        <ProjectRequirements
                            key={"requirements" + policy.revision}
                            api={api}
                            base={base}
                            version={version}
                            actions={policy.actions}
                        />
                    )}
                    <h3>Policy revision {policy.revision}</h3>
                    <p>
                        {policy.reason || policy.actions.join(", ")} · Changes
                        require a new session.
                    </p>
                    <p>
                        Native access ·{" "}
                        {Object.values(policy.skills).flat().join(", ")}
                    </p>
                    <p>
                        {policy.administrator ? "Administrator" : "Member"}
                        {policy.approver ? " · Approver" : ""}
                    </p>
                    <details>
                        <summary>Policy history</summary>
                        {policy.history.map((r) => (
                            <p key={r.revision}>
                                Revision {r.revision} ·{" "}
                                {r.actions.join(", ") || "Disabled"}
                            </p>
                        ))}
                    </details>
                    {(policy.administrator || policy.approver) && (
                        <fieldset disabled={busy}>
                            <legend>
                                Review changes · Decisions expire after 30
                                minutes
                            </legend>
                            {policy.catalog.map((a) => (
                                <label key={a}>
                                    <input
                                        type="checkbox"
                                        checked={selected.includes(a)}
                                        onChange={(e) => {
                                            choose(
                                                e.target.checked
                                                    ? [...selected, a]
                                                    : selected.filter(
                                                          (v) => v !== a,
                                                      ),
                                            );
                                            bind("");
                                        }}
                                    />
                                    {a}{" "}
                                    {selected.includes(a) !==
                                    policy.actions.includes(a)
                                        ? selected.includes(a)
                                            ? "(add)"
                                            : "(remove)"
                                        : ""}
                                </label>
                            ))}
                            <label>
                                Decision ID
                                <input
                                    value={decision}
                                    onChange={(e) => bind(e.target.value)}
                                />
                            </label>
                            {policy.administrator && (
                                <button onClick={() => run("propose")}>
                                    Propose policy
                                </button>
                            )}
                            {policy.approver && (
                                <button
                                    disabled={!decision}
                                    onClick={() => run("approve")}
                                >
                                    Approve policy
                                </button>
                            )}
                            {policy.administrator && (
                                <button
                                    disabled={!decision}
                                    onClick={() => run("apply")}
                                >
                                    Activate policy
                                </button>
                            )}
                        </fieldset>
                    )}
                </Fragment>
            )}
            {notice && <p role="status">{notice}</p>}
        </section>
    );
}
