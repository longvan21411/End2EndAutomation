import json
import os
import re
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import anyio
from langchain_core.messages import AIMessage

from app import app
from services.ai_agent.core.agent import run_chat
from services.ai_agent.mcp import client
from services.ai_agent.tools.registry import definitions, execute, permissions
from tests import test_ai_chat
from tests.test_ai_agent import AUTH, BASE
from tests.test_ai_chat import ALICE, BOB, USERS

POLICY = '{"alice":["get_product","calculate"]}'
ALLOWED = permissions(POLICY, "alice")


def message(name, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": name}])


class MCPTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                app.config,
                AI_AGENT_USER_TOKENS=USERS,
                AI_AGENT_TOKEN="test-access",
                AI_AGENT_TOOL_PERMISSIONS=POLICY,
            )
        )
        self.api = app.test_client()

    def test_access(self):
        url = BASE + "/mcp/tools"
        self.assertEqual(self.api.get(url).status_code, 401)
        self.assertEqual(self.api.get(url, headers=AUTH).status_code, 403)
        with patch.object(client, "Catalog") as start:
            self.assertEqual(self.api.get(url, headers=BOB).json, {"items": []})
            start.assert_not_called()
            catalog = start.return_value
            catalog.names = {"get_product"}
            result = self.api.get(url, headers=ALICE).json["items"]
            self.assertEqual([r["name"] for r in result], ["get_product"])
            self.assertEqual(result[0]["parameters"]["required"], ["product_id"])
            self.assertEqual(execute("get_product", {}, set(), catalog)["status"], "denied")
            self.assertEqual(
                execute("get_product", {"product_id": True}, ALLOWED, catalog)["status"],
                "invalid_arguments",
            )
            catalog.call.assert_not_called()
        self.assertFalse(client.CONTRACTS.keys() & permissions("", "alice"))

    def test_discovery_filters(self):
        session = AsyncMock()

        tools = []
        for name, schema in [
            ("unknown", {}),
            ("calculate", {}),
            ("get_product", client.Lookup.model_json_schema()),
        ]:
            tool = Mock(inputSchema=schema, description="secret")
            tool.name = name
            tools.append(tool)
        session.list_tools.return_value = Mock(tools=tools)
        names = anyio.run(client.discover, session)
        self.assertEqual(names, {"get_product"})
        self.assertNotIn("secret", str(definitions(ALLOWED, Mock(names=names))))

    def test_unavailable(self):
        with patch.object(client, "Catalog", side_effect=OSError("private")):
            response = self.api.get(BASE + "/mcp/servers", headers=ALICE)
            self.assertEqual(response.json["items"], [{"name": "catalog", "available": False}])
            self.assertEqual(self.api.get(BASE + "/mcp/tools", headers=ALICE).json["items"], [])
            model = Mock()
            model.invoke.return_value = AIMessage(content="Hello")
            self.assertEqual(run_chat(model, "hi", [], ALLOWED), ("Hello", None, []))

    def test_timeout(self):
        session = AsyncMock()

        async def stall(*args):
            await anyio.sleep_forever()

        session.call_tool.side_effect = stall
        with patch.object(client, "CALL_SECONDS", 0.01), self.assertRaises(TimeoutError):
            anyio.run(client.request, session, "calculate", {})
        catalog = Mock(names=ALLOWED)
        catalog.call.side_effect = TimeoutError()
        self.assertEqual(
            execute("get_product", {"product_id": 1}, ALLOWED, catalog)["status"], "timeout"
        )


@unittest.skipUnless(
    os.getenv("RUN_MCP_CATALOG") == "1" and os.getenv("RUN_CHAT_POSTGRES") == "1",
    "use RUN_MCP_CATALOG=1 scripts/check-ai-chat.sh",
)
class Integration(unittest.TestCase):
    def test_catalog(self):
        test_ai_chat.ChatTests.setUp(self)
        directory = client.SERVER.parent / "CatalogApi"
        subprocess.run(["dotnet", "build", "--nologo"], cwd=directory, check=True, timeout=90)
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "catalog.log"
            with log.open("w") as output:
                proc = subprocess.Popen(
                    ["dotnet", "bin/Debug/net10.0/CatalogApi.dll", "--urls", "http://127.0.0.1:0"],
                    cwd=directory,
                    stdout=output,
                )
                self.addCleanup(proc.wait, 10)
                self.addCleanup(proc.terminate)
                for _ in range(100):
                    match = re.search(r"Now listening on: (http://127.0.0.1:\d+)", log.read_text())
                    if match:
                        break
                    time.sleep(0.1)
                self.assertIsNotNone(match, log.read_text())
                origin = match[1]
        app.config.update(AI_AGENT_TOOL_PERMISSIONS=POLICY, AI_CATALOG_ORIGIN=origin)
        with client.connect(ALLOWED, origin) as catalog:
            self.assertEqual(catalog.names, ALLOWED)
            for name, args, status in [
                ("get_product", {"product_id": 999}, "not_found"),
                ("calculate", {"operation": "divide", "a": 1, "b": 0}, "invalid_arguments"),
                ("get_product", {"product_id": 2}, "ok"),
            ]:
                self.assertEqual(execute(name, args, ALLOWED, catalog)["status"], status)

        def answer(messages):
            if len(messages) == 2:
                return message("get_product", product_id=1)
            data = json.loads(messages[-1].content)["result"]
            if "unitPriceCents" in data:
                return message("calculate", operation="multiply", a=data["unitPriceCents"], b=3)
            return AIMessage(content=f"{data['result']:.0f} cents")

        self.invoke.side_effect = answer
        sid = self.client.post(BASE + "/sessions", headers=ALICE, json={}).json["session_id"]
        payload = {
            "session_id": sid,
            "message": "Price for 3 of product 1?",
            "use_documents": False,
        }
        result = self.client.post(BASE + "/chat", headers=ALICE, json=payload)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json["answer"], "3897 cents")
        calls = result.json["tools_used"]
        self.assertEqual([c["name"] for c in calls], ["get_product", "calculate"])
        history = self.client.get(BASE + "/sessions/" + sid, headers=ALICE)
        self.assertEqual(history.json["items"][-1]["tools_used"], calls)
        proc.terminate()
        proc.wait(10)
        with client.connect(ALLOWED, origin) as catalog:
            self.assertEqual(
                execute("get_product", {"product_id": 1}, ALLOWED, catalog)["status"], "failed"
            )
            self.assertEqual(catalog.call("calculate", operation="add", a=1, b=2), {"result": 3})
