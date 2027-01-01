"""Durable single-attempt jobs and disposable, network-denied container pairs."""

import json
import os
import re
import subprocess
from hashlib import sha256
from selectors import EVENT_READ, DefaultSelector
from time import monotonic
from uuid import UUID

from psycopg.types.json import Jsonb

from ..git import browse
from ..git.providers import Unavailable


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def enqueue(snapshot, skill, operation, scenario, trace_id, initial=None):
    db = snapshot.db
    agent = snapshot.agent
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(45573009)")
        args = (snapshot.owner, agent.id, skill, operation)
        job = db.execute(
            """SELECT * FROM ai_agent_jobs
            WHERE owner_id=%s AND project=%s AND skill=%s AND operation_id=%s""",
            args,
        ).fetchone()
        if job:
            if (job["scenario_digest"], job["trace_id"]) != (scenario, trace_id):
                raise Unavailable
            return job
        if db.execute(
            """SELECT count(*)>=32 OR count(*) FILTER(WHERE owner_id=%s)>=2 AS full
             FROM ai_agent_jobs WHERE status IN ('queued','running')
                AND (deadline>now() OR status='running')""",
            (snapshot.owner,),
        ).fetchone()["full"]:
            raise Unavailable
        return db.execute(
            """INSERT INTO ai_agent_jobs
          (owner_id,project,skill,operation_id,repository_id,ref,sha,scope_hash,
          configuration_version,scenario_digest,trace_id,artifact,artifact_digest)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (
                *args,
                snapshot.rid,
                snapshot.ref,
                snapshot.sha,
                snapshot.scope,
                agent.configuration_version,
                scenario,
                trace_id,
                Jsonb(initial) if initial else None,
                digest(initial) if initial else None,
            ),
        ).fetchone()


def claim(db, skill):
    return db.execute(
        """UPDATE ai_agent_jobs SET status='running',attempt=1,started_at=clock_timestamp(),
        lease_until=now()+interval '90 seconds',cleanup_pending=true
        WHERE run_id=(SELECT run_id FROM ai_agent_jobs WHERE status='queued'
          AND skill=%s AND deadline>now() ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED)
        RETURNING *""",
        (skill,),
    ).fetchone()


def finish(db, run, status, artifact=None):
    db.execute(
        """UPDATE ai_agent_jobs SET status=%s,finished_at=now(),artifact=%s,
        artifact_digest=%s WHERE run_id=%s AND status='running'""",
        (
            status,
            Jsonb(artifact) if artifact else None,
            digest(artifact) if artifact else None,
            run,
        ),
    )


def cancel(db, run):
    return db.execute(
        """UPDATE ai_agent_jobs SET status='cancelled',finished_at=now()
        WHERE run_id=%s AND status IN ('queued','running') RETURNING *""",
        (run,),
    ).fetchone()


def names(run):
    prefix = "ai-job-" + UUID(str(run)).hex
    return prefix + "-app", prefix + "-worker"


def cleanup(run):
    for name in reversed(names(run)):
        result = subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=5)
        if result.returncode and b"No such container" not in result.stderr:
            raise RuntimeError("cleanup unavailable")


def release(db, run):
    cleanup(run)
    db.execute("UPDATE ai_agent_jobs SET cleanup_pending=false WHERE run_id=%s", (run,))


def sweep(db):
    db.execute("""UPDATE ai_agent_jobs SET status='timed_out',finished_at=now()
        WHERE (status='queued' AND deadline<=now()) OR (status='running' AND lease_until<=now())""")
    for item in db.execute("""SELECT run_id FROM ai_agent_jobs WHERE cleanup_pending
        AND lease_until<=now() LIMIT 32""").fetchall():
        release(db, item["run_id"])
    db.execute("DELETE FROM ai_agent_jobs WHERE expires_at<=now() AND NOT cleanup_pending")


def container(name, network, image):
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise Unavailable
    return [
        "docker",
        "run",
        "--pull=never",
        "--rm",
        "--name",
        name,
        "--network",
        network,
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65532:65532",
        "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=96m,mode=1777",
        "--memory=512m",
        "--memory-swap=512m",
        "--cpus=1",
        "--pids-limit=96",
        "--shm-size=64m",
        "--ulimit=nofile=1024:1024",
        "--log-driver=none",
    ]


def execute(run, app_image, runner_image, arguments, cancelled, timeout=40):
    """Worker only. No mounts, host environment, credentials or shell in either container."""
    app, worker = names(run)
    end = monotonic() + timeout
    service = container(app, "none", app_image)
    browser = container(worker, "container:" + app, runner_image)
    if cancelled():
        raise InterruptedError
    subprocess.run(
        [*service, "--detach", app_image],
        check=True,
        timeout=8,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if cancelled():
        raise InterruptedError
    return bounded([*browser, runner_image, *arguments], cancelled, end)


def bounded(command, cancelled, end, stdin=subprocess.DEVNULL):
    with subprocess.Popen(
        command, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as proc:
        try:
            output = bytearray()
            with DefaultSelector() as selector:
                selector.register(proc.stdout, EVENT_READ)
                while True:
                    if cancelled():
                        raise InterruptedError
                    if monotonic() >= end:
                        raise TimeoutError
                    if not selector.select(0.25):
                        continue
                    chunk = os.read(proc.stdout.fileno(), 4096)
                    if not chunk:
                        if proc.wait(timeout=2):
                            raise RuntimeError("worker failed")
                        return bytes(output)
                    output.extend(chunk)
                    if len(output) > 32768:
                        raise RuntimeError("worker output limit")
        finally:
            if proc.poll() is None:
                proc.kill()


def work(db, config, skill, execute_job):
    from ..storage import management

    sweep(db)
    db.execute(
        """INSERT INTO ai_worker_polls VALUES (%s,clock_timestamp())
        ON CONFLICT(skill) DO UPDATE SET checked_at=excluded.checked_at""",
        (skill,),
    )
    job = claim(db, skill)
    if not job:
        return None
    run = job["run_id"]
    status = "blocked"
    artifact = None

    def cancelled():
        return not db.execute(
            """SELECT 1 FROM ai_agent_jobs WHERE run_id=%s
          AND status='running' AND lease_until>now()""",
            (run,),
        ).fetchone()

    try:
        principal = db.execute(
            """SELECT subject FROM ai_principals WHERE owner_id=%s
            AND issuer='configured-token'""",
            (job["owner_id"],),
        ).fetchone()
        if not principal or not json.loads(config["AI_AGENT_USER_TOKENS"]).get(
            principal["subject"]
        ):
            raise Unavailable
        subject = principal["subject"]
        agent = management.available(
            management.directory(db, config["AI_USER_AGENTS"]), subject
        ).get(job["project"])
        status, artifact = execute_job(db, job, subject, agent, config, cancelled)
    except InterruptedError:
        status = "cancelled"
    except (TimeoutError, subprocess.TimeoutExpired):
        status = "timed_out"
        artifact = {"failure": "timeout"}
    except (
        ValueError,
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
        Unavailable,
        browse.Stale,
    ):
        status = "blocked"
        artifact = {"failure": "infrastructure_or_authorization"}
    finally:
        try:
            if job["artifact"] and digest(job["artifact"]) == job["artifact_digest"]:
                artifact = {**job["artifact"], **(artifact or {})}
            finish(db, run, status, artifact)
        finally:
            release(db, run)
    return run
