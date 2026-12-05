from dataclasses import dataclass
import os


def upload_limit_label(byte_count: int) -> str:
    return f"{byte_count / (1024 * 1024):g} MB"


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql://supportcopilot:supportcopilot@127.0.0.1:55432/supportcopilot",
    )
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", str(100 * 1024 * 1024)))
    max_source_bytes: int = int(os.getenv("MAX_SOURCE_BYTES", str(100 * 1024 * 1024)))
    ollama_url: str | None = os.getenv("OLLAMA_URL")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    servicenow_mcp_url: str = os.getenv("SERVICENOW_MCP_URL", "http://servicenow-mcp:8001/mcp")
    entra_tenant_id: str | None = os.getenv("ENTRA_TENANT_ID")
    entra_api_client_id: str | None = os.getenv("ENTRA_API_CLIENT_ID")
    entra_audience: str | None = os.getenv("ENTRA_AUDIENCE")
    entra_required_scope: str = os.getenv("ENTRA_REQUIRED_SCOPE", "access_as_user")


settings = Settings()
