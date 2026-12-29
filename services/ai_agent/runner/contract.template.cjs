// Generated inside the reply-v1 profile. __EXPORT__ is a validated identifier.
const test = require("node:test");
const assert = require("node:assert/strict");
const { createServer } = require("node:http");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const { chromium } = require("playwright-core");
const reply = require("./dist/subject.mjs").__EXPORT__;
const valid = { reply: " ready " };
const missing = {};
function Output({ body }) {
    return React.createElement("output", null, reply(body) || "No reply");
}
function render(body) {
    return renderToStaticMarkup(React.createElement(Output, { body }));
}
async function serve(check) {
    const server = createServer((req, res) => {
        const data = req.url === "/missing" ? missing : valid;
        try {
            res.setHeader("Content-Type", "text/html");
            res.end(render(data));
        } catch {
            res.writeHead(500).end();
        }
    });
    await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
    try {
        await check("http://127.0.0.1:" + server.address().port);
    } finally {
        server.closeAllConnections();
        server.close();
    }
}
test("unit_control", () => assert.equal(reply(valid), "ready"));
test("unit_missing", () => assert.equal(reply(missing), ""));
test("unit_invalid", () => assert.equal(reply({ reply: 42 }), ""));
test("component_control", () =>
    assert.equal(render(valid), "<output>ready</output>"));
test("component_missing", () =>
    assert.equal(render(missing), "<output>No reply</output>"));
test("api_control", () =>
    serve(async (origin) => {
        const res = await fetch(origin);
        assert.equal(res.status, 200);
        assert.equal(await res.text(), "<output>ready</output>");
    }));
test("api_missing", () =>
    serve(async (origin) => {
        const res = await fetch(origin + "/missing");
        assert.equal(res.status, 200);
        assert.equal(await res.text(), "<output>No reply</output>");
    }));
test("e2e_control", () => browse("/", "ready"));
test("e2e_missing", () => browse("/missing", "No reply"));
async function browse(path, expected) {
    await serve(async (origin) => {
        const browser = await chromium.launch({
            executablePath: "/chrome/chrome-headless-shell",
            args: ["--disable-gpu", "--disable-background-networking"],
            timeout: 5000,
        });
        try {
            const page = await browser.newPage();
            const response = await page.goto(origin + path);
            assert.equal(response.status(), 200);
            assert.equal(
                await page.locator("output").innerText({ timeout: 1200 }),
                expected,
            );
        } finally {
            await browser.close();
        }
    });
}

test("component_escaping", () =>
    assert.equal(
        renderToStaticMarkup(React.createElement("span", null, "<")),
        "<span>&lt;</span>",
    ));
