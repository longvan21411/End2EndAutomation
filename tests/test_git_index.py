import os
import unittest
from unittest.mock import patch

from app import app
from services.ai_agent.git import indexing
from services.ai_agent.rag import embeddings, ingest
from services.ai_agent.storage.database import connect
from tests import test_git_agent as git
from tests.test_ai_chat import ALICE, BOB


@unittest.skipUnless(os.getenv("RUN_AI_RAG"), "requires disposable PostgreSQL and ChromaDB")
class Index(unittest.TestCase):
    setUp = git.Repositories.setUp
    command = git.Repositories.command
    project = git.Repositories.project

    def test_generation(self):
        source = "import sys\nclass Example:\n    def answer(self):\n        return 42\n"
        files = {
            "a.py": source,
            "b.py": source,
            "a.ts": 'import {x} from "./x";\nexport function answer(){ return x; }',
            "a.cs": "using System;\nclass Test {\n public int Answer(){return 42;}\n}",
            "broken.py": "def broken(\n",
            "config.json": '{"mode":"test"}',
            "auth.json": '{"password":"hidden"}',
            "skip.rs": "ignored",
            "vendor/skip.py": source,
            "auto.g.cs": "class Auto {}",
            "binary.ts": "\x00",
            "huge.py": "x" * 262145,
            ".env": "private",
        }
        for path, text in files.items():
            file = self.root / path
            file.parent.mkdir(exist_ok=True)
            file.write_text(text)
        self.command("add", ".")
        self.command("commit", "-qm", "index")
        self.payload["options"].append("configuration")
        self.project([indexing.SKILL])
        endpoint = self.url + "/" + self.rid + "/index"

        def run(ref="main", user=ALICE):
            return self.client.post(endpoint, headers=user, json={"ref": ref})

        def jobs():
            return self.client.get(endpoint, headers=ALICE).json["jobs"]

        self.assertEqual(run("other").status_code, 403)
        self.assertEqual(run(user=BOB).status_code, 403)
        self.assertEqual(self.client.get(endpoint, headers=BOB).status_code, 403)
        self.assertEqual(
            self.client.get(endpoint.replace("/cfw/", "/general/"), headers=ALICE).status_code, 403
        )
        with patch.dict(app.config, AI_AGENT_ADMINS="bob"):
            self.assertEqual(run().status_code, 403)
        first = run()
        self.assertEqual(first.status_code, 200, (first.json, jobs()))
        old = jobs()[0]
        self.assertEqual(old["sha"], self.command("rev-parse", "HEAD"))
        self.assertEqual(old["counts"]["files"], 6)
        self.assertEqual(old["counts"]["syntax fallback"], 1)
        self.assertEqual(old["counts"]["sensitive content"], 1)
        self.assertEqual(old["counts"]["generated or vendor"], 2)
        self.assertEqual(old["counts"]["oversized"], 1)
        db = self.enterContext(connect(app.config["AI_DATABASE"]))

        def chunks():
            return db.execute(
                """SELECT path,content,vector_id,line_start,line_end FROM ai_git_chunks
                   JOIN ai_git_files USING(file_id) JOIN ai_git_index_jobs USING(job_id)
                   WHERE repository_id=%s ORDER BY path,ordinal""",
                (self.rid,),
            ).fetchall()

        rows = chunks()
        self.assertEqual(len(rows), old["counts"]["verified"])
        self.assertEqual(len({r["vector_id"] for r in rows}), len(rows))
        for r in rows:
            self.assertEqual(
                r["content"],
                "".join(files[r["path"]].splitlines(True)[r["line_start"] - 1 : r["line_end"]]),
            )
        self.assertEqual(old["tokens"], embeddings._embed([r["content"] for r in rows])[1])
        symbols = db.execute(
            """SELECT name,line_start,line_end,imports FROM ai_git_symbols
            JOIN ai_git_files USING(file_id) WHERE job_id=%s""",
            (old["job_id"],),
        ).fetchall()
        self.assertEqual(
            {s["name"] for s in symbols},
            {"Example", "Example.answer", "Test", "Test.Answer", "answer"},
        )
        self.assertTrue(all(s["imports"] for s in symbols))
        self.assertIn(
            {"name": "Example.answer", "line_start": 3, "line_end": 4, "imports": ["import sys"]},
            symbols,
        )
        store = embeddings.Chroma(
            ingest.Options.model_validate(app.config["AI_RAG"]), "git_source_code"
        )

        def ids(key):
            return store.post(store.collection() + "/get", where={"revision_key": key}, include=[])[
                "ids"
            ]

        self.assertCountEqual(ids(old["job_id"]), [r["vector_id"] for r in rows])
        (self.root / "new.ts").write_text("function next() {}\n" * 45)
        self.command("add", ".")
        self.command("commit", "-qm", "updated")
        write = embeddings.Chroma.write

        def interrupt(store, key, batch):
            write(store, key, batch)
            raise ingest.Unavailable

        with (
            patch.object(embeddings.Chroma, "write", interrupt),
            patch.object(embeddings.Chroma, "remove", side_effect=ingest.Unavailable),
        ):
            self.assertEqual(run().status_code, 503)
        ready, failed = jobs()
        self.assertEqual(ready, old)
        self.assertEqual(failed["state"], "failed")
        self.assertGreater(failed["tokens"], 0)
        self.assertEqual(len(ids(failed["job_id"])), 32)
        self.assertEqual(rows, chunks())
        # Simulate a worker killed after a partial upsert, before failure handling.
        db.execute(
            "UPDATE ai_git_index_jobs SET state='running' WHERE job_id=%s", (failed["job_id"],)
        )
        self.assertEqual(run().status_code, 200)
        current = jobs()[0]
        self.assertEqual(current["counts"]["files"], 7)
        self.assertFalse(ids(old["job_id"]))
        self.assertFalse(ids(failed["job_id"]))
        self.assertTrue(run().json["reused"])
        self.assertEqual(jobs()[0], current)
        self.assertEqual(len(jobs()), 2)
        with db.transaction():
            db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,7))", (self.rid,))
            self.assertEqual(run().status_code, 409)
        with patch.dict(os.environ, AI_GIT_TARGETS="[]"):
            self.assertEqual(run().status_code, 403)
        store.remove(current["job_id"])
        self.assertFalse(run().json["reused"])
        self.assertEqual(len(ids(jobs()[0]["job_id"])), len(chunks()))
        self.assertEqual(
            self.client.post(
                self.url + "/save",
                headers=ALICE,
                json=dict(self.payload, repository_id=self.rid, revision=1, paths=["*"]),
            ).status_code,
            200,
        )
        self.assertFalse(chunks())
        self.assertFalse(jobs())

    def test_sync(self):
        from concurrent.futures import ThreadPoolExecutor

        from services.ai_agent import run_git_sync
        from services.ai_agent.git import parser, providers, synchronization

        self.target["refs"].append("topic")
        for name in ["a", "b", "c"]:
            (self.root / f"{name}.py").write_text(f"def {name}(): pass\n")
        self.command("add", ".")
        self.command("commit", "-qm", "start")
        self.command("branch", "topic")
        self.project([indexing.SKILL, synchronization.SKILL])
        url = self.url + "/" + self.rid + "/sync"
        db = self.enterContext(connect(app.config["AI_DATABASE"]))

        def sync(action="run", ref="main", user=ALICE, **kw):
            return self.client.post(url, headers=user, json={"action": action, "ref": ref, **kw})

        def status():
            return sync("status").json

        def ready():
            return db.execute(
                """SELECT job_id,sha,counts FROM ai_git_index_jobs
              WHERE repository_id=%s AND ref='main' AND state='ready'""",
                (self.rid,),
            ).fetchone()

        self.assertEqual(sync(user=BOB).status_code, 403)
        self.assertEqual(sync(ref="forbidden").status_code, 403)
        self.enterContext(patch.dict(app.config, AI_SCHEDULED_SUBJECTS=""))
        self.assertEqual(sync("schedule").status_code, 403)
        app.config["AI_SCHEDULED_SUBJECTS"] = "alice"
        self.assertEqual(sync("schedule", minutes=1).status_code, 400)
        self.assertFalse(status()["schedule"])
        first_result = sync()
        self.assertEqual(first_result.status_code, 200, (first_result.json, status()))
        first = ready()
        for view in ("status", "documents", "explorer", "overview"):
            payload = {"view": view, "project": "cfw"}
            result = self.client.post(git.BASE + "/git/monitor", headers=ALICE, json=payload)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertNotIn("def a()", result.text)
            if view == "overview":
                self.assertGreater(result.json["indexing_tokens"], 0)
                self.assertGreaterEqual(result.json["chunks"], 3)
                self.assertTrue(result.json["last_sync"])
                continue
            row = next(r for r in result.json["items"] if r["name"] == self.payload["name"])
            if view == "explorer":
                self.assertEqual(len(row["vectors"]), 3)
                self.assertEqual(row["vectors"][0]["revision_key"], row["sample_job"])
            if view == "status":
                self.assertEqual(row["freshness"], "current")
            if view == "documents":
                self.assertEqual(row["jobs"][0]["counts"]["files"], 3)
            self.assertNotIn(
                self.payload["name"],
                self.client.post(git.BASE + "/git/monitor", headers=BOB, json=payload).text,
            )
        self.assertEqual(status()["freshness"], "current")
        with patch.object(embeddings, "embed_with_usage", side_effect=AssertionError):
            self.assertTrue(sync().json["reused"])
        with db.transaction():
            db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,8))", (self.rid + ":main",)
            )
            self.assertEqual(sync().status_code, 409)
        self.command("mv", "a.py", "renamed.py")
        (self.root / "b.py").unlink()
        (self.root / "c.py").write_text("def newer(): pass\n")
        (self.root / "d.py").write_text("def added(): pass\n")
        self.command("add", ".")
        self.command("commit", "-qm", "changed")
        self.assertEqual(status()["freshness"], "stale")
        with patch.object(indexing, "publish", side_effect=RuntimeError("private")):
            self.assertEqual(sync().status_code, 503)
        self.assertEqual(ready(), first)
        self.assertNotIn("private", str(status()))
        write = embeddings.Chroma.write

        def cancel(store, key, rows):
            write(store, key, rows)
            sync_id = db.execute(
                """SELECT sync_id FROM ai_git_sync_jobs
                WHERE repository_id=%s AND state='running'""",
                (self.rid,),
            ).fetchone()["sync_id"]
            with ThreadPoolExecutor(max_workers=1) as pool:
                response = pool.submit(
                    app.test_client().post,
                    url,
                    headers=ALICE,
                    json={"ref": "main", "action": "cancel", "sync_id": str(sync_id)},
                ).result()
                self.assertTrue(response.json["requested"])

        with patch.object(embeddings.Chroma, "write", cancel):
            self.assertEqual(sync().status_code, 503)
        self.assertEqual(status()["last"]["state"], "cancelled")
        self.assertEqual(ready(), first)

        def revoke(store, key, rows):
            write(store, key, rows)
            os.environ["AI_GIT_TARGETS"] = "[]"

        with patch.dict(os.environ), patch.object(embeddings.Chroma, "write", revoke):
            self.assertEqual(sync().status_code, 503)
        self.assertEqual(ready(), first)
        with patch.object(
            embeddings, "embed_with_usage", wraps=embeddings.embed_with_usage
        ) as embed:
            self.assertEqual(sync().status_code, 200, status())
            self.assertEqual(sum(len(c.args[0]) for c in embed.call_args_list), 2)
        self.assertEqual(ready()["counts"]["reused"], 1)
        self.assertEqual(status()["last"]["previous_sha"], first["sha"])
        self.assertEqual(status()["last"]["cursor_chunks"], 3)
        self.assertEqual(
            {
                r["path"]
                for r in db.execute(
                    "SELECT path FROM ai_git_files WHERE job_id=%s", (ready()["job_id"],)
                )
            },
            {"renamed.py", "c.py", "d.py"},
        )
        with patch.object(parser, "VERSION", "next"):
            self.assertFalse(sync().json["reused"])
            self.assertEqual(ready()["counts"]["reused"], 0)
        self.assertEqual(sync(ref="topic").status_code, 200)
        self.command("branch", "-d", "topic")
        self.assertEqual(sync(ref="topic").status_code, 503)
        self.assertEqual(sync("status", ref="topic").json["freshness"], "unavailable")
        read = git.Repositories.read(self, "symbol_search", ref="topic", query="a")
        self.assertEqual(read.status_code, 403)
        self.command("switch", "--orphan", "replacement")
        (self.root / "new.py").write_text("def replacement(): pass\n")
        self.command("add", ".")
        self.command("commit", "-qm", "new history")
        self.command("branch", "-f", "main", "HEAD")
        self.assertTrue(sync("schedule", minutes=15).json["scheduled"])
        with patch.object(providers.Local, "resolve", side_effect=providers.Unavailable):
            run_git_sync.run_due(app)
        self.assertEqual(status()["schedule"]["failures"], 1)
        self.assertEqual(status()["last"]["state"], "failed")
        run_git_sync.run_due(app)
        self.assertEqual(status()["schedule"]["failures"], 1)
        db.execute(
            "UPDATE ai_git_sync_schedules SET next_run=now() WHERE repository_id=%s", (self.rid,)
        )
        run_git_sync.run_due(app)
        self.assertEqual(status()["last"]["attempt"], 2)
        self.assertEqual(status()["last"]["state"], "completed")
        self.assertEqual(ready()["counts"]["files"], 1)
        self.assertEqual(ready()["sha"], self.command("rev-parse", "HEAD"))
        self.assertFalse(sync("disable").json["scheduled"])
        self.assertFalse(status()["schedule"])
        self.assertTrue(sync("schedule").json["scheduled"])
        with patch.dict(app.config, AI_SCHEDULED_SUBJECTS=""):
            run_git_sync.run_due(app)
        self.assertFalse(status()["schedule"])
