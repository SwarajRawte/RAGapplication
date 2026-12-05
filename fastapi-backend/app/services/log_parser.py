from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re


LINE_PATTERN = re.compile(
    r'^(?P<timestamp>\S+)\s+(?P<severity>TRACE|DEBUG|INFO|WARN|ERROR|FATAL)\s+'
    r'(?P<service>\S+)\s+code=(?P<code>\S+)\s+entity=(?P<entity>\S+)\s+'
    r'correlation=(?P<correlation>\S+)\s+message="(?P<message>.*)"$'
)
ALLOWED_SEVERITIES = {"TRACE", "DEBUG", "INFO", "WARN", "ERROR", "FATAL"}


@dataclass(frozen=True)
class ParsedEvent:
    line_number: int
    occurred_at: datetime
    severity: str
    service: str
    code: str
    entity_id: str | None
    correlation_id: str | None
    message: str
    raw_text: str


def _timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _clean_optional(value: object) -> str | None:
    text = str(value or "").strip()
    return None if text in {"", "-", "null", "None"} else text[:120]


def _json_event(line: str, number: int) -> ParsedEvent:
    data = json.loads(line)
    severity = str(data.get("severity") or data.get("level") or "").upper()
    if severity not in ALLOWED_SEVERITIES:
        raise ValueError("invalid severity")
    return ParsedEvent(
        number,
        _timestamp(str(data.get("timestamp") or data.get("occurred_at"))),
        severity,
        str(data.get("service") or data.get("component") or "unknown")[:100],
        str(data.get("code") or data.get("error_code") or "UNCLASSIFIED")[:100],
        _clean_optional(data.get("entity") or data.get("entity_id")),
        _clean_optional(data.get("correlation") or data.get("correlation_id")),
        str(data.get("message") or "")[:4000],
        line[:8000],
    )


def parse_log(content: bytes) -> tuple[list[ParsedEvent], int]:
    text = content.decode("utf-8-sig", errors="strict")
    events: list[ParsedEvent] = []
    rejected = 0
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#") or raw[:1].isspace():
            continue
        try:
            if line.startswith("{"):
                events.append(_json_event(line, number))
                continue
            match = LINE_PATTERN.match(line)
            if not match:
                raise ValueError("unsupported format")
            values = match.groupdict()
            events.append(ParsedEvent(
                number,
                _timestamp(values["timestamp"]),
                values["severity"],
                values["service"][:100],
                values["code"][:100],
                _clean_optional(values["entity"]),
                _clean_optional(values["correlation"]),
                values["message"][:4000],
                raw[:8000],
            ))
        except (ValueError, TypeError, json.JSONDecodeError):
            rejected += 1
    return events, rejected
