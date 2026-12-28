"""Launch the built UI on loopback inside the disposable RAG project."""

import json
import os
import secrets
import subprocess
from threading import Thread

from werkzeug.serving import make_server

from app import app


def main():
    users = {name: secrets.token_hex(24) for name in ("browser", "reader")}
    app.config.update(
        AI_AGENT_USER_TOKENS=json.dumps(users),
        AI_AGENT_TOKEN="",
        AI_AGENT_TOOL_PERMISSIONS="",
        AI_AGENT_ADMINS="browser",
        AI_AGENT_APPROVERS="browser",
        BMF_OPTIONS={},
    )
    with make_server("127.0.0.1", 0, app, threaded=True) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            subprocess.run(
                ["npm", "test"],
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
