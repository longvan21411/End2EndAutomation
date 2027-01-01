import { ProjectPlan } from "./project-plan";
import { ProjectTrace } from "./project-trace";
import { ProjectTests } from "./project-tests";
import { useState } from "react";
import type { Workspace } from "./project-knowledge";

type Option = {
    kind: "baselines" | "specifications";
    record_id: string;
    title: string;
    scope: "owner" | "reviewer";
};
type Options = { profile_revision: number; items: Option[]; more: boolean };
type Pin = {
    requirement_id: string;
    revision: number;
    sha256: string;
    link: string;
    locator?: unknown;
    packet_digest: string;
};
type Item = {
    key: string;
    wording: string;
    levels: string[];
    level_basis: string;
    pin: Pin;
    newer?: { revision: number; wording: string; status: string };
};
type Evidence = {
    business_goal: string;
    software_scope: string;
    decision: string;
    review_id: string | null;
    items: Item[];
};
type Response<T> = { result: T; gaps: string[] };

export function ProjectRequirements({
    api,
    base,
    version,
    actions,
}: Workspace) {
    const [options, setOptions] = useState<Options>();
    const [index, select] = useState(0);
    const [page, setPage] = useState(0);
    const [data, show] = useState<Evidence>();
    const [verified, setVerified] = useState("");
    const [busy, wait] = useState(false);
    const [notice, tell] = useState("");
    const path = base + "/requirements";
    const selected = options?.items[index];
    async function run(task: () => Promise<void>) {
        wait(true);
        tell("");
        setVerified("");
        try {
            await task();
        } catch {
            show(undefined);
            setOptions(undefined);
            tell(
                "Evidence unavailable. Check permissions and reload the active profile.",
            );
        } finally {
            wait(false);
        }
    }
    function load(n: number) {
        return run(async () => {
            show(undefined);
            setOptions(undefined);
            const response = await api.request<Response<Options>>(
                path +
                    "/options?configuration_version=" +
                    version +
                    "&page=" +
                    n,
            );
            setPage(n);
            select(0);
            setOptions(response.result);
            tell(response.gaps.join(" "));
        });
    }
    async function refresh(item: Option) {
        show(undefined);
        const response = await api.request<Response<Evidence>>(
            path + "/evidence",
            "POST",
            {
                configuration_version: version,
                profile_revision: options?.profile_revision,
                [item.kind === "baselines" ? "baseline_id" : "packet_id"]:
                    item.record_id,
            },
        );
        show(response.result);
        tell(response.gaps.join(" "));
    }
    function verify(pin: Pin) {
        if (!selected) return;
        return run(async () => {
            const result = await api.request<
                Pin & { members?: Pin[]; digest?: string }
            >(pin.link);
            const source =
                selected?.scope === "owner"
                    ? result
                    : result.members?.find(
                          (m) =>
                              m.requirement_id === pin.requirement_id &&
                              result.digest === pin.packet_digest,
                      );
            if (
                !source ||
                source.requirement_id !== pin.requirement_id ||
                source.revision !== pin.revision ||
                source.sha256 !== pin.sha256
            )
                throw Error();
            await refresh(selected);
            setVerified(pin.requirement_id);
        });
    }
    return (
        <section
            id="project-requirements"
            tabIndex={-1}
            aria-label="Requirement evidence"
        >
            <h3>Requirement evidence</h3>
            <fieldset disabled={busy}>
                <button onClick={() => load(0)}>Load active profile</button>
                {options && (
                    <>
                        <p>
                            Profile revision {options.profile_revision} · Page{" "}
                            {page + 1}
                        </p>
                        {page > 0 && (
                            <button onClick={() => load(page - 1)}>
                                Previous records
                            </button>
                        )}
                        {options.more && (
                            <button onClick={() => load(page + 1)}>
                                More records
                            </button>
                        )}
                        {selected && (
                            <>
                                <label>
                                    Baseline or packet
                                    <select
                                        value={index}
                                        onChange={(e) => {
                                            select(Number(e.target.value));
                                            show(undefined);
                                            tell("");
                                            setVerified("");
                                        }}
                                    >
                                        {options.items.map((o, i) => (
                                            <option key={o.record_id} value={i}>
                                                {o.kind === "baselines"
                                                    ? "Baseline"
                                                    : "Packet"}{" "}
                                                · {o.title} ·{" "}
                                                {o.record_id.slice(0, 8)}
                                            </option>
                                        ))}
                                    </select>
                                </label>
                                <p>
                                    {selected.scope === "owner"
                                        ? "Owner"
                                        : "Reviewer only"}
                                </p>
                                <button
                                    onClick={() => run(() => refresh(selected))}
                                >
                                    {data
                                        ? "Refresh evidence"
                                        : "Inspect evidence"}
                                </button>
                            </>
                        )}
                    </>
                )}
                <p role="status">{busy ? "Checking access…" : notice}</p>
                {data && (
                    <>
                        <p>Proposed business goal · {data.business_goal}</p>
                        <p>Proposed software scope · {data.software_scope}</p>
                        <p>
                            {data.review_id
                                ? "Reviewed · " +
                                  data.decision +
                                  " · " +
                                  data.review_id
                                : "Unreviewed draft"}
                        </p>
                        {data.items.map(
                            ({
                                key,
                                pin,
                                levels,
                                level_basis,
                                wording,
                                newer,
                            }) => (
                                <article key={pin.requirement_id}>
                                    <h4>
                                        {key} · Revision {pin.revision}
                                    </h4>
                                    <p>
                                        {levels.join(", ")} ({level_basis})
                                    </p>
                                    <p>{wording}</p>
                                    {newer && (
                                        <p>
                                            Newer draft · Revision{" "}
                                            {newer.revision} · {newer.status}
                                            <br />
                                            {newer.wording}
                                        </p>
                                    )}
                                    <button onClick={() => verify(pin)}>
                                        Verify native source for {key}
                                    </button>
                                    {verified === pin.requirement_id && (
                                        <p role="status">
                                            Source verified · {pin.link} ·{" "}
                                            {JSON.stringify(pin.locator)} ·
                                            SHA-256 {pin.sha256}
                                        </p>
                                    )}
                                </article>
                            ),
                        )}
                    </>
                )}
            </fieldset>
            {actions.includes("plan.preview") &&
                actions.includes("tests.read") &&
                options &&
                selected?.kind === "baselines" && (
                    <ProjectPlan
                        key={selected.record_id}
                        {...{
                            api,
                            base,
                            version,
                            actions,
                            baseline: selected.record_id,
                            profile_revision: options.profile_revision,
                        }}
                    />
                )}
            {actions.includes("tests.read") &&
                options &&
                selected?.kind === "baselines" && (
                    <ProjectTests
                        key={selected.record_id}
                        {...{
                            api,
                            base,
                            version,
                            actions,
                            baseline: selected.record_id,
                            profile_revision: options.profile_revision,
                        }}
                    />
                )}
            {actions.includes("trace.read") && options && selected && (
                <ProjectTrace
                    key={"trace" + selected.record_id}
                    {...{
                        api,
                        base,
                        version,
                        actions,
                        profile_revision: options.profile_revision,
                        baseline:
                            selected.kind === "baselines"
                                ? selected.record_id
                                : undefined,
                    }}
                />
            )}
        </section>
    );
}
