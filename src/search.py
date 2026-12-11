"""Team-filtered search over the section index.

The caller's team is applied before any scoring, so a forbidden section is never
a candidate. The top candidates are reranked with a local cross-encoder.
"""

import re
from dataclasses import dataclass

import numpy as np
from sentence_transformers import CrossEncoder

from src.index import INDEX_DIR, IndexedSection, embedding_model, load_index
from src.models import Team

RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
RERANK_POOL = 20
# ms-marco MiniLM logits. A real answer in this corpus scores above 2.
# A section that only says the handbook does not contain salary bands scores near 0.5,
# and must not be returned as a finance hit.
MIN_RERANK_SCORE = 1.0
_TOKEN = re.compile(r"[a-z0-9]+")

_reranker: CrossEncoder | None = None


@dataclass(frozen=True)
class SearchHit:
    title: str
    doc_id: str
    section_id: str
    section_heading: str
    parent_heading: str | None
    score: float
    snippet: str


def search(
    query: str,
    team: Team | str,
    top_k: int = 5,
    *,
    index: tuple[list[IndexedSection], np.ndarray] | None = None,
    min_score: float | None = None,
) -> list[SearchHit]:
    """Return the top sections the team is allowed to read.

    ``team`` is the caller's team (hr, finance, or general), never a value taken
    from the question text. ``index`` overrides the on-disk API index for a
    search-only comparison and is not saved. ``min_score`` overrides the rerank
    cutoff; the API default stays at ``MIN_RERANK_SCORE``.
    """
    if top_k < 1 or not query.strip():
        return []
    reader = _reader_name(team)
    sections, vectors = load_index() if index is None else index
    candidates = [index for index, section in enumerate(sections) if _can_read(reader, section.team)]
    if not candidates:
        return []

    query_vector = embedding_model().encode(
        [query],
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )[0]
    candidate_vectors = vectors[candidates]
    cosine = candidate_vectors @ np.asarray(query_vector, dtype=np.float32)
    overlap = np.asarray(
        [_keyword_overlap(query, sections[index]) for index in candidates],
        dtype=np.float32,
    )
    combined = 0.7 * cosine + 0.3 * overlap
    pool_count = min(RERANK_POOL, len(candidates))
    order = np.argsort(-combined)[:pool_count]
    pool = [candidates[int(position)] for position in order]

    rerank_scores = _rerank(query, [sections[index] for index in pool])
    ranked = sorted(zip(pool, rerank_scores), key=lambda item: float(item[1]), reverse=True)
    cutoff = MIN_RERANK_SCORE if min_score is None else min_score
    hits: list[SearchHit] = []
    for index, score in ranked:
        score = float(score)
        if score < cutoff:
            continue
        section = sections[index]
        hits.append(
            SearchHit(
                title=section.title,
                doc_id=section.doc_id,
                section_id=section.section_id,
                section_heading=section.section_heading,
                parent_heading=section.parent_heading,
                score=score,
                snippet=_snippet(section.text),
            )
        )
        if len(hits) == top_k:
            break
    return hits


def _reader_name(team: Team | str) -> str:
    if isinstance(team, Team):
        return team.value
    name = str(team).strip().lower()
    allowed = {item.value for item in Team}
    if name not in allowed:
        raise ValueError(f"Unknown team: {team!r}")
    return name


def _can_read(reader: str, document_team: str) -> bool:
    """HR sees hr+all, finance sees finance+all, general sees all only."""
    document_team = document_team.strip().lower()
    if document_team == "all":
        return True
    return reader == document_team


def _keyword_overlap(query: str, section: IndexedSection) -> float:
    query_tokens = set(_TOKEN.findall(query.lower()))
    if not query_tokens:
        return 0.0
    haystack = _TOKEN.findall(section.passage().lower())
    return len(query_tokens & set(haystack)) / len(query_tokens)


def _rerank(query: str, sections: list[IndexedSection]) -> list[float]:
    if not sections:
        return []
    scores = _cross_encoder().predict(
        [(query, section.passage()) for section in sections],
        show_progress_bar=False,
    )
    return [float(score) for score in scores]


def _cross_encoder() -> CrossEncoder:
    global _reranker
    if _reranker is None:
        cache = INDEX_DIR / "models"
        cache.mkdir(parents=True, exist_ok=True)
        _reranker = CrossEncoder(RERANK_MODEL, cache_folder=str(cache), device="cpu")
    return _reranker


def _snippet(text: str, limit: int = 2000) -> str:
    # The agent answers from snippets only. 320 characters cut off facts that sit
    # late in a section (the 11.5 data classes, the 18.8 severance rate).
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat) <= limit:
        return flat
    cut = flat[:limit].rsplit(" ", 1)[0]
    return cut or flat[:limit]
