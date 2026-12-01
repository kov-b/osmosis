# Osmosis System Architecture (`docs/architecture.md`)

> **Status:** Act I Structural Baseline (Expanded per phase in Act II)

## High-Level Data & Control Flow

```mermaid
flowchart TD
    Client["Next.js Client & PWA (apps/web)"] -->|Sync REST < 250ms| API["FastAPI Gateway (apps/ai-engine/api)"]
    Client <-->|SSE Live Stage Stream| API
    API -->|Enqueue Job| Queue["ARQ + Upstash Redis"]
    Queue --> Worker["3-Tier Multimodal Extractor (apps/ai-engine/ingestion)"]
    Worker -->|Untrusted XML Payload| Graph["6-Node LangGraph Compiler (apps/ai-engine/graph)"]
    Graph -->|All Model Calls| Adapter["Thin LLM Adapter (Gemini 4 Carbon / MOCK_AI)"]
    Graph <-->|pgvector + tsvector + RLS| PG["Neon PostgreSQL 16+"]
    Graph <-->|CONTRADICTS / ANCHORED_TO| Neo4j["Neo4j AuraDB"]
    Graph -->|Node 6 interrupt()| Client
```

## Trust Boundaries
1. **External Content Boundary:** URLs, social transcripts, OCR text, and search snippets are strictly untrusted and isolated inside `<untrusted_source>` tags.
2. **Model Adapter Boundary:** Only `apps/ai-engine/llm/adapter.py` communicates with external model providers (`MOCK_AI=true` by default in local CI).
3. **Human-in-the-Loop Commit Boundary:** Node 6 (`interrupt()`) blocks database mutation of active routines until authenticated user approval.
4. **Tenant Data Boundary:** PostgreSQL Row-Level Security (`user_id`) isolates all user records.
