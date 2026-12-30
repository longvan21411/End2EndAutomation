// Fixed disposable tasks. Browser-side fetch double never forwards a message.
const cases = [
    "enter",
    "click",
    "blank",
    "interrupt",
    "duplicate",
    "validation",
    "abandon",
    "refresh",
    "navigation",
];
async function prepare(page, task) {
    await page.addInitScript((task) => {
        let calls = 0;
        Object.defineProperty(window, "__uxCalls", { get: () => calls });
        const original = window.fetch.bind(window);
        window.fetch = async (input, init) => {
            const req = new Request(input, init);
            if (
                req.method !== "POST" ||
                req.url !== location.origin + "/api/chat"
            )
                return original(input, init);
            const n = ++calls;
            await new Promise((resolve) => setTimeout(resolve, 200));
            if (task === "interrupt" && n === 1) {
                return new Response(
                    new ReadableStream({
                        start(controller) {
                            controller.enqueue(
                                new TextEncoder().encode('{"answer":"partial'),
                            );
                            setTimeout(
                                () =>
                                    controller.error(new Error("interrupted")),
                                30,
                            );
                        },
                    }),
                    { headers: { "Content-Type": "application/json" } },
                );
            }
            return Response.json({
                answer: task === "blank" && n === 1 ? "" : "Draft received",
            });
        };
    }, task);
}
async function run(page, task, reload) {
    const steps = [];
    let start = Date.now();
    const step = (name, observed) => {
        const now = Date.now();
        steps.push({ name, observed, ms: Math.max(0, now - start) });
        start = now;
    };
    const node = (id) => page.getByTestId(id);
    const calls = () => page.evaluate(() => window.__uxCalls);
    const focused = (el) => el.evaluate((n) => document.activeElement === n);
    const composer = node("composer");
    const shown = async (id) =>
        (await node(id).isVisible()) && !!(await node(id).innerText()).trim();
    page.setDefaultTimeout(1000);
    try {
        await composer.waitFor();
        step("open", true);
        if (task === "navigation") {
            await composer.focus();
            await page.keyboard.press("Tab");
            step("forward", await focused(node("send")));
            await page.keyboard.press("Shift+Tab");
            step("back", await focused(composer));
        } else {
            if (task !== "validation") await composer.fill("Test draft");
            step(
                "draft",
                (await composer.inputValue()) ===
                    (task === "validation" ? "" : "Test draft"),
            );
            if (task === "abandon") {
                await composer.blur();
                step("abandon", (await calls()) === 0);
            } else if (task === "refresh") {
                await reload();
                await composer.waitFor();
                step(
                    "restore",
                    (await composer.inputValue()) === "Test draft" &&
                        (await calls()) === 0,
                );
            } else {
                if (task === "click" || task === "validation") {
                    if (await node("send").isEnabled())
                        await node("send").click();
                } else await composer.press("Enter");
                if (task === "validation") {
                    await page.waitForTimeout(100);
                    step(
                        "validation",
                        (await calls()) === 0 &&
                            (!(await node("send").isEnabled()) ||
                                (await shown("error")) ||
                                (await composer.getAttribute(
                                    "aria-invalid",
                                )) === "true"),
                    );
                } else {
                    if (await node("confirm").isVisible()) {
                        step("confirmation", (await calls()) === 0);
                        await node("confirm").click();
                    }
                    if (task === "duplicate")
                        await page.keyboard.press("Enter");
                    await page.waitForTimeout(45);
                    step(
                        "loading",
                        (await node("loading").isVisible()) ||
                            (await node("send").isDisabled()),
                    );
                    await page.waitForTimeout(380);
                    step("single", (await calls()) === 1);
                    if (task === "blank" || task === "interrupt") {
                        step(
                            "recovery",
                            (await shown("error")) || (await shown("empty")),
                        );
                        if (await node("retry").isVisible()) {
                            await node("retry").click();
                            await page.waitForTimeout(400);
                        }
                        step("retry", (await calls()) === 2);
                    }
                    step(
                        "reply",
                        (await shown("reply")) &&
                            (await node("reply").innerText()).includes(
                                "Draft received",
                            ),
                    );
                }
            }
        }
    } catch {
        step("incomplete", false);
    }
    return { task, steps };
}
module.exports = { cases, prepare, run };
