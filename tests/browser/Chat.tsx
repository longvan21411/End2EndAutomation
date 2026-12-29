import React, { useState } from "react";
import { createRoot } from "react-dom/client";

function Chat() {
    const [answer, setAnswer] = useState("");
    const [error, setError] = useState("");
    async function send() {
        const res = await fetch("/api/chat", {
            method: "POST",
            body: JSON.stringify({ message: "private-input" }),
        });
        if (!res.ok) {
            console.error("private-diagnostic");
            setError("private-error");
            throw Error("private-exception");
        }
        const body = await res.json();
        if (body.unmount) document.getElementById("root")!.replaceChildren();
        setAnswer(body.answer);
    }
    return (
        <main>
            <input
                data-testid="composer"
                onKeyDown={(e) => e.key === "Enter" && send()}
            />
            <button data-testid="send" onClick={send}>
                Send
            </button>
            <div data-testid="reply">{answer}</div>
            <div data-testid="error">{error}</div>
        </main>
    );
}
createRoot(document.getElementById("root")!).render(<Chat />);
