# SupportCopilot project memory

SupportCopilot is a college prototype for support engineers investigating application logs. An engineer can follow an incident from its dashboard entry to the original log lines, review a suggested cause, leave feedback and export a JSON report.

## Investigation workflow

- `fastapi-backend/app/main.py` handles uploads, incident search, chat, feedback and reports. In `app/services/`, `log_parser.py` normalizes UTF-8 logs and `investigation.py` correlates events and applies diagnostic rules. Findings retain their supporting events and line numbers.
- `retrieval.py` indexes runbooks from `fastapi-backend/knowledge/` and optional uploaded source code using FastEmbed and PostgreSQL with pgvector. Index source before uploading the corresponding log to include it in that investigation. A literal error-code match identifies an exact source line. A semantic match is labeled **Related code match**.
- The dashboard presents confirmed findings and probable causes separately. Ollama can refine a suggested cause. Incident-search chat uses a deterministic planner and works without an LLM.

## Entry points and integrations

- `frontend/` contains the React, TypeScript and Vite dashboard. From the repository root, `docker compose up --build` starts the dashboard on port 5173, the main FastAPI service on 8000, the agent API on 8002 and PostgreSQL on host port 55432 by default. Synthetic demo inputs include `logs/application.log` and `logs/inventory.log`.
- `fastapi-backend/app/agent_main.py` exposes the Microsoft Copilot chat and health routes. Chat requires a Microsoft Entra access token with the configured delegated scope. The connector contract is in `docs/supportcopilot-connector.openapi.yaml`.
- `servicenow-mcp/` is optional and runs under the `servicenow` Compose profile. Dashboard and chat search can combine local and ServiceNow incidents. Local results remain available if the connector is unavailable.

## Verification

- Run `python -m pytest` separately from `fastapi-backend/` and `servicenow-mcp/`. Each has its own `app` package and requirements file.
- From `frontend/`, run `npm test` and `npm run build`. The Playwright suite (`npm run test:e2e`) expects a running dashboard with incident data.
- From `fastapi-backend/`, run `python -m evaluation.run_evaluation` for the offline labeled corpus. `docs/evaluation-results.md` records the December 4, 2026 synthetic evaluation and lists the human usefulness study as pending. Its protocol is in `docs/evaluation-plan.md`.
