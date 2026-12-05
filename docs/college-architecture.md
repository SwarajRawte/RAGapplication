# College-aligned architecture

## Investigation flow

```text
Log upload
  -> format and size validation
  -> event normalization
  -> incident correlation
  -> deterministic rules
  -> FastEmbed query embedding
  -> pgvector semantic retrieval
  -> evidence-and-context-grounded generation
  -> engineer review, feedback, and report export
```

## Components

- React and TypeScript provide upload, incident review, evidence, feedback, and report export.
- FastAPI owns validation, parsing, correlation, diagnostic rules, and the investigation API.
- PostgreSQL with pgvector stores operational records, 384-dimensional knowledge embeddings, retrieved references, and feedback.
- RAG prompts contain incident evidence plus retrieved passages. Generated citations are restricted to the retrieved document IDs.
- Uploaded source files are validated as UTF-8 text, split into bounded line ranges, embedded, and indexed as read-only context. The application never executes uploaded code.
- Incident search embeds natural-language queries and ranks stored incident embeddings by pgvector cosine similarity before applying severity and status filters.
- The dashboard chat agent converts bounded conversational requests into a `search_incidents` tool call. It exposes the tool used and returns incident IDs rather than inventing results.
- Docker Compose packages the three required runtime components.

## Trust model

Confirmed findings come only from deterministic rules. Probable causes remain suggestions and cite the normalized events used during analysis. The application performs no automated remediation.

## Evaluation status

- Parser correctness and incident-correlation precision/recall are measured against a labeled synthetic corpus.
- Upload-to-result latency is recorded at approximately 10 KB, 100 KB, and 1 MB.
- Malformed files, unsupported encodings, oversized files, and malicious text are covered by automated checks.
- Desktop and mobile workflow tests pass in Playwright.
- The small human usefulness study and a controlled database-outage exercise remain pending.
