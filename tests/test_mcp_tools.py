import json

import pytest

from src.models import Team
from src.tools import get_document_section, list_sources, search_knowledge


class _FakeServer:
    def __init__(self):
        self.calls = []

    def run(self, transport, **kwargs):
        self.calls.append((transport, kwargs))


def test_finance_tools_hide_salary_content():
    payload = {
        "search": search_knowledge(Team.FINANCE, "salary bands"),
        "section": get_document_section(Team.FINANCE, "hr-salary-bands", "band-structure"),
        "sources": list_sources(Team.FINANCE),
    }
    blob = json.dumps(payload)

    assert "90,000" not in blob
    assert "130,000" not in blob
    assert "Salary Bands" not in blob
    assert "hr-salary-bands" not in blob
    assert payload["search"]["body"] == {"result": "not_found"}
    assert payload["section"]["body"] == {"result": "not_found"}


def test_tool_schemas_have_no_team_or_key(monkeypatch):
    monkeypatch.setenv("API_KEYS", "finance_key:finance,revoked_key:revoked")
    monkeypatch.setenv("API_KEY", "finance_key")
    from src.mcp_server import build_server

    server = build_server()
    tools = {tool.name: tool for tool in server._tool_manager.list_tools()}

    assert set(tools) == {"search_knowledge", "get_document_section", "list_sources"}
    for tool in tools.values():
        properties = tool.parameters.get("properties", {})
        assert "team" not in properties
        assert "key" not in properties
        assert "api_key" not in properties
    assert set(tools["search_knowledge"].parameters["properties"]) == {"query", "top_k"}
    assert set(tools["get_document_section"].parameters["properties"]) == {"doc_id", "section_id"}
    assert tools["list_sources"].parameters.get("properties", {}) == {}


def test_missing_and_revoked_keys_refuse_every_call(monkeypatch, tmp_path):
    monkeypatch.setenv("API_KEYS", "finance_key:finance,revoked_key:revoked")
    monkeypatch.setattr("src.audit.AUDIT_PATH", tmp_path / "audit.log")
    monkeypatch.delenv("API_KEY", raising=False)
    from src.mcp_server import build_server

    missing = build_server()
    monkeypatch.setenv("API_KEY", "revoked_key")
    revoked = build_server()

    def call(server, name, *args):
        return server._tool_manager.get_tool(name).fn(*args)

    missing_search = call(missing, "search_knowledge", "salary bands")
    revoked_search = call(revoked, "search_knowledge", "salary bands")
    revoked_section = call(revoked, "get_document_section", "hr-salary-bands", "band-structure")
    missing_sources = call(missing, "list_sources")

    assert missing_search == revoked_search == revoked_section == missing_sources
    assert missing_search == {"status": "unauthorized", "detail": "unauthorized"}
    text = (tmp_path / "audit.log").read_text(encoding="utf-8")
    assert "finance_key" not in text
    assert "revoked_key" not in text
    assert "90,000" not in text
    assert all(json.loads(line)["outcome"] == "unauthorized" for line in text.splitlines())


def test_main_defaults_to_stdio(monkeypatch):
    fake = _FakeServer()
    monkeypatch.setattr("src.mcp_server.build_server", lambda: fake)
    monkeypatch.delenv("MCP_TRANSPORT", raising=False)
    from src.mcp_server import main

    main()

    assert fake.calls == [("stdio", {})]


def test_main_serves_streamable_http_on_configured_host_and_port(monkeypatch):
    fake = _FakeServer()
    monkeypatch.setattr("src.mcp_server.build_server", lambda: fake)
    monkeypatch.setenv("MCP_TRANSPORT", "streamable-http")
    monkeypatch.setenv("MCP_HOST", "0.0.0.0")
    monkeypatch.setenv("MCP_PORT", "8123")
    from src.mcp_server import main

    main()

    assert fake.calls == [
        ("streamable-http", {"host": "0.0.0.0", "port": 8123}),
    ]


def test_main_rejects_unknown_transport(monkeypatch):
    fake = _FakeServer()
    monkeypatch.setattr("src.mcp_server.build_server", lambda: fake)
    monkeypatch.setenv("MCP_TRANSPORT", "sse")
    from src.mcp_server import main

    with pytest.raises(ValueError):
        main()
    assert fake.calls == []

