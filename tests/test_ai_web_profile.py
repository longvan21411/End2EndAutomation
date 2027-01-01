"""React/Node.js profiles against disposable Git and PostgreSQL services."""

import base64
import json
import os
import unittest
from unittest.mock import patch

from langchain_core.messages import AIMessage
from pydantic import ValidationError

from app import app
from services.ai_agent.agents import registry, web_profile
from services.ai_agent.git import browse, providers
from services.ai_agent.storage.database import connect
from tests import test_git_agent as git
from tests.test_ai_chat import ALICE, BASE, BOB, USAGE


class StaticProfile(unittest.TestCase):
    def test_nested_scope_and_commands(self):
        for params in (
            {"skill": "git_push"},
            {"skill": "git_code_search", "repo": "another"},
            {"skill": "git_dependency_analysis", "ref": "other"},
        ):
            with self.assertRaises(ValidationError):
                web_profile.ProfileRequest(
                    repo="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", evidence=[params]
                )
        item = {"path": "package.json", "kind": "manifest"}
        web_profile.inspect_file(
            item,
            json.dumps(
                {
                    "scripts": {"test": "touch marker", "postinstall": "touch marker"},
                    "dependencies": {"react": "^18.0.0", "express": "https://example.invalid"},
                    "main": "private/server.js",
                    "workspaces": ["apps/*"],
                }
            ),
            {"apps/ui/package.json", "other/apps/no/package.json"},
        )
        self.assertEqual(item["entries"], [])
        self.assertEqual(item["workspaces"], ["apps/ui/package.json"])
        self.assertEqual(
            item["versions"],
            [
                {
                    "package": "react",
                    "value": "^18.0.0",
                    "kind": "range",
                    "field": "dependencies.react",
                }
            ],
        )
        self.assertNotIn("marker", str(item))

    def test_remote_contracts(self):
        for cls, key in [(providers.GitHub, "sha"), (providers.GitLab, "id")]:
            with self.subTest(provider=key), patch.dict(os.environ, AI_GIT_TOKEN_TEAM="test"):
                adapter = cls("https://host/team/repo", "TEAM")
                head = "a" * 40
                blob = "b" * 40
                raw = b'{"dependencies":{"react":"19.0.0"}}'

                def get(path):
                    if "/branches/" in path:
                        return {"commit": {key: head}}
                    if "/blobs/" in path:
                        self.assertTrue(path.endswith(blob))
                        return {
                            "encoding": "base64",
                            "content": base64.b64encode(raw).decode(),
                            "size": len(raw),
                        }
                    self.assertIn(head, path)
                    entries = [
                        {key: blob, "mode": "100644", "path": "package.json"},
                        {key: blob, "mode": "120000", "path": "link"},
                    ]
                    return {"tree": entries, "truncated": False} if key == "sha" else entries

                with patch.object(adapter, "get", side_effect=get):
                    snapshot = unittest.mock.Mock(adapter=adapter, sha=adapter.resolve("main"))
                    snapshot.policy.paths = ["*"]
                    snapshot.policy.options = ["source", "configuration", "documentation"]
                    result = web_profile.build(snapshot)
                    (item,) = result["files"]
                    self.assertEqual(item["versions"][0]["value"], "19.0.0")
                    self.assertEqual(item["versions"][0]["kind"], "exact")


@unittest.skipUnless(os.getenv("RUN_AI_RAG"), "requires isolated PostgreSQL and ChromaDB")
class Projects(unittest.TestCase):
    command = git.Repositories.command

    def setUp(self):
        git.Repositories.setUp(self)
        self.payload["options"].extend(["configuration", "history"])
        self.target["paths"] = self.payload["paths"] = [
            "package.json",
            "apps",
            "package-lock.json",
            ".nvmrc",
        ]
        for path, content in {
            "package.json": json.dumps(
                {
                    "workspaces": ["apps/*"],
                    "engines": {"node": ">=20"},
                    "scripts": {"postinstall": "touch marker"},
                }
            ),
            "apps/ui/package.json": json.dumps(
                {
                    "name": "ui",
                    "dependencies": {"react": "^18.0.0"},
                    "main": "src/main.tsx",
                    "scripts": {"test": "touch marker"},
                }
            ),
            "apps/ui/src/main.tsx": "export function RenderApp() {return <main />}",
            "apps/ui/vitest.config.ts": "throw new Error('never run')",
            "apps/ui/tsconfig.json": "{}",
            "apps/api/package.json": '{"dependencies":{"express":"5.1.0"}}',
            "apps/api/routes.ts": "router.get('/hello', handler);",
            ".nvmrc": "20.10.0",
            "apps/.env": "sensitive",
            "hidden/package.json": '{"name":"private"}',
            "package-lock.json": '{"packages":{"node_modules/react":{"version":"18.3.1"}}}',
        }.items():
            dest = self.root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content)
        (self.root / "apps/link").symlink_to(self.root / "hidden", target_is_directory=True)
        self.command("add", ".")
        self.command("commit", "-qm", "monorepo")
        self.head = self.command("rev-parse", "HEAD")
        self.profiles = []
        self.targets = []
        self.ids = {}
        for agent in (registry.CFW, registry.FLEAT):
            profile = agent.model_dump(mode="json")
            profile["skills"]["react_express"] = ["web_review"]
            profile["skills"]["git"] = list(browse.BROWSE) + ["git_repository_index"]
            self.profiles.append(profile)
            self.targets.append(dict(self.target, project=agent.id))
        os.environ["AI_GIT_TARGETS"] = json.dumps(self.targets)
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        for agent in ("cfw", "fleat"):
            res = self.client.post(
                BASE + f"/agents/{agent}/git/repositories/save", json=self.payload, headers=ALICE
            )
            self.assertEqual(res.status_code, 200, res.text)
            self.ids[agent] = res.json["repository_id"]

    def profile(self, agent="cfw", code=200, user=ALICE, **changes):
        res = self.client.post(
            BASE + f"/agents/{agent}/react-node/profile",
            headers=user,
            json={"repo": self.ids[agent], **changes},
        )
        self.assertEqual(res.status_code, code, res.text)
        return res.json

    def test_monorepo_and_cache(self):
        result = self.profile()
        self.assertEqual(result["revision"], self.head)
        self.assertTrue(result["partial"])
        self.assertFalse(result["cached"])
        items = {r["path"]: r for r in result["profile"]["files"]}
        self.assertEqual(
            items["package.json"]["workspaces"], ["apps/api/package.json", "apps/ui/package.json"]
        )
        self.assertEqual(
            items["apps/ui/package.json"]["entries"][0]["path"], "apps/ui/src/main.tsx"
        )
        self.assertEqual(items["apps/ui/package.json"]["versions"][0]["kind"], "range")
        self.assertEqual(items["package-lock.json"]["versions"][0]["kind"], "resolved")
        self.assertEqual(items[".nvmrc"]["versions"][0]["value"], "20.10.0")
        self.assertEqual(items["apps/api/routes.ts"]["route_candidates"][0]["path"], "/hello")
        self.assertEqual(items["apps/ui/vitest.config.ts"]["kind"], "test_config")
        self.assertEqual(items["apps/ui/tsconfig.json"]["kind"], "convention")
        for word in ("hidden", "apps/link", ".env", "marker", "never run"):
            self.assertNotIn(word, str(result))
        self.assertFalse((self.root / "marker").exists())
        with patch.object(providers.Local, "file", side_effect=AssertionError):
            self.assertTrue(self.profile()["cached"])
        self.assertFalse(self.profile(agent="fleat")["cached"])
        self.profile(repo=self.ids["fleat"], code=403)
        self.profile(user=BOB, code=403)
        self.profile(ref="denied", code=403)
        self.profile(
            evidence=[{"skill": "git_commit_history", "path": "hidden/package.json"}], code=403
        )
        with patch.dict(os.environ, AI_GIT_TARGETS="[]"):
            self.profile(code=403)
        with connect(app.config["AI_DATABASE"]) as db:
            db.execute(
                """UPDATE ai_git_repository_access SET skills=array_remove(skills,'git_file_read')
                WHERE repository_id=%s""",
                (self.ids["cfw"],),
            )
        self.profile(code=403)

    def test_moved_head(self):
        read = providers.Local.file

        def move(adapter, sha, path):
            self.assertEqual(sha, self.head)
            if self.command("rev-parse", "HEAD") == self.head:
                self.command("commit", "--allow-empty", "-qm", "moved")
            return read(adapter, sha, path)

        with patch.object(providers.Local, "file", move):
            self.profile(code=409)
        self.profile(revision=self.head, code=409)
        self.assertEqual(self.profile()["revision"], self.command("rev-parse", "HEAD"))

    def test_grants_and_text_review(self):
        self.profile()
        permissions = self.profiles[0]["skills"]
        for role in ("react_express", "git"):
            with patch.dict(permissions):
                del permissions[role]
                with patch.dict(app.config, AI_USER_AGENTS=json.dumps(self.profiles)):
                    self.profile(code=403)
        for skill in ("git_code_search", "git_commit_history", "git_dependency_analysis"):
            permissions["git"].remove(skill)
            app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
            self.profile(code=403, evidence=[{"skill": skill}])
        del permissions["git"]
        permissions["tool"] = ["chat"]
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        sid = self.client.post(BASE + "/sessions", headers=ALICE, json={"agent_id": "cfw"}).json[
            "session_id"
        ]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=ALICE)
        model = self.factory.return_value.invoke
        model.return_value = AIMessage(content="Reviewed", usage_metadata=USAGE)
        reply = self.client.post(
            BASE + "/chat",
            headers=ALICE,
            json={"session_id": sid, "message": "Review React hooks", "use_documents": False},
        )
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertIn("React/Node.js specialist", model.call_args.args[0][0].content)
        model.assert_called_once()

    def test_optional_evidence(self):
        search = {"skill": "git_symbol_search", "query": "RenderApp"}
        self.assertEqual(self.profile(evidence=[search])["evidence"][0]["status"], "stale")
        path = BASE + "/agents/cfw/git/repositories/" + self.ids["cfw"] + "/index"
        response = self.client.post(path, headers=ALICE, json={"ref": "main"})
        self.assertEqual(response.status_code, 200, response.text)
        entry = "apps/ui/src/main.tsx"
        result = self.profile(
            evidence=[
                search,
                {"skill": "git_commit_history", "path": entry},
                {"skill": "git_dependency_analysis", "path": entry},
            ]
        )
        self.assertTrue(result["cached"])
        search, history, impact = [r["result"] for r in result["evidence"]]
        for item in (search, history, impact):
            self.assertEqual(item["revision"], self.head)
        self.assertEqual(search["items"][0]["path"], entry)
        self.assertEqual(history["items"][0]["sha"], self.head)
        self.assertEqual(impact["components"][0]["path"], entry)
        self.assertEqual(self.profile()["evidence"], [])

    def test_graph_access_and_invalidation(self):
        from services.ai_agent.git import parser

        def analyze(skill="dependency_analysis", code=200, agent="cfw", **changes):
            response = self.client.post(
                BASE + f"/agents/{agent}/react-node/{skill}",
                headers=ALICE,
                json={"repo": self.ids["cfw"], **changes},
            )
            self.assertEqual(response.status_code, code, response.text)
            return response.json

        analyze(code=403)
        grants = self.profiles[0]["skills"]["react_express"]
        grants.append("dependency_analysis")
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        analyze("typescript_analysis", 403)
        source = self.root / "apps/start.js"
        source.write_text('require("./api/routes");import "../hidden/private";')
        self.command("add", ".")
        self.command("commit", "-qm", "imports")
        with patch.object(parser, "syntax_tree", side_effect=TimeoutError):
            analyze(code=504)
        first = analyze()
        self.assertFalse(first["cached"])
        self.assertEqual(first["profile"]["unresolved"], 1)
        self.assertNotIn("hidden", str(first))
        self.assertEqual(
            first["profile"]["consumers"]["apps/api/routes.ts"],
            [{"path": "apps/start.js", "depth": 1}],
        )
        again = analyze()
        self.assertTrue(again["cached"])
        self.assertEqual(first["captured_at"], again["captured_at"])
        with patch.object(parser, "VERSION", "new-parser"):
            self.assertFalse(analyze()["cached"])
        self.command("mv", "apps/api/routes.ts", "apps/api/new.ts")
        self.command("commit", "-qm", "rename")
        renamed = analyze()
        self.assertEqual(renamed["profile"]["unresolved"], 2)
        self.assertNotIn("routes.ts", str(renamed))
        source.unlink()
        self.command("commit", "-qam", "remove")
        self.assertEqual(analyze()["profile"]["edges"], [])
        grants.append("typescript_analysis")
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        self.assertIn("RenderApp", str(analyze("typescript_analysis")))
        analyze(agent="fleat", code=403)
        grants.remove("dependency_analysis")
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        analyze(code=403)
        self.assertFalse((self.root / "marker").exists())

    def test_react_and_node_scope(self):
        from services.ai_agent.agents.system.react_express import NODE, REACT

        def request(skill, code=200, **changes):
            res = self.client.post(
                BASE + f"/agents/cfw/react-node/{skill}",
                headers=ALICE,
                json={"repo": self.ids["cfw"], **changes},
            )
            self.assertEqual(res.status_code, code, res.text)
            return res.json

        (self.root / "apps/api/server.ts").write_text(
            "const app=express(); app.get('/visible',(req,res)=>res.end()); app.listen(8080)"
        )
        (self.root / "apps/Chat.tsx").write_text(BROKEN)
        (self.root / "hidden/Private.jsx").write_text("function Private(){return <div/>}")
        self.command("add", ".")
        self.command("commit", "-qm", "react fixture")
        for skill in REACT | NODE:
            request(skill, 403)
            self.profiles[0]["skills"]["react_express"] = [skill]
            app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
            request(skill, 403, repo=self.ids["fleat"])
            result = request(skill)
            self.assertNotIn("Private", str(result))
            flag = "browser_reproduced" if skill in REACT else "runtime_observed"
            self.assertFalse(result["profile"][flag])
            if skill == "express_route_analysis":
                (route,) = result["profile"]["routes"]
                self.assertEqual((route["route"], route["express_major"]), ("/visible", 5))
            self.assertFalse(result["cached"])
            self.assertTrue(request(skill)["cached"])
            self.assertEqual(result["revision"], self.command("rev-parse", "HEAD"))
            request(skill, 409, revision=self.head)
        self.profiles[0]["skills"]["react_express"] = ["web_review"]
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        request("react_error_handling", 403)
        request("node_memory_analysis", 403)

    def test_evaluation(self):
        from uuid import uuid4

        path = BASE + "/agents/cfw/react-node/evaluations"
        headers = {**ALICE, "Idempotency-Key": str(uuid4())}
        self.assertEqual(self.client.post(path, headers=ALICE).status_code, 400)
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 403)
        result = self.client.post(path, headers=headers, json={})
        self.assertEqual(result.status_code, 200, result.text[:300])
        run = result.json["items"][0]
        self.assertTrue(run["passed"])
        self.assertEqual(len(run["cases"]), 300)
        self.assertEqual(run["metrics"]["Reserved"]["passed"], 60)
        self.assertEqual(self.client.post(path, headers=headers).status_code, 409)
        for url in (path.replace("cfw", "fleat"), path.replace("react-node", "git")):
            self.assertEqual(self.client.get(url, headers=ALICE).json["items"], [])
        self.profiles[0]["skills"]["react_express"] = ["patch_generation"]
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        self.assertEqual(self.client.get(path, headers=ALICE).status_code, 403)

    def test_dashboard(self):
        def read(view, code=200, **kw):
            app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
            reply = self.client.post(
                BASE + "/agents/cfw/react-node/dashboard", headers=ALICE, json={"view": view, **kw}
            )
            self.assertEqual(reply.status_code, code, reply.text)
            return reply.json

        for view in ("Execution History", "Token Usage", "Knowledge"):
            self.assertEqual(read(view)["total"], 0)
        repo = self.ids["cfw"]
        self.profile()

        def monitor():
            result = self.client.post(
                BASE + "/react-node/monitor", headers=ALICE, json={"project": "cfw", "view": "logs"}
            )
            self.assertEqual(result.status_code, 200, result.text)
            return result.json["items"]

        self.assertEqual(monitor()[0]["sha"], self.head)
        with patch.dict(os.environ, AI_GIT_TARGETS="[]"):
            self.assertFalse(monitor())
        denied = self.client.post(
            BASE + "/agents/cfw/react-node/profile",
            headers={**ALICE, "X-AI-Workflow": "bad"},
            json={"repo": repo},
        )
        self.assertEqual(denied.status_code, 403)
        read("Evaluations", 400)
        read("Code Analysis", 403, repo=self.ids["fleat"])
        self.assertEqual(read("Code Analysis", repo=repo)["revision"], self.head)
        for view in ("Test Execution", "Browser Debugging"):
            read(view, 403, repo=repo)
        self.profiles[0]["skills"]["react_express"] += [
            "test_generation",
            "test_execution",
            "browser_debug",
            "api_contract_review",
        ]
        for view in ("Test Execution", "Browser Debugging"):
            self.assertEqual(read(view, repo=repo)["revision"], self.head)
        self.profiles[0]["skills"].pop("react_express")
        read("Knowledge", 403)

    def test_workflow_link(self):
        session = self.client.post(
            BASE + "/sessions", headers=ALICE, json={"agent_id": "cfw"}
        ).json["session_id"]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + session, headers=ALICE)
        turn = self.client.post(
            BASE + "/chat",
            headers=ALICE,
            json={"session_id": session, "message": "Review React hooks private-question"},
        )
        self.assertEqual(turn.status_code, 200, turn.text)
        wid = turn.json["workflow_id"]
        response = self.client.post(
            BASE + "/agents/cfw/react-node/profile",
            headers={**ALICE, "X-AI-Workflow": wid},
            json={"repo": self.ids["cfw"]},
        )
        self.assertEqual(response.status_code, 200, response.text)

        def trace():
            reply = self.client.post(
                BASE + "/react-node/monitor",
                headers=ALICE,
                json={"view": "trace", "project": "cfw", "workflow_id": wid},
            )
            self.assertEqual(reply.status_code, 200, reply.text)
            self.assertNotIn("private-question", reply.text)
            return {r["skill"]: r for r in reply.json["items"]}

        result = trace()
        self.assertEqual(result["profile"]["sha"], self.head)
        self.assertEqual(result["web_review"]["session_id"], session)
        self.assertEqual(result["profile"]["workflow_id"], wid)
        self.assertEqual(result["profile"]["outcome"], "partial")
        with patch.dict(os.environ, AI_GIT_TARGETS="[]"):
            self.assertNotIn("profile", trace())

    def test_web_sync(self):
        self.profiles[0]["skills"]["git"].append("git_repository_sync")
        self.profiles[0]["skills"]["react_express"].append("dependency_analysis")
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        rid = self.ids["cfw"]
        saved = self.client.post(
            BASE + "/agents/cfw/git/repositories/save",
            headers=ALICE,
            json={**self.payload, "revision": 1, "repository_id": rid},
        )
        self.assertEqual(saved.status_code, 200, saved.text)

        def sync(code=200):
            res = self.client.post(
                BASE + f"/agents/cfw/git/repositories/{rid}/sync",
                headers=ALICE,
                json={"action": "run", "ref": "main"},
            )
            self.assertEqual(res.status_code, code, res.text)
            return res.json

        sync()
        self.assertTrue(sync()["reused"])
        self.assertTrue(self.profile()["cached"])
        (self.root / "apps/ui/package.json").write_text('{"dependencies":{"react":"19.0.0"}}')
        (self.root / "apps/api/routes.ts").unlink()
        self.command("add", ".")
        self.command("commit", "-qm", "upgrade")
        with patch("services.ai_agent.git.indexing.publish", side_effect=RuntimeError):
            sync(503)
        with connect(app.config["AI_DATABASE"]) as db:
            self.assertEqual(
                {
                    row["sha"]
                    for row in db.execute(
                        "SELECT sha FROM ai_agent_project_profiles WHERE repository_id=%s", (rid,)
                    )
                },
                {self.head},
            )
        sync()
        self.assertIn("19.0.0", str(self.profile()))
        graph = self.client.post(
            BASE + "/agents/cfw/react-node/dependency_analysis", headers=ALICE, json={"repo": rid}
        ).json
        self.assertTrue(graph["cached"])
        self.assertNotIn("routes.ts", str(graph))

    def test_changes(self):
        self.command("branch", "baseline")
        self.payload["refs"].append("baseline")
        os.environ["AI_GIT_TARGETS"] = json.dumps(self.targets)
        saved = self.client.post(
            BASE + "/agents/cfw/git/repositories/save",
            headers=ALICE,
            json={**self.payload, "repository_id": self.ids["cfw"], "revision": 1},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        (self.root / "apps/reply.mjs").write_text(
            "export function reply(data) { return data.reply.trim() }"
        )
        (self.root / "apps/reply.test.mjs").write_text(
            "import {reply} from './reply.mjs'; reply({})"
        )
        (self.root / "apps/App.tsx").write_text(
            "import fs from 'node:fs'; import x from '../hidden/private'; "
            "const x1=<img />; fs.readFileSync('a');"
        )
        self.command("add", ".")
        self.command("commit", "-qm", "regression")
        head = self.command("rev-parse", "HEAD")

        def post(skill="code_review", code=200, **kwargs):
            app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
            r = self.client.post(
                BASE + "/agents/cfw/react-node/" + skill,
                headers=ALICE,
                json=dict(
                    {
                        "repo": self.ids["cfw"],
                        "revision": head,
                        "base": "baseline",
                        "base_revision": self.head,
                    },
                    **kwargs,
                ),
            )
            self.assertEqual(r.status_code, code, r.text)
            return r.json

        post(code=403)
        skills = self.profiles[0]["skills"]
        skills["react_express"] = ["code_review", "architecture_review", "react_performance"]
        result = post()
        self.assertEqual(result["affected_tests"], ["apps/reply.test.mjs"])
        self.assertEqual(result["findings"][0]["rule"], "unchecked_reply")
        self.assertEqual(result["findings"][0]["severity"], "high")
        self.assertEqual(len(result["findings"]), 4)
        self.assertNotIn("private", str(result))
        self.assertEqual(len(post("architecture_review")["findings"]), 1)
        self.assertEqual(len(post("react_performance")["findings"]), 1)
        self.assertFalse(post(base="main", base_revision=head)["findings"])
        post(code=409, revision=self.head)
        post(code=409, base_revision=head)
        skills["git"].remove("git_diff_analysis")
        post(code=403)

    def test_contract_scope(self):
        def trace(skills, code=200, **changes):
            self.profiles[0]["skills"]["react_express"] = skills
            app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
            reply = self.client.post(
                BASE + "/agents/cfw/react-node/api_contract_review",
                headers=ALICE,
                json={"repo": self.ids["cfw"], **changes},
            )
            self.assertEqual(reply.status_code, code, reply.text)
            return reply.json

        (self.root / "apps/Chat.tsx").write_text(CLIENT)
        (self.root / "apps/api/server.ts").write_text(SERVER)
        (self.root / "hidden/Private.js").write_text(SERVER.replace("reply", "hiddenField"))
        self.command("add", ".")
        self.command("commit", "-qm", "request trace")
        client = ["api_contract_review"]
        both = client + ["express_route_analysis"]
        trace(["express_route_analysis"], 403)
        trace(both, 403, repo=self.ids["fleat"])
        trace(both, 409, revision=self.head)
        result = trace(both)
        self.assertFalse(result["cached"])
        self.assertTrue(trace(both)["cached"])
        self.assertEqual(len(result["profile"]["routes"]), 1)
        self.assertNotIn("hiddenField", str(result))
        limited = trace(client)
        self.assertTrue(limited["partial"])
        self.assertIn("backend_grant_missing", limited["profile"]["limitations"])
        self.assertNotIn("server.ts", str(limited))
        self.assertNotIn("authorize", str(limited))
        self.assertEqual(limited["profile"]["routes"], {})
        self.assertTrue(limited["profile"]["traces"])
        trace(["web_review"], 403)
        self.command("commit", "--allow-empty", "-qm", "move")
        trace(both, 409, revision=result["revision"])


CLIENT = """function Chat(){
 const [answer,setAnswer]=useState('');
 async function send(){
   const res=await fetch('/api/chat?q=secret',{method:'post',body:JSON.stringify({message:'x'})});
   const body=await res.json();
   setAnswer(body.answer);
 }
 return <main><input onKeyDown={e=>e.key==='Enter'&&send()}/><button onClick={send}/>{answer}</main>
}"""
SERVER = """const app=express();
const router=express.Router();
function authorize(req,res,next){next()}
function send(req,res){
 const message=req.body.message;
 return res.status(201).json({reply:'secret'});
}
app.use('/api',authorize,router);
router.post('/chat',send);"""


BROKEN = """function Chat({prompt}) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  async function send() {
    setLoading(true);
    setRows(null);
    setRows(await load(prompt));
    setLoading(false);
  }
  return <main>
    <input value={prompt} onKeyDown={e => e.key === 'Enter' && send()} />
    <button onClick={send}>Send</button>
    {rows.map(row => <Reply key={row.id} text={row.text}/>)}
  </main>;
}"""


class WebGraph(unittest.TestCase):
    def build(self, files, skill="dependency_analysis"):
        from time import monotonic

        from services.ai_agent.agents import web_graph

        snapshot = unittest.mock.Mock(sha="a" * 40)
        snapshot.policy.paths = ["*"]
        snapshot.policy.options = ["source", "configuration", "documentation"]
        snapshot.adapter.files.return_value = [(path, None) for path in files]
        snapshot.adapter.deadline = monotonic() + 5
        snapshot.adapter.file.side_effect = lambda sha, path: files[path].encode()
        with patch("subprocess.Popen", side_effect=AssertionError):
            return web_graph.build(snapshot, skill)

    def contract(self, client=CLIENT, server=SERVER, **extra):
        return self.build(
            {
                "Chat.tsx": client,
                "server.js": server,
                "package.json": '{"dependencies":{"express":"^5.0.0"}}',
                **extra,
            },
            "api_contract_review",
        )

    def test_contract_submit_and_render(self):
        for key, expected in [("answer", ["response_field_missing"]), ("reply", [])]:
            report = self.contract(CLIENT.replace("body.answer", "body." + key))
            self.assertFalse(report["runtime_observed"])
            self.assertEqual(report["confidence"], "candidate")
            (trace,) = report["traces"]
            self.assertEqual((trace["method"], trace["url"]), ("POST", "/api/chat"))
            self.assertEqual(trace["payload"], {"message": "string"})
            self.assertNotIn("secret", str(report))
            (candidate,) = trace["candidates"]
            route = report["routes"][candidate]
            self.assertEqual([h["name"] for h in route["handlers"]], ["authorize", "send"])
            self.assertEqual(route["mounts"][0]["prefix"], "/api")
            self.assertEqual(route["mounts"][0]["line_start"], 8)
            self.assertEqual(route["body_keys"][0]["key"], "message")
            self.assertEqual([r["status"] for r in route["responses"]], [201])
            self.assertEqual(route["responses"][0]["shape"], {"reply": "string"})
            self.assertEqual({r["trigger"] for r in trace["renders"]}, {"Enter", "click"})
            for render in trace["renders"]:
                self.assertEqual(render["consumer"]["keys"], [key])
                self.assertEqual(render["findings"][candidate], expected)
                self.assertEqual(render["handlers"][-1]["line_start"], 3)
                self.assertEqual(render["consumer"]["decode"]["line_start"], 5)
                self.assertEqual(render["write"]["line_start"], 6)
                self.assertEqual(render["render"]["line_start"], 8)

    def test_contract_failures_and_overlap(self):
        server = """const app=express();
app.post('/api/:action',(req,res)=>res.status(401).json({error:'secret'}));
app.post('/api/chat',(req,res)=>res.send('<html>secret</html>'));
app.get('/api/chat',(req,res)=>res.json({answer:'ignore'}));
app.post('/api/chat',(req,res)=>res.redirect('https://secret.invalid/signin'));"""
        report = self.contract(server=server)
        self.assertIn("ambiguous_route", report["limitations"])
        self.assertNotIn("secret", str(report))
        (trace,) = report["traces"]
        self.assertEqual(len(trace["candidates"]), 3)
        issues = trace["renders"][0]["findings"]
        self.assertEqual(
            list(issues.values()),
            [["authentication_or_permission_failure"], ["expected_json"], ["redirect_boundary"]],
        )
        auth = report["routes"]["0"]["responses"][0]
        self.assertEqual(auth["shape"], {"error": "string"})
        self.assertEqual(report["routes"]["3"]["responses"][0]["redirect"]["boundary"], "external")

    def test_contract_proxy_axios_and_socket(self):
        client = """const api=axios.create({baseURL:'/gateway/api'});
function Chat(){
 const [answer,setAnswer]=useState('');
 async function send(){
    const result=await api.post(`/chat/${id}`,{message:'secret'}, {signal, retry:2});
    setAnswer(result.data.reply);
 }
 socket.emit('ping', message);
 return <form onSubmit={send}><input/><button/>{answer}</form>
}"""
        config = r"""export default {server:{proxy:{'/gateway':{
        target:'http://localhost:5000',rewrite: p => p.replace(/^\/gateway/,'')}}}}"""
        report = self.contract(
            client,
            SERVER.replace("'/chat'", "'/chat/:id'") + "socket.on('ping',fn);",
            **{"vite.config.ts": config},
        )
        (trace,) = report["traces"]
        self.assertTrue(trace["retry"] and trace["cancellation"])
        self.assertTrue(trace["proxy"]["strip"])
        self.assertEqual(trace["url"], "/api/chat/:param")
        self.assertEqual(trace["candidates"], ["0"])
        self.assertEqual(trace["renders"][0]["findings"], {"0": []})
        self.assertEqual(len(trace["renders"]), 2)
        self.assertEqual(report["socket_events"][0]["candidates"], [1])

    def test_contract_redirect_and_request_fields(self):
        server = """const app=express();
app.post('/api/chat',(req,res)=>res.redirect(303,'/login'));
app.get('/login',(req,res)=>res.redirect('/login'));"""
        trace = self.contract(server=server)
        redirect = trace["routes"]["0"]["responses"][0]["redirect"]
        self.assertEqual((redirect["method"], redirect["candidates"]), ("GET", ["1"]))
        self.assertEqual(trace["routes"]["1"]["responses"][0]["redirect"]["candidates"], ["1"])
        client = CLIENT.replace("message:", "query:").replace(
            "body:JSON",
            """headers:{
          'Content-Type':'application/json'},body:JSON""",
        )
        result = self.contract(client)
        row = result["traces"][0]
        self.assertEqual(row["content_type"], "application/json")
        self.assertIn("payload_field_missing", row["renders"][0]["findings"]["0"])

    def test_contract_unknown_service_and_limit(self):
        result = self.contract("""axios.post('/api/chat',{}, {baseURL:'https://secret.invalid'});
fetch('/api/chat',options);""")
        self.assertFalse(result["routes"])
        self.assertIn("dynamic_method", result["limitations"])
        self.assertNotIn("secret", str(result))
        result = self.contract("fetch('/chat');" * 140)
        self.assertEqual(len(result["traces"]), 128)
        self.assertIn("contract_limit", result["limitations"])

    def test_contract_boundaries(self):
        report = self.contract(
            """fetch('/api/ai-agent/chat');fetch('https://secret.invalid/chat');
fetch(url);fetch('/unknown'); fetch('/api/chat',{method:verb});""",
            "const app=express(); app.get('/api/ai-agent/chat',handler)",
        )
        self.assertEqual(
            [row["boundary"] for row in report["traces"]],
            ["flask", "external", "dynamic", "local", "local"],
        )
        self.assertEqual(report["routes"], {})
        self.assertNotIn("secret", str(report))
        self.assertTrue(
            {"unmatched_request", "dynamic_method", "unresolved_render"}
            <= set(report["limitations"])
        )

    def server(self, skill, version="^4.18.0", clean=False):
        code = """import {load} from './store';
export async function show(req,res,next){
  if (!req.params.id) res.status(400).send('bad');
  const rows=await load(req.body.ids);
  res.json(rows);
}"""
        if clean:
            code = (
                code.replace(") res.status", ") return res.status")
                .replace("const rows", "try { const rows")
                .replace("res.json(rows);", "res.json(rows); } catch(err){ next(err); }")
            )
        files = {
            "package.json": json.dumps(
                {"dependencies": {"express": version}, "engines": {"node": "16.x"}}
            ),
            "app.js": """import api from './api';
const app=express();
function authorize(req,res,next){next()}
app.use(authorize);
app.use('/api',api);
app.use((err,req,res,next)=>res.status(500).end());
app.listen(8080);
io.on('connection',socket=>socket.on('ping',()=>socket.emit('pong')));""",
            "api.js": """const router=express.Router();
const users=require('./users');
router.use('/v1',users);
export default router;""",
            "users.ts": """import {show} from './controller';
const users=Router();
const validate=(req,res,next)=>next();
users.post('/users/:id',validate,show);
module.exports=users;""",
            "controller.ts": code,
            "store.ts": """export async function load(ids){
 await db.beginTransaction();
 try {
   const rows=await Promise.all(ids.map(id=>db.query('SELECT secret',id)));
   await db.commit();
   cache.del('private');
   return rows;
 } catch(e){ await db.rollback(); throw e; }
}""",
        }
        return self.build(files, skill)

    def test_nested_routes_and_response_branches(self):
        report = self.server("express_route_analysis")
        (route,) = report["routes"]
        self.assertEqual((route["method"], route["route"]), ("POST", "/api/v1/users/:id"))
        self.assertEqual([h["name"] for h in route["handlers"]], ["authorize", "validate", "show"])
        self.assertEqual(route["handlers"][-1]["definition"]["path"], "controller.ts")
        rows = report["observations"]
        self.assertEqual(
            [(r["source"], r["key"]) for r in rows if r["kind"] == "input"],
            [("params", "id"), ("body", "ids")],
        )
        self.assertEqual(
            [r["event"] for r in rows if r["kind"] == "socket_event"],
            ["connection", "ping", "pong"],
        )
        (finding,) = report["findings"]
        self.assertEqual((finding["kind"], finding["line_start"]), ("possible_duplicate_send", 5))
        self.assertFalse(self.server("express_route_analysis", clean=True)["findings"])
        clean = self.build(
            {
                "a.js": """const app=express();
app.get('/',(req,res)=>{if(req.query.id)return res.send('ok');res.end()});
app.post('/',(req,res)=>{if(req.body)res.json({});else res.end()});"""
            },
            "express_route_analysis",
        )
        self.assertEqual(len(clean["routes"]), 2)
        self.assertFalse(clean["findings"])

    def test_middleware_versions(self):
        for version, mode in [
            ("^4.18.2", "manual"),
            ("5.1.0", "automatic"),
            (">=4", "unknown"),
            (None, "unknown"),
        ]:
            report = self.server("express_middleware_review", version)
            handlers = report["routes"][0]["handlers"]
            self.assertEqual(
                [h["kind"] for h in handlers],
                ["authorization_candidate", "validation_candidate", "handler"],
            )
            self.assertEqual(handlers[-1]["rejection"], mode)
            self.assertEqual("unknown_express_version" in report["limitations"], mode == "unknown")
            self.assertEqual(bool(report["findings"]), mode == "manual")
            self.assertEqual(report["observations"][-1]["handler"]["kind"], "error_handler")
        safe = self.server("node_async_analysis", clean=True)
        self.assertFalse(safe["findings"])
        self.assertEqual(safe["routes"][0]["handlers"][-1]["rejection"], "catch_next_candidate")

    def test_data_flow(self):
        report = self.server("database_query_review")
        self.assertEqual([r["kind"] for r in report["findings"]], ["possible_query_fanout"])
        flow = report["routes"][0]["handlers"][-1]["data_flow"]
        self.assertEqual(
            [r["method"] for r in flow], ["beginTransaction", "query", "commit", "del", "rollback"]
        )
        self.assertNotIn("SELECT", str(report))
        self.assertNotIn("private", str(report))
        safe = self.build(
            {"a.js": "async function load(ids){return db.findMany(ids)}"}, "database_query_review"
        )
        self.assertFalse(safe["findings"])

    def test_node_lifetimes(self):
        bad = """function handle(){
 bus.on('tick',onTick); setInterval(refresh, 10);
 fs.readFileSync('file'); fetch(url);
 stream.pipe(out); task().then(done);
 ids.forEach(async id=>load(id));
}"""
        good = """function handle(){
 bus.once('tick',onTick); bus.on('data',fn); bus.off('data',fn);
 const t=setInterval(refresh,10); clearInterval(t);
 stream.once('error',fail); stream.pipe(out); task().then(done).catch(fail);
}"""
        for skill, expected in {
            "node_memory_analysis": {"possible_listener_accumulation", "interval_cleanup_unseen"},
            "node_async_analysis": {"check_stream_error", "unobserved_rejection", "async_for_each"},
            "node_runtime_analysis": {"possible_event_loop_block", "check_fetch_support"},
        }.items():
            report = self.build({"a.js": bad, "package.json": '{"engines":{"node":"16.x"}}'}, skill)
            self.assertFalse(report["runtime_observed"])
            self.assertEqual({r["kind"] for r in report["findings"]}, expected)
            self.assertFalse(self.build({"a.js": good}, skill)["findings"])

    def test_node_bounds_and_fallthrough(self):
        report = self.build(
            {
                "a.js": """const app=express();
app.get('/',(req,res)=>{if(!req.query.id) return; res.end()});
app.use('/a', (req,res,next)=>next());
app.get('/a', (req,res)=>res.json({}));"""
            },
            "express_route_analysis",
        )
        self.assertEqual([r["kind"] for r in report["findings"]], ["return_without_response"])
        self.assertEqual([len(r["handlers"]) for r in report["routes"]], [1, 2])
        repeated = self.build(
            {"a.js": "const app=express();" + "app.use(auth);" * 65}, "express_middleware_review"
        )
        self.assertIn("middleware_limit", repeated["limitations"])
        oversized = self.build({"a.js": "work();" * 2600}, "node_runtime_analysis")
        self.assertIn("server_limit", oversized["limitations"])

    def test_unknown_mounts(self):
        report = self.build(
            {
                "a.js": """import missing from './inaccessible';
const app=express();
const unknown=require();
app.use('/api',missing);
app.get(dynamic(),handle);
app.post('/ok',handle);"""
            },
            "express_route_analysis",
        )
        self.assertNotIn("inaccessible", str(report))
        self.assertEqual([r["route"] for r in report["routes"]], ["/ok"])
        self.assertTrue(
            {"dynamic_route", "unresolved_handler", "unknown_express_version"}
            <= set(report["limitations"])
        )
        cycle = self.build(
            {"a.js": "const app=express(); app.use('/',app);"}, "express_route_analysis"
        )
        self.assertIn("mount_depth", cycle["limitations"])

    def test_labeled_graph(self):
        files = {
            "package.json": (
                '{"workspaces":["packages/*"],"dependencies":{"react":"^19.0.0"},'
                '"scripts":{"build":"touch marker"}}'
            ),
            "packages/lib/package.json": '{"name":"@app/lib","main":"index.ts"}',
            "packages/lib/index.ts": (
                'export type T = string;\nexport { run as start } from "../../b";'
            ),
            "a.tsx": (
                'import type { T as Label } from "@app/lib";\n'
                'import { run as go } from "./b";\n'
                "export function App(){\n go(); return <main/>;\n}"
            ),
            "b.js": 'const view = require("./view");\nexports.run = view;',
            "view.jsx": (
                'export function App(){return <div/>}\nimport("./a");\n'
                'import(name);\nimport React from "react";'
            ),
        }
        symbols = self.build(files, "typescript_analysis")
        actual = {
            (p, n["name"], n["line_start"], n["line_end"])
            for p, f in symbols["files"].items()
            for n in f["nodes"]
            if n["kind"] == "declaration"
        }
        self.assertEqual(
            actual,
            {
                ("a.tsx", "App", 3, 5),
                ("view.jsx", "App", 1, 1),
                ("b.js", "view", 1, 1),
                ("packages/lib/index.ts", "T", 1, 1),
            },
        )
        nodes = symbols["files"]["a.tsx"]["nodes"]
        self.assertEqual({n["kind"] for n in nodes if n.get("name") == "go"}, {"call", "reference"})
        binding = next(n for n in nodes if n["kind"] == "import" and n["line_start"] == 2)
        self.assertEqual(
            {n["target_byte"] for n in nodes if n.get("name") == "go"}, {binding["byte_start"]}
        )
        self.assertIn("exports.run", str(symbols))
        graph = self.build(files)
        edges = graph["edges"]
        self.assertEqual(
            [(e["path"], e["line_start"], e["kind"], e["target"]) for e in edges],
            [
                ("a.tsx", 1, "import", "packages/lib/index.ts"),
                ("a.tsx", 2, "import", "b.js"),
                ("b.js", 1, "require", "view.jsx"),
                ("packages/lib/index.ts", 2, "reexport", "b.js"),
                ("view.jsx", 2, "dynamic", "a.tsx"),
                ("view.jsx", 3, "dynamic", None),
                ("view.jsx", 4, "import", None),
            ],
        )
        self.assertTrue(edges[0]["type_only"])
        self.assertEqual(edges[0]["bindings"][0]["alias"], "Label")
        self.assertEqual(edges[3]["bindings"][0]["alias"], "start")
        self.assertEqual(edges[-1]["declared_version"], "^19.0.0")
        self.assertEqual(graph["unresolved"], 2)
        self.assertEqual(
            graph["consumers"]["b.js"],
            [
                {"path": "a.tsx", "depth": 1},
                {"path": "packages/lib/index.ts", "depth": 1},
                {"path": "view.jsx", "depth": 2},
            ],
        )

    def test_limits_and_git_adapter(self):
        from time import monotonic

        from services.ai_agent.git import impact, javascript, parser

        with self.assertRaises(TimeoutError):
            javascript.inspect("x.ts", b"let x", monotonic() - 1)
        graph = self.build(
            {"x.ts": "function {", "huge.js": "x" * 262145, ".env.js": "export const hidden=1"}
        )
        self.assertEqual(graph["files"], {"x.ts": {"error": "syntax"}})
        self.assertIn("unreadable_or_invalid", graph["limitations"])
        chain = self.build({f"{i}.js": f'require("./{i + 1}")' for i in range(11)})
        self.assertIn("depth_limit", chain["limitations"])
        self.assertEqual(len(chain["consumers"]["10.js"]), 8)
        self.assertEqual(
            parser.parse("abc.jsx", b"function App(){return <div/>}")[0]["symbols"][0][0], "App"
        )
        edges = list(
            impact.dependencies(
                {
                    "foo.jsx": {"body": 'export * from "./bar";'},
                    "bar.js": {"body": 'require("./foo")'},
                },
                monotonic() + 1,
            )
        )
        self.assertEqual(
            edges, [("foo.jsx", 1, "reexport", "bar.js"), ("bar.js", 1, "require", "foo.jsx")]
        )

    def react(self, source, skill):
        result = self.build({"Chat.tsx": source}, "react_" + skill)
        self.assertEqual(result["mode"], "static")
        self.assertFalse(result["browser_reproduced"])
        (component,) = result["files"]["Chat.tsx"]["components"]
        for finding in component["findings"]:
            self.assertTrue(finding["regression"])
            self.assertIn(finding["severity"], ("info", "medium", "high"))
        return component["observations"], {f["code"]: f for f in component["findings"]}

    def test_render_paths(self):
        paths, issues = self.react(BROKEN, "render_debug")
        self.assertEqual(issues["null_render"]["severity"], "high")
        self.assertEqual(issues["null_render"]["line_start"], 13)
        traces = [p for p in paths if p["phase"] == "empty"]
        self.assertEqual(
            [
                (
                    p["trigger"],
                    p["line_start"],
                    p["handlers"][-1]["line_start"],
                    p["handlers"][-1]["line_end"],
                    p["write"]["line_start"],
                    p["render"]["line_end"],
                )
                for p in traces
            ],
            [("Enter", 11, 4, 9, 6, 13), ("click", 12, 4, 9, 6, 13)],
        )
        for path in traces:
            for key, expected in [("write", "setRows(null)"), ("render", "rows.map")]:
                self.assertEqual(BROKEN[path[key]["byte_start"] : path[key]["byte_end"]], expected)
        observations, issues = self.react(BROKEN, "state_analysis")
        self.assertIn("async_race", issues)
        self.assertEqual(
            [o["phase"] for o in observations if o["kind"] == "transition"],
            ["loading", "empty", "success_candidate", "settled"],
        )
        self.assertTrue(any(o["kind"] == "controlled_input" for o in observations))
        _, issues = self.react(BROKEN, "error_handling")
        self.assertEqual(set(issues), {"boundary_unknown", "null_render", "missing_recovery"})
        self.assertEqual(issues["boundary_unknown"]["confidence"], "unknown")
        children, _ = self.react(BROKEN, "component_analysis")
        self.assertEqual(
            (children[0]["component"], children[0]["props"]), ("Reply", ["key", "text"])
        )

    def test_healthy_and_stable_exception(self):
        healthy = """function Healthy({prompt}) {
          const [rows,setRows]=React.useState([]);
          const ref=useRef(null);
          useEffect(()=>{ref.current?.focus();setRows([])},[]);
          useEffect(()=>{subscribe(prompt); return ()=>unsubscribe(prompt)},[prompt]);
          return <form><input ref={ref} value={prompt} onChange={change}/>
            <button type="submit">Send</button><p role="status">{rows?.length}</p>
            {rows.map(row=><Reply key={row.id}/>)}</form>
        }"""
        for skill in (
            "hooks_review",
            "render_debug",
            "error_handling",
            "ui_review",
            "state_analysis",
        ):
            observations, issues = self.react(healthy, skill)
            self.assertEqual(issues, {}, skill)
            if skill == "hooks_review":
                self.assertTrue(observations[-1]["cleanup_candidate"])
                self.assertEqual(observations[-1]["dependencies"], ["prompt"])

    def test_effects_and_dynamic_components(self):
        source = """import {useEffect as effect} from 'react';
        const Panel=React.lazy(()=>import('./Panel'));
        const Page=({query})=>{
          const mode=useContext(Theme);
          const [state,dispatch]=useReducer(reduce,init);
          const count=useCounterStore();
          const [n,setN]=useState(0);
          effect(()=>{fetch(query);setN(n+1)},[n]);
          return <Panel mode={mode} />
        }"""
        _, issues = self.react(source, "hooks_review")
        self.assertEqual(
            set(issues), {"opaque_hook", "stale_closure", "update_loop", "cleanup_missing"}
        )
        self.assertIn("query", issues["stale_closure"]["reason"])
        self.assertEqual(issues["opaque_hook"]["confidence"], "unknown")
        sources, _ = self.react(source, "state_analysis")
        self.assertEqual(
            {o["hook"] for o in sources if "hook" in o},
            {"useContext", "useCounterStore", "useState", "useReducer"},
        )
        _, issues = self.react(source, "component_analysis")
        self.assertEqual(issues["lazy_component"]["confidence"], "unknown")

    def test_ui_evidence(self):
        source = """function List({items,error}){
          return <div onClick={click} style={{display:'none'}}>
            <span>{error}</span><img src="x"/>
            {items.map((item,index)=><Row key={index}/>)}
          </div>
        }"""
        _, issues = self.react(source, "ui_review")
        self.assertEqual(
            set(issues),
            {
                "feedback_announcement",
                "image_alt",
                "keyboard_access",
                "hidden_content",
                "unstable_key",
            },
        )

    def test_react_component_resolution_and_form(self):
        graph = self.build(
            {
                "App.tsx": 'import {Chat as Form} from "./Chat";function App(){return <Form/>}',
                "Chat.tsx": BROKEN,
            },
            "react_component_analysis",
        )
        app = graph["files"]["App.tsx"]["components"][0]
        self.assertEqual(
            app["observations"][0]["target"], {"path": "Chat.tsx", "name": "Chat", "byte_start": 0}
        )
        self.assertIn("unresolved_component", graph["limitations"])
        form = """function Chat(){
          const [rows,setRows]=useState([]);
          const [error,setError]=useState(null);
          async function submit(){
            setRows(null);
            try { setRows(await load()) } catch(e) { setError(e) }
          }
          return <form onSubmit={submit}><input/><button>Send</button>{rows?.length}</form>
        }"""
        _, issues = self.react(form, "error_handling")
        self.assertFalse(issues)
        transitions, _ = self.react(form, "state_analysis")
        self.assertIn("error", [t.get("phase") for t in transitions])
        paths, _ = self.react(form.replace("rows?.length", "rows.length"), "render_debug")
        self.assertEqual({p["trigger"] for p in paths}, {"Enter", "click"})


class ChangeMetrics(unittest.TestCase):
    def test_paired_samples(self):
        from uuid import uuid4

        from services.ai_agent.agents.change_review import Request, measure

        a, b = "a" * 40, "b" * 40
        baseline = {"revision": a, "environment": "c" * 64, "values": [99, 100, 101]}

        def report(values, **changes):
            current = {**baseline, "revision": b, "values": values, **changes}
            return measure(
                Request(
                    repo=uuid4(),
                    revision=b,
                    base="main",
                    base_revision=a,
                    metrics=[{"name": "waterfall", "baseline": baseline, "current": current}],
                )
            )["waterfall"]

        for values, expected in [
            ([109] * 3, "stable"),
            ([111] * 3, "regression"),
            ([1, 150, 190], "inconclusive"),
        ]:
            result = report(values)
            self.assertEqual(result, report(values))
            self.assertEqual(result["outcome"], expected)
            self.assertEqual(
                (result["baseline"], result["samples"], result["unit"]), (100, 3, "ms")
            )
        for values in ([-1] * 3, [True] * 3, [float("nan")] * 3, [0]):
            with self.assertRaises(ValidationError):
                report(values)
        with self.assertRaises(providers.Unavailable):
            report([100] * 3, environment="e" * 64)

    def test_changed_lines_only(self):
        from time import monotonic

        from services.ai_agent.agents.change_review import scan

        raw = b"""const value = obj!.value
try { submit() } catch {}
ReactDOM.render(view, root)
useEffect(() => setCount(count + 1))
const label = '<img />'
"""
        findings = list(scan("a.tsx", raw, {1, 2, 3, 4, 5}, "code_review", monotonic() + 2))
        self.assertEqual(
            [f["rule"] for f in findings],
            ["unsafe_assertion", "silent_failure", "legacy_render", "effect_loop"],
        )
        self.assertTrue(all(f["confidence"] and f["remediation"] for f in findings))
        self.assertFalse(list(scan("a.tsx", raw, {5}, "code_review", monotonic() + 2)))
