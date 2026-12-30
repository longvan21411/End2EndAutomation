"""Launch the built UI on loopback inside the disposable RAG project."""

import json
import os
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from werkzeug.serving import make_server

from app import app
from services.ai_agent.limits import RateLimit
from tests.test_git_agent import fixture


def main():
    temp = TemporaryDirectory()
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
    users = {name: secrets.token_hex(24) for name in ("browser", "reader")}
    app.config.update(
        AI_AGENT_USER_TOKENS=json.dumps(users),
        AI_AGENT_TOKEN="",
        AI_AGENT_TOOL_PERMISSIONS="",
        AI_AGENT_ADMINS="browser",
        AI_SCHEDULED_SUBJECTS="browser",
        AI_AGENT_APPROVERS="browser",
        BMF_OPTIONS={},
    )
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
    with make_server("127.0.0.1", 0, app, threaded=True) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            subprocess.run(
                ["npm", "test"]
                + (["--", "--grep", os.environ["AI_WEB_GREP"]] if os.getenv("AI_WEB_GREP") else []),
                cwd="web",
                env={
                    **os.environ,
                    "TEST_ORIGIN": f"http://127.0.0.1:{server.server_port}",
                    "TEST_ACCESS": users["browser"],
                    "TEST_READER": users["reader"],
                },
                check=True,
            )
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
