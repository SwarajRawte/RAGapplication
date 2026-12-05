# Testing and evaluation results

Evaluation date: 4 December 2026

Environment: Docker Desktop on Windows, Python 3.13 backend container, React
19 frontend, PostgreSQL 17 with pgvector, and local headless Chrome.

## Automated test results

| Check | Result |
| --- | --- |
| Backend unit, security, parser, and correlation tests | 22 passed |
| Frontend unit tests | 1 passed |
| TypeScript and production Vite build | Passed |
| Playwright dashboard workflow tests | 4 passed |
| Rejected live API failure cases | 4 of 4 passed |

The live failure cases verified empty input (HTTP 400), unsupported extension
(HTTP 400), invalid UTF-8 (HTTP 400), and a file with no supported events
(HTTP 422). The backend suite additionally verifies oversized input (HTTP 413)
without allocating or processing the full configured 100 MB limit.

## Labeled quality evaluation

The synthetic corpus contains four scenarios and five expected incidents.

| Metric | Result | Target |
| --- | ---: | ---: |
| Parser precision | 1.00 | >= 0.95 |
| Parser recall | 1.00 | >= 0.95 |
| Pairwise correlation precision | 1.00 | >= 0.90 |
| Pairwise correlation recall | 1.00 | >= 0.90 |
| Severity and primary-code classification accuracy | 1.00 (5/5) | >= 0.90 |

These values describe only the labeled synthetic prototype corpus and must not
be interpreted as production accuracy.

## Latency

Offline parsing and correlation were measured across 100 fixture executions:
median 0.031 ms, p95 0.090 ms, and maximum 0.261 ms.

End-to-end upload-to-result latency used one warm-up plus five recorded runs
per size. The evaluator created 18 synthetic uploads and confirmed that all 18
were deleted afterward.

| Approximate input | Actual bytes | Median | p95 |
| --- | ---: | ---: | ---: |
| 10 KB | 10,260 | 714.66 ms | 966.61 ms |
| 100 KB | 102,556 | 1,286.55 ms | 1,584.86 ms |
| 1 MB | 1,048,623 | 5,590.79 ms | 6,050.97 ms |

Measurements are local-machine results and include parsing, persistence,
correlation, retrieval, and incident creation. They do not include a live
ServiceNow dependency.

## Usability status

The automated desktop and mobile workflow checks pass. The three-to-five
participant usefulness study remains pending because human responses must be
collected rather than fabricated. Use the protocol in evaluation-plan.md and
append only anonymized aggregate results.
