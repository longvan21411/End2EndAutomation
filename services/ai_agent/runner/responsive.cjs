// Measure known layout landmarks. No DOM content or arbitrary selectors leave this context.
module.exports = async (page, mode) => {
    await page
        .getByTestId("composer")
        .waitFor({ state: "attached", timeout: 800 });
    return page.evaluate(async (mode) => {
        const root = document.documentElement;
        if (mode === "rtl") root.dir = "rtl";
        if (mode === "zoom") root.style.zoom = "200%";
        if (mode === "text") {
            const sizes = Array.from(document.querySelectorAll("body,body *"))
                .slice(0, 500)
                .map((el) => [el, parseFloat(getComputedStyle(el).fontSize)]);
            for (const [el, size] of sizes) el.style.fontSize = size * 2 + "px";
        }
        if (mode === "translation") {
            for (const node of document.querySelectorAll(
                "button,nav a,label",
            )) {
                if (!node.children.length)
                    node.textContent = "Nachricht zur Überprüfung vorbereiten";
            }
        }
        await new Promise((r) =>
            requestAnimationFrame(() => requestAnimationFrame(r)),
        );
        const findings = [];
        const add = (rule, element) => findings.push({ rule, element });
        const selectors = {
            sidebar: "aside,[data-testid=sidebar]",
            modal: "dialog[open],[role=dialog]",
            table: "table",
            composer: "[data-testid=composer]",
            send: "[data-testid=send]",
            navigation: "nav a,nav button",
        };
        const scrollers = [
            ...document.querySelectorAll("[data-allow-scroll]"),
        ].filter((n) =>
            ["scroll", "auto"].includes(getComputedStyle(n).overflowX),
        );
        if (root.scrollWidth > root.clientWidth + 1) add("overflow", "page");
        const boxes = {};
        for (const [key, selector] of Object.entries(selectors)) {
            const el = document.querySelector(selector);
            if (!el) continue;
            const rect = el.getBoundingClientRect(),
                style = getComputedStyle(el);
            const visible =
                rect.width && rect.height && style.visibility !== "hidden";
            const scroll = scrollers.some((s) => s.contains(el));
            if (
                key === "navigation" &&
                (!visible ||
                    el.tabIndex < 0 ||
                    (!scroll && (rect.left < 0 || rect.right > innerWidth)))
            )
                add("navigation", key);
            if (!visible) continue;
            boxes[key] = rect;
            if (!scroll && (rect.left < -1 || rect.right > innerWidth + 1))
                add("overflow", key);
            if (
                (["hidden", "clip"].includes(style.overflowX) &&
                    el.scrollWidth > el.clientWidth + 1) ||
                (["hidden", "clip"].includes(style.overflowY) &&
                    el.scrollHeight > el.clientHeight + 1)
            )
                add("clipping", key);
            if (!["composer", "send", "navigation"].includes(key)) continue;
            if (Math.min(rect.width, rect.height) < 24)
                add("small-target", key);
            el.focus({ preventScroll: true });
            if (document.activeElement !== el) continue;
            const hit = document.elementFromPoint(
                rect.x + rect.width / 2,
                rect.y + rect.height / 2,
            );
            if (hit && !el.contains(hit)) {
                add("obscured-focus", key);
                for (let p = hit; p; p = p.parentElement) {
                    if (
                        ["fixed", "sticky"].includes(
                            getComputedStyle(p).position,
                        )
                    ) {
                        add("sticky-overlay", key);
                        break;
                    }
                }
            }
        }
        const a = boxes.composer,
            b = boxes.send;
        if (a && b) {
            if (
                Math.min(a.right, b.right) > Math.max(a.left, b.left) &&
                Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top)
            )
                add("overlap", "send");
            if (
                Math.hypot(
                    a.x + a.width / 2 - b.x - b.width / 2,
                    a.y + a.height / 2 - b.y - b.height / 2,
                ) < 24
            )
                add("spacing", "send");
        }
        return {
            available: true,
            scroll_regions: Math.min(100, scrollers.length),
            findings,
        };
    }, mode);
};
