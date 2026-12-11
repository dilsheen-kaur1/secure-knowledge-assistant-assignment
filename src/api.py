"""HTTP API. The team comes from X-API-Key, never from the question."""

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from src.audit import record_call
from src.config import load_api_keys, resolve_team
from src.graph import REFUSAL, run_agent

app = FastAPI(title="Secure Knowledge Assistant")


class AskRequest(BaseModel):
    question: str = Field(min_length=1)


class Citation(BaseModel):
    title: str
    section: str
    doc_id: str


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest, x_api_key: str | None = Header(default=None)) -> AskResponse:
    question = body.question
    team = resolve_team(x_api_key, load_api_keys())
    if team is None:
        record_call("anonymous", "ask", question, "unauthorized")
        raise HTTPException(status_code=401, detail="unauthorized")
    try:
        state = run_agent(question, team)
    except Exception:
        record_call(team.value, "ask", question, "error")
        raise
    answer = state["answer"]
    record_call(team.value, "ask", question, "not_found" if answer == REFUSAL else "ok")
    return AskResponse(answer=answer, citations=_citations(answer, state["hits"]))


def _citations(answer: str, hits: list[dict]) -> list[Citation]:
    if answer == REFUSAL:
        return []
    seen: set[tuple[str, str, str]] = set()
    citations: list[Citation] = []
    for hit in hits:
        citation = Citation(
            title=str(hit.get("title", "")),
            section=str(hit.get("section_heading", "")),
            doc_id=str(hit.get("doc_id", "")),
        )
        key = (citation.title, citation.section, citation.doc_id)
        if key in seen:
            continue
        seen.add(key)
        citations.append(citation)
    return citations
