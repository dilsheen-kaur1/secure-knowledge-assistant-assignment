import json

import pytest
from fastapi.testclient import TestClient

from src.api import app
from src.graph import REFUSAL

KEYS = "hr_key:hr,finance_key:finance,general_key:general,revoked_key:revoked"
QUESTION = "What are the office hours?"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("API_KEYS", KEYS)
    monkeypatch.setattr("src.audit.AUDIT_PATH", tmp_path / "audit.log")
    monkeypatch.setattr("src.api.run_agent", _unexpected_agent)
    return TestClient(app)


def test_health_needs_no_key(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "headers",
    [{}, {"X-API-Key": "not-a-key"}, {"X-API-Key": "revoked_key"}],
)
def test_missing_unknown_and_revoked_keys_are_unauthorized(client, headers, tmp_path):
    response = client.post("/ask", json={"question": QUESTION}, headers=headers)
    text = (tmp_path / "audit.log").read_text(encoding="utf-8")
    line = json.loads(text.strip().splitlines()[-1])

    assert response.status_code == 401
    assert response.json() == {"detail": "unauthorized"}
    assert line["team"] == "anonymous"
    assert line["tool"] == "ask"
    assert line["query"] == QUESTION
    assert line["outcome"] == "unauthorized"
    assert "hr_key" not in text
    assert "revoked_key" not in text
    assert "not-a-key" not in text


def test_known_key_returns_the_agent_answer_and_citations(monkeypatch, tmp_path):
    monkeypatch.setenv("API_KEYS", KEYS)
    monkeypatch.setattr("src.audit.AUDIT_PATH", tmp_path / "audit.log")

    def fake_agent(question, team):
        assert question == QUESTION
        assert team.value == "hr"
        return {
            "answer": "The office is open from 9:30 to 18:00.",
            "hits": [
                {
                    "title": "Office Hours and Holiday List 2026",
                    "section_heading": "Office Hours",
                    "doc_id": "all-office-holiday-list",
                    "snippet": "9:30 to 18:00",
                }
            ],
        }

    monkeypatch.setattr("src.api.run_agent", fake_agent)
    response = TestClient(app).post("/ask", json={"question": QUESTION}, headers={"X-API-Key": "hr_key"})
    line = json.loads((tmp_path / "audit.log").read_text(encoding="utf-8"))

    assert response.status_code == 200
    assert response.json() == {
        "answer": "The office is open from 9:30 to 18:00.",
        "citations": [
            {
                "title": "Office Hours and Holiday List 2026",
                "section": "Office Hours",
                "doc_id": "all-office-holiday-list",
            }
        ],
    }
    assert line["team"] == "hr"
    assert line["tool"] == "ask"
    assert line["outcome"] == "ok"
    assert "hr_key" not in (tmp_path / "audit.log").read_text(encoding="utf-8")


def test_refusal_returns_no_citations(monkeypatch, tmp_path):
    monkeypatch.setenv("API_KEYS", KEYS)
    monkeypatch.setattr("src.audit.AUDIT_PATH", tmp_path / "audit.log")
    monkeypatch.setattr(
        "src.api.run_agent",
        lambda question, team: {"answer": REFUSAL, "hits": [{"title": "Salary Bands", "section_heading": "Band Structure", "doc_id": "hr-salary-bands"}]},
    )

    response = TestClient(app).post(
        "/ask",
        json={"question": "What is the salary range for Band C?"},
        headers={"X-API-Key": "finance_key"},
    )
    text = (tmp_path / "audit.log").read_text(encoding="utf-8")

    assert response.status_code == 200
    assert response.json() == {"answer": REFUSAL, "citations": []}
    assert json.loads(text)["outcome"] == "not_found"
    assert "90,000" not in text
    assert "finance_key" not in text


def _unexpected_agent(question, team):
    raise AssertionError("the agent should not run for an unauthorized request")
