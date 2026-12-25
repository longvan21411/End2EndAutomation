export type Session = { session_id: string; title: string };
export type Citation = {
    source: string;
    page?: number;
    reference?: number;
    line_start?: number;
    line_end?: number;
};
export type Message = {
    message_id: string;
    role: string;
    content: string;
    citations: Citation[];
    tools_used: {
        call_id: string;
        name: string;
        status: string;
        result: unknown;
    }[];
};
export type DocumentRow = {
    document_id: string;
    source: string;
    scope: string;
    status: string;
    chunk_count: number;
    revision: number;
};
export type Match = { excerpt: string; citation: Citation };
export type Workflow = {
    workflow_id: string;
    session_id: string;
    status: string;
    step: string;
    created_at: string;
    pending_action?: { action_id: string; arguments: { title: string } };
};
export type AgentEvent = {
    event_id: string;
    role: string;
    step: string;
    outcome: string;
    duration_ms: number;
    usage?: { total_tokens: number };
};
export type Status = { status: string; components: Record<string, string> };
type Page<T> = { items: T[]; next_cursor: string | null };

export function service(token: string) {
    async function request<T>(
        path: string,
        method = "GET",
        data?: object,
        key?: string,
    ): Promise<T> {
        const headers = new Headers({ Authorization: "Bearer " + token });
        if (key) headers.set("Idempotency-Key", key);
        const file = data instanceof FormData;
        if (data && !file) headers.set("Content-Type", "application/json");
        const response = await fetch("/api/ai-agent" + path, {
            method,
            headers,
            body: file ? data : JSON.stringify(data),
            redirect: "error",
            cache: "no-store",
            signal: AbortSignal.timeout(180000),
        });
        if (response.status === 204) return undefined as T;
        const body = await response.json().catch(() => null);
        if (!response.ok || !body) {
            if (response.status === 401)
                throw Error("Access denied. Check your individual token.");
            if (response.status === 403)
                throw Error(
                    "Access denied. This action requires additional permissions.",
                );
            throw Error(
                body?.error?.message ||
                    "The service did not respond. Try again.",
            );
        }
        return body;
    }
    async function list<T>(path: string) {
        let cursor = "",
            rows: T[] = [];
        do {
            const page: Page<T> = await request(path + "?limit=100" + cursor);
            rows.push(...page.items);
            cursor = page.next_cursor
                ? "&cursor=" + encodeURIComponent(page.next_cursor)
                : "";
        } while (cursor);
        return rows;
    }
    return { request, list };
}
export type Api = ReturnType<typeof service>;
export function locationOf(c: Citation) {
    return (
        c.source +
        (c.page
            ? " · Page " + c.page
            : c.line_start
              ? " · Lines " + c.line_start + "–" + c.line_end
              : "")
    );
}
export function errorText(error: unknown) {
    return error instanceof Error && error.name === "Error"
        ? error.message
        : "Connection interrupted. Refresh to check the latest changes.";
}
