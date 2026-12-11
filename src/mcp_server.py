"""MCP server for the knowledge tools.

The caller's team is resolved once from the API_KEY environment variable when
the server starts. The tools do not accept a team or a key. A missing,
unknown, or revoked key refuses every call with the same unauthorized error.
"""

import os
from typing import Any

from mcp.server.mcpserver import MCPServer

from src.audit import record_call
from src.config import load_api_keys, resolve_team
from src.models import Team
from src.tools import get_document_section as fetch_section
from src.tools import list_sources as fetch_sources
from src.tools import search_knowledge as run_search

UNAUTHORIZED = {"status": "unauthorized", "detail": "unauthorized"}


def resolve_startup_team() -> Team | None:
    """Map API_KEY to a team once. Missing, unknown, and revoked keys are None."""
    raw_key = os.environ.get("API_KEY")
    if not raw_key:
        return None
    try:
        keys = load_api_keys()
    except RuntimeError:
        return None
    return resolve_team(raw_key, keys)


def build_server() -> MCPServer:
    """Register the three tools. The team is captured here and never re-read."""
    team = resolve_startup_team()
    server = MCPServer(name="secure-knowledge")

    def reject(tool: str, query: str) -> dict[str, str]:
        record_call("anonymous", tool, query, "unauthorized")
        return dict(UNAUTHORIZED)

    @server.tool()
    def search_knowledge(query: str, top_k: int = 5) -> dict[str, Any]:
        """Search the documents this team is allowed to read."""
        if team is None:
            return reject("search_knowledge", query)
        return run_search(team, query, top_k)

    @server.tool()
    def get_document_section(doc_id: str, section_id: str) -> dict[str, Any]:
        """Return one section this team is allowed to read."""
        if team is None:
            return reject("get_document_section", f"{doc_id}/{section_id}")
        return fetch_section(team, doc_id, section_id)

    @server.tool()
    def list_sources() -> dict[str, Any]:
        """List the document titles this team is allowed to see."""
        if team is None:
            return reject("list_sources", "")
        return fetch_sources(team)

    return server


def main() -> None:
    """Serve over stdio by default. MCP_TRANSPORT=streamable-http serves HTTP for Docker."""
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    server = build_server()
    if transport == "stdio":
        server.run(transport="stdio")
    elif transport == "streamable-http":
        server.run(
            transport="streamable-http",
            host=os.environ.get("MCP_HOST", "127.0.0.1"),
            port=int(os.environ.get("MCP_PORT", "8001")),
        )
    else:
        raise ValueError(f"MCP_TRANSPORT must be 'stdio' or 'streamable-http', got {transport!r}")


if __name__ == "__main__":
    main()
