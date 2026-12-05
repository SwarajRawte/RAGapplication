from __future__ import annotations

import argparse
import json

import httpx


CASES = [
    ("empty_upload", "empty.log", b"", 400),
    ("unsupported_extension", "payload.exe", b"not executable", 400),
    ("invalid_utf8", "invalid.log", b"\xff\xfe\x00", 400),
    ("no_supported_events", "malformed.log", b"this is not a supported event\n", 422),
]


def run(base_url: str) -> dict:
    results = []
    with httpx.Client(base_url=base_url, timeout=30) as client:
        health = client.get("/api/health")
        health.raise_for_status()
        for name, filename, content, expected_status in CASES:
            response = client.post(
                "/api/logs/upload",
                files={"file": (filename, content, "application/octet-stream")},
            )
            results.append(
                {
                    "case": name,
                    "expected_status": expected_status,
                    "actual_status": response.status_code,
                    "passed": response.status_code == expected_status,
                }
            )
    return {
        "base_url": base_url,
        "health": "ok",
        "passed": sum(item["passed"] for item in results),
        "total": len(results),
        "cases": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    arguments = parser.parse_args()
    print(json.dumps(run(arguments.base_url.rstrip("/")), indent=2))
