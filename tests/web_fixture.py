"""Launch the built UI on loopback inside the disposable RAG project."""

import json
import os
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

from werkzeug.serving import make_server

from app import app
from services.ai_agent.limits import RateLimit
from services.ai_agent.run_website_crawl import serve
from tests import cfw_web
from tests.test_ai_web_profile import CLIENT, SERVER
from tests.test_cfw_impact import FILES
from tests.test_git_agent import fixture


def indexed_target(directory, project, files):
    root = Path(directory)
    target = fixture(root, "browser")
    for name, body in files.items():
        (root / name).write_text(body)
    for args in (["add", "."], ["commit", "-qm", "indexed source"]):
        subprocess.run(
            ["git", "-c", "user.email=a@example.com", "-c", "user.name=A", *args],
            cwd=root,
            check=True,
        )
    return dict(target, project=project)


def main():
    temp = TemporaryDirectory()
    code = TemporaryDirectory()
    interfaces = TemporaryDirectory()
    journey = TemporaryDirectory()
    impact = TemporaryDirectory()
    comparison = indexed_target(impact.name, "cfw_impact", FILES)
    comparison["refs"].append("baseline")
    (Path(impact.name) / "timeout.py").write_text("TIMEOUT = 300\n")
    for args in (["branch", "baseline"], ["commit", "-qam", "change timeout"]):
        subprocess.run(
            ["git", "-c", "user.email=a@example.com", "-c", "user.name=A", *args],
            cwd=impact.name,
            check=True,
        )

    target = fixture(Path(temp.name), "browser")
    (Path(temp.name) / "demo.py").write_text("def demo(): return 42\n")
    target["refs"].append("baseline")
    for args in (["branch", "baseline"], ["add", "demo.py"], ["commit", "-qm", "source"]):
        subprocess.run(
            ["git", "-c", "user.email=a@example.com", "-c", "user.name=A", *args],
            cwd=temp.name,
            check=True,
        )
    os.environ["AI_GIT_TARGETS"] = json.dumps(
        [
            target,
            dict(target, project="cfw_git"),
            comparison,
            dict(target, project="cfw_build"),
            dict(target, project="cfw_requirements", subjects=["browser", "reviewer"]),
            indexed_target(journey.name, "cfw_journey", {"Chat.tsx": CLIENT, "server.js": SERVER}),
            indexed_target(interfaces.name, "cfw_api", {"Chat.tsx": CLIENT, "server.js": SERVER}),
            indexed_target(
                code.name,
                "cfw_code",
                {
                    "demo.py": "def demo(): return 42\n",
                    "other.py": "def demo(): return 24\n",
                    "client.py": "from demo import demo\ndemo()\n",
                },
            ),
            dict(
                target,
                project="fleat",
                refs=[*target["refs"], "agent/browser"],
                writers=["browser"],
                writes=["git_branch_create"],
                writable_refs=["agent/browser"],
            ),
        ]
    )
    users = {name: secrets.token_hex(24) for name in ("browser", "reader", "reviewer")}
    app.config.update(
        AI_AGENT_USER_TOKENS=json.dumps(users),
        AI_AGENT_TOKEN="",
        AI_AGENT_TOOL_PERMISSIONS="",
        AI_AGENT_ADMINS="browser",
        AI_KB_WEBSITE="1",
        AI_RESEARCH_URL_ROOTS="https://docs.example.org/manual/",
        AI_CONFLUENCE_SITE="https://example.atlassian.net",
        AI_CONFLUENCE_CLOUD_ID="12345678-1234-1234-1234-123456789012",
        AI_CONFLUENCE_SPACES="42",
        AI_CONFLUENCE_TOKENS=json.dumps({"browser": secrets.token_hex(24)}),
        AI_SHAREPOINT_LIBRARY="https://example.sharepoint.com/sites/demo/Shared Documents",
        AI_SHAREPOINT_TOKENS=json.dumps({"browser": secrets.token_hex(24)}),
        AI_SCHEDULED_SUBJECTS="browser",
        AI_AGENT_APPROVERS="browser,reviewer",
        BMF_OPTIONS={},
    )
    scale_pages = {}
    if os.getenv("RUN_KB_SCALE"):
        from tests.test_website_crawl_scale import EXPECTED, INDEX, ROOT, corpus, sitemap

        app.config.update(AI_RESEARCH_URL_ROOTS=ROOT, AI_KB_INDEX_URLS=INDEX)
        scale_pages = corpus()
        scale_pages[INDEX] = sitemap(EXPECTED)
    if os.getenv("RUN_KB_POLICY"):
        app.config.update(AI_KB_POLICY="managed", AI_KB_POLICY_ADMINS="reviewer")
    if os.getenv("RUN_REQUIREMENT_WORKSPACE"):
        from services.ai_agent.agents import registry
        from services.ai_agent.agents.system import requirement

        profiles = []
        for agent in (registry.CFW, registry.FLEAT):
            profile = agent.model_dump(mode="json")
            profile["skills"]["requirement"] = sorted(requirement.SKILLS)
            profiles.append(profile)
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)
    # The full suite drives many independent sessions through one test account.
    app.extensions["ai_limit"] = RateLimit(600)
    seeds = (
        cfw_web.journeys(users)
        if os.getenv("AI_WEB_GREP") == "CFW" or not os.getenv("AI_WEB_GREP")
        else {}
    )
    from unittest.mock import patch

    from services.ai_agent.agents import project_tests

    read = project_tests.read

    def test_service(ctx, query, *args):
        if ctx.agent.id == "cfw_requirements" and query.environment == "offline":
            raise TimeoutError
        return read(ctx, query, *args)

    calls = 0

    def publisher(url, kind):
        if scale_pages:
            return scale_pages[url]
        if url.endswith("/docs/landing/"):
            return "".join(
                f'<a href="../{slug}">{slug}</a>'
                for slug in ["catalog", "templates", "techdocs", "guide", "setup", "next/"]
            ).encode()
        if "/manual/docs/" in url:
            return f"<h1>Website fixture {url}</h1>".encode()
        if url.endswith("/tree/"):
            return b'<p>Tree index</p><a href="first">First</a><a href="second">Second</a>'
        if url.endswith("/tree/first"):
            return b"<p>First branch</p>"
        if url.endswith("/tree/second"):
            Event().wait(4)
            return b"<p>Second branch</p>"
        if url.endswith("/manual/"):
            return b'<a href="start">Guide</a><a href="/other/file.txt">Other</a>'
        if url.endswith(("/managed", "/pending")):
            return b"<p>Juniper managed manual</p>"
        if url.endswith("/slow"):
            # Hold the first confirmation long enough to observe a reconnect and cancel.
            nonlocal calls
            calls += 1
            if calls == 2:
                Event().wait(4)
            return b"<p>Slow synthetic manual</p>"
        return b"<p>Orchid public manual</p>"

    with (
        patch.object(project_tests, "read", test_service),
        patch(
            "services.ai_agent.storage.sharepoint.download", return_value=b"Orchid file procedures"
        ),
        patch(
            "services.ai_agent.storage.confluence.request_page",
            return_value={
                "id": "123",
                "spaceId": "42",
                "status": "current",
                "title": "Orchid wiki",
                "_links": {"base": "https://example.atlassian.net/wiki"},
                "version": {"number": 7},
                "body": {"storage": {"value": "<p>Orchid wiki procedures</p>"}},
            },
        ),
        patch(
            "services.ai_agent.storage.research_urls.fetch",
            side_effect=publisher,
        ),
        make_server("127.0.0.1", 0, app, threaded=True) as server,
    ):
        thread = Thread(target=server.serve_forever)
        thread.start()
        stop = Event()
        imports = Thread(target=serve, args=(app, stop))
        imports.start()
        try:
            subprocess.run(
                ["npm", "test"]
                + (["--", "--grep", os.environ["AI_WEB_GREP"]] if os.getenv("AI_WEB_GREP") else []),
                cwd="web",
                env={
                    **os.environ,
                    **seeds,
                    "TEST_ORIGIN": f"http://127.0.0.1:{server.server_port}",
                    "TEST_ACCESS": users["browser"],
                    "TEST_READER": users["reader"],
                    "TEST_REVIEWER": users["reviewer"],
                },
                check=True,
            )
        finally:
            stop.set()
            imports.join()
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
