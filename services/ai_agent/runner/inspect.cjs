// Fixed guest inspection. No free-form actions, URL, text or console output.
const { origin, timeoutMs } = require("./chat.json");

module.exports = async function inspect(
    browser,
    revision,
    scenario,
    environment,
) {
    if (scenario === "journey-v1" && !environment) {
        const journeys = [];
        for (const task of require("./journey.cjs").cases) {
            journeys.push(
                await inspect(browser, revision, scenario, [1024, 768, task]),
            );
        }
        return { browser: browser.version(), journeys };
    }
    if (scenario === "responsive-v1" && !environment) {
        const cases = JSON.parse(process.argv[6]);
        if (!Array.isArray(cases) || cases.length > 19) throw Error();
        const results = [];
        for (const [index, env] of cases.entries()) {
            try {
                results.push({
                    index,
                    ...(await inspect(browser, revision, scenario, env)),
                });
            } catch {
                results.push({
                    index,
                    available: false,
                    findings: [],
                    scroll_regions: 0,
                });
            }
        }
        return { browser: browser.version(), results };
    }
    const [width, height, mode] = environment || [1024, 768, "default"];
    const capture = scenario === "capture-v1";
    const context = await browser.newContext({
        serviceWorkers: "block",
        acceptDownloads: false,
        viewport: { width, height },
        reducedMotion: mode === "reduced" ? "reduce" : "no-preference",
    });
    let blocked = false;
    const deny = () => {
        blocked = true;
    };
    try {
        const page = await context.newPage();
        page.setDefaultTimeout(timeoutMs);
        context.on("page", (popup) => {
            deny();
            void popup.close().catch(() => {});
        });
        page.on("download", deny);
        await context.routeWebSocket("**/*", (socket) => {
            deny();
            void socket.close();
        });
        const seen = new Set();
        await context.route("**/*", async (route) => {
            const req = route.request();
            if (
                req.method() === "GET" &&
                [origin + "/", origin + "/app.js"].includes(req.url()) &&
                !seen.has(req.url()) &&
                req.frame() === page.mainFrame()
            ) {
                seen.add(req.url());
                try {
                    const response = await route.fetch({
                        maxRedirects: 0,
                        timeout: timeoutMs,
                    });
                    if (
                        response.status() === 200 &&
                        response.headers()["x-source-revision"] === revision &&
                        !response.headers()["content-disposition"] &&
                        !response.headers()["set-cookie"]
                    )
                        return await route.fulfill({ response });
                } catch {
                    /* Deny failed fetches. */
                }
            }
            deny();
            await route.abort();
        });
        if (scenario === "journey-v1")
            await require("./journey.cjs").prepare(page, mode);
        await page.goto(origin + "/");
        if (scenario === "journey-v1") {
            const result = await require("./journey.cjs").run(
                page,
                mode,
                async () => {
                    seen.clear();
                    await page.reload();
                },
            );
            if (blocked || page.url() !== origin + "/") throw Error();
            return result;
        }
        if (scenario === "responsive-v1") {
            const result = await require("./responsive.cjs")(page, mode);
            if (blocked || page.url() !== origin + "/") throw Error();
            return result;
        }
        if (scenario === "accessibility-v1") {
            const audit = await require("./accessibility.cjs")(page);
            if (blocked || page.url() !== origin + "/") throw Error();
            return { browser: browser.version(), ...audit };
        }
        const elements = [];
        if (capture) {
            await page.getByTestId("send").waitFor({ state: "attached" });
            await page.evaluate(() => document.fonts.ready.then(() => true));
        }
        for (const id of ["composer", "send"]) {
            const node = page.getByTestId(id);
            await node.waitFor({ state: "attached" });
            const visible = await node.isVisible();
            if (visible) await node.focus();
            const tree = await node.ariaSnapshot();
            const role = /^- (textbox|button)\b/.exec(tree)?.[1] || "unknown";
            const name = /^- \w+ "([^"]+)"/.exec(tree)?.[1];
            const style = await node.evaluate((el) => {
                const rect = el.getBoundingClientRect();
                const css = getComputedStyle(el);
                return {
                    box: [rect.x, rect.y, rect.width, rect.height].map(
                        Math.round,
                    ),
                    focused: el === document.activeElement,
                    font: Math.round(parseFloat(css.fontSize)),
                    color: css.color,
                    background: css.backgroundColor,
                    clipped:
                        el.scrollWidth > el.clientWidth ||
                        el.scrollHeight > el.clientHeight,
                };
            });
            elements.push({
                id,
                visible,
                role,
                name: !name
                    ? "missing"
                    : ["Send", "Message", "Prompt"].includes(name)
                      ? name
                      : "masked",
                ...style,
            });
        }
        let image;
        if (capture) {
            const heading = page.locator("h1");
            if ((await heading.count()) === 1) {
                elements.push(
                    await heading.evaluate((el) => {
                        const rect = el.getBoundingClientRect(),
                            css = getComputedStyle(el);
                        return {
                            id: "heading",
                            role: "heading",
                            name: "masked",
                            focused: false,
                            visible: !!el.getClientRects().length,
                            box: [rect.x, rect.y, rect.width, rect.height].map(
                                Math.round,
                            ),
                            font: Math.round(parseFloat(css.fontSize)),
                            color: css.color,
                            background: css.backgroundColor,
                            clipped:
                                el.scrollWidth > el.clientWidth ||
                                el.scrollHeight > el.clientHeight,
                        };
                    }),
                );
            }
            const mask = page.locator(
                "input,textarea,select,[contenteditable],[data-sensitive]",
            );
            const masks = await mask.evaluateAll((nodes) =>
                nodes.flatMap((el) => {
                    const { x, y, width, height } = el.getBoundingClientRect();
                    return width && height
                        ? [[x, y, width, height].map(Math.round)]
                        : [];
                }),
            );
            if (masks.length > 32) throw Error();
            const bytes = await page.screenshot({
                animations: "disabled",
                caret: "hide",
                timeout: timeoutMs,
                mask: [
                    page.locator(
                        "input,textarea,select,[contenteditable],[data-sensitive]",
                    ),
                ],
                maskColor: "#000000",
            });
            image = {
                png: bytes.toString("base64"),
                masks,
                locale: await page.evaluate(() => navigator.language),
                custom_fonts: await page.evaluate(() => document.fonts.size),
                timestamp: Date.now(),
                ready: await page.evaluate(
                    () => document.fonts.status === "loaded",
                ),
                theme: await page.evaluate(() =>
                    matchMedia("(prefers-color-scheme: dark)").matches
                        ? "dark"
                        : "light",
                ),
            };
        }
        if (blocked || page.url() !== origin + "/") throw Error();
        return { browser: browser.version(), elements, image };
    } finally {
        await context.close();
    }
};
