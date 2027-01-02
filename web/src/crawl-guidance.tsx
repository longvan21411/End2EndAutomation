import { useEffect, useState } from "react";
import { BookOpen, Check, Lightbulb } from "lucide-react";
import type { Api } from "./api";

export function NextStep({
    steps,
    step,
    hint,
}: {
    steps: string[];
    step: number;
    hint: string;
}) {
    return (
        <div className="kb-guide">
            <ol aria-label="Import steps">
                {steps.map((label, i) => (
                    <li
                        key={label}
                        aria-current={i === step ? "step" : undefined}
                        className={i < step ? "complete" : undefined}
                    >
                        <span>
                            {i < step ? <Check aria-label="Complete" /> : i + 1}
                        </span>
                        {label}
                    </li>
                ))}
            </ol>
            <p aria-live="polite">
                <Lightbulb aria-hidden />
                {hint}
            </p>
        </div>
    );
}

export function useExpired(expires?: string) {
    const [expired, setExpired] = useState<string>();
    useEffect(() => {
        if (!expires) return;
        const timer = setTimeout(
            () => setExpired(expires),
            Math.max(0, Date.parse(expires) - Date.now()),
        );
        return () => clearTimeout(timer);
    }, [expires]);
    return (
        !!expires && (expired === expires || Date.parse(expires) <= Date.now())
    );
}

type SavedPage = {
    page_id: string;
    url: string;
    revision: number;
    chunk_count: number;
    points: string[];
};
type Result = { items: SavedPage[]; next_cursor: string | null };

export function SavedKnowledge({ api, source }: { api: Api; source: string }) {
    const [result, setResult] = useState<Result>();
    const [failed, setFailed] = useState(false);
    const [cursors, setCursors] = useState<string[]>([]);
    const [version, reload] = useState(0);
    const cursor = cursors.at(-1);
    useEffect(() => {
        let current = true;
        setFailed(false);
        setResult(undefined);
        api.request<Result>(
            source +
                "/knowledge?limit=5" +
                (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""),
        )
            .then((data) => {
                if (current) setResult(data);
            })
            .catch(() => {
                if (current) setFailed(true);
            });
        return () => {
            current = false;
        };
    }, [api, source, cursor, version]);
    const next = result?.next_cursor;
    return (
        <section className="kb-saved" aria-label="Saved knowledge base">
            <h3>
                <BookOpen aria-hidden />
                Knowledge base
            </h3>
            {failed ? (
                <p role="alert">
                    Could not read saved knowledge. Check source access and try
                    again.
                </p>
            ) : !result ? (
                <p aria-live="polite">Checking saved revisions…</p>
            ) : !result.items.length ? (
                <p>
                    No accessible pages are saved here yet. Check import history
                    for skipped or failed pages.
                </p>
            ) : (
                <>
                    <p>
                        Key points from saved headings and excerpts, newest
                        pages first.
                    </p>
                    {result.items.map((page) => (
                        <div className="kb-point-group" key={page.page_id}>
                            <strong>{page.url}</strong>
                            <small>
                                Revision {page.revision} · {page.chunk_count}{" "}
                                {page.chunk_count === 1 ? "chunk" : "chunks"}
                            </small>
                            {page.points.length ? (
                                <ul>
                                    {page.points.map((point) => (
                                        <li key={point}>{point}</li>
                                    ))}
                                </ul>
                            ) : (
                                <p>No text excerpt available.</p>
                            )}
                        </div>
                    ))}
                </>
            )}
            <div className="agent-actions">
                {!!cursor && (
                    <button onClick={() => setCursors(cursors.slice(0, -1))}>
                        Previous saved pages
                    </button>
                )}
                {next && (
                    <button onClick={() => setCursors([...cursors, next])}>
                        More saved pages
                    </button>
                )}
                <button
                    onClick={() => {
                        setCursors([]);
                        reload((n) => n + 1);
                    }}
                >
                    Reload knowledge
                </button>
            </div>
        </section>
    );
}

export function sourceRequirement(
    name: string,
    url: string,
    provider: "url" | "sharepoint" | "confluence",
) {
    if (!name.trim() && !url.trim())
        return "Enter a source name and an HTTPS URL. Both fields are required.";
    if (!name.trim())
        return "Give this source a name so you can find it later.";
    if (!url.trim())
        return "Enter the HTTPS URL of the page or document you want to import.";
    if (!url.trim().startsWith("https://") || !URL.canParse(url.trim()))
        return "Enter a complete URL beginning with https:// and a valid host.";
    if (new URL(url.trim()).username || new URL(url.trim()).password)
        return "Remove credentials from the URL before saving.";
    if (provider === "url" && /[?#]/.test(url))
        return "Remove the query string or #fragment from the public URL.";
    if (provider === "url" && !url.trim().slice(8).includes("/"))
        return "Add a path or a trailing slash after the hostname.";
    return "";
}
