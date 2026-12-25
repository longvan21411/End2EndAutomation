import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
    Plus,
    Library,
    Activity,
    Server,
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
    errorText,
    type AgentEvent,
    type DocumentRow,
    type Session,
    type Workflow,
    type Status,
    type Message,
} from "./api";
import { Mark, Composer, Thread, Welcome } from "./chat";
import {
    ActivityList,
    Documents,
    Progress,
    StatusPanel,
    type Run,
} from "./panels";
import "./style.css";

const pages = {
    Documents: Library,
    "Agent activity": Activity,
    "System status": Server,
};
type Page = "Chat" | keyof typeof pages;
function Workspace({ disconnect }: { disconnect: () => void }) {
    const [dark, setDark] = useState(localStorage.getItem("theme") === "dark");
    const [menu, setMenu] = useState(false);
    useEffect(() => {
        const desktop = matchMedia("(min-width:801px)");
        const close = () => setMenu(false);
        desktop.addEventListener("change", close);
        return () => desktop.removeEventListener("change", close);
    }, []);
    const [collapsed, setCollapsed] = useState(false);
    const [page, setPage] = useState<Page>("Chat");
    const [token, setToken] = useState("");
    const api = service(token);
    const dialog = useRef<HTMLDialogElement>(null);
    const [rename, setRename] = useState(false);
    const [error, setError] = useState("");
    const [busy, setBusy] = useState("");
    const [sessions, setSessions] = useState<Session[]>([]);
    const [session, setSession] = useState<Session>();
    const [messages, setMessages] = useState<Message[]>([]);
    const [prompt, setPrompt] = useState("");
    const [source, setSource] = useState("auto");
    const [pending, setPending] = useState("");
    const [docs, setDocs] = useState<DocumentRow[]>([]);
    const [flows, setFlows] = useState<Workflow[]>([]);
    const [flow, setFlow] = useState<Workflow>();
    const [events, setEvents] = useState<AgentEvent[]>([]);
    const [status, setStatus] = useState<Status>();
    const [servers, setServers] = useState<
        { name: string; available: boolean }[]
    >([]);
    const file = useRef<HTMLInputElement>(null);
    const [step, setStep] = useState("");
    const [target, setTarget] = useState<Page>("Chat");
    useEffect(() => {
        if (!busy && page === "Chat" && flow?.pending_action)
            document
                .querySelector(".progress")
                ?.scrollIntoView({ block: "nearest" });
    }, [flow, page, busy]);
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
    function authorize(next: Page = "Chat") {
        if (token) return true;
        setTarget(next);
        setRename(false);
        setError("");
        setMenu(false);
        dialog.current?.showModal();
        dialog.current?.querySelector("input")?.focus();
        return false;
    }
    async function signIn(value: string) {
        const client = service(value);
        const list = await client.list<Session>("/sessions");
        setSessions(list);
        setToken(value);
        dialog.current?.close();
        if (target !== "Chat") await loadPage(target, client);
    }
    async function reloadDocs() {
        setDocs(await api.list("/documents"));
    }
    async function loadPage(next: Page, client = api) {
        setPage(next);
        if (next === "Documents") setDocs(await client.list("/documents"));
        if (next === "Agent activity")
            setFlows(await client.list("/workflows"));
        if (next === "System status") {
            setStatus(await client.request("/status"));
            setServers(
                (
                    await client.request<{ items: typeof servers }>(
                        "/mcp/servers",
                    )
                ).items,
            );
        }
    }
    function navigate(next: Page) {
        if (!authorize(next)) return;
        setMenu(false);
        run("Loading", () => loadPage(next));
    }
    async function showSession(s: Session, selected?: Workflow) {
        const [items, all] = await Promise.all([
            api.list<Message>("/sessions/" + s.session_id),
            api.list<Workflow>("/workflows"),
        ]);
        const active = all.find((w) => w.session_id === s.session_id);
        const latest = selected || active;
        let detail: Workflow | undefined,
            history: AgentEvent[] = [];
        if (latest) {
            const path = "/workflows/" + latest.workflow_id;
            detail = await api.request(path);
            history = await api.list(path + "/history");
        }
        setFlows(all);
        setSession(s);
        setMessages(items);
        setEvents(history);
        setFlow(detail);
        setPage("Chat");
    }
    function open(s: Session, w?: Workflow) {
        setMenu(false);
        setPrompt("");
        run("Opening chat", () => showSession(s, w));
    }
    function fresh() {
        setPage("Chat");
        setMenu(false);
        setSession(undefined);
        setMessages([]);
        setPrompt("");
        setSource("auto");
        setFlow(undefined);
        setError("");
        requestAnimationFrame(() => document.getElementById("prompt")?.focus());
    }
    async function refresh(s: Session) {
        const list = await api.list<Session>("/sessions");
        setSessions(list);
        await showSession(
            list.find((item) => item.session_id === s.session_id) || s,
        );
    }
    function send(title?: string) {
        const text = title ? "Rename this chat to " + title : prompt.trim();
        if (!text || locked || !authorize()) return;
        run("Working", async () => {
            const s =
                session ||
                (await api.request<Session>("/sessions", "POST", {
                    title: text.slice(0, 70),
                }));
            setSession(s);
            setPending(text);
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
                await api.request("/chat", "POST", body, crypto.randomUUID());
                if (!title) setPrompt("");
            } finally {
                polling = false;
                clearInterval(timer);
                setPending("");
                await refresh(s);
            }
        });
    }
    function decide(choice: string) {
        if (!flow || !session) return;
        run("Updating workflow", async () => {
            try {
                await api.request(
                    "/workflows/" + flow.workflow_id + "/" + choice,
                    "POST",
                    flow.pending_action
                        ? { action_id: flow.pending_action.action_id }
                        : undefined,
                    crypto.randomUUID(),
                );
            } finally {
                await refresh(session);
            }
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
    useEffect(() => {
        function escape(e: KeyboardEvent) {
            if (e.key === "Escape") setMenu(false);
        }
        document.addEventListener("keydown", escape);
        return () => document.removeEventListener("keydown", escape);
    }, []);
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
            <fieldset disabled={!!busy} className="layout">
                {menu && (
                    <button
                        aria-label="Dismiss navigation"
                        className="shade"
                        onClick={() => setMenu(false)}
                    />
                )}
                <aside ref={nav} aria-label="Workspace">
                    <div className="brand">
                        <Mark /> BMF Agent
                        <button
                            aria-label="Close menu"
                            className="icon mobileOnly"
                            onClick={() => setMenu(false)}
                        >
                            <X />
                        </button>
                    </div>
                    <button className="new" onClick={fresh}>
                        <Plus /> New chat
                    </button>
                    <nav>
                        {Object.entries(pages).map(([name, Icon]) => (
                            <button
                                className={name === page ? "active" : ""}
                                key={name}
                                onClick={() => navigate(name as Page)}
                            >
                                <Icon />
                                {name}
                            </button>
                        ))}
                    </nav>
                    <h3>Recent chats</h3>
                    <div className="recent">
                        {!sessions.length && (
                            <p>
                                {token
                                    ? "No saved chats yet."
                                    : "Connect to see your chats."}
                            </p>
                        )}
                        {sessions.map((s) => (
                            <button
                                key={s.session_id}
                                className={
                                    s.session_id === session?.session_id &&
                                    page === "Chat"
                                        ? "active"
                                        : ""
                                }
                                onClick={() => open(s)}
                            >
                                <MessageSquare />
                                <span>{s.title}</span>
                            </button>
                        ))}
                    </div>
                    <div className="account">
                        {token ? (
                            <button onClick={disconnect}>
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
                            aria-label="Open menu"
                            onClick={() => setMenu(true)}
                        >
                            <Menu />
                        </button>
                        <button
                            className="icon desktop"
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
                                    disabled={locked}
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
                        {token && (page !== "Chat" || session) && (
                            <button
                                aria-label="Refresh"
                                title="Refresh"
                                className="icon"
                                onClick={() =>
                                    page === "Chat"
                                        ? run("Refreshing", () =>
                                              refresh(session!),
                                          )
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
                        {!token && (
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
                    <div className="scroll" aria-busy={!!busy}>
                        {page === "Documents" && (
                            <Documents
                                api={api}
                                run={run}
                                items={docs}
                                upload={attach}
                                reload={reloadDocs}
                            />
                        )}
                        {page === "Agent activity" && (
                            <ActivityList
                                items={flows}
                                sessions={sessions}
                                open={(w) =>
                                    open(
                                        sessions.find(
                                            (s) =>
                                                s.session_id === w.session_id,
                                        ) || {
                                            session_id: w.session_id,
                                            title: "Chat",
                                        },
                                        w,
                                    )
                                }
                            />
                        )}
                        {page === "System status" && (
                            <StatusPanel status={status} servers={servers} />
                        )}
                        {page === "Chat" &&
                            (!messages.length && !pending && !session ? (
                                <Welcome
                                    choose={(text) => {
                                        setPrompt(text);
                                        document
                                            .getElementById("prompt")
                                            ?.focus();
                                    }}
                                />
                            ) : (
                                <Thread messages={messages} pending={pending} />
                            ))}
                        {page === "Chat" && flow && (
                            <Progress
                                workflow={flow}
                                events={events}
                                act={decide}
                            />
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
                            value={prompt}
                            set={setPrompt}
                            source={source}
                            select={setSource}
                            send={() => send()}
                            attach={attach}
                            blocked={!!locked}
                        />
                    )}
                </main>
            </fieldset>
            <input
                type="file"
                hidden
                ref={file}
                accept=".pdf,.md,.txt"
                onChange={(e) => {
                    const upload = e.target.files?.[0];
                    e.target.value = "";
                    if (!upload) return;
                    run("Indexing document", async () => {
                        const data = new FormData();
                        data.set("file", upload);
                        await api.request("/documents", "POST", data);
                        await loadPage("Documents");
                    });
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
                    key={String(rename) + String(!!token)}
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
                            : "Use your individual access token. It stays in memory until you disconnect or reload."}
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
    return (
        <Workspace
            key={workspace}
            disconnect={() => setWorkspace(workspace + 1)}
        />
    );
}
createRoot(document.getElementById("root")!).render(<App />);
