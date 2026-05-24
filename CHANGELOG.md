# Changelog

This CHANGELOG covers the public milestones of the MNEMO project.

All notable changes to this project will be documented in this file.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

> **Sprint velocity:** 5 sprints shipped in 12 days (2026-05-14 to 2026-05-22), from schema design to production semantic recall with MCP integration.

## [0.5.3] - 2026-05-22

MCP transport — remote HTTP+SSE.

### Added
- `mcp/src/mnemo_mcp/server.py` — `MNEMO_MCP_TRANSPORT` env switch (`stdio` default, `streamable-http` for remote). HTTP mode wraps FastMCP's `streamable_http_app()` with Starlette `BaseHTTPMiddleware` checking `Authorization: Bearer` token (`/health` excluded). DNS-rebinding allow-list via `MNEMO_MCP_ALLOWED_HOSTS` (comma-separated `host:port`).
- Deployed as `mnemo-mcp.service` (port 18082, Tailscale-private).
- Spec: `docs/specs/rotator-feedback/2026-05-22-mcp-http-transport.md` — full change description + open follow-ups (health route, pyproject script, TLS, integration test).

### Changed
- stdio path preserved 1:1 — no behavioural change for existing Claude Code wiring.

## [0.5.2] - 2026-05-19

### Added
- `GET /events/{id}/content` endpoint — returns full transcript + turn_count + word_count + privacy for chat events. Read scope; 404 unifies all leak vectors (missing event, denied event, missing content, denied content). 5 tests in `tests/test_event_content_endpoint.py`.

## [0.5.1] - 2026-05-18

Infrastructure — migration to dedicated VPS.

### Changed
- Production moved from shared VPS to a dedicated host. Postgres + FastAPI containers + daily cron all live on the new host. Code + Postgres dump transferred via `pg_dump` + `tar | scp`; bge-m3 model cache re-downloaded on first `/recall`.
- 48h fallback window honored on old host; teardown pending operator confirmation.

### Fixed
- Disk / RAM contention with shared-host apps — MNEMO now has 4 GB RAM / 48 GB disk on its own host.

## [0.5.0] - 2026-05-16

Sprint 4 — Skills + Eval traces.

### Added
- `skills` table + `POST/GET /skills`, `GET /skills/{id}`, `POST /skills/{id}/deactivate` (ordering by `pass_rate`).
- `eval_traces` table + `POST/GET /eval`, `GET /eval/{id}`.
- Auto-deactivate skill on `pass_rate < 0.7`.
- 4 new MCP tools: `mnemo_record_skill`, `mnemo_get_skill`, `mnemo_eval_record`, `mnemo_eval_get`.

## [0.4.1] - 2026-05-15

Sprint 3 deploy fixes.

### Fixed
- `infra/deploy.sh` excludes `.env` from tar — prevents token loss on redeploy.
- Capped `api` container memory (`mem_limit: 2.5GB`) to prevent SSH outages under bge-m3 load.
- Pgvector comparator exposed through SQLAlchemy `TypeDecorator`.

## [0.4.0] - 2026-05-15

Sprint 3 — pgvector semantic recall.

### Added
- `event_embeddings` table (1024-d vectors, pgvector extension).
- bge-m3 multilingual embeddings, lazy-loaded on first request, model cache mounted as volume.
- `GET /recall?q=` — cosine similarity + time-decay re-ranking (730-day half-life).
- `scripts/backfill_embeddings.py` (gate: `salience >= 0.3`) — 5841 events embedded.

### Changed
- Infra: pgvector image + bge-m3 dependencies in `Dockerfile`.

## [0.3.0] - 2026-05-15

Sprint 2 — MCP server.

### Added
- `mcp/` package — FastMCP stdio server, separate `pyproject.toml`.
- 5 tools: `mnemo_recall`, `mnemo_timeline`, `mnemo_decisions`, `mnemo_threads`, `mnemo_refresh`.
- `format=voice` on `/recall` and `mnemo_recall`.
- `mnemo_refresh` tool — subprocess-wraps `refresh_mnemo.py`.
- Install + register instructions for Claude Desktop and Claude Code (`mcp/README.md`).
