import { DesignLessons } from "./ui-lessons";
import { useEffect, useState, useRef } from "react";
import { errorText, type Api } from "./api";
import { webLink } from "./web-expert";
import "./ui-workspace.css";

export const uiTabs = [
    "Projects",
    "Knowledge",
    "Design System",
    "Browser Inspection",
    "Screenshots",
    "UI Audits",
    "UX Analysis",
    "Accessibility",
    "Responsive Design",
    "Visual Regression",
    "Design Studio",
    "Recommendations",
    "Implementation History",
    "Evaluations",
    "Settings",
];
const scenarios: Record<string, string> = {
    "Browser Inspection": "inspect-v1",
    Screenshots: "capture-v1",
    "Visual Regression": "capture-v1",
    "UX Analysis": "journey-v1",
    Accessibility: "accessibility-v1",
    "Responsive Design": "responsive-v1",
};
type Repo = { repo: string; ref: string; name: string };
type Job = {
    run_id: string;
    status: string;
    scenario: string;
    created_at: string;
    expires_at: string;
};
type Workspace = {
    repositories: Repo[];
    profile?: { revision: string; build: string; profile_id: string };
    scenarios: string[];
    items: Job[];
    total: number;
    skills: string[];
    systems: string[];
    knowledge: boolean;
    approver: boolean;
    worker?: { recent: boolean; checked_at: string };
};
type Finding = {
    fingerprint?: string;
    rule: string;
    element?: string;
    task?: string;
    status?: string;
    environments?: number[];
    severity?: string;
};
type Pointer = {
    proposal_id: string;
    digest: string;
    kind: string;
    version: number;
    decision?: string;
};
type Report = Job & {
    sha: string;
    artifact: {
        profile_id: string;
        scenario: string;
        findings?: Finding[];
        checks?: Finding[];
        viewport?: number[];
        environments?: {
            width: number;
            height: number;
            mode: string;
            status: string;
        }[];
        journeys?: { outcome: string }[];
        coverage?: string;
        screenshot?: string;
    };
    reviews: { finding: string; disposition: string; reviewer: string }[];
    designs: Pointer[];
    manual?: object;
    design_lessons: React.ComponentProps<typeof DesignLessons>["active"];
};
type Props = { api: Api; project: string; tab: string };
function Evidence({ data, label }: { data: unknown; label: string }) {
    return (
        <details>
            <summary>{label}</summary>
            <pre>{JSON.stringify(data, null, 2)}</pre>
        </details>
    );
}
export function saveReport(data: unknown, name: string) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
    );
    a.download = name + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function Overlay({ png }: { png: string }) {
    const canvas = useRef<HTMLCanvasElement>(null);
    const [failed, fail] = useState(false);
    useEffect(() => {
        let live = true;
        const bytes = Uint8Array.from(atob(png), (c) => c.charCodeAt(0));
        createImageBitmap(new Blob([bytes], { type: "image/png" }))
            .then((image) => {
                const target = canvas.current;
                if (live && target) {
                    target.width = image.width;
                    target.height = image.height;
                    target.getContext("2d")?.drawImage(image, 0, 0);
                }
                image.close();
            })
            .catch(() => {
                if (live) fail(true);
            });
        return () => {
            live = false;
        };
    }, [png]);
    return failed ? (
        <p>Overlay unavailable. See comparison details.</p>
    ) : (
        <canvas
            ref={canvas}
            role="img"
            aria-label="Changed regions on the masked capture"
        />
    );
}
function Summary({ report }: { report: Report }) {
    const a = report.artifact;
    const statuses =
        a.checks?.map((x) => x.status) ??
        a.environments?.map((x) => x.status) ??
        a.journeys?.map(
            (x) =>
                (
                    ({
                        completed: "pass",
                        failed: "fail",
                        abandoned: "inapplicable",
                    }) as Record<string, string>
                )[x.outcome] ?? "unavailable",
        ) ??
        [];
    const eligible = statuses.filter((x) => x !== "inapplicable").length;
    const evaluated = statuses.filter(
        (x) => x === "pass" || x === "fail",
    ).length;
    const passed = statuses.filter((x) => x === "pass").length;
    const critical = (a.findings ?? a.checks ?? []).filter(
        (x) =>
            x.severity === "critical" ||
            (x.rule === "escape-focus" && x.status === "fail"),
    );
    return (
        <aside>
            <strong>
                {a.scenario} · {report.status}
            </strong>
            <p>
                {eligible
                    ? `Coverage ${evaluated}/${eligible} · ${eligible - evaluated} missing · ${passed}/${evaluated} evaluated passed`
                    : "Coverage unavailable · no applicable denominator"}{" "}
                ·{" "}
                {a.coverage === "partial" ||
                !evaluated ||
                eligible !== evaluated ||
                report.manual
                    ? "Score withheld"
                    : "Observed pass rate " +
                      Math.round((100 * passed) / evaluated) +
                      "%"}{" "}
                ·{" "}
                {critical.length
                    ? "Critical issues · " +
                      critical.map((f) => f.rule).join(", ")
                    : "No critical labels recorded"}
            </p>
            {a.environments && (
                <ul>
                    {a.environments.map((x, i) => (
                        <li key={i}>
                            {x.width} × {x.height} · {x.mode} · {x.status}
                        </li>
                    ))}
                </ul>
            )}
        </aside>
    );
}

export function UiWorkspace({ api, project, tab }: Props) {
    const link = webLink(),
        restore = link.get("project") === project;
    const [workflow, setWorkflow] = useState(
        restore ? (link.get("workflow") ?? "") : "",
    );
    const [repo, setRepo] = useState(restore ? (link.get("build") ?? "") : "");
    const [status, setStatus] = useState(
        restore ? (link.get("status") ?? "") : "",
    );
    const [offset, setOffset] = useState(
        restore
            ? Math.max(0, Math.min(100000, Number(link.get("offset")) || 0))
            : 0,
    );
    const [nonce, setNonce] = useState(0);
    const [data, setData] = useState<Workspace>();
    const [report, setReport] = useState<Report>();
    const [busy, setBusy] = useState(false),
        [error, setError] = useState("");
    const [extra, setExtra] = useState<unknown>(),
        [query, setQuery] = useState("");
    const [choice, setChoice] = useState(""),
        [filter, setFilter] = useState("");
    const [layout, setLayout] = useState("inline"),
        [kind, setKind] = useState("");
    const [memory, setMemory] = useState<
        React.ComponentProps<typeof DesignLessons>["history"]
    >([]);
    const [evidence, setEvidence] = useState<
        React.ComponentProps<typeof DesignLessons>["findings"]
    >([]);
    const [selected, setSelected] = useState(""),
        [reason, setReason] = useState("");
    const [visual, setVisual] = useState<{
        digest: string;
        version?: number;
        overlay_png?: string;
    }>();
    const [run, setRun] = useState(
        restore && link.get("ui-ux") === tab ? (link.get("run") ?? "") : "",
    );
    const epoch = useRef(0);
    const base = "/agents/" + project + "/ui-ux/";
    const post = <T,>(path: string, body: object) =>
        api.request<T>(base + path, "POST", body);
    const scenario = scenarios[tab] ?? "";
    const refresh = () => setNonce((n) => n + 1);
    const clear = () => {
        setReport(undefined);
        setExtra(undefined);
        setSelected("");
        setVisual(undefined);
        setReason("");
    };
    async function attempt(fn: (active: () => boolean) => Promise<void>) {
        const id = ++epoch.current,
            active = () => epoch.current === id;
        setBusy(true);
        setError("");
        try {
            await fn(active);
        } catch (e) {
            if (active()) {
                clear();
                setData(undefined);
                setRun("");
                setError(errorText(e));
            }
        } finally {
            if (active()) setBusy(false);
        }
    }
    useEffect(() => {
        clear();
        setData(undefined);
        void attempt(async (active) => {
            const initial = await post<Workspace>("workspace", {});
            if (!active()) return;
            const target =
                initial.repositories.find(
                    (r) => r.repo + ":" + r.ref === repo,
                ) ?? initial.repositories[0];
            if (!target) {
                setData(initial);
                return;
            }
            const { repo: id, ref } = target;
            const result = await post<Workspace>("workspace", {
                repo: id,
                ref,
                scenario,
                offset,
                status,
            });
            if (!active()) return;
            setRepo(id + ":" + ref);
            setData(result);
            if (run && /^[a-f0-9-]{36}$/.test(run)) {
                const detail = await post<Report>("inspections/" + run, {
                    action: "artifact",
                });
                if (
                    active() &&
                    detail.sha === result.profile?.revision &&
                    detail.artifact.profile_id === result.profile.profile_id &&
                    (!scenario || detail.artifact.scenario === scenario)
                )
                    setReport(detail);
            }
        });
        return () => {
            epoch.current++;
        };
    }, [nonce, offset, status]);
    useEffect(() => {
        const params = new URLSearchParams({ "ui-ux": tab, project });
        if (workflow) params.set("workflow", workflow);
        if (repo && data) params.set("build", repo);
        if (offset) params.set("offset", String(offset));
        if (status) params.set("status", status);
        if (run && report) params.set("run", run);
        history.replaceState(null, "", "#" + params);
    }, [data, repo, run, report, status, tab, project, workflow, offset]);
    useEffect(() => {
        if (!report) return;
        const timer = setTimeout(
            () => {
                clear();
                setRun("");
                setError("Evidence expired. Refresh to load retained audits.");
            },
            Math.max(0, Date.parse(report.expires_at) - Date.now()),
        );
        return () => clearTimeout(timer);
    }, [report]);
    const scenarioChoice = scenario || choice || data?.scenarios[0] || "";
    const available = data?.scenarios.includes(scenarioChoice);
    const pin = data?.repositories.find((r) => r.repo + ":" + r.ref === repo);
    const scope = {
        repo: pin?.repo,
        ref: pin?.ref,
        revision: data?.profile?.revision,
    };
    const path = "inspections/" + run + "/";
    function action(endpoint: string, body: object, reload = false) {
        void attempt(async (active) => {
            const value =
                endpoint === "inspections" && workflow
                    ? await api.request(
                          base + endpoint,
                          "POST",
                          body,
                          undefined,
                          undefined,
                          undefined,
                          workflow,
                      )
                    : await post(endpoint, body);
            if (!active()) return;
            if (reload) refresh();
            else setExtra(value);
        });
    }
    const kinds = ["wireframe", "mockup", "prototype"].filter((k) =>
        data?.skills.includes("ui_" + k),
    );
    const proposal = report?.designs.find((p) => p.proposal_id === selected);
    const pointer = proposal
        ? { proposal_id: proposal.proposal_id, digest: proposal.digest }
        : {};
    const artifact = report?.artifact;
    const handle = artifact?.screenshot;
    const items = (artifact?.findings ?? artifact?.checks ?? []).filter(
        (f) => f.fingerprint,
    );
    const visible = items.filter((f) =>
        JSON.stringify([
            f,
            artifact?.viewport,
            f.environments?.map((i) => artifact?.environments?.[i]),
            "chat",
            f.severity ??
                (f.rule === "escape-focus" && f.status === "fail"
                    ? "critical"
                    : "unrated"),
        ])
            .toLowerCase()
            .includes(filter.toLowerCase()),
    );
    function selectDesign(d: Pointer, change?: object) {
        void attempt(async (active) => {
            const key = { proposal_id: d.proposal_id, digest: d.digest };
            if (change) await post(path + "lessons", { ...key, ...change });
            if (!active()) return;
            const review = await post<{ current_evidence: typeof evidence }>(
                path + "designs",
                { ...key, action: "review" },
            );
            if (!active()) return;
            const lessons =
                d.decision === "approve" &&
                data?.skills.includes("ui_design_handoff")
                    ? await post<{ lessons: typeof memory }>(path + "lessons", {
                          ...key,
                          action: "history",
                      })
                    : null;
            const fresh = change
                ? await post<Report>("inspections/" + run, {
                      action: "artifact",
                  })
                : report;
            if (active()) {
                setReport(fresh);
                setSelected(d.proposal_id);
                setExtra(review);
                setMemory(lessons?.lessons ?? []);
                setEvidence(review.current_evidence);
            }
        });
    }
    function compare(operation: string) {
        void attempt(async (active) => {
            const meta = await post<{ digest: string }>(path + "screenshots", {
                action: "describe",
                handle,
            });
            if (!active()) return;
            const result = await post<{
                version: number;
                overlay_png?: string;
            }>("visual", {
                action: operation,
                handle,
                digest: meta.digest,
                overlay: operation === "compare",
                expected_version:
                    operation === "approve" ? visual?.version : undefined,
            });
            if (active()) {
                setVisual({ ...result, digest: meta.digest });
                setExtra({ ...result, overlay_png: undefined });
            }
        });
    }
    return (
        <section className="ux-work" aria-label="UI/UX workspace">
            <div role="status">
                {busy
                    ? "Loading project evidence…"
                    : error ||
                      (!data?.repositories.length
                          ? "No accessible project repositories. Check UI review and Git grants."
                          : data.worker?.recent
                            ? "Worker last polled " + data.worker.checked_at
                            : "Worker unavailable or no recent poll. Queued jobs can time out.")}
            </div>
            <button disabled={busy} onClick={refresh}>
                {error ? "Retry workspace" : "Refresh audits"}
            </button>
            {data && (
                <fieldset disabled={busy}>
                    <legend>
                        {tab} · {project}
                    </legend>
                    <label>
                        Repository and branch
                        <select
                            value={repo}
                            onChange={(e) => {
                                setRepo(e.target.value);
                                setRun("");
                                setOffset(0);
                                setChoice("");
                                refresh();
                            }}
                        >
                            {data.repositories.map((r) => (
                                <option
                                    key={r.repo + r.ref}
                                    value={r.repo + ":" + r.ref}
                                >
                                    {r.name} · {r.ref}
                                </option>
                            ))}
                        </select>
                    </label>
                    {data.profile && (
                        <>
                            {workflow && (
                                <p>
                                    Linked workflow {workflow}{" "}
                                    <button onClick={() => setWorkflow("")}>
                                        Clear link
                                    </button>
                                </p>
                            )}
                            <p>
                                Revision {data.profile.revision.slice(0, 12)} ·{" "}
                                {data.profile.build
                                    ? "Build " + data.profile.build.slice(0, 19)
                                    : "No pinned build"}
                            </p>
                            {["Projects", "Settings", "Overview"].includes(
                                tab,
                            ) && (
                                <Evidence
                                    label="Project files, limits and configuration"
                                    data={data.profile}
                                />
                            )}
                            {tab === "Settings" && (
                                <p>
                                    {data.skills.join(" · ")} ·{" "}
                                    {data.approver
                                        ? "Approver"
                                        : "No approval rights"}{" "}
                                    · 24-hour job retention
                                </p>
                            )}
                            {tab === "Knowledge" && (
                                <>
                                    <label>
                                        Guidance query
                                        <input
                                            value={query}
                                            onChange={(e) =>
                                                setQuery(e.target.value)
                                            }
                                        />
                                    </label>
                                    <button
                                        disabled={
                                            !data.knowledge || !query.trim()
                                        }
                                        onClick={() =>
                                            action("knowledge/search", {
                                                query,
                                            })
                                        }
                                    >
                                        Search citations
                                    </button>
                                    {!data.knowledge && (
                                        <p>
                                            Requires design search and research
                                            knowledge grants.
                                        </p>
                                    )}
                                </>
                            )}
                            {tab === "Design System" &&
                                (data.systems.length ? (
                                    data.systems.map((skill) => (
                                        <button
                                            key={skill}
                                            onClick={() =>
                                                action(
                                                    "design-system/" + skill,
                                                    scope,
                                                )
                                            }
                                        >
                                            {skill}
                                        </button>
                                    ))
                                ) : (
                                    <p>No design system skills granted.</p>
                                ))}
                            <label>
                                Audit scenario
                                <select
                                    value={scenarioChoice}
                                    disabled={!!scenario}
                                    onChange={(e) => setChoice(e.target.value)}
                                >
                                    {Array.from(
                                        new Set([
                                            ...data.scenarios,
                                            scenarioChoice,
                                        ]),
                                    ).map((s) => (
                                        <option key={s}>{s}</option>
                                    ))}
                                </select>
                            </label>
                            <button
                                disabled={!available}
                                onClick={() =>
                                    action(
                                        "inspections",
                                        {
                                            ...scope,
                                            operation_id: crypto.randomUUID(),
                                            scenario: scenarioChoice,
                                        },
                                        true,
                                    )
                                }
                            >
                                Start audit
                            </button>
                            {!available && (
                                <p>
                                    Audit unavailable. Requires a pinned build,
                                    scenario skill and deployment grant.
                                </p>
                            )}
                            <label>
                                Audit status
                                <select
                                    value={status}
                                    onChange={(e) => {
                                        setRun("");
                                        setOffset(0);
                                        setStatus(e.target.value);
                                    }}
                                >
                                    {[
                                        "",
                                        "queued",
                                        "running",
                                        "passed",
                                        "failed",
                                        "blocked",
                                        "cancelled",
                                        "timed_out",
                                    ].map((s) => (
                                        <option key={s} value={s}>
                                            {s || "All statuses"}
                                        </option>
                                    ))}
                                </select>
                            </label>
                            <h4>{data.total} audits · current build</h4>
                            {!data.items.length && (
                                <p>
                                    No matching audit history. Expired records
                                    are excluded.
                                </p>
                            )}
                            {data.items.map((j) => (
                                <div className="ux-row" key={j.run_id}>
                                    <span>
                                        {j.scenario} · {j.status} ·{" "}
                                        {j.created_at}
                                    </span>
                                    {["running", "queued"].includes(
                                        j.status,
                                    ) ? (
                                        <button
                                            onClick={() =>
                                                action(
                                                    "inspections/" + j.run_id,
                                                    { action: "cancel" },
                                                    true,
                                                )
                                            }
                                        >
                                            Cancel audit
                                        </button>
                                    ) : (
                                        <button
                                            onClick={() => {
                                                setRun(j.run_id);
                                                refresh();
                                            }}
                                        >
                                            Inspect evidence
                                        </button>
                                    )}
                                </div>
                            ))}
                            <button
                                disabled={!offset}
                                onClick={() => (
                                    setRun(""),
                                    setOffset(offset - 10)
                                )}
                            >
                                Previous audits
                            </button>
                            <button
                                disabled={offset + 10 >= data.total}
                                onClick={() => (
                                    setRun(""),
                                    setOffset(offset + 10)
                                )}
                            >
                                Next audits
                            </button>
                        </>
                    )}
                    {report && artifact && (
                        <>
                            <Summary report={report} />
                            <p>
                                Evidence {run} · expires {report.expires_at}
                            </p>
                            <button
                                onClick={() =>
                                    void attempt(async (active) => {
                                        const fresh = await post(
                                            "inspections/" + run,
                                            { action: "artifact" },
                                        );
                                        if (active())
                                            saveReport(fresh, "ui-audit");
                                    })
                                }
                            >
                                Export audit report
                            </button>
                            <Evidence
                                label="Audit evidence and steps"
                                data={artifact}
                            />
                            <Evidence
                                label="Review history and project decisions"
                                data={[
                                    report.reviews,
                                    report.design_lessons,
                                    report.manual,
                                ]}
                            />
                            {tab === "Implementation History" && (
                                <p>
                                    Design approvals are recorded below.
                                    Repository handoff and patch tests require
                                    Phase 16.
                                </p>
                            )}
                            <label>
                                Filter by severity, page, state, viewport or
                                rule
                                <input
                                    type="search"
                                    value={filter}
                                    onChange={(e) => setFilter(e.target.value)}
                                />
                            </label>
                            <p>
                                {visible.length} of {items.length} findings
                            </p>
                            {visible.map((f) => (
                                <article key={f.fingerprint}>
                                    <strong>
                                        {f.element ?? f.task ?? "Chat"} ·{" "}
                                        {f.rule}
                                    </strong>
                                    <p>
                                        {report.reviews.find(
                                            (x) => x.finding === f.fingerprint,
                                        )?.disposition ?? "Awaiting review"}
                                    </p>
                                    <Evidence
                                        label="Finding details"
                                        data={f}
                                    />
                                    {[
                                        "assigned",
                                        "confirmed",
                                        "retest",
                                        "resolved",
                                    ].map((disposition) => (
                                        <button
                                            key={disposition}
                                            onClick={() =>
                                                action(
                                                    path + "triage",
                                                    {
                                                        finding: f.fingerprint,
                                                        disposition,
                                                    },
                                                    true,
                                                )
                                            }
                                        >
                                            {disposition === "assigned"
                                                ? "Assign to me"
                                                : disposition}
                                        </button>
                                    ))}
                                </article>
                            ))}
                            {handle && (
                                <>
                                    <button
                                        onClick={() =>
                                            action(path + "screenshots", {
                                                action: "describe",
                                                handle,
                                            })
                                        }
                                    >
                                        Inspect masked capture
                                    </button>
                                    {data.skills.includes(
                                        "ui_visual_regression",
                                    ) ? (
                                        <>
                                            <button
                                                onClick={() =>
                                                    compare("compare")
                                                }
                                            >
                                                Compare overlay
                                            </button>
                                            <button
                                                onClick={() =>
                                                    compare("history")
                                                }
                                            >
                                                Baseline history
                                            </button>
                                            <button
                                                disabled={
                                                    !data.approver ||
                                                    visual?.version ===
                                                        undefined ||
                                                    report.status !== "passed"
                                                }
                                                onClick={() =>
                                                    compare("approve")
                                                }
                                            >
                                                Approve baseline
                                            </button>
                                            <p>
                                                Requires approver rights,
                                                passing capture and a current
                                                comparison.
                                            </p>
                                        </>
                                    ) : (
                                        <p>
                                            Visual comparison permission
                                            required.
                                        </p>
                                    )}
                                    {visual?.overlay_png && (
                                        <Overlay png={visual.overlay_png} />
                                    )}
                                </>
                            )}
                            {report.manual && (
                                <form
                                    onSubmit={(e) => {
                                        e.preventDefault();
                                        action(
                                            path + "reviews",
                                            Object.fromEntries(
                                                new FormData(e.currentTarget),
                                            ),
                                            true,
                                        );
                                    }}
                                >
                                    <h4>Manual accessibility review</h4>
                                    <label>
                                        Task
                                        <select name="task">
                                            {[
                                                "keyboard",
                                                "screen_reader",
                                                "focus_return",
                                                "alternatives",
                                                "comprehension",
                                            ].map((t) => (
                                                <option key={t}>{t}</option>
                                            ))}
                                        </select>
                                    </label>
                                    {[
                                        "browser",
                                        "technology",
                                        "observation",
                                    ].map((n) => (
                                        <label key={n}>
                                            {n}
                                            <input required name={n} />
                                        </label>
                                    ))}
                                    <label>
                                        Outcome
                                        <select name="outcome">
                                            {[
                                                "needs_review",
                                                "pass",
                                                "fail",
                                                "unavailable",
                                                "inapplicable",
                                            ].map((t) => (
                                                <option key={t}>{t}</option>
                                            ))}
                                        </select>
                                    </label>
                                    <button>Record observation</button>
                                </form>
                            )}
                            <h4>Design studio</h4>
                            {report.designs.map((d) => (
                                <button
                                    key={d.proposal_id}
                                    aria-pressed={selected === d.proposal_id}
                                    onClick={() => {
                                        selectDesign(d);
                                    }}
                                >
                                    {d.kind} v{d.version} ·{" "}
                                    {d.decision ?? "pending"}
                                </button>
                            ))}
                            {proposal?.decision === "approve" &&
                                data.skills.includes("ui_design_handoff") && (
                                    <DesignLessons
                                        key={selected}
                                        approve={data.approver}
                                        findings={evidence}
                                        history={memory}
                                        active={report.design_lessons}
                                        submit={(change) =>
                                            selectDesign(proposal, change)
                                        }
                                    />
                                )}
                            {!kinds.length ? (
                                <p>
                                    Design generation requires an assigned
                                    design skill.
                                </p>
                            ) : (
                                <>
                                    <label>
                                        Format
                                        <select
                                            value={kind || kinds[0]}
                                            onChange={(e) =>
                                                setKind(e.target.value)
                                            }
                                        >
                                            {kinds.map((k) => (
                                                <option key={k}>{k}</option>
                                            ))}
                                        </select>
                                    </label>
                                    <label>
                                        Layout
                                        <select
                                            value={layout}
                                            onChange={(e) =>
                                                setLayout(e.target.value)
                                            }
                                        >
                                            <option>inline</option>
                                            <option>stacked</option>
                                        </select>
                                    </label>
                                    <button
                                        disabled={!visible.length}
                                        onClick={() =>
                                            action(
                                                path + "designs",
                                                {
                                                    ...pointer,
                                                    action: proposal
                                                        ? "revise"
                                                        : "create",
                                                    kind: kind || kinds[0],
                                                    layout,
                                                    operation_id:
                                                        crypto.randomUUID(),
                                                    findings: visible
                                                        .slice(0, 8)
                                                        .map(
                                                            (f) =>
                                                                f.fingerprint,
                                                        ),
                                                },
                                                true,
                                            )
                                        }
                                    >
                                        {proposal
                                            ? "Revise design"
                                            : "Create design"}{" "}
                                        · first {Math.min(8, visible.length)}{" "}
                                        visible findings
                                    </button>
                                    {proposal?.decision === "approve" &&
                                        data.skills.includes(
                                            "ui_design_handoff",
                                        ) && (
                                            <button
                                                onClick={() =>
                                                    void attempt(
                                                        async (active) => {
                                                            const handoff =
                                                                await post(
                                                                    path +
                                                                        "designs",
                                                                    {
                                                                        action: "export",
                                                                        ...pointer,
                                                                    },
                                                                );
                                                            if (active())
                                                                saveReport(
                                                                    handoff,
                                                                    "approved-design",
                                                                );
                                                        },
                                                    )
                                                }
                                            >
                                                Export approved design
                                            </button>
                                        )}
                                    {proposal &&
                                        data.approver &&
                                        !proposal.decision && (
                                            <>
                                                <label>
                                                    Decision rationale
                                                    <input
                                                        value={reason}
                                                        onChange={(e) =>
                                                            setReason(
                                                                e.target.value,
                                                            )
                                                        }
                                                    />
                                                </label>
                                                {["approve", "reject"].map(
                                                    (a) => (
                                                        <button
                                                            key={a}
                                                            disabled={
                                                                reason.trim()
                                                                    .length < 5
                                                            }
                                                            onClick={() =>
                                                                action(
                                                                    path +
                                                                        "designs",
                                                                    {
                                                                        ...pointer,
                                                                        action: a,
                                                                        rationale:
                                                                            reason,
                                                                    },
                                                                    true,
                                                                )
                                                            }
                                                        >
                                                            {a} design
                                                        </button>
                                                    ),
                                                )}
                                            </>
                                        )}
                                </>
                            )}
                        </>
                    )}
                    {extra !== undefined && (
                        <Evidence label="Action result" data={extra} />
                    )}
                </fieldset>
            )}
        </section>
    );
}
