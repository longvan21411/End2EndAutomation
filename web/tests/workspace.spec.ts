import { test, expect, type Page } from "@playwright/test";
import { restoreActivity } from "./activity";

test("workspace navigation hides Agent activity", async ({ page }) => {
    await page.goto("/ai/");
    const nav = page.getByRole("navigation");
    await expect(
        nav.getByRole("button", { name: "Agent Management" }),
    ).toBeVisible();
    await expect(
        nav.getByRole("button", { name: "Agent activity" }),
    ).toHaveCount(0);
});

const systemRoleCount = 16;
const button = (page: Page, name: string) =>
    page.getByRole("button", { name, exact: true });
async function downloadLog(page: Page, label: string, kind: string) {
    const pending = page.waitForEvent("download");
    await button(page, label).click();
    const download = await pending;
    expect(download.suggestedFilename()).toMatch(
        new RegExp("^bmf-" + kind + "-.+[.]json$"),
    );
    const text = await (await download.createReadStream()).toArray();
    const body = Buffer.concat(text).toString("utf8");
    expect(body).not.toContain(process.env.TEST_ACCESS!);
    const log = JSON.parse(body);
    expect(log.kind).toBe(kind);
    expect(Date.parse(log.exported_at)).toBeGreaterThan(0);
    return log;
}
async function login(page: Page, token: string) {
    await page.goto("/ai/");
    await button(page, "Connect").click();
    await page.getByLabel("Access token").fill(token);
    await page.getByLabel("Access token").press("Enter");
    await expect(page.getByRole("dialog")).toHaveCount(0);
}
async function rename(page: Page, title: string) {
    await button(page, "Request rename").click();
    await page.getByLabel("New title").fill(title);
    await button(page, "Submit request").click();
    await expect(button(page, "Approve")).toBeVisible();
}
test("document, cited answer, activity, approval and session lifecycle", async ({
    page,
}) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Documents").click();
    const upload = page.waitForEvent("filechooser");
    await button(page, "Upload").click();
    await (
        await upload
    ).setFiles({
        name: "rollout.md",
        mimeType: "text/markdown",
        buffer: Buffer.from(
            "Deployment steps: **ship release** after tests. <img src=x onerror=alert(1)> ![x](https://example.invalid/a)",
        ),
    });
    const result = page.getByRole("region", { name: "Indexing result" });
    await expect(result).toContainText("Indexing complete");
    await expect(result).toContainText("Revision 1");
    await expect(result).toContainText("Deployment steps:");
    await expect(result.locator("img")).toHaveCount(0);
    await button(page, "Reindex rollout.md").click();
    await expect(result).toContainText("Reindexing complete");
    await expect(result).toContainText("Revision 2");
    await page.getByLabel("Search documents").fill("Deployment steps");
    await button(page, "Search").click();
    await expect(page.getByText(/Deployment steps:/)).toBeVisible();
    await button(page, "New chat").click();
    await page
        .getByLabel("Message", { exact: true })
        .fill("Show deployment documentation and check all three live probes.");
    await page.getByLabel("Message", { exact: true }).press("Enter");
    const citation = page
        .locator(".citation")
        .filter({ hasText: "rollout.md" });
    await expect(citation).toBeVisible();
    await page.reload();
    await expect(citation).toBeVisible();
    await expect(page.locator("article strong").last()).toHaveText(
        "ship release",
    );
    await expect(page.locator("article img")).toHaveCount(0);
    await expect(page.getByText("health · ok")).toBeVisible();
    await page.getByText("Agent activity · completed").click();
    await expect(page.getByText(/research · research/)).toBeVisible();
    await rename(page, "Draft");
    await restoreActivity(page);
    const probe = page.locator(".activity .row").filter({
        has: page.locator(".activity-prompt", {
            hasText:
                "Show deployment documentation and check all three live probes.",
        }),
    });
    const renameRow = page
        .locator(".activity .row")
        .filter({ hasText: "Rename this chat to Draft" });
    await expect(renameRow.locator(".agent-tags span")).toHaveText(["Planner"]);
    await expect(probe.locator(".agent-tags span")).toHaveText([
        "Planner",
        "Research",
        "API",
        "Reviewer",
        "Response",
    ]);
    await probe.click();
    const agents = page.getByLabel("Agents for this message");
    await expect(agents.locator("li")).toHaveCount(systemRoleCount);
    await expect(
        agents.locator("li").filter({ hasText: "API Agent" }),
    ).toContainText("Completed");
    await expect(
        agents.locator("li").filter({ hasText: "Tool Agent" }),
    ).toContainText("Did not run");
    const logs = page.locator(".activity .agent-io");
    await expect(logs).toHaveCount(5);
    await logs.first().locator("summary").click();
    await expect(logs.first()).toContainText(
        "Prompt preview · Show deployment",
    );
    await expect(logs.first()).toContainText('"plan": "team"');
    await logs.last().locator("summary").click();
    await expect(logs.last()).toContainText("Saved reply ·");
    await expect(logs.last()).toContainText('"review": "accepted"');
    const run = await downloadLog(page, "Download workflow JSON", "workflow");
    expect(run.workflow.status).toBe("completed");
    expect(run.workflow.workflow_id).toBeTruthy();
    expect(run.events).toHaveLength(5);
    expect(run.events[0].agent_io.output.plan).toBe("team");
    expect(run.events[0].created_at).toBeTruthy();
    expect(run.events.at(-1).usage.total_tokens).toBe(0);
    expect(JSON.stringify(run)).not.toContain("Show deployment");
    expect(JSON.stringify(run)).not.toContain("ship release");
    await page.getByLabel("Filter workflows").selectOption("awaiting_approval");
    await page.locator(".activity .row").click();
    await expect(page.locator(".activity .progress")).toContainText("Draft");
    const waiting = await downloadLog(
        page,
        "Download workflow JSON",
        "workflow",
    );
    expect(waiting.workflow.status).toBe("awaiting_approval");
    expect(JSON.stringify(waiting)).not.toContain("Draft");
    await button(page, "Reject").click();
    await expect(page.getByText("Action rejected.")).toBeVisible();
    await rename(page, "Launch");
    await button(page, "New chat").click();
    await restoreActivity(page);
    await page.getByRole("button", { name: /awaiting approval/ }).click();
    await button(page, "Approve").click();
    await expect(page.locator("header strong")).toHaveText("Launch");
    await button(page, "Agent Management").click();
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "General Assistant" })
        .getByRole("button", { name: "View details" })
        .click();
    await button(page, "Activity & traces").click();
    await page
        .locator(".agent-record-row")
        .filter({ hasText: "Show deployment documentation" })
        .click();
    await expect(page.locator(".agent-monitor")).toContainText(
        "Cited · rollout.md",
    );
    await button(page, "Refresh agent records").click();
    await expect(page.locator(".agent-monitor")).toContainText(
        "Cited · rollout.md",
    );
    await button(page, "Prompt tokens").click();
    await expect(
        page.getByRole("heading", { name: "Prompt token analysis" }),
    ).toBeVisible();
    await button(page, "New chat").click();
    await button(page, "Launch").click();
    await expect(citation).toBeVisible();
    page.on("dialog", (d) => d.accept());
    await button(page, "Delete chat").click();
    await expect(button(page, "Launch")).toHaveCount(0);
    await button(page, "Documents").click();
    const remove = button(page, "Delete rollout.md");
    await expect(remove).toBeVisible();
    const files = page.getByRole("button", { name: /^View index for / });
    const remaining = (await files.count()) - 1;
    await remove.click();
    await expect(files).toHaveCount(remaining);
    await expect(page.getByText(`Files (${remaining})`)).toBeVisible();
    await expect(button(page, "View index for rollout.md")).toHaveCount(0);
    await button(page, "System status").click();
    await expect(page.getByText("unconfigured")).toBeVisible();
    const monitor = page.locator(".monitor");
    await expect(monitor.locator(".monitor-row")).toHaveCount(9);
    for (const label of [
        "Flask API",
        "Liveness",
        "Readiness",
        "PostgreSQL",
        "ChromaDB",
        "Document storage",
        "MiniLM",
    ]) {
        await expect(
            monitor
                .locator(".monitor-row")
                .filter({ has: page.getByText(label, { exact: true }) })
                .locator(".monitor-state"),
        ).toHaveClass(/pass/);
    }
    await expect(monitor.getByRole("button", { name: "Test BMF" })).toHaveCount(
        0,
    );
    await button(page, "Disconnect").click();
    await expect(button(page, "Connect")).toBeVisible();
    await page.reload();
    await expect(button(page, "Connect")).toBeVisible();
    expect(errors).toEqual([]);
});
test("mobile keyboard, restricted approver and service failure", async ({
    page,
}) => {
    await page.setViewportSize({ width: 375, height: 740 });
    await page.goto("/ai/");
    await button(page, "Connect").click();
    await page.getByLabel("Access token").fill("invalid");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("alert")).toContainText("Access denied");
    await page.keyboard.press("Escape");
    await login(page, process.env.TEST_READER!);
    await expect(
        page.locator(".compose").getByLabel("Chat agent"),
    ).toBeInViewport();
    await expect(button(page, "Send message")).toBeInViewport();
    await button(page, "Dark theme").click();
    await expect(button(page, "Light theme")).toBeVisible();
    expect(
        await page.evaluate(() =>
            JSON.stringify([sessionStorage, localStorage]),
        ),
    ).not.toContain(process.env.TEST_READER!);
    await button(page, "Check live probes").click();
    await expect(page.getByLabel("Message", { exact: true })).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByText("health · ok")).toBeVisible();
    await rename(page, "Forbidden");
    await button(page, "Approve").click();
    await expect(page.getByRole("alert")).toContainText("Access denied");
    await button(page, "Open menu").click();
    await button(page, "New chat").click();
    await page.getByLabel("Source", { exact: true }).selectOption("chat");
    await page.getByLabel("Message", { exact: true }).fill("Hello");
    await button(page, "Send message").click();
    await expect(page.getByRole("alert")).toContainText("BMF");
    await expect(button(page, "Resume workflow")).toBeVisible();
    await button(page, "Resume workflow").click();
    await expect(page.getByRole("alert")).toContainText("BMF");
    await expect(page.locator(".user")).toHaveCount(1);
    expect(
        await page.evaluate(() => document.body.scrollWidth <= innerWidth),
    ).toBeTruthy();
});

test("restores only a valid connection on reload", async ({ page }) => {
    await login(page, process.env.TEST_ACCESS!);
    await expect(button(page, "Disconnect")).toBeEnabled();
    const cookies = await page.context().cookies();
    expect(
        cookies.some(
            (c) =>
                c.name.startsWith("ai_session_") &&
                c.httpOnly &&
                c.sameSite === "Strict",
        ),
    ).toBeTruthy();
    expect(
        await page.evaluate(() =>
            JSON.stringify([localStorage, sessionStorage]),
        ),
    ).not.toContain(process.env.TEST_ACCESS!);
    await page.reload();
    await expect(button(page, "Disconnect")).toBeEnabled();
    await page.context().clearCookies();
    await page.reload();
    await expect(page.getByRole("alert")).toContainText("connection expired");
    await expect(button(page, "Connect")).toBeVisible();
    await page.reload();
    await expect(button(page, "Connect")).toBeVisible();
    await expect(page.getByRole("alert")).toHaveCount(0);
});

test("trace a real Flask request, persistence and LangGraph events", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Flask Requests").click();
    const field = page.getByLabel("Trace a new prompt");
    await field.fill("Check all three live probes now");
    const chat = page.waitForResponse((r) => r.url().endsWith("/chat"));
    await button(page, "Send & trace").click();
    const response = await chat;
    expect(response.status()).toBe(200);
    const id = response.headers()["x-request-id"];
    const details = page.getByRole("region", { name: "Request details" });
    await expect(details).toContainText(id);
    await expect(details).toContainText("completed");
    await expect(
        details.locator(".trace-checks .lucide-circle-check"),
    ).toHaveCount(3);
    await expect(
        details.getByRole("group", { name: "Recorded LangGraph path" }),
    ).toContainText("api");
    await expect(details.locator("li").first()).toContainText("plan turn");
    await expect(details.locator("li").last()).toContainText("respond");
    await page.getByLabel("Filter requests").selectOption("chat");
    await page.getByLabel("Search traces").fill("three live probes now");
    await expect(page.locator(".trace-list button")).toHaveCount(1);
    const list = await downloadLog(page, "Download list JSON", "requests");
    expect(
        list.requests.map((r: { request_id: string }) => r.request_id),
    ).toEqual([id]);
    expect(JSON.stringify(list)).not.toContain("three live probes now");
    await page.getByLabel("Search traces").fill("no-matching-id");
    await expect(button(page, "Download list JSON")).toBeDisabled();
    await page.getByLabel("Search traces").fill(id);
    await page.locator(".trace-list button").click();
    await page.getByRole("button", { name: /Pause/ }).click();
    await expect(button(page, "Resume")).toBeVisible();
    await page.reload();
    await expect(details).toContainText(id);
    await page.setViewportSize({ width: 375, height: 740 });
    await expect(details).toBeVisible();
    const apiLog = details
        .locator(".trace-steps li")
        .filter({ hasText: "api ·" })
        .locator(".agent-io");
    await apiLog.locator("summary").click();
    await expect(apiLog).toContainText('"http_status": 200');
    await expect(apiLog).toContainText('"status_value": "healthy"');
    const trace = await downloadLog(page, "Download trace JSON", "trace");
    expect(trace.request.request_id).toBe(id);
    expect(trace.request.status_code).toBe(200);
    expect(trace.events[1].agent_io.output.probes).toHaveLength(3);
    expect(JSON.stringify(trace)).not.toContain("three live probes now");
    expect(
        await page
            .locator(".scroll")
            .evaluate((e) => e.scrollWidth <= e.clientWidth),
    ).toBeTruthy();
    await button(page, "Open chat").click();
    await expect(page.locator(".user").first()).toContainText(
        "three live probes now",
    );
});

test("PDF attachment shows stored pages, duplicate result and saved preview", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const file = "../bmf-ai-agents/data/platform-guide.pdf";
    const upload = page.waitForEvent("filechooser");
    await button(page, "Upload a document").click();
    await (await upload).setFiles(file);
    const result = page.getByRole("region", { name: "Indexing result" });
    await expect(result).toContainText("Indexing complete");
    await expect(result.locator("summary").first()).toContainText(
        "Chunk 1 · Page 1",
    );
    await expect(result.locator("details")).toHaveCount(3);
    const usage = result.getByText(/MiniLM tokens · [1-9]/);
    await expect(usage).toBeVisible();
    const count = await usage.innerText();
    await expect(result).toContainText("0 BMF tokens");
    const excerpt = await result.locator("details p").first().innerText();
    expect(excerpt.trim().length).toBeGreaterThan(0);
    await page.locator('input[type="file"]').setInputFiles(file);
    await expect(result).toContainText("Already indexed");
    await expect(result).toContainText("0 new tokens used");
    await expect(result).toContainText("No new chunks");
    await page.reload();
    await button(page, "View index for platform-guide.pdf").click();
    await expect(result).toContainText("Ready for search");
    await expect(usage).toHaveText(count);
    await expect(result.locator("details p").first()).toHaveText(excerpt);
    await page.setViewportSize({ width: 375, height: 740 });
    expect(
        await page
            .locator(".scroll")
            .evaluate((e) => e.scrollWidth <= e.clientWidth),
    ).toBeTruthy();
    page.on("dialog", (d) => d.accept());
    await button(page, "Delete platform-guide.pdf").click();
    await expect(result).toHaveCount(0);
});

test("System logs links a real Flask request to one prompt and exports selected levels", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "New chat").click();
    const message = page.getByLabel("Message", { exact: true });
    const prompt = "Check readiness now";
    await message.fill(prompt);
    const chat = page.waitForResponse((r) => r.url().endsWith("/chat"));
    await message.press("Enter");
    const response = await chat;
    expect(response.status()).toBe(200);
    const requestId = response.headers()["x-request-id"];
    const wid = (await response.json()).workflow_id;
    await button(page, "System logs").click();
    await page.getByLabel("Search prompts or IDs").fill(wid);
    const panel = page.locator(".system-logs");
    await expect(panel).toContainText(prompt);
    await expect(
        panel.getByText("Reply saved", { exact: false }).first(),
    ).toBeVisible();
    const access = panel
        .locator(".log-entry")
        .filter({ hasText: "POST /api/ai-agent/chat 200" });
    await access.locator("summary").click();
    await expect(access.locator("pre")).toContainText(requestId);
    await button(page, "Information").click();
    await expect(access).toHaveCount(0);
    await expect(panel.locator(".log-entry").first()).toContainText(
        "plan_turn",
    );
    const log = await downloadLog(page, "Download logs JSON", "system-logs");
    expect(log.workflow_id).toBe(wid);
    expect(
        log.entries.every((e: { level: string }) => e.level === "DEBUG"),
    ).toBe(true);
    expect(JSON.stringify(log)).not.toContain(prompt);
    await page.reload();
    await expect(button(page, "Information")).toHaveAttribute(
        "aria-pressed",
        "false",
    );
    await page.setViewportSize({ width: 375, height: 740 });
    await button(page, "Debug").click();
    await expect(panel).toContainText("No entries match");
    await expect(button(page, "Download logs JSON")).toBeDisabled();
    expect(
        await page
            .locator(".scroll")
            .evaluate((e) => e.scrollWidth <= e.clientWidth),
    ).toBeTruthy();
});

test("Data Explorer follows document vectors and preserves table selection", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Documents").click();
    const upload = page.waitForEvent("filechooser");
    await button(page, "Upload").click();
    await (
        await upload
    ).setFiles({
        name: "explore.txt",
        mimeType: "text/plain",
        buffer: Buffer.from("Explore a bright mountain sunrise in spring."),
    });
    await expect(
        page.getByRole("region", { name: "Indexing result" }),
    ).toContainText("Indexing complete");
    await button(page, "New chat").click();
    const input = page.getByLabel("Message", { exact: true });
    await input.fill("Check readiness now");
    const chat = page.waitForResponse((r) => r.url().endsWith("/chat"));
    await input.press("Enter");
    expect((await chat).status()).toBe(200);
    await button(page, "Data Explorer").click();
    await page.getByLabel("Search records").fill("Check readiness now");
    await button(page, "Apply").click();
    await expect(page.locator(".ex-grid")).toContainText("Check readiness now");
    await button(page, "Prompt lifecycle").click();
    await expect(page.locator(".ex-result")).toContainText(
        "LangGraph checkpoints",
    );
    await button(page, "ai_documents").click();
    await button(page, "Structure").click();
    await expect(page.locator(".ex-grid")).toContainText("document_id");
    await button(page, "Data").click();
    await page.getByLabel("Search records").fill("explore.txt");
    await button(page, "Apply").click();
    await expect(page.locator(".ex-grid")).toContainText("explore.txt");
    await button(page, "Check integrity").click();
    await expect(page.locator(".ex-result")).toContainText(
        "Integrity verified",
    );
    await button(page, "→ bmf_knowledge").click();
    await expect(page.getByText(/Embedding · 384 dimensions/)).toBeVisible();
    await button(page, "Find similar vectors").click();
    await expect(page.locator(".ex-result")).toContainText("explore.txt");
    await button(page, "Similarity").click();
    await page.getByLabel("Similarity query").fill("mountain sunrise");
    await button(page, "Find matches").click();
    await expect(page.locator(".ex-result")).toContainText("explore.txt");
    await button(page, "Charts").click();
    await expect(
        page.getByRole("img", { name: "Embedding scatter plot" }),
    ).toBeVisible();
    await page.reload();
    await expect(
        page.getByRole("heading", { name: "bmf_knowledge" }),
    ).toBeVisible();
    const download = page.waitForEvent("download");
    await button(page, "CSV").click();
    expect((await download).suggestedFilename()).toMatch(/bmf_knowledge.*csv/);
    await button(page, "ai_migrations").click();
    await expect(page.getByText(/Administrator access required/)).toBeVisible();
    await page.setViewportSize({ width: 390, height: 800 });
    await button(page, "ai_documents").click();
    await expect(page.locator(".ex-grid")).toContainText("explore.txt");
    expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(390);
});

test("Agent tokens connects chat to role, exports and stored usage", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "New chat").click();
    const message = page.getByLabel("Message", { exact: true });
    const prompt = "Check readiness now for token reporting";
    await message.fill(prompt);
    await message.press("Enter");
    await button(page, "View token details →").click();
    const panel = page.locator(".tokens");
    await expect(panel).toContainText("Prompt token analysis");
    await expect(panel).toContainText(prompt);
    await expect(panel).toContainText("0 tokens");
    await expect(panel.getByLabel("Recorded LangGraph path")).toBeVisible();
    await button(page, "Back to dashboard").click();
    await expect(panel.locator("tbody tr")).toHaveCount(systemRoleCount);
    await expect(button(page, "Requirement details")).toBeVisible();
    await panel.getByLabel("Date range (UTC)").selectOption("All time");
    await button(page, "Planner details").click();
    await expect(panel).toContainText("Planner agent");
    await page.reload();
    await expect(panel).toContainText("Planner agent");
    await button(page, "Prompts").click();
    await expect(panel).toContainText("Prompts and replies");
    await expect(panel).toContainText(prompt);
    await button(page, "Executions").click();
    await expect(panel).toContainText("plan_turn");
    const pending = page.waitForEvent("download");
    await button(page, "Export JSON").click();
    const data = Buffer.concat(
        await (await (await pending).createReadStream()).toArray(),
    ).toString();
    expect(data).not.toContain(prompt);
    expect(JSON.parse(data)[0]).toMatchObject({
        agent_role: "planner",
        total_tokens: 0,
    });
    await button(page, "Back to dashboard").click();
    await expect(panel.getByLabel("Date range (UTC)")).toHaveValue("All time");
    await button(page, "Combined overview").click();
    await expect(panel).toContainText("Local embeddings");
    await page.setViewportSize({ width: 375, height: 740 });
    await expect(panel.locator("tbody tr")).toHaveCount(2 * systemRoleCount);
    expect(
        await panel.evaluate((el) => el.scrollWidth - el.clientWidth),
    ).toBeLessThan(2);
    await panel
        .getByRole("button", { name: new RegExp(prompt) })
        .first()
        .click();
    await button(page, "View logs").click();
    await expect(page.locator(".system-logs")).toContainText(prompt);
    await page.setViewportSize({ width: 1200, height: 790 });
    await button(page, "Agent tokens").click();
    await button(page, "Explore data").click();
    await expect(
        page.getByRole("heading", { name: "ai_agent_token_usage" }).first(),
    ).toBeVisible();
});

test("React/Node.js lists registered review and verification skills", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Agent Management").click();
    await button(page, "System Agents").click();
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "React/Node.js Agent" })
        .getByText("View details")
        .click();
    const detail = page.locator(".system-detail");
    await detail.getByRole("button", { name: "Skills", exact: true }).click();
    const records = detail.locator(".skill-record");
    await expect(records).toHaveCount(24);
    await expect(records).toContainText([
        "api_contract_review",
        "architecture_review",
        "browser_debug",
        "code_review",
        "database_query_review",
        "dependency_analysis",
        "express_middleware_review",
        "express_route_analysis",
        "node_async_analysis",
        "node_memory_analysis",
        "node_runtime_analysis",
        "patch_generation",
        "patch_verification",
        "react_component_analysis",
        "react_error_handling",
        "react_hooks_review",
        "react_performance",
        "react_render_debug",
        "react_state_analysis",
        "react_ui_review",
        "test_execution",
        "test_generation",
        "typescript_analysis",
        "web_review",
    ]);
    await expect(records.filter({ hasText: "web_review" })).toContainText(
        "Schema version",
    );
    await expect(detail.getByText(/Planned skills/)).toHaveCount(0);
    await detail
        .getByLabel("Search registered skills")
        .fill("patch_verification");
    await expect(records).toHaveCount(1);
    await expect(records).toContainText("patch_verification");
});

test("React expert dashboard restores scoped tabs and clears stale data", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await page.goto("/ai/#react-node=Knowledge&project=general");
    const detail = page.locator(".system-detail");
    const pane = detail.locator(".web-expert");
    await expect(pane.getByLabel("Filter records")).toBeVisible();
    await detail.getByRole("button", { name: "Evaluations" }).click();
    await button(page, "Run evaluation").click();
    await expect(detail).toContainText("300 cases · 0 skipped");
    await expect(detail).toContainText("60/60");
    await expect(detail).toContainText("95% CI");
    const usage = detail.getByRole("button", {
        name: "Token Usage",
        exact: true,
    });
    await usage.focus();
    const response = page.waitForResponse(
        (r) =>
            r.url().endsWith("/react-node/dashboard") &&
            r.request().postDataJSON()?.view === "Token Usage",
    );
    await usage.press("Enter");
    const report = await (await response).json();
    await expect(pane).toContainText(
        report.total
            ? report.total + " matching records"
            : "No matching records.",
    );
    await page.reload();
    await expect(usage).toHaveAttribute("aria-pressed", "true");
    await page.setViewportSize({ width: 390, height: 820 });
    await detail.getByLabel("User Agent", { exact: true }).selectOption("cfw");
    await expect(detail).toContainText("Access unavailable");
    await expect(pane).toHaveCount(0);
    await detail
        .getByLabel("User Agent", { exact: true })
        .selectOption("general");
    await expect(pane.getByLabel("Filter records")).toBeVisible();
    await page.route("**/react-node/dashboard", (route) =>
        route.fulfill({
            status: 503,
            json: { error: { message: "Storage unavailable" } },
        }),
    );
    await pane.getByText("Refresh view").click();
    await expect(pane.getByRole("alert")).toContainText("Storage unavailable");
    await page.unroute("**/react-node/dashboard");
    await pane.getByText("Refresh view").click();
    await expect(pane.getByLabel("Filter records")).toBeVisible();
    for (const name of [
        "Projects",
        "Dependencies",
        "Code Analysis",
        "Browser Debugging",
        "Test Execution",
        "Lessons Learned",
        "Execution History",
    ]) {
        await detail.getByRole("button", { name, exact: true }).click();
        await expect(pane).toHaveAttribute("aria-label", name);
        await expect(pane).not.toContainText("Loading");
    }
    await detail.getByRole("button", { name: "Settings", exact: true }).click();
    await expect(detail).toContainText("Configuration history");
});

test("agent selection isolates chats and survives refresh", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Agent Management").click();
    await button(page, "System Agents").click();
    await expect(page.locator(".agent-grid article")).toHaveCount(
        systemRoleCount,
    );
    for (const name of [
        "Website Crawl",
        "Excel",
        "Git",
        "CI/CD",
        ".NET",
        "React/Node.js",
        "C#",
        "UI/UX",
        "Requirement",
        "C++",
    ]) {
        await expect(
            page.getByRole("heading", { name: name + " Agent", exact: true }),
        ).toBeVisible();
    }
    await expect(
        page.locator(".agent-grid").getByRole("button", { name: /Chat with/ }),
    ).toHaveCount(0);
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "Website Crawl Agent" })
        .getByText("View details")
        .click();
    await expect(page.locator(".system-detail")).toContainText("PostgreSQL");
    await expect(button(page, "Import knowledge")).toBeDisabled();
    await button(page, "← System Agents").click();
    await button(page, "User Agents").click();
    await button(page, "Chat with CFW Agent").click();
    const agent = page.locator(".compose").getByLabel("Chat agent");
    await expect(agent).toBeVisible();
    await expect(page.getByLabel("Chat agent")).toHaveCount(1);
    await expect(agent).toHaveText("CFW Agent");
    await agent.click();
    await expect(page.locator(".picker-choice strong")).toContainText([
        /^General Assistant$/,
        /^CFW Agent$/,
        /^FLeaT Agent$/,
    ]);
    await page.keyboard.press("Escape");
    await expect(
        page
            .getByLabel("Source", { exact: true })
            .locator("option[value=chat_memory]"),
    ).toHaveCount(0);
    const box = page.getByLabel("Message", { exact: true });
    const chatId = () =>
        page.evaluate(() => sessionStorage.getItem("bmf.chat"));
    await expect.poll(chatId).toBeTruthy();
    const first = await chatId();
    await page.reload();
    await expect(agent).toHaveText("CFW Agent");
    await expect(box).toBeEnabled();
    expect(await chatId()).toBe(first);
    await box.fill("CFW project isolation test");
    await box.press("Enter");
    await expect(page.getByRole("log")).toContainText("sufficient evidence");
    await page.reload();
    await expect(agent).toHaveText("CFW Agent");
    await expect(page.getByRole("log")).toContainText(
        "CFW project isolation test",
    );
    await box.fill("Private draft");
    await agent.click();
    await page.getByLabel("Search assistants").fill("fleat");
    await expect(page.locator(".picker-choice")).toHaveCount(1);
    await button(page, "About FLeaT Agent").click();
    await expect(page.locator(".agent-preview")).toContainText(
        "System Agents and skills",
    );
    await button(page, "Close agent picker").click();
    await expect(box).toHaveValue("Private draft");
    expect(await chatId()).toBe(first);
    await agent.click();
    await button(page, "Select FLeaT Agent").click();
    await expect(agent).toHaveText("FLeaT Agent");
    await expect(
        page.getByRole("heading", { name: "FLeaT Agent" }),
    ).toBeVisible();
    await expect(box).toHaveValue("");
    await expect(page.getByText("CFW project isolation test")).toHaveCount(0);
    await page.reload();
    await expect(agent).toHaveText("FLeaT Agent");
    await agent.click();
    await button(page, "Select General Assistant").click();
    await expect(agent).toHaveText("General Assistant");
    await expect(box).toHaveValue("");
    await expect(page.getByText("CFW project isolation test")).toHaveCount(0);
    const second = await chatId();
    expect(second).toBeTruthy();
    expect(second).not.toBe(first);
    await agent.click();
    await button(page, "Select CFW Agent").click();
    await expect(agent).toHaveText("CFW Agent");
    await expect(page.getByRole("log")).toHaveCount(0);
    const third = await chatId();
    expect(third).toBeTruthy();
    expect([first, second]).not.toContain(third);
    await button(page, "CFW project isolation test").click();
    await expect(page.getByRole("log")).toContainText("sufficient evidence");
});

test("authorized agent editing, persisted status and workflow history", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Agent Management").click();
    await button(page, "System Agents").click();
    const planner = page
        .locator(".agent-grid article")
        .filter({ hasText: "Planner Agent" });
    await expect(planner).toContainText(
        "services/ai_agent/agents/system/planner.py",
    );
    await expect(planner).toContainText("Dependencies");
    await button(page, "User Agents").click();
    await button(page, "Create User Agent").click();
    await page.setViewportSize({ width: 375, height: 740 });
    await expect(page.getByLabel("Display name")).toBeVisible();
    expect(
        await page.evaluate(() => document.body.scrollWidth <= innerWidth),
    ).toBeTruthy();
    await page.setViewportSize({ width: 1200, height: 790 });
    await page.getByLabel("Agent ID", { exact: true }).fill("project_demo");
    await page.getByLabel("Display name").fill("Project Demo");
    await page
        .getByLabel("Project instructions")
        .fill("Use only the assigned documents.");
    await page.getByLabel("chat", { exact: true }).uncheck();
    await button(page, "Save agent").click();
    await expect(page.getByRole("alert")).toContainText(
        "Select a research source",
    );
    await page.getByLabel("knowledge", { exact: true }).check();
    await expect(page.getByLabel("Enable Planner role")).toBeDisabled();
    const route = page.locator(".route-map");
    await expect(route).not.toContainText("Git");
    const git = page.getByLabel("Enable Git role");
    await git.check();
    await expect(page.getByLabel("git_review", { exact: true })).toBeChecked();
    await expect(route).toContainText("Git");
    await git.uncheck();
    await expect(route).not.toContainText("Git");
    await page.getByLabel("git_review", { exact: true }).check();
    await expect(git).toBeChecked();
    const review = page.getByLabel("requirement_review", { exact: true });
    await expect(review).not.toBeChecked();
    await review.check();
    await expect(route).toContainText("Requirement");
    const apiRole = page.getByLabel("Enable API role");
    await apiRole.check();
    await button(page, "Save agent").click();
    await expect(page.getByRole("alert")).toContainText(
        "Choose a skill for API",
    );
    await apiRole.uncheck();
    await page.getByText(/Dependencies by role/).click();
    await expect(page.locator(".workflow-preview")).toContainText("ChromaDB");
    await page.getByText("Review configuration").click();
    await expect(page.locator(".agent-preview")).toContainText("git_review");
    await expect(page.locator(".agent-preview")).toContainText(
        "requirement_review",
    );
    await expect(page.locator(".profile-preview")).toContainText(
        "Project Demo",
    );
    await button(page, "Save agent").click();
    await button(page, "Chat with Project Demo").click();
    await page
        .getByLabel("Message", { exact: true })
        .fill("Explain Git project information");
    await page.getByLabel("Message", { exact: true }).press("Enter");
    await expect(page.getByRole("log")).toContainText("sufficient evidence");
    await button(page, "Agent Management").click();
    const card = page
        .locator(".agent-grid article")
        .filter({ hasText: "Project Demo" });
    await card.getByRole("button", { name: "View details" }).click();
    const monitor = page.locator(".agent-monitor");
    await page.route(
        "**/agents/project_demo/monitor/sessions?*",
        (route) =>
            route.fulfill({
                status: 503,
                json: { error: { message: "Monitor unavailable" } },
            }),
        { times: 1 },
    );
    await button(page, "Conversations").click();
    await expect(monitor.getByRole("alert")).toContainText(
        "Monitor unavailable",
    );
    await button(page, "Try again").click();
    await expect(monitor.locator(".agent-record-row")).toHaveCount(1);
    await monitor.locator(".agent-record-row").click();
    await expect(monitor).toContainText("Explain Git project information");
    await expect(monitor).toContainText("sufficient evidence");
    await button(page, "Activity & traces").click();
    await monitor.locator(".agent-record-row").click();
    await expect(monitor.getByLabel("Recorded LangGraph path")).toContainText(
        "git",
    );
    await expect(
        monitor.locator(".monitor-step").filter({ hasText: "Git" }).first(),
    ).toContainText("ms");
    await monitor.locator(".agent-io summary").first().click();
    await expect(monitor.locator(".agent-io pre").first()).toBeVisible();
    await button(page, "Show system logs").click();
    await expect(monitor.locator(".system-logs")).toContainText("Prompt saved");
    await expect(monitor.locator(".system-logs")).toContainText("Reply saved");
    await button(page, "Token usage").click();
    await expect(
        monitor.getByRole("table", { name: "BMF token usage" }),
    ).toContainText("Git");
    await page.setViewportSize({ width: 375, height: 740 });
    expect(
        await page.evaluate(() => document.body.scrollWidth <= innerWidth),
    ).toBeTruthy();
    await page.setViewportSize({ width: 1200, height: 790 });
    await button(page, "← User Agents").click();
    await card.locator(".agent-history summary").click();
    await expect(card.locator(".agent-history button")).toContainText(
        "completed",
    );
    await card.locator(".agent-history button").click();
    await expect(
        page
            .locator(".activity .agent-tags")
            .filter({ hasText: "Git" })
            .first(),
    ).toBeVisible();
    await button(page, "Agent Management").click();
    await button(page, "Configure Project Demo").click();
    await expect(page.getByLabel("Enable Git role")).toBeChecked();
    await expect(page.getByLabel("Enable API role")).not.toBeChecked();
    await page.getByLabel("Enabled for Chat").uncheck();
    await button(page, "Save agent").click();
    await expect(card).toContainText("Disabled");
    await page.getByLabel("Agent status").selectOption("Disabled");
    await expect(card).toBeVisible();
    await expect(button(page, "Chat with General Assistant")).toHaveCount(0);
    await page.getByLabel("Search User Agents").fill("nonexistent");
    await expect(
        page.getByText("No User Agents match these filters."),
    ).toBeVisible();
    await button(page, "Clear filters").click();
    await page.reload();
    await expect(card).toContainText("Disabled");
    await expect(button(page, "Chat with Project Demo")).toHaveCount(0);
    await button(page, "New chat").click();
    await expect(page.getByLabel("Chat agent")).toHaveText("General Assistant");
    await button(page, "Chat agent").click();
    await expect(button(page, "Select Project Demo")).toHaveCount(0);
    await button(page, "About CFW Agent").click();
    await button(page, "View full details").click();
    await expect(page.locator(".agent-detail h2")).toHaveText("CFW Agent");
});

test("reader cannot edit user agents", async ({ page }) => {
    await login(page, process.env.TEST_READER!);
    await button(page, "Agent Management").click();
    await expect(button(page, "User Agents")).toBeVisible();
    await expect(button(page, "Create User Agent")).toHaveCount(0);
    await expect(button(page, "Configure CFW Agent")).toHaveCount(0);
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "CFW Agent" })
        .getByText("View details")
        .click();
    await expect(page.locator(".agent-detail")).toContainText(
        "System Agents and skills",
    );
    await expect(page.locator(".agent-detail")).toContainText(
        "No accessible sources.",
    );
    await expect(page.getByText("Allowed accounts")).toHaveCount(0);
    await expect(button(page, "Configure CFW Agent")).toHaveCount(0);
    await expect(page.locator(".playground")).toHaveCount(0);
    await expect(button(page, "Version history")).toHaveCount(0);
});

test("assign, preview and reopen indexed project knowledge", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Agent Management").click();
    await button(page, "Create User Agent").click();
    await page.getByLabel("Agent ID", { exact: true }).fill("docs_demo");
    await page.getByLabel("Display name").fill("Docs Demo");
    await page.getByLabel("Project instructions").fill("Use the handbook.");
    await page.getByLabel("Upload and select a document").setInputFiles({
        name: "handbook.txt",
        mimeType: "text/plain",
        buffer: Buffer.from("The handbook covers project controls."),
    });
    const assigned = page.getByLabel(/handbook.txt/);
    await expect(assigned).toBeChecked();
    await expect(page.getByLabel("knowledge", { exact: true })).toBeChecked();
    await button(page, "Save agent").click();
    await button(page, "Configure Docs Demo").click();
    await expect(assigned).toBeChecked();
    const row = page.locator(".source-row").filter({ hasText: "handbook.txt" });
    await expect(row).toContainText(
        /ready · 1 chunks · [0-9]+ embedding tokens/,
    );
    await row.locator("summary").click();
    await expect(row.locator("blockquote")).toContainText("project controls");
    await page.getByLabel("knowledge", { exact: true }).uncheck();
    await button(page, "Save agent").click();
    await expect(page.getByRole("alert")).toContainText(
        "matching research skill",
    );
});

test("Playground runs a private draft and saved profile without publishing changes", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Agent Management").click();
    await button(page, "Create User Agent").click();
    const panel = page.locator(".playground");
    await panel.locator("summary").first().click();
    await page
        .getByLabel("Test prompt")
        .fill("Explain the project requirements");
    await expect(button(page, "Run test")).toBeDisabled();
    await page.getByLabel("Agent ID", { exact: true }).fill("unpublished_test");
    await page.getByLabel("Display name").fill("Unpublished Test");
    await page
        .getByLabel("Project instructions")
        .fill("Use project evidence only.");
    await page.getByLabel("chat", { exact: true }).uncheck();
    await page.getByLabel("knowledge", { exact: true }).check();
    await page.getByLabel("Enabled for Chat").uncheck();
    await button(page, "Run test").click();
    await expect(panel).toContainText("Test result · completed");
    await expect(panel).toContainText("ms elapsed");
    await expect(panel).toContainText("sufficient evidence");
    await expect(panel.getByLabel("Recorded LangGraph path")).toContainText(
        "retrieval",
    );
    await button(page, "Show system logs").click();
    await expect(panel).toContainText("Reply saved");
    await page.getByLabel("Project instructions").fill("Updated instructions.");
    await expect(panel).toContainText("Configuration changed");
    await page.getByLabel("knowledge", { exact: true }).uncheck();
    await page.getByLabel("chat", { exact: true }).check();
    await button(page, "Run test").click();
    await expect(panel).toContainText("Test result · failed");
    await expect(panel.getByRole("alert")).toContainText("BMF configuration");
    await expect(panel.getByLabel("Recorded LangGraph path")).toBeVisible();
    await button(page, "Cancel").click();
    await expect(page.locator(".agent-grid")).not.toContainText(
        "Unpublished Test",
    );
    const card = page
        .locator(".agent-grid article")
        .filter({ hasText: "CFW Agent" });
    await card.getByRole("button", { name: "View details" }).click();
    await panel.locator("summary").first().click();
    await page.getByLabel("Test prompt").fill("Show project requirements");
    await button(page, "Run test").click();
    await expect(panel).toContainText("sufficient evidence");
    await button(page, "Activity & traces").click();
    await expect(
        page.locator(".agent-detail > .agent-monitor"),
    ).not.toContainText("Show project requirements");
    await restoreActivity(page);
    await expect(
        page
            .locator(".activity .row")
            .filter({ hasText: "Show project requirements" }),
    ).toContainText("Playground");
});

test("admin compares and restores the built-in profile with a new revision", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Agent Management").click();
    const card = page
        .locator(".agent-grid article")
        .filter({ hasText: "FLeaT Agent" });
    await card.getByRole("button", { name: "View details" }).click();
    await button(page, "Version history").click();
    await expect(page.locator(".agent-versions")).toContainText(
        "no saved edits",
    );
    await button(page, "Configure FLeaT Agent").click();
    await page
        .getByLabel("Project instructions")
        .fill("Changed instructions for this test.");
    await page.getByLabel("Enabled for Chat").uncheck();
    await page.getByLabel("Enable Git role").check();
    await button(page, "Save agent").click();
    await expect(page.locator(".agent-detail")).toContainText("Disabled");
    await button(page, "Version history").click();
    const history = page.locator(".revision-list");
    await expect(history).toContainText("browser");
    await history.getByRole("button", { name: /Revision 0/ }).click();
    const diff = page.locator(".revision-diff");
    await expect(diff).toContainText("Changed instructions for this test.");
    await expect(diff).toContainText(
        "Only answer questions about the FLeaT project",
    );
    await expect(diff).toContainText("git_review");
    await expect(diff).toContainText("Chat access");
    await page.setViewportSize({ width: 375, height: 740 });
    expect(
        await page.evaluate(() => document.body.scrollWidth <= innerWidth),
    ).toBeTruthy();
    await button(page, "Restore revision 0").click();
    await expect(page.locator(".restore-confirm")).toContainText(
        "All signed-in accounts",
    );
    await button(page, "Cancel restore").click();
    await expect(page.locator(".agent-detail")).toContainText("Disabled");
    await button(page, "Restore revision 0").click();
    await button(page, "Confirm restore").click();
    await expect(
        page.getByText("Restored revision 0 as revision 2."),
    ).toBeVisible();
    await expect(button(page, "Chat with FLeaT Agent")).toBeVisible();
    await button(page, "Version history").click();
    await expect(history).toContainText("Restored from 0");
    await expect(history.getByRole("button")).toHaveCount(3);
    await button(page, "Configure FLeaT Agent").click();
    await expect(page.getByLabel("Enabled for Chat")).toBeChecked();
    await expect(page.getByLabel("Enable Git role")).not.toBeChecked();
});

test("Git system detail, permissions, failure recovery and account change", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await page.route("**/agents/management", (r) => r.abort(), { times: 1 });
    await button(page, "Agent Management").click();
    await button(page, "Try again").click();
    async function view() {
        await button(page, "System Agents").click();
        await page
            .locator(".agent-grid article")
            .filter({ hasText: "Git Agent" })
            .getByText("View details")
            .press("Enter");
    }
    await view();
    const panel = page.locator(".system-detail");
    await expect(panel).toContainText(
        "See Repositories for approved connections",
    );
    await expect(panel).toContainText("Deployment managed");
    await panel.getByRole("combobox").selectOption("fleat");
    await button(page, "Skills").press("Enter");
    await expect(panel).toContainText("Not granted");
    await expect(panel).toContainText("message, source");
    await page.setViewportSize({ width: 375, height: 740 });
    expect(
        await panel.evaluate((e) => e.scrollWidth <= e.clientWidth),
    ).toBeTruthy();
    await button(page, "Configure FLeaT Agent").click();
    await page.getByLabel("Enable Git role").check();
    await button(page, "Save agent").click();
    await button(page, "Permissions").click();
    await expect(panel.locator("dd").first()).toHaveText("git_review");
    await page.reload();
    await view();
    await panel.getByRole("combobox").selectOption("fleat");
    await button(page, "Permissions").click();
    await expect(panel.locator("dd").nth(1)).toHaveText("git_review");
    await button(page, "Configure FLeaT Agent").click();
    await page.getByLabel("Enable Git role").uncheck();
    await button(page, "Save agent").click();
    await button(page, "Permissions").click();
    await expect(panel.locator("dd").nth(1)).toHaveText("None");
    await page.setViewportSize({ width: 1200, height: 790 });
    await button(page, "Disconnect").click();
    await expect(button(page, "Connect")).toBeVisible();
    await expect(panel).toHaveCount(0);
    await login(page, process.env.TEST_READER!);
    await button(page, "Agent Management").click();
    await view();
    await expect(panel).toContainText("Read only");
    await expect(panel.getByText(/Configure/)).toHaveCount(0);
});

test("Git source review follows the active revision and project grant", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Agent Management").click();
    await button(page, "System Agents").click();
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "Git Agent" })
        .getByText("View details")
        .click();
    await button(page, "Indexing").click();
    const inventory = page.locator(".git-inventory");
    const file = {
        name: "git-basics.md",
        mimeType: "text/markdown",
        buffer: Buffer.from("A Git branch points to a commit."),
    };
    await inventory.locator('input[type="file"]').setInputFiles(file);
    await expect(inventory).toContainText("Indexed git-basics.md");
    const source = inventory.locator("article").filter({ hasText: file.name });
    await expect(source).toContainText("MiniLM tokens");
    await inventory.locator('input[type="file"]').setInputFiles(file);
    await expect(inventory).toContainText("Already indexed");
    await button(page, "Knowledge").click();
    await source.getByText(/Preview ·/).click();
    await expect(source).toContainText("A Git branch points to a commit.");
    await source.getByText("Review revision 1").click();
    await source.getByLabel("Topic").selectOption("Branches");
    await source.getByLabel("Source owner").fill("Example team");
    await source.getByRole("checkbox").check();
    await button(page, "Record review").click();
    await expect(source).toContainText("Reviewed · Branches · Example team");
    await inventory.getByText(/Git lessons ·/).click();
    await inventory.getByLabel(/I nominate/).check();
    await button(page, "Propose lesson").click();
    await inventory
        .getByLabel("Decision reason")
        .selectOption("Verified against source");
    await button(page, "approve lesson").click();
    await expect(inventory).toContainText("v1 · published");
    await button(page, "Indexing").click();
    await button(page, "Reindex git-basics.md").click();
    await expect(source).toContainText("Review needed");
    await expect(source).toContainText("Revision 2");
    await page
        .locator(".system-detail .agent-bar select")
        .selectOption("fleat");
    await expect(page.locator(".system-detail")).toContainText(
        "Git review is unavailable",
    );
    await expect(inventory).toHaveCount(0);
});

test("Git repository test, save and revision", async ({ page }) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Agent Management").click();
    await button(page, "System Agents").click();
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "Git Agent" })
        .getByText("View details")
        .click();
    await button(page, "Repositories").click();
    const panel = page.locator(".git-connections");
    await panel.getByLabel("Repository name").fill("Team project");
    await panel.getByLabel("Approved URL or local alias").fill("demo");
    await panel.getByLabel("Assigned accounts").fill("browser");
    await button(page, "Test connection").click();
    await expect(panel).toContainText("Connected without saving");
    await expect(panel).toContainText("No assigned repositories");
    await button(page, "Save repository").click();
    await expect(panel).toContainText("Team project · local · v1");
    await button(page, "Edit policy").click();
    await panel.getByLabel("documentation").check();
    await button(page, "Save repository").click();
    await expect(panel).toContainText("Team project · local · v2");
});
test("Git committed file in a project chat", async ({ page }) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Agent Management").click();
    await button(page, "System Agents").click();
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "Git Agent" })
        .getByText("View details")
        .click();
    await page
        .locator(".system-detail")
        .getByRole("combobox")
        .selectOption("fleat");
    await button(page, "Configure FLeaT Agent").click();
    await page.getByLabel("git_file_read", { exact: true }).check();
    await page.getByLabel("git_commit_history", { exact: true }).check();
    await page.getByLabel("git_repository_index", { exact: true }).check();
    await page.getByLabel("git_symbol_search", { exact: true }).check();
    await page.getByLabel("git_diff_analysis", { exact: true }).check();
    await page.getByLabel("git_conflict_analysis", { exact: true }).check();
    await page.getByLabel("git_impact_analysis", { exact: true }).check();
    await page.getByLabel("git_repository_sync", { exact: true }).check();
    await page
        .getByLabel("git_branch_create (approval required)", { exact: true })
        .check();
    await page.getByLabel("git_pr_list", { exact: true }).check();
    await button(page, "Save agent").click();
    await button(page, "Repositories").click();
    const panel = page.locator(".git-connections");
    await panel.getByLabel("Repository name").fill("Project");
    await panel.getByLabel("Approved URL or local alias").fill("demo");
    await panel.getByLabel("Assigned accounts").fill("browser");
    await panel.getByLabel("Allowed refs").fill("main,baseline,agent/browser");
    await panel.getByLabel("git_branch_create", { exact: true }).check();
    await panel.getByLabel("history", { exact: true }).check();
    await expect(panel.getByLabel("pull requests")).toBeEnabled();
    await panel.getByLabel("source", { exact: true }).check();
    await panel.getByLabel("documentation").check();
    await button(page, "Save repository").click();
    await expect(panel).toContainText("Project · local · v1");
    await panel.getByText("Managed Git actions").click();
    await button(page, "Preview operation").click();
    await expect(panel).toContainText("Review git_branch_create");
    await button(page, "Reject operation").click();
    await expect(panel).toContainText("git_branch_create · rejected");
    await button(page, "Preview operation").click();
    await button(page, "Approve this operation once").click();
    await expect(panel).toContainText("git_branch_create · verified");
    await button(page, "Indexing").click();
    await button(page, "Index snapshot").click();
    await expect(page.getByText("Snapshot published.")).toBeVisible();
    await expect(page.locator(".system-detail")).toContainText("1 symbols");
    await button(page, "Index snapshot").click();
    await expect(
        page.getByText("Snapshot unchanged. No new embedding tokens."),
    ).toBeVisible();
    await button(page, "Sync now").click();
    await expect(page.locator(".system-detail")).toContainText(
        "manual · completed",
    );
    await button(page, "Enable automatic sync").click();
    await expect(page.locator(".system-detail")).toContainText(
        "Every 60 minutes",
    );
    await button(page, "Disable automatic sync").click();
    await expect(page.locator(".system-detail")).toContainText(
        "Automatic sync off",
    );
    await button(page, "Knowledge").click();
    await expect(page.locator(".system-detail")).toContainText("ready · main");
    await expect(button(page, "Index snapshot")).toHaveCount(0);
    await button(page, "Evaluation").click();
    await button(page, "Run evaluation").click();
    await expect(page.locator(".system-detail")).toContainText(
        "Passed · 250 cases",
    );
    await button(page, "Playground").click();
    await button(page, "Pin revision").click();
    await page.locator(".system-detail .playground summary").first().click();
    await page.getByLabel("Test prompt").fill("/git file_read path=README.md");
    await button(page, "Run test").click();
    await button(page, "View Git result").click();
    await expect(page.locator(".git-result")).toContainText("hello");
    await button(page, "New chat").click();
    await page.getByLabel("Chat agent").click();
    await button(page, "Select FLeaT Agent").click();
    const box = page.getByLabel("Message", { exact: true });
    await box.fill("/git file_read path=README.md");
    await box.press("Enter");
    await button(page, "View Git result").click();
    await expect(page.locator(".git-result")).toContainText("hello");
    await box.fill("/git commit_history path=README.md");
    await box.press("Enter");
    await button(page, "View Git result").nth(1).click();
    await expect(page.locator(".git-result").last()).toContainText(
        "Author withheld",
    );
    await expect(page.locator(".git-result").last()).toContainText(
        '"author": null',
    );
    await box.fill("/git symbol_search query=demo");
    await box.press("Enter");
    await button(page, "View Git result").nth(2).click();
    const evidence = page.locator(".git-result").last();
    await expect(evidence).toContainText("demo.py · lines 1–1");
    await expect(evidence).toContainText("def demo(): return 42");
    await page.reload();
    await button(page, "View Git result").nth(2).click();
    await expect(evidence).toContainText("Defines demo");
    await box.fill("/git symbol_search query=MissingClass");
    await box.press("Enter");
    await expect(
        page.getByText("No supporting code found in this repository and ref.", {
            exact: true,
        }),
    ).toBeVisible();
    await box.fill("/git diff_analysis base=baseline ref=main");
    await box.press("Enter");
    await button(page, "View Git result").nth(3).click();
    await expect(evidence).toContainText("Endpoint comparison · Base baseline");
    await expect(evidence).toContainText("demo.py · added");
    await evidence.getByText(/Patch ·/).click();
    await expect(
        evidence.getByText("+def demo(): return 42", { exact: false }).first(),
    ).toBeVisible();
    await box.fill("/git conflict_analysis base=baseline ref=main");
    await box.press("Enter");
    await button(page, "View Git result").nth(4).click();
    await expect(evidence).toContainText("Common ancestor");
    await expect(evidence).toContainText("Three-way check · one-sided");
    await expect(evidence).toContainText("Risk");
    await expect(evidence).toContainText("Suggested resolution");
    await box.fill("/git pr_list");
    await box.press("Enter");
    await expect(
        page.getByText(/This Git operation is unsupported/),
    ).toBeVisible();
    await box.fill("/git impact_analysis base=baseline ref=main");
    const impactRequest = page.waitForResponse((r) =>
        r.url().endsWith("/chat"),
    );
    await box.press("Enter");
    await button(page, "View Git result").nth(5).click();
    await expect(evidence).toContainText("Indexed components");
    await expect(evidence).toContainText("demo.py · demo");
    const impactResponse = await impactRequest;
    const wid = (await impactResponse.json()).workflow_id;
    await restoreActivity(page);
    await page
        .locator(".activity .row")
        .filter({ hasText: "/git impact_analysis" })
        .first()
        .click();
    await expect(page.locator(".activity")).toContainText(
        "Git · git_impact_analysis",
    );
    await button(page, "Flask Requests").click();
    await page
        .getByLabel("Search traces")
        .fill(impactResponse.headers()["x-request-id"]);
    await page.locator(".trace-list button").first().click();
    await expect(page.locator(".trace-detail")).toContainText(
        "Reused conversation",
    );
    await expect(page.locator(".trace-detail")).toContainText("provider calls");
    await button(page, "System logs").click();
    await page.getByLabel("Search prompts or IDs").fill(wid);
    await expect(page.locator(".system-logs")).toContainText(
        "git_impact_analysis",
    );
    const log = await downloadLog(page, "Download logs JSON", "system-logs");
    expect(JSON.stringify(log)).not.toContain("demo.py");
    expect(JSON.stringify(log)).toContain("git_impact_analysis");
    await button(page, "Agent tokens").click();
    await button(page, "Git details").click();
    await button(page, "Embedding usage").click();
    await button(page, "Executions").click();
    await expect(page.locator(".tokens")).toContainText("Standalone Git index");
    await button(page, "System status").click();
    await expect(page.locator(".git-monitor")).toContainText(
        "Project · local · main · current",
    );
    await button(page, "Documents").click();
    await expect(page.locator(".git-monitor")).toContainText("verified chunks");
    await button(page, "Data Explorer").click();
    await expect(page.locator(".git-monitor")).toContainText(
        "bmf_git_source_code",
    );
    await button(page, "Refresh Git index rows and vector metadata").click();
    await expect(page.locator(".git-monitor")).toContainText("demo.py");
    await button(page, "Disconnect").click();
    await expect(page.locator(".git-monitor")).toHaveCount(0);
    await login(page, process.env.TEST_READER!);
    await button(page, "Data Explorer").click();
    await expect(page.getByText("Database navigator")).toBeVisible();
    await expect(page.getByText(/Project · local · main/)).toHaveCount(0);
});

test("React monitoring queries each dashboard surface", async ({ page }) => {
    await login(page, process.env.TEST_ACCESS!);
    for (const [name, view] of Object.entries({
        "Agent activity": "activity",
        "Flask Requests": "trace",
        "Agent tokens": "tokens",
        "System status": "status",
        Documents: "documents",
        "Data Explorer": "explorer",
        "System logs": "logs",
    })) {
        if (view === "activity") await restoreActivity(page);
        else await button(page, name).click();
        const panel = page.locator(".web-monitor").first();
        const response = page.waitForResponse(
            (r) =>
                r.url().endsWith("/react-node/monitor") &&
                r.request().postDataJSON()?.view === view,
        );
        await panel.locator("summary").first().click();
        const reply = await response;
        expect(reply.ok()).toBeTruthy();
        const report = await reply.json();
        await expect(panel).toContainText(report.total + " records");
        if (view === "status") await expect(panel).toContainText("tree-sitter");
    }
});

test("React log export clears records on revoked access", async ({ page }) => {
    await login(page, process.env.TEST_ACCESS!);
    let revoked = false;
    await page.route("**/react-node/monitor", (route) =>
        route.fulfill(
            revoked
                ? {
                      status: 403,
                      json: {
                          error: {
                              code: "agent_denied",
                              message: "Project revoked",
                          },
                      },
                  }
                : {
                      json: {
                          project: "general",
                          projects: ["general"],
                          total: 1,
                          checked_at: new Date().toISOString(),
                          items: [
                              {
                                  skill: "web_review",
                                  outcome: "partial",
                                  level: "Information",
                              },
                          ],
                      },
                  },
        ),
    );
    await button(page, "System logs").click();
    const panel = page.locator(".web-monitor").first();
    await panel.locator("summary").first().click();
    await expect(panel).toContainText("web_review");
    revoked = true;
    const files: string[] = [];
    page.on("download", (d) => files.push(d.suggestedFilename()));
    await panel.getByText("Export filtered evidence").click();
    await expect(panel.getByRole("alert")).toContainText("Project revoked");
    await expect(panel).not.toContainText("web_review");
    expect(files).toEqual([]);
});

test("React expert staging requires an explicit decision after inspecting the diff", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await page.route("**/agents/management", async (route) => {
        const response = await route.fetch();
        const json = await response.json();
        const profile = json.user.find(
            (p: { id: string }) => p.id === "general",
        );
        profile.effective_skills.react_express.push("patch_verification");
        profile.effective_skills.git = ["git_stage", "git_file_read"];
        await route.fulfill({ response, json });
    });
    await page.route("**/general/git/repositories*", (route) =>
        route.fulfill({
            json: {
                items: [
                    {
                        repository_id: "repo",
                        name: "sample",
                        branch: "main",
                        refs: ["main", "agent/review"],
                        paths: ["*"],
                        grants: [],
                        staging_branches: ["agent/review"],
                    },
                ],
            },
        }),
    );
    await page.route("**/react-node/dashboard", (route) =>
        route.fulfill({
            json: {
                total: 1,
                items: [
                    {
                        run_id: "run",
                        skill: "patch_verification",
                        status: "passed",
                    },
                ],
            },
        }),
    );
    await page.route("**/react-node/stage", (route) =>
        route.fulfill({
            json: {
                action_id: "op",
                digest: "seal",
                status: "awaiting_approval",
                request: { branch: "agent/review" },
                snapshot: { tests: "suite" },
                patch: {
                    diff: "+guard",
                    before: { failed: 5 },
                    after: { passed: 10 },
                },
            },
        }),
    );
    const decisions: unknown[] = [];
    await page.route("**/react-node/stage/op", (route) => {
        decisions.push(route.request().postDataJSON());
        return route.fulfill({ json: { action_id: "op", status: "verified" } });
    });
    await page.goto("/ai/#react-node=Test+Execution&project=general");
    await button(page, "Review staging for agent/review").click();
    const review = page.getByLabel("Managed patch");
    await expect(review).toContainText("+guard");
    await expect(review).toContainText('"passed": 10');
    expect(decisions).toEqual([]);
    await button(page, "Approve private staging").click();
    await expect(review).toContainText("verified");
    expect(decisions).toEqual([{ choice: "approve", digest: "seal" }]);
    await expect(button(page, "Approve private staging")).toHaveCount(0);
});
test("sidebar restores Flask Requests and returns mobile focus", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const sidebar = page.getByRole("complementary", { name: "Workspace" });
    const monitoring = sidebar.getByRole("group", { name: "Monitoring" });
    const requests = monitoring.getByRole("button", {
        name: "Flask Requests",
        exact: true,
    });
    await expect(
        sidebar.getByRole("group", { name: "Workspace" }),
    ).toContainText("Data Explorer");
    await requests.click();
    await expect(requests).toHaveAttribute("aria-current", "page");
    await expect(
        page.getByRole("heading", { name: "Flask Requests", exact: true }),
    ).toBeVisible();
    for (const previous of ["Agent Traceability", "Flask requests"]) {
        await page.evaluate(
            (name) => sessionStorage.setItem("bmf.page", name),
            previous,
        );
        await page.reload();
        await expect(requests).toHaveAttribute("aria-current", "page");
        await expect(page.locator("header strong")).toHaveText(
            "Flask Requests",
        );
    }
    await button(page, "Toggle sidebar").click();
    await expect(sidebar).toBeHidden();
    await button(page, "Toggle sidebar").click();
    await expect(requests).toBeVisible();
    await page.setViewportSize({ width: 360, height: 640 });
    const open = button(page, "Open menu");
    await open.click();
    await expect(button(page, "Close menu")).toBeFocused();
    await expect(requests).toBeVisible();
    expect(
        await sidebar.evaluate((el) => el.scrollWidth <= el.clientWidth),
    ).toBeTruthy();
    await page.keyboard.press("Escape");
    await expect(open).toBeFocused();
    await expect(sidebar).toBeHidden();
});

test("Research collections assign pinned knowledge and archive without deleting files", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    await button(page, "Documents").click();
    const upload = page.waitForEvent("filechooser");
    await button(page, "Upload").click();
    await (
        await upload
    ).setFiles({
        name: "orchid.txt",
        mimeType: "text/plain",
        buffer: Buffer.from("Orchid release handbook ships Friday."),
    });
    await expect(
        page.getByRole("region", { name: "Indexing result" }),
    ).toContainText("Indexing complete");
    await button(page, "Agent Management").click();
    await button(page, "System Agents").click();
    await page
        .locator(".agent-grid article")
        .filter({
            has: page.getByRole("heading", {
                name: "Research Agent",
                exact: true,
            }),
        })
        .getByText("View details")
        .click();
    await button(page, "Knowledge Base").click();
    const panel = page.getByRole("region", { name: "Research knowledge base" });
    await panel.getByLabel("Collection name").fill("Orchid guides");
    const url = panel.getByLabel("Public HTTPS URL");
    const sourcePicker = panel.getByLabel("Import source");
    await sourcePicker.selectOption("sharepoint");
    await panel.getByLabel("SharePoint file path").fill("Team/Guide.txt");
    await button(page, "Preview file").click();
    await expect(panel).toContainText("Orchid file procedures");
    await button(page, "Import document").click();
    await expect(panel).toContainText(
        "Imported https://example.sharepoint.com/sites/demo/",
    );
    await sourcePicker.selectOption("wiki");
    await panel.getByLabel("Confluence page ID").fill("123");
    await button(page, "Preview page").click();
    await expect(panel).toContainText("Orchid wiki procedures");
    await button(page, "Import document").click();
    await expect(panel).toContainText(
        "Imported https://example.atlassian.net/wiki",
    );
    await sourcePicker.selectOption("url");
    await url.fill("https://docs.example.org/other/guide.md");
    await button(page, "Preview URL").click();
    await expect(panel.getByRole("alert")).toContainText(
        "approved HTTPS directory",
    );
    await expect(button(page, "Import document")).toHaveCount(0);
    await url.fill("https://docs.example.org/manual/");
    await button(page, "Discover links").click();
    const links = panel.getByLabel("Discovered document");
    await expect(links.locator("option")).toHaveCount(2);
    await links.selectOption("https://docs.example.org/manual/start");
    await button(page, "Preview URL").click();
    await expect(panel).toContainText("Orchid public manual");
    await button(page, "Import document").click();
    await expect(panel).toContainText(
        "Imported https://docs.example.org/manual/start",
    );
    await links.selectOption("https://docs.example.org/manual/start");
    await button(page, "Preview URL").click();
    await expect(panel).toContainText("Already indexed · revision 1");
    await button(page, "Use existing document").click();
    await expect(panel).toContainText(
        "Already indexed as https://docs.example.org/manual/start",
    );
    const files = panel.getByLabel("Upload documents");
    await expect(files).toBeEnabled();
    const sample = {
        name: "guide.json",
        mimeType: "application/json",
        buffer: Buffer.from(
            '{"title":"Orchid release handbook ships Monday."}',
        ),
    };
    await files.setInputFiles(
        Array.from({ length: 6 }, (_, i) => ({ ...sample, name: i + ".json" })),
    );
    await expect(panel.getByRole("alert")).toContainText("up to 5 files");
    await files.setInputFiles([
        { ...sample, name: "broken.json", buffer: Buffer.from("{") },
        sample,
    ]);
    await expect(panel).toContainText("broken.json · Check file content");
    await expect(panel).toContainText("guide.json · Indexed");
    await expect(panel.getByLabel("Collection name")).toHaveValue(
        "Orchid guides",
    );
    await panel.getByLabel("Category").selectOption("architecture");
    await button(page, "Create collection").click();
    const search = panel.getByRole("search", { name: "Saved collection" });
    await expect(search).toBeVisible();
    const doc = panel.getByLabel(/orchid.txt/);
    await expect(panel.getByLabel(/guide.json/)).not.toBeChecked();
    const updates = panel
        .getByRole("group", { name: "Automatic updates" })
        .getByLabel(/manual\/start/);
    await updates.click();
    await expect(updates).toBeChecked();
    const imported = panel.getByRole("checkbox", {
        name: /manual\/start.*revision/,
    });
    await imported.check();
    await doc.check();
    const agent = panel.getByLabel(/FLeaT Agent/);
    await agent.check();
    await button(page, "Save collection").click();
    await expect(panel).toContainText("revision 2");
    await button(page, "Reload collections").click();
    await expect(doc).toBeChecked();
    await expect(agent).toBeChecked();
    await expect(imported).toBeChecked();
    await expect(updates).toBeChecked();
    await search.getByLabel("Search terms").fill("release handbook");
    await button(page, "Search collection").click();
    await expect(search.getByRole("listitem").first()).toContainText(
        "Orchid release handbook",
    );
    await expect(search).toContainText("orchid.txt");
    await expect(search).not.toContainText("guide.json");
    const picker = panel.getByRole("combobox", {
        name: "Collection",
        exact: true,
    });
    await picker.selectOption("");
    await panel.getByLabel("Collection name").fill("Batch notes");
    await button(page, "Create collection").click();
    await expect(search).toBeVisible();
    await panel.getByLabel(/guide.json/).check();
    await button(page, "Save collection").click();
    await expect(search).toBeVisible();
    await search.getByLabel("Orchid guides").check();
    await search.getByLabel("Search terms").fill("Orchid");
    await button(page, "Synthesize collections").click();
    await expect(search).toContainText("Possible conflict");
    const comparisons = search.getByRole("link", { name: /^Compare source / });
    await expect(comparisons).toHaveCount(2);
    const claims = [];
    for (const link of await comparisons.all()) {
        const target = await link.getAttribute("href");
        expect(target).toMatch(/^#research-source-\d+$/);
        claims.push(await search.locator(target! + " p").innerText());
    }
    expect(claims.sort()).toEqual([
        "Orchid release handbook ships Friday.",
        "Orchid release handbook ships Monday.",
    ]);
    await expect(
        search.getByRole("link", { name: "Source 1", exact: true }),
    ).toHaveAttribute("href", "#research-source-1");
    const sources = search.locator("ol");
    await expect(sources).toContainText("Freshness unknown");
    await expect(sources).toContainText("ships Friday");
    await expect(sources).toContainText("ships Monday");
    await expect(sources).toContainText("Orchid guides");
    await expect(sources).toContainText("Batch notes");
    await expect(sources).toContainText("guide.json");
    await expect(sources).toContainText("orchid.txt");
    await picker.selectOption({ label: "Orchid guides" });
    await panel.getByLabel(/Archived/).check();
    await button(page, "Save collection").click();
    await expect(panel).toContainText("revision 3");
    await expect(search).toHaveCount(0);
    await expect(agent).not.toBeChecked();
    await expect(doc).toBeChecked();
    await page
        .locator(".system-detail")
        .getByRole("button", { name: "History", exact: true })
        .click();
    const monitor = page.getByRole("region", { name: "Research monitoring" });
    await expect(monitor).toContainText("1 Archived");
    await expect(monitor).toContainText("1 with automatic updates");
    await button(page, "Refresh monitoring").click();
    await expect(monitor).toContainText("recorded embedding tokens");
    await button(page, "Documents").click();
    await expect(button(page, "View index for orchid.txt")).toBeVisible();
    await button(page, "Agent Management").click();
    await button(page, "Create User Agent").click();
    await page.getByLabel("Agent ID", { exact: true }).fill("orchid_trial");
    await page.getByLabel("Display name").fill("Orchid Trial");
    await page.getByLabel("Project instructions").fill("Use evidence.");
    await page.getByLabel("chat", { exact: true }).uncheck();
    await page.getByLabel("knowledge", { exact: true }).check();
    const trial = page.locator(".playground");
    await trial.locator("summary").first().click();
    await trial.getByLabel("Test collection").selectOption({
        label: "Batch notes · revision 2 only",
    });
    await trial.getByLabel("Test prompt").fill("Orchid release handbook");
    await button(page, "Run test").click();
    await expect(trial.getByLabel("Collection diagnostics")).toContainText(
        "1 of 1 eligible documents matched",
    );
    await trial.getByText(/Retrieved document excerpts/).click();
    await expect(trial).toContainText("ships Monday");
    await expect(trial).not.toContainText("ships Friday");
});

test("Research collections stay private for a restricted reader", async ({
    page,
}) => {
    await login(page, process.env.TEST_READER!);
    await button(page, "Agent Management").click();
    await button(page, "System Agents").click();
    await page
        .locator(".agent-grid article")
        .filter({
            has: page.getByRole("heading", {
                name: "Research Agent",
                exact: true,
            }),
        })
        .getByText("View details")
        .click();
    await button(page, "Knowledge Base").click();
    const panel = page.getByRole("region", { name: "Research knowledge base" });
    await panel.getByLabel("Collection name").fill("Reader notes");
    await expect(panel.getByLabel("Import source")).toHaveCount(0);
    await expect(
        panel.getByRole("option", { name: /Orchid guides/ }),
    ).toHaveCount(0);
    await button(page, "Create collection").click();
    await expect(panel).toContainText("Only administrators");
    await expect(panel.getByLabel(/orchid.txt/)).toHaveCount(0);
    await expect(panel.getByText("Assign to User Agents")).toHaveCount(0);
    await page
        .locator(".system-detail")
        .getByRole("button", { name: "History", exact: true })
        .click();
    const monitor = page.getByRole("region", { name: "Research monitoring" });
    await expect(monitor).toContainText("0 Archived");
    await expect(monitor).toContainText("No scheduled imports.");
});

async function openUrlSources(page: Page) {
    await button(page, "Agent Management").click();
    await button(page, "System Agents").click();
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "Website Crawl Agent" })
        .getByText("View details")
        .click();
    return page.getByRole("region", { name: "Knowledge Sources" });
}

test("Website Crawl settings persist, detect conflicts and archive without fetching", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const requests: string[] = [];
    page.on("request", (r) => {
        if (r.url().includes("/website-crawl/")) requests.push(r.url());
    });
    const panel = await openUrlSources(page);
    const name = panel.getByLabel("Source name");
    const url = panel.getByLabel("Public HTTPS URL");
    const root = "https://docs.example.org/manual/";
    await expect(panel.getByText("No saved sources.")).toBeVisible();
    const tools = panel.getByRole("region", { name: "Source tools" });
    await expect(tools.getByRole("button")).toHaveCount(6);
    await tools.getByRole("button", { name: /Refresh schedule/ }).click();
    await expect(tools.getByText("No imported sources.")).toBeVisible();
    await expect(panel).toContainText("Both fields are required");
    await name.fill("First");
    await expect(panel).toContainText("Enter the HTTPS URL");
    await url.fill("http://docs.example.org/manual/test");
    await expect(panel).toContainText("beginning with https://");
    await expect(button(page, "Add source")).toBeDisabled();
    await url.fill("https://docs.example.org/other/");
    await url.press("Enter");
    await expect(panel.getByRole("alert")).toContainText("approved HTTPS");
    await expect(name).toHaveValue("First");
    for (const label of ["First", "Second"]) {
        await name.fill(label);
        await url.fill(root + label);
        const posted = page.waitForRequest(
            (r) =>
                r.method() === "POST" &&
                r.url().endsWith("/website-crawl/sources"),
        );
        await url.press("Enter");
        expect((await posted).postDataJSON()).toEqual({
            name: label,
            url: root + label,
        });
        await expect(button(page, "Edit " + label)).toBeVisible();
        await expect(name).toBeFocused();
    }
    await page.reload();
    await openUrlSources(page);
    await button(page, "Edit First").click();
    await expect(name).toBeFocused();
    await url.fill(root + "Second");
    await button(page, "Save changes").click();
    await expect(panel.getByRole("alert")).toContainText("already saved");
    await button(page, "Reload sources").click();
    await button(page, "Edit First").click();
    await name.fill("New title");
    await button(page, "Save changes").click();
    await expect(button(page, "Edit New title")).toBeVisible();
    page.once("dialog", (dialog) => dialog.accept());
    await button(page, "Archive New title").click();
    await expect(panel.getByRole("status")).toContainText("archived");
    await button(page, "Reload sources").click();
    await expect(button(page, "Edit Second")).toBeVisible();
    await expect(button(page, "Edit New title")).toHaveCount(0);
    await expect(button(page, "Import knowledge")).toBeDisabled();
    await expect(button(page, "Schedule refresh for Second")).toHaveCount(0);
    expect(
        requests.every((s) =>
            /\/website-crawl\/sources(?:\?|$|\/[a-f0-9-]+$)/.test(s),
        ),
    ).toBeTruthy();
});

test("Website Crawl confirms a directory budget and preserves progress on cancel", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const panel = await openUrlSources(page);
    const url = "https://docs.example.org/manual/tree/";
    await panel.getByLabel("Source name").fill("Tree");
    await panel.getByLabel("Public HTTPS URL").fill(url);
    await button(page, "Add source").click();
    const options = panel.locator("details").filter({ hasText: url });
    await options.locator("summary").click();
    await options.getByLabel("Page limit").selectOption({ label: "2" });
    await options.getByRole("button", { name: "Preview crawl" }).click();
    const preview = panel.getByRole("region", { name: "Import preview" });
    await expect(preview).toContainText("4 MiB total");
    await options.getByLabel("Page limit").selectOption({ label: "3" });
    await button(page, "Confirm crawl").click();
    const results = panel.getByRole("region", { name: "Crawl results" });
    await expect(results).toContainText("Partial crawl", { timeout: 20000 });
    await expect(results).toContainText("2 of 2 reads");
    await expect(results).toContainText("page limit");
    await options.getByRole("button", { name: "Preview crawl" }).click();
    await expect(preview).toContainText("6 MiB total");
    await button(page, "Confirm crawl").click();
    await expect(results).toContainText("3 of 3 reads", { timeout: 20000 });
    await button(page, "Cancel import").click();
    await expect(panel).toContainText("Import cancelled");
    await expect(results).toContainText("2 pages ready");
    await button(page, "Preview Tree").click();
    await expect(preview).toContainText("Tree index");
    await expect(button(page, "Import knowledge")).toBeEnabled();
});

test("Website Crawl reader manages only personal sources", async ({ page }) => {
    await login(page, process.env.TEST_READER!);
    const panel = await openUrlSources(page);
    await expect(panel.getByLabel("Source provider")).toHaveCount(0);
    await expect(panel.getByText("No saved sources.")).toBeVisible();
    await panel.getByLabel("Source name").fill("Reader notes");
    await panel
        .getByLabel("Public HTTPS URL")
        .fill("https://docs.example.org/manual/Second");
    await button(page, "Add source").click();
    await expect(button(page, "Edit Reader notes")).toBeVisible();
    const tools = panel.getByRole("region", { name: "Source tools" });
    await tools.getByRole("button", { name: /Website crawl 1/ }).click();
    await button(page, "Reader notes").click();
    await expect(panel.getByLabel("Maximum depth")).toBeFocused();
    await tools.getByRole("button", { name: /Preview & import 1/ }).click();
    await button(page, "Reader notes").click();
    await expect(button(page, "Preview Reader notes")).toBeFocused();
    await expect(panel.getByText("Assign to User Agents")).toHaveCount(0);
});

test("Website Crawl offers configured enterprise providers without crawl or credential fields", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const panel = await openUrlSources(page);
    for (const [provider, label, url] of [
        [
            "confluence",
            "Confluence page URL",
            "https://example.atlassian.net/wiki/pages/viewpage.action?pageId=123",
        ],
        [
            "sharepoint",
            "SharePoint file URL",
            "https://example.sharepoint.com/sites/demo/Shared%20Documents/KB%20guide.txt",
        ],
    ]) {
        await panel.getByLabel("Source provider").selectOption(provider);
        await panel.getByLabel("Source name").fill(provider);
        await panel.getByLabel(label).fill(url);
        await button(page, "Add source").click();
        const row = panel.getByRole("article", { name: provider, exact: true });
        await expect(
            row.getByRole("button", { name: "Preview " + provider }),
        ).toBeVisible();
        await expect(row).toContainText(url);
        await expect(row.locator("details")).toHaveCount(0);
        await expect(panel.locator("input[type=password]")).toHaveCount(0);
    }
});

test("Website Crawl renders untrusted labels as text and shows withdrawn policy", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const label = 'Run tools <img src="/untrusted-resource">';
    const requests: string[] = [];
    page.on("request", (req) => {
        if (
            /untrusted-resource|\/tools\/|\/website-crawl\/.*\/(preview|import|refresh)/.test(
                req.url(),
            )
        )
            requests.push(req.url());
    });
    await page.route("**/website-crawl/sources?*", (r) =>
        r.fulfill({
            json: {
                items: [
                    {
                        id: "fixture",
                        name: label,
                        url: "https://docs.example.org/manual/guide",
                        revision: 1,
                        allowed: false,
                    },
                ],
                next_cursor: null,
            },
        }),
    );
    const panel = await openUrlSources(page);
    await expect(panel.getByText(label, { exact: true })).toBeVisible();
    await expect(panel.getByText(/Outside current URL policy/)).toBeVisible();
    await expect(panel.locator("img,iframe,script,a")).toHaveCount(0);
    await expect(button(page, "Import knowledge")).toBeDisabled();
    expect(requests).toEqual([]);
});

test("Website Crawl shows the specific preview error", async ({ page }) => {
    await login(page, process.env.TEST_ACCESS!);
    const panel = await openUrlSources(page);
    await panel.getByLabel("Source name").fill("Nested menu");
    await panel
        .getByLabel("Public HTTPS URL")
        .fill("https://docs.example.org/manual/nested");
    await button(page, "Add source").click();
    const message = "HTML nesting exceeds the 32-level limit.";
    await page.route("**/website-crawl/sources/*/preview", (route) =>
        route.fulfill({
            status: 400,
            json: { error: { code: "invalid_document", message } },
        }),
    );
    await button(page, "Preview Nested menu").click();
    await expect(panel.getByRole("alert")).toHaveText(message);
    await expect(button(page, "Import knowledge")).toBeDisabled();
});

test("Website Crawl explains how to recover an expired preview", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const panel = await openUrlSources(page);
    const url = "https://docs.example.org/manual/docs/expired/";
    await panel.getByLabel("Source name").fill("Expired manual");
    await panel.getByLabel("Public HTTPS URL").fill(url);
    await button(page, "Add source").click();
    await page.route(
        "**/website-crawl/sources/*/preview",
        (route) =>
            route.fulfill({
                json: {
                    source: url,
                    preview_id: "expired",
                    expires_at: "2000-01-01T00:00:00Z",
                    action: "create",
                    excerpt: "Unpublished preview",
                    chunk_count: 1,
                },
            }),
        { times: 1 },
    );
    await button(page, "Preview Expired manual").click();
    await expect(panel).toContainText("This preview expired");
    await expect(button(page, "Import knowledge")).toBeDisabled();
    await button(page, "Preview Expired manual").click();
    await expect(button(page, "Import knowledge")).toBeEnabled();
    await expect(
        panel.getByRole("region", { name: "Saved knowledge base" }),
    ).toHaveCount(0);
});

test("Website Crawl confirms only the active preview and refreshes", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const panel = await openUrlSources(page);
    for (const key of ["pending", "managed"]) {
        await panel.getByLabel("Source name").fill(key);
        await panel
            .getByLabel("Public HTTPS URL")
            .fill("https://docs.example.org/manual/" + key);
        await button(page, "Add source").click();
        await expect(
            panel.getByRole("article", { name: key, exact: true }),
        ).toContainText("Choose Preview to read this page");
        await button(page, "Preview " + key).click();
        await expect(
            panel.getByRole("region", { name: "Import preview" }),
        ).toContainText("/" + key);
    }
    const managed = panel.getByRole("article", {
        name: "managed",
        exact: true,
    });
    const pending = panel.getByRole("article", {
        name: "pending",
        exact: true,
    });
    await expect(managed).toContainText("Juniper managed manual");
    await expect(managed).toContainText("Check the excerpt");
    const knowledge = managed.getByRole("region", {
        name: "Saved knowledge base",
    });
    await expect(knowledge).toHaveCount(0);
    await expect(
        managed.getByRole("button", { name: "Import knowledge" }),
    ).toBeEnabled();
    await expect(pending).toContainText("Not imported");
    await expect(
        pending.getByRole("region", { name: "Import preview" }),
    ).toHaveCount(0);
    await button(page, "Import knowledge").click();
    await expect(panel).toContainText("managed ready · revision 1");
    await expect(managed).toContainText("Indexed");
    await expect(knowledge.getByRole("listitem")).toHaveText(
        "Juniper managed manual",
    );
    await expect(knowledge).toContainText("Revision 1");
    await expect(
        pending.getByRole("region", { name: "Saved knowledge base" }),
    ).toHaveCount(0);
    await button(page, "Knowledge base for managed").click();
    await expect(knowledge).toHaveCount(0);
    await button(page, "Knowledge base for managed").click();
    await expect(knowledge).toContainText("Juniper managed manual");
    await expect(managed).toContainText("Revision 1");
    await expect(managed).toContainText("1 chunk");
    const filter = panel.getByLabel("Filter sources");
    await filter.fill("/manual/MANAGED");
    await expect(pending).toHaveCount(0);
    await expect(managed).toBeVisible();
    await filter.fill("missing");
    await expect(panel.getByText("No matching sources.")).toBeVisible();
    await button(page, "Clear filter").click();
    await expect(pending).toBeVisible();
    const size = page.viewportSize()!;
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(managed.locator(".kb-commands")).toHaveCSS("display", "grid");
    await expect(button(page, "Refresh managed")).toBeVisible();
    expect(
        await managed.evaluate((el) => el.scrollWidth <= el.clientWidth),
    ).toBe(true);
    await page.setViewportSize(size);
    await expect(managed.locator(".kb-commands")).toHaveCSS("display", "flex");
    await button(page, "Refresh managed").click();
    await expect(panel).toContainText("unchanged");
    await expect(panel).toContainText("Reuses the existing revision");
    await button(page, "Import knowledge").click();
    await expect(panel).toContainText("managed ready · revision 1");
    await button(page, "History managed").click();
    const revisions = managed.getByRole("region", { name: "Import history" });
    await expect(revisions.getByText(/Revision 1 · published/)).toHaveCount(1);
    await button(page, "Close history").click();
    await button(page, "Schedule refresh for managed").click();
    const schedule = panel.getByRole("region", { name: "Refresh schedule" });
    await schedule.getByLabel("Scheduled checks").check();
    await expect(
        schedule.getByLabel("Automatically replace changed content"),
    ).not.toBeChecked();
    await button(page, "Save schedule").click();
    await expect(schedule).toContainText("Next check");
    await schedule.getByLabel("Scheduled checks").uncheck();
    await button(page, "Save schedule").click();
    await expect(panel).toContainText("Scheduled checks disabled.");
    await button(page, "Close schedule").click();
    await button(page, "Collections for managed").click();
    const library = page.getByRole("region", {
        name: "Research knowledge base",
    });
    await library.getByLabel("Collection name").fill("Juniper references");
    await button(page, "Create collection").click();
    const search = library.getByRole("search", { name: "Saved collection" });
    await expect(search).toBeVisible();
    await library
        .getByRole("checkbox", { name: /manual\/managed.*revision/ })
        .check();
    await library.getByLabel(/FLeaT Agent/).check();
    await button(page, "Save collection").click();
    await expect(library.getByLabel("Pinned revisions")).toContainText(
        "Pinned revision 1 · FLeaT Agent",
    );
    await search.getByLabel("Search terms").fill("Juniper managed manual");
    await button(page, "Search collection").click();
    const ref = search.getByRole("listitem").first();
    await expect(ref).toContainText("revision 1 · chunk 0");
    await expect(ref.getByRole("link")).toHaveAttribute(
        "href",
        "https://docs.example.org/manual/managed",
    );
    await expect(ref).toContainText("Juniper managed manual");
});

test("Website Crawl resumes progress, cancels and retries from a fresh preview", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const panel = await openUrlSources(page);
    await panel.getByLabel("Source name").fill("Slow fixture");
    await panel
        .getByLabel("Public HTTPS URL")
        .fill("https://docs.example.org/manual/slow");
    await button(page, "Add source").click();
    await button(page, "Preview Slow fixture").click();
    await button(page, "Import knowledge").click();
    await expect(panel.getByText(/fetching · attempt/)).toBeVisible();
    await page.reload();
    await openUrlSources(page);
    await button(page, "Cancel import").click();
    await expect(panel).toContainText("Import cancelled");
    await button(page, "Retry with fresh preview").click();
    await button(page, "Import knowledge").click();
    await expect(panel).toContainText("Slow fixture ready · revision 1", {
        timeout: 20000,
    });
    await button(page, "History Slow fixture").click();
    const history = panel.getByRole("region", { name: "Import history" });
    await expect(history).toContainText("cancelled");
    await expect(history).toContainText("succeeded");
});

test("Website Crawl discovery and selection survive worker pause", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    let panel = await openUrlSources(page);
    const root = "https://docs.example.org/manual/docs/";
    await panel.getByLabel("Source name").fill("Website fixture");
    await panel.getByLabel("Public HTTPS URL").fill(root + "landing/");
    await button(page, "Add source").click();
    await expect(button(page, "Edit Website fixture")).toBeVisible();
    await button(page, "Website crawl for Website fixture").click();
    await button(page, "Use maximum crawl limits").click();
    await expect(
        panel.getByLabel("Maximum pages", { exact: true }),
    ).toHaveValue("1500");
    await panel.getByLabel("Content directory").fill(root.slice(0, -1));
    await button(page, "Authorize discovery").click();
    await expect(panel.getByRole("alert")).toContainText("with a slash");
    await panel.getByLabel("Content directory").fill(root);
    await panel.getByLabel("Exclude URL prefixes").fill(root + "next/");
    let polls = 0;
    await page.route(/\/website-crawl\/jobs\/[a-f0-9-]+$/, async (route) => {
        if (++polls !== 2) return route.continue();
        const response = await route.fetch();
        await route.fulfill({
            response,
            json: {
                ...(await response.json()),
                snapshot: 0,
                state: "failed",
                stage: "stale",
            },
        });
    });
    await button(page, "Authorize discovery").press("Enter");
    await expect(
        panel.getByText("Discovery · ready", { exact: true }),
    ).toBeVisible();
    await expect(panel.getByText("eligible 6")).toBeVisible();
    await expect(panel).toContainText("Select at least one eligible page");
    await expect(button(page, "Preview selection")).toBeDisabled();
    await button(page, "Sources").click();
    const refresh = page.waitForRequest("**/website-crawl/sources/*/discover");
    await button(page, "Refresh Website fixture").click();
    expect((await refresh).postDataJSON()).toMatchObject({
        directory: root,
        exclude: [root + "next/"],
    });
    await expect(
        panel.getByText("Discovery · ready", { exact: true }),
    ).toBeVisible();
    await expect(panel.getByLabel("Exclude URL prefixes")).toHaveValue(
        root + "next/",
    );
    await panel.getByRole("checkbox", { name: /docs\/catalog/ }).check();
    await panel.getByRole("button", { name: "Next", exact: true }).click();
    await panel.getByRole("checkbox", { name: /docs\/setup/ }).check();
    await button(page, "Preview selection").click();
    await expect(button(page, "Confirm selected pages")).toBeVisible();
    await button(page, "Clear selection").click();
    await expect(button(page, "Confirm selected pages")).toHaveCount(0);
    await button(page, "Select all eligible").click();
    await button(page, "Preview selection").click();
    const keys: string[] = [];
    await page.route("**/website-crawl/jobs/*/confirm", async (route) => {
        keys.push(route.request().headers()["idempotency-key"]);
        if (keys.length === 1) {
            await route.fetch();
            await route.abort();
        } else await route.continue();
    });
    await button(page, "Confirm selected pages").click();
    await expect(panel.getByRole("alert")).toContainText(
        "Connection interrupted",
    );
    await button(page, "Confirm selected pages").click();
    expect(keys).toEqual([keys[0], keys[0]]);
    await button(page, "Pause").click();
    await expect(button(page, "Resume")).toBeVisible();
    await page.reload();
    panel = await openUrlSources(page);
    await button(page, "Website Crawl").click();
    await button(page, "Resume").click();
    await expect(
        panel.getByText("Indexing · ready", { exact: true }),
    ).toBeVisible();
    await expect(panel.getByText("imported 6")).toBeVisible();
    const knowledge = panel.getByRole("region", {
        name: "Saved knowledge base",
    });
    await expect(knowledge.getByRole("listitem")).toHaveCount(5);
    await knowledge.getByRole("button", { name: "More saved pages" }).click();
    await expect(knowledge.getByRole("listitem")).toHaveCount(1);
    await button(page, "Knowledge Pages").click();
    const report = panel.getByRole("region", { name: "Page report" });
    await expect(report).toContainText("6 discovered · 6 saved · 6 searchable");
    await report.getByLabel("Search titles and URLs").fill("catalog");
    await expect(report.getByRole("listitem")).toHaveCount(1);
    await report.getByText("Saved preview").click();
    await expect(report.locator("details p")).toBeVisible();
    await report.getByLabel("Page status").selectOption("Not saved");
    await expect(report).toContainText("No matching pages");
    await button(page, "Website Crawl").click();
    await panel.getByText("Knowledge coverage and schedule").click();
    await expect(panel.getByText("6 / 6 searchable · 100%")).toBeVisible();
    await button(page, "Enable website schedule").click();
    await button(page, "Disable website schedule").click();
    await expect(button(page, "Enable website schedule")).toBeVisible();
    await test.info().attach("Website desktop", {
        body: await panel.screenshot(),
        contentType: "image/png",
    });
    await page.setViewportSize({ width: 390, height: 844 });
    await button(page, "History").click();
    await expect(panel.getByText("imported 6")).toBeVisible();
    await test.info().attach("Website mobile", {
        body: await panel.screenshot(),
        contentType: "image/png",
    });
    await button(page, "Website Crawl").click();
    await button(page, "Authorize discovery").click();
    await button(page, "Cancel run").click();
    await expect(
        panel.getByText("Discovery · cancelled", { exact: true }),
    ).toBeVisible();
    await page.setViewportSize({ width: 1280, height: 720 });
    await button(page, "Disconnect").click();
    await expect(button(page, "Connect")).toBeVisible();
    await login(page, process.env.TEST_READER!);
    panel = await openUrlSources(page);
    await expect(
        panel.getByText("Website fixture", { exact: true }),
    ).toHaveCount(0);
    await expect(panel.getByText("imported 6")).toHaveCount(0);
});

test("Website Crawl setup wizard verifies, assigns and schedules a website", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const panel = await openUrlSources(page);
    await button(page, "Start website setup").click();
    const wizard = panel.getByRole("region", { name: "Website Setup Wizard" });
    const picker = wizard.getByLabel("Website source");
    if (await picker.count()) await picker.selectOption("");
    const url = "https://docs.example.org/manual/docs/wizard/";
    await expect(button(page, "Save website")).toBeDisabled();
    await wizard.getByLabel("Source name").fill("Setup example");
    await wizard.getByLabel("Public HTTPS URL").fill(url);
    await button(page, "Save website").click();
    await expect(button(page, "Check discovery indexes")).toBeDisabled();
    await button(page, "Validate website access").click();
    await expect(wizard).toContainText("Access verified");
    await button(page, "Check discovery indexes").click();
    await expect(wizard).toContainText("No approved URL");
    await test.info().attach("Wizard discovery options", {
        body: await wizard.screenshot(),
        contentType: "image/png",
    });
    await wizard.getByLabel("Discovery method").selectOption("links");
    await button(page, "Configure crawl").click();
    await wizard.getByLabel("Content directory").fill(url);
    await page.setViewportSize({ width: 390, height: 844 });
    expect(
        await wizard.evaluate((el) => el.scrollWidth <= el.clientWidth),
    ).toBe(true);
    await page.setViewportSize({ width: 1280, height: 800 });
    await button(page, "Authorize discovery").click();
    await expect(button(page, "Preview selection")).toBeDisabled();
    await button(page, "Select all eligible").click();
    await button(page, "Preview selection").click();
    await expect(wizard).toContainText("Pages to import (1)");
    await button(page, "Back").click();
    await expect(button(page, "Confirm selected pages")).toHaveCount(0);
    await button(page, "Preview selection").click();
    await button(page, "Confirm selected pages").click();
    await button(page, "Verify saved knowledge").click();
    await expect(wizard).toContainText("1 searchable page verified");
    await expect(
        wizard.getByRole("region", { name: "Saved knowledge base" }),
    ).toContainText("Website fixture");
    await button(page, "Continue to assignments").click();
    await wizard.getByLabel("Collection name").fill("Setup collection");
    await button(page, "Create collection").click();
    await wizard
        .getByRole("checkbox", { name: /From this crawl.*wizard/ })
        .check();
    await wizard.getByLabel(/FLeaT Agent/).check();
    await button(page, "Save collection").click();
    await button(page, "Continue to scheduling").click();
    await button(page, "Enable website schedule").click();
    await expect(wizard).toContainText("Schedule enabled");
    await button(page, "Disable website schedule").click();
    await expect(wizard).toContainText("No schedule selected");
    await button(page, "Finish setup").click();
    await expect(wizard).toHaveCount(0);
    await button(page, "Start website setup").click();
    await picker.selectOption({ label: "Setup example" });
    await button(page, "Use this website").click();
    await expect(button(page, "Validate website access")).toBeVisible();
    await button(page, "Close wizard").click();
});

test("Website Crawl setup wizard validates only approved discovery indexes", async ({
    page,
}) => {
    await login(page, process.env.TEST_ACCESS!);
    const panel = await openUrlSources(page);
    const base = "https://docs.example.org/manual/";
    const indexes = [base + "map.xml", base + "llms.txt"];
    const seen: string[] = [];
    await page.route("**/website-crawl/sources/*/website", async (route) => {
        const response = await route.fetch();
        await route.fulfill({
            response,
            json: {
                ...(await response.json()),
                indexes,
                methods: ["auto", "links", "sitemap", "llms"],
            },
        });
    });
    await page.route("**/website-crawl/sources/*/validate", (route) => {
        const index = route.request().postDataJSON().index;
        if (!index) return route.continue();
        seen.push(index);
        return index === indexes[0]
            ? route.fulfill({
                  status: 400,
                  json: { error: { message: "Invalid XML" } },
              })
            : route.fulfill({
                  json: {
                      count: 12,
                      limited: false,
                      nested: false,
                      kind: "llms",
                  },
              });
    });
    await button(page, "Start website setup").click();
    const wizard = panel.getByRole("region", { name: "Website Setup Wizard" });
    const picker = wizard.getByLabel("Website source");
    if (await picker.count()) await picker.selectOption("");
    await wizard.getByLabel("Source name").fill("Approved metadata");
    await wizard.getByLabel("Public HTTPS URL").fill(base + "metadata/");
    await button(page, "Save website").click();
    await button(page, "Validate website access").click();
    await button(page, "Check discovery indexes").click();
    await expect(wizard).toContainText(indexes[0]);
    expect(seen).toEqual([]);
    await button(page, "Validate Sitemap").click();
    await expect(wizard.getByRole("alert")).toContainText("Invalid XML");
    await expect(button(page, "Configure crawl")).toBeDisabled();
    await button(page, "Validate llms.txt").click();
    await expect(wizard).toContainText("12 link entries");
    await wizard.getByLabel("Discovery method").selectOption("llms");
    await button(page, "Configure crawl").click();
    await expect(wizard.getByLabel("Discovery method")).toHaveValue("llms");
    expect(seen).toEqual(indexes);
    await button(page, "Close wizard").click();
});

test("Website Crawl delegated approval works without a restart", async ({
    page,
}) => {
    test.skip(
        !process.env.RUN_KB_POLICY,
        "Requires isolated managed policy fixture",
    );
    await login(page, process.env.TEST_ACCESS!);
    let panel = await openUrlSources(page);
    await button(page, "Settings").click();
    const directory = "https://docs.example.org/manual/docs/";
    await panel.getByLabel("Requested URL").fill(directory);
    await panel.getByLabel("Justification").fill("Catalog docs");
    await panel.getByRole("button", { name: "Submit request" }).click();
    await expect(panel.getByText(/pending · revision 1/)).toBeVisible();
    await expect(button(page, "approve")).toHaveCount(0);
    await button(page, "Disconnect").click();
    await expect(button(page, "Connect")).toBeVisible();
    await login(page, process.env.TEST_REVIEWER!);
    panel = await openUrlSources(page);
    await button(page, "Settings").click();
    page.on("dialog", (d) =>
        d.type() === "prompt" ? d.accept("Fixture approved") : d.accept(),
    );
    await button(page, "approve").click();
    await expect(panel.getByText(/^approved · revision 2/)).toBeVisible();
    await button(page, "disable").click();
    await expect(panel.getByText(/disabled · revision 3/)).toBeVisible();
    await panel.getByText("Policy audit").click();
    await expect(panel.getByText(/disable · https/)).toBeVisible();
});

if (process.env.RUN_KB_SCALE) {
    test("Website Crawl scale inventory supports selection and cancellation under load", async ({
        page,
    }) => {
        await login(page, process.env.TEST_ACCESS!);
        const panel = await openUrlSources(page);
        const publisherRequests: string[] = [];
        page.on("request", (request) => {
            if (request.url().startsWith("https://portal.example.org/"))
                publisherRequests.push(request.url());
        });
        await panel.getByLabel("Source name").fill("Large inventory");
        await panel
            .getByLabel("Public HTTPS URL")
            .fill(
                "https://portal.example.org/docs/landing-page/doc-landing-page/",
            );
        await button(page, "Add source").click();
        await button(page, "Website Crawl").click();
        await panel.getByLabel("Discovery method").selectOption("sitemap");
        await panel.getByLabel("Maximum pages").fill("1500");
        await button(page, "Authorize discovery").click();
        await expect(
            panel.getByText("eligible 1500 · metadata 1", { exact: true }),
        ).toBeVisible();
        await expect(
            panel.getByText("1501 results", { exact: false }),
        ).toBeVisible();
        await panel.getByLabel("Search inventory").fill("guide/1498");
        await expect(
            panel.getByRole("checkbox", { name: /1498/ }),
        ).toBeVisible();
        await button(page, "Select all eligible").click();
        await expect(
            panel.getByText("1500 selected", { exact: true }),
        ).toBeVisible();
        await button(page, "Preview selection").click();
        await button(page, "Confirm selected pages").click();
        await expect(panel.getByText(/selected 1500/)).toBeVisible();
        await page.setViewportSize({ width: 390, height: 844 });
        await button(page, "Cancel run").click();
        await expect(
            panel.getByText("Indexing · cancelled", { exact: true }),
        ).toBeVisible();
        await expect(panel.getByText(/cancelled 1[0-9]{3}/)).toBeVisible();
        expect(publisherRequests).toEqual([]);
    });
}
