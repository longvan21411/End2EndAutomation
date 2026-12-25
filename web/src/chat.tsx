import { useEffect, useRef } from "react";
import Markdown from "react-markdown";
import {
    ArrowUpRight,
    ArrowUp,
    Activity,
    BookOpen,
    FileText,
    Layers,
    Paperclip,
    ChevronDown,
    Wrench,
    Sparkles,
} from "lucide-react";
import { locationOf, type Message } from "./api";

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

export function Thread({
    messages,
    pending,
}: {
    messages: Message[];
    pending: string;
}) {
    const end = useRef<HTMLDivElement>(null);
    useEffect(
        () => end.current?.scrollIntoView({ block: "nearest" }),
        [messages, pending],
    );
    return (
        <div className="thread" role="log" aria-label="Chat messages">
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
                            {m.content}
                        </Markdown>
                        {m.citations.map((c) => (
                            <span key={c.reference} className="citation">
                                <FileText size={14} />[{c.reference}]{" "}
                                {locationOf(c)}
                            </span>
                        ))}
                        {m.tools_used.map((t) => (
                            <details key={t.call_id}>
                                <summary>
                                    <Wrench size={14} /> {t.name} · {t.status}
                                </summary>
                                <pre>{JSON.stringify(t.result, null, 2)}</pre>
                            </details>
                        ))}
                    </article>
                ),
            )}
            {pending && <div className="user">{pending}</div>}
            <div ref={end} />
        </div>
    );
}

type ComposerProps = {
    value: string;
    set: (text: string) => void;
    source: string;
    select: (source: string) => void;
    send: () => void;
    attach: () => void;
    blocked: boolean;
};
export function Composer({
    value,
    set,
    source,
    select,
    send,
    attach,
    blocked,
}: ComposerProps) {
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
                    placeholder="Ask BMF Agent anything…"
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
                <div className="line">
                    <button
                        type="button"
                        className="icon"
                        title="Upload a document"
                        aria-label="Upload a document"
                        onClick={attach}
                    >
                        <Paperclip size={19} />
                    </button>
                    <label className="source">
                        <Layers size={15} />
                        <select
                            value={source}
                            onChange={(e) => select(e.target.value)}
                            aria-label="Source"
                        >
                            <option value="auto">Auto source</option>
                            <option value="knowledge">My documents</option>
                            <option value="repository">Repository</option>
                            <option value="chat">Chat only</option>
                            <option value="chat_memory">Saved memory</option>
                            <option value="lessons_learned">
                                Lessons learned
                            </option>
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
            <small>AI can make mistakes. Check important information.</small>
        </div>
    );
}
