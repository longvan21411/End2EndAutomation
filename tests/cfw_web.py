"""Synthetic project seeds for the disposable built web harness only."""

import io
import json
from uuid import UUID, uuid4

from app import app
from services.ai_agent.agents import registry
from tests import test_cfw_builds as builds
from tests import test_cfw_experience as experience
from tests import test_cfw_incidents as incidents
from tests import test_cfw_lessons as lessons
from tests import test_cfw_tests as coverage
from tests.test_ai_chat import BASE


class Project:
    def __init__(self, users, name, roles, actions):
        self.headers = [{"Authorization": "Bearer " + users[k]} for k in ("browser", "reviewer")]
        self.client = app.test_client()
        self.root = BASE + "/agents/" + name
        agent = registry.CFW.model_copy(
            update={"id": name, "name": name, "skills": {**registry.CFW.skills, **roles}}
        )
        self.agent = agent
        saved = self.client.post(
            BASE + "/agents",
            headers=self.headers[0],
            json={"profile": agent.model_dump(mode="json"), "enabled": True, "revision": 0},
        )
        assert saved.status_code in (200, 201), saved.text[:120]
        self.review("policy", {"actions": actions}, "PUT")

    def send(self, path, data, method="POST", review=False):
        res = self.client.open(
            self.root + path,
            method=method,
            headers={**self.headers[int(review)], "Idempotency-Key": str(uuid4())},
            json=data,
        )
        assert res.status_code in (200, 201), (path, res.status_code, res.text[:120])
        return res.json

    def review(self, path, fields, method="POST"):
        data = {
            "expected_revision": 0,
            "configuration_version": self.agent.configuration_version,
            **fields,
        }
        for intent in ("propose", "approve", "apply"):
            resp = self.send(
                "/expert/" + path, {**data, "intent": intent}, method, intent == "approve"
            )
            data["decision_id"] = resp["result"]["decision_id"]

    def publish(self, data, category, actions):
        name = self.agent.id + category + ".md"
        if category == "incident":
            did = str(lessons.shared(data, name, ["browser", "reviewer"]))
        else:
            upload = self.client.post(
                BASE + "/documents",
                headers=self.headers[0],
                data={"file": (io.BytesIO(json.dumps(data).encode()), name)},
            )
            assert upload.status_code == 201, upload.text[:120]
            did = upload.json["document_id"]
        docs = [*(self.agent.documents or []), UUID(did)]
        self.agent = self.agent.model_copy(update={"documents": docs})
        saved = self.client.put(
            self.root,
            headers=self.headers[0],
            json={
                "profile": self.agent.model_dump(mode="json"),
                "revision": len(docs),
                "enabled": True,
            },
        )
        assert saved.status_code in (200, 201), saved.text[:120]
        self.review("policy", {"actions": actions, "expected_revision": len(docs)}, "PUT")
        self.review(
            "sources",
            {
                "document_id": did,
                "document_revision": 1,
                "category": category,
                "authority": "Synthetic owner",
                "audience": "repository" if category == "incident" else "owner",
                "expires_at": builds.END,
            },
        )
        return did

    def repo(self, subjects=None):
        saved = self.send(
            "/git/repositories/save",
            {
                "name": "demo",
                "provider": "local",
                "locator": "demo",
                "branch": "main",
                "refs": ["main"],
                "subjects": subjects or ["browser"],
                "paths": ["*"],
                "options": ["source", "configuration"],
            },
        )
        return {"repository_id": saved["repository_id"], "ref": "main", "commit": saved["sha"]}


def journeys(users):
    from services.ai_agent.agents.system import requirement
    from tests.test_cfw_reports import fixture
    from tests.test_cfw_trace import GRANTS

    metrics = Project(
        users,
        "cfw_metrics",
        {},
        ["policy.read", "reports.read", "reports.export", "evaluation.review"],
    )
    app.config["AI_CFW_EVALUATIONS"] = json.dumps(
        {"0" * 32: fixture("cfw_metrics", metrics.agent.configuration_version)}
    )
    name = "cfw_requirements"
    users_with_git = ["browser", "reviewer"]
    req = Project(
        users,
        name,
        {
            "requirement": sorted(requirement.SKILLS),
            "git": ["git_file_read"],
            "cicd": ["pipeline_review"],
        },
        [
            "policy.read",
            "dashboard.read",
            "reports.read",
            *GRANTS,
            "plan.preview",
            "plan.execute",
            "plan.cancel",
        ],
    )
    snap = req.repo(users_with_git)
    common = {"revision": snap["commit"], "project": name, "subjects": users_with_git}
    app.config["AI_REQUIREMENT_EVIDENCE"] = json.dumps(
        [
            *coverage.catalog(name, "browser"),
            {
                **common,
                "kind": "commit",
                "key": "code",
                "path": "demo.py",
                "ref": "main",
                "repository": snap["repository_id"],
                "digest": "a" * 64,
            },
            {
                **common,
                "kind": "build",
                "key": "image",
                "build": builds.ART,
                "digest": "b" * 64,
                "environment": "qa",
                "observed": builds.TIME,
                "expires": builds.END,
            },
        ]
    )
    build = Project(
        users,
        "cfw_build",
        {"cicd": ["pipeline_review"], "git": ["git_file_read", "git_repository_tree"]},
        ["policy.read"],
    )
    build.publish(builds.manifest(build.repo()), "build", ["policy.read", *builds.ACTIONS])
    build.publish(
        incidents.incident(), "incident", ["policy.read", "dashboard.read", *lessons.ACTIONS]
    )
    project = Project(
        users,
        "cfw_journey",
        {**experience.ROLES, "git": ["git_file_read", "git_repository_tree"]},
        experience.ACTIONS,
    )
    runs = experience.seed(project.agent, "browser", project.repo())
    return {
        "TEST_CFW_PIN": json.dumps(snap),
        "TEST_CFW_AUDIT": runs["accessibility-v1"],
        "TEST_CFW_LAYOUT": runs["responsive-v1"],
    }
