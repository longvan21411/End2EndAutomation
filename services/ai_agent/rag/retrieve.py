import json
import re

from observability import ai

from ..storage.documents import ACCESS, revision_key
from .embeddings import Chroma, embed

MISSING = "I couldn't find sufficient evidence in the accessible documents."


@ai.retrieval("documents")
def search(db, options, owner, repo, query, k, source="documents"):
    active = db.execute(
        f"""SELECT document_id,scope,revision FROM ai_documents
                        WHERE {ACCESS} AND revision>0""",
        (owner, repo),
    ).fetchall()
    if source != "documents":
        active = [r for r in active if r["scope"] == source]
    if not active:
        return []
    vector = embed([query])[0]
    distances = {}
    for scope in ("knowledge", "repository"):
        keys = [revision_key(r, r["revision"]) for r in active if r["scope"] == scope]
        if keys:
            for vid, d in Chroma(options, scope).query(keys, vector, k):
                if 0 <= d <= options.max_distance:
                    distances[vid] = d
    if not distances:
        return []
    rows = db.execute(
        f"""SELECT vector_id,excerpt,source,document_id,revision,locator,ordinal
        FROM ai_chunks JOIN ai_documents USING(document_id,revision)
        WHERE {ACCESS} AND vector_id=ANY(%s)""",
        (owner, repo, list(distances)),
    ).fetchall()
    rows.sort(key=lambda r: distances[r["vector_id"]])
    return [
        {
            "excerpt": r["excerpt"],
            "distance": distances[r["vector_id"]],
            "citation": {
                "document_id": str(r["document_id"]),
                "revision": r["revision"],
                "chunk_id": str(r["ordinal"]),
                "source": r["source"],
                **r["locator"],
            },
        }
        for r in rows[:k]
    ]


def visible(db, owner, repo, citations):
    if not citations:
        return []
    rows = db.execute(
        f"""SELECT document_id,revision FROM ai_documents WHERE {ACCESS}
        AND document_id=ANY(%s::uuid[])""",
        (owner, repo, [c["document_id"] for c in citations]),
    )
    active = {(str(r["document_id"]), r["revision"]) for r in rows}
    return [c for c in citations if (c["document_id"], c["revision"]) in active]


def evidence_prompt(question, matches):
    excerpts = [{"id": i, "text": r["excerpt"]} for i, r in enumerate(matches, 1)]
    return json.dumps({"question": question, "evidence": excerpts}, ensure_ascii=False)


def ground(result, matches):
    labels = re.findall(r"\[([^\[\]]*)\]", result["answer"])
    refs = list(dict.fromkeys(int(n) if re.fullmatch(r"[1-9][0-9]{0,5}", n) else 0 for n in labels))
    if not refs or any(i < 1 or i > len(matches) for i in refs):
        result["answer"] = MISSING
        result["citations"] = []
    else:
        result["citations"] = [{"reference": i, **matches[i - 1]["citation"]} for i in refs]
