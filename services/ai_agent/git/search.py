"""Scoped source retrieval. Repository bytes are evidence, never model instructions."""

import re
from collections import Counter, defaultdict
from hashlib import sha256

from ..rag import embeddings, ingest
from ..rag.decision import STOP
from . import indexing, parser, telemetry
from .policy import SECRET, permits
from .providers import Unavailable

SEARCH = {
    "git_code_search": "Find code by path, identifier, terms or meaning in an indexed ref.",
    "git_symbol_search": "Find indexed definitions by qualified or short name.",
    "git_architecture_analysis": "Inspect source declarations and imports.",
}
MAX_RESULTS = 5
MISSING = "No supporting code found in this repository and ref."
DEGRADED = (
    "Degraded search. Vector evidence unavailable or incomplete. Showing lexical matches only."
)


class Stale(Unavailable):
    pass


def generation(db, p, ref, commit):
    row = db.execute(
        """SELECT job_id FROM ai_git_index_jobs j JOIN ai_git_repositories r
        USING(project,repository_id,revision)
        WHERE repository_id=%s AND ref=%s AND sha=%s AND revision=%s
        AND r.status='connected' AND state='ready' AND parser=%s AND embedding=%s""",
        (p.repository_id, ref, commit, p.revision, parser.VERSION, indexing.EMBEDDING),
    ).fetchone()
    if not row:
        raise Stale
    telemetry.note(index_job=str(row["job_id"]))
    return str(row["job_id"])


def candidates(db, p, job, q):
    # A generation has at most 2,000 chunks. Apply the same eligible IDs to every ranker.
    if q.path and not permits(p, q.path):
        raise Unavailable
    symbols = defaultdict(list)
    for row in db.execute(
        """SELECT file_id,line_start,name FROM ai_git_symbols
        JOIN ai_git_files USING(file_id) WHERE job_id=%s ORDER BY file_id,line_start,name""",
        (job,),
    ):
        symbols[row["file_id"], row["line_start"]].append(row["name"])
    imports = {}
    if q.skill == "git_architecture_analysis":
        imports = {
            row["file_id"]: row["imports"]
            for row in db.execute(
                "SELECT file_id,imports FROM ai_git_files WHERE job_id=%s", (job,)
            )
        }
    rows = {}
    for r in db.execute(
        """SELECT file_id,path,content_hash,vector_id,ordinal,
        line_start,line_end,content FROM ai_git_chunks JOIN ai_git_files USING(file_id)
        WHERE job_id=%s AND (%s='' OR path=%s) ORDER BY path,ordinal""",
        (job, q.path, q.path),
    ):
        if not permits(p, r["path"]) or not r["content"].strip():
            continue
        r["imports"] = imports.get(r["file_id"], ())
        r["names"] = [
            name
            for line in range(r["line_start"], r["line_end"] + 1)
            for name in symbols[r["file_id"], line]
            if name.split(".")[-1] in r["content"]
        ]
        if q.skill == "git_symbol_search" and not r["names"]:
            continue
        rows[r["vector_id"]] = r
    return rows


def words(text):
    return set(re.findall(r"\w+", text.casefold())) - STOP


def rank(rows, job, q, config):
    query = q.query.casefold()
    terms = words(query)
    scores = Counter()
    exact = []
    lexical = {}
    for key, r in rows.items():
        path = r["path"].casefold()
        names = [s.casefold() for s in r["names"]]
        body = " ".join(names) if q.skill == "git_symbol_search" else r["content"].casefold()
        if query in (path, path.split("/")[-1]) or any(
            query in (n, n.split(".")[-1]) for n in names
        ):
            exact.append(key)
        if q.skill == "git_symbol_search" and "." in query and query not in names:
            continue
        overlap = terms & words(body)
        if overlap or query in body:
            lexical[key] = len(overlap) + 2 * (query in body)
    for weight, order in [(4, exact), (2, sorted(lexical, key=lexical.get, reverse=True))]:
        for i, key in enumerate(order):
            scores[key] += weight / (60 + i)
    warning = None
    if rows:
        try:
            options = ingest.Options.model_validate(config["AI_RAG"])
            vector = embeddings.embed([q.query])[0]
            store = embeddings.Chroma(options, "git_source_code")
            # Fetch the bounded generation before filtering, so excluded paths cannot
            # consume a top-k slot. Chroma holds no authoritative text or permissions.
            distances = {
                k: d for k, d in store.query([job], vector, ingest.MAX_CHUNKS) if k in rows
            }
            if distances.keys() != rows.keys() or any(
                not isinstance(d, (float, int)) for d in distances.values()
            ):
                raise ingest.Unavailable
            order = sorted(rows, key=distances.get)
            for i, key in enumerate(order):
                if 0 <= distances[key] <= options.max_distance:
                    # A similarity hit alone cannot attest to a named symbol or file.
                    if key in scores or (len(terms) > 1 and q.skill != "git_symbol_search"):
                        scores[key] += 1 / (60 + i)
        except (ingest.Unavailable, KeyError, IndexError, TypeError, ValueError):
            warning = DEGRADED
    ordered = sorted(scores, key=lambda k: (-scores[k], rows[k]["path"], rows[k]["ordinal"]))
    if q.skill == "git_architecture_analysis" and ordered:
        target = rows[ordered[0]]["path"]
        imports = [
            k
            for k, r in rows.items()
            if r["path"] == target and any(s in r["content"] for s in r["imports"])
        ]
        ordered = list(dict.fromkeys([ordered[0], *imports, *ordered[1:]]))
    return ordered[: min(q.limit, MAX_RESULTS)], warning


def verified_items(adapter, commit, job, rows, keys):
    files = {}
    items = []
    for key in keys:
        r = rows.get(key)
        if not r:
            raise Stale
        path = r["path"]
        if path not in files:
            raw = adapter.file(commit, path)
            if len(raw) > 262144 or sha256(raw).hexdigest() != r["content_hash"]:
                raise Stale
            file, _ = parser.parse(path, raw)
            if not file:
                raise Stale
            files[path] = file
        file = files[path]
        i = r["ordinal"]
        if not 0 <= i < len(file["chunks"]):
            raise Stale
        start, end, text = file["chunks"][i]
        if (start, end, text) != (
            r["line_start"],
            r["line_end"],
            r["content"],
        ) or key != indexing.chunk_id(job, commit, path, i, start, end, text):
            raise Stale
        definitions = [
            name
            for name, _, line, _ in file["symbols"]
            if start <= line <= end and name.split(".")[-1] in text
        ]
        imports = [s for s in file["imports"] if s in text]
        items.append(
            {
                "path": path,
                "line_start": start,
                "line_end": end,
                "text": text,
                "definitions": definitions[:8],
                "imports": imports[:8],
                "vector_id": key,
            }
        )
    return items


def search(db, adapter, p, q, commit, *, config, authorize):
    if not q.query or SECRET.search(q.query) or q.offset or q.commit or q.base:
        raise Unavailable
    ref = q.ref or p.branch
    job = generation(db, p, ref, commit)
    rows = candidates(db, p, job, q)
    if q.matches:
        if not q.revision or len(set(q.matches)) != len(q.matches):
            raise Stale
        keys, warning = q.matches, None
    else:
        keys, warning = rank(rows, job, q, config)
    items = verified_items(adapter, commit, job, rows, keys)
    if authorize() != p or adapter.resolve(ref) != commit or generation(db, p, ref, commit) != job:
        raise Stale
    if not items:
        summary = MISSING
    elif q.skill == "git_architecture_analysis":
        summary = "Source observations only. Runtime dependencies are unverified."
    elif q.skill == "git_symbol_search":
        summary = "Indexed definition matches."
    else:
        summary = "Candidate source excerpts. Similarity alone does not establish behavior."
    return {"items": items, "summary": summary, "warning": warning}
