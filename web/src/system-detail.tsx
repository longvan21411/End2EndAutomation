import { UrlSources } from "./url-sources";
import { ResearchCollections } from "./research-collections";
import { ResearchMonitor } from "./research-monitor";
import { UiWorkspace, uiTabs } from "./ui-workspace";
import { WebExpert, webLink, webTabs } from "./web-expert";
import { GitMonitor } from "./git-monitor";
import { GitLabPanel } from "./git-lab";
import { GitIndex } from "./git-index";
import { GitRepositories } from "./git-repositories";
import { useState, useEffect, type ReactNode } from "react";
import { Bot, Settings2 } from "lucide-react";
import type { Directory } from "./agents";
import type { Api } from "./api";
import { GitKnowledge } from "./git-knowledge";
import { AgentVersions } from "./agent-versions";

type Profile = Directory["user"][number];
type Props = {
    refresh: () => Promise<void>;
    directory: Directory;
    role: Directory["system"][number];
    api: Api;
    busy: boolean;
    selected: string;
    select: (id: string) => void;
    edit: (item: Profile) => void;
    restored: (revision: number, source: number) => Promise<void>;
    tokens: () => void;
    logs: (id: string) => void;
    children: ReactNode;
};

export function SystemDetail({
    refresh,
    directory,
    role,
    api,
    busy,
    selected,
    select,
    edit,
    restored,
    tokens,
    logs,
    children,
}: Props) {
    const web = role.id === "react_express";
    const ui = role.id === "ui_ux";
    const linked = webLink().get(ui ? "ui-ux" : "react-node") ?? "";
    const [tab, setTab] = useState(
        (ui || web) &&
            [...(ui ? uiTabs : webTabs), "Skills", "Permissions"].includes(
                linked,
            )
            ? linked
            : "Overview",
    );
    const [query, setQuery] = useState("");
    const profile =
        directory.user.find((a) => a.id === selected) ?? directory.user[0];
    useEffect(() => {
        if (ui && ![...uiTabs, "Overview"].includes(tab))
            history.replaceState(
                null,
                "",
                "#" +
                    new URLSearchParams({ "ui-ux": tab, project: profile.id }),
            );
        if (web)
            history.replaceState(
                null,
                "",
                "#" +
                    new URLSearchParams({
                        "react-node": tab,
                        project: profile.id,
                    }),
            );
    }, [web, ui, tab, profile.id]);
    const skills = directory.skills.filter((s) => s.role === role.id);
    const granted = profile.skills[role.id] ?? [];
    const effective = profile.effective_skills[role.id] ?? [];
    const filtered = skills.filter((s) =>
        s.name.includes(query.trim().toLowerCase()),
    );
    const unavailable = (role.unavailable_skills ?? []).filter((s) =>
        s.name.includes(query.trim().toLowerCase()),
    );
    const editable = profile.profile && profile.revision !== undefined;
    if (role.id === "website_crawl")
        return (
            <article className="agent-detail system-detail">
                <div className="agent-heading">
                    <Bot />
                    <h2>{role.name} Agent</h2>
                    <span>System · v{role.version}</span>
                </div>
                <p>{role.description}</p>
                <p>Dependencies · {role.dependencies.join(", ")}</p>
                <UrlSources
                    key={directory.subject}
                    api={api}
                    onSaved={refresh}
                />
            </article>
        );
    const tabs = [
        "Overview",
        "Skills",
        "Permissions",
        ...(role.id === "research" ? ["Knowledge Base"] : []),
        ...(role.id === "git"
            ? [
                  "Knowledge",
                  "Indexing",
                  "Repositories",
                  "Playground",
                  "Evaluation",
              ]
            : []),
        ...(ui ? uiTabs : web ? webTabs : ["History"]),
    ];
    return (
        <article className="agent-detail system-detail">
            <div className="agent-heading">
                <Bot />
                <h2>{role.name} Agent</h2>
                <span>System · v{role.version}</span>
            </div>
            <p>{role.description}</p>
            <div className="agent-bar">
                {tabs.map((t) => (
                    <button
                        key={t}
                        aria-pressed={tab === t}
                        onClick={() => setTab(t)}
                    >
                        {t}
                    </button>
                ))}
            </div>
            <div className="agent-bar">
                <label>
                    User Agent{" "}
                    <select
                        aria-label="User Agent"
                        value={profile.id}
                        disabled={busy}
                        onChange={(e) => select(e.target.value)}
                    >
                        {directory.user.map((a) => (
                            <option key={a.id} value={a.id}>
                                {a.name}
                            </option>
                        ))}
                    </select>
                </label>
                {editable ? (
                    <button disabled={busy} onClick={() => edit(profile)}>
                        <Settings2 size={15} />
                        Configure {profile.name}
                    </button>
                ) : (
                    <small>
                        {directory.can_manage
                            ? "Deployment managed · Read only"
                            : "Read only"}
                    </small>
                )}
            </div>
            <div className="agent-overview">
                <div>
                    <b>{skills.length}</b>Registered
                </div>
                <div>
                    <b>{granted.length}</b>Granted
                </div>
                <div>
                    <b>{effective.length}</b>Effective for you
                </div>
            </div>
            {role.id === "research" && tab === "Knowledge Base" && (
                <ResearchCollections
                    key={directory.subject}
                    api={api}
                    onSaved={refresh}
                />
            )}
            {ui && [...uiTabs, "Overview"].includes(tab) && (
                <UiWorkspace
                    key={[
                        directory.subject,
                        profile.id,
                        profile.version,
                        tab,
                    ].join(":")}
                    api={api}
                    project={profile.id}
                    tab={tab}
                />
            )}
            {web &&
                webTabs.includes(tab) &&
                tab !== "Settings" &&
                tab !== "Evaluations" && (
                    <WebExpert
                        key={[
                            directory.subject,
                            profile.id,
                            profile.version,
                            tab,
                        ].join(":")}
                        {...{ api, profile, directory, tab, tokens, logs }}
                    />
                )}
            {web &&
                tab === "Evaluations" &&
                (directory.can_manage && effective.includes("web_review") ? (
                    <GitLabPanel
                        key={profile.id + tab}
                        id={profile.id}
                        api={api}
                        evaluation
                        web
                    />
                ) : (
                    <p>Requires administration and web_review access.</p>
                ))}
            {web && tab === "Overview" && (
                <p>
                    Review uses BMF. Project analysis and isolated jobs require
                    explicit grants. Private staging requires separate human
                    approval.
                </p>
            )}
            {(tab === "Playground" || tab === "Evaluation") &&
                (directory.can_manage && effective.length ? (
                    <GitLabPanel
                        key={profile.id + tab}
                        id={profile.id}
                        api={api}
                        evaluation={tab === "Evaluation"}
                    />
                ) : (
                    <p>
                        Requires administration and an accessible Git profile.
                    </p>
                ))}
            {tab === "Overview" && (
                <>
                    <h3>How it runs</h3>
                    <p>
                        LangGraph selects this role within a User Agent. Grants
                        apply to new conversations.
                    </p>
                    <dl>
                        <dt>Dependencies</dt>
                        <dd>{role.dependencies.join(", ")}</dd>
                        <dt>Source</dt>
                        <dd>
                            <code>{role.source}</code>
                        </dd>
                    </dl>
                    {role.id === "git" && (
                        <p>
                            Git reviews supplied output and authorized
                            documents. See Repositories for approved
                            connections. Managed local writes require separate
                            approval for each operation.
                        </p>
                    )}
                    {role.id === "git" && effective.length > 0 && (
                        <GitMonitor
                            view="overview"
                            api={api}
                            key={profile.id}
                            project={profile.id}
                        />
                    )}
                    <h3>Your activity across User Agents</h3>
                    {children}
                    <div className="agent-actions">
                        <button className="outline" onClick={tokens}>
                            Token usage
                        </button>
                    </div>
                </>
            )}
            {tab === "Skills" && (
                <>
                    <div className="agent-filters">
                        <input
                            type="search"
                            aria-label="Search registered skills"
                            placeholder="Search by skill ID"
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                        />
                    </div>
                    {!filtered.length && !unavailable.length && (
                        <p>No matching skills.</p>
                    )}
                    {filtered.map((s) => (
                        <section className="skill-record" key={s.name}>
                            <div className="agent-heading">
                                <strong>
                                    <code>{s.name}</code>
                                </strong>
                                <span>
                                    {s.effect} ·{" "}
                                    {s.requires_approval
                                        ? "Approval required"
                                        : "No approval required"}
                                </span>
                            </div>
                            <p>{s.description}</p>
                            <small>
                                {granted.includes(s.name)
                                    ? "Granted"
                                    : "Not granted"}{" "}
                                ·{" "}
                                {effective.includes(s.name)
                                    ? "Effective"
                                    : "Unavailable"}{" "}
                                for {profile.name}
                            </small>
                            {s.arguments && s.result && (
                                <dl>
                                    {s.schema_version && (
                                        <>
                                            <dt>Schema version</dt>
                                            <dd>{s.schema_version}</dd>
                                        </>
                                    )}
                                    <dt>Inputs</dt>
                                    <dd>
                                        {Object.keys(
                                            directory.skill_schemas[s.arguments]
                                                .properties,
                                        ).join(", ")}
                                    </dd>
                                    <dt>Outputs</dt>
                                    <dd>
                                        {Object.keys(
                                            directory.skill_schemas[s.result]
                                                .properties,
                                        ).join(", ")}
                                    </dd>
                                    <dt>Limits per workflow</dt>
                                    <dd>
                                        {Math.min(
                                            s.max_attempts!,
                                            profile.max_attempts,
                                        )}{" "}
                                        attempts ·{" "}
                                        {Math.min(
                                            s.timeout_seconds!,
                                            profile.model_timeout_seconds,
                                        )}
                                        s and up to {s.max_searches} searches
                                        per attempt
                                    </dd>
                                </dl>
                            )}
                        </section>
                    ))}
                    {unavailable.length > 0 && (
                        <details>
                            <summary>
                                Planned skills · {unavailable.length}{" "}
                                unavailable
                            </summary>
                            <p>These skills cannot be granted or run yet.</p>
                            {unavailable.map((s) => (
                                <p key={s.name}>
                                    <code>{s.name}</code> · {s.dispatch} ·{" "}
                                    {s.dependencies.join(", ")}
                                </p>
                            ))}
                        </details>
                    )}
                </>
            )}
            {tab === "Repositories" &&
                (effective.length ? (
                    <GitRepositories
                        writes={skills
                            .filter(
                                (s) =>
                                    s.requires_approval &&
                                    effective.includes(s.name),
                            )
                            .map((s) => s.name)}
                        key={profile.id}
                        id={profile.id}
                        api={api}
                        admin={directory.can_manage}
                    />
                ) : (
                    <p>No effective Git skills for this User Agent.</p>
                ))}
            {tab === "Permissions" && (
                <>
                    <h3>
                        {profile.name} ·{" "}
                        {profile.enabled
                            ? profile.selectable
                                ? "Available"
                                : "Restricted"
                            : "Disabled"}
                    </h3>
                    <p>
                        Granted skills come from the saved profile. Effective
                        skills also require account access and applicable tool
                        permissions. Source permissions and approvals are
                        checked when you run a task.
                    </p>
                    <dl>
                        <dt>Granted</dt>
                        <dd>{granted.join(", ") || "None"}</dd>
                        <dt>Effective for you</dt>
                        <dd>{effective.join(", ") || "None"}</dd>
                        <dt>Accessible indexed sources</dt>
                        <dd>
                            {profile.id === "general"
                                ? "Your account sources"
                                : profile.available_sources?.join(", ") ||
                                  "None"}
                        </dd>
                    </dl>
                    {directory.user.map((a) => (
                        <button
                            key={a.id}
                            className="permission-row"
                            aria-pressed={a.id === profile.id}
                            onClick={() => select(a.id)}
                        >
                            <strong>{a.name}</strong>
                            <span>
                                {a.skills[role.id]?.length ?? 0} granted ·{" "}
                                {a.effective_skills[role.id]?.length ?? 0}{" "}
                                effective
                            </span>
                        </button>
                    ))}
                </>
            )}
            {!ui &&
                !web &&
                (tab === "Knowledge" || tab === "Indexing") &&
                effective.includes("git_repository_index") && (
                    <GitIndex
                        key={"code-" + profile.id + profile.version}
                        api={api}
                        id={profile.id}
                        admin={tab === "Indexing" && directory.can_manage}
                    />
                )}
            {!ui && !web && (tab === "Knowledge" || tab === "Indexing") && (
                <GitKnowledge
                    key={profile.id + profile.version}
                    api={api}
                    topics={profile.git_topics}
                    id={profile.id}
                    admin={directory.can_manage}
                    indexing={tab === "Indexing"}
                />
            )}
            {!ui && (tab === "History" || tab === "Settings") && (
                <>
                    {role.id === "research" && (
                        <ResearchMonitor key={directory.subject} api={api} />
                    )}
                    <h3>Configuration history · {profile.name}</h3>
                    {profile.profile && profile.revision !== undefined ? (
                        <AgentVersions
                            key={profile.id + ":" + profile.revision}
                            api={api}
                            current={{
                                profile: profile.profile,
                                enabled: profile.enabled,
                            }}
                            revision={profile.revision}
                            restored={restored}
                        />
                    ) : (
                        <p>
                            History is available to administrators for editable
                            profiles.
                        </p>
                    )}
                    <h3>Your executions across User Agents</h3>
                    {children}
                    <h3>System logs</h3>
                    {!role.activity?.history.length && (
                        <p>No recorded executions.</p>
                    )}
                    {role.activity?.history.map((e, i) => (
                        <button
                            key={i}
                            className="permission-row"
                            onClick={() => logs(e.workflow_id)}
                        >
                            {e.title || "Untitled chat"} ·{" "}
                            {new Date(e.created_at).toLocaleString()} ·{" "}
                            {e.outcome}
                        </button>
                    ))}
                </>
            )}
        </article>
    );
}
