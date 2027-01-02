import { useEffect, useRef, useState } from "react";
import {
    ArrowLeft,
    ArrowRight,
    Check,
    CheckCircle2,
    Globe,
    Lightbulb,
    X,
} from "lucide-react";
import type { Api, WebsiteCapabilities } from "./api";
import type { Source, ImportJob } from "./url-sources";
import { SavedKnowledge, sourceRequirement } from "./crawl-guidance";
import { WebsiteSource, discoveryNames } from "./website-workspace";
import { WebsiteCoverage } from "./website-coverage";
import { ResearchCollections } from "./research-collections";
import "./website-setup.css";

const root = "/website-crawl/sources";
const stages = [
    [
        "Register website",
        "Select an existing source or save a public HTTPS page in an approved directory.",
    ],
    [
        "Validate access",
        "Check that the crawler can open this page. This reads the page without importing it.",
    ],
    [
        "Find discovery indexes",
        "Review the approved indexes for this website. Use internal links when no index is available.",
    ],
    [
        "Set crawl rules",
        "Check the directory, exclusions and limits. Authorize discovery to find pages without importing them.",
    ],
    [
        "Discover and select",
        "Wait for discovery, then select eligible pages and preview your selection.",
    ],
    [
        "Import knowledge",
        "Review the selected URLs before confirming. Indexing starts only after confirmation.",
    ],
    [
        "Verify saved knowledge",
        "Check which pages are searchable and review the saved points.",
    ],
    [
        "Assign to agents",
        "Optional. Create or select a collection, check the pages from this crawl and an eligible agent, then save.",
    ],
    [
        "Schedule updates",
        "Optional. Choose an interval and decide whether changes require review. A running scheduler is required.",
    ],
] as const;

type CheckResult = {
    kind: string;
    count: number;
    limited: boolean;
    nested: boolean;
};
type PageResult = {
    url: string;
    revision?: number;
    searchable: boolean;
};
type Props = {
    api: Api;
    rows: Source[];
    job?: ImportJob;
    watch?: string;
    monitor: (id: string) => void;
    register: (row: Source) => void;
    close: () => void;
    onSaved: () => Promise<void>;
};

export function WebsiteSetup({
    api,
    rows,
    job,
    watch,
    monitor,
    register,
    close,
    onSaved,
}: Props) {
    const available = rows.filter((r) => r.provider === "url");
    const [step, go] = useState(1);
    const [selected, choose] = useState(
        available.find((r) => r.website_enabled)?.id ?? "",
    );
    const row = available.find((r) => r.id === selected);
    const source = root + "/" + selected;
    const [name, setName] = useState("");
    const [url, setUrl] = useState("");
    const [error, fail] = useState("");
    const [busy, wait] = useState(false);
    const [caps, setCaps] = useState<WebsiteCapabilities>();
    const [access, setAccess] = useState<CheckResult>();
    const [checks, setChecks] = useState<Record<string, CheckResult>>({});
    const [invalid, setInvalid] = useState<string[]>([]);
    const [method, setMethod] = useState("links");
    const [run, setRun] = useState("");
    const current =
        job?.job_id === run && job.source_id === selected ? job : undefined;
    const [verified, setVerified] = useState<Map<string, number>>();
    const [assigned, setAssigned] = useState(false);
    const [scheduled, setScheduled] = useState(false);
    const heading = useRef<HTMLHeadingElement>(null);
    const [label, hint] = stages[step - 1];
    const requirement = row
        ? !row.allowed
            ? "This address needs approval. Request access in Settings or choose another website."
            : !row.website_enabled
              ? "Website crawling is disabled. Ask an administrator to enable it."
              : ""
        : sourceRequirement(name, url, "url");
    function advance(n: number) {
        fail("");
        go(n);
    }
    useEffect(() => {
        heading.current?.focus();
    }, [step]);
    async function perform(action: () => Promise<void>) {
        if (busy) return;
        wait(true);
        fail("");
        try {
            await action();
        } catch (e) {
            fail(
                e instanceof Error
                    ? e.message
                    : "Unable to complete this step. Try again.",
            );
        } finally {
            wait(false);
        }
    }
    async function start() {
        const saved =
            row ??
            (await api.request<Source>(root, "POST", {
                name: name.trim(),
                url: url.trim(),
            }));
        if (!row) {
            register(saved);
            choose(saved.id);
        }
        if (!saved.website_enabled)
            throw Error(
                "Source saved. Ask an administrator to enable website crawling before continuing.",
            );
        setCaps(undefined);
        setAccess(undefined);
        setChecks({});
        setVerified(undefined);
        setAssigned(false);
        setScheduled(false);
        setRun("");
        advance(2);
    }
    async function validate(index?: string) {
        if (!row) return;
        const payload = { expected_revision: row.revision, index };
        if (index === undefined) {
            setAccess(undefined);
            const settings = await api.request<WebsiteCapabilities>(
                source + "/website",
            );
            setCaps(settings);
            setMethod(settings.indexes.length ? "auto" : "links");
            setChecks({});
            setInvalid([]);
        }
        try {
            const result = await api.request<CheckResult>(
                source + "/validate",
                "POST",
                payload,
            );
            if (index === undefined) setAccess(result);
            else {
                setInvalid((old) => old.filter((u) => u !== index));
                setChecks((old) => ({ ...old, [index]: result }));
            }
        } catch (e) {
            if (!index) throw e;
            setInvalid((old) => Array.from(new Set([...old, index])));
            throw Error(
                "Index validation failed. " +
                    (e instanceof Error
                        ? e.message
                        : "Check the approved URL."),
            );
        }
    }
    async function verify() {
        if (!current?.inventory_id) return;
        setVerified(undefined);
        const [pages, imported] = await Promise.all([
            api.list<PageResult>(
                "/website-crawl/jobs/" +
                    current.inventory_id +
                    "/knowledge-pages",
            ),
            api.list<{ url: string; outcome: string }>(
                "/website-crawl/jobs/" + current.job_id + "/inventory",
            ),
        ]);
        const submitted = new Set(
            imported
                .filter((p) => ["imported", "unchanged"].includes(p.outcome))
                .map((p) => p.url),
        );
        const saved = new Map<string, number>();
        for (const page of pages) {
            if (page.searchable && page.revision && submitted.has(page.url))
                saved.set(page.url, page.revision);
        }
        setVerified(saved);
    }
    useEffect(() => {
        if (step === 7) void perform(verify);
    }, [step]);
    function track(id: string) {
        setRun(id);
        monitor(id);
    }
    function back() {
        if (step === 6 && current?.inventory_id) {
            setRun("");
            advance(4);
        } else advance(step - 1);
    }
    const invalidMethod = invalid.some(
        (u) =>
            method === "auto" ||
            (method === "llms" && u.endsWith("/llms.txt")) ||
            (method === "sitemap" && u.endsWith(".xml")),
    );
    const blocked = busy || !!watch;
    const [saving, setSaving] = useState(false);
    return (
        <section className="setup" aria-label="Website Setup Wizard">
            <div className="setup-top">
                <strong>
                    <Globe aria-hidden />
                    Website Setup Wizard
                </strong>
                <button disabled={busy || saving} onClick={close}>
                    <X aria-hidden />
                    Close wizard
                </button>
            </div>
            <div className="setup-layout">
                <ol aria-label="Setup steps">
                    {stages.map(([title], i) => {
                        const skipped = i === 7 && step === 9 && !assigned;
                        return (
                            <li
                                key={title}
                                aria-current={
                                    i + 1 === step ? "step" : undefined
                                }
                                className={
                                    i + 1 < step && !skipped
                                        ? "done"
                                        : undefined
                                }
                            >
                                <span>
                                    {i + 1 < step && !skipped ? (
                                        <Check aria-label="Complete" />
                                    ) : (
                                        i + 1
                                    )}
                                </span>
                                {title}
                                {skipped ? " (skipped)" : ""}
                            </li>
                        );
                    })}
                </ol>
                <div className="setup-body">
                    <small>
                        Step {step} of {stages.length}
                    </small>
                    <h3 ref={heading} tabIndex={-1}>
                        {label}
                    </h3>
                    {row && step > 1 && (
                        <p className="setup-site">
                            <strong>{row.name}</strong> · {row.url}
                        </p>
                    )}
                    <p className="setup-help">
                        <Lightbulb aria-hidden />
                        {hint}
                    </p>
                    {step === 1 && (
                        <form
                            className="research-fields"
                            onChange={() => fail("")}
                            onSubmit={(e) => {
                                e.preventDefault();
                                if (!requirement) void perform(start);
                            }}
                        >
                            {available.length > 0 && (
                                <label>
                                    Website source
                                    <select
                                        disabled={busy}
                                        value={selected}
                                        onChange={(e) => choose(e.target.value)}
                                    >
                                        <option value="">
                                            Register a new website
                                        </option>
                                        {available.map((r) => (
                                            <option key={r.id} value={r.id}>
                                                {r.name}
                                            </option>
                                        ))}
                                    </select>
                                </label>
                            )}
                            {row ? (
                                <p>{row.url}</p>
                            ) : (
                                <>
                                    <label>
                                        Source name
                                        <input
                                            required
                                            maxLength={120}
                                            readOnly={busy}
                                            value={name}
                                            onChange={(e) =>
                                                setName(e.target.value)
                                            }
                                            placeholder="Backstage documentation"
                                        />
                                    </label>
                                    <label>
                                        Public HTTPS URL
                                        <input
                                            required
                                            type="url"
                                            maxLength={1024}
                                            autoComplete="off"
                                            readOnly={busy}
                                            value={url}
                                            onChange={(e) =>
                                                setUrl(e.target.value)
                                            }
                                            placeholder="https://example.org/docs/"
                                        />
                                    </label>
                                </>
                            )}
                            {requirement && (
                                <small aria-live="polite">{requirement}</small>
                            )}
                            <button
                                className="primary"
                                disabled={blocked || !!requirement}
                            >
                                {row ? "Use this website" : "Save website"}
                                <ArrowRight aria-hidden />
                            </button>
                        </form>
                    )}
                    {step === 2 && (
                        <>
                            <button
                                className="outline"
                                disabled={blocked}
                                onClick={() => void perform(() => validate())}
                            >
                                Validate website access
                            </button>
                            {access && caps && (
                                <div className="setup-result">
                                    <CheckCircle2 aria-hidden />
                                    <div>
                                        Access verified · {access.count}
                                        {access.limited ? "+" : ""} links found
                                        <p>Approved directory · {caps.root}</p>
                                        {!access.count && (
                                            <p>
                                                No static links found. Check for
                                                an approved index in the next
                                                step.
                                            </p>
                                        )}
                                    </div>
                                </div>
                            )}
                            <div className="agent-actions">
                                <button
                                    className="primary"
                                    disabled={blocked || !access}
                                    onClick={() => advance(3)}
                                >
                                    Check discovery indexes
                                    <ArrowRight aria-hidden />
                                </button>
                            </div>
                        </>
                    )}
                    {step === 3 && caps && (
                        <>
                            {(["sitemap", "llms"] as const).map((kind) => {
                                const indexes = caps.indexes.filter((index) =>
                                    index.endsWith(
                                        kind === "llms" ? "/llms.txt" : ".xml",
                                    ),
                                );
                                return (
                                    <div className="setup-index" key={kind}>
                                        <strong>{discoveryNames[kind]}</strong>
                                        {!indexes.length && (
                                            <p>
                                                No approved URL. Ask an
                                                administrator to allow the exact
                                                index URL.
                                            </p>
                                        )}
                                        {indexes.map((index) => (
                                            <div key={index}>
                                                <p>{index}</p>
                                                <button
                                                    disabled={blocked}
                                                    className="outline"
                                                    onClick={() =>
                                                        void perform(() =>
                                                            validate(index),
                                                        )
                                                    }
                                                >
                                                    Validate{" "}
                                                    {discoveryNames[kind]}
                                                </button>
                                                {invalid.includes(index) ? (
                                                    <p className="kb-warning">
                                                        Could not validate this
                                                        index. Retry or choose
                                                        Internal links.
                                                    </p>
                                                ) : (
                                                    checks[index] && (
                                                        <p role="status">
                                                            Valid ·{" "}
                                                            {
                                                                checks[index]
                                                                    .count
                                                            }
                                                            {checks[index]
                                                                .limited
                                                                ? "+"
                                                                : ""}{" "}
                                                            {checks[index]
                                                                .nested
                                                                ? "child indexes"
                                                                : "link entries"}
                                                        </p>
                                                    )
                                                )}
                                            </div>
                                        ))}
                                    </div>
                                );
                            })}
                            <label>
                                Discovery method
                                <select
                                    disabled={blocked}
                                    value={method}
                                    onChange={(e) => setMethod(e.target.value)}
                                >
                                    {caps.methods.map((m) => (
                                        <option key={m} value={m}>
                                            {discoveryNames[m]}
                                        </option>
                                    ))}
                                </select>
                            </label>
                            <p>
                                {method === "links"
                                    ? "Follow links on the website within the selected directory."
                                    : method === "auto"
                                      ? "Use approved indexes and internal links."
                                      : "Use the approved indexes of this type."}
                            </p>
                            <button
                                disabled={blocked || invalidMethod}
                                className="primary"
                                onClick={() => advance(4)}
                            >
                                Configure crawl
                                <ArrowRight aria-hidden />
                            </button>
                        </>
                    )}
                    {row && caps && step >= 4 && step <= 6 && (
                        <WebsiteSource
                            api={api}
                            view="Website Crawl"
                            job={current}
                            watch={watch}
                            monitor={track}
                            row={row}
                            setup={{
                                step,
                                caps,
                                method,
                                advance,
                                onSaving: setSaving,
                            }}
                        />
                    )}
                    {step === 7 && (
                        <>
                            {verified && (
                                <>
                                    <div className="setup-result" role="status">
                                        {verified.size} searchable{" "}
                                        {verified.size === 1 ? "page" : "pages"}{" "}
                                        verified for this discovery.
                                    </div>
                                    {verified.size > 0 ? (
                                        <>
                                            <details>
                                                <summary>
                                                    Verified pages in this
                                                    import
                                                </summary>
                                                <ul className="setup-review">
                                                    {Array.from(
                                                        verified,
                                                        ([
                                                            address,
                                                            revision,
                                                        ]) => (
                                                            <li key={address}>
                                                                {address} ·
                                                                revision{" "}
                                                                {revision}
                                                            </li>
                                                        ),
                                                    )}
                                                </ul>
                                            </details>
                                            <p>
                                                All saved knowledge for this
                                                website
                                            </p>
                                            <SavedKnowledge
                                                source={source}
                                                api={api}
                                            />
                                        </>
                                    ) : (
                                        <p>
                                            No searchable pages verified. Check
                                            the import results or run discovery
                                            again.
                                        </p>
                                    )}
                                </>
                            )}
                            <div className="agent-actions">
                                <button
                                    disabled={busy}
                                    onClick={() => void perform(verify)}
                                >
                                    Recheck pages
                                </button>
                                <button
                                    className="primary"
                                    disabled={busy || !verified?.size}
                                    onClick={() => advance(8)}
                                >
                                    Continue to assignments
                                </button>
                            </div>
                        </>
                    )}
                    {step === 8 && verified && (
                        <>
                            <ResearchCollections
                                api={api}
                                onSaved={onSaved}
                                focusUrl={verified.keys().next().value}
                                setupPages={verified}
                                onAssigned={setAssigned}
                                onSaving={setSaving}
                            />
                            {assigned && (
                                <p role="status">
                                    Assignment saved. Start a new chat with the
                                    selected agent.
                                </p>
                            )}
                            <button
                                disabled={saving}
                                className={assigned ? "primary" : "outline"}
                                onClick={() => advance(9)}
                            >
                                {assigned
                                    ? "Continue to scheduling"
                                    : "Skip assignment"}
                            </button>
                        </>
                    )}
                    {step === 9 && current?.inventory_id && (
                        <>
                            <WebsiteCoverage
                                api={api}
                                source={source}
                                monitor={track}
                                watch={watch}
                                setupInventory={current.inventory_id}
                                onSchedule={setScheduled}
                                onSaving={setSaving}
                            />
                            <div className="setup-result">
                                <CheckCircle2 aria-hidden />
                                <div>
                                    {verified?.size} searchable ·{" "}
                                    {assigned
                                        ? "Assignment saved"
                                        : "Assignment skipped"}{" "}
                                    ·{" "}
                                    {scheduled
                                        ? "Schedule enabled"
                                        : "No schedule selected"}
                                </div>
                            </div>
                            <button
                                disabled={saving}
                                className="primary"
                                onClick={close}
                            >
                                Finish setup
                            </button>
                        </>
                    )}
                    {busy && <p role="status">Checking…</p>}
                    {error && <p role="alert">{error}</p>}
                    {step > 1 && (
                        <div className="setup-bottom">
                            <button disabled={blocked || saving} onClick={back}>
                                <ArrowLeft aria-hidden />
                                {step === 6 && current?.inventory_id
                                    ? "Return to crawl rules"
                                    : "Back"}
                            </button>
                            {watch && (
                                <small>
                                    Closing the wizard leaves this job running.
                                    Open Website Crawl to follow progress.
                                </small>
                            )}
                        </div>
                    )}
                </div>
            </div>
        </section>
    );
}
