import { test, expect, type Page } from "@playwright/test";

const button = (page: Page, name: string) =>
    page.getByRole("button", { name, exact: true });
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
    await expect(page.getByText(/Revision 1/)).toBeVisible();
    await button(page, "Reindex rollout.md").click();
    await expect(page.getByText(/Revision 2/)).toBeVisible();
    await page.getByLabel("Search documents").fill("Deployment steps");
    await button(page, "Search").click();
    await expect(page.getByText(/Deployment steps:/)).toBeVisible();
    await button(page, "New chat").click();
    await page
        .getByLabel("Message", { exact: true })
        .fill("Show deployment documentation and check all three live probes.");
    await page.getByLabel("Message", { exact: true }).press("Enter");
    await expect(page.locator(".citation")).toContainText("rollout.md");
    await expect(page.locator("article strong").last()).toHaveText(
        "ship release",
    );
    await expect(page.locator("article img")).toHaveCount(0);
    await expect(page.getByText("health · ok")).toBeVisible();
    await page.getByText("Agent activity · completed").click();
    await expect(page.getByText(/research · research/)).toBeVisible();
    await rename(page, "Draft");
    await button(page, "Reject").click();
    await expect(page.getByText("Action rejected.")).toBeVisible();
    await rename(page, "Launch");
    await button(page, "Agent activity").click();
    await page.getByText("awaiting approval").click();
    await button(page, "Approve").click();
    await expect(page.locator("header strong")).toHaveText("Launch");
    await button(page, "New chat").click();
    await button(page, "Launch").click();
    await expect(page.locator(".citation")).toBeVisible();
    page.on("dialog", (d) => d.accept());
    await button(page, "Delete chat").click();
    await expect(button(page, "Launch")).toHaveCount(0);
    await button(page, "Documents").click();
    await button(page, "Delete rollout.md").click();
    await expect(page.getByText("Files (0)")).toBeVisible();
    await button(page, "System status").click();
    await expect(page.getByText("unconfigured")).toBeVisible();
    await button(page, "Disconnect").click();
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
