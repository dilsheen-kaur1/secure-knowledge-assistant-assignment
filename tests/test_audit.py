import json

from src.audit import record_call
from src.models import Team
from src.tools import get_document_section, search_knowledge

RAW_KEY = "finance_key"


def test_finance_salary_search_writes_not_found_without_secrets(tmp_path, monkeypatch):
    log_path = tmp_path / "audit.log"
    monkeypatch.setattr("src.audit.AUDIT_PATH", log_path)

    result = search_knowledge(Team.FINANCE, "salary bands")
    text = log_path.read_text(encoding="utf-8")
    line = json.loads(text)

    assert result["body"] == {"result": "not_found"}
    assert line["team"] == "finance"
    assert line["tool"] == "search_knowledge"
    assert line["query"] == "salary bands"
    assert line["outcome"] == "not_found"
    assert set(line) == {"timestamp", "team", "tool", "query", "outcome"}
    assert "90,000" not in text
    assert RAW_KEY not in text


def test_forbidden_section_logs_ids_only(tmp_path, monkeypatch):
    log_path = tmp_path / "audit.log"
    monkeypatch.setattr("src.audit.AUDIT_PATH", log_path)

    get_document_section(Team.FINANCE, "hr-salary-bands", "band-structure")
    line = json.loads(log_path.read_text(encoding="utf-8"))

    assert line["outcome"] == "not_found"
    assert line["query"] == "hr-salary-bands/band-structure"
    assert "90,000" not in line["query"]
    assert RAW_KEY not in log_path.read_text(encoding="utf-8")


def test_query_is_truncated_and_raw_key_is_not_a_team(tmp_path, monkeypatch):
    log_path = tmp_path / "audit.log"
    monkeypatch.setattr("src.audit.AUDIT_PATH", log_path)

    record_call(RAW_KEY, "ask", "x" * 250, "unauthorized")
    line = json.loads(log_path.read_text(encoding="utf-8"))

    assert line["team"] == "anonymous"
    assert line["tool"] == "ask"
    assert line["outcome"] == "unauthorized"
    assert len(line["query"]) == 200
    assert RAW_KEY not in log_path.read_text(encoding="utf-8")
