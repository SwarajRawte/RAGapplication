from app.services.investigation import correlate_and_investigate
from app.services.chat_agent import plan_chat
from app.services.log_parser import parse_log
from app.services.retrieval import _source_line_match, knowledge_chunks, lexical_search_for_test, source_code_chunks
from app.services.servicenow_bridge import normalize_servicenow_incident
from app.config import settings, upload_limit_label


def test_upload_limits_default_to_100_mb():
    expected = 100 * 1024 * 1024
    assert settings.max_upload_bytes == expected
    assert settings.max_source_bytes == expected
    assert upload_limit_label(expected) == "100 MB"


def test_normalizes_servicenow_incident_for_unified_dashboard():
    incident = normalize_servicenow_incident({
        "sys_id": "a" * 32,
        "number": "INC0012345",
        "short_description": "Checkout gateway timeout",
        "priority": "2 - High",
        "state": "In Progress",
        "active": "true",
        "opened_at": "2026-01-15 11:55:00",
    })
    assert incident["id"] == f"servicenow:{'a' * 32}"
    assert incident["source"] == "SERVICENOW"
    assert incident["severity"] == "HIGH"
    assert incident["status"] == "INVESTIGATING"


def test_parses_and_correlates_repeated_errors():
    data = b'''2026-01-15T11:55:00Z ERROR Gateway code=UPSTREAM_TIMEOUT entity=GW correlation=C-1 message="timeout one"
2026-01-15T11:55:10Z ERROR Gateway code=UPSTREAM_TIMEOUT entity=GW correlation=C-1 message="timeout two"
2026-01-15T11:55:20Z ERROR Gateway code=UPSTREAM_TIMEOUT entity=GW correlation=C-1 message="timeout three"'''
    events, rejected = parse_log(data)
    incidents = correlate_and_investigate(events)
    assert rejected == 0
    assert len(events) == 3
    assert len(incidents) == 1
    assert incidents[0].confidence == "HIGH"
    assert any(f.finding_type == "REPEATED_FAILURE" for f in incidents[0].findings)


def test_accepts_json_lines_and_counts_rejected_lines():
    data = b'{"timestamp":"2026-01-15T11:55:00Z","severity":"WARN","service":"Inventory","code":"SNAPSHOT_STALE","message":"late"}\ninvalid'
    events, rejected = parse_log(data)
    assert len(events) == 1
    assert rejected == 1


def test_retrieves_related_historical_guidance():
    matches = lexical_search_for_test("gateway upstream timeout retries latency")
    assert matches
    assert matches[0].document_id == "timeout-recovery"


def test_knowledge_documents_are_split_into_stable_chunks():
    chunks = knowledge_chunks()
    assert len(chunks) >= 4
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
    assert all(len(chunk.content_hash) == 64 for chunk in chunks)


def test_source_code_is_chunked_without_execution():
    text = "\n".join(f"def function_{number}(): return {number}" for number in range(125))
    chunks = source_code_chunks("example.py", text, "source-example")
    assert len(chunks) == 3
    assert chunks[0].source_type == "SOURCE_CODE"
    assert (chunks[0].line_start, chunks[0].line_end) == (1, 60)
    assert (chunks[-1].line_start, chunks[-1].line_end) == (121, 125)
    assert "lines 1-60" in chunks[0].content
    assert "lines 121-125" in chunks[-1].content


def test_locates_exact_error_code_line_with_context():
    content = """Source file InventoryService.java, lines 61-65:
public void reconcile() {
    if (snapshot.isStale()) {
        throw new InventoryException(\"SNAPSHOT_STALE\");
    }
}"""
    line, excerpt, match_type = _source_line_match(
        content, 61, "SNAPSHOT_STALE stale inventory snapshot", ["SNAPSHOT_STALE"]
    )
    assert line == 63
    assert "63 |" in excerpt
    assert "SNAPSHOT_STALE" in excerpt
    assert match_type == "EXACT_ERROR_CODE"


def test_labels_non_literal_source_line_as_related():
    content = """Source file worker.py, lines 10-11:
retry_request_after_timeout()
mark_job_complete()"""
    line, _, match_type = _source_line_match(content, 10, "upstream timeout retry", ["UPSTREAM_TIMEOUT"])
    assert line == 10
    assert match_type == "RELATED"


def test_chat_agent_plans_semantic_search_with_filters():
    plan = plan_chat("Please find open high severity inventory quantity mismatch incidents")
    assert plan.intent == "SEARCH_INCIDENTS"
    assert plan.severity == "HIGH"
    assert plan.status == "OPEN"
    assert plan.query == "inventory quantity mismatch"


def test_chat_agent_supports_filter_only_and_help_requests():
    assert plan_chat("show all critical incidents").query is None
    assert plan_chat("what can you do?").intent == "HELP"
