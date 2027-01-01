"""Exercise a populated schema upgrade and cold rollback in the disposable chat cluster."""

import os
import unittest
from pathlib import Path
from uuid import uuid4

from psycopg import sql

from services.ai_agent.config import load_config
from services.ai_agent.storage import database


@unittest.skipUnless(os.getenv("RUN_GIT_UPGRADE") == "1", "disposable PostgreSQL cluster only")
class Upgrade(unittest.TestCase):
    def test_upgrade_and_rollback(self):
        options = load_config()["AI_DATABASE"]
        name = "upgrade_" + uuid4().hex
        saved = name + "_snapshot"
        with database.connect(options) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            target = {**options, "dbname": name}
            paths = sorted(Path(database.__file__).with_name("migrations").glob("*.sql"))
            with database.connect(target) as db:
                db.execute("""CREATE TABLE ai_migrations (
                  version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())""")
                for path in paths:
                    if path.name.startswith("025"):
                        break
                    db.execute(path.read_text())
                    db.execute("INSERT INTO ai_migrations(version) VALUES (%s)", (path.name,))
                    if path.name.startswith("001"):
                        owner = db.execute("""INSERT INTO ai_principals(subject)
                            VALUES ('legacy') RETURNING owner_id""").fetchone()["owner_id"]
                        sid = db.execute(
                            """INSERT INTO ai_sessions(owner_id,title)
                            VALUES (%s,'History') RETURNING session_id""",
                            (owner,),
                        ).fetchone()["session_id"]
                        db.execute(
                            """INSERT INTO ai_messages(session_id,owner_id,sequence,role,content)
                            VALUES (%s,%s,1,'user','Saved question')""",
                            (sid, owner),
                        )
                db.execute(
                    """INSERT INTO ai_documents(owner_id,scope,source,content_hash,status)
                    VALUES (%s,'knowledge','legacy.md','legacy','ready')""",
                    (owner,),
                )
                db.execute("""INSERT INTO ai_git_repositories
                    (project,provider,locator,name,credential,branch,options)
                    VALUES ('cfw','local','old','Legacy','','main','{history}')""")
                db.execute(
                    """INSERT INTO ai_agent_token_usage
                    (owner_id,step,provider,total_tokens,status,usage_source)
                    VALUES (%s,'tools','BMF',10,'ok','provider')""",
                    (owner,),
                )
            admin.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                    sql.Identifier(saved), sql.Identifier(name)
                )
            )
            database.migrate(target)
            database.migrate(target)
            for dbname in (name, saved):
                with database.connect({**target, "dbname": dbname}) as db:
                    if dbname == name:
                        self.assertEqual(
                            db.execute(
                                "SELECT project_revision FROM ai_sessions WHERE session_id=%s",
                                (sid,),
                            ).fetchone()["project_revision"],
                            0,
                        )
                    row = db.execute(
                        """SELECT title,agent_id,content FROM ai_sessions
                       JOIN ai_messages USING(owner_id,session_id)
                       WHERE session_id=%s AND owner_id=%s""",
                        (sid, owner),
                    ).fetchone()
                    self.assertEqual(
                        row,
                        {"title": "History", "agent_id": "general", "content": "Saved question"},
                    )
                    self.assertEqual(
                        db.execute(
                            "SELECT sum(total_tokens) total FROM ai_agent_token_usage"
                        ).fetchone()["total"],
                        10,
                    )
                    self.assertEqual(
                        db.execute("SELECT count(*) n FROM ai_migrations").fetchone()["n"],
                        len(paths) if dbname == name else 24,
                    )
                    self.assertEqual(
                        db.execute("SELECT source FROM ai_documents").fetchone()["source"],
                        "legacy.md",
                    )
                    if dbname == name:
                        self.assertIsNone(db.execute("SELECT 1 FROM ai_web_lessons").fetchone())
                        for name in ("ai_web_operations", "ai_worker_polls"):
                            self.assertIsNone(
                                db.execute(
                                    sql.SQL("SELECT 1 FROM {}").format(sql.Identifier(name))
                                ).fetchone()
                            )
                        self.assertIsNone(db.execute("SELECT 1 FROM ai_agent_jobs").fetchone())
                        self.assertIsNone(
                            db.execute("SELECT 1 FROM ai_agent_project_profiles").fetchone()
                        )
                        self.assertEqual(
                            db.execute("SELECT count(*) AS n FROM ai_official_sources").fetchone()[
                                "n"
                            ],
                            0,
                        )
                        self.assertEqual(
                            db.execute("SELECT writes FROM ai_git_repositories").fetchone()[
                                "writes"
                            ],
                            [],
                        )
                    else:
                        self.assertIsNone(
                            db.execute(
                                "SELECT to_regclass('ai_git_actions') AS actions"
                            ).fetchone()["actions"]
                        )
