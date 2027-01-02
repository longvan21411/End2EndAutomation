import { useEffect, useState } from "react";
import type { Api } from "./api";
type Report = {
    schedule?: {
        last_complete: string;
        generation: number;
        interval_minutes: number;
        next_due?: string;
        last_attempt?: string;
        add_pages: boolean;
        replace_pages: boolean;
    };
    intervals: number[];
    eligible: number;
    searchable: number;
    percent: number | null;
    latest?: string;
    inventory_id?: string;
    as_of?: string;
    directory?: string;
    next_cursor?: string;
    items: {
        url: string;
        observation?: string;
        searchable: boolean;
        page_id?: string;
        revision?: number;
        chunk_count?: number;
    }[];
    absent?: {
        url: string;
        page_id: string;
        revision: number;
        access_state: string;
    }[];
};
export function WebsiteCoverage({
    api,
    source,
    watch,
    monitor,
    setupInventory,
    onSchedule,
    onSaving,
}: {
    onSaving?: (value: boolean) => void;
    setupInventory?: string;
    onSchedule?: (enabled: boolean) => void;
    api: Api;
    source: string;
    watch?: string;
    monitor: (id: string) => void;
}) {
    const [report, set] = useState<Report>();
    const [reload, refresh] = useState(0);
    const [cursor, page] = useState("");
    const [error, fail] = useState("");
    const [busy, wait] = useState(false);
    useEffect(() => {
        let alive = true;
        api.request<Report>(
            source +
                "/coverage?limit=10" +
                (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""),
        )
            .then((r) => {
                if (alive) {
                    set(r);
                    onSchedule?.(!!r.schedule?.next_due);
                    fail("");
                }
            })
            .catch(() => {
                if (alive) {
                    set(undefined);
                    fail("Coverage unavailable. Check permissions.");
                }
            });
        return () => {
            alive = false;
        };
    }, [source, watch, cursor, reload, api]);
    async function change(enabled: boolean, form?: FormData) {
        if (!report || busy) return;
        wait(true);
        onSaving?.(true);
        try {
            await api.request(source + "/website-schedule", "PUT", {
                enabled,
                generation: report.schedule?.generation ?? 0,
                inventory_id:
                    report.inventory_id ?? report.schedule?.last_complete,
                interval_minutes: Number(
                    form?.get("interval") || report.schedule?.interval_minutes,
                ),
                add_pages: !!form?.has("add"),
                replace_pages: !!form?.has("replace"),
            });
            onSchedule?.(enabled);
            refresh((v) => v + 1);
        } catch {
            fail(
                "Schedule unchanged. Refresh coverage and check for an existing page schedule.",
            );
        } finally {
            onSaving?.(false);
            wait(false);
        }
    }
    const schedule = report?.schedule;
    return (
        <details open={setupInventory ? true : undefined}>
            <summary>Knowledge coverage and schedule</summary>
            <button
                onClick={() => {
                    page("");
                    refresh((v) => v + 1);
                }}
            >
                Refresh coverage
            </button>
            {error && <p role="alert">{error}</p>}
            {report && (
                <>
                    <p role="status">
                        {report.percent === null
                            ? "Coverage unavailable"
                            : report.searchable +
                              " / " +
                              report.eligible +
                              " searchable · " +
                              report.percent +
                              "%"}
                    </p>
                    {report.as_of && (
                        <p>
                            Last complete inventory · {report.as_of} ·{" "}
                            {report.directory}
                        </p>
                    )}
                    <p>Latest discovery · {report.latest ?? "None"}</p>
                    <p>
                        Last scheduled attempt ·{" "}
                        {schedule?.last_attempt ?? "None"}
                    </p>
                    {schedule?.next_due ? (
                        <>
                            <p>
                                Next check · {schedule.next_due} ·{" "}
                                {schedule.interval_minutes} minutes{" "}
                                {schedule.add_pages ? "· add new pages" : ""}{" "}
                                {schedule.replace_pages
                                    ? "· replace changed pages"
                                    : ""}
                            </p>
                            <button
                                disabled={busy}
                                onClick={() => void change(false)}
                            >
                                Disable website schedule
                            </button>
                        </>
                    ) : (
                        report.inventory_id &&
                        (!setupInventory ||
                            setupInventory === report.inventory_id) &&
                        !!report.intervals.length && (
                            <form
                                onSubmit={(e) => {
                                    e.preventDefault();
                                    void change(
                                        true,
                                        new FormData(e.currentTarget),
                                    );
                                }}
                            >
                                <fieldset disabled={busy || !!watch}>
                                    <legend>
                                        Repeat the complete discovery scope
                                    </legend>
                                    <label>
                                        Website interval
                                        <select name="interval">
                                            {report.intervals.map((i) => (
                                                <option value={i} key={i}>
                                                    {i} minutes
                                                </option>
                                            ))}
                                        </select>
                                    </label>
                                    <label>
                                        <input type="checkbox" name="add" />
                                        Index newly discovered pages
                                    </label>
                                    <label>
                                        <input type="checkbox" name="replace" />
                                        Replace changed indexed pages
                                    </label>
                                    <small>
                                        Leave both unchecked for review only.
                                        Previously unselected pages stay
                                        excluded from automatic indexing.
                                    </small>
                                    <button>Enable website schedule</button>
                                </fieldset>
                            </form>
                        )
                    )}
                    {setupInventory &&
                        !schedule?.next_due &&
                        (setupInventory !== report.inventory_id ||
                            !report.intervals.length) && (
                            <p>
                                Scheduling needs a complete discovery for this
                                run and an approved interval. Finish without
                                scheduling or run discovery again.
                            </p>
                        )}
                    <ul>
                        {report.items.map((item) => (
                            <li key={item.url}>
                                {item.url} · {item.observation ?? "Discovered"}{" "}
                                ·{" "}
                                {item.searchable
                                    ? "Searchable"
                                    : "Not searchable"}{" "}
                                {item.revision &&
                                    "· revision " +
                                        item.revision +
                                        " · " +
                                        item.chunk_count +
                                        " chunks"}
                            </li>
                        ))}
                    </ul>
                    {!!cursor && (
                        <button onClick={() => page("")}>First page</button>
                    )}
                    {report.next_cursor && (
                        <button onClick={() => page(report.next_cursor!)}>
                            More coverage
                        </button>
                    )}
                    {report.absent?.map((item) => (
                        <p key={item.page_id}>
                            {item.url} ·{" "}
                            {item.access_state === "withdrawn" ? (
                                "Removed"
                            ) : (
                                <>
                                    Missing from latest inventory{" "}
                                    <button
                                        disabled={busy || !!watch}
                                        onClick={async () => {
                                            if (
                                                !window.confirm(
                                                    "Verify this URL and withdraw only if the publisher returns 404 or 410?",
                                                )
                                            )
                                                return;
                                            wait(true);
                                            try {
                                                const run = await api.request<{
                                                    job_id: string;
                                                }>(
                                                    source + "/retire",
                                                    "POST",
                                                    {
                                                        page_id: item.page_id,
                                                        expected_revision:
                                                            item.revision,
                                                        inventory_id:
                                                            report.inventory_id,
                                                    },
                                                    crypto.randomUUID(),
                                                );
                                                monitor(run.job_id);
                                            } catch {
                                                fail(
                                                    "Unable to verify removal. Refresh coverage.",
                                                );
                                            } finally {
                                                wait(false);
                                            }
                                        }}
                                    >
                                        Verify and retire
                                    </button>
                                </>
                            )}
                        </p>
                    ))}
                </>
            )}
        </details>
    );
}
