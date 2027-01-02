"""Cross-project assertions for scripts/check-ai-release.sh."""

import json
import os
import sys
from pathlib import Path

import httpx


def check(client, mode, state):
    def post(path, body=None, **kwargs):
        return client.post(path, json=body, **kwargs).raise_for_status().json()

    allowed = "https://release.example.org/docs/allowed"
    docs = client.get("documents").raise_for_status().json()["items"]
    assert [d["source"] for d in docs if d["source"].startswith("https://")] == [allowed]
    hit = post("search", {"query": "Azure compass alignment manual", "top_k": 1})["matches"][0]
    assert hit["citation"]["source"] == allowed
    assert all(
        m["citation"]["source"] != "https://release.example.org/docs/revoked"
        for m in post("search", {"query": "Violet tulip field manual", "top_k": 5})["matches"]
    )
    print("PASS managed citation and withdrawal", mode)
    if mode == "seed":
        doc = post(
            "documents", files={"file": ("release.md", b"Deployment steps include smoke checks.")}
        )
        session = post("sessions", {})["session_id"]
        pending = post(
            "chat",
            {
                "session_id": session,
                "message": "Rename",
                "action": {"operation": "rename_session", "arguments": {"title": "Restored"}},
            },
        )
        assert pending["status"] == "awaiting_approval"
        state.write_text(json.dumps([session, doc["document_id"], pending["workflow_id"]]))
        return

    session, did, wid = json.loads(state.read_text())
    if mode == "reader":
        hit = post("search", {"query": "Deployment steps"})["matches"][0]
        assert hit["citation"]["document_id"] == did
        assert client.get("sessions/" + session).raise_for_status().json()["session_id"] == session
        return
    path = f"workflows/{wid}"
    action = client.get(path).raise_for_status().json()["pending_action"]
    for _ in range(2):
        result = post(
            path + "/approve",
            {"action_id": action["action_id"]},
            headers={"Idempotency-Key": "acceptance-decision"},
        )
        assert result["status"] == "completed"
    assert client.get("sessions/" + session).json()["title"] == "Restored"
    hit = post("search", {"query": "Deployment steps"})["matches"][0]
    assert hit["citation"]["document_id"] == did
    assert post(f"documents/{did}/reindex")["revision"] == 2
    answer = post(
        "chat",
        {
            "session_id": session,
            "message": "Show deployment documentation and check all three live probes.",
        },
    )
    assert answer["citations"] and len(answer["tools_used"]) == 3 and not answer["issues"]
    assert client.get("mcp/tools").raise_for_status().json()["items"][0]["name"] == "calculate"
    for _ in range(5):
        metrics = (
            client.get(str(client.base_url.copy_with(path="/metrics"))).raise_for_status().text
        )
        for sample in (
            'ai_approvals_total{decision="approve"} 1.0',
            'ai_workflows_total{state="completed"} 2.0',
            'ai_dependency_checks_total{component="chroma",outcome="ok"}',
            'ai_tool_calls_total{outcome="ok",tool="health"}',
            'ai_step_duration_seconds_count{outcome="ok",role="reviewer"}',
        ):
            assert sample in metrics, sample
        assert session not in metrics and "release.md" not in metrics


if __name__ == "__main__":
    base, mode, filename = sys.argv[1:]
    token = json.loads(os.environ["AI_AGENT_USER_TOKENS"])["tester"]
    with httpx.Client(
        base_url=base + "/api/ai-agent/",
        trust_env=False,
        timeout=120,
        headers={"Authorization": "Bearer " + token},
    ) as client:
        check(client, mode, Path(filename))
