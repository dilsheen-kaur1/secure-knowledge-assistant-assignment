"""Embed searchable sections and store the vectors on disk.

Only current documents are indexed, so a superseded version never becomes searchable.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from src.documents import DEFAULT_CHUNK_MODE, Document, searchable_documents

INDEX_DIR = Path(__file__).resolve().parents[1] / "data" / "index"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
_SECTIONS_PATH = INDEX_DIR / "sections.json"
_VECTORS_PATH = INDEX_DIR / "vectors.npy"
_MODEL_CACHE = INDEX_DIR / "models"

_model: SentenceTransformer | None = None
_sections: list["IndexedSection"] | None = None
_vectors: np.ndarray | None = None


@dataclass(frozen=True)
class IndexedSection:
    doc_id: str
    title: str
    team: str
    section_id: str
    section_heading: str
    parent_heading: str | None
    version: str
    date: str
    text: str

    def passage(self) -> str:
        parent = f"{self.parent_heading}\n" if self.parent_heading else ""
        return f"{self.title}\n{parent}{self.section_heading}\n{self.text}"


def embed_documents(documents: list[Document]) -> tuple[list[IndexedSection], np.ndarray]:
    """Embed these documents in memory. Does not write the API index."""
    records = _records(documents)
    model = embedding_model()
    if records:
        vectors = model.encode(
            [record.passage() for record in records],
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        vectors = np.asarray(vectors, dtype=np.float32)
    else:
        vectors = np.zeros((0, model.get_embedding_dimension()), dtype=np.float32)
    return records, vectors


def build_index(mode: str = DEFAULT_CHUNK_MODE) -> list[IndexedSection]:
    """Embed every searchable section.

    The on-disk API index is always subsection mode. A chapter build stays in
    memory so it cannot replace the index the API loads.
    """
    global _sections, _vectors
    records, vectors = embed_documents(searchable_documents(mode=mode))
    if mode != DEFAULT_CHUNK_MODE:
        return records
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    _SECTIONS_PATH.write_text(
        json.dumps([asdict(record) for record in records], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    np.save(_VECTORS_PATH, vectors)
    _sections = records
    _vectors = vectors
    return records


def _records(documents: list[Document]) -> list[IndexedSection]:
    records: list[IndexedSection] = []
    for document in documents:
        for section in document.sections:
            records.append(
                IndexedSection(
                    doc_id=document.doc_id,
                    title=document.title,
                    team=document.team,
                    section_id=section.section_id,
                    section_heading=section.heading,
                    parent_heading=section.parent_heading,
                    version=document.version,
                    date=document.date,
                    text=section.text,
                )
            )
    return records


def load_index() -> tuple[list[IndexedSection], np.ndarray]:
    """Load the persisted index, building it on first use."""
    global _sections, _vectors
    if _sections is not None and _vectors is not None:
        return _sections, _vectors
    if not _SECTIONS_PATH.exists() or not _VECTORS_PATH.exists():
        build_index()
        assert _sections is not None and _vectors is not None
        return _sections, _vectors
    raw = json.loads(_SECTIONS_PATH.read_text(encoding="utf-8"))
    _sections = [IndexedSection(**item) for item in raw]
    _vectors = np.load(_VECTORS_PATH)
    if len(_sections) != len(_vectors):
        build_index()
        assert _sections is not None and _vectors is not None
    return _sections, _vectors


def embedding_model() -> SentenceTransformer:
    """Local all-MiniLM-L6-v2. Weights are cached under data/index/models."""
    global _model
    if _model is None:
        _MODEL_CACHE.mkdir(parents=True, exist_ok=True)
        _model = SentenceTransformer(MODEL_NAME, cache_folder=str(_MODEL_CACHE), device="cpu")
    return _model
