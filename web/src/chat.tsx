import { GitResult } from "./git-result";
import { AgentSummary, Sources, type UserAgent } from "./agents";
import type { Api } from "./api";
import { SystemRegistry } from "./registry";
import {
    useContext,
    Component,
    type ReactNode,
    useEffect,
    useLayoutEffect,
    useRef,
    useState,
} from "react";
import Markdown from "react-markdown";
import {
    X,
    Info,
    Check,
    ArrowUpRight,
    ArrowUp,
    Activity,
    Bot,
    BookOpen,
    FileText,
    Layers,
    Paperclip,
    ChevronDown,
    Wrench,
    Sparkles,
} from "lucide-react";
import { type Message } from "./api";
import { SourceReference } from "./source-reference";

export function Mark() {
    return (
        <svg viewBox="0 0 40 40" width="36" height="36" aria-hidden="true">
            <path fill="#73e6cf" d="M3 14 19 4q1-1 3 0l15 10-17 10Z" />
            <path fill="#5e9dff" d="m3 21 5-3 12 7 12-7 5 3-17 10Z" />
            <path fill="#a699ff" d="m3 28 5-3 12 7 12-7 5 3-17 10Z" />
        </svg>
    );
}

function Ribbon() {
    return (
        <svg className="ribbon" viewBox="0 -12 300 132" aria-hidden="true">
            <defs>
                <linearGradient id="flow" x1="0" y1=".6" x2="1" y2=".35">
                    <stop stopColor="#17c4a9" />
                    <stop offset=".36" stopColor="#18abc8" />
                    <stop offset=".63" stopColor="#4965ed" />
                    <stop offset="1" stopColor="#a17af8" />
                </linearGradient>
            </defs>
            {Array.from({ length: 36 }, (_, i) => {
                const a = i / 35;
                return (
                    <path
                        key={i}
                        d={`M 12 ${65 + a * 9} C 90 ${-65 + 180 * a} 103 ${183 - 157 * a} 154 ${67 - 32 * a} S 228 ${6 + 148 * a} 288 ${55 - a * 14}`}
                        fill="none"
                        stroke="url(#flow)"
                        strokeWidth="1.15"
                        opacity=".82"
                    />
                );
            })}
        </svg>
    );
}

const starters = [
    {
        icon: Activity,
        title: "Check live probes",
        text: "Check all three live probes and report their current status.",
    },
    {
        icon: BookOpen,
        title: "Explore deployment",
        text: "Show deployment documentation from the README and check all three live probes.",
    },
    {
        icon: Layers,
        title: "Look up a product",
        text: "Look up product 1 and calculate the total cost for three units in cents.",
    },
];

export function Welcome({ choose }: { choose: (text: string) => void }) {
    return (
        <section className="welcome">
            <Ribbon />
            <h1>How can I help you?</h1>
            <p>
                Ask a question, explore your documents, or check the platform.
            </p>
            <div className="starters">
                {starters.map(({ icon: Icon, title, text }) => (
                    <button key={title} onClick={() => choose(text)}>
                        <span>
                            <Icon size={21} />
                        </span>
                        <ArrowUpRight className="corner" size={16} />
                        {title}
                    </button>
                ))}
            </div>
        </section>
    );
}

export class ChatBoundary extends Component<{
    children: ReactNode;
    fallback: ReactNode;
}> {
    state = { failed: false };

    static getDerivedStateFromError() {
        return { failed: true };
    }

    render() {
        return this.state.failed ? this.props.fallback : this.props.children;
    }
}

function Answer({ text }: { text: string }) {
    const body = useRef<HTMLDivElement>(null);
    const [plain, setPlain] = useState(false);
    useLayoutEffect(() => {
        // Markdown can discard an entire HTML block or an image-only reply.
        if (body.current && !body.current.textContent?.trim()) setPlain(true);
    }, []);
    if (!text?.trim())
        return (
            <p>No reply was saved. Try Refresh or send your message again.</p>
        );
    if (plain) return <p>{text}</p>;
    return (
        <div ref={body}>
            <Markdown
                skipHtml
                components={{
                    img: () => null,
                    a: ({ href, children }) =>
                        href?.startsWith("https://") ? (
                            <a
                                href={href}
                                target="_blank"
                                rel="noopener noreferrer"
                            >
                                {children}
                            </a>
                        ) : (
                            <>{children}</>
                        ),
                }}
            >
                {text}
            </Markdown>
        </div>
    );
}

function Reply({ message: m, api }: { message: Message; api: Api }) {
    return (
        <>
            <Answer text={m.content} key={m.content} />
            {m.citations?.map((c) => (
                <span key={c.reference} className="citation">
                    <FileText size={14} />[{c.reference}]{" "}
                    <SourceReference citation={c} />
                </span>
            ))}
            {m.tools_used?.map((t) =>
                t.name.startsWith("git_") ? (
                    <GitResult key={t.call_id} api={api} reference={t.result} />
                ) : (
                    <details key={t.call_id}>
                        <summary>
                            <Wrench size={14} /> {t.name} · {t.status}
                        </summary>
                        <pre>{JSON.stringify(t.result, null, 2)}</pre>
                    </details>
                ),
            )}
        </>
    );
}

export function Thread({
    api,
    focusMessage,
    inspect,
    messages,
    pending,
}: {
    focusMessage: { current: string };
    api: Api;
    inspect: (id: string) => void;
    messages: Message[];
    pending: string;
}) {
    const thread = useRef<HTMLDivElement>(null);
    useEffect(() => {
        // Never return the browser's scroll result as a React cleanup function.
        const selected = messages.findIndex(
            (m) => m.message_id === focusMessage.current,
        );
        focusMessage.current = "";
        if (selected >= 0)
            thread.current?.children[selected]?.scrollIntoView?.({
                block: "start",
            });
        else
            thread.current?.lastElementChild?.scrollIntoView?.({
                block: "nearest",
            });
    }, [messages, pending]);
    return (
        <div
            ref={thread}
            className="thread"
            role="log"
            aria-label="Chat messages"
        >
            {messages.map((m) =>
                m.role === "user" ? (
                    <div key={m.message_id} className="user">
                        {m.content}
                    </div>
                ) : (
                    <article key={m.message_id}>
                        <strong className="line">
                            <Sparkles size={17} /> BMF Agent
                        </strong>
                        <ChatBoundary
                            fallback={
                                <p>
                                    {typeof m.content === "string"
                                        ? m.content
                                        : "Could not display this reply. Try Refresh."}
                                </p>
                            }
                        >
                            <Reply message={m} api={api} />
                            <button
                                className="token-link"
                                onClick={() => inspect(m.message_id)}
                            >
                                {m.usage && (
                                    <span>
                                        {m.usage.input_tokens} in ·{" "}
                                        {m.usage.output_tokens} out ·{" "}
                                        {m.usage.total_tokens} tokens
                                    </span>
                                )}
                                View token details →
                            </button>
                        </ChatBoundary>
                    </article>
                ),
            )}
            {pending && <div className="user">{pending}</div>}
            {!pending && !messages.length && (
                <p>
                    No messages saved yet. Send a message or refresh this chat.
                </p>
            )}
        </div>
    );
}

function AgentPicker({
    agents,
    active,
    api,
    choose,
    manage,
}: {
    agents: UserAgent[];
    active?: UserAgent;
    api: Api;
    choose: (id: string) => void;
    manage: (id?: string) => void;
}) {
    const system = useContext(SystemRegistry);
    const dialog = useRef<HTMLDialogElement>(null);
    const [query, setQuery] = useState("");
    const [id, setId] = useState("");
    const preview = agents.find((a) => a.id === id);
    const results = agents.filter((a) =>
        [a.id, a.name].some((value) =>
            value.toLowerCase().includes(query.trim().toLowerCase()),
        ),
    );
    function go(action: () => void) {
        dialog.current?.close();
        action();
    }
    function inspect(next: string) {
        setId(next);
        requestAnimationFrame(() => {
            dialog.current?.scrollTo(0, 0);
            dialog.current
                ?.querySelector<HTMLElement>(next ? ".picker-back" : "input")
                ?.focus();
        });
    }
    return (
        <dialog
            ref={dialog}
            id="agent-picker"
            aria-labelledby="picker-title"
            className={preview ? "agent-picker agent-preview" : "agent-picker"}
            onClose={() => {
                setQuery("");
                setId("");
            }}
        >
            <div className="split">
                <h2 id="picker-title">
                    {preview?.name ?? "Choose an assistant"}
                </h2>
                <button
                    className="icon"
                    aria-label="Close agent picker"
                    onClick={() => dialog.current?.close()}
                >
                    <X />
                </button>
            </div>
            {preview ? (
                <>
                    <button
                        className="picker-back outline"
                        onClick={() => inspect("")}
                    >
                        ← All assistants
                    </button>
                    <p>
                        {preview.id} · Version {preview.version?.slice(0, 8)}
                    </p>
                    <AgentSummary agent={preview} system={system} />
                    <h3>Knowledge</h3>
                    <Sources api={api} agent={preview} />
                    <h3>Suggested prompt</h3>
                    <p>
                        {preview.skills.research && preview.document_count !== 0
                            ? "Summarize the main requirements in my authorized documents and cite the sources."
                            : preview.skills.tool?.includes("chat")
                              ? "Help me plan a task and identify what information is missing."
                              : "Which project requirements are supported by the available evidence?"}
                    </p>
                    <div className="agent-actions">
                        <button
                            className="outline"
                            onClick={() => go(() => manage(preview.id))}
                        >
                            View full details
                        </button>
                        <button
                            className="primary"
                            onClick={() => go(() => choose(preview.id))}
                        >
                            Start new chat
                        </button>
                    </div>
                </>
            ) : (
                <>
                    <input
                        type="search"
                        aria-label="Search assistants"
                        placeholder="Search by name or ID"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                    />
                    <small>
                        Switching starts a new chat and clears the current
                        draft.
                    </small>
                    {!results.length && <p>No matching assistants.</p>}
                    {results.map((a) => (
                        <div key={a.id} className="picker-row">
                            <button
                                className="picker-choice"
                                aria-label={"Select " + a.name}
                                aria-pressed={a.id === active?.id}
                                onClick={() =>
                                    go(() => {
                                        if (a.id !== active?.id) choose(a.id);
                                    })
                                }
                            >
                                <Bot size={18} />
                                <span>
                                    <strong>{a.name}</strong>
                                    <small>{a.instructions}</small>
                                </span>
                                {a.id === active?.id && <Check size={18} />}
                            </button>
                            <button
                                className="icon"
                                aria-label={"About " + a.name}
                                onClick={() => inspect(a.id)}
                            >
                                <Info size={18} />
                            </button>
                        </div>
                    ))}
                    <button
                        className="outline"
                        onClick={() => go(() => manage())}
                    >
                        Manage User Agents
                    </button>
                </>
            )}
        </dialog>
    );
}

type ComposerProps = {
    api: Api;
    manage: (id?: string) => void;
    agents?: UserAgent[];
    switchAgent: (id: string) => void;
    archived: boolean;
    agent?: UserAgent;
    value: string;
    set: (text: string) => void;
    source: string;
    select: (source: string) => void;
    send: () => void;
    attach: () => void;
    blocked: boolean;
};
export function Composer({
    api,
    manage,
    agents,
    switchAgent,
    archived,
    agent,
    value,
    set,
    source,
    select,
    send,
    attach,
    blocked,
}: ComposerProps) {
    const project = agent && agent.id !== "general";
    return (
        <div className="dock">
            <form
                className="compose"
                onSubmit={(e) => {
                    e.preventDefault();
                    send();
                }}
            >
                <textarea
                    id="prompt"
                    aria-label="Message"
                    rows={2}
                    maxLength={8000}
                    value={value}
                    placeholder={
                        project
                            ? "Ask " + agent.name + "…"
                            : "Ask BMF Agent anything…"
                    }
                    onChange={(e) => set(e.target.value)}
                    onKeyDown={(e) => {
                        if (
                            e.key === "Enter" &&
                            !e.shiftKey &&
                            !e.nativeEvent.isComposing
                        ) {
                            e.preventDefault();
                            e.currentTarget.form?.requestSubmit();
                        }
                    }}
                />
                <div className="line composer-tools">
                    {agents && (
                        <button
                            type="button"
                            className="chat-agent"
                            aria-label="Chat agent"
                            aria-haspopup="dialog"
                            aria-controls="agent-picker"
                            aria-describedby="agent-hint"
                            onClick={() => {
                                const panel =
                                    document.querySelector<HTMLDialogElement>(
                                        "#agent-picker",
                                    );
                                panel?.showModal();
                                panel?.querySelector("input")?.focus();
                            }}
                        >
                            <Bot size={16} />
                            <span>{agent?.name ?? "Choose an assistant"}</span>
                            <ChevronDown size={14} />
                        </button>
                    )}
                    {!project && (
                        <button
                            type="button"
                            className="icon"
                            title="Upload a document"
                            aria-label="Upload a document"
                            onClick={attach}
                        >
                            <Paperclip size={19} />
                        </button>
                    )}
                    <label
                        className="source source-picker"
                        title="Select knowledge source"
                    >
                        <Layers size={15} />
                        <select
                            value={source}
                            onChange={(e) => select(e.target.value)}
                            aria-label="Source"
                        >
                            <option value="auto">Auto source</option>
                            {Object.entries({
                                knowledge: project
                                    ? "Project documents"
                                    : "My documents",
                                repository: "Repository",
                                chat: "Chat only",
                                chat_memory: "Saved memory",
                                lessons_learned: "Lessons learned",
                            })
                                .filter(
                                    ([key]) =>
                                        !project ||
                                        (key === "chat"
                                            ? agent.skills.tool?.includes(key)
                                            : agent.skills.research?.includes(
                                                  key,
                                              )),
                                )
                                .map(([key, label]) => (
                                    <option key={key} value={key}>
                                        {label}
                                    </option>
                                ))}
                        </select>
                        <ChevronDown size={14} />
                    </label>
                    <button
                        className="send primary"
                        aria-label="Send message"
                        disabled={blocked || !value.trim()}
                    >
                        <ArrowUp size={21} />
                    </button>
                </div>
            </form>
            {agents && (
                <AgentPicker
                    agents={agents}
                    active={agent}
                    api={api}
                    choose={switchAgent}
                    manage={manage}
                />
            )}
            <small>
                {agents && (
                    <span id="agent-hint">
                        {archived
                            ? "This conversation is read-only. Start a new chat to continue."
                            : project &&
                                agent.skills.research &&
                                source !== "chat" &&
                                (agent.available_sources
                                    ? source === "auto"
                                        ? !agent.available_sources.length
                                        : !agent.available_sources.includes(
                                              source,
                                          )
                                    : agent.document_count === 0)
                              ? "No accessible indexed documents for this source. Check agent configuration."
                              : "Switching agents starts a new chat."}{" "}
                    </span>
                )}
                AI can make mistakes. Check important information.
            </small>
        </div>
    );
}
