# SupportCopilot

SupportCopilot is a college prototype for AI-assisted log investigation. It follows the mandated stack and workflow:

```text
React + TypeScript
        |
        v
FastAPI + Python
        |
        v
PostgreSQL
```

## Implemented workflow

1. Upload a UTF-8 `.log`, `.txt`, or `.jsonl` file up to 100 MB.
2. Validate and normalize supported lines into structured events.
3. Correlate warnings and errors using correlation IDs, with a bounded service/code/time fallback.
4. Apply deterministic diagnostic rules and preserve the exact supporting events.
5. Embed the incident query with FastEmbed and retrieve related chunks from PostgreSQL using pgvector cosine similarity.
6. Augment the probable-cause generator with retrieved passages and validated document citations.
7. Resolve literal error codes to their exact source line and show nearby code; label non-literal results as related matches.
8. Show confirmed findings separately from RAG suggestions.
9. Collect engineer feedback and export a JSON investigation report.

The repository includes synthetic sample logs only. Do not upload confidential organizational logs to the prototype.

## Run with Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Open <http://127.0.0.1:5173>. FastAPI documentation is available at <http://127.0.0.1:8000/docs>.

Upload `logs/application.log` or `logs/inventory.log` for the demonstration.

## Search incidents

Use the dashboard search box for semantic queries such as `inventory quantity mismatch` or `gateway timeout`. Severity and status filters can be combined with the query. The API form is:

```text
GET /api/incidents?q=inventory%20mismatch&severity=HIGH&status=OPEN
```

The dashboard search can query local investigations, live ServiceNow records through MCP, or both. Results are labeled by source, and a missing or expired ServiceNow session does not prevent local results from loading.

The dashboard also includes a SupportCopilot assistant. Requests such as `find open high severity inventory incidents` are converted into a visible `search_incidents_all` tool call. The assistant uses semantic search plus validated filters, queries ServiceNow through MCP, and returns clickable results. Its deterministic planner works without an LLM.

## Add application source context

Use **Add source-code context** before uploading the related log. The application accepts common text-based source and configuration files up to 100 MB, splits them into 60-line chunks, generates embeddings, and stores them in pgvector. Source files are never compiled or executed.

When a log error code appears literally in an indexed source file, the incident detail shows the exact source line and surrounding context. If the code is not present literally, the best semantic result is clearly labeled **Related code match** instead of being presented as exact.

Remove passwords, tokens, private keys, and confidential code before upload. Re-uploading the same filename replaces its indexed chunks. Existing incidents keep their original evidence and RAG references; upload a log again to generate a new investigation using newly indexed source context.

## Run locally

Start PostgreSQL:

```powershell
docker compose up -d postgres
```

Backend:

```powershell
cd fastapi-backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
$env:DATABASE_URL='postgresql://supportcopilot:supportcopilot@127.0.0.1:55432/supportcopilot'
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

## ServiceNow MCP server

An optional MCP service exposes constrained ServiceNow incident tools:

- `search_incidents`
- `get_incident`
- `create_incident`
- `update_incident`

Configure one authentication mode in `.env`. For an SSO browser session, copy the authenticated browser Cookie header and the `sn_synchronizerToken` cookie value:

```dotenv
SN_INSTANCE=https://your-instance.service-now.com
SN_AUTH_MODE=cookie
SN_COOKIE=JSESSIONID=...; glide_session_store=...; sn_synchronizerToken=...
SN_XSRF_TOKEN=the-sn_synchronizerToken-value
```

Bearer tokens are also supported with `SN_AUTH_MODE=bearer` and `SN_TOKEN`; basic authentication uses `SN_USERNAME` and `SN_PASSWORD`. Cookie-mode reads require `SN_COOKIE`. Cookie-mode writes additionally require `SN_XSRF_TOKEN` and send it as `X-UserToken`.

Start the connector only when needed:

```powershell
docker compose --profile servicenow up -d --build servicenow-mcp
```

Connect an MCP client to `http://127.0.0.1:8001/mcp`. Session cookies expire and must be refreshed in `.env`, followed by restarting the MCP container. Credentials are never returned by MCP tools or included in connector errors.

When the MCP container is running and authenticated, the dashboard and chatbot include its ServiceNow results automatically. If it is unavailable, they display a connection warning and continue returning local incidents.

For a local stdio MCP client, run `python -m app.server` from `servicenow-mcp` with `MCP_TRANSPORT=stdio` and the same `SN_*` environment variables.

## Verify

```powershell
cd fastapi-backend
python -m pytest

cd ..\frontend
npm test
npm run build
```

## Safety boundaries

- The prototype accepts bounded uploads and recognized formats only.
- It never runs commands or SQL supplied by a user or model.
- Deterministic findings and probable causes have different labels.
- Every finding retains evidence event identifiers and source line numbers.
- Retrieved passages retain similarity scores and identify which sources were used during generation.
- AI conclusions require engineer review.
- Autonomous remediation and production deployment are outside scope.
