# MCP Integration

## Overview

MNEMO exposes 9 tools to Claude through the [Model Context Protocol](https://modelcontextprotocol.io/) (MCP). This makes personal memory a native capability of the AI agent — Claude can recall past decisions, browse event timelines, register skills, and record evaluations without the operator manually querying an API.

The MCP server is a separate Python package (`mcp/`) built with [FastMCP](https://github.com/jlowin/fastmcp). It acts as a thin adapter: each tool maps to one or more MNEMO API calls, handles authentication, and formats responses for LLM consumption (including the `voice` format that produces natural-language summaries).

## Available Tools

| Tool | Parameters | Description |
|------|-----------|-------------|
| `mnemo_recall(query, limit, project, salience_min, format)` | `query` required; rest optional | Semantic search across all events. Returns ranked results with scores or a voice summary. |
| `mnemo_events(project, since, until, type)` | all optional | Temporal listing — filter by project, date range, event type. For browsing "what happened this week". |
| `mnemo_event_content(event_id)` | `event_id` required | Fetch the full transcript or body of a specific event. Used when a summary from recall isn't enough. |
| `mnemo_state()` | none | Health check: event counts by type, last refresh timestamp, embedding coverage, DB size. |
| `mnemo_record_skill(name, domain, procedure_url)` | all required | Register a new skill artifact with a link to its procedure document. |
| `mnemo_get_skill(skill_id)` | `skill_id` required | Fetch skill details including pass rate, active status, and eval history summary. |
| `mnemo_eval_record(skill_id, trace, verdict)` | all required | Log an evaluation result (pass/fail) with execution trace for a skill. |
| `mnemo_eval_get(skill_id)` | `skill_id` required | Fetch full eval history for a skill — used to decide if a skill should be deactivated. |
| `mnemo_write(event)` | `event` required (JSON object) | POST a new event directly. Used sparingly — most events come from harvesters, not manual writes. |

## Transport Modes

### stdio (default, local)

The MCP server runs as a subprocess of Claude Desktop or Claude Code. Communication happens over stdin/stdout using JSON-RPC.

```
Claude Code  ──stdio──>  mcp-mnemo (subprocess)  ──HTTPS──>  MNEMO API (via SSH tunnel)
```

This is the standard setup for local development. The MCP process inherits environment variables (`MNEMO_URL`, `MNEMO_TOKEN`) from the parent shell.

### HTTP + SSE (remote)

For remote or multi-client setups, the MCP server can run as a persistent HTTP service with Server-Sent Events for streaming. The client connects via URL + bearer auth.

```
Claude (any client)  ──HTTP+SSE──>  mcp-mnemo (persistent)  ──localhost──>  MNEMO API
```

This mode is useful when the MCP server and MNEMO API are colocated on the same VPS, eliminating the SSH tunnel hop.

## Configuration

### claude_desktop_config.json

```json
{
  "mcpServers": {
    "mnemo": {
      "command": "python",
      "args": ["-m", "mnemo_mcp"],
      "env": {
        "MNEMO_URL": "http://127.0.0.1:18080",
        "MNEMO_TOKEN": "<your-read-token>"
      }
    }
  }
}
```

For Claude Code (settings.json / `.mcp.json`):

```json
{
  "mcpServers": {
    "mnemo": {
      "command": "python",
      "args": ["-m", "mnemo_mcp"],
      "env": {
        "MNEMO_URL": "http://127.0.0.1:18080",
        "MNEMO_TOKEN": "<your-read-token>"
      }
    }
  }
}
```

The token needs at least `read.public` scope for recall/events/timeline. Add a `write`-scoped token to `MNEMO_WRITE_TOKEN` if you want Claude to record events or skills.

### Prerequisites

```bash
# Install the MCP package in development mode
pip install -e ./mcp

# Ensure the SSH tunnel is active (if MNEMO API is on a remote VPS)
ssh -L 18080:127.0.0.1:18080 -i ~/.ssh/your-key -N user@your-mnemo-host &
```

## Usage in Practice

Here is a realistic conversation showing how Claude uses MNEMO tools to answer an operator's question:

---

**Operator:** When did we decide to split the VPN service from the shared node? What was the reasoning?

**Claude** *(internal: calls `mnemo_recall(query="VPN service split shared node decision", limit=5, format="json")`)* :

> I found the relevant decision from May 22nd. Here's the context:
>
> **Decision (2026-05-22):** Migrate the commercial VPN to a dedicated 4GB node, fully separating it from the lab service. *(mnemo://event/a1b2c3d4)*
>
> The trigger was a memory exhaustion incident on May 18th — the OOM killer restarted the VPN service when the shared node ran out of RAM under combined load. *(mnemo://event/c9d0e1f2)*
>
> After the migration decision, backup tunnels were deployed on two standby nodes on May 23rd as a resilience measure. *(mnemo://event/e5f6a7b8)*
>
> Want me to pull the full transcript of the migration discussion?

**Operator:** Yes, show me the details.

**Claude** *(internal: calls `mnemo_event_content(event_id="a1b2c3d4...")`)* :

> Here's the full discussion from that session: [renders the complete transcript with participants, alternatives considered, and final rationale]

---

This pattern — recall for discovery, then event_content for depth — is the primary interaction loop. Claude cites `mnemo://event/<id>` URIs so the operator can verify sources, and the voice format produces summaries that read naturally in a chat context.

## Tool Selection Heuristic

Claude follows a simple heuristic when deciding which MNEMO tool to use:

| Operator intent | Tool |
|----------------|------|
| "What did we decide about X?" / "Recall Y" | `mnemo_recall` |
| "What happened this week?" / "Show me events since Monday" | `mnemo_events` |
| "Show me the full discussion" / "Details on event Z" | `mnemo_event_content` |
| "Is MNEMO healthy?" / "How many events?" | `mnemo_state` |
| "Register this as a skill" | `mnemo_record_skill` |
| "How is skill X performing?" | `mnemo_get_skill` + `mnemo_eval_get` |
| "Log this evaluation" | `mnemo_eval_record` |
| "Save this as an event" | `mnemo_write` (rare — prefer harvesters) |
