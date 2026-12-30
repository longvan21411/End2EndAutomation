// Run inside the reviewed browser image with no network and only the generated preview on stdin.
const { chromium } = require("/runner/node_modules/playwright-core");
const assert = require("node:assert/strict");
const { html, csp } = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
(async () => {
    const browser = await chromium.launch({
        executablePath: "/chrome/chrome-headless-shell",
        args: ["--disable-gpu", "--disable-background-networking"],
    });
    try {
        for (const width of [320, 1440]) {
            const page = await browser.newPage({
                viewport: { width, height: 900 },
            });
            page.setDefaultTimeout(2500);
            const requests = [];
            await page.route("**/*", (route) => {
                requests.push(route.request().url());
                return route.fulfill({
                    contentType: "text/html; charset=utf-8",
                    headers: { "Content-Security-Policy": csp },
                    body: html,
                });
            });
            await page.goto("https://preview.invalid/");
            await page.keyboard.press("Tab");
            for (const state of ["empty", "loading", "success", "error"]) {
                if (state !== "empty") await page.keyboard.press("ArrowRight");
                assert.equal(
                    await page.locator("input:checked").getAttribute("id"),
                    state,
                );
                assert.equal(await page.locator("article:visible").count(), 1);
                assert.equal(
                    await page.locator("article:visible").getAttribute("class"),
                    state,
                );
                assert.ok(
                    await page.evaluate(
                        () =>
                            document.documentElement.scrollWidth <= innerWidth,
                    ),
                );
            }
            for (const selector of [
                ".error button",
                "#message",
                "button.action",
                "summary",
            ]) {
                await page.keyboard.press("Tab");
                assert.ok(
                    await page
                        .locator(selector)
                        .evaluate((el) => el === document.activeElement),
                );
                if (selector.includes("button")) {
                    await page.keyboard.press("Enter");
                    assert.ok(
                        await page.locator("#result:popover-open").count(),
                    );
                    await page.keyboard.press("Escape");
                    assert.equal(
                        await page.locator("#result:popover-open").count(),
                        0,
                    );
                }
            }
            await page.keyboard.press("Enter");
            assert.ok(await page.locator("details[open]").count());
            assert.deepEqual(requests, ["https://preview.invalid/"]);
            assert.equal(
                await page.locator("script,iframe,img,form,a").count(),
                0,
            );
            await page.close();
        }
    } finally {
        await browser.close();
    }
})().catch((err) => {
    console.error(err);
    process.exitCode = 1;
});
