// Only rule IDs, element ordinals and bounded outcomes leave the isolated runner.
const axe = require("axe-core");
const rules = [
    "button-name",
    "label",
    "aria-roles",
    "aria-valid-attr-value",
    "aria-required-attr",
    "aria-dialog-name",
    "color-contrast",
    "image-alt",
    "html-has-lang",
    "document-title",
    "list",
    "listitem",
    "link-name",
];

module.exports = async function audit(page) {
    const checks = [];
    const add = (rule, status, element = "document") =>
        checks.push({ rule, status, element });
    if (axe.version !== "4.10.3") throw Error();
    const ready = await page
        .getByTestId("composer")
        .waitFor({ state: "attached" })
        .then(
            () => true,
            () => false,
        );
    const complex = await page.evaluate(() =>
        Boolean(
            document.querySelector("iframe,frame") ||
            Array.from(document.querySelectorAll("*")).some(
                (node) => node.shadowRoot,
            ),
        ),
    );
    add("scope", complex || !ready ? "unavailable" : "pass");
    try {
        await page.addScriptTag({ content: axe.source });
        const results = await page.evaluate(async (ids) => {
            const nodes = Array.from(document.querySelectorAll("*"));
            const report = await window.axe.run(document, {
                runOnly: { type: "rule", values: ids },
                iframes: false,
            });
            const rows = [];
            for (const id of ids) {
                let found = false;
                for (const [group, status] of [
                    ["violations", "fail"],
                    ["incomplete", "needs_review"],
                    ["passes", "pass"],
                    ["inapplicable", "inapplicable"],
                ]) {
                    const item = report[group].find((entry) => entry.id === id);
                    if (!item) continue;
                    found = true;
                    if (status === "inapplicable" || !item.nodes.length) {
                        rows.push({ rule: id, status, element: "document" });
                        continue;
                    }
                    for (const hit of item.nodes.slice(0, 4)) {
                        let element = "document";
                        try {
                            const index = nodes.indexOf(
                                document.querySelector(hit.target[0]),
                            );
                            if (index >= 0 && index < 99999)
                                element = "element-" + (index + 1);
                        } catch {
                            /* Unsupported contexts retain review status. */
                        }
                        rows.push({ rule: id, status, element });
                    }
                    if (item.nodes.length > 4)
                        rows.push({
                            rule: id,
                            status: "unavailable",
                            element: "document",
                        });
                }
                if (!found)
                    rows.push({
                        rule: id,
                        status: "unavailable",
                        element: "document",
                    });
            }
            return rows;
        }, rules);
        checks.push(...results);
    } catch {
        for (const id of rules) add(id, "unavailable");
    }

    const modal = await page.evaluate(() => {
        const dialog = document.querySelector(
            "dialog[open],[role=dialog][aria-modal=true]:not([hidden])",
        );
        if (!dialog || !dialog.getClientRects().length) return "inapplicable";
        return dialog.contains(document.activeElement)
            ? "needs_review"
            : "fail";
    });
    const composer = page.getByTestId("composer"),
        send = page.getByTestId("send");
    if (
        modal === "inapplicable" &&
        (await composer.count()) === 1 &&
        (await send.count()) === 1 &&
        (await composer.isVisible()) &&
        (await send.isVisible())
    ) {
        await composer.focus();
        await page.keyboard.press("Tab");
        const reached = await send.evaluate(
            (el) => el === document.activeElement,
        );
        const stuck = await composer.evaluate(
            (el) => el === document.activeElement,
        );
        add(
            "tab-order",
            reached ? "pass" : stuck ? "fail" : "needs_review",
            "composer",
        );
        if (stuck) await page.keyboard.press("Shift+Tab");
        add(
            "escape-focus",
            stuck &&
                (await composer.evaluate((el) => el === document.activeElement))
                ? "fail"
                : reached
                  ? "pass"
                  : "needs_review",
            "composer",
        );
        const ring = await send.evaluate((el) => {
            const style = getComputedStyle(el);
            return (
                el === document.activeElement &&
                parseFloat(style.outlineWidth) > 0 &&
                style.outlineStyle !== "none" &&
                style.outlineColor !== "rgba(0, 0, 0, 0)"
            );
        });
        add("focus-visible", ring ? "pass" : "needs_review", "send");
    } else {
        for (const id of ["tab-order", "escape-focus", "focus-visible"])
            add(id, "unavailable");
    }
    const states = await page.evaluate(() => {
        const invalid = Array.from(
            document.querySelectorAll('[aria-invalid="true"]'),
        );
        const associated = invalid.every((el) =>
            ["aria-errormessage", "aria-describedby"].some((attr) =>
                (el.getAttribute(attr) || "")
                    .split(/\s+/)
                    .some((id) =>
                        document.getElementById(id)?.textContent.trim(),
                    ),
            ),
        );
        const feedback = Array.from(
            document.querySelectorAll(
                '[data-testid="reply"],[data-testid="error"]',
            ),
        );
        const announced = feedback.every((el) =>
            el.closest(
                '[role="status"],[role="alert"],[aria-live="polite"],[aria-live="assertive"]',
            ),
        );
        return [
            !invalid.length ? "inapplicable" : associated ? "pass" : "fail",
            !feedback.length
                ? "inapplicable"
                : announced
                  ? "pass"
                  : "needs_review",
            invalid.length === 1 &&
            invalid[0].matches('[data-testid="composer"]')
                ? "composer"
                : "document",
        ];
    });
    add("error-association", states[0], states[2]);
    add("live-feedback", states[1], "feedback");
    add("dialog-focus", modal, "dialog");
    return { engine: axe.version, checks };
};
