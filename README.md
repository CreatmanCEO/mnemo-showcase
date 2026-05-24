# MNEMO — Personal Event Graph with Semantic Recall

> Your AI agent forgets everything between sessions. MNEMO gives it memory.

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Tests: 135 passing](https://img.shields.io/badge/tests-135%20passing-brightgreen)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)

## The Problem

AI agents like Claude Code are powerful but amnesiac. Every session starts from zero — no memory of past decisions, no recall of debugging sessions, no awareness of what changed yesterday. The operator repeats context manually, wastes time, and loses nuance. Existing solutions (pinned notes, static context files) don't scale: they require manual curation, can't handle thousands of events, and offer no semantic search. I needed an agent memory system that ingests automatically, recalls semantically, and integrates natively with the tools I already use.

## What MNEMO Does

- **Ingests events from 6 sources**: GitHub commits and PRs, Claude chat exports, VPS snapshots, code session digests, knowledge graphs, and manual notes — each via a dedicated harvester adapter
- **Stores them in a content-addressed event graph** with SHA-256 ids, provenance tracking, soft-deduplication, and a supersedes/superseded_by chain for decision evolution
- **Provides semantic recall** via bge-m3 embeddings (1024-d, multilingual) + pgvector HNSW index + time-decay re-ranking — queries resolve in under 500ms
- **Exposes everything to Claude via MCP** (Model Context Protocol) — nine tools let the agent search, recall, write events, manage skills, and run evals without leaving the conversation. Memory becomes a native agent capability, not a bolted-on afterthought

## Architecture

```mermaid
C4Context
    title MNEMO System Context

    Person(operator, "Operator", "Developer using Claude Code")

    System(mnemo, "MNEMO API", "FastAPI + SQLAlchemy 2.x")
    SystemDb(pg, "Postgres 16 + pgvector", "Event store + HNSW index")
    System(mcp, "MCP Server", "FastMCP stdio, 9 tools")

    System_Ext(github, "GitHub API", "Commits, PRs, releases")
    System_Ext(claude, "Claude Exports", "Chat transcripts")
    System_Ext(vps, "VPS Servers", "Deploy logs, snapshots")

    Rel(operator, mcp, "Queries via Claude Code")
    Rel(mcp, mnemo, "HTTP over SSH tunnel")
    Rel(mnemo, pg, "SQLAlchemy ORM")
    Rel(github, mnemo, "Harvester adapters")
    Rel(claude, mnemo, "Harvester adapters")
    Rel(vps, mnemo, "Harvester adapters")
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full C4 decomposition and data flow.

## Key Numbers

| Metric | Value |
|--------|-------|
| Events ingested | 14,000+ |
| Test suite | 135 tests (122 core + 13 MCP) |
| Sprint velocity | 5 sprints in 12 days |
| Deployment | Single 4GB VPS, Docker Compose |
| Embedding model | bge-m3 (1024-d, multilingual) |
| Recall latency | < 500ms |
| Sources | 6 harvester adapters |
| API surface | 18 endpoints, 4 auth scopes |

## How It Works

A recall query flows through five stages: the free-text query is embedded via bge-m3 into a 1024-dimensional vector, then matched against the pgvector HNSW index using cosine similarity. Raw similarity scores are re-ranked with a time-decay function (`score * 0.5 ^ (age_days / 730)` — a 2-year half-life keeps recent events relevant without burying history). Results are filtered by privacy scope (public/internal/private, controlled by bearer token) and salience threshold (default >= 0.5, configurable). The final response is either a JSON event list or a single-sentence voice summary for spoken interfaces. See [docs/recall-example.md](docs/recall-example.md) for a concrete walkthrough.

## Sample Code

**Event model** (content-addressed, with provenance tracking):

```python
class Event(Base):
    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # SHA-256 prefix
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    project: Mapped[str] = mapped_column(String(64), nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    salience: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    superseded_by: Mapped[str | None] = mapped_column(String(16), nullable=True)
```

**Salience scoring** (source-typed defaults, not one-size-fits-all):

```python
SALIENCE_BY_TYPE_AND_SOURCE: dict[tuple[str, str], float] = {
    ("release", "github"): 0.95,
    ("pr_merged", "github"): 0.85,
    ("decision", "chat"): 0.70,
    ("deploy", "ssh"): 0.60,
    ("commit", "github"): 0.55,
    ("note", "manual"): 0.80,
    ("note", "graph"): 0.10,
}
```

**MCP tool registration** (FastMCP decorator, typed parameters):

```python
@mcp.tool()
async def mnemo_recall(
    query: str,
    limit: int = 10,
    project: str | None = None,
    salience_min: float = 0.5,
    format: str = "text",
) -> list[dict] | dict:
    """Semantic recall from MNEMO. Returns top events ranked by
    cosine similarity x time-decay x salience."""
    # embed query -> pgvector HNSW search -> re-rank -> scope filter
    ...
```

Full files in [samples/](samples/).

## MCP Integration

MNEMO is designed as a peripheral for AI agents, not a standalone app. Nine MCP tools — `mnemo_recall`, `mnemo_timeline`, `mnemo_decisions`, `mnemo_threads`, `mnemo_refresh`, `mnemo_record_skill`, `mnemo_get_skill`, `mnemo_eval_record`, `mnemo_eval_get` — let Claude search past events, recall decisions with citations, write new observations, manage reusable skills, and track eval traces. The MCP server runs as a stdio process alongside Claude Code, communicating with the MNEMO API over an SSH tunnel. No cloud dependencies, no third-party memory services. See [docs/mcp-integration.md](docs/mcp-integration.md) for setup and tool documentation.

## Status

Active development. Sprint 5 (chat subtopic decomposition — breaking long chat transcripts into semantically coherent sub-events) is designed and planned. The system has been in daily production use since Sprint 1.

## Author

Built by [Nick](https://github.com/CreatmanCEO) — field geologist turned software engineer. Building AI-native developer tools.
