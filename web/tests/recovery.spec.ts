import { test, expect } from "@playwright/test";

const session = { session_id: "s", title: "Existing chat" };
const question = { message_id: "q", role: "user", content: "Hello" };
const answer = {
    message_id: "a",
    status: "completed",
    answer: "Saved answer",
    citations: [],
    tools_used: [],
};
const error = { error: { message: "BMF timed out." } };

test.beforeEach(async ({ page }) => {
    await page.route("**/api/ai-agent/agents", (r) =>
        r.fulfill({
            json: {
                system: [
                    {
                        id: "tool",
                        name: "Tool",
                        description: "Tool execution",
                        skills: ["chat"],
                    },
                ],
                user: [
                    {
                        id: "general",
                        name: "General Assistant",
                        skills: { tool: ["rename_session"] },
                    },
                ],
            },
        }),
    );
    await page.route("**/api/ai-agent/sessions?*", (route) =>
        route.fulfill({ json: { items: [session] } }),
    );
    await page.route("**/api/ai-agent/web-session", (route) =>
        route.fulfill({ status: 204 }),
    );
    await page.goto("/ai/");
    await page.getByRole("button", { name: "Connect", exact: true }).click();
    await page.getByLabel("Access token").fill("test");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("interruption survives reopening and retry limit unlocks the composer", async ({
    page,
}) => {
    let failed = false;
    const flow = () => ({
        workflow_id: "w",
        session_id: "s",
        step: "run",
        status: failed ? "failed" : "running",
        created_at: "2026-01-01",
    });
    await page.route("**/api/ai-agent/sessions/s?*", (route) =>
        route.fulfill({ json: { items: [question] } }),
    );
    await page.route("**/api/ai-agent/workflows**", (route) => {
        const path = new URL(route.request().url()).pathname;
        if (path.endsWith("/retry")) {
            failed = true;
            return route.fulfill({ status: 504, json: error });
        }
        if (path.endsWith("/history"))
            return route.fulfill({
                json: {
                    items: [
                        {
                            event_id: "e",
                            step: "run",
                            outcome: "error",
                            duration_ms: 100,
                            role: "agent",
                        },
                    ],
                },
            });
        return route.fulfill({
            json: path.endsWith("/w") ? flow() : { items: [flow()] },
        });
    });
    await page
        .getByRole("button", { name: "Agent activity", exact: true })
        .click();
    await page.getByLabel("Filter workflows").selectOption("interrupted");
    await page
        .getByRole("button", { name: /Existing chat.*Interrupted/ })
        .click();
    await expect(page.getByText(/last attempt stopped/)).toBeVisible();
    await page.getByRole("button", { name: "Resume workflow" }).click();
    await expect(page.getByRole("alert")).toContainText("BMF timed out");
    await expect(page.getByText(/Retry limit reached/)).toBeVisible();
    await expect(
        page.getByRole("button", { name: "Resume workflow" }),
    ).toHaveCount(0);
    await expect(page.getByLabel("Message", { exact: true })).toBeEnabled();
});

for (const success of [true, false]) {
    test(`history outage preserves the ${success ? "answer" : "original error"}`, async ({
        page,
    }) => {
        await page.route("**/api/ai-agent/sessions", (route) =>
            route.fulfill({ json: session }),
        );
        await page.route("**/api/ai-agent/sessions?*", (route) =>
            route.fulfill({
                status: 503,
                json: { error: { message: "History unavailable" } },
            }),
        );
        await page.route("**/api/ai-agent/chat", (route) =>
            route.fulfill({
                status: success ? 200 : 504,
                json: success ? answer : error,
            }),
        );
        const input = page.getByLabel("Message", { exact: true });
        await input.fill(question.content);
        await input.press("Enter");
        await expect(page.getByRole("alert")).toContainText(
            success ? "History unavailable" : "BMF timed out",
        );
        if (success) {
            await expect(page.locator("article")).toContainText(answer.answer);
            await expect(page.locator(".user")).toHaveText(question.content);
        } else await expect(input).toHaveValue(question.content);
    });
}

test("reply stays visible until history catches up without duplicates", async ({
    page,
}) => {
    let stale = true;
    await page.route("**/api/ai-agent/sessions", (route) =>
        route.fulfill({ json: session }),
    );
    await page.route("**/api/ai-agent/chat", (route) =>
        route.fulfill({ json: answer }),
    );
    await page.route("**/api/ai-agent/workflows?*", (route) =>
        route.fulfill({ json: { items: [] } }),
    );
    await page.route("**/api/ai-agent/sessions/s?*", (route) =>
        route.fulfill({
            json: {
                items: stale
                    ? [question]
                    : [
                          question,
                          {
                              ...answer,
                              role: "assistant",
                              content: answer.answer,
                          },
                      ],
            },
        }),
    );
    const input = page.getByLabel("Message", { exact: true });
    await input.fill(question.content);
    await input.press("Enter");
    await expect(page.getByRole("alert")).toContainText("missing from history");
    await expect(page.locator("article")).toContainText(answer.answer);
    stale = false;
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    await expect(
        page.getByRole("button", { name: "Refresh", exact: true }),
    ).toBeEnabled();
    await expect(page.getByRole("alert")).toHaveCount(0);
    await expect(page.locator("article")).toHaveCount(1);
    await expect(page.locator(".user")).toHaveCount(1);
});

for (const [name, path, empty] of [
    ["Documents", "documents", "Files (0)"],
    ["Agent activity", "workflows", "No workflows yet."],
]) {
    test(`${name} distinguishes a failed request from an empty list and survives reload`, async ({
        page,
    }) => {
        let failed = true;
        await page.route(`**/api/ai-agent/${path}?*`, (route) =>
            route.fulfill(
                failed
                    ? {
                          status: 503,
                          json: { error: { message: "Service unavailable" } },
                      }
                    : { json: { items: [] } },
            ),
        );
        await page.getByRole("button", { name, exact: true }).click();
        await expect(page.getByRole("alert")).toContainText(
            "Service unavailable",
        );
        await expect(page.getByText(empty, { exact: true })).toHaveCount(0);
        failed = false;
        await page.getByRole("button", { name: "Try again" }).click();
        await expect(page.getByText(empty, { exact: true })).toBeInViewport();
        await page.reload();
        await expect(page.getByText(empty, { exact: true })).toBeInViewport();
        await expect(page.locator("header strong")).toHaveText(name);
    });
}

for (const empty of [true, false]) {
    test(
        empty
            ? "empty response keeps the prompt and explains how to retry"
            : "HTML-only reply survives empty history content and missing metadata",
        async ({ page }) => {
            const text = empty ? "   " : "<div>Four</div>";
            await page.route("**/api/ai-agent/sessions", (route) =>
                route.fulfill({ json: session }),
            );
            await page.route("**/api/ai-agent/chat", (route) =>
                route.fulfill({
                    json: {
                        status: "completed",
                        message_id: "a",
                        answer: text,
                    },
                }),
            );
            await page.route("**/api/ai-agent/workflows?*", (route) =>
                route.fulfill({ json: { items: [] } }),
            );
            await page.route("**/api/ai-agent/sessions/s?*", (route) =>
                route.fulfill({
                    json: {
                        items: empty
                            ? []
                            : [
                                  question,
                                  {
                                      message_id: "a",
                                      role: "assistant",
                                      content: "",
                                  },
                              ],
                    },
                }),
            );
            const input = page.getByLabel("Message", { exact: true });
            await input.fill(question.content);
            await input.press("Enter");
            await expect(page.getByRole("alert")).toContainText(
                empty ? "no reply" : "missing from history",
            );
            await expect(input).toBeEnabled();
            if (empty) {
                await expect(input).toHaveValue(question.content);
                await expect(page.getByRole("log")).toContainText(
                    "No messages saved",
                );
            } else {
                await expect(page.locator("article")).toContainText(text);
                await expect(page.locator("article")).toBeInViewport();
            }
        },
    );
}

test("Enter and Send keep the workspace mounted when scrolling returns a promise", async ({
    page,
}) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.evaluate(() => {
        const scroll = Element.prototype.scrollIntoView;
        Element.prototype.scrollIntoView = async function (options) {
            scroll.call(this, options);
        };
    });
    const items: object[] = [];
    await page.route("**/api/ai-agent/sessions", (route) =>
        route.fulfill({ json: session }),
    );
    await page.route("**/api/ai-agent/workflows?*", (route) =>
        route.fulfill({ json: { items: [] } }),
    );
    await page.route("**/api/ai-agent/sessions/s?*", (route) =>
        route.fulfill({ json: { items } }),
    );
    await page.route("**/api/ai-agent/chat", (route) => {
        const text = route.request().postDataJSON().message;
        const reply = {
            ...answer,
            message_id: "a" + items.length,
            answer: "Reply to " + text,
        };
        items.push(
            { ...question, message_id: "q" + items.length, content: text },
            { ...reply, role: "assistant", content: reply.answer },
        );
        return route.fulfill({ json: reply });
    });
    const input = page.getByLabel("Message", { exact: true });
    for (const text of ["first", "second"]) {
        await input.fill(text);
        if (text === "first") await input.press("Enter");
        else await page.getByRole("button", { name: "Send message" }).click();
        await expect(page.getByText("Reply to " + text)).toBeInViewport({
            timeout: 3000,
        });
        await expect(input).toBeEnabled();
        await expect(
            page.getByRole("button", { name: "New chat" }),
        ).toBeVisible();
    }
    expect(errors).toEqual([]);
    expect(items).toHaveLength(4);
});

test("a broken citation cannot unmount the chat or hide the answer", async ({
    page,
}) => {
    const reply = { ...answer, citations: [null] };
    await page.route("**/api/ai-agent/sessions", (route) =>
        route.fulfill({ json: session }),
    );
    await page.route("**/api/ai-agent/chat", (route) =>
        route.fulfill({ json: reply }),
    );
    await page.route("**/api/ai-agent/workflows?*", (route) =>
        route.fulfill({ json: { items: [] } }),
    );
    await page.route("**/api/ai-agent/sessions/s?*", (route) =>
        route.fulfill({
            json: {
                items: [
                    question,
                    { ...reply, role: "assistant", content: reply.answer },
                ],
            },
        }),
    );
    const input = page.getByLabel("Message", { exact: true });
    await input.fill(question.content);
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(input).toBeEnabled();
    await expect(page.locator("article")).toContainText(answer.answer);
    await expect(page.getByRole("button", { name: "New chat" })).toBeVisible();
});

test("trace feed recovers and updates a pending workflow", async ({ page }) => {
    const item = {
        request_id: "req-123",
        method: "POST",
        path: "/api/ai-agent/chat",
        status_code: null,
        created_at: new Date().toISOString(),
        session_id: "s",
        workflow_id: "w",
        status: "running",
        step: "plan_turn",
        attempts: 1,
        prompt: "Trace example",
    };
    let stage = 0;
    await page.route("**/api/ai-agent/traces*", (route) => {
        if (!stage)
            return route.fulfill({
                status: 503,
                json: { error: { message: "Storage unavailable" } },
            });
        return route.fulfill({
            json: {
                items: [
                    stage === 1
                        ? item
                        : {
                              ...item,
                              status_code: 503,
                              status: "failed",
                              duration_ms: 100,
                          },
                ],
                selected: item.request_id,
                events: [],
            },
        });
    });
    await page.getByRole("button", { name: "Agent Traceability" }).click();
    await expect(page.getByRole("alert")).toContainText("Storage unavailable");
    stage = 1;
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(page.locator(".trace-detail")).toContainText("running");
    stage = 2;
    await expect(page.locator(".trace-detail")).toContainText("failed");
    await page.getByLabel("Filter requests").selectOption("errors");
    await expect(page.locator(".trace-list")).toContainText("503");
});

test("activity inspects agent usage inline and follows the selected run to completion", async ({
    page,
}) => {
    const workflow = {
        workflow_id: "selected",
        session_id: "s",
        status: "running",
        step: "tools",
        created_at: "2026-01-01",
        attempts: 1,
    };
    const events = [
        {
            event_id: "a",
            step: "tools",
            role: "tool",
            outcome: "ok",
            duration_ms: 123,
            usage: { total_tokens: 36 },
        },
    ];
    let unavailable = true;
    await page.route("**/api/ai-agent/workflows**", (route) => {
        const path = new URL(route.request().url()).pathname;
        if (path.endsWith("/history")) {
            if (unavailable)
                return route.fulfill({
                    status: 503,
                    json: { error: { message: "History unavailable" } },
                });
            return route.fulfill({ json: { items: events } });
        }
        return route.fulfill({
            json: path.endsWith("/selected")
                ? workflow
                : {
                      items: [
                          workflow,
                          {
                              ...workflow,
                              workflow_id: "other",
                              status: "rejected",
                          },
                      ],
                  },
        });
    });
    await page
        .getByRole("button", { name: "Agent activity", exact: true })
        .click();
    const panel = page.locator(".activity");
    await page.getByLabel("Filter workflows").selectOption("running");
    await expect(panel.locator(".row")).toHaveCount(1);
    await panel.locator(".row").click();
    await expect(panel.getByRole("alert")).toContainText("History unavailable");
    unavailable = false;
    await panel.getByRole("button", { name: "Try again" }).click();
    await expect(panel.getByText("123 ms · 36 tokens")).toBeVisible();
    await expect(panel).toContainText("Attempts 1");
    workflow.status = "completed";
    workflow.step = "respond";
    events.push({
        ...events[0],
        event_id: "b",
        step: "respond",
        role: "response",
    });
    await expect(panel.getByText(/response · respond · ok/)).toBeVisible();
    await expect(panel.locator(".row")).toContainText("completed");
    await expect(
        panel.getByRole("button", { name: "Resume workflow" }),
    ).toHaveCount(0);
    await page.getByLabel("Filter workflows").selectOption("failed");
    await expect(panel).toContainText("No workflows match");
});

test("system status refreshes independently without running inference", async ({
    page,
}) => {
    await page.clock.install();
    let reads = 0,
        calls = 0;
    let outage = false;
    await page.route("**/api/ai-agent/monitor", (route) => {
        reads++;
        const ok = { state: "healthy", ms: 3 };
        return outage
            ? route.fulfill({
                  status: 503,
                  json: { error: { message: "Temporary outage" } },
              })
            : route.fulfill({
                  json: {
                      checks: {
                          bmf: { state: "untested", ms: null },
                          postgresql: ok,
                          chroma:
                              reads === 1 ? { state: "timeout", ms: 3000 } : ok,
                          documents: ok,
                          minilm: { state: "verified", ms: 1 },
                      },
                  },
              });
    });
    await page.route("**/api/ai-agent/mcp/servers", (route) =>
        route.fulfill({
            json: { items: [{ name: "catalog", available: true }] },
        }),
    );
    await page.route("**/api/ai-agent/infer", (route) => {
        calls++;
        return route.fulfill({ json: { answer: "OK" } });
    });
    await page
        .getByRole("button", { name: "System status", exact: true })
        .click();
    const panel = page.locator(".monitor");
    await expect(panel).toContainText("Needs attention");
    await expect(panel).toContainText("Check the Chroma service");
    await expect(panel).toContainText("Last checked");
    await page.clock.fastForward(31000);
    await expect(panel).toContainText("Partially verified");
    expect(calls).toBe(0);
    await page.getByRole("button", { name: "Test BMF" }).click();
    await expect(panel).toContainText("All checks passed");
    await page.getByLabel("Auto-refresh").selectOption("0");
    await expect(panel).not.toContainText("Refreshing…");
    const count = reads;
    await page.clock.fastForward(60000);
    expect(reads).toBe(count);
    outage = true;
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    await expect(panel.getByRole("alert")).toContainText("Temporary outage");
    await expect(panel).toContainText("Partially verified");
    await expect(panel.locator(".monitor-state.pass")).toHaveCount(4);
    expect(calls).toBe(1);
    await page.setViewportSize({ width: 375, height: 740 });
    expect(
        await page
            .locator(".scroll")
            .evaluate((e) => e.scrollWidth <= e.clientWidth),
    ).toBeTruthy();
});

test("indexing results survive list errors and distinguish failed replacements", async ({
    page,
}) => {
    const doc = {
        document_id: "doc",
        revision: 1,
        status: "ready",
        source: "memo.txt",
        scope: "knowledge",
        chunk_count: 1,
        updated_at: new Date().toISOString(),
    };
    let fail = false;
    await page.route("**/api/ai-agent/documents**", (route) => {
        if (route.request().method() === "POST")
            return fail
                ? route.fulfill({
                      status: 503,
                      json: { error: { message: "Indexing unavailable" } },
                  })
                : route.fulfill({ status: 201, json: doc });
        return fail
            ? route.fulfill({ json: { items: [{ ...doc, status: "failed" }] } })
            : route.fulfill({
                  status: 503,
                  json: { error: { message: "List unavailable" } },
              });
    });
    const input = page.locator('input[type="file"]');
    await input.setInputFiles({
        name: "memo.txt",
        mimeType: "text/plain",
        buffer: Buffer.from("original"),
    });
    const result = page.getByRole("region", { name: "Indexing result" });
    await expect(result).toContainText("Indexing complete");
    await expect(page.getByRole("alert")).toContainText("List unavailable");
    fail = true;
    await input.setInputFiles({
        name: "memo.txt",
        mimeType: "text/plain",
        buffer: Buffer.from("replacement"),
    });
    await expect(result).toContainText("Indexing failed");
    await expect(result).toContainText("previous revision is still searchable");
    await expect(result).toContainText("Indexing unavailable");
});

test("System logs recovers and isolates errors and unknown levels by prompt", async ({
    page,
}) => {
    const prompts = ["alpha", "beta"].map((id) => ({
        workflow_id: id,
        session_id: "s",
        created_at: "2026-01-01",
        prompt: id,
        status: "running",
    }));
    await page.route("**/api/ai-agent/workflows?*", (r) =>
        r.fulfill({ json: { items: prompts } }),
    );
    let failed = true;
    await page.route("**/api/ai-agent/system-logs/*", (r) => {
        if (failed) return r.fulfill({ status: 503, json: error });
        const id = r.request().url().split("/").at(-1);
        return r.fulfill({
            json: {
                workflow_id: id,
                status: "failed",
                items: ["ERROR", "OTHER"].map((level) => ({
                    level,
                    source: "Flask",
                    message: id + "-" + level,
                    created_at: "2026-01-01",
                })),
            },
        });
    });
    await page.getByRole("button", { name: "System logs" }).click();
    await expect(page.getByRole("alert")).toContainText(
        "Could not refresh logs",
    );
    failed = false;
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(page.locator(".log-entry")).toHaveCount(2);
    await page.getByRole("button", { name: "Unknown", exact: true }).click();
    await expect(page.locator(".log-entry")).toHaveCount(1);
    await expect(page.locator(".log-entry")).toContainText("alpha-ERROR");
    await page.getByLabel("Select prompt").selectOption("beta");
    await expect(page.locator(".log-entry")).toContainText("beta-ERROR");
    await page.getByRole("button", { name: "Error", exact: true }).click();
    await expect(page.locator(".log-entry")).toHaveCount(0);
});

test("Agent tokens recovers, filters by agent and exports only measured fields", async ({
    page,
}) => {
    let failed = true;
    const metric = {
        provider: "BMF",
        total: 210,
        input: 150,
        output: 60,
        workflows: 1,
        executions: 1,
        calls: 2,
        measured: 1,
        missing: 1,
        historical: 0,
        records: 2,
        measured_workflows: 1,
        workflow_tokens: 210,
    };
    await page.route("**/api/ai-agent/tokens/report", (r) => {
        if (failed) return r.fulfill({ status: 503, json: error });
        const q = r.request().postDataJSON();
        if (q.export)
            return r.fulfill({
                json: {
                    rows: [{ model: "=fake", total_tokens: 210 }],
                    after: null,
                },
            });
        return r.fulfill({
            json: {
                totals: [metric],
                agents: [{ ...metric, agent_role: "tool" }],
                models: [{ ...metric, model: "test" }],
                days: [{ ...metric, day: "2026-01-01" }],
                hours: [{ ...metric, hour: 1 }],
                rows: [],
                prompts: [],
                model_options: ["test"],
            },
        });
    });
    await page.getByRole("button", { name: "Agent tokens" }).click();
    await expect(page.getByRole("alert")).toBeVisible();
    failed = false;
    await page.getByRole("button", { name: "Retry" }).click();
    await expect(page.locator(".tk-stats")).toContainText("210");
    await expect(page.locator(".tk-stats")).toContainText("1 / 2");
    const req = page.waitForRequest(
        (r) =>
            r.url().endsWith("/tokens/report") &&
            r.postDataJSON().role === "tool",
    );
    await page.getByRole("button", { name: "Tool details" }).click();
    await req;
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export CSV" }).click();
    const text = Buffer.concat(
        await (await (await download).createReadStream()).toArray(),
    ).toString();
    expect(text).toContain("'=fake");
});

test("a revoked agent cannot restore its saved chat into General Assistant", async ({
    page,
}) => {
    await page.evaluate(() => {
        sessionStorage.setItem("bmf.agent", "revoked");
        sessionStorage.setItem("bmf.chat", "private");
    });
    await page.route("**/api/ai-agent/sessions?*", (r) =>
        r.fulfill({
            json: {
                items: [
                    session,
                    {
                        session_id: "private",
                        title: "Private project",
                        agent_id: "revoked",
                    },
                ],
            },
        }),
    );
    let opened = false;
    await page.route("**/api/ai-agent/sessions/private?*", (r) => {
        opened = true;
        return r.fulfill({ json: { items: [question] } });
    });
    await page.reload();
    await expect(page.getByLabel("Chat agent")).toHaveText("General Assistant");
    await expect(
        page.getByRole("button", { name: "Existing chat" }),
    ).toBeVisible();
    await expect(page.getByText("Private project")).toHaveCount(0);
    expect(opened).toBe(false);
    expect(
        await page.evaluate(() => sessionStorage.getItem("bmf.chat")),
    ).toBeNull();
});
