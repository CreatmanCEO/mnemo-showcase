# Architecture

## Context

MNEMO is a personal memory system that ingests events from multiple sources (GitHub, VPS snapshots, Claude chat exports, knowledge graphs), stores them in a structured event graph with semantic embeddings, and exposes them via REST API and MCP (Model Context Protocol) tools for AI agent consumption.

This document describes the system design using C4 diagrams, data flow sequences, and deployment topology.

## Components

### System Context (C4 Level 1)

```mermaid
graph TB
    Operator["Operator<br/>(Claude chats, CLI)"]
    MNEMO["MNEMO System"]
    PG["Postgres 16<br/>+ pgvector"]
    GH["GitHub<br/>(commits, PRs)"]
    CLAUDE["Claude exports<br/>(chats, code sessions, digests)"]
    VPS["VPS fleet"]
    GFY["graphify-out/"]

    Operator -->|"MCP stdio / curl"| MNEMO
    MNEMO -->|"SQL"| PG
    MNEMO -->|"gh CLI / API"| GH
    MNEMO -->|"file scan"| CLAUDE
    MNEMO -->|"SSH"| VPS
    MNEMO -->|"JSONL read"| GFY
```

### Container Diagram (C4 Level 2)

```mermaid
graph TB
    subgraph "Local (Windows)"
        MCP["MCP stdio server<br/>9 tools, FastMCP"]
        ORCH["refresh_mnemo.py<br/>orchestrator"]
        HARV["6 harvesters<br/>github / vps / archive / cc / cd-digests / graph"]
        STATE["~/.mnemo/state.json"]
        CACHE["cache/gh/ + models/"]
    end

    subgraph "Dedicated VPS (<MNEMO_HOST>)"
        API["FastAPI api<br/>:18080 (loopback)<br/>mem_limit 2.5GB"]
        DB[("Postgres 16<br/>+ pgvector")]
        CRON["cron.sh<br/>04:30 daily"]
    end

    Operator["Operator / Claude"]

    Operator -->|"stdio"| MCP
    MCP -->|"HTTPS + bearer"| API
    ORCH --> HARV
    HARV -->|"POST /events/bulk"| API
    ORCH -->|"POST /refresh-log"| API
    ORCH --> STATE
    HARV --> CACHE
    API --> DB
    CRON --> ORCH
```

### Component Map

| Layer | Path | Role |
|-------|------|------|
| API | `app/main.py`, `app/routers/` | FastAPI service (events, recall, threads, state, refresh_log, skills, eval) |
| Models | `app/models.py` | Event, EventThread, EventContent, EventEmbedding, Skill, EvalTrace, RefreshLog |
| Auth/Privacy | `app/auth.py`, `app/privacy.py` | Scope tokens + privacy enum gating |
| Salience | `app/salience.py` | Source-typed defaults |
| Embeddings | `app/embeddings/` | bge-m3 lazy loader, cosine + time-decay |
| Harvesters | `connectors/harvesters/` | 6 adapters implementing Harvester Protocol |
| Protocol | `connectors/protocol.py` | `Harvester`, `HarvestResult` |
| Orchestrator | `scripts/refresh_mnemo.py` | State-driven refresh runner |
| MCP | `mcp/` | Separate package, FastMCP stdio, 9 tools |
| Infra | `infra/` | Dockerfile, compose, deploy.sh, cron.sh, backup.sh |

## Data Flow

### Ingest

```mermaid
sequenceDiagram
    participant Cron as Cron (04:30 daily)
    participant Orch as refresh_mnemo.py
    participant H as Harvester (github)
    participant API as FastAPI /events/bulk
    participant DB as Postgres
    participant Emb as bge-m3 loader

    Cron->>Orch: trigger refresh
    Orch->>Orch: read state.json (last_refresh_per_source)
    Orch->>H: run(since=last_refresh)
    H->>H: gh CLI / cache → normalize → sha256 id
    H-->>Orch: HarvestResult (events JSONL)
    Orch->>API: POST /events/bulk (bearer: write)
    API->>API: dedup, salience defaults, privacy gate
    API->>DB: UPSERT events + event_content
    Orch->>API: POST /refresh-log (status, counts)
    Note over API,Emb: salience >= 0.3 events queued
    API->>Emb: embed (lazy load on first request)
    Emb->>DB: INSERT event_embeddings
```

### Recall

```mermaid
sequenceDiagram
    participant U as Operator
    participant MCP as MCP server
    participant API as GET /recall
    participant Emb as bge-m3
    participant DB as Postgres + pgvector

    U->>MCP: mnemo_recall(q="search query")
    MCP->>API: GET /recall?q=...&format=voice
    API->>Emb: encode(q) → 1024-d vector
    API->>DB: SELECT … ORDER BY embedding <=> :q LIMIT N
    DB-->>API: top-K candidates
    API->>API: time-decay re-rank (730-day half-life)
    API->>API: privacy filter by scope
    API-->>MCP: voice-formatted summary + citations
    MCP-->>U: rendered in chat
```

### Trust Boundaries

| Boundary | Mechanism |
|----------|-----------|
| **Network** | API bound `127.0.0.1:18080`, SSH tunnel only |
| **Auth** | 4 bearer tokens, scopes: `read.public`, `read.internal`, `read.private`, `write` |
| **Privacy** | `privacy` enum (`public` / `internal` / `private`) gated per scope |
| **Provenance** | Every event has `evidence_links[]`, `produced_by_agent`, `session_id`, sha256 id |
| **Secrets** | `.env` never committed; `deploy.sh` excludes from tar |
| **Ingest** | Soft-dedup via `possible_duplicate_of`; supersedes for obsolete; salience gate on embeddings |

## Deployment

```mermaid
graph LR
    subgraph "Local Windows"
        DEV["dev: uvicorn :18080"]
        MCPL["MCP stdio (Claude Desktop / Code)"]
        ORCHL["refresh_mnemo.py (Task Scheduler)"]
    end

    subgraph "Dedicated VPS"
        DOCK["docker compose:<br/>api + db"]
        CRONS["cron 04:30 → refresh_mnemo.py"]
    end

    DEVHOME["Operator workstation"]
    DEVHOME --> DEV
    DEVHOME --> MCPL
    DEVHOME --> ORCHL
    MCPL -->|"SSH tunnel<br/>8080→18080"| DOCK
    ORCHL -.->|"can target<br/>local or VPS"| DOCK
    CRONS --> DOCK
```

### Sprint Timeline

| Sprint | Date | Theme |
|--------|------|-------|
| 0 | 2026-05-14 | Schema v2 (salience, privacy, projects, supersedes, threads, content) |
| 1 | 2026-05-15 | Harvester Protocol + 6 adapters + cron |
| 1.5 | 2026-05-15 | Harvester operability + provenance fields |
| 2 | 2026-05-15 | MCP stdio server (5 tools) + voice format |
| 3 | 2026-05-15 | pgvector + bge-m3 + `/recall` with time-decay |
| 4 | 2026-05-16 | Skills + EvalTrace + auto-deactivate + 4 new MCP tools |
