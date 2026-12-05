from contextlib import contextmanager

import psycopg

from .config import settings


SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS log_uploads (
    id uuid PRIMARY KEY,
    filename varchar(255) NOT NULL,
    sha256 char(64) NOT NULL,
    uploaded_at timestamptz NOT NULL DEFAULT now(),
    event_count integer NOT NULL,
    incident_count integer NOT NULL
);

CREATE TABLE IF NOT EXISTS log_events (
    id uuid PRIMARY KEY,
    upload_id uuid NOT NULL REFERENCES log_uploads(id) ON DELETE CASCADE,
    line_number integer NOT NULL,
    occurred_at timestamptz NOT NULL,
    severity varchar(10) NOT NULL,
    service varchar(100) NOT NULL,
    error_code varchar(100) NOT NULL,
    entity_id varchar(120),
    correlation_id varchar(120),
    message text NOT NULL,
    raw_text text NOT NULL
);

CREATE TABLE IF NOT EXISTS incidents (
    id uuid PRIMARY KEY,
    upload_id uuid NOT NULL REFERENCES log_uploads(id) ON DELETE CASCADE,
    title varchar(240) NOT NULL,
    severity varchar(10) NOT NULL,
    status varchar(20) NOT NULL DEFAULT 'OPEN',
    first_seen timestamptz NOT NULL,
    last_seen timestamptz NOT NULL,
    correlation_key varchar(255) NOT NULL,
    summary text NOT NULL,
    probable_cause text,
    recommended_action text,
    confidence varchar(12) NOT NULL,
    analysis_source varchar(30) NOT NULL,
    search_text text,
    embedding_model varchar(120),
    search_embedding vector(384)
);

ALTER TABLE incidents ADD COLUMN IF NOT EXISTS search_text text;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS embedding_model varchar(120);
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS search_embedding vector(384);

CREATE TABLE IF NOT EXISTS incident_events (
    incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    event_id uuid NOT NULL REFERENCES log_events(id) ON DELETE CASCADE,
    PRIMARY KEY (incident_id, event_id)
);

CREATE TABLE IF NOT EXISTS findings (
    id uuid PRIMARY KEY,
    incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    finding_type varchar(40) NOT NULL,
    statement text NOT NULL,
    confirmed boolean NOT NULL,
    evidence_event_ids jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_references (
    id uuid PRIMARY KEY,
    incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    document_id varchar(80) NOT NULL,
    title varchar(240) NOT NULL,
    excerpt text NOT NULL,
    relevance numeric(5,4) NOT NULL,
    used_in_generation boolean NOT NULL DEFAULT false,
    source_type varchar(20) NOT NULL DEFAULT 'GUIDE',
    source_path varchar(255),
    line_start integer,
    line_end integer,
    matched_line_number integer,
    matched_excerpt text,
    match_type varchar(30)
);

ALTER TABLE knowledge_references ADD COLUMN IF NOT EXISTS used_in_generation boolean NOT NULL DEFAULT false;
ALTER TABLE knowledge_references ADD COLUMN IF NOT EXISTS source_type varchar(20) NOT NULL DEFAULT 'GUIDE';
ALTER TABLE knowledge_references ADD COLUMN IF NOT EXISTS source_path varchar(255);
ALTER TABLE knowledge_references ADD COLUMN IF NOT EXISTS line_start integer;
ALTER TABLE knowledge_references ADD COLUMN IF NOT EXISTS line_end integer;
ALTER TABLE knowledge_references ADD COLUMN IF NOT EXISTS matched_line_number integer;
ALTER TABLE knowledge_references ADD COLUMN IF NOT EXISTS matched_excerpt text;
ALTER TABLE knowledge_references ADD COLUMN IF NOT EXISTS match_type varchar(30);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    chunk_id varchar(160) PRIMARY KEY,
    document_id varchar(80) NOT NULL,
    title varchar(240) NOT NULL,
    content text NOT NULL,
    content_hash char(64) NOT NULL,
    embedding_model varchar(120) NOT NULL,
    embedding vector(384) NOT NULL,
    source_type varchar(20) NOT NULL DEFAULT 'GUIDE',
    source_path varchar(255),
    line_start integer,
    line_end integer,
    indexed_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS source_type varchar(20) NOT NULL DEFAULT 'GUIDE';
ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS source_path varchar(255);
ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS line_start integer;
ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS line_end integer;

UPDATE knowledge_chunks
SET line_start = ((regexp_match(content, 'lines ([0-9]+)-([0-9]+)'))[1])::integer,
    line_end = ((regexp_match(content, 'lines ([0-9]+)-([0-9]+)'))[2])::integer
WHERE source_type='SOURCE_CODE'
  AND (line_start IS NULL OR line_end IS NULL)
  AND content ~ 'lines [0-9]+-[0-9]+';

CREATE TABLE IF NOT EXISTS source_documents (
    document_id varchar(80) PRIMARY KEY,
    filename varchar(255) NOT NULL,
    content_hash char(64) NOT NULL,
    chunk_count integer NOT NULL,
    uploaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS investigation_feedback (
    id uuid PRIMARY KEY,
    incident_id uuid NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    helpful boolean NOT NULL,
    rating smallint NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment varchar(1000),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_events_upload ON log_events(upload_id);
CREATE INDEX IF NOT EXISTS idx_incidents_time ON incidents(first_seen DESC);
CREATE INDEX IF NOT EXISTS idx_knowledge_embedding ON knowledge_chunks
    USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_incident_search_embedding ON incidents
    USING hnsw (search_embedding vector_cosine_ops);
"""


@contextmanager
def connection():
    with psycopg.connect(settings.database_url) as conn:
        yield conn


def initialize_database() -> None:
    with connection() as conn:
        conn.execute(SCHEMA_SQL)
