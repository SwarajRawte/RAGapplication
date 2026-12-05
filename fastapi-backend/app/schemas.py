from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class UploadResult(BaseModel):
    upload_id: UUID
    filename: str
    event_count: int
    incident_count: int
    rejected_line_count: int


class IncidentSummary(BaseModel):
    id: UUID
    title: str
    severity: str
    status: str
    first_seen: datetime
    last_seen: datetime
    event_count: int
    confidence: str


class FeedbackInput(BaseModel):
    helpful: bool
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


class ChatInput(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class AgentChatInput(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=200)


class AgentChatResponse(BaseModel):
    answer: str
    conversation_id: str | None = None
    incidents: list[dict]
    source_status: dict[str, str]
