# Synthetic sample logs

These five files contain fictional events for demonstrating upload, normalization, correlation, and investigation. They contain no workplace, customer, or production data.

- `application.log` demonstrates timeouts, a null reference, and a duplicate-record error.
- `inventory.log` demonstrates inventory mismatches and stale snapshots.
- `order.log`, `allocation.log`, and `jobs.log` provide additional correlation scenarios.

Upload a file through the React interface. The FastAPI parser accepts the documented structured text format and JSON Lines. Do not add confidential logs to this folder.
