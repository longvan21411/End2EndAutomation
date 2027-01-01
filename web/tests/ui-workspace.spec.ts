import { restoreActivity } from "./activity";
import { test, expect } from "@playwright/test";
test("UI workspace inspects persisted evidence and recovers", async ({
    page,
    context,
}) => {
    test.skip(
        !process.env.RUN_UI_WORKSPACE,
        "Requires a disposable inspection",
    );
    const button = (name: string) =>
        page.getByRole("button", { name, exact: true });
    await page.goto("/ai/");
    await button("Connect").click();
    await page.getByLabel("Access token").fill(process.env.TEST_ACCESS!);
    await page.getByLabel("Access token").press("Enter");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.goto("/ai/#ui-ux=UI+Audits&project=cfw");
    await page.reload();
    const panel = page.getByRole("region", { name: "UI/UX workspace" });
    await expect(panel).toContainText("1 audits");
    await button("Inspect evidence").press("Enter");
    await button("Assign to me").first().press("Enter");
    await expect(
        panel.getByText("assigned", { exact: true }).first(),
    ).toBeVisible();
    await page.reload();
    await expect(
        panel.getByText("assigned", { exact: true }).first(),
    ).toBeVisible();
    await page.setViewportSize({ width: 360, height: 780 });
    await expect
        .poll(() => panel.evaluate((el) => el.scrollWidth - el.clientWidth))
        .toBeLessThanOrEqual(1);
    const file = page.waitForEvent("download");
    await button("Export audit report").click();
    expect((await file).suggestedFilename()).toBe("ui-audit.json");
    await panel.getByRole("button", { name: /Create design/ }).click();
    await panel.getByRole("button", { name: /wireframe v1/ }).click();
    await panel.getByRole("button", { name: /Revise design/ }).click();
    await expect(panel).toContainText("wireframe v2");
    await panel.getByRole("button", { name: /wireframe v2/ }).click();
    await panel.getByLabel("Decision rationale").fill("Ready for testing");
    await button("approve design").click();
    await panel.getByRole("button", { name: /wireframe v2 · approve/ }).click();
    await panel.getByLabel("Project guidance").fill("Keep Send visible");
    await panel.getByLabel("Project rationale").fill("Permits keyboard access");
    await panel.getByLabel(/I consent/).check();
    await button("Suggest decision").click();
    await button("Publish decision").click();
    await expect(panel).toContainText("preference · published");
    await button("Withdraw consent").click();
    await expect(panel).toContainText("preference · withdrawn");
    await button("Start audit").click();
    await button("Cancel audit").click();
    await expect(panel).toContainText("cancelled");
    await button("Start audit").click();
    await expect(panel).toContainText("3 audits");
    await expect(async () => {
        await button("Refresh audits").click();
        await expect(
            panel.locator(".ux-row").filter({ hasText: "failed" }),
        ).toHaveCount(2, { timeout: 700 });
    }).toPass({ timeout: 20000 });
    await button("Inspect evidence").first().click();
    await expect(button("Export audit report")).toBeVisible();
    await panel.getByLabel("Audit status").selectOption("passed");
    await expect(panel).toContainText("No matching audit history");
    for (const status of [403, 404, 500]) {
        await page.route(
            "**/ui-ux/workspace",
            (r) =>
                r.fulfill({
                    status,
                    json: { error: { message: "Unavailable" } },
                }),
            { times: 1 },
        );
        await button("Refresh audits").click();
        await button("Retry workspace").click();
        await expect(panel).toContainText("No matching audit history");
    }
    await context.setOffline(true);
    await button("Refresh audits").click();
    await expect(button("Retry workspace")).toBeVisible();
    await context.setOffline(false);
    await button("Retry workspace").click();
    await expect(panel).toContainText("No matching audit history");
    await page.setViewportSize({ width: 1280, height: 900 });
    await button("Agent tokens").click();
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
        else await button(name).click();
        const monitor = page
            .locator(".web-monitor")
            .filter({ hasText: "UI/UX ·" })
            .first();
        const response = page.waitForResponse(
            (r) =>
                r.url().endsWith("/ui-ux/monitor") &&
                r.request().postDataJSON()?.view === view,
        );
        await monitor.locator("summary").first().click();
        const result = await response;
        expect(result.ok()).toBeTruthy();
        const report = await result.json();
        await expect(monitor).toContainText(report.total + " records");
        if (view === "logs") {
            const download = page.waitForEvent("download");
            await button("Export UI/UX logs").click();
            const log = JSON.parse(
                Buffer.concat(
                    await (await (await download).createReadStream()).toArray(),
                ).toString(),
            );
            expect(log.records.length).toEqual(report.items.length);
            expect(JSON.stringify(log)).not.toContain("alice-key");
        }
    }
    await page.goto("/ai/#ui-ux=UI+Audits&project=cfw");
    await page.reload();
    await expect(panel).toContainText("3 audits");
    let release!: () => void;
    const wait = new Promise<void>((r) => (release = r));
    await page.route(
        "**/cfw/ui-ux/workspace",
        async (r) => {
            await wait;
            await r.continue();
        },
        { times: 1 },
    );
    await button("Refresh audits").click();
    await page
        .getByRole("combobox", { name: "User Agent", exact: true })
        .selectOption("fleat");
    await expect(button("Retry workspace")).toBeVisible();
    release();
    await expect(panel).not.toContainText("wireframe");
});
