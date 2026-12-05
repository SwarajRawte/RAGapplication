from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any

from ..config import settings


class ServiceNowBridgeError(RuntimeError):
    pass


def _value(record: dict[str, Any], name: str, default: str = "") -> str:
    value = record.get(name, default)
    if isinstance(value, dict):
        value = value.get("display_value") or value.get("value") or default
    return str(value or default)


def _severity(priority: str) -> str:
    number = priority.strip()[:1]
    return {"1": "CRITICAL", "2": "HIGH", "3": "MEDIUM"}.get(number, "LOW")


def _status(state: str, active: str) -> str:
    normalized = state.casefold()
    if active.casefold() == "false" or any(word in normalized for word in ("resolved", "closed", "cancelled")):
        return "RESOLVED"
    if any(word in normalized for word in ("progress", "assigned", "pending", "hold")):
        return "INVESTIGATING"
    return "OPEN"


def _timestamp(value: str) -> str:
    if not value:
        return datetime.now(timezone.utc).isoformat()
    candidate = value.replace(" ", "T")
    if len(candidate) == 19:
        candidate += "Z"
    return candidate


def normalize_servicenow_incident(record: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    sys_id = _value(record, "sys_id")
    number = _value(record, "number", "ServiceNow incident")
    title = _value(record, "short_description", number)
    priority = _value(record, "priority", "4")
    state = _value(record, "state", "New")
    active = _value(record, "active", "true")
    opened = _timestamp(_value(record, "opened_at") or _value(record, "sys_updated_on"))
    result: dict[str, Any] = {
        "id": f"servicenow:{sys_id or number}",
        "external_id": sys_id or number,
        "number": number,
        "title": title,
        "severity": _severity(priority),
        "status": _status(state, active),
        "first_seen": opened,
        "last_seen": _timestamp(_value(record, "sys_updated_on") or opened),
        "event_count": 0,
        "confidence": "SERVICENOW",
        "similarity": None,
        "source": "SERVICENOW",
    }
    if detail:
        description = _value(record, "description") or title
        assignment = _value(record, "assignment_group") or "Unassigned"
        result.update({
            "summary": description,
            "probable_cause": "ServiceNow does not provide a confirmed probable cause for this record.",
            "recommended_action": _value(record, "close_notes") or f"Review the live record with {assignment}.",
            "analysis_source": "SERVICENOW_MCP",
            "uncertainty_notice": f"Live ServiceNow record {number}. Changes must be made through an approved ServiceNow workflow.",
            "events": [],
            "findings": [],
            "references": [],
        })
    return result


def _structured_result(result: Any) -> Any:
    payload = getattr(result, "structured_content", None)
    if isinstance(payload, dict) and "result" in payload:
        return payload["result"]
    if payload is not None:
        return payload
    for item in getattr(result, "content", []):
        text = getattr(item, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                continue
    return None


async def call_servicenow_tool(name: str, arguments: dict[str, Any]) -> Any:
    try:
        from mcp import Client

        async with Client(settings.servicenow_mcp_url) as client:
            result = await client.call_tool(name, arguments)
    except Exception as exc:
        raise ServiceNowBridgeError("ServiceNow MCP is unavailable or its session has expired") from exc
    if getattr(result, "is_error", False):
        raise ServiceNowBridgeError("ServiceNow MCP rejected the request; verify its authentication session")
    return _structured_result(result)


async def search_servicenow_incidents(query: str | None, severity: str | None,
                                      status: str | None, limit: int) -> list[dict[str, Any]]:
    priority = {"CRITICAL": "1", "HIGH": "2", "MEDIUM": "3", "LOW": "4"}.get(severity or "")
    active = None if not status else status != "RESOLVED"
    payload = await call_servicenow_tool("search_incidents", {
        "query": query or None,
        "priority": priority,
        "active": active,
        "limit": min(limit, 100),
    })
    records = payload if isinstance(payload, list) else []
    return [normalize_servicenow_incident(record) for record in records if isinstance(record, dict)]


async def get_servicenow_incident(identifier: str) -> dict[str, Any] | None:
    payload = await call_servicenow_tool("get_incident", {"identifier": identifier})
    return normalize_servicenow_incident(payload, detail=True) if isinstance(payload, dict) else None
