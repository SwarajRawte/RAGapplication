import json
from urllib.request import Request, urlopen

from ..config import settings
from .retrieval import KnowledgeMatch


def refine_suggestion(
    title: str,
    evidence: list[str],
    probable_cause: str,
    action: str,
    references: list[KnowledgeMatch],
) -> tuple[str, str, str, set[str]]:
    allowed_ids = {reference.document_id for reference in references}
    context = "\n".join(
        f"[{reference.document_id}] {reference.title}: {reference.excerpt}"
        for reference in references
    )
    if not settings.ollama_url:
        selected = references[:2]
        citations = {reference.document_id for reference in selected}
        grounded_action = action
        if selected:
            context_summary = " ".join(
                f"[{reference.document_id}] {reference.excerpt[:350]}" for reference in selected
            )
            grounded_action += f" Retrieved context: {context_summary}"
        return probable_cause, grounded_action, "RETRIEVAL_AUGMENTED_TEMPLATE", citations

    prompt = (
        "Return JSON with probable_cause, recommended_action, and cited_document_ids. "
        "Use only the incident evidence and retrieved context below. Use uncertain language. "
        "Never describe retrieved history as proof of the current cause. Cite only bracketed IDs.\n"
        f"Incident: {title}\nEvidence: {' | '.join(evidence[:12])}\n"
        f"Rule candidate: {probable_cause}\nRule action: {action}\nRetrieved context:\n{context}"
    )
    body = json.dumps({"model": settings.ollama_model, "prompt": prompt, "stream": False, "format": "json"}).encode()
    try:
        request = Request(settings.ollama_url.rstrip("/") + "/api/generate", data=body,
                          headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request, timeout=12) as response:
            envelope = json.loads(response.read(1_000_000))
        value = json.loads(envelope["response"])
        citations = {str(item) for item in value.get("cited_document_ids", [])} & allowed_ids
        cause = str(value.get("probable_cause") or probable_cause)[:2000]
        recommendation = str(value.get("recommended_action") or action)[:2000]
        return cause, recommendation, "LOCAL_OLLAMA_RAG", citations
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        citations = {references[0].document_id} if references else set()
        return probable_cause, action, "RAG_FALLBACK_AFTER_MODEL_ERROR", citations
