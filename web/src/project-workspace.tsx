import { useEffect, useState } from "react";
import type { Api } from "./api";

const labels = {
    knowledge: ["Knowledge", "active sources"],
    architecture: ["Architecture", "architecture sources"],
    terms: ["Terms", "glossary sources"],
    interfaces: ["Interfaces", "API sources"],
    requirements: ["Requirements", "baselines and packets"],
    repository: ["Repository", "assigned repositories"],
    lessons: ["Lessons", "approved lessons"],
};
type Card = {
    panel: keyof typeof labels;
    link: string;
    state: "ready" | "empty" | "unavailable";
    count?: number;
    more?: boolean;
    details?: string[];
};
type Overview = {
    items: Card[];
    revision: number;
    capabilities: { admin: boolean; reviewer: boolean; contributor: boolean };
};

export function ProjectWorkspace({
    api,
    base,
    version,
    revision,
    generation,
    onDeny,
    onRefresh,
}: {
    api: Api;
    base: string;
    version: string;
    revision: number;
    generation: number;
    onDeny: () => void;
    onRefresh: () => void;
}) {
    const [data, show] = useState<Overview>();
    const [loading, wait] = useState(true);
    const [attempt, retry] = useState(0);

    useEffect(() => {
        const controller = new AbortController();
        const scoped = api.scoped(controller.signal, onDeny);
        wait(true);
        show(undefined);
        scoped
            .request<{ result: Overview }>(
                base + "/overview?configuration_version=" + version,
            )
            .then(({ result }) => {
                if (controller.signal.aborted) return;
                if (result.revision !== revision) onDeny();
                else show(result);
            })
            .catch(() => {
                if (!controller.signal.aborted) show(undefined);
            })
            .finally(() => {
                if (!controller.signal.aborted) wait(false);
            });
        return () => controller.abort();
    }, [base, version, revision, generation, attempt]);
    return (
        <section aria-label="Project workspace" className="project-workspace">
            <h3>Project overview</h3>
            <p role="status">
                {loading
                    ? "Loading overview…"
                    : !data
                      ? "Overview unavailable. Retry when connected."
                      : !data.items.length
                        ? "No panels available for this account."
                        : data.items.some((i) => i.state === "unavailable")
                          ? "Some panels are unavailable."
                          : "Overview ready."}
            </p>
            <button
                className="outline"
                aria-disabled={loading}
                onClick={() => {
                    if (loading) return;
                    if (data) onRefresh();
                    else retry((n) => n + 1);
                }}
            >
                {loading
                    ? "Loading overview"
                    : data
                      ? "Refresh overview"
                      : "Retry overview"}
            </button>
            {data && (
                <>
                    <p>
                        Project access · Member
                        {data.capabilities.admin && " · Administrator"}
                        {data.capabilities.reviewer && " · Reviewer"}
                        {data.capabilities.contributor && " · Contributor"}
                    </p>
                    <nav aria-label="Project panels">
                        {data.items.map((card) => {
                            const [title, unit] = labels[card.panel];
                            return (
                                <div key={card.panel}>
                                    <a
                                        href={card.link}
                                        onClick={(e) => {
                                            e.preventDefault();
                                            const region =
                                                document.getElementById(
                                                    card.link.slice(1),
                                                );
                                            region?.focus();
                                            region?.scrollIntoView({
                                                block: "start",
                                            });
                                        }}
                                    >
                                        {title}
                                    </a>
                                    <p>
                                        {card.state === "unavailable"
                                            ? "Summary unavailable"
                                            : card.state === "empty"
                                              ? "No visible " + unit
                                              : card.count +
                                                (card.more ? "+ " : " ") +
                                                unit}
                                    </p>
                                    {!!card.details?.length && (
                                        <small>
                                            {card.panel === "knowledge"
                                                ? "No visible sources for "
                                                : "Open for "}
                                            {card.details.join(", ")}
                                        </small>
                                    )}
                                </div>
                            );
                        })}
                    </nav>
                </>
            )}
        </section>
    );
}
