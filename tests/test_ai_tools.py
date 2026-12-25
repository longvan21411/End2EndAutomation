import json
import unittest
from datetime import datetime, timedelta
from threading import Event
from unittest.mock import Mock, patch

import httpx2 as httpx
from langchain_core.messages import AIMessage

from services.ai_agent.config import BMFSettings
from services.ai_agent.core.agent import MAX_CALLS, MAX_ROUNDS, run_chat
from services.ai_agent.core.llm import build_client, infer
from services.ai_agent.tools import local, registry
from services.ai_agent.tools.registry import TOOLS, Tool, execute, permissions
from tests.test_ai_agent import OPTIONS


def selection(*names):
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "id": str(i), "args": {}} for i, name in enumerate(names)],
    )


class ToolTests(unittest.TestCase):
    def test_local_reads(self):
        def read(name, **args):
            call = execute(name, args, TOOLS)
            self.assertEqual(call["status"], "ok", name)
            return call["result"]

        self.assertEqual(read("calculator", operation="multiply", a=17, b=23)["value"], 391)
        now = read("current_datetime", timezone="Asia/Bangkok")
        self.assertEqual(datetime.fromisoformat(now["datetime"]).utcoffset(), timedelta(hours=7))
        self.assertEqual(read("get_item", item_id=2)["name"], "Item 2")
        self.assertEqual(len(read("list_items", limit=1)["items"]), 1)
        self.assertEqual(execute("get_item", {"item_id": 999999}, TOOLS)["status"], "not_found")
        self.assertEqual(
            set(read("selected_metrics")), {"http_requests_total", "http_requests_in_progress"}
        )
        self.assertNotIn("diagnostics", read("health"))
        with patch.object(
            local,
            "find_item",
            return_value={
                "id": 2,
                "name": "a\x00b",
                "description": "Bearer secret",
                "private": "value",
            },
        ):
            self.assertEqual(
                read("get_item", item_id=2), {"id": 2, "name": "ab", "description": "[redacted]"}
            )

    def test_invalid_and_denied(self):
        for name, args in [
            ("calculator", {"operation": "divide", "a": 2, "b": 0}),
            ("calculator", {"operation": "add", "a": float("inf"), "b": 1}),
            ("current_datetime", {"timezone": "../etc"}),
            ("current_datetime", {"timezone": "No/Zone"}),
            ("get_item", {"item_id": "2"}),
            ("list_items", {"limit": 21}),
            ("health", {"url": "https://invalid"}),
        ]:
            self.assertEqual(execute(name, args, TOOLS)["status"], "invalid_arguments")
        policy = '{"alice":["health","shell"]}'
        allowed = permissions(policy, "alice")
        self.assertEqual(allowed, {"health"})
        self.assertFalse(permissions(policy, "bob"))
        self.assertFalse(permissions("bad", "alice"))
        self.assertFalse(permissions("", None))
        for name in ("shell", "readiness"):
            self.assertEqual(execute(name, {}, allowed)["status"], "denied")

    def test_timeout_and_safe_failure(self):
        event = Event()
        self.addCleanup(event.set)
        with (
            patch.object(registry, "TIMEOUT_SECONDS", 0.01),
            patch.dict(TOOLS, health=Tool("", local.Arguments, lambda: event.wait(1))),
        ):
            self.assertEqual(execute("health", {}, TOOLS)["status"], "timeout")
        with patch.dict(
            TOOLS, health=Tool("", local.Arguments, Mock(side_effect=RuntimeError("secret")))
        ):
            result = execute("health", {}, TOOLS)
            self.assertEqual(result["status"], "failed")
            self.assertNotIn("secret", str(result))

    def test_agent_probes_and_no_tool(self):
        client = Mock()
        invoke = client.bind_tools.return_value.invoke
        invoke.side_effect = [
            selection("health", "liveness", "readiness"),
            AIMessage(content="OK"),
            AIMessage(content="Hello"),
        ]
        answer, _, calls = run_chat(client, "check probes", [], TOOLS)
        self.assertEqual(answer, "OK")
        self.assertEqual([c["result"]["status"] for c in calls], ["healthy", "alive", "ready"])
        self.assertEqual([m.tool_call_id for m in invoke.call_args.args[0][-3:]], ["0", "1", "2"])
        self.assertEqual(run_chat(client, "hi", [], TOOLS), ("Hello", None, []))
        self.assertEqual(invoke.call_count, 3)

    def test_loop_and_batch_limits(self):
        for count, rounds in [(1, MAX_ROUNDS + 1), (MAX_CALLS + 1, 1)]:
            client = Mock()
            invoke = client.bind_tools.return_value.invoke
            invoke.return_value = selection(*(["health"] * count))
            _, _, calls = run_chat(client, "loop", [], TOOLS)
            self.assertEqual(invoke.call_count, rounds)
            self.assertEqual(calls[-1]["status"], "limit_exceeded")
            self.assertEqual(len(calls), rounds)

    def test_sdk_tool_exchange(self):
        self.addCleanup(build_client.cache_clear)

        def respond(request, **kwargs):
            body = json.loads(request.content)
            self.assertEqual([t["function"]["name"] for t in body["tools"]], ["calculator"])
            last = body["messages"][-1]
            if last["role"] == "user":
                message = {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {
                                "name": "calculator",
                                "arguments": json.dumps(
                                    {"operation": "multiply", "a": 17, "b": 23}
                                ),
                            },
                        }
                    ],
                }
            else:
                self.assertEqual(last["role"], "tool")
                self.assertEqual(last["tool_call_id"], "c1")
                self.assertEqual(json.loads(last["content"])["result"]["value"], 391)
                message = {"role": "assistant", "content": "391"}
            return httpx.Response(
                200,
                request=request,
                json={
                    "id": "stub",
                    "model": "demo",
                    "object": "chat.completion",
                    "created": 1,
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "tool_calls" if "tool_calls" in message else "stop",
                            "message": message,
                        }
                    ],
                },
            )

        with patch.object(httpx.Client, "send", side_effect=respond) as send:
            result = infer("17 x 23?", BMFSettings(**OPTIONS), allowed={"calculator"})
            self.assertEqual(result.answer, "391")
            self.assertEqual(send.call_count, 2)
