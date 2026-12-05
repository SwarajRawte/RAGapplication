from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from .log_parser import ParsedEvent


@dataclass(frozen=True)
class Finding:
    finding_type: str
    statement: str
    confirmed: bool


@dataclass(frozen=True)
class IncidentCandidate:
    key: str
    title: str
    severity: str
    first_seen: datetime
    last_seen: datetime
    events: list[ParsedEvent]
    findings: list[Finding]
    probable_cause: str
    recommended_action: str
    confidence: str


RULES = {
    "UPSTREAM_TIMEOUT": (
        "Repeated upstream timeout responses were detected.",
        "The upstream dependency or its timeout configuration may be contributing to the failure.",
        "Check upstream latency, retry volume, and timeout settings before changing configuration.",
    ),
    "NULL_REFERENCE": (
        "A null-reference exception was detected.",
        "An optional or missing value may be reaching code that expects a populated object.",
        "Inspect the cited event and validate the referenced input before adding a code guard.",
    ),
    "QUANTITY_MISMATCH": (
        "The reported actual quantity differs from the expected quantity.",
        "A stale inventory snapshot or incomplete reconciliation may be contributing to the mismatch.",
        "Compare the source transaction and latest inventory snapshot, then rerun reconciliation.",
    ),
    "ORA-00001": (
        "A unique-constraint violation was detected.",
        "A duplicate identifier or retry may have attempted to create an existing record.",
        "Trace the identifier and retry history before changing the constraint or source data.",
    ),
}


def _key(event: ParsedEvent) -> str:
    if event.correlation_id:
        return f"correlation:{event.correlation_id}"
    bucket = int(event.occurred_at.timestamp()) // 300
    return f"fallback:{event.service}:{event.code}:{bucket}"


def _severity(events: list[ParsedEvent]) -> str:
    values = {event.severity for event in events}
    if "FATAL" in values:
        return "CRITICAL"
    if "ERROR" in values:
        return "HIGH"
    return "MEDIUM"


def correlate_and_investigate(events: list[ParsedEvent]) -> list[IncidentCandidate]:
    grouped: dict[str, list[ParsedEvent]] = defaultdict(list)
    for event in events:
        if event.severity in {"WARN", "ERROR", "FATAL"}:
            grouped[_key(event)].append(event)

    incidents: list[IncidentCandidate] = []
    for key, group in grouped.items():
        ordered = sorted(group, key=lambda item: item.occurred_at)
        codes = [event.code for event in ordered]
        primary = max(set(codes), key=codes.count)
        rule = RULES.get(primary)
        if rule:
            confirmed, cause, action = rule
            findings = [Finding("DETERMINISTIC_RULE", confirmed, True)]
            confidence = "HIGH" if len(ordered) >= 2 else "MEDIUM"
        else:
            cause = "The uploaded evidence does not match a known diagnostic rule."
            action = "Review the cited events and add a validated rule only after confirming the pattern."
            findings = [Finding("UNCLASSIFIED_PATTERN", f"{len(ordered)} related warning or error events were grouped.", True)]
            confidence = "LOW"
        if len(ordered) >= 3:
            findings.append(Finding("REPEATED_FAILURE", f"The same incident group contains {len(ordered)} events.", True))
        incidents.append(IncidentCandidate(
            key,
            f"{primary.replace('_', ' ').title()} in {ordered[0].service}",
            _severity(ordered),
            ordered[0].occurred_at,
            ordered[-1].occurred_at,
            ordered,
            findings,
            cause,
            action,
            confidence,
        ))
    return sorted(incidents, key=lambda item: item.first_seen, reverse=True)
