import { expect, type Page } from "@playwright/test";

export async function restoreActivity(page: Page) {
    await expect(page.locator("nav")).not.toContainText("Agent activity");
    await page.evaluate(() =>
        sessionStorage.setItem("bmf.page", "Agent activity"),
    );
    await page.goto("/ai/");
    await expect(page.locator("header strong")).toHaveText("Agent activity");
}
