from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re

from ..config import settings


KNOWLEDGE_ROOT = Path(__file__).resolve().parents[2] / "knowledge"
TOKEN = re.compile(r"[a-z0-9]{3,}")
_embedding_model = None


@dataclass(frozen=True)
class KnowledgeChunk:
    chunk_id: str
    document_id: str
    title: str
    content: str
    content_hash: str
    source_type: str = "GUIDE"
    source_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None


@dataclass(frozen=True)
class KnowledgeMatch:
    document_id: str
    title: str
    excerpt: str
    relevance: float
    source_type: str = "GUIDE"
    source_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    matched_line_number: int | None = None
    matched_excerpt: str | None = None
    match_type: str | None = None


def _model():
    global _embedding_model
    if _embedding_model is None:
        from fastembed import TextEmbedding
        _embedding_model = TextEmbedding(model_name=settings.embedding_model)
    return _embedding_model


def embed_texts(texts: list[str], kind: str) -> list[list[float]]:
    prefix = "query: " if kind == "query" else "passage: "
    return [vector.tolist() for vector in _model().embed([prefix + text for text in texts])]


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.8f}" for value in vector) + "]"


def knowledge_chunks() -> list[KnowledgeChunk]:
    chunks: list[KnowledgeChunk] = []
    for path in sorted(KNOWLEDGE_ROOT.glob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        title = next((line.lstrip("# ").strip() for line in lines if line.strip()), path.stem)
        paragraphs = [part.strip() for part in "\n".join(lines[1:]).split("\n\n") if part.strip()]
        for index, paragraph in enumerate(paragraphs or [title], start=1):
            content = f"{title}. {paragraph}"
            chunks.append(KnowledgeChunk(
                f"{path.stem}:{index}", path.stem, title, content,
                sha256(content.encode("utf-8")).hexdigest(), "GUIDE", str(path.name),
            ))
    return chunks


def source_code_chunks(filename: str, text: str, document_id: str) -> list[KnowledgeChunk]:
    lines = text.splitlines()
    chunks: list[KnowledgeChunk] = []
    for index, start in enumerate(range(0, len(lines), 60), start=1):
        selected = lines[start:start + 60]
        content = f"Source file {filename}, lines {start + 1}-{start + len(selected)}:\n" + "\n".join(selected)
        chunks.append(KnowledgeChunk(
            f"{document_id}:{index}", document_id, filename, content,
            sha256(content.encode("utf-8")).hexdigest(), "SOURCE_CODE", filename,
            start + 1, start + len(selected),
        ))
    return chunks


def _upsert_chunks(conn, chunks: list[KnowledgeChunk]) -> None:
    existing = {row[0]: (row[1], row[2], row[3], row[4]) for row in conn.execute(
        "SELECT chunk_id,content_hash,embedding_model,line_start,line_end FROM knowledge_chunks"
    ).fetchall()}
    changed = [chunk for chunk in chunks if existing.get(chunk.chunk_id) != (
        chunk.content_hash, settings.embedding_model, chunk.line_start, chunk.line_end
    )]
    vectors = embed_texts([chunk.content for chunk in changed], "passage") if changed else []
    for chunk, vector in zip(changed, vectors, strict=True):
        conn.execute("""INSERT INTO knowledge_chunks
            (chunk_id,document_id,title,content,content_hash,embedding_model,embedding,source_type,source_path,line_start,line_end)
            VALUES (%s,%s,%s,%s,%s,%s,%s::vector,%s,%s,%s,%s)
            ON CONFLICT (chunk_id) DO UPDATE SET document_id=excluded.document_id,
            title=excluded.title,content=excluded.content,content_hash=excluded.content_hash,
            embedding_model=excluded.embedding_model,embedding=excluded.embedding,
            source_type=excluded.source_type,source_path=excluded.source_path,
            line_start=excluded.line_start,line_end=excluded.line_end,indexed_at=now()""",
            (chunk.chunk_id, chunk.document_id, chunk.title, chunk.content, chunk.content_hash,
             settings.embedding_model, vector_literal(vector), chunk.source_type, chunk.source_path,
             chunk.line_start, chunk.line_end))


def initialize_knowledge_index() -> None:
    from ..database import connection

    chunks = knowledge_chunks()
    with connection() as conn:
        _upsert_chunks(conn, chunks)
        active_ids = [chunk.chunk_id for chunk in chunks]
        if active_ids:
            conn.execute("DELETE FROM knowledge_chunks WHERE source_type='GUIDE' AND NOT (chunk_id = ANY(%s))", (active_ids,))


def initialize_incident_index() -> None:
    from ..database import connection

    with connection() as conn:
        rows = conn.execute("""SELECT id,title,summary,probable_cause FROM incidents
            WHERE search_embedding IS NULL OR embedding_model IS DISTINCT FROM %s""",
            (settings.embedding_model,)).fetchall()
        texts = [". ".join(str(value or "") for value in row[1:]) for row in rows]
        vectors = embed_texts(texts, "passage") if texts else []
        for row, text, vector in zip(rows, texts, vectors, strict=True):
            conn.execute("UPDATE incidents SET search_text=%s,embedding_model=%s,search_embedding=%s::vector WHERE id=%s",
                         (text, settings.embedding_model, vector_literal(vector), row[0]))


def index_source_code(conn, filename: str, text: str) -> tuple[str, int]:
    document_id = "source-" + sha256(filename.lower().encode("utf-8")).hexdigest()[:16]
    chunks = source_code_chunks(filename, text, document_id)
    if not chunks:
        raise ValueError("The source file has no indexable lines.")
    conn.execute("DELETE FROM knowledge_chunks WHERE document_id=%s", (document_id,))
    _upsert_chunks(conn, chunks)
    digest = sha256(text.encode("utf-8")).hexdigest()
    conn.execute("""INSERT INTO source_documents(document_id,filename,content_hash,chunk_count)
        VALUES (%s,%s,%s,%s) ON CONFLICT (document_id) DO UPDATE SET filename=excluded.filename,
        content_hash=excluded.content_hash,chunk_count=excluded.chunk_count,uploaded_at=now()""",
        (document_id, filename, digest, len(chunks)))
    return document_id, len(chunks)


def _source_line_match(content: str, line_start: int | None, query: str,
                       exact_terms: list[str]) -> tuple[int | None, str | None, str | None]:
    lines = content.splitlines()
    code_lines = lines[1:] if lines and lines[0].startswith("Source file ") else lines
    if not code_lines:
        return None, None, None
    start = line_start or 1
    exact = [term.strip().casefold() for term in exact_terms if term.strip()]
    match_index = next((index for index, line in enumerate(code_lines)
                        if any(term in line.casefold() for term in exact)), None)
    match_type = "EXACT_ERROR_CODE" if match_index is not None else None
    if match_index is None:
        query_tokens = set(TOKEN.findall(query.casefold()))
        scores = [len(set(TOKEN.findall(line.casefold())) & query_tokens) for line in code_lines]
        best = max(scores, default=0)
        if best:
            match_index = scores.index(best)
            match_type = "RELATED"
    if match_index is None:
        return None, None, None
    first = max(0, match_index - 2)
    last = min(len(code_lines), match_index + 3)
    excerpt = "\n".join(f"{start + index:>4} | {code_lines[index]}" for index in range(first, last))
    return start + match_index, excerpt, match_type


def search_knowledge(conn, query: str, limit: int = 4,
                     exact_terms: list[str] | None = None) -> list[KnowledgeMatch]:
    from psycopg.rows import dict_row

    vector = vector_literal(embed_texts([query], "query")[0])
    with conn.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute("""WITH ranked AS (
            SELECT document_id,title,content,source_type,source_path,line_start,line_end,
                greatest(0, 1 - (embedding <=> %s::vector)) AS relevance,
                row_number() OVER (PARTITION BY document_id ORDER BY embedding <=> %s::vector) AS document_rank
            FROM knowledge_chunks
        ) SELECT document_id,title,content,source_type,source_path,line_start,line_end,relevance FROM ranked
          WHERE document_rank=1 ORDER BY relevance DESC LIMIT %s""",
            (vector, vector, limit)).fetchall()
        exact_rows = []
        exact = [term.strip().casefold() for term in (exact_terms or []) if term.strip()]
        if exact:
            predicates = " OR ".join("strpos(lower(content), %s) > 0" for _ in exact)
            exact_rows = cursor.execute(f"""SELECT document_id,title,content,source_type,source_path,
                    line_start,line_end,greatest(0, 1 - (embedding <=> %s::vector)) AS relevance
                FROM knowledge_chunks WHERE source_type='SOURCE_CODE' AND ({predicates})
                ORDER BY embedding <=> %s::vector LIMIT %s""",
                (vector, *exact, vector, limit)).fetchall()
    if exact_rows:
        exact_documents = {row["document_id"] for row in exact_rows}
        rows = [*exact_rows, *(row for row in rows if row["document_id"] not in exact_documents)][:limit]
    matches: list[KnowledgeMatch] = []
    for row in rows:
        line_number = matched_excerpt = match_type = None
        if row["source_type"] == "SOURCE_CODE":
            line_number, matched_excerpt, match_type = _source_line_match(
                row["content"], row["line_start"], query, exact_terms or []
            )
        matches.append(KnowledgeMatch(
            row["document_id"], row["title"], row["content"][:1000],
            round(float(row["relevance"]), 4), row["source_type"], row["source_path"],
            row["line_start"], row["line_end"], line_number, matched_excerpt, match_type,
        ))
    return matches


def lexical_search_for_test(query: str, limit: int = 3) -> list[KnowledgeMatch]:
    """Dependency-free test helper; production requests always use vector retrieval."""
    query_tokens = set(TOKEN.findall(query.lower()))
    matches: list[KnowledgeMatch] = []
    for chunk in knowledge_chunks():
        tokens = set(TOKEN.findall(chunk.content.lower()))
        score = len(tokens & query_tokens) / max(1, len(query_tokens))
        if score:
            matches.append(KnowledgeMatch(chunk.document_id, chunk.title, chunk.content[:500], score,
                                          chunk.source_type, chunk.source_path))
    return sorted(matches, key=lambda item: (-item.relevance, item.document_id))[:limit]
