// The only executable steps are shipped in this image. No eval, raw trace or screenshot.
const { chromium } = require("playwright-core");
const { SourceMap } = require("node:module");
const manifest = require("./chat.json");
const { origin, timeoutMs } = manifest;
const [api, client, revision] = process.argv.slice(2);
const valid = (url, method) =>
    (method === "GET" && [origin + "/", origin + "/app.js"].includes(url)) ||
    (method === "POST" && url === origin + api);

async function sourceMap() {
    try {
        const res = await fetch(origin + "/app.js.map", {
            redirect: "error",
            signal: AbortSignal.timeout(1000),
        });
        if (
            res.status !== 200 ||
            !(
                Number(res.headers.get("content-length")) > 0 &&
                Number(res.headers.get("content-length")) <= 524288
            )
        )
            return;
        const payload = await res.json();
        if (!payload.sections && Array.isArray(payload.sources))
            return new SourceMap(payload);
    } catch {
        /* No map means no source attribution. */
    }
}

async function exercise(browser, trigger, map) {
    const context = await browser.newContext({
        serviceWorkers: "block",
        acceptDownloads: false,
    });
    const events = [];
    let armed = false;
    let blocked = false,
        submitted = 0;
    function record(kind, data = {}) {
        if (events.length < 32) events.push({ kind, ...data });
        else blocked = true;
    }
    function deny() {
        blocked = true;
        record("blocked");
    }
    try {
        const page = await context.newPage();
        page.setDefaultTimeout(timeoutMs);
        context.on("page", (popup) => {
            deny();
            void popup.close().catch(() => {});
        });
        page.on("console", (msg) => {
            if (msg.type() === "error") record("console_error");
        });
        page.on("pageerror", (err) => {
            const frame = err.stack?.match(
                /http:\/\/127\.0\.0\.1:4173\/app\.js:(\d+):(\d+)/,
            );
            let line;
            if (frame && map) {
                const entry = map.findEntry(+frame[1] - 1, +frame[2] - 1);
                if (entry?.originalSource === client)
                    line = entry.originalLine + 1;
            }
            record("page_error", { line });
        });
        await context.routeWebSocket("**/*", (socket) => {
            deny();
            void socket.close();
        });
        await context.route("**/*", async (route) => {
            const req = route.request();
            if (
                !valid(req.url(), req.method()) ||
                (req.method() === "POST" && (!armed || ++submitted > 1))
            ) {
                deny();
                return route.abort();
            }
            try {
                const reply = await route.fetch({
                    maxRedirects: 0,
                    timeout: timeoutMs,
                });
                const status = reply.status();
                if (status >= 300 && status < 400) {
                    deny();
                    return route.abort();
                }
                if (req.method() === "POST") {
                    record("request", {
                        status,
                        json: /^application\/json\b/i.test(
                            reply.headers()["content-type"] || "",
                        ),
                    });
                }
                await route.fulfill({ response: reply });
            } catch {
                await route.abort().catch(() => {});
            }
        });
        const doc = await page.goto(origin + "/");
        if (doc?.headers()["x-source-revision"] !== revision) {
            deny();
            return { trigger, outcome: "blocked", events };
        }
        const [composer, send, reply, error] = manifest.controls.map((id) =>
            page.getByTestId(id),
        );
        await composer.fill("Browser check");
        if (
            blocked ||
            ((await reply.isVisible()) && (await reply.innerText()).trim())
        ) {
            deny();
            return { trigger, outcome: "blocked", events };
        }
        armed = true;
        const response = page
            .waitForResponse(
                (res) =>
                    res.url() === origin + api &&
                    res.request().method() === "POST",
            )
            .catch(() => null);
        if (trigger === "Enter") await composer.press("Enter");
        else await send.click();
        const res = await response;
        if (res) {
            await Promise.race([
                reply.filter({ hasText: /\S/ }).waitFor({ state: "visible" }),
                error.filter({ hasText: /\S/ }).waitFor({ state: "visible" }),
            ]).catch(() => {});
        }
        const visible =
            (await reply.isVisible()) && !!(await reply.innerText()).trim();
        const failed =
            (await error.isVisible()) && !!(await error.innerText()).trim();
        const mounted = await composer.isVisible();
        record("dom", { visible, failed, mounted });
        const pass =
            res?.ok() &&
            visible &&
            !failed &&
            mounted &&
            !events.some((e) => e.kind === "page_error");
        return {
            trigger,
            outcome: blocked ? "blocked" : pass ? "passed" : "failed",
            events,
        };
    } catch {
        record("step_failure");
        return { trigger, outcome: blocked ? "blocked" : "failed", events };
    } finally {
        await context.close();
    }
}

async function run() {
    if (
        !/^\/[A-Za-z0-9_/-]+$/.test(api) ||
        api.startsWith("//") ||
        !/^[a-f0-9]{40}$/.test(revision)
    )
        throw Error();
    const browser = await chromium.launch({
        executablePath: "/chrome/chrome-headless-shell",
        args: ["--disable-gpu", "--disable-background-networking"],
        timeout: 5000,
    });
    try {
        if (api === "/inspect-v1" && client === "ui_ux")
            return await require("./inspect.cjs")(
                browser,
                revision,
                process.argv[5] || "inspect-v1",
            );
        const map = await sourceMap();
        const cases = [];
        for (const trigger of manifest.triggers)
            cases.push(await exercise(browser, trigger, map));
        return {
            manifest: require("node:crypto")
                .createHash("sha256")
                .update(require("node:fs").readFileSync("/runner/chat.json"))
                .digest("hex"),
            browser: browser.version(),
            playwright: require("playwright-core/package.json").version,
            cases,
        };
    } finally {
        await browser.close();
    }
}
run()
    .then((result) => process.stdout.write(JSON.stringify(result)))
    .catch(() => {
        process.exitCode = 1;
    });
