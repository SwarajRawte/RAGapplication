from dataclasses import dataclass
import re


@dataclass(frozen=True)
class ChatPlan:
    intent: str
    query: str | None
    severity: str | None
    status: str | None


FILLER = re.compile(
    r"\b(show|find|search|list|give|me|all|the|please|incidents?|tickets?|cases?|with|that|are|is|severity|status)\b",
    re.IGNORECASE,
)


def plan_chat(message: str) -> ChatPlan:
    normalized = " ".join(message.strip().split())
    lower = normalized.lower()
    if re.search(r"\b(help|what can you do|examples?)\b", lower):
        return ChatPlan("HELP", None, None, None)

    severity = next((value for value in ("CRITICAL", "HIGH", "MEDIUM", "LOW")
                     if re.search(rf"\b{value.lower()}\b", lower)), None)
    status = next((value for value in ("OPEN", "INVESTIGATING", "RESOLVED")
                   if re.search(rf"\b{value.lower()}\b", lower)), None)

    query = re.sub(r"[-_/]+", " ", normalized)
    for value in filter(None, (severity, status)):
        query = re.sub(rf"\b{value}\b", " ", query, flags=re.IGNORECASE)
    query = FILLER.sub(" ", query)
    query = " ".join(query.split()).strip(" ?.,")
    if len(query) < 3:
        query = None
    return ChatPlan("SEARCH_INCIDENTS", query, severity, status)
