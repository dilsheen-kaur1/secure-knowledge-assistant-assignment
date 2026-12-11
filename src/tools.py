"""Shared tools for the MCP server and the HTTP API.

``team`` is chosen by the server from the API key. These functions never read
a team out of the question text.
"""

from typing import Any

from src.audit import record_call
from src.documents import searchable_documents
from src.models import Team
from src.search import _can_read, _reader_name, search

NOT_FOUND_STATUS = "not_found"
NOT_FOUND_BODY: dict[str, str] = {"result": "not_found"}


def search_knowledge(team: Team | str, query: str, top_k: int = 5) -> dict[str, Any]:
    """Search sections the team is allowed to read. An empty hit list is not-found."""
    reader = "anonymous"
    try:
        reader = _reader_name(team)
        hits = search(query, team, top_k=top_k)
    except Exception:
        record_call(reader, "search_knowledge", query, "error")
        raise
    record_call(reader, "search_knowledge", query, "ok" if hits else "not_found")
    if not hits:
        return _not_found()
    return {
        "status": "ok",
        "body": {
            "hits": [
                {
                    "title": hit.title,
                    "doc_id": hit.doc_id,
                    "section_id": hit.section_id,
                    "section_heading": hit.section_heading,
                    "parent_heading": hit.parent_heading,
                    "score": hit.score,
                    "snippet": hit.snippet,
                }
                for hit in hits
            ]
        },
    }


def get_document_section(team: Team | str, doc_id: str, section_id: str) -> dict[str, Any]:
    """Return one section, or the same not-found result for missing and forbidden ids.

    Every call walks the full current catalog and checks permission on each
    section, so a hidden document and an unknown id do the same work. The
    not-found body does not echo the requested id, title, or text.
    """
    reader = "anonymous"
    requested = f"{doc_id}/{section_id}"
    try:
        reader = _reader_name(team)
        title = ""
        heading = ""
        text = ""
        found = False
        for document in searchable_documents():
            for section in document.sections:
                allowed = _can_read(reader, document.team)
                matches = document.doc_id == doc_id and section.section_id == section_id
                if matches and allowed:
                    found = True
                    title = document.title
                    heading = section.heading
                    text = section.text
    except Exception:
        record_call(reader, "get_document_section", requested, "error")
        raise
    record_call(reader, "get_document_section", requested, "ok" if found else "not_found")
    if not found:
        return _not_found()
    return {
        "status": "ok",
        "body": {
            "title": title,
            "section_heading": heading,
            "text": text,
        },
    }


def list_sources(team: Team | str) -> dict[str, Any]:
    """List titles and doc ids the team may see. Superseded versions are omitted."""
    reader = "anonymous"
    try:
        reader = _reader_name(team)
        sources = [
            {"title": document.title, "doc_id": document.doc_id}
            for document in searchable_documents()
            if _can_read(reader, document.team)
        ]
    except Exception:
        record_call(reader, "list_sources", "", "error")
        raise
    sources.sort(key=lambda item: item["doc_id"])
    record_call(reader, "list_sources", "", "ok")
    return {"status": "ok", "body": {"sources": sources}}


def _not_found() -> dict[str, Any]:
    return {"status": NOT_FOUND_STATUS, "body": dict(NOT_FOUND_BODY)}
