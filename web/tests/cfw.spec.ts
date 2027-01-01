import {
    test,
    expect,
    type Page,
    type APIRequestContext,
} from "@playwright/test";

async function manualReview(page: Page) {
    if (process.env.CFW_MANUAL_REVIEW !== "1") return;
    test.setTimeout(0);
    await page.pause();
}

async function open(page: Page, token: string, name = "CFW Agent") {
    await page.goto("/ai/");
    await page.getByRole("button", { name: "Connect", exact: true }).click();
    await page.getByLabel("Access token").fill(token);
    await page.getByLabel("Access token").press("Enter");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: "Agent Management" }).click();
    await page
        .locator(".agent-grid article")
        .filter({ hasText: name })
        .getByText("View details")
        .click();
    await page
        .getByRole("button", { name: "Project policy", exact: true })
        .click();
    await page.getByLabel("policy.read").check();
}

test("CFW independent review and session boundary", async ({
    page,
    browser,
    request,
}) => {
    const headers = { Authorization: "Bearer " + process.env.TEST_ACCESS };
    const post = async (path: string, data: object) =>
        request.post("/api/ai-agent/" + path, { headers, data });
    const session = async (agent_id: string) =>
        (await (await post("sessions", { agent_id })).json()).session_id;
    const old = await session("cfw");
    const fleet = await session("fleat");
    const general = await session("general");
    await open(page, process.env.TEST_ACCESS!);
    await page.getByText("Propose policy").click();
    const id = page.getByLabel("Decision ID");
    await expect(id).toHaveValue(/^[0-9a-f]{32}$/);
    const reviewer = await browser.newPage();
    await open(reviewer, process.env.TEST_REVIEWER!);
    await reviewer.getByLabel("Decision ID").fill(await id.inputValue());
    await reviewer.getByText("Approve policy").click();
    await expect(reviewer.getByText(/Approved for the proposer/)).toBeVisible();
    await reviewer.close();
    await page.getByText("Activate policy").click();
    await expect(
        page.getByText("Policy revision 1", { exact: true }),
    ).toBeVisible();
    const send = (session_id: string) =>
        post("chat", { session_id, message: "Project status" });
    expect((await send(old)).status()).toBe(403);
    for (const sid of [fleet, await session("cfw")])
        expect((await send(sid)).status()).toBe(200);
    expect(
        (
            await request.get("/api/ai-agent/sessions/" + general, { headers })
        ).status(),
    ).toBe(200);
});

async function prepare(
    request: APIRequestContext,
    project: string,
    category: string,
    content: string,
    extraSkills: Record<string, string[]> = {},
    extraActions: string[] = [],
) {
    const auth = (review = false) => ({
        Authorization:
            "Bearer " +
            (review ? process.env.TEST_REVIEWER : process.env.TEST_ACCESS),
    });
    const root = "/api/ai-agent";
    const uploaded = await request.post(root + "/documents", {
        headers: auth(),
        multipart: {
            file: {
                name: project + ".md",
                mimeType: "text/markdown",
                buffer: Buffer.from(content),
            },
        },
    });
    expect(uploaded.ok()).toBeTruthy();
    const doc = await uploaded.json();
    const manage = async () =>
        (
            await (
                await request.get(root + "/agents/management", {
                    headers: auth(),
                })
            ).json()
        ).user;
    const profile = (await manage()).find(
        (a: { id: string }) => a.id === "cfw",
    ).profile;
    const created = await request.post(root + "/agents", {
        headers: auth(),
        data: {
            revision: 0,
            enabled: true,
            profile: {
                ...profile,
                skills: { ...profile.skills, ...extraSkills },
                id: project,
                name: project,
                documents: [doc.document_id],
            },
        },
    });
    expect(created.ok()).toBeTruthy();
    const version = (await manage()).find(
        (a: { id: string }) => a.id === project,
    ).version;
    const path = root + "/agents/" + project + "/expert/";
    async function change(op: string, data: object, method = "POST") {
        let decision_id;
        for (const intent of ["propose", "approve", "apply"]) {
            const response = await request.fetch(path + op, {
                method,
                headers: {
                    ...auth(intent === "approve"),
                    "Idempotency-Key": crypto.randomUUID(),
                },
                data: {
                    configuration_version: version,
                    expected_revision: 0,
                    ...data,
                    intent,
                    decision_id,
                },
            });
            expect(response.status(), await response.text()).toBe(200);
            decision_id = (await response.json()).result.decision_id;
        }
    }
    await change(
        "policy",
        {
            actions: [
                "policy.read",
                ...extraActions,
                "sources.publish",
                "sources.search",
                "terms.publish",
                "terms.read",
                "architecture.read",
                "architecture.propose",
            ],
        },
        "PUT",
    );
    await change("sources", {
        document_id: doc.document_id,
        document_revision: doc.revision,
        category,
        audience: "owner",
        authority: "Synthetic owner",
        expires_at: "2099-01-01T00:00:00Z",
    });
    return { change, doc, version };
}

test("CFW reviewed evidence and withdrawal", async ({ page, request }) => {
    const { change, doc } = await prepare(
        request,
        "cfw_evidence",
        "overview",
        "SYN-42 uses synthetic transport.",
    );
    await open(page, process.env.TEST_ACCESS!, "cfw_evidence");
    await page.getByText("Check assignments").click();
    await expect(
        page.getByText(/cfw_evidence.md · Revision 1 · Approved/),
    ).toBeVisible();
    await page.getByLabel("Search reviewed evidence").fill("SYN-42");
    await page.getByText("Find evidence").click();
    const panel = page.getByRole("region", { name: "Project evidence" });
    await expect(panel.getByText(/synthetic transport/)).toBeVisible();
    await change(
        "sources/" + doc.document_id,
        { expected_revision: 1 },
        "DELETE",
    );
    await page.getByText("Find evidence").click();
    await expect(panel.getByText("No current approved evidence")).toBeVisible();
    await expect(panel.getByText(/synthetic transport/)).toHaveCount(0);
});

test("CFW ambiguous acronym needs a domain", async ({ page, request }) => {
    const { change, doc } = await prepare(
        request,
        "cfw_terms",
        "glossary",
        "Synthetic transport. Synthetic approval.",
    );
    for (const [namespace, canonical] of [
        ["network", "transport"],
        ["review", "approval"],
    ]) {
        await change(
            "terms/" + namespace,
            {
                namespace,
                canonical,
                aliases: ["SYN"],
                definition: "Synthetic " + canonical + ".",
                unit: "ms",
                source: {
                    document_id: doc.document_id,
                    binding_revision: 1,
                    ordinal: 0,
                },
            },
            "PUT",
        );
    }
    await open(page, process.env.TEST_ACCESS!, "cfw_terms");
    const panel = page.getByRole("region", { name: "Project terms" });
    await panel.getByLabel("Term or abbreviation").fill("SYN");
    await panel.getByText("Resolve term").click();
    await expect(
        panel.getByText("Choose a domain to resolve this term."),
    ).toBeVisible();
    await panel.getByRole("button", { name: "network" }).click();
    await expect(panel.getByText("Synthetic transport.")).toBeVisible();
    await expect(panel.getByText(/cfw_terms.md/)).toBeVisible();
    await expect(panel.getByText("Synthetic approval.")).toHaveCount(0);
    await page.getByLabel("Search reviewed evidence").fill("SYN");
    await page.getByText("Find evidence").click();
    await expect(
        page.getByText(/Choose a domain in Project terms/),
    ).toBeVisible();
    await page.getByLabel("Domain for search").fill("network");
    await page.getByText("Find evidence").click();
    await expect(page.getByText(/Matched transport/)).toBeVisible();
});

test("CFW component chain and cited design decision", async ({
    page,
    request,
}) => {
    const { change, doc } = await prepare(
        request,
        "cfw_map",
        "architecture",
        "Show reports. Fetch data. Save records. Avoid duplicate reads.",
    );
    await change("components/proposals", {
        document_id: doc.document_id,
        binding_revision: 1,
        nodes: [
            ["client", "client", "Show reports."],
            ["api", "service", "Fetch data."],
            ["db", "store", "Save records."],
        ].map(([id, kind, responsibility]) => ({
            id,
            kind,
            responsibility,
            ordinal: 0,
        })),
        edges: [
            ["client", "api", "calls"],
            ["api", "db", "reads"],
        ].map(([origin, target, relation]) => ({
            origin,
            target,
            relation,
            rationale: "Avoid duplicate reads.",
            ordinal: 0,
        })),
    });
    await open(page, process.env.TEST_ACCESS!, "cfw_map");
    const panel = page.getByRole("region", { name: "Project architecture" });
    await panel.getByText("Load components").press("Enter");
    await panel.getByRole("button", { name: /^client ·/ }).press("Enter");
    await expect(panel.getByText("client calls api")).toBeVisible();
    await expect(panel.getByText("api reads db")).toBeVisible();
    await expect(panel.getByText("Owner · Unknown")).toHaveCount(3);
    await panel
        .getByRole("link", { name: "Source chunk 0" })
        .first()
        .press("Enter");
    await expect(panel.locator("blockquote")).toBeFocused();
    await expect(panel.locator("blockquote")).toContainText(
        "Avoid duplicate reads.",
    );
    await panel.getByLabel("Relationship depth").selectOption("1");
    await panel.getByRole("button", { name: /^client ·/ }).click();
    await expect(
        panel.getByText("Traversal limit reached.", { exact: false }),
    ).toBeVisible();
    await expect(panel.getByText("api reads db")).toHaveCount(0);
});

test("CFW Git comparison and restricted history", async ({ page, request }) => {
    const { version } = await prepare(
        request,
        "cfw_git",
        "overview",
        "Synthetic Git project.",
        { git: ["git_file_read", "git_commit_history", "git_diff_analysis"] },
        ["repository.read"],
    );
    const root = "/api/ai-agent/agents/cfw_git";
    const saved = await request.post(root + "/git/repositories/save", {
        headers: { Authorization: "Bearer " + process.env.TEST_ACCESS },
        data: {
            provider: "local",
            name: "demo",
            locator: "demo",
            refs: ["main", "baseline"],
            paths: ["*"],
            subjects: ["browser"],
            options: ["history", "source"],
            branch: "main",
        },
    });
    expect(saved.status(), await saved.text()).toBe(200);
    const { repository_id, sha } = await saved.json();
    await open(page, process.env.TEST_ACCESS!, "cfw_git");
    const panel = page.getByRole("region", { name: "Repository evidence" });
    await panel.getByText("Load assigned repositories").click();
    await panel.getByLabel("Read operation").selectOption("compare");
    await panel.getByLabel("Base ref").selectOption("baseline");
    await panel.getByLabel("File path").fill("demo.py");
    await panel.getByText("Refresh commit").click();
    await expect(panel.getByText("added · demo.py")).toBeVisible();
    await expect(panel.getByText(sha, { exact: true })).toBeVisible();
    await panel.getByText("Verify pinned commit").click();
    await panel.getByRole("link", { name: "Native history" }).click();
    await panel.getByText("View Git result").click();
    await expect(panel.locator(".git-result li").first()).toBeVisible();
    await page.getByText("← User Agents").click();
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "FLeaT Agent" })
        .getByText("View details")
        .click();
    await expect(panel).toHaveCount(0);
    const denied = await request.post(root + "/expert/repository/evidence", {
        headers: { Authorization: "Bearer " + process.env.TEST_READER },
        data: {
            configuration_version: version,
            repository_id,
            operation: "history",
            path: "demo.py",
            ref: "main",
            commit: sha,
        },
    });
    expect(denied.status()).toBe(403);
    expect(await denied.text()).not.toContain("demo.py");
});

test("CFW frozen requirements and named reviewer access", async ({
    page,
    browser,
    request,
}) => {
    const project = "cfw_requirements";
    const root = "/api/ai-agent/agents/" + project + "/requirements";
    const headers = (review = false) => ({
        Authorization:
            "Bearer " +
            (review ? process.env.TEST_REVIEWER : process.env.TEST_ACCESS),
        "Idempotency-Key": crypto.randomUUID(),
    });
    async function send(
        path: string,
        data: object,
        method = "POST",
        review = false,
    ) {
        const response = await request.fetch(root + path, {
            method,
            data,
            headers: headers(review),
        });
        expect(
            response.ok(),
            path + " " + (await response.text()),
        ).toBeTruthy();
        return response.json();
    }
    await send(
        "/profile",
        {
            expected_revision: 0,
            policy: {
                glossary: { Latency: "Response time" },
                stakeholders: {
                    browser: {
                        role: "owner",
                        responsibility: "Decide release",
                    },
                    reviewer: {
                        role: "reviewer",
                        responsibility: "Check units",
                    },
                },
                decision_owner: "browser",
                review_roles: ["reviewer"],
                mandatory_fields: ["actor", "outcome"],
                id_format: "REQ-####",
            },
        },
        "PUT",
    );
    const upload = await request.post(root + "/sources", {
        headers: headers(),
        multipart: {
            file: {
                name: "selected.txt",
                mimeType: "text/plain",
                buffer: Buffer.from(
                    "The server shall respond within 200 ms.\nThe server shall return an error when authentication fails.",
                ),
            },
            approved: "true",
            expected_revision: "0",
            profile_revision: "1",
        },
    });
    expect(upload.status(), await upload.text()).toBe(201);
    const ext = await send(
        "/sources/" + (await upload.json()).source_id + "/extract",
        { source_revision: 1, profile_revision: 1 },
    );
    const members = ext.blocks.map((b: { requirement_ids: string[] }) => ({
        requirement_id: b.requirement_ids[0],
        revision: 1,
    }));
    const packet = await send("/specifications", {
        members,
        profile_revision: 1,
        reviewer: "reviewer",
        goal: "Reliable sign-in",
        scope: "Client API",
    });
    const ref = {
        packet: packet.record_id,
        digest: packet.digest,
        profile_revision: 1,
    };
    const decision = await send(
        "/reviews",
        { ...ref, outcome: "approve", rationale: "Reviewed evidence" },
        "POST",
        true,
    );
    await send("/baselines", {
        ...ref,
        approval: decision.record_id,
        name: "release-one",
    });
    await send("/links", {
        source: members[0],
        profile_revision: 1,
        relation: "commit",
        artifact: "code",
        digest: "a".repeat(64),
        rationale: "Verified code",
    });
    for (const artifact of ["timeout", "retry", "slow", "old"])
        await send("/links", {
            source: members[0],
            profile_revision: 1,
            relation: ["timeout", "retry"].includes(artifact) ? "case" : "run",
            artifact,
            digest: "a".repeat(64),
            rationale: "Checked receipt",
        });
    const other = await browser.newPage();
    async function inspect(tab: Page, review: boolean) {
        await open(
            tab,
            review ? process.env.TEST_REVIEWER! : process.env.TEST_ACCESS!,
            project,
        );
        const summary = tab.getByRole("region", { name: "Project workspace" });
        await expect(summary).toContainText("Overview ready");
        const panel = tab.getByRole("region", { name: "Requirement evidence" });
        await panel.getByText("Load active profile").click();
        await expect(
            panel.getByText(review ? "Reviewer only" : "Owner", {
                exact: true,
            }),
        ).toBeVisible();
        const records = await panel
            .locator("select")
            .first()
            .locator("option")
            .count();
        await expect(summary).toContainText(records + " baselines and packets");
        await expect(panel.locator("option:checked").first()).toContainText(
            review ? "Packet" : "Baseline",
        );
        await panel.getByText("Inspect evidence").click();
        await expect(panel).toContainText("Reviewed · approved");
        await expect(panel).toContainText("200 ms");
        await panel
            .getByText(/Verify native source/)
            .first()
            .click();
        await expect(panel).toContainText("Source verified");
        return panel;
    }
    const owner = await inspect(page, false);
    const matrix = owner.getByRole("region", { name: "Test coverage" });
    await matrix.getByLabel("Build digest").fill("sha256:" + "b".repeat(64));
    await matrix.getByLabel("Environment").fill("qa");
    await matrix.getByText("Check coverage").click();
    await expect(matrix).toContainText("0 / 2 reviewed cases passed");
    await expect(matrix).toContainText("timeout · failed");
    await expect(matrix).toContainText("retry · missing");
    await expect(matrix).toContainText("passed · different build");
    const plan = owner.getByRole("region", { name: "Verification plan" });
    const pin = JSON.parse(process.env.TEST_CFW_PIN!);
    await plan.getByLabel("Target build").fill("sha256:" + "b".repeat(64));
    await plan.getByLabel("Target environment").fill("qa");
    await plan.getByText("Optional Git evidence").click();
    await plan.getByLabel("Repository ID").fill(pin.repository_id);
    await plan.getByLabel("Pinned SHA").fill(pin.commit);
    await plan.getByLabel("Source path").fill("demo.py");
    for (const mode of ["cancel", "qa", "offline"]) {
        if (mode === "offline")
            await plan.getByLabel("Target environment").fill(mode);
        await plan.getByText("Preview plan").click();
        await expect(plan).toContainText("git · queued");
        if (mode === "cancel") {
            await plan.getByText("Cancel plan").click();
            await expect(plan).toContainText("git · cancelled");
            continue;
        }
        await plan.getByText("Confirm and execute").click();
        await expect(plan).toContainText("git · complete");
        await expect(plan).toContainText(pin.commit);
        await expect(plan).toContainText(
            mode === "qa" ? "timeout · failed" : "tests · unavailable",
        );
    }
    const activity = page.getByRole("region", {
        name: "Project activity report",
    });
    await activity
        .getByLabel("Plan build digest")
        .fill("sha256:" + "b".repeat(64));
    await activity.getByLabel("Requirement profile revision").fill("1");
    await activity.getByText("Load activity").click();
    await expect(activity).toContainText("6 tasks");
    await expect(activity).toContainText("7 attempts");
    await expect(activity).toContainText("1 retry");
    await expect(activity).toContainText("unavailable 2");
    await expect(activity).toContainText("Known tokens 0");
    const reviewer = await inspect(other, true);
    await manualReview(page);
    const trace = owner.getByRole("region", { name: "Lifecycle trace" });
    const review = reviewer.getByRole("region", { name: "Lifecycle trace" });
    for (const tab of [trace, review]) {
        await tab.getByLabel("Source key").fill("code");
        await tab.getByLabel("Target key").fill("image");
        await tab.getByLabel("Rationale").fill("Verified release");
        await tab.getByText("Resolve pins").click();
        await expect(tab.getByText("Endpoint evidence")).toBeVisible();
    }
    await trace.getByText("Propose link").click();
    await expect(trace).toContainText("Proposal submitted");
    await review
        .getByLabel("Link decision ID")
        .fill(await trace.getByLabel("Link decision ID").inputValue());
    await review.getByText("Approve link").click();
    await expect(review).toContainText("Decision approved");
    await trace.getByText("Apply link").click();
    await expect(trace).toContainText("Decision applied");
    await trace.getByLabel("Build digest").fill("sha256:" + "b".repeat(64));
    await trace.getByLabel("Environment").fill("qa");
    await trace
        .getByLabel("Root")
        .fill("requirement/" + members[0].requirement_id);
    await trace.getByText("Query trace").click();
    await expect(trace).toContainText("Implementation 1/2");
    await trace.getByRole("button", { name: "build/image" }).click();
    await expect(trace.getByLabel("Direction")).toHaveValue("reverse");
    const links = trace.getByRole("table", {
        name: "Lifecycle evidence links",
    });
    await expect(links).toContainText("requirement/");
    await expect(links.getByRole("columnheader")).toHaveCount(3);
    const originalSize = page.viewportSize()!;
    await page.setViewportSize({ width: 360, height: 780 });
    expect(
        await links.evaluate(
            (el) => el.scrollWidth - el.parentElement!.clientWidth,
        ),
    ).toBeLessThanOrEqual(1);
    await page.setViewportSize(originalSize);
    const download = page.waitForEvent("download");
    await trace.getByText("Export JSON").click();
    expect((await download).suggestedFilename()).toBe("trace.json");
    await send(
        "/drafts/" + members[0].requirement_id,
        {
            profile_revision: 1,
            expected_revision: 1,
            wording: "The server shall respond within 300 ms.",
        },
        "PUT",
    );
    for (const panel of [owner, reviewer]) {
        await panel.getByText("Refresh evidence").click();
        await expect(panel).toContainText("Decision applies only");
        await expect(panel).toContainText("200 ms");
    }
    await plan.getByText("Refresh progress").click();
    await expect(plan).toContainText("requirements · stale");
    await expect(plan).toContainText("git · complete");
    await trace.getByLabel("Root").fill("");
    await trace.getByText("Query trace").click();
    await expect(trace).toContainText("Stale links excluded");
    await expect(owner).toContainText("300 ms");
    await expect(reviewer).not.toContainText("300 ms");
    // Hold a valid export until the requesting project is no longer mounted.
    let release!: () => void;
    const hold = new Promise<void>((resolve) => {
        release = resolve;
    });
    let ready!: () => void;
    const intercepted = new Promise<void>((resolve) => {
        ready = resolve;
    });
    const lateDownloads: string[] = [];
    page.on("download", (file) => lateDownloads.push(file.suggestedFilename()));
    await page.route("**/expert/trace/export", async (route) => {
        const response = await route.fetch();
        expect(response.ok()).toBeTruthy();
        ready();
        await hold;
        await route.fulfill({ response }).catch(() => {});
    });
    await trace.getByText("Export JSON").click();
    await intercepted;
    const cancelled = page.waitForEvent("requestfailed", (r) =>
        r.url().endsWith("/expert/trace/export"),
    );
    await page.getByText("← User Agents").click();
    release();
    await cancelled;
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "FLeaT Agent" })
        .getByText("View details")
        .click();
    await expect(trace).toHaveCount(0);
    expect(lateDownloads).toEqual([]);
    await other.close();
});

async function indexFixture(request: APIRequestContext, project: string) {
    const compare = project === "cfw_impact";
    const root = "/api/ai-agent/agents/" + project + "/git/repositories";
    const headers = { Authorization: "Bearer " + process.env.TEST_ACCESS };
    const saved = await request.post(root + "/save", {
        headers,
        data: {
            provider: "local",
            name: "demo",
            locator: "demo",
            refs: compare ? ["main", "baseline"] : ["main"],
            paths: ["*"],
            subjects: ["browser"],
            options: compare ? ["source", "history"] : ["source"],
            branch: "main",
        },
    });
    expect(saved.status(), await saved.text()).toBe(200);
    const { repository_id } = await saved.json();
    const index = await request.post(root + "/" + repository_id + "/index", {
        headers,
        data: { ref: "main" },
    });
    expect(index.status(), await index.text()).toBe(200);
}

test("CFW timeout change and regression candidate", async ({
    page,
    request,
}) => {
    const project = "cfw_impact";
    await prepare(
        request,
        project,
        "overview",
        "Timeout policy",
        {
            git: [
                "git_repository_index",
                "git_diff_analysis",
                "git_impact_analysis",
                "git_file_read",
            ],
        },
        ["repository.read", "impact.read"],
    );
    await indexFixture(request, project);
    await open(page, process.env.TEST_ACCESS!, project);
    await page.getByText("Load assigned repositories").click();
    const panel = page.getByRole("region", { name: "Change impact" });
    await panel.getByText("Estimate impact").click();
    await expect(panel).toContainText(
        "timeout.py → api.py → component.py → test_component.py",
    );
    await expect(panel).toContainText("No tests executed");
    await panel.getByText("Verify comparison").click();
    await expect(panel).toContainText("Review and rerun test_component.py");
});

test("CFW source chooser, consumer and conflicting design", async ({
    page,
    request,
}) => {
    const project = "cfw_code";
    const { doc, change } = await prepare(
        request,
        project,
        "architecture",
        "Calculate totals using legacyDemo.",
        {
            git: [
                "git_file_read",
                "git_symbol_search",
                "git_repository_index",
                "git_dependency_analysis",
            ],
        },
        ["repository.read", "code.read"],
    );
    await change("components/proposals", {
        document_id: doc.document_id,
        binding_revision: 1,
        nodes: [
            {
                id: "calculator",
                kind: "library",
                responsibility: "Calculate totals",
                interfaces: ["legacyDemo"],
                ordinal: 0,
            },
        ],
        edges: [],
    });
    await indexFixture(request, project);
    await open(page, process.env.TEST_ACCESS!, project);
    await page.getByText("Load assigned repositories").click();
    const panel = page.getByRole("region", { name: "Source navigation" });
    await panel.getByLabel("Symbol name").fill("demo");
    await panel.getByLabel("Compare component ID").fill("calculator");
    await panel.getByText("Explain source").click();
    await panel.getByText("Choose demo · demo.py:1").click();
    await expect(panel).toContainText(
        "Definition absent from declared interfaces",
    );
    await expect(panel).toContainText("legacyDemo");
    await expect(panel).toContainText("Static evidence");
    await panel.getByRole("button", { name: "client.py:2" }).click();
    await expect(panel.locator("pre")).toContainText("demo()");
});

test("CFW documented field differs from the mounted handler", async ({
    page,
    request,
}) => {
    const project = "cfw_api";
    await prepare(
        request,
        project,
        "api",
        JSON.stringify({
            operation_id: "chat",
            method: "POST",
            route: "/api/chat",
            authentication: "required",
            handler: "send",
            request: { message: "string" },
            response: { answer: "string" },
            status: 201,
        }),
        {
            git: [
                "git_file_read",
                "git_repository_tree",
                "git_repository_index",
            ],
            react_express: ["api_contract_review", "express_route_analysis"],
        },
        ["interfaces.read", "repository.read"],
    );
    await indexFixture(request, project);
    await open(page, process.env.TEST_ACCESS!, project);
    const panel = page.getByRole("region", { name: "API contracts" });
    await panel.getByText("Load contracts").click();
    await panel.getByLabel("Operation ID").fill("chat");
    await panel.getByText("Inspect operation").click();
    await expect(panel).toContainText("Documentation only.");
    await panel
        .getByRole("combobox", { name: "Implementation", exact: true })
        .selectOption({ label: "demo" });
    await panel.getByText("Inspect operation").click();
    await expect(panel).toContainText("response.answer missing");
    await expect(panel).toContainText("Static caller");
    await expect(panel).toContainText("Static handler");
    await expect(panel).not.toContainText("secret");
    await panel.getByText("Chat.tsx:4").click();
    await expect(panel.locator("pre")).toContainText("fetch(");
    await panel.getByText("server.js:9").click();
    await expect(panel).toContainText("router.post(");
});

test("CFW rerun requires matching promotion and deployment", async ({
    page,
}) => {
    await open(page, process.env.TEST_ACCESS!, "cfw_build");
    await page.getByText("Load assigned repositories").click();
    const panel = page.getByRole("region", { name: "Build evidence" });
    await panel.getByText("Load pipelines").click();
    await panel.getByLabel("Run ID").fill("retry");
    await panel.getByLabel("Environment").fill("qa");
    await panel.getByText("Inspect build").click();
    await expect(panel).toContainText("Build passed");
    await expect(panel).toContainText("Missing matching promotion");
    await expect(panel).toContainText("Deployment unconfirmed");
    await panel.getByLabel("Run ID").fill("first");
    await panel.getByText("Inspect build").click();
    await expect(panel).toContainText("Deployment passed");
});

test("CFW incident confidence falls with contrary evidence", async ({
    page,
}) => {
    await open(page, process.env.TEST_ACCESS!, "cfw_build");
    await page.getByText("Load assigned repositories").click();
    await page.getByText("Load pipelines").click();
    const panel = page.getByRole("region", { name: "Incident timeline" });
    await panel.getByLabel("Build digest").fill("sha256:" + "b".repeat(64));
    await panel.getByLabel("From").fill("2026-01-01T00:00:00Z");
    await panel.getByLabel("Through").fill("2026-01-01T00:20:00Z");
    await panel.getByText("Analyze incident").click();
    await expect(panel).toContainText("moderate confidence");
    await panel.getByLabel("Through").fill("2026-01-01T02:00:00Z");
    await panel.getByText("Analyze incident").click();
    await expect(panel).toContainText("low confidence");
    await expect(panel).toContainText("Root cause unconfirmed");
});

test("CFW lesson requires review and can be withdrawn", async ({
    page,
    browser,
}) => {
    await open(page, process.env.TEST_ACCESS!, "cfw_build");
    await page.getByText("Load assigned repositories").click();
    await page.getByText("Load pipelines").click();
    const panel = page.getByRole("region", { name: "Incident timeline" });
    await panel.getByLabel("Build digest").fill("sha256:" + "b".repeat(64));
    await panel.getByLabel("From").fill("2026-01-01T00:00:00Z");
    await panel.getByLabel("Through").fill("2026-01-01T02:00:00Z");
    const analyze = panel.getByText("Analyze incident");
    await analyze.click();
    const summary = "Compare retry counts.";
    await panel
        .getByLabel("Correction summary")
        .fill(summary + " token=private");
    await expect(panel).toContainText(summary + " [redacted]");
    await panel.getByLabel("Expires (UTC)").fill("2090-01-01T00:00");
    await panel.getByText("Propose correction").click();
    await expect(panel).toContainText("Correction submitted");
    const lessons = page.getByRole("region", { name: "Project lessons" });
    await lessons.getByText("Approved lessons").click();
    await expect(lessons).toContainText("No visible lessons");
    const reviewer = await browser.newPage();
    await open(reviewer, process.env.TEST_REVIEWER!, "cfw_build");
    await reviewer.getByText("Review queue", { exact: true }).click();
    await expect(
        reviewer.getByText(summary + " [redacted]", { exact: true }),
    ).toBeVisible();
    await reviewer.getByLabel("Lesson rationale").fill("Checked outage");
    await reviewer.getByText("Approve lesson", { exact: true }).click();
    await expect(reviewer.getByText("No visible lessons.")).toBeVisible();
    await reviewer.close();
    await analyze.click();
    await expect(panel).toContainText(summary);
    await lessons.getByText("Approved lessons").click();
    await lessons.getByLabel("Lesson rationale").fill("Resolved");
    await lessons.getByText("Withdraw lesson").click();
    await expect(lessons).toContainText("No visible lessons");
    await lessons.getByText("Decision history").click();
    await expect(lessons).toContainText("withdraw Resolved");
    await analyze.click();
    await expect(panel).toContainText("Root cause unconfirmed");
    await expect(panel).not.toContainText(summary);
});

test("CFW journey distinguishes static state from measured viewports", async ({
    page,
}) => {
    await open(page, process.env.TEST_ACCESS!, "cfw_journey");
    await page.getByText("Load assigned repositories").click();
    const panel = page.getByRole("region", { name: "UI journey" });
    await panel.getByLabel("React component").fill("Chat");
    await panel.getByLabel("Build digest").fill("sha256:" + "b".repeat(64));
    await panel.getByLabel("Inspection ID").fill(process.env.TEST_CFW_LAYOUT!);
    await panel.getByText("Trace journey").click();
    await expect(panel).toContainText("Mounted POST /api/chat");
    await expect(panel).toContainText("Possible state update · answer");
    await expect(panel).toContainText("320 × 900");
    await expect(panel).toContainText("1440 × 900");
    await panel.getByLabel("Inspection ID").fill(process.env.TEST_CFW_AUDIT!);
    await panel.getByText("Trace journey").click();
    await expect(panel).toContainText("button-name");
    await expect(panel).toContainText("Manual keyboard");
    await expect(panel.locator("img")).toHaveCount(0);
});

test("CFW dashboard matches native permissions for each account", async ({
    request,
}) => {
    for (const token of [
        process.env.TEST_ACCESS,
        process.env.TEST_REVIEWER,
        process.env.TEST_READER,
    ]) {
        const headers = { Authorization: "Bearer " + token };
        const agents = await request.get("/api/ai-agent/agents/management", {
            headers,
        });
        const agent = (await agents.json()).user.find(
            (a: { id: string }) => a.id === "cfw_build",
        );
        if (!agent?.selectable) {
            const denied = await request.get(
                "/api/ai-agent/agents/cfw_build/expert/overview?configuration_version=" +
                    "a".repeat(64),
                { headers },
            );
            expect(denied.status()).toBe(403);
            continue;
        }
        const root = "/api/ai-agent/agents/cfw_build/";
        const config = "?configuration_version=" + agent.version;
        const get = async (path: string) => {
            const response = await request.get(root + path, { headers });
            expect(response.ok(), path + " " + response.status()).toBeTruthy();
            return response.json();
        };
        const { result } = await get("expert/overview" + config);
        const sources = await get("expert/sources" + config);
        const repos = await get("git/repositories");
        const lessons = await get("expert/lessons" + config);
        const counts = Object.fromEntries(
            result.items.map((card: { panel: string; count: number }) => [
                card.panel,
                card.count,
            ]),
        );
        expect(counts).toEqual({
            knowledge: sources.result.items.filter(
                (d: { active: boolean }) => d.active,
            ).length,
            repository: repos.items.filter((r: { grants: string[] }) =>
                r.grants.includes("git_file_read"),
            ).length,
            lessons: lessons.result.items.length,
        });
        expect(result.capabilities.admin).toBe(
            token === process.env.TEST_ACCESS,
        );
    }
});

test("CFW dashboard keyboard, retry, denial and delayed project switch", async ({
    page,
}) => {
    await page.addInitScript({ path: "node_modules/axe-core/axe.min.js" });
    const pattern = "**/expert/overview?*";
    await page.route(pattern, (route) => route.abort(), { times: 1 });
    await open(page, process.env.TEST_ACCESS!, "cfw_build");
    const workspace = page.getByRole("region", { name: "Project workspace" });
    await expect(workspace).toContainText("Overview unavailable");
    await workspace.getByRole("button", { name: "Retry overview" }).focus();
    await page.keyboard.press("Enter");
    await expect(workspace).toContainText("Overview ready");
    await expect(workspace).toContainText("Builds");
    const refresh = workspace.getByRole("button", { name: "Refresh overview" });
    await expect(refresh).toBeFocused();
    const refreshed = page.waitForResponse(pattern);
    await page.keyboard.press("Enter");
    await refreshed;
    await expect(refresh).toBeFocused();
    await manualReview(page);
    await page.setViewportSize({ width: 360, height: 780 });
    expect(
        await workspace.evaluate((el) => el.scrollWidth - el.clientWidth),
    ).toBeLessThanOrEqual(1);
    expect(
        await workspace.evaluate(async (el) =>
            (await (window as any).axe.run(el)).violations.map(
                (v: any) => v.id,
            ),
        ),
    ).toEqual([]);
    await workspace.getByRole("link", { name: "Repository" }).focus();
    await page.keyboard.press("Enter");
    await expect(
        page.getByRole("region", { name: "Repository evidence" }),
    ).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByText("Load assigned repositories")).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByText("Load pipelines")).toBeVisible();
    await page.route(
        pattern,
        (route) =>
            route.fulfill({
                status: 403,
                json: { error: { code: "agent_denied" } },
            }),
        { times: 1 },
    );
    await workspace.getByText("Refresh overview").click();
    await expect(workspace).toHaveCount(0);
    await expect(
        page.getByRole("button", { name: "Project policy", exact: true }),
    ).toBeFocused();
    await expect(page.getByText("Load pipelines")).toHaveCount(0);
    let release!: () => void;
    const hold = new Promise<void>((resolve) => {
        release = resolve;
    });
    await page.route(pattern, async (route) => {
        const response = await route.fetch();
        await hold;
        await route.fulfill({ response }).catch(() => {});
    });
    const pending = page.waitForRequest(pattern);
    await page
        .getByRole("button", { name: "Project policy", exact: true })
        .click();
    await pending;
    await expect(workspace).toContainText("Loading overview");
    await page.getByText("← User Agents").click();
    await page
        .locator(".agent-grid article")
        .filter({ hasText: "FLeaT Agent" })
        .getByText("View details")
        .click();
    release();
    await page
        .getByRole("button", { name: "Project policy", exact: true })
        .click();
    await expect(page.getByText("Refresh project policy")).toBeVisible();
    await expect(workspace).toHaveCount(0);
    await expect(page.getByText("Load pipelines")).toHaveCount(0);
    await page.getByText("← User Agents").click();
    await expect(
        page.getByText("Project overview", { exact: true }),
    ).toHaveCount(0);
});

test("CFW personal report reconciles drill-down and refuses revoked export", async ({
    page,
    request,
}) => {
    const name = "cfw_metrics";
    const headers = { Authorization: "Bearer " + process.env.TEST_ACCESS };
    const root = "/api/ai-agent";
    const sid = await request.post(root + "/sessions", {
        headers,
        data: { agent_id: name },
    });
    const chat = await request.post(root + "/chat", {
        headers,
        data: {
            session_id: (await sid.json()).session_id,
            message: "REPORT-CANARY-993",
        },
    });
    expect(chat.status()).toBe(200);
    const report = page.getByRole("region", {
        name: "Project activity report",
    });
    async function load() {
        if (page.url().startsWith("http"))
            await page.evaluate(() => sessionStorage.clear());
        await open(page, process.env.TEST_ACCESS!, name);
        const result = page.waitForResponse("**/expert/reports/query");
        await report.getByText("Load activity").click();
        const response = await result;
        expect(await response.text()).not.toContain("REPORT-CANARY");
        const { result: data } = await response.json();
        await expect(report).toContainText("1 of 1 workflows completed");
        await report.getByText("Slowest retained requests").click();
        return data;
    }
    const first = await load();
    await report.getByText("Flask Requests").first().click();
    await expect(
        page.getByText("Request · " + first.links[0].request),
    ).toBeVisible();
    await load();
    await report.getByText("Token detail").first().click();
    await expect(page.getByText("Prompt token analysis")).toBeVisible();
    await expect(
        page.getByText("REPORT-CANARY-993", { exact: true }).first(),
    ).toBeVisible();
    await load();
    await report.getByLabel("Approved evaluation ID").fill("0".repeat(32));
    await report.getByText("Compare builds").click();
    await expect(
        report.getByRole("table", { name: "Paired evaluation" }),
    ).toContainText("Recall 0.50");
    await expect(report).toContainText("observations missing");
    await expect(report).toContainText("failed isolation");
    const data = await load();
    const download = page.waitForEvent("download");
    await report.getByText("Export aggregates").click();
    expect((await download).suggestedFilename()).toBe("project-activity.json");
    const policy = root + "/agents/" + name + "/expert/policy";
    let decision_id;
    for (const intent of ["propose", "approve", "apply"]) {
        const res = await request.put(policy, {
            headers: {
                Authorization:
                    "Bearer " +
                    (intent === "approve"
                        ? process.env.TEST_REVIEWER
                        : process.env.TEST_ACCESS),
                "Idempotency-Key": crypto.randomUUID(),
            },
            data: {
                intent,
                decision_id,
                actions: ["policy.read"],
                expected_revision: 1,
                configuration_version: data.filters.configuration_version,
            },
        });
        expect(res.status()).toBe(200);
        decision_id = (await res.json()).result.decision_id;
    }
    const denied = page.waitForResponse("**/reports/export");
    await report.getByText("Export aggregates").click();
    expect((await denied).status()).toBe(403);
    await expect(report).toHaveCount(0);
});
