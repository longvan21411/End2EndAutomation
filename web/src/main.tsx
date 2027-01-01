import { clearWebLink, webLink } from "./web-expert";
import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
    Bot,
    ChartColumn,
    Plus,
    Library,
    Route,
    Server,
    Logs,
    Database,
    MessageSquare,
    Sun,
    Moon,
    PanelLeft,
    LogIn,
    LogOut,
    Pencil,
    Trash2,
    X,
    RefreshCw,
    LoaderCircle,
    Menu,
    ShieldCheck,
} from "lucide-react";
import {
    service,
    documentFormats,
    inspectWorkflow,
    errorText,
    type AgentEvent,
    type ChatResult,
    type DocumentRow,
    type Session,
    type Workflow,
    type Message,
} from "./api";
import { ChatBoundary, Mark, Composer, Thread, Welcome } from "./chat";
import {
    ActivityList,
    Documents,
    Progress,
    type Run,
    type IndexResult,
} from "./panels";
import { SystemLogs } from "./system-logs";
import { Explorer } from "./explorer";
import { StatusPanel } from "./status";
import { TracePanel } from "./traces";
import { TokenDashboard } from "./tokens";
import { SystemRegistry } from "./registry";
import { Agents, type Catalog, type Directory } from "./agents";
import "./style.css";

const workspacePages = {
    Documents: Library,
    "Agent Management": Bot,
    "Data Explorer": Database,
};
const monitoringPages = {
    "Flask Requests": Route,
    "Agent tokens": ChartColumn,
    "System status": Server,
    "System logs": Logs,
};
const pages = { ...workspacePages, ...monitoringPages };
const groups = [
    { title: "Workspace", items: workspacePages },
    { title: "Monitoring", items: monitoringPages },
];
type Page = "Chat" | "Agent activity" | keyof typeof pages;
const tabKey = "bmf.tab";
const chatKey = "bmf.chat";
const agentKey = "bmf.agent";
const pageKey = "bmf.page";
function Workspace({
    disconnect,
    expired,
}: {
    disconnect: (expired: boolean) => void;
    expired: boolean;
}) {
    const [dark, setDark] = useState(localStorage.getItem("theme") === "dark");
    const [menu, setMenu] = useState(false);
    useEffect(() => {
        const desktop = matchMedia("(min-width:801px)");
        const close = () => setMenu(false);
        desktop.addEventListener("change", close);
        return () => desktop.removeEventListener("change", close);
    }, []);
    const [collapsed, setCollapsed] = useState(false);
    const [page, setPage] = useState<Page>(() => {
        if (
            sessionStorage.getItem(tabKey) &&
            (webLink().has("react-node") || webLink().has("ui-ux"))
        )
            return "Agent Management";
        const previous = sessionStorage.getItem(pageKey);
        const saved =
            previous === "Agent Traceability" || previous === "Flask requests"
                ? "Flask Requests"
                : previous;
        return sessionStorage.getItem(tabKey) &&
            saved &&
            (saved === "Agent activity" || Object.hasOwn(pages, saved))
            ? (saved as Page)
            : "Chat";
    });
    const [panelState, setPanelState] = useState<
        "loading" | "ready" | "failed"
    >("loading");
    const [traceRefresh, setTraceRefresh] = useState(0);
    const [explorerRefresh, setExplorerRefresh] = useState(0);
    const [panelError, setPanelError] = useState("");
    const [tab] = useState(
        () =>
            sessionStorage.getItem(tabKey) ||
            crypto.randomUUID().replaceAll("-", ""),
    );
    const [connected, setConnected] = useState(
        () => !!sessionStorage.getItem(tabKey),
    );
    const api = service(tab, () => disconnect(true));
    const dialog = useRef<HTMLDialogElement>(null);
    const [rename, setRename] = useState(false);
    const [error, setError] = useState(
        expired ? "Your connection expired. Connect again to continue." : "",
    );
    const [busy, setBusy] = useState("");
    const [catalog, setCatalog] = useState<Catalog>({ system: [], user: [] });
    const [agentId, setAgentId] = useState(
        () => sessionStorage.getItem(agentKey) || "general",
    );
    const agent = catalog.user.find((a) => a.id === agentId);
    function selectAgent(id: string) {
        sessionStorage.setItem(agentKey, id);
        setAgentId(id);
        setSource("auto");
    }
    function startAgent(id: string) {
        if (!catalog.user.some((a) => a.id === id)) return;
        run("Starting conversation", async () => {
            // Keep the old draft and selection intact if session creation fails.
            const next = await api.request<Session>("/sessions", "POST", {
                agent_id: id,
            });
            if (!next.session_id || (next.agent_id || "general") !== id) {
                throw Error(
                    "The service returned a different assistant. Refresh and try again.",
                );
            }
            fresh();
            selectAgent(id);
            setSession(next);
            setSessions((list) => [next, ...list]);
        });
    }
    const [directory, setDirectory] = useState<Directory>();
    function applyCatalog(data: Catalog) {
        setCatalog(data);
        if (!data.user.some((a) => a.id === agentId)) {
            clearConversation();
            selectAgent("general");
        }
    }
    async function loadDirectory() {
        const data = await api.request<Directory>("/agents/management");
        setDirectory(data);
        applyCatalog({
            system: data.system,
            user: data.user.filter((a) => a.selectable),
        });
    }
    async function loadAgents() {
        const data = await api.request<Catalog>("/agents");
        applyCatalog(data);
        return data;
    }
    const [sessions, setSessions] = useState<Session[]>([]);
    const recent = sessions.filter(
        (s) => (s.agent_id || "general") === agentId,
    );
    const [session, setSession] = useState<Session>();
    const [messages, setMessages] = useState<Message[]>([]);
    const [prompt, setPrompt] = useState("");
    const [source, setSource] = useState("auto");
    const [pending, setPending] = useState("");
    const [indexResult, setIndexResult] = useState<IndexResult>();
    const [docs, setDocs] = useState<DocumentRow[]>([]);
    const [flows, setFlows] = useState<Workflow[]>([]);
    const [flow, setFlow] = useState<Workflow>();
    const [events, setEvents] = useState<AgentEvent[]>([]);
    const [statusRefresh, setStatusRefresh] = useState(0);
    const file = useRef<HTMLInputElement>(null);
    const [step, setStep] = useState("");
    const [target, setTarget] = useState<Page>("Chat");
    useEffect(() => {
        if (
            !busy &&
            page === "Chat" &&
            (flow?.pending_action ||
                flow?.status === "failed" ||
                flow?.status === "running")
        )
            document
                .querySelector(".progress")
                ?.scrollIntoView?.({ block: "nearest" });
    }, [flow, page, busy]);
    const archived =
        !!session &&
        (!agent ||
            (session.agent_id || "general") !== agentId ||
            (!!session.configuration_version &&
                session.configuration_version !== agent.version &&
                !agent.compatible_versions?.includes(
                    session.configuration_version,
                )));
    const locked =
        flow?.status === "awaiting_approval" || flow?.status === "running";
    const run: Run = async (label, job) => {
        if (busy) return;
        setError("");
        setBusy(label);
        try {
            await job();
        } catch (e) {
            setError(errorText(e));
        } finally {
            setBusy("");
            setStep("");
            setPending("");
        }
    };
    useEffect(() => {
        if (!connected) return;
        run("Restoring connection", async () => {
            const available =
                page !== "Agent Management" ? await loadAgents() : undefined;
            if (page !== "Chat") {
                await Promise.all([
                    loadPage(page),
                    api
                        .list<Session>("/sessions")
                        .then(setSessions)
                        .catch((e) => setError(errorText(e))),
                ]);
                return;
            }
            const list = await api.list<Session>("/sessions");
            setSessions(list);
            const id = sessionStorage.getItem(chatKey);
            const saved = list.find((s) => s.session_id === id);
            if (
                saved &&
                available?.user.some(
                    (a) => a.id === (saved.agent_id || "general"),
                )
            )
                await showSession(saved);
        });
    }, []);
    useEffect(() => {
        if (session) sessionStorage.setItem(chatKey, session.session_id);
    }, [session]);
    useEffect(() => {
        if (connected) sessionStorage.setItem(pageKey, page);
    }, [connected, page]);
    function signOut() {
        run("Disconnecting", async () => {
            try {
                await api.request("/web-session", "DELETE");
            } finally {
                disconnect(false);
            }
        });
    }
    function authorize(next: Page = "Chat") {
        if (
            !connected &&
            next === "Chat" &&
            (webLink().has("react-node") || webLink().has("ui-ux"))
        )
            next = "Agent Management";
        if (connected) return true;
        setTarget(next);
        setRename(false);
        setError("");
        setMenu(false);
        dialog.current?.showModal();
        dialog.current?.querySelector("input")?.focus();
        return false;
    }
    async function signIn(value: string) {
        await api.request("/web-session", "POST", undefined, undefined, value);
        sessionStorage.setItem(tabKey, tab);
        setConnected(true);
        dialog.current?.close();
        if (target !== "Agent Management") await loadAgents();
        if (target === "System status") await loadPage(target);
        setSessions(await api.list<Session>("/sessions"));
        if (target !== "Chat" && target !== "System status")
            await loadPage(target);
    }
    async function reloadDocs() {
        setIndexResult(undefined);
        setDocs(await api.list("/documents"));
    }
    function indexDocument(file: File | DocumentRow) {
        const upload = file instanceof File;
        const source = upload ? file.name : file.source;
        run(
            upload ? "Indexing " + source : "Reindexing " + source,
            async () => {
                setIndexResult(undefined);
                setPage("Documents");
                setPanelState("ready");
                const data = upload ? new FormData() : undefined;
                if (upload) data?.set("file", file);
                let result: IndexResult;
                try {
                    const doc = await api.request<DocumentRow>(
                        upload
                            ? "/documents"
                            : "/documents/" + file.document_id + "/reindex",
                        "POST",
                        data,
                    );
                    result = {
                        source,
                        doc,
                        action: upload ? "upload" : "reindex",
                    };
                } catch (e) {
                    result = {
                        source,
                        failure: errorText(e),
                        action: upload ? "upload" : "reindex",
                    };
                }
                setIndexResult(result);
                try {
                    const list = await api.list<DocumentRow>("/documents");
                    setDocs(list);
                    if (result.failure) {
                        const doc = list.find(
                            (d) =>
                                d.scope === "knowledge" &&
                                d.source === source &&
                                d.status === "failed",
                        );
                        if (doc) setIndexResult({ ...result, doc });
                    }
                } catch (e) {
                    setError(
                        "Could not refresh the file list. " + errorText(e),
                    );
                }
            },
        );
    }
    async function loadPage(next: Page) {
        if (next !== "Agent Management") clearWebLink();
        setPage(next);
        setPanelState("loading");
        try {
            if (next === "Flask Requests") setTraceRefresh((n) => n + 1);
            if (next === "Data Explorer") setExplorerRefresh((n) => n + 1);
            if (next === "Agent Management") await loadDirectory();
            if (next === "Documents") await reloadDocs();
            if (next === "Agent activity" || next === "System logs")
                setFlows(await api.list("/workflows"));
            if (next === "System status") setStatusRefresh((n) => n + 1);
            setPanelState("ready");
        } catch (error) {
            setPanelError(errorText(error));
            setPanelState("failed");
        }
    }
    useEffect(() => {
        function followLink() {
            if (
                connected &&
                (webLink().has("react-node") || webLink().has("ui-ux"))
            ) {
                setJump("");
                loadPage("Agent Management").catch((e) =>
                    setError(errorText(e)),
                );
            }
        }
        window.addEventListener("hashchange", followLink);
        return () => window.removeEventListener("hashchange", followLink);
    }, [connected]);
    const [jump, setJump] = useState("");
    const [tokenRefresh, setTokenRefresh] = useState(0);
    function navigate(next: Page, id = "") {
        setJump(id);
        if (next === "Agent tokens") setTokenRefresh((x) => x + 1);
        if (!authorize(next)) return;
        setMenu(false);
        run("Loading", () => loadPage(next));
    }
    async function showSession(
        s: Session,
        selected?: Workflow,
        expectedReply?: string,
    ) {
        const [items, all] = await Promise.all([
            api.list<Message>("/sessions/" + s.session_id),
            api.list<Workflow>("/workflows"),
        ]);
        if (
            expectedReply &&
            !items.some(
                (m) =>
                    m.message_id === expectedReply &&
                    m.role === "assistant" &&
                    m.content?.trim(),
            )
        ) {
            throw Error(
                "The latest reply is missing from history. Try Refresh.",
            );
        }
        const active = all.find((w) => w.session_id === s.session_id);
        const latest = selected || active;
        let detail: Workflow | undefined,
            history: AgentEvent[] = [];
        if (latest) {
            const inspection = await inspectWorkflow(api, latest.workflow_id);
            detail = inspection.workflow;
            history = inspection.events;
        }
        setFlows(all);
        if ((s.agent_id || "general") !== agentId)
            selectAgent(s.agent_id || "general");
        setSession(s);
        setMessages(items);
        setEvents(history);
        setFlow(detail);
        setPage("Chat");
    }
    const focusMessage = useRef("");
    function open(s: Session, w?: Workflow, message = "") {
        focusMessage.current = message;
        setMenu(false);
        setPrompt("");
        run("Opening chat", () => showSession(s, w));
    }
    function clearConversation() {
        sessionStorage.removeItem(chatKey);
        focusMessage.current = "";
        setPending("");
        setEvents([]);
        setSession(undefined);
        setMessages([]);
        setPrompt("");
        setSource("auto");
        setFlow(undefined);
    }
    function fresh() {
        setPage("Chat");
        setMenu(false);
        clearConversation();
        if (connected && !agent) selectAgent("general");
        setError("");
        requestAnimationFrame(() => document.getElementById("prompt")?.focus());
    }
    async function refresh(s: Session, expectedReply?: string) {
        const list = await api.list<Session>("/sessions");
        setSessions(list);
        await showSession(
            list.find((item) => item.session_id === s.session_id) || s,
            undefined,
            expectedReply,
        );
    }
    async function submitTurn(
        s: Session,
        path: string,
        body?: object,
        text?: string,
    ) {
        let result: ChatResult;
        const key = crypto.randomUUID();
        try {
            result = await api.request<ChatResult>(path, "POST", body, key);
            if (
                !result ||
                (result.status === "completed"
                    ? !result.answer?.trim()
                    : result.status !== "awaiting_approval" &&
                      result.status !== "rejected")
            ) {
                throw Error(
                    "The service returned no reply. Refresh the chat or try again.",
                );
            }
        } catch (error) {
            // Keep the original service error even if reconciliation also fails.
            setError(errorText(error));
            await refresh(s).catch(() => {
                setError(
                    errorText(error) + " Refresh the chat to check its status.",
                );
            });
            return;
        }
        if (
            text !== undefined ||
            (path.endsWith("/retry") &&
                messages.at(-1)?.content === prompt.trim())
        )
            setPrompt("");
        setPending("");
        setFlow(undefined);
        if (result.status === "completed") {
            const reply: Message = {
                message_id: result.message_id,
                usage: result.usage,
                role: "assistant",
                content: result.answer,
                citations: result.citations,
                tools_used: result.tools_used,
            };
            setMessages((previous) => {
                if (previous.some((m) => m.message_id === reply.message_id))
                    return previous;
                const items = [...previous];
                if (text !== undefined) {
                    items.push({
                        message_id: key,
                        role: "user",
                        content: text,
                        citations: [],
                        tools_used: [],
                    });
                }
                return [...items, reply];
            });
        }
        try {
            await refresh(
                s,
                result.status === "completed" ? result.message_id : undefined,
            );
        } catch (error) {
            setError("Could not refresh chat history. " + errorText(error));
        }
    }
    function send(title?: string) {
        const text = title ? "Rename this chat to " + title : prompt.trim();
        if (!text || locked || archived || !authorize() || !agent) return;
        run("Waiting for a reply", async () => {
            setPending(text);
            const s =
                session ||
                (await api.request<Session>("/sessions", "POST", {
                    agent_id: agentId,
                    title: text.slice(0, 70),
                }));
            setSession(s);
            setFlow(undefined);
            const body = {
                session_id: s.session_id,
                message: text,
                ...(source === "chat" ? { use_documents: false } : { source }),
                ...(title
                    ? {
                          action: {
                              operation: "rename_session",
                              arguments: { title },
                          },
                      }
                    : {}),
            };
            let polling = true;
            const timer = setInterval(async () => {
                try {
                    const list = await api.request<{ items: Workflow[] }>(
                        "/workflows?status=running",
                    );
                    const current = list.items.find(
                        (w) => w.session_id === s.session_id,
                    );
                    if (current && polling)
                        setStep(current.step.replaceAll("_", " "));
                } catch {
                    /* The chat response is authoritative. */
                }
            }, 1200);
            try {
                await submitTurn(s, "/chat", body, title ? undefined : text);
            } finally {
                polling = false;
                clearInterval(timer);
                setPending("");
            }
        });
    }
    function workflowSession(w: Workflow) {
        return (
            sessions.find((s) => s.session_id === w.session_id) || {
                session_id: w.session_id,
                title: "Chat",
            }
        );
    }
    function decide(choice: string, selected?: Workflow) {
        const target = selected || flow;
        const chat = selected ? workflowSession(selected) : session;
        if (!target || !chat) return;
        run("Updating workflow", async () => {
            // Bind the action and any optimistic reply to the inspected chat.
            if (selected) {
                await showSession(chat, selected);
                setPrompt("");
            }
            await submitTurn(
                chat,
                "/workflows/" + target.workflow_id + "/" + choice,
                target.pending_action
                    ? { action_id: target.pending_action.action_id }
                    : undefined,
            );
        });
    }
    function remove() {
        if (
            !session ||
            !confirm("Delete “" + session.title + "” and its messages?")
        )
            return;
        run("Deleting chat", async () => {
            await api.request("/sessions/" + session.session_id, "DELETE");
            fresh();
            setSessions(await api.list("/sessions"));
        });
    }
    function attach() {
        if (authorize("Documents")) file.current?.click();
    }
    const menuButton = useRef<HTMLButtonElement>(null);
    function dismissMenu() {
        setMenu(false);
        requestAnimationFrame(() => menuButton.current?.focus());
    }
    useEffect(() => {
        if (!menu) return;
        function escape(e: KeyboardEvent) {
            if (e.key === "Escape") dismissMenu();
        }
        document.addEventListener("keydown", escape);
        return () => document.removeEventListener("keydown", escape);
    }, [menu]);
    const nav = useRef<HTMLElement>(null);
    useEffect(() => {
        if (menu) nav.current?.querySelector("button")?.focus();
    }, [menu]);
    const title = page === "Chat" ? session?.title || "New chat" : page;
    return (
        <div
            className={
                "shell" +
                (dark ? " dark" : "") +
                (menu ? " mobile" : "") +
                (collapsed ? " collapsed" : "")
            }
        >
            <SystemRegistry.Provider value={catalog.system}>
                <fieldset disabled={!!busy} className="layout">
                    {menu && (
                        <button
                            aria-label="Dismiss navigation"
                            className="shade"
                            onClick={dismissMenu}
                        />
                    )}
                    <aside
                        ref={nav}
                        id="workspace-sidebar"
                        className="sidebar"
                        aria-label="Workspace"
                    >
                        <div className="brand">
                            <Mark /> BMF Agent
                            <button
                                aria-label="Close menu"
                                className="icon mobileOnly"
                                onClick={dismissMenu}
                            >
                                <X />
                            </button>
                        </div>
                        <button className="new" onClick={fresh}>
                            <Plus /> New chat
                        </button>
                        <nav aria-label="Main navigation">
                            {groups.map(({ title, items }) => (
                                <div
                                    key={title}
                                    role="group"
                                    aria-label={title}
                                >
                                    <h3>{title}</h3>
                                    {Object.entries(items).map(
                                        ([name, Icon]) => (
                                            <button
                                                aria-current={
                                                    name === page
                                                        ? "page"
                                                        : undefined
                                                }
                                                key={name}
                                                onClick={() =>
                                                    navigate(name as Page)
                                                }
                                            >
                                                <Icon aria-hidden="true" />
                                                {name}
                                            </button>
                                        ),
                                    )}
                                </div>
                            ))}
                        </nav>
                        <h3>Recent chats</h3>
                        <div className="recent">
                            {!recent.length && (
                                <p>
                                    {connected
                                        ? "No saved chats yet."
                                        : "Connect to see your chats."}
                                </p>
                            )}
                            {recent.map((s) => (
                                <button
                                    key={s.session_id}
                                    disabled={!!busy}
                                    aria-current={
                                        s.session_id === session?.session_id &&
                                        page === "Chat"
                                            ? "page"
                                            : undefined
                                    }
                                    onClick={() => open(s)}
                                >
                                    <MessageSquare />
                                    <span>
                                        {s.title === "New chat"
                                            ? "Untitled conversation"
                                            : s.title}
                                    </span>
                                </button>
                            ))}
                        </div>
                        <div className="account">
                            {connected ? (
                                <button onClick={signOut}>
                                    <LogOut />
                                    Disconnect
                                </button>
                            ) : (
                                <button onClick={() => authorize()}>
                                    <LogIn />
                                    Connect account
                                </button>
                            )}
                        </div>
                    </aside>
                    <main inert={menu}>
                        <header>
                            <button
                                className="icon mobileOnly"
                                ref={menuButton}
                                aria-controls="workspace-sidebar"
                                aria-expanded={menu}
                                aria-label="Open menu"
                                onClick={() => setMenu(true)}
                            >
                                <Menu />
                            </button>
                            <button
                                className="icon desktop"
                                aria-controls="workspace-sidebar"
                                aria-expanded={!collapsed}
                                aria-label="Toggle sidebar"
                                onClick={() => setCollapsed(!collapsed)}
                            >
                                <PanelLeft />
                            </button>
                            <strong>{title}</strong>
                            {page === "Chat" && session && (
                                <>
                                    <button
                                        aria-label="Request rename"
                                        title="Request rename"
                                        disabled={
                                            locked ||
                                            archived ||
                                            !agent?.skills.tool?.includes(
                                                "rename_session",
                                            )
                                        }
                                        className="icon"
                                        onClick={() => {
                                            setRename(true);
                                            setError("");
                                            dialog.current?.showModal();
                                            requestAnimationFrame(() =>
                                                dialog.current
                                                    ?.querySelector("input")
                                                    ?.focus(),
                                            );
                                        }}
                                    >
                                        <Pencil />
                                    </button>
                                    <button
                                        aria-label="Delete chat"
                                        title="Delete chat"
                                        className="icon"
                                        onClick={remove}
                                    >
                                        <Trash2 />
                                    </button>
                                </>
                            )}
                            <div className="spacer" />
                            {connected && (page !== "Chat" || session) && (
                                <button
                                    aria-label="Refresh"
                                    title="Refresh"
                                    className="icon"
                                    onClick={() =>
                                        page === "Chat"
                                            ? run("Refreshing", async () => {
                                                  const data =
                                                      await loadAgents();
                                                  if (
                                                      data.user.some(
                                                          (a) =>
                                                              a.id === agentId,
                                                      )
                                                  )
                                                      await refresh(session!);
                                              })
                                            : navigate(page)
                                    }
                                >
                                    <RefreshCw />
                                </button>
                            )}
                            <button
                                aria-label={dark ? "Light theme" : "Dark theme"}
                                className="icon"
                                onClick={() => {
                                    setDark(!dark);
                                    localStorage.setItem(
                                        "theme",
                                        dark ? "light" : "dark",
                                    );
                                }}
                            >
                                {dark ? <Sun /> : <Moon />}
                            </button>
                            {!connected && (
                                <button
                                    className="outline"
                                    onClick={() => authorize()}
                                >
                                    <LogIn />
                                    Connect
                                </button>
                            )}
                        </header>
                        {error && !dialog.current?.open && (
                            <div role="alert">
                                {error}
                                <button
                                    aria-label="Dismiss error"
                                    className="icon"
                                    onClick={() => setError("")}
                                >
                                    <X />
                                </button>
                            </div>
                        )}
                        <div key={page} className="scroll" aria-busy={!!busy}>
                            {page !== "Chat" && panelState === "loading" && (
                                <section className="page">
                                    <h2>Loading {page}…</h2>
                                </section>
                            )}
                            {page !== "Chat" && panelState === "failed" && (
                                <section className="page">
                                    <h2>Could not load {page}</h2>
                                    <p role="alert">{panelError}</p>
                                    <button
                                        className="outline"
                                        onClick={() => navigate(page)}
                                    >
                                        <RefreshCw /> Try again
                                    </button>
                                </section>
                            )}
                            {page === "Documents" && panelState === "ready" && (
                                <Documents
                                    api={api}
                                    run={run}
                                    items={docs}
                                    result={indexResult}
                                    showResult={setIndexResult}
                                    reindex={indexDocument}
                                    upload={attach}
                                    reload={reloadDocs}
                                />
                            )}
                            {page === "Agent Management" &&
                                panelState === "ready" &&
                                directory && (
                                    <ChatBoundary
                                        fallback={
                                            <p role="alert">
                                                Could not display agent details.
                                                Reopen Agent Management to
                                                retry.
                                            </p>
                                        }
                                    >
                                        <Agents
                                            trace={(id) =>
                                                navigate("Flask Requests", id)
                                            }
                                            initialId={jump}
                                            directory={directory}
                                            choose={startAgent}
                                            api={api}
                                            refresh={loadDirectory}
                                            logs={(id) =>
                                                navigate("System logs", id)
                                            }
                                            tokens={(id) =>
                                                navigate("Agent tokens", id)
                                            }
                                            open={(id) =>
                                                navigate("Agent activity", id)
                                            }
                                        />
                                    </ChatBoundary>
                                )}
                            {page === "Agent activity" &&
                                panelState === "ready" && (
                                    <ChatBoundary
                                        fallback={
                                            <p role="alert">
                                                Could not display agent
                                                activity. Reopen the panel to
                                                retry.
                                            </p>
                                        }
                                    >
                                        <ActivityList
                                            initialId={jump}
                                            api={api}
                                            items={flows}
                                            sessions={sessions}
                                            open={(w) =>
                                                open(workflowSession(w), w)
                                            }
                                            act={decide}
                                        />
                                    </ChatBoundary>
                                )}
                            {page === "Flask Requests" &&
                                panelState === "ready" && (
                                    <ChatBoundary
                                        fallback={
                                            <p role="alert">
                                                Could not display the trace.
                                                Reopen Flask Requests.
                                            </p>
                                        }
                                    >
                                        <TracePanel
                                            initialId={jump}
                                            api={api}
                                            refresh={traceRefresh}
                                            created={(s) =>
                                                setSessions((old) => [
                                                    s,
                                                    ...old.filter(
                                                        (x) =>
                                                            x.session_id !==
                                                            s.session_id,
                                                    ),
                                                ])
                                            }
                                            openChat={(id) =>
                                                open(
                                                    sessions.find(
                                                        (s) =>
                                                            s.session_id === id,
                                                    ) || {
                                                        session_id: id,
                                                        title: "Chat",
                                                    },
                                                )
                                            }
                                        />
                                    </ChatBoundary>
                                )}
                            {page === "Agent tokens" &&
                                panelState === "ready" && (
                                    <ChatBoundary
                                        fallback={
                                            <p role="alert">
                                                Could not display token usage.
                                                Try Refresh.
                                            </p>
                                        }
                                    >
                                        <TokenDashboard
                                            key={tokenRefresh}
                                            api={api}
                                            sessions={sessions}
                                            initialId={jump}
                                            navigate={(target, id, message) =>
                                                target === "Chat"
                                                    ? open(
                                                          sessions.find(
                                                              (s) =>
                                                                  s.session_id ===
                                                                  id,
                                                          ) || {
                                                              session_id: id,
                                                              title: "Chat",
                                                          },
                                                          undefined,
                                                          message,
                                                      )
                                                    : navigate(target, id)
                                            }
                                        />
                                    </ChatBoundary>
                                )}
                            {page === "Data Explorer" &&
                                panelState === "ready" && (
                                    <ChatBoundary
                                        fallback={
                                            <p role="alert">
                                                Could not display database
                                                records. Reopen Data Explorer to
                                                retry.
                                            </p>
                                        }
                                    >
                                        <Explorer
                                            initialId={jump}
                                            api={api}
                                            refresh={explorerRefresh}
                                        />
                                    </ChatBoundary>
                                )}
                            {page === "System logs" &&
                                panelState === "ready" && (
                                    <ChatBoundary
                                        fallback={
                                            <p role="alert">
                                                Could not display system logs.
                                                Reopen the panel to retry.
                                            </p>
                                        }
                                    >
                                        <SystemLogs
                                            initialId={jump}
                                            api={api}
                                            workflows={flows}
                                        />
                                    </ChatBoundary>
                                )}
                            {page === "System status" &&
                                panelState === "ready" && (
                                    <ChatBoundary
                                        fallback={
                                            <p role="alert">
                                                Could not display service
                                                checks. Reopen System status to
                                                retry.
                                            </p>
                                        }
                                    >
                                        <StatusPanel
                                            api={api}
                                            refresh={statusRefresh}
                                        />
                                    </ChatBoundary>
                                )}
                            {page === "Chat" &&
                                (!messages.length &&
                                !pending &&
                                !flow &&
                                !(session && error) ? (
                                    agentId !== "general" && agent ? (
                                        <section className="page">
                                            <h2>{agent.name}</h2>
                                            <p>{agent.instructions}</p>
                                        </section>
                                    ) : (
                                        <Welcome
                                            choose={(text) => {
                                                setPrompt(text);
                                                document
                                                    .getElementById("prompt")
                                                    ?.focus();
                                            }}
                                        />
                                    )
                                ) : (
                                    <ChatBoundary
                                        key={session?.session_id}
                                        fallback={
                                            <div
                                                className="thread"
                                                role="log"
                                                aria-label="Chat messages"
                                            >
                                                <p role="alert">
                                                    Chat formatting failed.
                                                    Showing plain text.
                                                </p>
                                                {messages.map(
                                                    (m, i) =>
                                                        typeof m?.content ===
                                                            "string" && (
                                                            <p
                                                                key={i}
                                                                className={
                                                                    m.role ===
                                                                    "user"
                                                                        ? "user"
                                                                        : undefined
                                                                }
                                                            >
                                                                {m.content}
                                                            </p>
                                                        ),
                                                )}
                                                {pending && (
                                                    <div className="user">
                                                        {pending}
                                                    </div>
                                                )}
                                            </div>
                                        }
                                    >
                                        <Thread
                                            api={api}
                                            focusMessage={focusMessage}
                                            inspect={(id) =>
                                                navigate("Agent tokens", id)
                                            }
                                            messages={messages}
                                            pending={pending}
                                        />
                                    </ChatBoundary>
                                ))}
                            {page === "Chat" && flow && (
                                <ChatBoundary
                                    key={flow.workflow_id}
                                    fallback={
                                        <p className="progress" role="alert">
                                            Could not display agent activity.
                                            Try Refresh.
                                        </p>
                                    }
                                >
                                    <Progress
                                        workflow={flow}
                                        events={events}
                                        act={decide}
                                    />
                                </ChatBoundary>
                            )}
                        </div>
                        <div role="status">
                            {busy && (
                                <span className="line">
                                    <LoaderCircle />
                                    {busy}
                                    {step ? " · " + step : ""}…
                                </span>
                            )}
                        </div>
                        {page === "Chat" && (
                            <Composer
                                api={api}
                                manage={(id) =>
                                    navigate("Agent Management", id)
                                }
                                agents={connected ? catalog.user : undefined}
                                switchAgent={startAgent}
                                archived={archived}
                                value={prompt}
                                set={setPrompt}
                                source={source}
                                select={setSource}
                                send={() => send()}
                                attach={attach}
                                agent={agent}
                                blocked={
                                    !!locked ||
                                    archived ||
                                    (connected && !agent)
                                }
                            />
                        )}
                    </main>
                </fieldset>
            </SystemRegistry.Provider>
            <input
                type="file"
                hidden
                ref={file}
                accept={documentFormats}
                onChange={(e) => {
                    const upload = e.target.files?.[0];
                    e.target.value = "";
                    if (!upload) return;
                    indexDocument(upload);
                }}
            />
            <dialog
                ref={dialog}
                aria-labelledby="dialog-title"
                onCancel={(e) => {
                    if (busy) e.preventDefault();
                }}
                onClose={() => {
                    dialog.current?.querySelector("form")?.reset();
                    setError("");
                }}
            >
                <form
                    onSubmit={(e) => {
                        e.preventDefault();
                        const value = String(
                            new FormData(e.currentTarget).get("value"),
                        ).trim();
                        if (!value || busy) return;
                        if (rename) {
                            dialog.current?.close();
                            send(value);
                        } else run("Connecting", () => signIn(value));
                    }}
                    key={String(rename) + String(connected)}
                >
                    <div className="split">
                        <ShieldCheck />
                        <button
                            type="button"
                            className="icon"
                            aria-label="Cancel"
                            disabled={!!busy}
                            onClick={() => dialog.current?.close()}
                        >
                            <X />
                        </button>
                    </div>
                    <h2 id="dialog-title">
                        {rename ? "Request rename" : "Connect to BMF Agent"}
                    </h2>
                    <p>
                        {rename
                            ? "Review and approve the change before it takes effect."
                            : "Use your individual access token. This tab stays connected across reloads for up to 8 hours. Disconnect when finished."}
                    </p>
                    <label>
                        {rename ? "New title" : "Access token"}
                        <input
                            name="value"
                            type={rename ? "text" : "password"}
                            autoComplete="off"
                            maxLength={rename ? 120 : undefined}
                            required
                        />
                    </label>
                    {error && <div role="alert">{error}</div>}
                    <button className="primary" disabled={!!busy}>
                        {busy || (rename ? "Submit request" : "Connect")}
                    </button>
                </form>
            </dialog>
        </div>
    );
}
function App() {
    const [workspace, setWorkspace] = useState(0);
    const [expired, setExpired] = useState(false);
    return (
        <Workspace
            key={workspace}
            expired={expired}
            disconnect={(timedOut) => {
                clearWebLink();
                sessionStorage.removeItem(agentKey);
                sessionStorage.removeItem("bmf.tokens");
                sessionStorage.removeItem(tabKey);
                sessionStorage.removeItem(pageKey);
                sessionStorage.removeItem(chatKey);
                setExpired(timedOut);
                setWorkspace(workspace + 1);
            }}
        />
    );
}
createRoot(document.getElementById("root")!).render(<App />);
