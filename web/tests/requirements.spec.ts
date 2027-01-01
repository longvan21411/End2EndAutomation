import { test, expect, type Page } from "@playwright/test";
const button = (p: Page, name: string) =>
    p.getByRole("button", { name, exact: true });
const workspace = (p: Page) =>
    p.getByRole("region", { name: "Requirement workspace" });
async function start(p: Page, token?: string) {
    await p.goto("/ai/");
    if (token) {
        await button(p, "Connect").click();
        await p.getByLabel("Access token").fill(token);
        await p.getByLabel("Access token").press("Enter");
        await expect(p.getByRole("dialog")).toHaveCount(0);
    }
    await button(p, "Agent Management").click();
    await button(p, "Requirements").click();
    await expect(workspace(p)).toContainText("Profile v");
}
test("Requirement workspace private baseline", async ({
    page: p,
    browser,
    baseURL,
    context,
}) => {
    test.skip(
        !process.env.RUN_REQUIREMENT_WORKSPACE,
        "Disposable requirement profiles",
    );
    await p.addInitScript({ path: "node_modules/axe-core/axe.min.js" });
    p.setDefaultTimeout(7000);
    p.on("pageerror", (err) => console.error(err.message));
    const act = (label: string) =>
        workspace(p).getByRole("button", { name: label, exact: true }).click();
    const label = (name: string) =>
        workspace(p).getByLabel(name, { exact: true });
    await start(p, process.env.TEST_ACCESS);
    await button(p, "Profile").focus();
    await p.keyboard.press("Enter");
    await expect(
        workspace(p).getByRole("heading", { name: "Profile" }),
    ).toBeFocused();
    await label("Reviewer account").fill("reader");
    await label("Glossary term").fill("Latency");
    await label("Definition").fill("Response time");
    await act("Save profile");
    await expect(workspace(p)).toContainText("Profile v1");
    await act("Documents");
    await label("Requirement file").setInputFiles({
        name: "example.txt",
        mimeType: "text/plain",
        buffer: Buffer.from(
            "The server shall respond within 200 ms.\nThe server shall display <img src=x onerror=alert(1)> when offline.",
        ),
    });
    await label("Approved for private import").check();
    await act("Import document");
    await act("Open example.txt");
    await act("Extract requirements");
    await expect(workspace(p)).toContainText("Action result");
    await act("Requirements");
    await expect(workspace(p)).toContainText("200 ms");
    await expect(workspace(p).locator("img")).toHaveCount(0);
    await label("Filter Requirements").fill("200 ms");
    await act("Search records");
    await expect(workspace(p).getByRole("checkbox")).toHaveCount(1);
    await workspace(p).getByRole("checkbox").check();
    await workspace(p)
        .getByRole("button", { name: /Open REQ-/ })
        .click();
    await act("Analyze quality");
    await expect(workspace(p)).toContainText("Action result");
    for (const fmt of ["json", "md", "xlsx", "pdf"]) {
        await workspace(p)
            .getByRole("combobox", { name: "Snapshot format" })
            .selectOption(fmt);
        const download = p.waitForEvent("download");
        await act("Export selected");
        const file = await download;
        expect(file.suggestedFilename()).toBe("requirements." + fmt);
        const content = Buffer.concat(
            await (await file.createReadStream()).toArray(),
        );
        if (fmt === "json" || fmt === "md") {
            expect(content.toString()).toContain("200 ms");
            expect(content.toString()).not.toContain("onerror");
        } else
            expect(content.toString("ascii", 0, 2)).toBe(
                fmt === "pdf" ? "%P" : "PK",
            );
    }
    await act("Reviews");
    await label("Goal").fill("Fast sign in");
    await label("Scope").fill("Authentication");
    await workspace(p)
        .getByRole("combobox", { name: "Share packet with" })
        .selectOption("reader");
    await act("Submit for review");
    await expect(button(p, "Open Fast sign in")).toBeVisible();
    const reviewer = await browser.newPage({ baseURL });
    await start(reviewer, process.env.TEST_READER);
    await expect(workspace(reviewer)).toContainText("No records found");
    await button(reviewer, "Reviews").click();
    await button(reviewer, "Open Fast sign in").press("Enter");
    await expect(workspace(reviewer)).toContainText("200 ms");
    await workspace(reviewer).getByLabel("Rationale").fill("Checked source");
    await workspace(reviewer).getByLabel("Outcome").selectOption("approve");
    await button(reviewer, "Record review").click();
    await expect(workspace(reviewer)).toContainText("Checked source");
    await button(reviewer, "Open Checked source").click();
    await expect(workspace(reviewer).locator("#req-detail")).toBeVisible();
    await reviewer.close();
    await act("Open Fast sign in");
    await act("Check decision");
    await label("Name").fill("Release 1");
    await act("Freeze baseline");
    await act("Open Release 1");
    await expect(workspace(p)).toContainText("200 ms");
    await act("Report");
    await expect(workspace(p)).toContainText("1 of 2 current drafts checked");
    await expect(workspace(p)).toContainText("1 of 1 revisions current");
    await p.reload();
    await start(p);
    await act("Baselines");
    await act("Open Release 1");
    const issues = await workspace(p).evaluate(async (el) => {
        const report = await (window as any).axe.run(el);
        return report.violations.map((v: any) => [
            v.id,
            v.nodes.map((n: any) => n.target),
        ]);
    });
    expect(issues).toEqual([]);
    await p.setViewportSize({ width: 360, height: 780 });
    await expect(workspace(p)).toContainText("200 ms");
    expect(
        await workspace(p).evaluate((el) => el.scrollWidth - el.clientWidth),
    ).toBeLessThanOrEqual(1);
    await act("Requirements");
    await workspace(p)
        .getByRole("button", { name: /Open REQ-/ })
        .first()
        .click();
    await workspace(p)
        .getByRole("textbox", { name: "Draft wording" })
        .fill("Unsaved wording");
    await p.route(
        "**/requirements/drafts/*",
        (r) =>
            r.fulfill({ status: 409, json: { error: { message: "stale" } } }),
        { times: 1 },
    );
    await act("Save draft");
    await expect(workspace(p)).toContainText("stale");
    await expect(
        workspace(p).getByRole("textbox", { name: "Draft wording" }),
    ).toHaveValue("Unsaved wording");
    await context.setOffline(true);
    await act("Refresh");
    await expect(button(p, "Retry workspace")).toBeVisible();
    await context.setOffline(false);
    await act("Retry workspace");
    await expect(workspace(p)).toContainText("200 ms");
    await p.route(
        "**/requirements/workspace",
        (r) => r.fulfill({ json: { items: [{}] } }),
        { times: 1 },
    );
    await act("Refresh");
    await expect(workspace(p)).toContainText("Malformed");
    await act("Retry workspace");
    await workspace(p).getByRole("checkbox").first().check();
    await p.route(
        "**/requirements/export",
        (r) =>
            r.fulfill({ status: 403, json: { error: { message: "Denied" } } }),
        { times: 1 },
    );
    await act("Export selected");
    await expect(workspace(p)).toContainText("Denied");
    await expect(workspace(p)).not.toContainText("200 ms");
    await act("Retry workspace");
    await expect(workspace(p)).toContainText("200 ms");
    let release!: () => void;
    const wait = new Promise<void>((r) => (release = r));
    await p.route(
        "**/cfw/requirements/workspace",
        async (r) => {
            const response = await r.fetch();
            await wait;
            await r.fulfill({ response });
        },
        { times: 1 },
    );
    const pending = p.waitForRequest("**/cfw/requirements/workspace");
    await act("Refresh");
    await pending;
    await workspace(p)
        .getByRole("combobox", { name: "Requirement project" })
        .selectOption("fleat");
    await expect(workspace(p)).toContainText("No records found");
    const delayed = p.waitForResponse("**/cfw/requirements/workspace");
    release();
    await delayed;
    await expect(workspace(p)).not.toContainText("200 ms");
});
