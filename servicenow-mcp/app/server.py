from __future__ import annotations

import os
from typing import Any

from mcp.server import MCPServer

from .client import ServiceNowClient
from .config import ServiceNowSettings


mcp = MCPServer(
    "SupportCopilot ServiceNow",
    instructions="Search and manage ServiceNow incidents. Confirm incident writes with the user before calling create_incident or update_incident.",
)


def _client() -> ServiceNowClient:
    return ServiceNowClient(ServiceNowSettings.from_env())


@mcp.tool()
async def search_incidents(query: str | None = None, state: str | None = None, priority: str | None = None, active: bool | None = None, limit: int = 20) -> list[dict[str, Any]]:
    """Search ServiceNow incidents by description, number, state, priority, and active status."""
    async with _client() as client:
        return await client.search_incidents(query, state=state, priority=priority, active=active, limit=limit)


@mcp.tool()
async def get_incident(identifier: str) -> dict[str, Any] | None:
    """Get one ServiceNow incident by INC number or sys_id."""
    async with _client() as client:
        return await client.get_incident(identifier)


@mcp.tool()
async def create_incident(short_description: str, description: str | None = None, impact: str = "3", urgency: str = "3", category: str | None = None) -> dict[str, Any]:
    """Create a ServiceNow incident after the user confirms the write."""
    async with _client() as client:
        return await client.create_incident(short_description, description=description, impact=impact, urgency=urgency, category=category)


@mcp.tool()
async def update_incident(identifier: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Update approved incident fields after the user confirms the write."""
    async with _client() as client:
        return await client.update_incident(identifier, fields)


if __name__ == "__main__":
    transport = os.getenv("MCP_TRANSPORT", "streamable-http").strip().lower()
    if transport == "stdio":
        mcp.run(transport="stdio")
    elif transport == "streamable-http":
        mcp.run(
            transport="streamable-http",
            host=os.getenv("MCP_HOST", "127.0.0.1"),
            port=int(os.getenv("MCP_PORT", "8001")),
            json_response=True,
        )
    else:
        raise ValueError("MCP_TRANSPORT must be stdio or streamable-http")
