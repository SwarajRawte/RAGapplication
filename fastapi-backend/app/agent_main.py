from fastapi import FastAPI

from .database import connection
from .main import agent_chat, lifespan
from .schemas import AgentChatResponse


app = FastAPI(
    title="SupportCopilot Agent API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.add_api_route(
    "/api/agent/chat",
    agent_chat,
    methods=["POST"],
    response_model=AgentChatResponse,
    tags=["Microsoft Copilot Agent"],
)


@app.get("/api/agent/health")
def agent_health() -> dict[str, str]:
    with connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok", "surface": "agent-only"}
