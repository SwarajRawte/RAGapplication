import asyncio
from dataclasses import replace
from datetime import datetime, timezone
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile

from app import main
from app.services.investigation import correlate_and_investigate
from app.services.log_parser import ParsedEvent, parse_log


def _event(
    code: str,
    *,
    severity: str = "ERROR",
    correlation_id: str | None = "case-1",
    minute: int = 0,
    message: str = "failure",
) -> ParsedEvent:
    return ParsedEvent(
        line_number=minute + 1,
        occurred_at=datetime(2026, 1, 15, 12, minute, tzinfo=timezone.utc),
        severity=severity,
        service="EvaluationService",
        code=code,
        entity_id="entity-1",
        correlation_id=correlation_id,
        message=message,
        raw_text=message,
    )


@pytest.mark.parametrize(
    ("code", "expected_text"),
    [
        ("UPSTREAM_TIMEOUT", "timeout"),
        ("NULL_REFERENCE", "null-reference"),
        ("QUANTITY_MISMATCH", "quantity"),
        ("ORA-00001", "unique-constraint"),
    ],
)
def test_each_approved_rule_produces_confirmed_evidence(code: str, expected_text: str):
    incident = correlate_and_investigate([_event(code)])[0]

    assert incident.confidence == "MEDIUM"
    assert incident.findings[0].confirmed is True
    assert expected_text in incident.findings[0].statement.lower()
    assert incident.probable_cause
    assert incident.recommended_action


def test_fatal_evidence_maps_to_critical_severity():
    incident = correlate_and_investigate([_event("NULL_REFERENCE", severity="FATAL")])[0]
    assert incident.severity == "CRITICAL"


def test_information_events_do_not_create_incidents():
    assert correlate_and_investigate([_event("UPSTREAM_TIMEOUT", severity="INFO")]) == []


def test_fallback_correlation_splits_events_outside_five_minute_window():
    incidents = correlate_and_investigate([
        _event("UPSTREAM_TIMEOUT", correlation_id=None, minute=0),
        _event("UPSTREAM_TIMEOUT", correlation_id=None, minute=6),
    ])
    assert len(incidents) == 2


def test_explicit_correlation_groups_events_across_services():
    first = _event("UPSTREAM_TIMEOUT", minute=0)
    second = ParsedEvent(
        **{
            **first.__dict__,
            "line_number": 2,
            "occurred_at": datetime(2026, 1, 15, 12, 1, tzinfo=timezone.utc),
            "service": "DependencyService",
        }
    )
    incidents = correlate_and_investigate([first, second])
    assert len(incidents) == 1
    assert len(incidents[0].events) == 2
    assert incidents[0].confidence == "HIGH"


def test_invalid_utf8_is_rejected():
    with pytest.raises(UnicodeDecodeError):
        parse_log(b"\xff\xfe\x00")


def test_malicious_text_is_treated_as_log_data():
    payload = (
        '2026-01-15T12:00:00Z ERROR Gateway code=UPSTREAM_TIMEOUT '
        'entity=GW correlation=XSS-1 message="<script>alert(1)</script>"'
    )
    events, rejected = parse_log(payload.encode())
    incidents = correlate_and_investigate(events)

    assert rejected == 0
    assert events[0].message == "<script>alert(1)</script>"
    assert len(incidents) == 1


def test_oversized_upload_returns_413_without_processing(monkeypatch):
    monkeypatch.setattr(
        main,
        "settings",
        replace(main.settings, max_upload_bytes=5),
    )
    upload = UploadFile(file=BytesIO(b"123456"), filename="oversized.log")

    with pytest.raises(HTTPException) as caught:
        asyncio.run(main.upload_log(upload))

    assert caught.value.status_code == 413
