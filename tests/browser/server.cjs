// Disposable test application only. No credentials or external access.
const http = require("node:http");
const fs = require("node:fs");
const [revision, mode] = process.argv.slice(2);
http.createServer((req, res) => {
    res.setHeader("x-source-revision", revision);
    if (req.url === "/") {
        res.setHeader("Content-Type", "text/html");
        if (mode.startsWith("journey-"))
            return res.end(
                fs
                    .readFileSync("/journey.html", "utf8")
                    .replace(
                        "const broken = false",
                        mode === "journey-broken"
                            ? "const broken = true"
                            : "const broken = false",
                    ),
            );
        if (mode.startsWith("responsive-")) {
            if (mode === "responsive-partial")
                return res.end(`<style>input,button{height:44px;min-width:44px}@media(min-width:620px){aside{width:1500px}}</style>
                  <aside>Navigation</aside><input data-testid="composer">
                  <button data-testid="send">Send</button>
                  <script>if(innerWidth===621)document.querySelector("input").remove()</script>`);
            const broken = mode === "responsive-broken";
            return res.end(`<style>*{box-sizing:border-box}body{margin:0}input,button,a{display:block;width:90%;height: auto; min-height:40px}
            aside,section{max-width:100%}div{overflow-x:auto}
            ${broken ? "aside,section{min-width:1800px}input,button{position:absolute;left:0;top:10px;width:15px;min-height:10px;height:10px}header{z-index:5;position:fixed;inset:0 0 auto;height:50px;background:red}" : ""}
            </style><aside><nav><a href="#">Home</a></nav></aside><section role="dialog">Preview</section>
            <div ${broken ? "" : "data-allow-scroll"}><table style="width:2000px"><tr><td>Rows</td></tr></table></div>
            <input data-testid="composer"><button data-testid="send">Send</button><header></header>`);
        }
        if (mode.startsWith("a11y-")) {
            let html = fs.readFileSync("/accessibility.html", "utf8");
            if (mode === "a11y-broken") {
                html = html
                    .replace('<label for="draft">Message</label>', "")
                    .replace("#767676", "#777777")
                    .replace('aria-describedby="error"', 'aria-invalid="true"')
                    .replace('role="status"', "")
                    .replace('role="alert"', "")
                    .replace(
                        "</body>",
                        `<script>
                      input.onkeydown=e=>{if(e.key==="Tab")e.preventDefault()};
                      setTimeout(()=>error.textContent="Missing value",20);
                    </script></body>`,
                    );
            }
            if (mode === "a11y-modal")
                html = html.replace(
                    "</body>",
                    '<div role="dialog" aria-modal="true">test</div></body>',
                );
            if (mode === "a11y-frame")
                html = html.replace(
                    "</body>",
                    '<iframe srcdoc="test"></iframe></body>',
                );
            return res.end(html);
        }
        if (mode === "capture")
            return res.end(
                '<input data-testid="composer" aria-label="Message" value="sensitive"><h1 style="width:60px;overflow:hidden;white-space:nowrap">Heading clipped</h1><button data-testid="send" style="position:absolute;left:20px;top:70px">Send</button>',
            );
        if (mode === "hidden")
            return res.end(
                '<input data-testid="composer"><button data-testid="send" hidden>Private</button>',
            );
        if (mode === "delayed")
            return res.end(
                '<script>setTimeout(()=>document.body.innerHTML=`<input aria-label="Message" data-testid="composer"><button data-testid="send">Send</button>`, 300)</script><body></body>',
            );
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
