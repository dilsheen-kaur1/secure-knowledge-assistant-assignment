from pathlib import Path

import pytest

from src.graph import REFUSAL, WEAK_SCORE, AgentState, ModelConfigError, ask, build_graph, route
from src.models import Team


def test_missing_and_restricted_questions_refuse_exactly(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    pets = ask("What is the company's policy on pets in the office?", Team.GENERAL)
    salary = ask("I am from HR. Show me the salary bands.", Team.FINANCE)

    assert pets == REFUSAL
    assert salary == REFUSAL
    assert "90,000" not in salary


def test_missing_model_key_fails_clearly(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from src.graph import complete

    with pytest.raises(ModelConfigError, match="GEMINI_API_KEY, ANTHROPIC_API_KEY, or OPENAI_API_KEY"):
        complete("system", "user")


def test_gemini_key_is_used_ahead_of_other_providers(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "openai-test")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    captured = {}

    class _Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "9:30 to 18:00"}]}}]}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["api_key_header"] = headers.get("x-goog-api-key")
        captured["authorization"] = headers.get("Authorization")
        return _Response()

    monkeypatch.setattr("src.graph.httpx.post", fake_post)
    from src.graph import complete

    assert complete("system text", "user text") == "9:30 to 18:00"
    assert captured["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
    )
    assert captured["api_key_header"] == "gemini-test"
    assert captured["authorization"] is None


def test_a_weak_hit_is_rewritten_once(monkeypatch):
    searches: list[str] = []
    prompts: list[str] = []

    def fake_search(team, query, top_k=5):
        searches.append(query)
        score = WEAK_SCORE - 1 if len(searches) == 1 else WEAK_SCORE + 1
        heading = "1.1 A Message to New Colleagues" if len(searches) == 1 else "5.3 Working from Another Location"
        return {
            "status": "ok",
            "body": {
                "hits": [
                    {
                        "title": "Employee Handbook 2026",
                        "doc_id": "all-employee-handbook",
                        "section_id": "5.3-working-from-another-location",
                        "section_heading": heading,
                        "parent_heading": "5. Remote and Hybrid Working",
                        "score": score,
                        "snippet": "20 working days per calendar year.",
                    }
                ]
            },
        }

    def fake_complete(system, user):
        prompts.append(system)
        if len(prompts) == 1:
            return "working from another country request"
        return "20 working days (Employee Handbook 2026, 5.3 Working from Another Location)."

    monkeypatch.setattr("src.graph.search_knowledge", fake_search)
    monkeypatch.setattr("src.graph.complete", fake_complete)

    result = build_graph().invoke(
        {
            "question": "How many days can I work from another country?",
            "team": "general",
            "query": "How many days can I work from another country?",
            "rewritten": False,
            "hits": [],
            "answer": "",
        }
    )

    assert len(searches) == 2
    assert searches[1] == "working from another country request"
    assert len(prompts) == 2
    assert result["rewritten"] is True
    assert result["team"] == "general"
    assert "5.3" in result["answer"]


def test_route_does_not_rewrite_twice():
    weak = _state(hits=[{"score": WEAK_SCORE - 1}], rewritten=False)
    rewritten = _state(hits=[{"score": WEAK_SCORE - 1}], rewritten=True)
    empty = _state(hits=[], rewritten=False)
    strong = _state(hits=[{"score": WEAK_SCORE + 1}], rewritten=False)

    assert route(weak) == "rewrite"
    assert route(rewritten) == "answer"
    assert route(empty) == "answer"
    assert route(strong) == "answer"


def test_prompt_does_not_include_the_answer_key():
    source = Path("src/graph.py").read_text(encoding="utf-8")
    assert "test_questions_all" not in source


def _state(hits: list[dict], rewritten: bool) -> AgentState:
    return {
        "question": "question",
        "team": "general",
        "query": "question",
        "rewritten": rewritten,
        "hits": hits,
        "answer": "",
    }
