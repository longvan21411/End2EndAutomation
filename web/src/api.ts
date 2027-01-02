export const documentFormats = ".pdf,.md,.txt,.docx,.xlsx,.json";
export type Session = {
    agent_id?: string;
    configuration_version?: string | null;
    session_id: string;
    title: string;
};
export type Citation = {
    managed_url?: boolean;
    revision?: number;
    chunk_id?: string;
    source: string;
    page?: number;
    reference?: number;
    line_start?: number;
    line_end?: number;
    paragraph?: number;
    page_segment?: number;
    sheet?: string;
    range?: string;
    pointer?: string;
};
export type Message = {
    usage?: {
        input_tokens: number;
        output_tokens: number;
        total_tokens: number;
    } | null;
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
export type ChatResult =
    | ({ status: "completed"; answer: string } & Pick<
          Message,
          "message_id" | "citations" | "tools_used" | "usage"
      >)
    | { status: "awaiting_approval" | "rejected" };
export type DocumentRow = {
    sync?: { auto_update: boolean; next_check: string; outcome: string };
    projects?: string[];
    project_ids?: string[];
    document_id: string;
    source: string;
    scope: string;
    status: string;
    chunk_count: number;
    embedding_tokens?: number | null;
    revision: number;
    updated_at: string;
    error?: string | null;
    duplicate?: boolean;
    preview?: {
        ordinal: number;
        excerpt: string;
        locator: Omit<Citation, "source">;
    }[];
};
export type Match = { excerpt: string; citation: Citation };
export type Workflow = {
    playground?: boolean;
    scheduled_for?: string | null;
    agent_id?: string;
    workflow_id: string;
    session_id: string;
    status: string;
    step: string;
    created_at: string;
    prompt?: string;
    roles?: string[];
    issues?: { code: string }[];
    result?: {
        answer?: string;
        citations?: Citation[];
        retrieval?: { searches?: { references?: Citation[] }[] };
    };
    attempts?: number;
    pending_action?: { action_id: string; arguments: { title: string } };
};
export type AgentEvent = {
    event_id: string;
    created_at: string;
    agent_io?: {
        input: Record<string, unknown>;
        output: Record<string, unknown>;
    } | null;
    role: string;
    step: string;
    outcome: string;
    duration_ms: number;
    usage?: { total_tokens: number };
};
type Page<T> = { items: T[]; next_cursor: string | null };

export function service(
    tab: string,
    expired: () => void,
    scope?: { signal: AbortSignal; deny: () => void },
) {
    function scoped(signal: AbortSignal, deny: () => void): Api {
        return service(tab, expired, {
            signal: scope ? AbortSignal.any([scope.signal, signal]) : signal,
            deny,
        });
    }
    async function request<T>(
        path: string,
        method = "GET",
        data?: object,
        key?: string | { ifMatch: number },
        token?: string,
        onRequestId?: (id: string) => void,
        workflowId?: string,
    ): Promise<T> {
        const headers = new Headers({ "X-AI-Tab": tab });
        if (workflowId) headers.set("X-AI-Workflow", workflowId);
        if (token) headers.set("Authorization", "Bearer " + token);
        if (typeof key === "object")
            headers.set("If-Match", `"${key.ifMatch}"`);
        else if (key) headers.set("Idempotency-Key", key);
        const file = data instanceof FormData;
        if (data && !file) headers.set("Content-Type", "application/json");
        const timeout = AbortSignal.timeout(
            path.startsWith("/system-logs/") ||
                path === "/monitor" ||
                path === "/mcp/servers"
                ? 15000
                : 180000,
        );
        const response = await fetch("/api/ai-agent" + path, {
            method,
            headers,
            body: file ? data : JSON.stringify(data),
            redirect: "error",
            cache: "no-store",
            signal: scope ? AbortSignal.any([scope.signal, timeout]) : timeout,
        });
        scope?.signal.throwIfAborted();
        const requestId = response.headers.get("X-Request-ID");
        if (requestId) onRequestId?.(requestId);
        if (response.status === 204) return undefined as T;
        if (
            response.ok &&
            path.endsWith("/requirements/export") &&
            response.headers
                .get("Content-Disposition")
                ?.startsWith("attachment;")
        )
            return (await response.blob()) as T;
        const body = await response.json().catch(() => null);
        scope?.signal.throwIfAborted();
        if (!response.ok || !body) {
            if (
                response.status === 403 ||
                (response.status === 409 && path.includes("/expert/overview"))
            )
                scope?.deny();
            if (response.status === 401) {
                if (!token) expired();
                throw Error("Access denied. Check your individual token.");
            }
            if (path.startsWith("/website-crawl/"))
                throw Object.assign(
                    new Error(
                        body?.error?.message || "Unable to load URL sources.",
                    ),
                    { status: response.status },
                );
            if (path.includes("/requirements/"))
                throw Object.assign(
                    new Error(
                        body?.error?.message ||
                            "Unable to load the requirement record.",
                    ),
                    { status: response.status },
                );
            if (response.status === 403 && body?.error?.code !== "agent_denied")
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
    return { request, list, scoped };
}
export type Api = ReturnType<typeof service>;

export async function inspectWorkflow(api: Api, id: string) {
    const path = "/workflows/" + id;
    const workflow = await api.request<Workflow>(path);
    const events = await api.list<AgentEvent>(path + "/history");
    return { workflow, events };
}
export function documentLocation(c: Omit<Citation, "source">) {
    if (c.page) return "Page " + c.page;
    if (c.line_start) return "Lines " + c.line_start + "–" + c.line_end;
    if (c.paragraph)
        return "Paragraph " + c.paragraph + " · Segment " + c.page_segment;
    if (c.sheet) return c.sheet + "!" + c.range;
    if (c.pointer !== undefined) return "JSON " + (c.pointer || "root");
    return "";
}
export function locationOf(c: Citation) {
    const location = documentLocation(c);
    return location ? c.source + " · " + location : c.source;
}
export function errorText(error: unknown) {
    return error instanceof Error && error.name === "Error"
        ? error.message
        : "Connection interrupted. Refresh to check the latest changes.";
}

export type WebsiteCapabilities = {
    saved?: {
        directory: string;
        include: string[];
        exclude: string[];
        method: string;
        expected_revision: number;
    } & Record<
        "max_pages" | "max_depth" | "max_bytes" | "seconds" | "interval",
        number
    >;
    root: string;
    indexes: string[];
    methods: ("auto" | "links" | "llms" | "sitemap")[];
    limits: Record<
        "max_pages" | "max_depth" | "max_bytes" | "seconds" | "interval",
        number
    >;
};
export type WebsitePage = {
    position: number;
    via: string;
    parent?: string;
    depth: number;
    url: string;
    outcome: string;
    attempts: number;
};
export type WebsiteInventory = {
    items: WebsitePage[];
    next_cursor: string | null;
};
export type WebsiteJob = {
    website: boolean;
    snapshot: number;
    inventory_id?: string;
    actions?: ("pause" | "resume" | "cancel")[];
    counts?: Record<string, number>;
    progress?: Record<string, number>;
    error_code?: string;
};
