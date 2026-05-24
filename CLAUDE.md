# MNEMO — Personal Memory System

> This file is a CLAUDE.md — the context handoff document that AI agents (Claude Code, Claude Desktop) read when entering the project. It demonstrates agent-native development: structured project knowledge designed for LLM consumption.

## Project Overview
Personal event graph backing Claude chats. 14,582 events from 6 sources, semantic recall in <500ms, MCP-native integration. FastAPI on a dedicated VPS, Postgres 16 + pgvector, bge-m3 embeddings.

## Architecture
- **Backend**: Python 3.12 + FastAPI + SQLAlchemy 2.x + Pydantic v2 + Postgres 16 + pgvector
- **Embeddings**: bge-m3 multilingual, 1024-d, lazy-loaded
- **MCP**: separate Python package (`mcp/`), FastMCP stdio server, 9 tools
- **Harvesters**: 6 adapters implementing Harvester Protocol; orchestrated by `scripts/refresh_mnemo.py`
- **Deployment**: Docker compose on dedicated VPS, `mem_limit: 2.5GB` on api container

## Key Patterns
1. **Event sourcing + sha256 ids** — every event is content-addressed; ingestion is idempotent.
2. **Salience vs confidence** — `salience` is importance (default filter >=0.5); `confidence` is trust in extraction.
3. **Privacy enum gating** — `public` / `internal` / `private` events served by scope-based bearer tokens (4 scopes).
4. **Soft-dedup** — `possible_duplicate_of` links near-duplicates without destroying provenance.
5. **Supersedes / superseded_by** — obsolete decisions marked, not deleted; filtered by default.
6. **Idempotent refresh** — orchestrator state in `~/.mnemo/state.json`, per-source `last_refresh`; `--force` overrides.
7. **Soft-deactivate skills** — skills with `pass_rate < 0.7` auto-deactivate and drop from default ordering.

## Commands
- **Dev**: `uvicorn app.main:app --reload --port 18080`
- **Tests**: `pytest tests/ -x` (122 main) + `pytest mcp/tests -x` (13 mcp) — 135 total
- **Deploy**: `bash infra/deploy.sh` (excludes `.env` from tar by design)
- **Manual refresh**: `python scripts/refresh_mnemo.py [--only github,vps_snapshot] [--force] [--dry-run]`
- **MCP install**: `pip install -e ./mcp` then register in `claude_desktop_config.json`
- **Tunnel**: `ssh -L 8080:127.0.0.1:18080 -i ~/.ssh/<your-key> root@<MNEMO_HOST>`

## API Surface

| Endpoint | Scope | Purpose |
|---|---|---|
| `GET /health` | — | Healthcheck |
| `POST /events`, `POST /events/bulk` | write | Ingest |
| `GET /events?...` | read.public | Filter (`type`, `project`, `from`, `to`, `include_low`, `salience_min`, `include_superseded`) |
| `GET /events/{id}/content` | read.public | Full transcript / body for chat events (404 unified leak vector) |
| `GET /search?q=` | read.public | Postgres FTS (summary + content) |
| `GET /recall?q=` | read.public | Semantic via pgvector + time-decay |
| `GET /timeline/{project}` | read.public | Narrative (excludes notes by default) |
| `GET /threads`, `POST /threads`, `GET /threads/{id}` | r/w | Narrative arcs |
| `POST /skills`, `GET /skills`, `POST /skills/{id}/deactivate` | r/w | Skill artifacts |
| `POST /eval`, `GET /eval`, `GET /eval/{id}` | r/w | Eval traces |
| `GET /state`, `POST /refresh-log` | r.public / write | State + orchestrator self-report |
| `GET /graph/dump` | read.public | JSONL re-import |

## MCP Integration
```bash
pip install -e ./mcp
# Register stdio server in claude_desktop_config.json (see mcp/README.md)
```

Tools: `mnemo_recall`, `mnemo_timeline`, `mnemo_decisions`, `mnemo_threads`, `mnemo_refresh`, `mnemo_record_skill`, `mnemo_get_skill`, `mnemo_eval_record`, `mnemo_eval_get`.

## Where Things Live
- Local dev: project root
- Production: dedicated VPS (`<MNEMO_HOST>:/opt/mnemo/`)
- API: bound `127.0.0.1:18080` (tunnel-only access)
- Postgres: container `db`, mounted volume, pgvector extension
- Daily cron: 04:30 — github + vps harvesters
- Model cache: `models/` (gitignored), bge-m3 mount
- GH cache: `cache/gh/` (gitignored)
