// Disposable test application only. No credentials or external access.
const http = require("node:http");
const fs = require("node:fs");
const [revision, mode] = process.argv.slice(2);
http.createServer((req, res) => {
    res.setHeader("x-source-revision", revision);
    if (req.url === "/") {
        res.setHeader("Content-Type", "text/html");
        if (mode === "offlist")
            return res.end('<script src="https://invalid.example/x"></script>');
        return res.end('<div id="root"></div><script src="/app.js"></script>');
    }
    if (req.url === "/app.js" || req.url === "/app.js.map") {
        const body = fs.readFileSync(req.url);
        res.setHeader(
            "Content-Type",
            req.url.endsWith(".map")
                ? "application/json"
                : "application/javascript",
        );
        res.setHeader("Content-Length", body.length);
        return res.end(body);
    }
    if (req.url === "/api/chat" && req.method === "POST") {
        if (mode === "redirect") {
            res.writeHead(302, { Location: "https://invalid.example/private" });
            return res.end();
        }
        res.setHeader("Content-Type", "application/json");
        if (mode === "error") res.statusCode = 500;
        const body =
            mode === "unmount"
                ? { unmount: true }
                : mode === "blank"
                  ? { reply: "private-output" }
                  : { answer: mode === "empty" ? "" : "private-output" };
        setTimeout(
            () => res.end(JSON.stringify(body)),
            mode === "slow" ? 350 : 5,
        );
        return;
    }
    res.writeHead(404).end();
}).listen(4173, "127.0.0.1");
