import json
import re

from observability import ai

from ..storage.documents import ACCESS, revision_key
from . import official
from .embeddings import Chroma, embed

MISSING = "I couldn't find sufficient evidence in the accessible documents."


class SearchResults(list):
    """Keep evidence on the lookup, including searches that returned no matches."""

    def __init__(self, rows=(), dimensions=0, candidates=0, notice=None):
        self.notice = notice
        super().__init__(rows)
        self.evidence = {
            "embedding_dimensions": dimensions,
            "chroma_candidates": candidates,
            "postgres_matches": len(self),
        }


@ai.retrieval("documents")
def search(
    db,
    options,
    owner,
    repo,
    query,
    k,
    source="documents",
    *,
    documents=None,
    official_question=None,
):
    active = db.execute(
        f"""SELECT document_id,scope,revision,source,s.publisher,s.version,s.retired_at
        FROM ai_documents LEFT JOIN ai_official_sources s USING(document_id,revision)
        WHERE {ACCESS} AND revision>0""",
        (owner, repo),
    ).fetchall()
    if documents is not None:
        active = [r for r in active if r["document_id"] in documents]
    if source != "documents":
        active = [r for r in active if r["scope"] == source]
    selected = None
    if official_question:
        selected, notice = official.select(
            official_question, [r for r in active if r["publisher"] and not r["retired_at"]]
        )
        if notice:
            return SearchResults(notice=notice)
    active = (
        selected
        if selected is not None
        else [r for r in active if not r["source"].startswith("official/")]
    )
    if not active:
        return SearchResults()
    vector = embed([query])[0]
    distances = {}
    candidates = 0
    for scope in ("knowledge", "repository"):
        keys = [revision_key(r, r["revision"]) for r in active if r["scope"] == scope]
        if keys:
            for vid, d in Chroma(options, scope).query(keys, vector, k):
                candidates += 1
                if 0 <= d <= options.max_distance:
                    distances[vid] = d
    if not distances:
        return SearchResults((), len(vector), candidates, MISSING if selected else None)
    rows = db.execute(
        f"""SELECT vector_id,excerpt,source,document_id,revision,locator,ordinal
        FROM ai_chunks JOIN ai_documents USING(document_id,revision)
        WHERE {ACCESS} AND vector_id=ANY(%s)""",
        (owner, repo, list(distances)),
    ).fetchall()
    permitted = {(r["document_id"], r["revision"]) for r in active}
    rows = [r for r in rows if (r["document_id"], r["revision"]) in permitted]
    if selected is not None:
        # Recheck publication after the external vector query.
        live = {
            (r["document_id"], r["revision"])
            for r in db.execute(
                """SELECT document_id,revision FROM ai_official_sources
               WHERE document_id=ANY(%s::uuid[]) AND retired_at IS NULL""",
                ([r["document_id"] for r in active],),
            )
        }
        rows = [r for r in rows if (r["document_id"], r["revision"]) in live]
        if not rows:
            return SearchResults((), len(vector), candidates, MISSING)
    rows.sort(key=lambda r: distances[r["vector_id"]])
    return SearchResults(
        [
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
        ],
        len(vector),
        candidates,
    )


def visible(db, owner, repo, citations, agent=None):
    if not citations:
        return []
    rows = db.execute(
        f"""SELECT document_id,revision,scope,source,publisher,version,url,section,retired_at
        FROM ai_documents LEFT JOIN ai_official_sources USING(document_id,revision)
        WHERE {ACCESS} AND document_id=ANY(%s::uuid[])""",
        (owner, repo, [c["document_id"] for c in citations]),
    )
    active = {
        (str(r["document_id"]), r["revision"]): r
        for r in rows
        if agent is None
        or (
            r["scope"] in agent.sources
            and (agent.id == "general" or r["document_id"] in agent.documents)
        )
    }

    def valid(c):
        row = active.get((c["document_id"], c["revision"]))
        if not row:
            return False
        if not row["source"].startswith("official/"):
            return "official" not in c
        return (
            row["publisher"]
            and not row["retired_at"]
            and (agent is None or agent.can("react_express", "web_review"))
            and c.get("source") == row["source"]
            and c.get("official") == {k: row[k] for k in ("publisher", "version", "url", "section")}
        )

    return [c for c in citations if valid(c)]


def evidence_prompt(question, matches):
    excerpts = [
        {
            "id": i,
            "text": r["excerpt"],
            **(
                {"official": r["citation"]["official"]}
                if "official" in r.get("citation", {})
                else {}
            ),
        }
        for i, r in enumerate(matches, 1)
    ]
    return json.dumps({"question": question, "evidence": excerpts}, ensure_ascii=False)


def ground(result, matches):
    labels = re.findall(r"\[([^\[\]]*)\]", result["answer"])
    refs = list(dict.fromkeys(int(n) if re.fullmatch(r"[1-9][0-9]{0,5}", n) else 0 for n in labels))
    if not refs or any(i < 1 or i > len(matches) for i in refs):
        result["answer"] = MISSING
        result["citations"] = []
    else:
        result["citations"] = [{"reference": i, **matches[i - 1]["citation"]} for i in refs]
