from __future__ import annotations

import re
from typing import Any

import httpx

from .config import ServiceNowSettings


SYS_ID = re.compile(r"^[0-9a-fA-F]{32}$")
INCIDENT_NUMBER = re.compile(r"^INC\d{5,20}$", re.IGNORECASE)
SAFE_CHOICE = re.compile(r"^[A-Za-z0-9 _.-]{1,80}$")
READ_FIELDS = (
    "sys_id,number,short_description,description,state,priority,impact,urgency,"
    "active,category,subcategory,assignment_group,assigned_to,opened_at,sys_updated_on,close_notes"
)
UPDATE_FIELDS = {
    "state", "priority", "impact", "urgency", "assigned_to", "assignment_group",
    "work_notes", "comments", "close_code", "close_notes", "category", "subcategory",
}


class ServiceNowError(RuntimeError):
    pass


def _clean_query(value: str, maximum: int = 200) -> str:
    cleaned = " ".join(value.replace("^", " ").replace("=", " ").split())
    if not cleaned:
        raise ValueError("query must not be empty")
    return cleaned[:maximum]


class ServiceNowClient:
    def __init__(self, settings: ServiceNowSettings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        auth: httpx.Auth | None = None
        if settings.auth_mode == "basic":
            auth = httpx.BasicAuth(settings.username or "", settings.password or "")
        elif settings.auth_mode == "bearer":
            headers["Authorization"] = f"Bearer {settings.token}"
        else:
            headers["Cookie"] = settings.cookie or ""
        self._http = httpx.AsyncClient(
            base_url=settings.instance_url,
            headers=headers,
            auth=auth,
            verify=settings.verify_ssl,
            timeout=settings.timeout_seconds,
            follow_redirects=False,
            transport=transport,
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "ServiceNowClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def _request(self, method: str, path: str, *, params: dict[str, Any] | None = None, json: dict[str, Any] | None = None) -> Any:
        headers: dict[str, str] = {}
        if method in {"POST", "PATCH", "PUT", "DELETE"}:
            self.settings.require_write_auth()
            if self.settings.auth_mode == "cookie":
                headers["X-UserToken"] = self.settings.xsrf_token or ""
        try:
            response = await self._http.request(method, path, params=params, json=json, headers=headers)
        except httpx.RequestError as exc:
            raise ServiceNowError(f"ServiceNow request failed: {exc.__class__.__name__}") from exc
        if response.is_redirect:
            raise ServiceNowError("ServiceNow redirected the API request; verify SN_INSTANCE and authentication")
        if response.status_code >= 400:
            detail = ""
            try:
                error = response.json().get("error", {})
                detail = str(error.get("message") or error.get("detail") or "")[:300]
            except (ValueError, AttributeError):
                pass
            suffix = f": {detail}" if detail else ""
            raise ServiceNowError(f"ServiceNow returned HTTP {response.status_code}{suffix}")
        try:
            return response.json().get("result")
        except (ValueError, AttributeError) as exc:
            raise ServiceNowError("ServiceNow returned an invalid JSON response") from exc

    async def search_incidents(self, query: str | None = None, *, state: str | None = None, priority: str | None = None, active: bool | None = None, limit: int = 20) -> list[dict[str, Any]]:
        clauses: list[str] = []
        if query:
            value = _clean_query(query)
            if INCIDENT_NUMBER.fullmatch(value):
                clauses.append(f"number={value.upper()}")
            else:
                clauses.append(f"short_descriptionLIKE{value}")
        if state:
            if not state.isdigit() or len(state) > 3:
                raise ValueError("state must be a numeric ServiceNow state value")
            clauses.append(f"state={state}")
        if priority:
            if priority not in {"1", "2", "3", "4", "5"}:
                raise ValueError("priority must be 1, 2, 3, 4, or 5")
            clauses.append(f"priority={priority}")
        if active is not None:
            clauses.append(f"active={'true' if active else 'false'}")
        clauses.append("ORDERBYDESCsys_updated_on")
        result = await self._request("GET", "/api/now/table/incident", params={
            "sysparm_query": "^".join(clauses),
            "sysparm_fields": READ_FIELDS,
            "sysparm_display_value": "true",
            "sysparm_exclude_reference_link": "true",
            "sysparm_limit": str(max(1, min(limit, 100))),
        })
        return result if isinstance(result, list) else []

    async def get_incident(self, identifier: str) -> dict[str, Any] | None:
        value = identifier.strip()
        if SYS_ID.fullmatch(value):
            result = await self._request("GET", f"/api/now/table/incident/{value}", params={
                "sysparm_fields": READ_FIELDS,
                "sysparm_display_value": "true",
                "sysparm_exclude_reference_link": "true",
            })
            return result if isinstance(result, dict) else None
        if not INCIDENT_NUMBER.fullmatch(value):
            raise ValueError("identifier must be an incident number or 32-character sys_id")
        incidents = await self.search_incidents(value, limit=1)
        return incidents[0] if incidents else None

    async def create_incident(self, short_description: str, *, description: str | None = None, impact: str = "3", urgency: str = "3", category: str | None = None) -> dict[str, Any]:
        title = " ".join(short_description.split())
        if not 3 <= len(title) <= 160:
            raise ValueError("short_description must contain 3 to 160 characters")
        if impact not in {"1", "2", "3"} or urgency not in {"1", "2", "3"}:
            raise ValueError("impact and urgency must be 1, 2, or 3")
        payload: dict[str, Any] = {"short_description": title, "impact": impact, "urgency": urgency}
        if description:
            payload["description"] = description[:4000]
        if category:
            if not SAFE_CHOICE.fullmatch(category):
                raise ValueError("category contains unsupported characters")
            payload["category"] = category
        result = await self._request("POST", "/api/now/table/incident", json=payload)
        if not isinstance(result, dict):
            raise ServiceNowError("ServiceNow did not return the created incident")
        return result

    async def update_incident(self, identifier: str, fields: dict[str, Any]) -> dict[str, Any]:
        unknown = set(fields) - UPDATE_FIELDS
        if unknown:
            raise ValueError(f"Unsupported update field(s): {', '.join(sorted(unknown))}")
        if not fields:
            raise ValueError("At least one update field is required")
        incident = await self.get_incident(identifier)
        if not incident or not SYS_ID.fullmatch(str(incident.get("sys_id", ""))):
            raise ValueError("Incident was not found")
        payload = {name: str(value)[:4000] for name, value in fields.items()}
        result = await self._request("PATCH", f"/api/now/table/incident/{incident['sys_id']}", json=payload)
        if not isinstance(result, dict):
            raise ServiceNowError("ServiceNow did not return the updated incident")
        return result
