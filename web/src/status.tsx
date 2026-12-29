import { WebMonitor } from "./web-monitor";
import { GitMonitor } from "./git-monitor";
import { useEffect, useRef, useState } from "react";
import {
    Activity,
    CircleCheck,
    CircleAlert,
    CircleHelp,
    Database,
    Cpu,
    Clock,
    Radio,
} from "lucide-react";
import { type Api, errorText } from "./api";
import "./status.css";

type Reading = { state: string; ms: number | null; message?: string };
const services = {
    health: [
        "Flask API",
        "GET /healthz",
        "Check the API container and its application logs.",
    ],
    live: [
        "Liveness",
        "GET /livez",
        "Check that the Flask worker is responding.",
    ],
    ready: [
        "Readiness",
        "GET /readyz",
        "Check API startup and readiness before sending requests.",
    ],
    postgresql: [
        "PostgreSQL",
        "Database connection and SELECT 1",
        "Check the database container, connection settings and credentials.",
    ],
    chroma: [
        "ChromaDB",
        "Vector database heartbeat",
        "Check the Chroma service, host and port.",
    ],
    documents: [
        "Document storage",
        "Temporary file write and read",
        "Check the originals volume, write permissions and available space.",
    ],
    minilm: [
        "MiniLM",
        "Local embedding archive checksum",
        "Restore or prewarm the verified MiniLM archive in the model volume.",
    ],
    mcp: [
        "MCP discovery",
        "Permitted catalog tools",
        "Check the MCP server and tool configuration.",
    ],
    bmf: [
        "BMF model",
        "Model inference",
        "Check the BMF endpoint, deployment and credentials.",
    ],
} as const;
type Name = keyof typeof services;
type Results = Record<Name, Reading>;
type StorageChecks = Pick<
    Results,
    "postgresql" | "chroma" | "documents" | "minilm" | "bmf"
>;
const groups = [
    {
        title: "Application",
        icon: Activity,
        names: ["health", "live", "ready"],
    },
    {
        title: "Storage & indexing",
        icon: Database,
        names: ["postgresql", "chroma", "documents", "minilm"],
    },
    { title: "AI services", icon: Cpu, names: ["mcp", "bmf"] },
] as const;
const tone = (s: string) =>
    ["healthy", "verified"].includes(s)
        ? "pass"
        : ["restricted", "untested", "unknown"].includes(s)
          ? "unknown"
          : "fail";

async function timed(run: () => Promise<string>): Promise<Reading> {
    const start = performance.now();
    try {
        return {
            state: await run(),
            ms: Math.round(performance.now() - start),
        };
    } catch (e) {
        return {
            state:
                e instanceof DOMException && e.name === "TimeoutError"
                    ? "timeout"
                    : "failed",
            ms: Math.round(performance.now() - start),
            message: errorText(e),
        };
    }
}

function probe(path: string, expected: string) {
    return timed(async () => {
        const res = await fetch(path, {
            cache: "no-store",
            redirect: "error",
            signal: AbortSignal.timeout(5000),
        });
        if (res.status !== 200) throw Error("HTTP " + res.status);
        return (await res.json()).status === expected ? "healthy" : "failed";
    });
}

async function sample(api: Api) {
    const [health, live, ready, mcp, storage] = await Promise.all([
        probe("/healthz", "healthy"),
        probe("/livez", "alive"),
        probe("/readyz", "ready"),
        timed(async () => {
            const { items } = await api.request<{
                items: { available: boolean }[];
            }>("/mcp/servers");
            if (!items.length) return "restricted";
            return items.every((s) => s.available) ? "healthy" : "failed";
        }),
        api
            .request<{
                checks: StorageChecks;
                agents?: { registered: number; available: number };
            }>("/monitor")
            .catch((e) => ({ error: errorText(e) })),
    ]);
    const unknown = { state: "unknown", ms: null };
    const error = "error" in storage ? storage.error : "";
    const checks = "checks" in storage ? storage.checks : undefined;
    return {
        agents: "agents" in storage ? storage.agents : undefined,
        results: {
            health,
            live,
            ready,
            mcp,
            postgresql: checks?.postgresql ?? unknown,
            chroma: checks?.chroma ?? unknown,
            documents: checks?.documents ?? unknown,
            minilm: checks?.minilm ?? unknown,
            bmf: checks?.bmf ?? unknown,
        },
        error,
        at: Date.now(),
    };
}

function describe(name: Name, reading: Reading) {
    switch (reading.state) {
        case "restricted":
            return "No MCP tools are visible to this account.";
        case "untested":
            return "Configured. Use Test BMF to verify a live response.";
        case "unknown":
            return "Check unavailable. Refresh after restoring the monitoring API.";
    }
    if (tone(reading.state) === "pass") return services[name][1];
    return [reading.message, services[name][2]].filter(Boolean).join(" ");
}

export function StatusPanel({ api, refresh }: { api: Api; refresh: number }) {
    const [snapshot, setSnapshot] =
        useState<Awaited<ReturnType<typeof sample>>>();
    const [interval, setIntervalSeconds] = useState(30);
    const [checking, setChecking] = useState(false);
    const [testing, setTesting] = useState(false);
    const [manual, setManual] = useState<{ reading: Reading; at: number }>();
    const latestApi = useRef(api);
    useEffect(() => {
        latestApi.current = api;
    }, [api]);
    useEffect(() => {
        let stopped = false;
        let timer: number;
        async function poll() {
            setChecking(true);
            const result = await sample(latestApi.current);
            if (stopped) return;
            setSnapshot(result);
            setChecking(false);
            if (interval) timer = window.setTimeout(poll, interval * 1000);
        }
        poll();
        return () => {
            stopped = true;
            window.clearTimeout(timer);
        };
    }, [interval, refresh]);

    async function testModel() {
        setTesting(true);
        const reading = await timed(async () => {
            const result = await api.request<{ answer: string }>(
                "/infer",
                "POST",
                { prompt: "Reply with OK." },
            );
            return result.answer?.trim() ? "healthy" : "failed";
        });
        setManual({ reading, at: Date.now() });
        setTesting(false);
    }
    useEffect(() => {
        if (!manual) return;
        const expiry = window.setTimeout(() => setManual(undefined), 120000);
        return () => window.clearTimeout(expiry);
    }, [manual]);
    const readings = snapshot?.results;
    const useManual = manual && readings?.bmf.state === "untested";
    const results = readings && {
        ...readings,
        bmf: useManual ? manual.reading : readings.bmf,
    };
    const tones = Object.values(results ?? {}).map((v) => tone(v.state));
    const passed = tones.filter((t) => t === "pass").length;
    const failed = tones.filter((t) => t === "fail").length;
    const overall = !results
        ? "Checking services"
        : !passed && failed
          ? "Services unavailable"
          : failed
            ? "Needs attention"
            : passed < tones.length
              ? "Partially verified"
              : "All checks passed";
    return (
        <section className="page monitor" aria-label="System status">
            <div className="split monitor-controls">
                <h2>System status</h2>
                <label className="line">
                    <Radio /> Auto-refresh
                    <select
                        value={interval}
                        onChange={(e) =>
                            setIntervalSeconds(Number(e.target.value))
                        }
                    >
                        <option value="0">Off</option>
                        <option value="15">15 seconds</option>
                        <option value="30">30 seconds</option>
                        <option value="60">1 minute</option>
                    </select>
                </label>
            </div>
            <GitMonitor view="status" api={api} refresh={snapshot?.at} />
            <WebMonitor view="status" api={api} refresh={snapshot?.at} />
            <div className="box monitor-summary" aria-live="polite">
                <div className="split">
                    <strong>{overall}</strong>
                    {results && (
                        <span>
                            {passed} of {tones.length} passed · {failed}{" "}
                            {failed === 1 ? "issue" : "issues"} ·{" "}
                            {tones.length - passed - failed} unverified
                        </span>
                    )}
                </div>
                <small className="line">
                    <Clock />
                    {snapshot
                        ? "Last checked " +
                          new Date(snapshot.at).toLocaleString()
                        : "Starting checks…"}
                    {snapshot && checking ? " · Refreshing…" : ""}
                </small>
            </div>
            {snapshot && (
                <p>
                    {snapshot.agents
                        ? snapshot.agents.registered +
                          " registered System Agents · " +
                          snapshot.agents.available +
                          " available User Agents"
                        : "Agent registry unavailable"}
                </p>
            )}
            {snapshot?.error && (
                <p role="alert">Monitoring API unavailable. {snapshot.error}</p>
            )}
            {results &&
                groups.map(({ title, icon: Icon, names }) => (
                    <div key={title} className="monitor-group">
                        <h3 className="line">
                            <Icon />
                            {title}
                        </h3>
                        <div className="box">
                            {names.map((name) => {
                                const reading = results[name];
                                const state = tone(reading.state);
                                const Indicator =
                                    state === "pass"
                                        ? CircleCheck
                                        : state === "fail"
                                          ? CircleAlert
                                          : CircleHelp;
                                return (
                                    <div key={name} className="monitor-row">
                                        <div className="split">
                                            <strong>{services[name][0]}</strong>
                                            <div className="line">
                                                <small>
                                                    {reading.ms !== null
                                                        ? reading.ms + " ms"
                                                        : "—"}
                                                </small>
                                                <span
                                                    className={
                                                        "line monitor-state " +
                                                        state
                                                    }
                                                >
                                                    <Indicator />
                                                    {reading.state}
                                                </span>
                                            </div>
                                        </div>
                                        <small>{describe(name, reading)}</small>
                                        {name === "bmf" &&
                                            readings?.bmf.state ===
                                                "untested" && (
                                                <div className="line model-check">
                                                    <button
                                                        className="outline"
                                                        disabled={testing}
                                                        onClick={testModel}
                                                    >
                                                        {testing
                                                            ? "Testing…"
                                                            : "Test BMF"}
                                                    </button>
                                                    <small>
                                                        Sends a short prompt and
                                                        may incur usage charges.{" "}
                                                        {manual &&
                                                            "Last test " +
                                                                new Date(
                                                                    manual.at,
                                                                ).toLocaleTimeString() +
                                                                " · " +
                                                                manual.reading
                                                                    .state}
                                                    </small>
                                                </div>
                                            )}
                                    </div>
                                );
                            })}
                        </div>
                    </div>
                ))}
        </section>
    );
}
