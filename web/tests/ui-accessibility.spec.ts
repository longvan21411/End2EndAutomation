import { test, expect } from "@playwright/test";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

test("walkthrough fixture supports keyboard recovery and reports status", async ({
    page,
}) => {
    await page.goto(
        pathToFileURL(resolve("../tests/browser/accessibility.html")).href,
    );
    const input = page.getByRole("textbox", { name: "Message" });
    const preview = page.getByRole("button", { name: "Preview" });
    await page.keyboard.press("Tab");
    await expect(input).toBeFocused();
    await expect(input).toHaveCSS("outline-style", "solid");
    await page.keyboard.press("Tab");
    await expect(preview).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(input).toBeFocused();
    await expect(input).toHaveAccessibleDescription(
        "Enter a message to preview.",
    );
    await expect(page.getByRole("alert")).toHaveText(
        "Enter a message to preview.",
    );
    await page.keyboard.type("A draft");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");
    await expect(
        page.getByRole("dialog", { name: "Draft preview" }),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Close" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(preview).toBeFocused();
    await expect(page.getByRole("status")).toHaveText(
        "Preview closed. Draft retained.",
    );
    await page.keyboard.press("Shift+Tab");
    await expect(input).toBeFocused();
    await expect(input).toHaveValue("A draft");
});
