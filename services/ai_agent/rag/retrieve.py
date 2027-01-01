import json
import re

from observability import ai

from ..storage.documents import ACCESS, revision_key
from . import design, official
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
    design_agent=None,
    namespace="both",
    design_question=None,
):
    selected = None
    if design_agent is not None:
        if not design.permitted(design_agent):
            return SearchResults(notice=MISSING)
        selected = design_rows(db, owner, design_agent, options.version)
        selected, notice = design.select(
            selected, design_agent, namespace, design_question or query
        )
        if notice or not selected:
            return SearchResults(notice=notice or MISSING)
    else:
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
    result = rank(db, options, owner, repo, query, k, active, published=selected is not None)
    if design_agent is not None:
        refs = [hit["citation"] for hit in result]
        if not refs or visible(db, owner, False, refs, design_agent) != refs:
            return SearchResults(notice=MISSING)
    return result


def rank(db, options, owner, repo, query, k, active, *, published):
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
        return SearchResults((), len(vector), candidates, MISSING if published else None)
    rows = db.execute(
        f"""SELECT vector_id,excerpt,source,document_id,revision,locator,ordinal
        FROM ai_chunks JOIN ai_documents USING(document_id,revision)
        WHERE {ACCESS} AND vector_id=ANY(%s)""",
        (owner, repo, list(distances)),
    ).fetchall()
    permitted = {(r["document_id"], r["revision"]) for r in active}
    rows = [r for r in rows if (r["document_id"], r["revision"]) in permitted]
    if published:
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
    rows.sort(key=lambda r: (distances[r["vector_id"]], r["document_id"], r["ordinal"]))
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
        f"""SELECT document_id,revision,scope,source,kb_source_id,
               publisher,version,url,section,retired_at,
               design,retrieved_at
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
            and (agent.id == "general" or r["document_id"] in agent.retrieval_documents)
        )
    }

    def valid(c):
        row = active.get((c["document_id"], c["revision"]))
        if not row:
            return False
        if row["kb_source_id"] or c.get("managed_url"):
            if not row["kb_source_id"] or c.get("source") != row["source"]:
                return False
            chunk = db.execute(
                """SELECT locator FROM ai_chunks
                   WHERE document_id=%s AND revision=%s AND ordinal::text=%s""",
                (row["document_id"], row["revision"], c.get("chunk_id")),
            ).fetchone()
            return bool(chunk and all(c.get(k) == v for k, v in chunk["locator"].items()))
        if not row["source"].startswith("official/"):
            return "official" not in c
        if row["publisher"] == "requirement":
            # Local-only references never authorize a chat or historical model citation.
            return False
        if row["design"]:
            expected = {k: row[k] for k in ("publisher", "version", "url", "section", "design")}
            return (
                not row["retired_at"]
                and design.allowed(row, agent)
                and design.fresh(row)
                and c.get("source") == row["source"]
                and c.get("official") == expected
            )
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


def design_rows(db, owner, design_agent, version):
    return db.execute(
        f"""SELECT document_id,scope,revision,source,s.publisher,s.version,s.design,
                s.retrieved_at,
                s.retired_at,(SELECT count(*) FROM ai_chunks c WHERE c.document_id=d.document_id
                AND c.revision=d.revision AND c.version=%s)=d.chunk_count
                AND d.chunk_count>0 AS indexed
                FROM ai_documents d JOIN ai_official_sources s USING(document_id,revision)
                WHERE {ACCESS} AND s.design IS NOT NULL AND document_id=ANY(%s::uuid[])""",
        (version, owner, False, list(design_agent.documents)),
    ).fetchall()
