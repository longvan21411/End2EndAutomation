import json
import os
import unittest
from unittest.mock import Mock, patch

import httpx2 as httpx
import openai
from langchain_core.messages import AIMessage

from app import app
from services.ai_agent.config import load_config
from services.ai_agent.core.llm import build_client

BASE = "/api/ai-agent"
OPTIONS = {
    "endpoint": "https://bmf.invalid/v1/chat/completions/",
    "deployment": "demo",
    "api_key": "fake-upstream-key",
    "max_retries": "0",
}
AUTH = {"Authorization": "Bearer test-access"}


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.factory = Mock()
        self.start_config = patch.dict(
            app.config,
            AI_AGENT_TOKEN="test-access",
            AI_AGENT_USER_TOKENS="{}",
            BMF_OPTIONS=OPTIONS.copy(),
            BMF_CLIENT_FACTORY=self.factory,
        )
        self.start_config.start()
        self.addCleanup(self.start_config.stop)
        self.addCleanup(build_client.cache_clear)

    def infer(self, **data):
        return self.client.post(BASE + "/infer", headers=AUTH, json=data)

    def test_environment_overrides_file(self):
        with (
            patch("services.ai_agent.config.dotenv_values", return_value={"BMF_MAX_RETRIES": "1"}),
            patch.dict(os.environ, {"BMF_MAX_RETRIES": "2"}, clear=True),
        ):
            self.assertEqual(load_config()["BMF_OPTIONS"], {"max_retries": "2"})

    def test_authentication(self):
        for method, path in [("GET", "/status"), ("POST", "/infer")]:
            for headers in [{}, {"Authorization": "Bearer incorrect"}]:
                response = self.client.open(BASE + path, method=method, headers=headers)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        app.config["AI_AGENT_TOKEN"] = ""
        self.assertEqual(self.infer(prompt="hello").status_code, 503)
        self.factory.assert_not_called()

    def test_web_session_requires_individual_login_and_matching_tab(self):
        app.config["AI_AGENT_USER_TOKENS"] = '{"reader":"individual-secret"}'
        tab = {"X-AI-Tab": "a" * 32}
        login = {**tab, "Authorization": "Bearer individual-secret"}
        url = BASE + "/web-session"
        self.assertEqual(self.client.post(url, headers={**tab, **AUTH}).status_code, 403)
        response = self.client.post(url, headers=login, base_url="https://localhost")
        self.assertEqual(response.status_code, 204)
        cookie = response.headers["Set-Cookie"]
        for flag in ("HttpOnly", "SameSite=Strict", "Secure", "Path=/api/ai-agent"):
            self.assertIn(flag, cookie)
        self.assertNotIn("individual-secret", cookie)

        def status(headers):
            return self.client.get(BASE + "/status", headers=headers).status_code

        self.assertEqual(status(tab), 200)
        self.assertEqual(status({}), 401)
        self.assertEqual(status({"X-AI-Tab": "b" * 32}), 401)
        self.assertEqual(status({**tab, "Authorization": "Bearer wrong"}), 401)
        self.assertEqual(self.client.post(url, headers=tab).status_code, 403)
        with patch("services.ai_agent.routes.WEB_SESSION_SECONDS", -1):
            self.assertEqual(status(tab), 401)
        with patch.dict(app.config, AI_AGENT_USER_TOKENS='{"reader":"rotated"}'):
            self.assertEqual(status(tab), 401)
        self.assertEqual(self.client.delete(url, headers=tab).status_code, 204)
        self.assertEqual(status(tab), 401)

    def test_configuration_is_optional(self):
        for options in [
            {},
            {**OPTIONS, "max_retries": 4},
            {**OPTIONS, "endpoint": "https://azure.invalid"},
        ]:
            app.config["BMF_OPTIONS"] = options
            status = self.client.get(BASE + "/status", headers=AUTH)
            self.assertEqual(status.json["components"]["bmf"], "unconfigured")
            response = self.infer(prompt="hi")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json["error"]["code"], "bmf_unconfigured")
        self.factory.assert_not_called()
        for path in ["/", "/healthz", "/api/newt-ai/status", "/api/finq/status"]:
            self.assertEqual(self.client.get(path).status_code, 200)

    def test_status_without_model_call(self):
        response = self.client.get(BASE + "/status", headers=AUTH)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["components"]["bmf"], "unchecked")
        self.assertNotIn(OPTIONS["api_key"], response.text)
        self.factory.assert_not_called()

    def test_input_errors(self):
        for body in [
            {},
            {"prompt": 1},
            {"prompt": " "},
            {"prompt": "a" * 8001},
            {"prompt": "a", "user_id": "owner"},
        ]:
            self.assertEqual(self.infer(**body).status_code, 400)
        response = self.client.post(
            BASE + "/infer", data="{", content_type="application/json", headers=AUTH
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            self.client.post(BASE + "/infer", data="hi", headers=AUTH).status_code, 415
        )
        self.factory.assert_not_called()

    def test_stateless_template(self):
        model = self.factory.return_value
        model.invoke.return_value = AIMessage(content="ok")
        for question in ["first", "second {prompt}"]:
            response = self.infer(prompt=question)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json, {"answer": "ok", "model": "demo", "usage": None})
            messages = model.invoke.call_args.args[0]
            self.assertEqual([m.type for m in messages], ["system", "human"])
            self.assertEqual(messages[-1].content, question)

    def test_safe_errors(self):
        invoke = self.factory.return_value.invoke
        invoke.return_value = AIMessage(content=" ")
        self.assertEqual(self.infer(prompt="hi").status_code, 502)
        timeout = openai.APITimeoutError(request=httpx.Request("POST", OPTIONS["endpoint"]))
        for failure, status in [(timeout, 504), (RuntimeError(OPTIONS["api_key"]), 500)]:
            invoke.side_effect = failure
            response = self.infer(prompt="private-prompt")
            self.assertEqual(response.status_code, status)
            self.assertEqual(response.json["error"]["request_id"], response.headers["X-Request-ID"])
            self.assertNotIn(OPTIONS["api_key"], response.text)
            self.assertNotIn("private-prompt", response.text)

    def test_provider_wire_formats(self):
        # Exercise the real LangChain and SDK adapters, replacing only HTTP transport.
        app.config["BMF_CLIENT_FACTORY"] = build_client
        for azure in (False, True):
            if azure:
                app.config["BMF_OPTIONS"].update(
                    endpoint="https://bmf.invalid", api_version="2024-10-21"
                )

            def respond(request, **kwargs):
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
                                "finish_reason": "stop",
                                "message": {"role": "assistant", "content": "ok"},
                            }
                        ],
                        "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4},
                    },
                )

            with patch.object(httpx.Client, "send", side_effect=respond) as send:
                response = self.infer(prompt="hi")
                self.assertEqual(response.status_code, 200, response.text)
                send.assert_called_once()
                request = send.call_args.args[0]
                self.assertEqual(json.loads(request.content)["messages"][-1]["content"], "hi")
                self.assertEqual(request.extensions["timeout"]["read"], 10)
                if azure:
                    self.assertEqual(
                        request.url.path, "/api/openai/deployments/demo/chat/completions"
                    )
                    self.assertEqual(request.url.params["api-version"], "2024-10-21")
                    self.assertEqual(request.headers["api-key"], OPTIONS["api_key"])
                else:
                    self.assertEqual(request.url.path, "/v1/chat/completions")
                    self.assertEqual(
                        request.headers["authorization"], "Bearer " + OPTIONS["api_key"]
                    )
                self.assertEqual(response.json["usage"]["total_tokens"], 4)


@unittest.skipUnless(os.getenv("RUN_LIVE_BMF") == "1", "opt-in BMF integration")
class LiveBMFTest(unittest.TestCase):
    def test_live_inference(self):
        token = app.config["AI_AGENT_TOKEN"]
        self.assertTrue(token, "Configure AI_AGENT_TOKEN")
        response = app.test_client().post(
            BASE + "/infer",
            headers={"Authorization": f"Bearer {token}"},
            json={"prompt": "Reply briefly with the word hello."},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["answer"].strip())
