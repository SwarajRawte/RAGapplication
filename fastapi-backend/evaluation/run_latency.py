from __future__ import annotations

import argparse
import json
from statistics import median
from time import perf_counter
from uuid import UUID, uuid4

import httpx

from app.database import connection


SIZES = {
    "10 KB": 10 * 1024,
    "100 KB": 100 * 1024,
    "1 MB": 1024 * 1024,
}


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    return ordered[round((len(ordered) - 1) * percentile)]


def _payload(target_bytes: int, run_id: str) -> bytes:
    lines: list[str] = []
    number = 0
    while sum(len(line) + 1 for line in lines) < target_bytes:
        number += 1
        lines.append(
            "2026-01-15T12:00:00Z ERROR Evaluation "
            f"code=UPSTREAM_TIMEOUT entity=EVAL correlation={run_id} "
            f'message="synthetic timeout event {number}"'
        )
    return ("\n".join(lines) + "\n").encode()


def run(base_url: str) -> dict:
    created_ids: list[UUID] = []
    measurements: dict[str, dict] = {}
    with httpx.Client(base_url=base_url, timeout=180) as client:
        for label, target_size in SIZES.items():
            latencies: list[float] = []
            actual_size = 0
            for attempt in range(6):
                payload = _payload(target_size, f"EVAL-{uuid4()}")
                actual_size = len(payload)
                started = perf_counter()
                response = client.post(
                    "/api/logs/upload",
                    files={"file": (f"evaluation-{label}-{attempt}.log", payload, "text/plain")},
                )
                elapsed_ms = (perf_counter() - started) * 1000
                response.raise_for_status()
                created_ids.append(UUID(response.json()["upload_id"]))
                if attempt:
                    latencies.append(elapsed_ms)
            measurements[label] = {
                "actual_bytes": actual_size,
                "runs": len(latencies),
                "median_ms": round(median(latencies), 2),
                "p95_ms": round(_percentile(latencies, 0.95), 2),
                "maximum_ms": round(max(latencies), 2),
            }

    with connection() as conn:
        deleted = conn.execute(
            "DELETE FROM log_uploads WHERE id = ANY(%s) RETURNING id",
            (created_ids,),
        ).fetchall()

    return {
        "base_url": base_url,
        "measurements": measurements,
        "synthetic_uploads_created": len(created_ids),
        "synthetic_uploads_cleaned": len(deleted),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://backend:8000")
    arguments = parser.parse_args()
    print(json.dumps(run(arguments.base_url.rstrip("/")), indent=2))
