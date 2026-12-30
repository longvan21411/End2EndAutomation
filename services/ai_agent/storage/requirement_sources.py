"""Publish validated, owner-scoped requirement originals and their source locations."""

import json
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from ..rag import ingest, requirement_parser
from . import chat, documents

VERSION = "requirement-blocks-v1"
FORMATS = (".txt", ".md", ".pdf", ".docx", ".xlsx", ".json")
FIELDS = """source_id,revision,filename,profile_revision,content_sha256,parser_version,
          status,block_count,gaps,created_at"""


class Upload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: str = Field(pattern="^true$")
    expected_revision: str = Field(pattern=r"^(0|[1-9][0-9]{0,8})$")
    profile_revision: str = Field(default="0", pattern=r"^(0|[1-9][0-9]{0,8})$")


class Failed(Exception):
    def __init__(self, gaps):
        self.gaps = gaps


def parse(filename, data):
    kind = Path(filename).suffix.lower().lstrip(".")
    try:
        proc = subprocess.run(
            [sys.executable, "-I", requirement_parser.__file__, kind],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={},
            timeout=requirement_parser.SECONDS + 2,
        )
        if proc.returncode == 2:
            raise Failed([])
        if proc.returncode or len(proc.stdout) > requirement_parser.MAX_OUTPUT:
            raise ingest.Unavailable
        return json.loads(proc.stdout)
    except (subprocess.TimeoutExpired, OSError, ValueError) as exc:
        raise ingest.Unavailable from exc


def cleanup(db, options, owner, project):
    chat.lock(db, f"requirement-sources:{owner}:{project}")
    for row in db.execute(
        "SELECT source_id,revision FROM ai_req_file_cleanup WHERE owner_id=%s AND project=%s",
        (owner, project),
    ).fetchall():
        try:
            ingest.original(options, row["source_id"], row["revision"]).unlink(missing_ok=True)
        except OSError:
            return False
        db.execute(
            """DELETE FROM ai_req_file_cleanup WHERE owner_id=%s AND project=%s
            AND source_id=%s AND revision=%s""",
            (owner, project, row["source_id"], row["revision"]),
        )
    return True


def publish(db, options, owner, project, name, data, meta, key, authorize):
    if not cleanup(db, options, owner, project):
        raise ingest.Unavailable
    checksum = ingest.digest(data)
    fingerprint = ingest.digest(json.dumps([name, checksum, meta.model_dump()]).encode())
    scope = (owner, project)
    previous = db.execute(
        f"""SELECT {FIELDS},input_digest FROM ai_req_imports
        JOIN ai_req_sources USING(owner_id,project,source_id,revision)
        WHERE owner_id=%s AND project=%s AND operation_key=%s""",
        (*scope, key),
    ).fetchone()
    if previous:
        if previous.pop("input_digest") != fingerprint:
            raise chat.Conflict
        with db.transaction():
            authorize()
        return previous, 200

    current = db.execute(
        f"""SELECT {FIELDS} FROM ai_req_sources
        WHERE owner_id=%s AND project=%s AND filename=%s ORDER BY revision DESC LIMIT 1""",
        (*scope, name),
    ).fetchone()
    profile = int(meta.profile_revision) or None
    if not current and not int(meta.expected_revision):
        # A renamed copy with the same adapter and policy is still the same source.
        current = db.execute(
            f"""SELECT {FIELDS} FROM ai_req_sources s
            WHERE owner_id=%s AND project=%s AND content_sha256=%s AND parser_version=%s
              AND profile_revision IS NOT DISTINCT FROM %s
              AND lower(right(filename, %s))=%s
              AND NOT EXISTS (SELECT FROM ai_req_sources n WHERE n.owner_id=s.owner_id
                AND n.project=s.project AND n.source_id=s.source_id AND n.revision>s.revision)
            ORDER BY created_at LIMIT 1""",
            (*scope, checksum, VERSION, profile, len(Path(name).suffix), Path(name).suffix.lower()),
        ).fetchone()
    duplicate = (
        current
        and current["content_sha256"] == checksum
        and current["parser_version"] == VERSION
        and current["profile_revision"] == profile
    )
    if not duplicate and int(meta.expected_revision) != (current["revision"] if current else 0):
        raise chat.Conflict
    if duplicate:
        row = current
    else:
        blocks = parse(name, data)
        gaps = [
            {"status": b["status"], "locator": b["locator"]}
            for b in blocks
            if b["status"] != "read"
        ]
        if not any(b["status"] == "read" and b["text"].strip() for b in blocks):
            raise Failed(gaps)
        did = current["source_id"] if current else uuid4()
        revision = current["revision"] + 1 if current else 1
        identity = (*scope, did, revision)
        # No database publication or durable file before the worker finishes successfully.
        db.execute("INSERT INTO ai_req_file_cleanup VALUES (%s,%s,%s,%s)", identity)
    try:
        with db.transaction():
            authorize()
            if not duplicate:
                path = ingest.original(options, did, revision)
                path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                with path.open("xb") as file:
                    file.write(data)
                db.execute(
                    """DELETE FROM ai_req_file_cleanup WHERE owner_id=%s AND project=%s
                    AND source_id=%s AND revision=%s""",
                    identity,
                )
                row = db.execute(
                    f"""INSERT INTO ai_req_sources
                   (owner_id,project,source_id,revision,filename,profile_revision,content_sha256,
                    parser_version,status,block_count,gaps)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {FIELDS}""",
                    (
                        *identity,
                        name,
                        profile,
                        checksum,
                        VERSION,
                        "partial" if gaps else "complete",
                        len(blocks),
                        Jsonb(gaps),
                    ),
                ).fetchone()
                with db.cursor() as cur:
                    cur.executemany(
                        """INSERT INTO ai_req_source_blocks
                        (owner_id,project,source_id,revision,ordinal,locator,status,wording,sha256)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (
                            (
                                *identity,
                                i,
                                Jsonb(b["locator"]),
                                b["status"],
                                b["text"],
                                ingest.digest(b["text"].encode()),
                            )
                            for i, b in enumerate(blocks)
                        ),
                    )
            db.execute(
                """INSERT INTO ai_req_imports
               (owner_id,project,operation_key,input_digest,source_id,revision)
               VALUES (%s,%s,%s,%s,%s,%s)""",
                (*scope, key, fingerprint, row["source_id"], row["revision"]),
            )
    except Exception:
        if not db.closed:
            cleanup(db, options, owner, project)
        raise
    return row, 200 if duplicate else 201


def listing(db, owner, project, cursor, limit):
    return db.execute(
        """SELECT DISTINCT ON (source_id) source_id,revision,filename,profile_revision,
                  content_sha256,parser_version,status,block_count,created_at
           FROM ai_req_sources WHERE owner_id=%s AND project=%s
           AND (%s::uuid IS NULL OR source_id>%s)
           ORDER BY source_id,revision DESC LIMIT %s""",
        (owner, project, cursor, cursor, limit),
    ).fetchall()


def detail(db, owner, project, did, revision, cursor, limit):
    scope = (owner, project, did)
    row = db.execute(
        f"""SELECT {FIELDS} FROM ai_req_sources
        WHERE owner_id=%s AND project=%s AND source_id=%s
        AND (%s::integer IS NULL OR revision=%s) ORDER BY revision DESC LIMIT 1""",
        (*scope, revision, revision),
    ).fetchone()
    if not row:
        raise documents.MissingDocument
    blocks = db.execute(
        """WITH scoped AS (
        SELECT ordinal,block_id,locator,status,wording,sha256 FROM ai_req_source_blocks
        WHERE owner_id=%s AND project=%s AND source_id=%s AND revision=%s)
        SELECT * FROM scoped WHERE (%s::uuid IS NULL OR ordinal>(
            SELECT ordinal FROM scoped WHERE block_id=%s)) ORDER BY ordinal LIMIT %s""",
        (*scope, row["revision"], cursor, cursor, limit + 1),
    ).fetchall()
    return row, blocks


def remove(db, options, owner, project, did):
    chat.lock(db, f"requirement-sources:{owner}:{project}")
    removed = db.execute(
        """WITH withdrawn AS (
            DELETE FROM ai_req_sources WHERE owner_id=%s AND project=%s AND source_id=%s
            RETURNING owner_id,project,source_id,revision)
        INSERT INTO ai_req_file_cleanup SELECT * FROM withdrawn""",
        (owner, project, did),
    )
    if not removed.rowcount:
        raise documents.MissingDocument
    return cleanup(db, options, owner, project)
