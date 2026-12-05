from __future__ import annotations

import json
from pathlib import Path
from statistics import median
from time import perf_counter

from app.services.investigation import correlate_and_investigate
from app.services.log_parser import parse_log


FIXTURE_PATH = Path(__file__).with_name("labeled_cases.json")


def _pairs(groups: list[set[int]]) -> set[tuple[int, int]]:
    return {
        (left, right)
        for group in groups
        for left in group
        for right in group
        if left < right
    }


def _ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 4) if denominator else 1.0


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    index = round((len(ordered) - 1) * percentile)
    return ordered[index]


def evaluate() -> dict:
    fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    expected_event_lines: set[tuple[str, int]] = set()
    predicted_event_lines: set[tuple[str, int]] = set()
    expected_pairs: set[tuple[str, int, int]] = set()
    predicted_pairs: set[tuple[str, int, int]] = set()
    expected_incident_count = 0
    matched_classifications = 0
    rejected_line_count = 0

    for fixture in fixtures:
        content = ("\n".join(fixture["lines"]) + "\n").encode()
        events, rejected = parse_log(content)
        incidents = correlate_and_investigate(events)
        rejected_line_count += rejected

        case_id = fixture["id"]
        expected_event_lines.update((case_id, line) for line in fixture["event_lines"])
        predicted_event_lines.update((case_id, event.line_number) for event in events)

        expected_groups = [set(item["line_numbers"]) for item in fixture["incidents"]]
        predicted_groups = [
            {event.line_number for event in incident.events}
            for incident in incidents
        ]
        expected_pairs.update((case_id, left, right) for left, right in _pairs(expected_groups))
        predicted_pairs.update((case_id, left, right) for left, right in _pairs(predicted_groups))

        predicted_by_lines = {
            frozenset(event.line_number for event in incident.events): incident
            for incident in incidents
        }
        for expected in fixture["incidents"]:
            expected_incident_count += 1
            incident = predicted_by_lines.get(frozenset(expected["line_numbers"]))
            if incident is None:
                continue
            codes = [event.code for event in incident.events]
            primary_code = max(set(codes), key=codes.count)
            if (
                primary_code == expected["primary_code"]
                and incident.severity == expected["severity"]
            ):
                matched_classifications += 1

    latencies_ms: list[float] = []
    for _ in range(25):
        for fixture in fixtures:
            content = ("\n".join(fixture["lines"]) + "\n").encode()
            started = perf_counter()
            events, _ = parse_log(content)
            correlate_and_investigate(events)
            latencies_ms.append((perf_counter() - started) * 1000)

    parser_true_positive = len(expected_event_lines & predicted_event_lines)
    correlation_true_positive = len(expected_pairs & predicted_pairs)
    return {
        "fixture_count": len(fixtures),
        "parser": {
            "precision": _ratio(parser_true_positive, len(predicted_event_lines)),
            "recall": _ratio(parser_true_positive, len(expected_event_lines)),
            "rejected_lines": rejected_line_count,
        },
        "correlation": {
            "pairwise_precision": _ratio(correlation_true_positive, len(predicted_pairs)),
            "pairwise_recall": _ratio(correlation_true_positive, len(expected_pairs)),
        },
        "classification": {
            "correct": matched_classifications,
            "expected": expected_incident_count,
            "accuracy": _ratio(matched_classifications, expected_incident_count),
        },
        "offline_pipeline_latency_ms": {
            "median": round(median(latencies_ms), 3),
            "p95": round(_percentile(latencies_ms, 0.95), 3),
            "maximum": round(max(latencies_ms), 3),
        },
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
