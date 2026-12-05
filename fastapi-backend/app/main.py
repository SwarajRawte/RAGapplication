from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .config import settings, upload_limit_label
from .database import connection, initialize_database
from .agent_auth import AgentIdentity, require_agent_identity
from .schemas import AgentChatInput, AgentChatResponse, ChatInput, FeedbackInput, UploadResult
from .services.chat_agent import plan_chat
from .services.investigation import correlate_and_investigate
from .services.ai_analysis import refine_suggestion
from .services.log_parser import parse_log
from .services.retrieval import (
    embed_texts,
    index_source_code,
    initialize_incident_index,
    initialize_knowledge_index,
    search_knowledge,
    vector_literal,
)
from .services.servicenow_bridge import (
    ServiceNowBridgeError,
    get_servicenow_incident,
    search_servicenow_incidents,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    initialize_knowledge_index()
    initialize_incident_index()
    yield


app = FastAPI(title="SupportCopilot", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    with connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok", "backend": "FastAPI", "database": "PostgreSQL"}


@app.get("/api/rag/status")
def rag_status() -> dict:
    with connection() as conn:
        extension = conn.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()
        counts = conn.execute("SELECT count(*),count(DISTINCT document_id) FROM knowledge_chunks").fetchone()
    return {
        "status": "ready" if extension and counts[0] else "not_ready",
        "vector_store": "PostgreSQL pgvector",
        "pgvector_version": extension[0] if extension else None,
        "embedding_model": settings.embedding_model,
        "embedding_dimensions": 384,
        "indexed_chunks": counts[0],
        "indexed_documents": counts[1],
        "generator": "LOCAL_OLLAMA_RAG" if settings.ollama_url else "RETRIEVAL_AUGMENTED_TEMPLATE",
    }


SOURCE_EXTENSIONS = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".cs", ".go", ".sql",
    ".yaml", ".yml", ".json", ".xml", ".properties", ".conf", ".md",
}


@app.post("/api/source/upload", status_code=201)
async def upload_source(file: UploadFile = File(...)) -> dict:
    filename = Path(file.filename or "").name
    if Path(filename).suffix.lower() not in SOURCE_EXTENSIONS:
        raise HTTPException(400, "Unsupported source type. Upload a text-based source or configuration file.")
    content = await file.read(settings.max_source_bytes + 1)
    if not content:
        raise HTTPException(400, "The source file is empty.")
    if len(content) > settings.max_source_bytes:
        raise HTTPException(413, f"The source file exceeds the {upload_limit_label(settings.max_source_bytes)} limit.")
    if b"\x00" in content:
        raise HTTPException(400, "Binary files are not supported.")
    try:
        text = content.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as error:
        raise HTTPException(400, "The source file must use UTF-8 encoding.") from error
    with connection() as conn:
        try:
            document_id, chunk_count = index_source_code(conn, filename, text)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
    return {
        "document_id": document_id,
        "filename": filename,
        "chunk_count": chunk_count,
        "warning": "The file was indexed as read-only RAG context and was not executed. Remove secrets before upload.",
    }


@app.post("/api/logs/upload", response_model=UploadResult, status_code=201)
async def upload_log(file: UploadFile = File(...)) -> UploadResult:
    filename = Path(file.filename or "").name
    if Path(filename).suffix.lower() not in {".log", ".txt", ".jsonl"}:
        raise HTTPException(400, "Use a .log, .txt, or .jsonl file.")
    content = await file.read(settings.max_upload_bytes + 1)
    if not content:
        raise HTTPException(400, "The uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(413, f"The uploaded file exceeds the {upload_limit_label(settings.max_upload_bytes)} limit.")
    try:
        events, rejected = parse_log(content)
    except UnicodeDecodeError as error:
        raise HTTPException(400, "The file must use UTF-8 encoding.") from error
    if not events:
        raise HTTPException(422, "No supported log events were found.")

    candidates = correlate_and_investigate(events)
    upload_id = uuid4()
    event_ids = {event: uuid4() for event in events}
    with connection() as conn:
        conn.execute(
            "INSERT INTO log_uploads(id,filename,sha256,event_count,incident_count) VALUES (%s,%s,%s,%s,%s)",
            (upload_id, filename, sha256(content).hexdigest(), len(events), len(candidates)),
        )
        for event in events:
            conn.execute(
                """INSERT INTO log_events(id,upload_id,line_number,occurred_at,severity,service,error_code,
                   entity_id,correlation_id,message,raw_text) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (event_ids[event], upload_id, event.line_number, event.occurred_at, event.severity,
                 event.service, event.code, event.entity_id, event.correlation_id, event.message, event.raw_text),
            )
        for candidate in candidates:
            incident_id = uuid4()
            references = search_knowledge(
                conn,
                " ".join(event.code + " " + event.message for event in candidate.events),
                exact_terms=sorted({event.code for event in candidate.events}),
            )
            probable_cause, recommended_action, analysis_source, cited_documents = refine_suggestion(
                candidate.title,
                [event.message for event in candidate.events],
                candidate.probable_cause,
                candidate.recommended_action,
                references,
            )
            search_text = ". ".join([
                candidate.title,
                " ".join(event.code + " " + event.message for event in candidate.events),
                probable_cause,
            ])
            search_embedding = vector_literal(embed_texts([search_text], "passage")[0])
            conn.execute(
                """INSERT INTO incidents(id,upload_id,title,severity,first_seen,last_seen,correlation_key,summary,
                   probable_cause,recommended_action,confidence,analysis_source,search_text,embedding_model,search_embedding)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector)""",
                (incident_id, upload_id, candidate.title, candidate.severity, candidate.first_seen,
                 candidate.last_seen, candidate.key, f"{len(candidate.events)} related event(s) were found.",
                 probable_cause, recommended_action, candidate.confidence, analysis_source,
                 search_text, settings.embedding_model, search_embedding),
            )
            for event in candidate.events:
                conn.execute("INSERT INTO incident_events VALUES (%s,%s)", (incident_id, event_ids[event]))
            evidence = [str(event_ids[event]) for event in candidate.events]
            for finding in candidate.findings:
                conn.execute(
                    "INSERT INTO findings VALUES (%s,%s,%s,%s,%s,%s)",
                    (uuid4(), incident_id, finding.finding_type, finding.statement, finding.confirmed, Jsonb(evidence)),
                )
            for reference in references:
                conn.execute("""INSERT INTO knowledge_references
                             (id,incident_id,document_id,title,excerpt,relevance,used_in_generation,source_type,
                              source_path,line_start,line_end,matched_line_number,matched_excerpt,match_type)
                             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                             (uuid4(), incident_id, reference.document_id, reference.title,
                              reference.excerpt, reference.relevance,
                              reference.document_id in cited_documents, reference.source_type, reference.source_path,
                              reference.line_start, reference.line_end, reference.matched_line_number,
                              reference.matched_excerpt, reference.match_type))
    return UploadResult(upload_id=upload_id, filename=filename, event_count=len(events),
                        incident_count=len(candidates), rejected_line_count=rejected)


@app.get("/api/dashboard")
def dashboard() -> dict:
    with connection() as conn:
        conn.row_factory = dict_row
        counts = conn.execute("""SELECT count(*) AS total,
            count(*) FILTER (WHERE status='OPEN') AS open,
            count(*) FILTER (WHERE severity='CRITICAL') AS critical FROM incidents""").fetchone()
        uploads = conn.execute("SELECT count(*) AS uploads, coalesce(sum(event_count),0) AS events FROM log_uploads").fetchone()
    return {**counts, **uploads}


@app.get("/api/incidents")
def incidents(
    q: str | None = Query(default=None, max_length=300),
    severity: str | None = Query(default=None, pattern="^(CRITICAL|HIGH|MEDIUM|LOW)$"),
    status: str | None = Query(default=None, pattern="^(OPEN|INVESTIGATING|RESOLVED)$"),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[dict]:
    query = " ".join((q or "").split())
    conditions: list[str] = []
    filter_values: list[object] = []
    if severity:
        conditions.append("i.severity=%s")
        filter_values.append(severity)
    if status:
        conditions.append("i.status=%s")
        filter_values.append(status)
    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    with connection() as conn:
        conn.row_factory = dict_row
        if query:
            vector = vector_literal(embed_texts([query], "query")[0])
            sql = f"""SELECT i.id,i.title,i.severity,i.status,i.first_seen,i.last_seen,i.confidence,
                count(ie.event_id) AS event_count,
                greatest(0,1-(i.search_embedding <=> %s::vector)) AS similarity
                FROM incidents i LEFT JOIN incident_events ie ON ie.incident_id=i.id
                {where + (' AND ' if where else 'WHERE ') + 'i.search_embedding IS NOT NULL'}
                GROUP BY i.id ORDER BY i.search_embedding <=> %s::vector LIMIT %s"""
            return conn.execute(sql, [vector, *filter_values, vector, limit]).fetchall()
        sql = f"""SELECT i.id,i.title,i.severity,i.status,i.first_seen,i.last_seen,i.confidence,
            count(ie.event_id) AS event_count,NULL::double precision AS similarity
            FROM incidents i LEFT JOIN incident_events ie ON ie.incident_id=i.id
            {where} GROUP BY i.id ORDER BY i.first_seen DESC LIMIT %s"""
        return conn.execute(sql, [*filter_values, limit]).fetchall()


@app.get("/api/incidents/search/all")
async def unified_incident_search(
    q: str | None = Query(default=None, max_length=300),
    severity: str | None = Query(default=None, pattern="^(CRITICAL|HIGH|MEDIUM|LOW)$"),
    status: str | None = Query(default=None, pattern="^(OPEN|INVESTIGATING|RESOLVED)$"),
    scope: str = Query(default="ALL", pattern="^(ALL|LOCAL|SERVICENOW)$"),
    limit: int = Query(default=50, ge=1, le=100),
) -> dict:
    local_matches = incidents(q=q, severity=severity, status=status, limit=limit) if scope in {"ALL", "LOCAL"} else []
    normalized_local = [{**dict(item), "source": "LOCAL", "external_id": None, "number": None} for item in local_matches]
    service_now_matches: list[dict] = []
    service_now_status = "not_requested"
    warning = None
    if scope in {"ALL", "SERVICENOW"}:
        try:
            service_now_matches = await search_servicenow_incidents(q, severity, status, limit)
            service_now_status = "available"
        except ServiceNowBridgeError as exc:
            service_now_status = "unavailable"
            warning = str(exc)
    return {
        "incidents": [*normalized_local, *service_now_matches][:limit],
        "sources": {"local": "available", "servicenow": service_now_status},
        "warning": warning,
    }


@app.get("/api/servicenow/incidents/{identifier}")
async def servicenow_incident_detail(identifier: str) -> dict:
    if len(identifier) > 40:
        raise HTTPException(400, "Invalid ServiceNow incident identifier.")
    try:
        incident = await get_servicenow_incident(identifier)
    except ServiceNowBridgeError as exc:
        raise HTTPException(503, str(exc)) from exc
    if not incident:
        raise HTTPException(404, "ServiceNow incident not found.")
    return incident


@app.post("/api/chat")
async def chat(value: ChatInput) -> dict:
    plan = plan_chat(value.message)
    suggestions = [
        "Find high-severity inventory incidents",
        "Show open gateway timeout incidents",
        "Search for duplicate record failures",
    ]
    if plan.intent == "HELP":
        return {
            "reply": "I can search incidents by meaning, severity, and status. Try one of the example questions.",
            "intent": plan.intent,
            "tool_call": None,
            "incidents": [],
            "suggestions": suggestions,
        }
    unified = await unified_incident_search(
        q=plan.query, severity=plan.severity, status=plan.status, scope="ALL", limit=5
    )
    matches = unified["incidents"]
    description = plan.query or "the selected filters"
    reply = (f"I found {len(matches)} incident(s) matching {description}."
             if matches else f"I could not find an incident matching {description}.")
    if unified["sources"]["servicenow"] == "unavailable":
        reply += " Local results are shown; ServiceNow is currently unavailable."
    return {
        "reply": reply,
        "intent": plan.intent,
        "tool_call": {
            "name": "search_incidents_all",
            "arguments": {"q": plan.query, "severity": plan.severity, "status": plan.status, "scope": "ALL", "limit": 5},
        },
        "incidents": matches,
        "suggestions": suggestions,
    }


@app.post("/api/agent/chat", response_model=AgentChatResponse, tags=["Microsoft Copilot Agent"])
async def agent_chat(
    value: AgentChatInput,
    identity: AgentIdentity = Depends(require_agent_identity),
) -> AgentChatResponse:
    result = await chat(ChatInput(message=value.message))
    source_status = {"local": "available", "servicenow": "not_requested"}
    if result["tool_call"] is not None:
        source_status["servicenow"] = (
            "unavailable" if "ServiceNow is currently unavailable" in result["reply"] else "available"
        )
    return AgentChatResponse(
        answer=result["reply"],
        conversation_id=value.conversation_id,
        incidents=result["incidents"],
        source_status=source_status,
    )


@app.get("/api/incidents/{incident_id}")
def incident_detail(incident_id: UUID) -> dict:
    with connection() as conn:
        conn.row_factory = dict_row
        incident = conn.execute("""SELECT i.*,
            (SELECT count(*) FROM incident_events ie WHERE ie.incident_id=i.id) AS event_count
            FROM incidents i WHERE i.id=%s""", (incident_id,)).fetchone()
        if not incident:
            raise HTTPException(404, "Incident not found.")
        events = conn.execute("""SELECT e.* FROM log_events e JOIN incident_events ie ON ie.event_id=e.id
            WHERE ie.incident_id=%s ORDER BY e.occurred_at,e.line_number""", (incident_id,)).fetchall()
        findings = conn.execute("SELECT * FROM findings WHERE incident_id=%s ORDER BY finding_type", (incident_id,)).fetchall()
        references = conn.execute("""SELECT document_id,title,excerpt,relevance,used_in_generation,source_type,source_path,
            line_start,line_end,matched_line_number,matched_excerpt,match_type
            FROM knowledge_references WHERE incident_id=%s ORDER BY relevance DESC""", (incident_id,)).fetchall()
    return {**incident, "events": events, "findings": findings, "references": references,
            "uncertainty_notice": "Probable causes are suggestions. Confirm them against the cited events."}


@app.post("/api/incidents/{incident_id}/feedback", status_code=201)
def save_feedback(incident_id: UUID, value: FeedbackInput) -> dict[str, str]:
    with connection() as conn:
        exists = conn.execute("SELECT 1 FROM incidents WHERE id=%s", (incident_id,)).fetchone()
        if not exists:
            raise HTTPException(404, "Incident not found.")
        feedback_id = uuid4()
        conn.execute("INSERT INTO investigation_feedback(id,incident_id,helpful,rating,comment) VALUES (%s,%s,%s,%s,%s)",
                     (feedback_id, incident_id, value.helpful, value.rating, value.comment))
    return {"feedback_id": str(feedback_id)}


@app.get("/api/incidents/{incident_id}/report")
def export_report(incident_id: UUID) -> dict:
    return incident_detail(incident_id)
